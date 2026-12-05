// 0.41.0: named GPS / NMEA inputs, in use, primary / secondary, a secondary on the map, failover, _nmea.csv.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh   (with --sim: a session simulator, the primary for its session)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui041_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const row = (name) => p.locator(`#pane-inputs tr.nmea-src[data-name="${name}"]`);

  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('each input has a name, In use and a role; the --sim input is the primary for the session', async () => {
    await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(1200);
    const names = await p.locator('#pane-inputs input.src-name').evaluateAll((xs) => xs.map((x) => x.value));
    if (!names.includes('UDP port 10110') || !names.includes('Simulator')) throw new Error(names.join(','));
    if (await row('Simulator').locator('select.src-role').inputValue() !== 'primary') throw new Error('sim not primary');
    if (await row('UDP port 10110').locator('select.src-role').inputValue() === 'primary') throw new Error('udp primary too');
  });

  await step('add a named second simulator as a secondary', async () => {
    await p.click('#pane-inputs button:has-text("+ Add input")'); await p.waitForTimeout(300);
    const last = p.locator('#pane-inputs tr.nmea-src').last();
    await last.locator('select.src-kind, td:nth-child(4) select').first().selectOption('sim'); await p.waitForTimeout(200);
    const l2 = p.locator('#pane-inputs tr.nmea-src').last();
    await l2.locator('input.src-name').fill('Chase boat'); await l2.locator('input.src-name').dispatchEvent('change'); await p.waitForTimeout(200);
    const l3 = p.locator('#pane-inputs tr.nmea-src[data-name="Chase boat"]');
    await l3.locator('input.src-lat').fill('41.95'); await l3.locator('input.src-lat').dispatchEvent('change');
    await l3.locator('select.src-role').selectOption('secondary');
    await p.click('#pane-inputs button.primary:has-text("Apply")'); await p.waitForTimeout(3500);
    const srcs = await p.evaluate(() => wsr.S.nmea.all_sources.map((s) => [s.name, s.enabled, s.role]));
    if (!srcs.some(([n, e, r]) => n === 'Chase boat' && e && r === 'secondary')) throw new Error(JSON.stringify(srcs));
    const v = await p.evaluate(() => wsr.S.vessel.lat);
    if (Math.abs(v - 41.95) < 0.02) throw new Error('vessel took the secondary position ' + v);
  });

  await step('names must be unique', async () => {
    const all = await p.evaluate(() => wsr.S.nmea.all_sources);
    const r = await api('/api/nmea/sources', { sources: [...all, { ...all[all.length - 1] }] });
    if (!/Two inputs are called/.test(JSON.stringify(r))) throw new Error(JSON.stringify(r));
  });

  await step('Instruments: lat/lon readings, each naming its input', async () => {
    await p.evaluate(() => wsr.showTab('nmea')); await p.waitForTimeout(1500);
    const lat = await p.locator('.inst[data-key=lat]').innerText();
    if (!/Latitude/.test(lat) || !/Simulator/.test(lat)) throw new Error(lat);
    if (await p.locator('.inst[data-key=lat].plottable').count()) throw new Error('lat plottable');
  });

  await step('the survey’s _nmea.csv has both inputs, with lat/lon and their roles', async () => {
    await api('/api/survey/start', { name: 'Inputs', meta: {} }); await p.waitForTimeout(12000);
    const txt = await p.evaluate(() => fetch('/api/survey/info').then((r) => r.json()).catch(() => null));
    const fs = require('fs'); const path = require('path');
    const dataDir = process.env.SPYHOP_DATA_DIR ? path.join(process.env.SPYHOP_DATA_DIR, 'data') : null;
    const folder = await p.evaluate(() => wsr.S.survey?.folder || wsr.S.survey?.dir || '');
    let file = folder ? path.join(folder, 'Inputs_nmea.csv') : '';
    if (!file || !fs.existsSync(file)) {
      const find = (d) => { for (const n of fs.readdirSync(d, { withFileTypes: true })) { const f = path.join(d, n.name); if (n.isDirectory()) { const r = find(f); if (r) return r; } else if (n.name === 'Inputs_nmea.csv') return f; } return null; };
      file = find(dataDir || '/tmp');
    }
    if (!file) throw new Error('no Inputs_nmea.csv ' + JSON.stringify(txt)?.slice(0, 100));
    const t = fs.readFileSync(file, 'utf8');
    if (!t.startsWith('DateTime,Source,Role,Key,Label,Unit,Value') || !/,Simulator,primary,lat,/.test(t) || !/,Chase boat,secondary,lat,/.test(t)) throw new Error(t.slice(0, 400));
  });

  await step('failover is a choice, off unless ticked', async () => {
    await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(800);
    if (await p.locator('#src-failover').isChecked()) throw new Error('on by default');
    await p.check('#src-failover'); await p.click('#pane-inputs button.primary:has-text("Apply")'); await p.waitForTimeout(1200);
    if (!await p.evaluate(() => wsr.S.config.settings.nmea_failover)) throw new Error('not saved');
    await p.screenshot({ path: '/tmp/ui041_inputs.png' });
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
