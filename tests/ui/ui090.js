// 0.90.0: # (the row's place) in every table, then its number column: SigNo, EffNo (Effort; replaces Seg) and the
// template tables' number (no prefix: the Log shows Event and No); the Error check's Relative bearings and the GPS
// course check (the simulator has a heading sensor, so it finds nothing here; tests/test_core.py covers it).
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui090_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  const wait = (ms) => p.waitForTimeout(ms);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);
  const heads = (tab) => p.evaluate((t) => [...wsr.grids[t].wrap.querySelectorAll('thead th')].map((x) => x.textContent.trim()), tab);

  await step('Effort: #, then EffNo (no Seg); a removed row leaves the others’ EffNo', async () => {
    for (let i = 0; i < 3; i++) { await api('/api/tab/effort/add', { prefill: { Effort: i % 2 ? 'OFF' : 'ON' } }); await wait(300); }
    await p.evaluate(() => wsr.showTab('effort')); await wait(500);
    const h = await heads('effort');
    if (h[0] !== '#' || h[1] !== 'EffNo' || h.includes('Seg')) throw new Error(h.join(' | '));
    const rows = (await boot()).tables.effort.rows;
    if (rows.map((r) => r.EffNo).join(',') !== '1,2,3,4') throw new Error(rows.map((r) => r.EffNo).join(','));
    await api('/api/tab/effort/delete', { id: rows[2].RowID }); await wait(600);
    const nums = await p.locator('#pane-effort tbody td.rownum').allInnerTexts();
    const eff = await p.locator('#pane-effort tbody td[data-key=EffNo]').allInnerTexts();
    if (nums.join(',') !== '1,2,3' || eff.join(',') !== '1,2,4') throw new Error(`# ${nums} EffNo ${eff}`);
    await p.locator('#pane-effort').screenshot({ path: '/tmp/ui090_effort.png' });
  });

  await step('Sightings: #, then SigNo', async () => {
    await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await wait(400);
    const h = await heads('sightings');
    if (h[0] !== '#' || h[1] !== 'SigNo') throw new Error(h.join(' | '));
  });

  await step('Template tables: Events has no number prefix; the Log shows Event and No', async () => {
    await api('/api/tab/other_events/add', { prefill: { EventType: 'CTD cast' } }); await wait(600);
    const ev = (await boot()).tables.events.rows;
    if (ev.at(-1).EventNo !== '1') throw new Error(JSON.stringify(ev.at(-1)));
    const h = await heads('events');
    if (!h.includes('No') || h.includes('ID') && h.indexOf('ID') < h.indexOf('No')) throw new Error(h.join(' | '));
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
    await p.click('#pane-tablesconfig .tbl-item[data-key=other_events] .tbl-name').catch(() => {}); await wait(300);
    if (await p.locator('#tbl-prefix').inputValue() !== '') throw new Error('Events has a prefix');   // 0.93: the field is back; Events has none
  });

  await step('Error check lists Relative bearings and the GPS course; nothing with a heading sensor', async () => {
    const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1', Bearing: '40', BrgRef: 'R', Distance: '1' } })).row;
    await wait(500);
    const rep = (await api('/api/qc', {})).report;
    if (!rep.checks.some((c) => c[0] === 'Relative bearings and the GPS course' || c.name === 'Relative bearings and the GPS course')) throw new Error(JSON.stringify(rep.checks).slice(0, 300));
    if (rep.issues.some((i) => i.check === 'Relative bearings and the GPS course' && i.row_id === s.RowID)) throw new Error('warned with a heading sensor');
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
