// Shared runner for the area walkthroughs (0.99). An area script is a list of parts; each part starts its own
// Spyhop (restart.sh fresh, with the part's environment), gets a fresh browser context or two, and runs its steps.
//   const { run } = require('./lib');
//   run('grid', [{ name: 'Typing in the table', server: 'NOSURVEY=1', fn: async ({ b, T }) => { ... } }, ...]);
// A part's steps count their failures in T.fails; run() prints "ok"/"FAIL" lines as the steps go and
// "all passed" or "N failed" at the end, and exits 1 on any failure (run_all.sh reads both).
// Run one part: PART=<number or part of its name> node ui_grid.js
const { chromium } = require('playwright');
const { execSync, spawn } = require('child_process');
const path = require('path');

const HERE = __dirname;

function restart(server = '') {
  const env = { ...process.env };
  for (const w of server.split(/\s+/)) {
    const m = w.match(/^([A-Z_]+)=(.*)$/);
    if (m) env[m[1]] = m[2];
  }
  if (!('SIMFLAG' in env)) env.SIMFLAG = '--sim';
  for (let i = 0; ; i++) {
    try { execSync(`bash ${path.join(HERE, 'restart.sh')} fresh`, { env, stdio: 'ignore' }); return; }
    catch (e) { if (i) throw e; }      // once more: a server that was slow to stop or start
  }
}

function fixtures() {
  try { execSync('pgrep -f fixtures_server.py', { stdio: 'ignore' }); return; } catch {}
  spawn('python3', [path.join(HERE, 'fixtures_server.py')], { detached: true, stdio: 'ignore' }).unref();
  execSync('sleep 0.5');
}

async function run(area, parts) {
  const only = process.env.PART;
  const T = { fails: 0 };
  let sim = true;
  // WebGL through SwiftShader, for the Seascape (vector) base map in a headless browser
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  // page.goto waits until the page has its data (and, with the simulator, a vessel position), on top of the
  // script's own pause, so a slow start doesn't fail the first step
  const newContext = b.newContext.bind(b);
  b.newContext = async (...args) => {
    const c = await newContext(...args);
    const newPage = c.newPage.bind(c);
    c.newPage = async () => {
      const pg = await newPage();
      const goto = pg.goto.bind(pg);
      pg.goto = async (url, opts) => {
        const r = await goto(url, opts);
        await pg.waitForFunction(() => window.wsr && wsr.S && wsr.S.config, null, { timeout: 20000 }).catch(() => {});
        if (sim) await pg.waitForFunction(() => wsr.S.vessel, null, { timeout: 15000 }).catch(() => {});
        return r;
      };
      return pg;
    };
    return c;
  };
  for (const [i, part] of parts.entries()) {
    if (only && String(i + 1) !== only && !part.name.toLowerCase().includes(only.toLowerCase())) continue;
    console.log(`-- ${area} ${i + 1}: ${part.name}`);
    if (part.fixtures) fixtures();
    restart(part.server || '');
    sim = !/(^|\s)SIMFLAG=(\s|$)/.test(part.server || '');
    const before = T.fails;
    try { await part.fn({ b, T }); } catch (e) { T.fails++; console.log('FAIL ', `${part.name} (stopped)`, e.message.split('\n').slice(0, 6).join(' / ')); }
    if (T.fails > before) console.log(`   (${T.fails - before} failed in this part)`);
    for (const c of b.contexts()) await c.close().catch(() => {});
  }
  await b.close();
  try { execSync('pkill -f "[s]pyhop --data-dir /tmp/wsrdata"'); } catch {}
  console.log(T.fails ? `${T.fails} failed` : 'all passed');
  process.exit(T.fails ? 1 : 0);
}

module.exports = { run, restart };
