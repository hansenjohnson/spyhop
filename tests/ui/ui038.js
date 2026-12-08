// 0.38.0: evenly spaced calibrated marks (no marks column), Gstart/Gend/Gref, NA calves, Insert row
// wording, Mod+Z / Mod+Shift+Z, unit definitions in the Unit drop-down.   Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui038_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const MOD = process.platform === 'darwin' ? 'Meta' : 'Control';
  const rows = (tab) => p.evaluate((t) => wsr.S.tables[t].rows.length, tab);

  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('Reticles: calibrated marks use degrees between marks; no marks column, no magnification', async () => {
    await p.evaluate(() => { wsr.ddTab = 'reticles'; wsr.showTab('dropdowns'); wsr.renderDropdowns(); }); await p.waitForTimeout(400);
    const heads = await p.locator('#pane-dropdowns table.dd-edit thead th').allInnerTexts();
    if (heads.filter(Boolean).join('|') !== 'Name|How readings are taken|Magnification|Degrees per division|Shown') throw new Error(heads.join('|'));
    await p.click('#pane-dropdowns button:has-text("Add entry")'); await p.waitForTimeout(300);
    let row = p.locator('#pane-dropdowns table.dd-edit tbody tr').last();
    await row.locator('input[data-col=name]').fill('strut');
    await row.locator('select[data-col=method]').selectOption('marks'); await p.waitForTimeout(300);
    row = p.locator('#pane-dropdowns table.dd-edit tbody tr').last();
    if (await row.locator('select[data-col=magnification]').isEnabled()) throw new Error('magnification used for marks');
    const deg = row.locator('input[data-col=deg_per_division]');
    if (!await deg.isEnabled() || !/between one mark and the next/.test(await deg.getAttribute('title'))) throw new Error('degrees field');
    await deg.fill('5');
    await p.click('#btn-dd-save'); await p.waitForTimeout(900);
    const st = await p.evaluate(() => wsr.S.config.lists.reticles.find((r) => r.name === 'strut'));
    if (!st || st.deg_per_division !== '5' || 'marks' in st) throw new Error(JSON.stringify(st));
  });

  await step('the Unit drop-down says what each unit is', async () => {
    await api('/api/settings', { updates: { observer_altitude: '750' } });            // 0.54: a setting (Settings → General)
    await api('/api/survey/start', { name: 'Units', meta: { platform_type: 'Aerial' } }); await p.waitForTimeout(1500);
    const r = await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1', Bearing: '90', BrgRef: 'T', Distance: '4', DistUnit: 'reticles-strut' }, lat: 41, lon: -70 });
    if (!r.row.SigLon || +r.row.SigLon <= -70) throw new Error('not placed ' + JSON.stringify(r.row));
    await p.evaluate((id) => { wsr.showTab('sightings'); wsr.grids.sightings.select(id, 'DistUnit'); }, r.row.RowID); await p.waitForTimeout(300);
    await p.keyboard.press('Enter'); await p.waitForTimeout(400);
    const items = await p.locator('.dropdown .dd-item').allInnerTexts();
    const t = items.join(' | ');
    if (!/nm\s*nautical miles/.test(t) || !/yd\s*yards/.test(t) || !/reticles-strut\s*Calibrated marks, 5° between marks/.test(t) || !/reticles-binos\s*Binocular reticles, 0.573° per division/.test(t)) throw new Error(t);
    await p.keyboard.press('Escape');
  });

  await step('Calves takes NA', async () => {
    const r = await api('/api/tab/sightings/add', { prefill: { Species: 'Vessel sighted', Count: '1' } });
    await p.waitForTimeout(400);
    await p.evaluate((id) => wsr.grids.sightings.select(id, 'Calves'), r.row.RowID); await p.waitForTimeout(200);
    await p.keyboard.type('NA'); await p.keyboard.press('Enter'); await p.waitForTimeout(600);
    const v = await p.evaluate((id) => wsr.S.tables.sightings.rows.find((x) => x.RowID === id).Calves, r.row.RowID);
    if (v !== 'NA') throw new Error(v);
  });

  await step('Mod+Z undoes and Mod+Shift+Z redoes in the table, but not while typing in a box', async () => {
    await p.evaluate(() => { wsr.showTab('sightings'); }); await p.waitForTimeout(200);
    await p.click('#pane-sightings button:has-text("Add row")'); await p.waitForTimeout(600);
    await p.keyboard.press('Escape'); await p.waitForTimeout(200);
    const n = await rows('sightings');
    await p.keyboard.press(`${MOD}+z`); await p.waitForTimeout(700);
    if (await rows('sightings') !== n - 1) throw new Error('undo ' + n + ' → ' + await rows('sightings'));
    await p.keyboard.press(`${MOD}+Shift+z`); await p.waitForTimeout(700);
    if (await rows('sightings') !== n) throw new Error('redo');
    await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
    const box = p.locator('#pane-survey input[type=text]').first();
    await box.click(); await box.type('abc');
    await p.keyboard.press(`${MOD}+z`); await p.waitForTimeout(600);
    if (await rows('sightings') !== n) throw new Error('undid a table row while typing');
    const sc = await p.evaluate(() => wsr.S.config.shortcuts.filter((s) => s.action === 'undo' || s.action === 'redo').map((s) => `${s.action}=${s.combo}`).join(','));
    if (sc !== 'undo=Mod+Z,redo=Mod+Shift+Z') throw new Error(sc);
    await box.fill(''); await box.press('Tab');
  });

  await step('Effort: Gstart, Gend and Gref', async () => {
    await p.evaluate(() => wsr.showTab('effort')); await p.waitForTimeout(300);
    const h = await p.locator('#pane-effort table.grid thead th').allInnerTexts();
    const g = h.indexOf('Glare');
    if (h.slice(g, g + 4).join('|') !== 'Glare|Gstart|Gend|Gref') throw new Error(h.join('|'));
  });

  await step('Insert row… says “Use this time and the nearest vessel position”', async () => {
    await p.evaluate(() => { wsr.showTab('sightings'); const g = wsr.grids.sightings; g.select(wsr.S.tables.sightings.rows[0].RowID, 'Species'); }); await p.waitForTimeout(200);
    await p.click('#insert-sightings'); await p.waitForTimeout(400);
    const t = await p.locator('.modal').innerText();
    if (!/Use this time and the nearest vessel position/.test(t) || /At a time I type/.test(t)) throw new Error(t.slice(0, 300));
    await p.click('.modal button:has-text("Cancel")');
  });

  if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
