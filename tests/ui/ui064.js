// 0.64.0 (rebuilt 0.83): voice recording, capture. Settings → Audio (device, Test); Entry → Audio's big buttons;
// ● Record in Sightings: a draft row at the press time with its recording, the recorder open, REC in the status
// bar; the fake microphone (a tone, then quiet) stops it after the quiet; the Audio table's row and its panel
// (audio, Go to its row); ▶ on the row; deleting the recording unlinks the row.
// Server: bash tests/ui/restart.sh fresh   (a survey open; fake mic)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui064_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await p.evaluate(() => fetch('/api/settings', { method: 'POST', body: JSON.stringify({ updates: { entry_tab: true } }) })); await p.reload(); await p.waitForTimeout(2500);   // 0.86: the Entry tab is off by default

  await step('Settings → Audio: the microphone (the fake one) and Test; Entry → Audio: a big button per table and Note', async () => {
    await p.evaluate(() => wsr.showTab('voicesettings')); await p.waitForTimeout(800);
    if (!(await p.locator('#voice-device').count()) || !(await p.locator('#voice-test').count())) throw new Error('no device or Test');
    await p.evaluate(() => wsr.showTab('voice')); await p.waitForTimeout(500);
    const big = await p.locator('#pane-voice .rec-big').evaluateAll((bs) => bs.map((x) => x.dataset.target));
    if (big.join('|') !== 'sightings|effort|other_events|note') throw new Error(big.join('|'));
  });

  let rowId;
  await step('● Record in Sightings: a draft row with its recording, the recorder, REC in the status bar', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
    await p.click('#rec-sightings'); await p.waitForTimeout(1200);
    if (!(await p.locator('#voice-rec').isVisible())) throw new Error('no recorder');
    if (!/REC/.test(await p.locator('#sf-rec').innerText())) throw new Error('status bar: ' + await p.locator('#sf-rec').innerText());
    const s = (await boot()).tables.sightings.rows;
    if (s.length !== 1 || !/rec=1/.test(s[0].Voice)) throw new Error(JSON.stringify(s));
    rowId = s[0].RowID;
  });

  await step('the quiet after the tone stops it: saved, its length, the recorder closed', async () => {
    let rec;
    for (let i = 0; i < 20; i++) {
      rec = (await boot()).tables.recordings.rows[0];
      if (rec && rec.Status !== 'recording') break;
      await p.waitForTimeout(1000);
    }
    if (!rec || !/saved|waiting|note/.test(rec.Status) || !(+rec.Len > 0)) throw new Error(JSON.stringify(rec));
    if (rec.LinkedRowID !== rowId) throw new Error('not linked: ' + JSON.stringify(rec));
    await p.waitForTimeout(800);
    if (await p.locator('#voice-rec').isVisible()) throw new Error('recorder still open');
  });

  await step('▶ on the row; the Audio table’s panel plays it and goes to the row', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(500);
    if (!(await p.locator('#pane-sightings .voice-play').count())) throw new Error('no ▶');
    await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(500);
    await p.click('#pane-recordings tbody tr:first-child td[data-key=Status]'); await p.waitForTimeout(800);
    if (!(await p.locator('#rec-panel audio').count())) throw new Error('no audio in the panel');
    const src = await p.locator('#rec-panel audio').getAttribute('src');
    if ((await p.evaluate((u) => fetch(u).then((r) => r.status), src)) !== 200) throw new Error('audio not served');
    await p.click('#rec-goto'); await p.waitForTimeout(600);
    if (!(await p.locator('#pane-sightings').isVisible())) throw new Error('not on Sightings');
  });

  await step('deleting the recording unlinks its row (the row stays)', async () => {
    await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(400);
    await p.click('#pane-recordings tbody tr:first-child td[data-key=Status]'); await p.waitForTimeout(500);
    await p.click('#rec-delete'); await p.waitForTimeout(400);
    await p.locator('.modal-buttons button.primary, .modal-buttons button:has-text("Delete")').first().click(); await p.waitForTimeout(1200);
    const t = (await boot()).tables;
    if (t.recordings.rows.length !== 0) throw new Error('not deleted');
    if (t.sightings.rows.length !== 1 || /rec=/.test(t.sightings.rows[0].Voice || '')) throw new Error(JSON.stringify(t.sightings.rows));
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
