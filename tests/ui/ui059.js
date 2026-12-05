// 0.59.0: the Cue column in Sightings and the Cues list in Settings → Dropdowns.
// Server: bash tests/ui/restart.sh fresh   (a survey is open)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui059_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);

  await step('Sightings has a Cue column after Behaviors', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
    const heads = (await p.locator('#pane-sightings thead th').allTextContents()).map((t) => t.trim());
    const i = heads.findIndex((h) => h.startsWith('Behaviors'));
    if (i < 0 || !heads[i + 1].startsWith('Cue')) throw new Error(heads.join('|'));
  });

  await step('the Cue drop-down offers the list with definitions, and saves the choice', async () => {
    const id = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1' } })).row.RowID;
    await p.waitForTimeout(600);
    await p.evaluate((id) => wsr.grids.sightings.select(id, 'Cue'), id);
    await p.keyboard.press('Enter'); await p.waitForTimeout(400);
    const items = await p.locator('.dd-item').evaluateAll((els) => els.map((e) => e.dataset.name));
    if (items.join('|') !== 'Blow|Body at surface|Body subsurface|Water disturbance|Breach|Other') throw new Error(items.join('|'));
    if (!/blow \(spout\)/.test(await p.locator('.dd-item[data-name="Blow"]').textContent())) throw new Error('no definition');
    await p.keyboard.type('brea'); await p.keyboard.press('Enter'); await p.waitForTimeout(800);
    const row = (await api('/api/bootstrap')).tables.sightings.rows.find((r) => r.RowID === id);
    if (row.Cue !== 'Breach') throw new Error(JSON.stringify(row.Cue));
  });

  await step('Settings → Dropdowns → Cues: the list, locked during the survey', async () => {
    await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(500);
    await p.click('#dd-tabs button[data-list=cues]'); await p.waitForTimeout(500);
    const n = await p.locator('#dd-tabs button[data-list=cues] .count').textContent();
    if (n !== '6') throw new Error('count ' + n);
    const t = await p.evaluate(() => { const pn = document.getElementById('pane-dropdowns'); return pn.innerText + ' ' + [...pn.querySelectorAll('input, textarea')].map((x) => x.value).join(' '); });
    if (!/Water disturbance/.test(t) || !/Splashes, white water/.test(t)) throw new Error(t.slice(0, 300));
    if (!(await p.locator('#pane-dropdowns tbody input').first().isDisabled())) throw new Error('not locked');
  });

  if (errs.length) { fails++; console.log('ERRORS', errs.slice(0, 5)); }
  console.log(fails ? `${fails} FAILED` : 'all ok');
  await b.close();
})();
