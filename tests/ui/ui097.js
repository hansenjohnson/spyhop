// 0.97.0: editing a cell doesn't resize the table; Template → Tables → Hidden (a column hidden in the table to
// start with; Columns… shows it on this computer); waypoints out of the data folder; nothing exported or logged
// with no survey open.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui097_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const wait = (ms) => p.waitForTimeout(ms);
  const heads = () => p.locator('#pane-sightings table.grid thead th[data-key]').evaluateAll((ths) => ths.map((t) => t.dataset.key));
  const row = (key) => p.locator(`#tbl-builtin tr[data-key="${key}"]`);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('no survey: the data folder is empty, waypoints go to waypoints/, no raw NMEA log', async () => {
    await api('/api/tab/marks/add', { prefill: { Name: 'WP1' } }); await wait(300);
    if (!fs.existsSync('/tmp/wsrdata/waypoints/waypoints.csv')) throw new Error('no waypoints/waypoints.csv');
    if (fs.existsSync('/tmp/wsrdata/data') && fs.readdirSync('/tmp/wsrdata/data').length) throw new Error('data: ' + fs.readdirSync('/tmp/wsrdata/data'));
    const r = await api('/api/nmea/log', { enabled: true });
    if (r.log?.on) throw new Error('logging with no survey');
    await p.evaluate(() => wsr.showTab('nmea')); await wait(600);
    if (!/no survey is open/.test(await p.textContent('#rawlog-status'))) throw new Error(await p.textContent('#rawlog-status'));
    await api('/api/nmea/log', { enabled: false });
  });

  await step('Template → Tables → Sightings: Hidden for Notes; the table starts without it, Columns… shows it here', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(400);
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings] .tbl-name'); await wait(300);
    const hb = row('Notes').locator('.b-hidden');
    if (await hb.isChecked()) throw new Error('hidden to start with');
    await hb.check(); await p.click('#tables-save'); await wait(1500);
    if (!(await api('/api/survey/start', { name: 'S97', meta: { platform_type: 'Shipboard' } })).ok) throw new Error('start');
    await p.reload(); await wait(2500);
    await p.evaluate(() => wsr.showTab('sightings')); await wait(400);
    if ((await heads()).includes('Notes')) throw new Error('Notes shown');
    if (await p.locator('#showcols-sightings').isVisible()) throw new Error('Show hidden columns for a template default');
    await p.click('#columns-sightings');
    await p.click('#columns-list .col-chip[data-key=Notes]'); await p.click('#columns-show');
    await p.click('.modal button:has-text("Save")'); await wait(600);
    if (!(await heads()).includes('Notes')) throw new Error('not shown by Columns…');
    const lay = (await api('/api/bootstrap')).config.settings.column_layout?.sightings || {};
    if (JSON.stringify(lay.shown) !== '["Notes"]' || (lay.hidden || []).length) throw new Error(JSON.stringify(lay));
  });

  await step('editing a cell keeps every column’s width', async () => {
    for (const sp of ['Fin whale', 'Humpback whale']) await api('/api/tab/sightings/add', { prefill: { Species: sp, Count: '2' } });
    await wait(1200);
    const widths = () => p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => Math.round(t.getBoundingClientRect().width)));
    const tbl = () => p.locator('#pane-sightings table.grid').evaluate((t) => Math.round(t.getBoundingClientRect().width));
    const before = [await widths(), await tbl()];
    for (const key of ['Count', 'Notes', 'Species']) {
      await p.dblclick(`#pane-sightings tbody tr:first-child td[data-key=${key}]`); await wait(300);
      if (!(await p.locator('#pane-sightings td.editing .cell-editor').count())) throw new Error('no editor ' + key);
      const now = [await widths(), await tbl()];
      if (JSON.stringify(now) !== JSON.stringify(before)) throw new Error(`${key}: ${JSON.stringify(before)} → ${JSON.stringify(now)}`);
      if (key === 'Count') await p.locator('#pane-sightings td.editing').screenshot({ path: '/tmp/ui097_edit.png' });
      await p.keyboard.press('Escape'); await wait(200);
    }
    await p.dblclick('#pane-sightings tbody tr:first-child td[data-key=Count]'); await wait(200);
    await p.keyboard.press('Control+A'); await p.keyboard.type('5'); await p.keyboard.press('Enter'); await wait(800);
    const rows = (await api('/api/bootstrap')).tables.sightings.rows;
    if (!rows.some((r) => r.Count === '5')) throw new Error('not saved');
  });

  await step('closed: no exports folder; Export GPX of a route downloads', async () => {
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await wait(500);
    const o = await api('/api/open', { what: 'exports' });
    if (o.ok || !/Open a survey/.test(o.error)) throw new Error(JSON.stringify(o));
    if ((await p.evaluate(() => fetch('/api/plan/gpx', { method: 'POST', body: '{}' }).then((r) => r.status))) !== 404) throw new Error('plan/gpx still there');
    const dirs = fs.readdirSync('/tmp/wsrdata/data');
    if (dirs.join() !== 'S97') throw new Error('data: ' + dirs);
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
