// 0.89.0: the Crew list (was Observers) and Shown for events, crew and reticles; Template → Dropdowns sorted by a
// column; PlatformLat/PlatformLon; a FieldID shared by a sighting and its resights; Tools → Resights → Combining
// resights; Export Data → Merged CSV file, resights combined; a calculated platform position at a time column's time;
// Tools → Routes: snapping points to a grid, and Systematic – area.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui089_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  const wait = (ms) => p.waitForTimeout(ms);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('Template → Dropdowns: Crew (was Observers), with Shown; Events and Reticles have Shown', async () => {
    await p.evaluate(() => wsr.showTab('dropdowns')); await wait(500);
    const tabs = await p.locator('#dd-tabs button[data-list]').allInnerTexts();
    if (!tabs.some((t) => /^Crew/.test(t)) || tabs.some((t) => /Observers/.test(t))) throw new Error(tabs.join(' | '));
    for (const k of ['crew', 'event_types', 'reticles']) {
      await p.click(`#dd-tabs button[data-list=${k}]`); await wait(300);
      if (!(await p.locator('.dd-edit input[data-col=shown]').count())) throw new Error('no Shown in ' + k);
    }
  });

  await step('Template → Dropdowns: a heading sorts the list (Shown: the shown ones first)', async () => {
    await p.click('#dd-tabs button[data-list=event_types]'); await wait(300);
    const boxes = p.locator('.dd-edit input[data-col=shown]');
    await boxes.nth(0).uncheck(); await boxes.nth(2).uncheck(); await wait(200);
    await p.click('.dd-edit th button[data-sort=shown]'); await wait(300);
    const shown = await p.locator('.dd-edit input[data-col=shown]').evaluateAll((xs) => xs.map((x) => x.checked));
    const firstOff = shown.indexOf(false);
    if (firstOff < 0 || shown.slice(firstOff).some(Boolean)) throw new Error('not sorted: ' + shown.join(','));
    await p.click('.dd-edit th button[data-sort=name]'); await wait(300);
    const names = await p.locator('.dd-edit input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
    if (names.join('|') !== [...names].sort((a, c) => a.localeCompare(c, undefined, { sensitivity: 'base', numeric: true })).join('|')) throw new Error(names.join('|'));
    await p.click('.dd-edit th button[data-sort=name]'); await wait(300);
    const desc = await p.locator('.dd-edit input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
    if (desc[0] !== names.at(-1)) throw new Error('not reversed');
    await p.locator('#pane-dropdowns .dd-edit').screenshot({ path: '/tmp/ui089_sort.png' });
    await p.click('#btn-dd-revert');
  });

  await step('Template → Tables: a calculated platform position at a time column’s time', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
    await p.selectOption('#tables-preset', 'drones'); await p.click('#tables-add-preset'); await wait(600);
    if (await p.locator('.modal').count()) { await p.locator('.modal button').last().click(); await wait(400); }
    await p.click('#pane-tablesconfig .tbl-item[data-key=drones] .tbl-name'); await wait(300);
    await p.click('#tbl-add-col'); await wait(300);
    const last = p.locator('#pane-tablesconfig .tbl-form tbody tr:not(.tbl-std-row)').last();
    await last.locator('input').first().fill('LaunchLat');
    await last.locator('select.tbl-type').selectOption('derived'); await wait(300);
    const l2 = p.locator('#pane-tablesconfig .tbl-form tbody tr:not(.tbl-std-row)').last();
    await l2.locator('select.tbl-derive').selectOption('position_at'); await wait(300);
    const l3 = p.locator('#pane-tablesconfig .tbl-form tbody tr:not(.tbl-std-row)').last();
    await l3.locator('select.tbl-derive-time').selectOption('Launch');
    await p.click('#tables-save'); await wait(1500);
    if (await p.locator('#tables-problems').count()) throw new Error(await p.textContent('#tables-problems'));
    const d = (await boot()).config.tables.find((t) => t.key === 'drones');
    const c = d.columns.find((x) => x.key === 'LaunchLat');
    if (!c || JSON.stringify(c.derive) !== '{"position_at":["Launch","lat"]}') throw new Error(JSON.stringify(c));
  });

  await api('/api/survey/start', { name: 'S89', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org' } });
  await wait(2500);

  await step('PlatformLat and PlatformLon in Sightings; a drone launch’s position is filled in', async () => {
    const keys = await p.evaluate(() => wsr.S.schema.tabs.sightings.columns.map((c) => c.key));
    if (!keys.includes('PlatformLat') || keys.includes('Lat')) throw new Error(keys.join(','));
    const heads = await p.locator('#pane-sightings thead th[data-key]').evaluateAll((ths) => ths.map((t) => t.textContent.trim()));
    if (!heads.includes('PlatformLat')) throw new Error(heads.join('|'));
    await wait(3000);       // a few track points from the simulator
    const d = (await api('/api/tab/drones/add', { prefill: { Aircraft: 'Other', Launch: new Date(Date.now() - 1000).toISOString() } })).row;
    await wait(1500);
    const r = (await boot()).tables.drones.rows.find((x) => x.RowID === d.RowID);
    if (!r.LaunchLat || Math.abs(+r.LaunchLat - +r.PlatformLat) > 0.01) throw new Error(JSON.stringify([r.LaunchLat, r.PlatformLat]));
  });

  await step('A FieldID typed on a resight goes to its sighting and the other resights', async () => {
    const s1 = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '2', NumConf: 'Estimated' } })).row;
    await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '3', NumConf: 'Exact', ResightOf: s1.SightNo } });
    const s3 = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1', ResightOf: s1.SightNo } })).row;
    await wait(500);
    await p.evaluate((id) => { wsr.showTab('sightings'); wsr.grids.sightings.select(id, 'FieldID'); }, s3.RowID); await wait(300);
    await p.keyboard.type('HW-9'); await p.keyboard.press('Enter'); await wait(1000);
    const ids = (await boot()).tables.sightings.rows.map((x) => x.FieldID);
    if (ids.join('|') !== 'HW-9|HW-9|HW-9') throw new Error(ids.join('|'));
  });

  await step('Template → Resights → Combining resights: rules, and the group combined by them', async () => {
    await p.evaluate(() => wsr.showTab('tplresights')); await wait(1500);
    const row = p.locator('#rs-combined-table tr[data-sightno="1"]');
    const t = await row.innerText();
    if (!/3 \/ Exact/.test(t)) throw new Error('the most precise count: ' + t);
    await p.selectOption('#rs-rule-count', 'largest'); await wait(1500);
    if (!/3 \/ Exact/.test(await row.innerText())) throw new Error('largest: ' + await row.innerText());
    await p.selectOption('#rs-rule-count', 'first'); await wait(1500);
    if (!/2 \/ Estimated/.test(await row.innerText())) throw new Error('first: ' + await row.innerText());
    await p.selectOption('#rs-rule-count', 'precise'); await wait(1000);
    await p.locator('#rs-combined').screenshot({ path: '/tmp/ui089_combining.png' });
  });

  await step('Export Data offers Merged CSV file, resights combined', async () => {
    p.evaluate(() => { wsr.exportData(); }); await wait(1200);
    if (!(await p.locator('.modal :text("Merged CSV file, resights combined")').count())) throw new Error('not offered');
    await p.click('.modal-buttons button:has-text("Cancel")').catch(() => p.keyboard.press('Escape'));
    await wait(400);
    const r = await api('/api/export', { formats: ['merged_combined'] });
    if (!r.ok) throw new Error(JSON.stringify(r));
  });

  await step('Tools → Routes: points snapped to 0.1°, and Systematic – area', async () => {
    await p.evaluate(() => wsr.showTab('route')); await wait(800);
    await p.locator('input[name=plan-mode][value=manual]').check(); await wait(300);
    await p.selectOption('#route-snap', '0.1 deg'); await wait(300);
    await p.evaluate(() => { const pl = wsr.planner || wsr.plan; pl.adding = true; pl.onMapClick({ lat: 41.93, lng: -70.27 }); pl.onMapClick({ lat: 42.06, lng: -70.12 }); pl.adding = false; });
    await wait(400);
    const pts = await p.evaluate(() => (wsr.planner || wsr.plan).state.manual.points);
    if (JSON.stringify(pts) !== '[[41.9,-70.3],[42.1,-70.1]]') throw new Error(JSON.stringify(pts));
    await p.locator('input[name=plan-mode][value=area]').check(); await wait(300);
    await p.selectOption('#route-snap', '0'); await wait(200);
    await p.click('#route-draw-area'); await wait(200);
    await p.evaluate(() => { const pl = wsr.planner || wsr.plan; for (const [a, c] of [[42.0, -70.4], [42.0, -70.1], [41.8, -70.1], [41.8, -70.4]]) pl.onMapClick({ lat: a, lng: c }); });
    await p.click('#route-draw-area'); await wait(300);
    await p.fill('#pane-route input[type=number] >> nth=0', '10').catch(() => {});
    const r = await p.evaluate(() => (wsr.planner || wsr.plan).route());
    const lines = r.filter((x) => x.survey).length;
    const poly = await p.evaluate(() => wsr.planner.state.area.polygon.length);
    if (poly !== 4 || lines < 4 || r.length !== lines * 2) throw new Error(`${poly} corners, ${lines} lines, ${r.length} points`);
    if (!/survey lines/.test(await p.locator('#route-area-summary').innerText())) throw new Error('no summary');
    await p.screenshot({ path: '/tmp/ui089_area.png' });
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
