// Trackline breaks (rebuilt 0.83, replacing the old ui080): a GPS glitch in the track (a point 24 nm off, one second
// from its neighbours) is drawn until it's dealt with; Error check finds the jump with Fix; Fix adds ERROR rows to
// the Effort table (a red pill) and the glitch is no longer drawn as part of the trackline (an ERROR stretch is drawn apart in ERROR's color, if at all).
// Server: bash tests/ui/restart.sh fresh   (a survey is open; the script stops Spyhop, edits the track, and starts it again)
const { chromium } = require('playwright');
const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load|net::/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_trackline_fail${fails}.png` }).catch(() => {}); } };
  const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
  const maxLat = () => p.evaluate(() => { let m = -90; wsr.map.layers.track.eachLayer((l) => l.getLatLngs && l.options.className !== 'track-error' && l.getLatLngs().flat(2).forEach((ll) => { m = Math.max(m, ll.lat); })); return m; });

  // some on-effort track, then the glitch put into the track file with Spyhop stopped
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(1500);
  await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } });
  await p.waitForTimeout(12000);
  execSync('pkill -f "[s]pyhop --data-dir /tmp/wsrdata" || true'); await new Promise((r) => setTimeout(r, 1500));
  const f = '/tmp/wsrdata/data/Survey/Survey_track.csv';
  const lines = fs.readFileSync(f, 'utf8').trim().split('\n');
  const i = lines.length - 4, cells = lines[i].split(',');
  cells[1] = (+cells[1] + 0.4).toFixed(6);                       // 24 nm north for one second
  lines[i] = cells.join(',');
  fs.writeFileSync(f, lines.join('\n') + '\n');
  execSync(`bash ${path.join(__dirname, 'restart.sh')}`);
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
  await p.click('.modal button:has-text("Continue survey")').catch(() => {}); await p.waitForTimeout(1500);

  await step('before it’s dealt with, the glitch is drawn as part of the trackline', async () => {
    if (await maxLat() < 42.2) throw new Error('glitch not drawn: ' + await maxLat());
  });

  await step('Error check lists the jump with Fix; Fix adds ERROR rows (a red pill) and the glitch leaves the trackline', async () => {
    await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(300);
    await p.click('#pane-qc button:has-text("Run error check"), #pane-qc button:has-text("Run the check again")'); await p.waitForTimeout(2000);
    const row = p.locator('#pane-qc tr', { hasText: 'jumps' }).filter({ has: p.locator('button:has-text("Fix")') });
    if (!(await row.count())) throw new Error('no jump with Fix: ' + (await p.locator('#pane-qc').innerText()).slice(0, 600));
    await row.first().locator('button:has-text("Fix")').click(); await p.waitForTimeout(2000);
    const effs = await p.evaluate(() => wsr.S.tables.effort.rows.map((r) => r.Effort));
    if (!effs.includes('ERROR')) throw new Error(effs.join(','));
    if (await maxLat() > 42.2) throw new Error('glitch still drawn as trackline');
    await p.evaluate(() => wsr.showTab('effort')); await p.waitForTimeout(400);
    if (!(await p.locator('#pane-effort .pill.err').count())) throw new Error('no red ERROR pill');
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
