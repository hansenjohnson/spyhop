// 0.92.0: events on the map. An event table's "On the map" settings in Survey → Tables (a Map column, included by
// default; new rows on or off; Map from: the platform position or the table's own latitude / longitude); the Log's
// Map; markers only for ticked events with a position (no fallback). The template is locked while a survey is open,
// not only while it's active.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui092_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  const wait = (ms) => p.waitForTimeout(ms);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('Survey → Tables: an event table’s On the map settings (Acoustics: off for new rows, from DepLat/DepLon)', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
    await p.selectOption('#tables-preset', 'acoustics'); await p.click('#tables-add-preset'); await wait(600);
    if (await p.locator('.modal').count()) { await p.locator('.modal button').last().click(); await wait(400); }
    await p.click('#pane-tablesconfig .tbl-item[data-key=acoustics] .tbl-name'); await wait(300);
    if (!(await p.locator('#tbl-map-col').isChecked())) throw new Error('the Map column isn’t included by default');
    const lats = await p.locator('#tbl-map-lat option').evaluateAll((os) => os.map((o) => o.value));
    if (lats.join(',') !== 'PlatformLat,DepLat,RecLat') throw new Error(lats.join(','));
    await p.selectOption('#tbl-map-default', '0');
    await p.selectOption('#tbl-map-lat', 'DepLat'); await p.selectOption('#tbl-map-lon', 'DepLon');
    await p.locator('#tbl-map').screenshot({ path: '/tmp/ui092_map_settings.png' });
    await p.click('#tables-save'); await wait(1500);
    const t = (await boot()).config.tables.find((x) => x.key === 'acoustics');
    if (JSON.stringify(t.map) !== '{"column":true,"default":"0","lat":"DepLat","lon":"DepLon"}') throw new Error(JSON.stringify(t.map));
  });

  await step('Unticking the Map column: “Its events aren’t on the map”', async () => {
    await p.click('#pane-tablesconfig .tbl-item[data-key=other_events] .tbl-name'); await wait(300);
    await p.locator('#tbl-map-col').uncheck(); await wait(300);
    if (!(await p.locator('#tbl-map-off').count())) throw new Error('no note');
    await p.click('#tables-save'); await wait(1500);
    if ((await boot()).config.tables.find((x) => x.key === 'other_events').map.column !== false) throw new Error('not saved');
  });

  await api('/api/survey/start', { name: 'S92', meta: { platform_type: 'Shipboard', platform_name: 'V' } });
  await wait(2500);

  await step('Markers: only ticked events with a position; the Log shows Map', async () => {
    const a = (await api('/api/tab/acoustics/add', { prefill: { Recorder: 'A' } })).row;            // off (the default)
    const b2 = (await api('/api/tab/acoustics/add', { prefill: { Recorder: 'B', DepLat: '41.9', DepLon: '-70.3', Map: '1' } })).row;
    await api('/api/tab/acoustics/add', { prefill: { Recorder: 'C', Map: '1' } });                  // ticked, no position
    await api('/api/tab/other_events/add', { prefill: { EventType: 'CTD cast' } });                // table off the map
    await wait(1200);
    if (a.Map !== '0') throw new Error('new row Map ' + a.Map);
    const n = await p.evaluate(() => { let k = 0; wsr.map.markerLayers.events.eachLayer(() => k++); return k; });
    if (n !== 1) throw new Error(`${n} event markers`);
    const ll = await p.evaluate(() => { let x; wsr.map.markerLayers.events.eachLayer((m) => { x = m.getLatLng(); }); return [x.lat, x.lng]; });
    if (Math.abs(ll[0] - 41.9) > 1e-6 || Math.abs(ll[1] + 70.3) > 1e-6) throw new Error(ll.join(','));
    await p.evaluate(() => wsr.showTab('events')); await wait(500);
    const heads = await p.evaluate(() => [...wsr.grids.events.wrap.querySelectorAll('thead th')].map((x) => x.textContent.trim()));
    if (!heads.includes('Map')) throw new Error(heads.join('|'));
    void b2;
  });

  await step('An ended survey that’s still open keeps the template locked; closed, it’s free', async () => {
    await api('/api/survey/end', {}); await wait(1200);
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(600);
    const txt = await p.locator('#tables-locked').innerText();
    if (!/A survey is open/.test(txt) || !/Close Survey/.test(txt)) throw new Error(txt);
    const r = await api('/api/config/tables', { tables: (await boot()).config.tables });
    if (r.ok || !/survey is open/.test(r.error)) throw new Error(JSON.stringify(r).slice(0, 200));
    await p.evaluate(() => wsr.showTab('dropdowns')); await wait(400);
    if (!/A survey is open/.test(await p.locator('#dd-locked').innerText())) throw new Error('dropdowns not locked');
    await api('/api/survey/close', {}); await wait(1500);
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
    if (await p.locator('#tables-locked').count()) throw new Error('still locked');
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
