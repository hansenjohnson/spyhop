// 0.93.0: a table's number prefix (D → D1, saved as 1) in the table, the Log and link chips; no Skip option for a
// table's own columns; Map column and Map by default as two checkboxes (no "On the map" heading, no Map from).
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui093_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  const wait = (ms) => p.waitForTimeout(ms);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('Survey → Tables: Drones comes with the prefix D; no Skip; the map checkboxes sit with the others', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
    for (const k of ['drones', 'blow']) {
      await p.selectOption('#tables-preset', k); await p.click('#tables-add-preset'); await wait(600);
      if (await p.locator('.modal').count()) { await p.locator('.modal button').last().click(); await wait(400); }
    }
    await p.click('#pane-tablesconfig .tbl-item[data-key=drones] .tbl-name'); await wait(300);
    if (await p.locator('#tbl-prefix').inputValue() !== 'D') throw new Error('prefix ' + await p.locator('#tbl-prefix').inputValue());
    if (await p.locator('#tbl-columns label:has-text("Skip")').count()) throw new Error('Skip still offered');
    if (await p.locator('#pane-tablesconfig h4:text-is("On the map")').count()) throw new Error('heading still there');
    if (!(await p.locator('.checks #tbl-map-col').isChecked()) || !(await p.locator('.checks #tbl-map-default').isChecked())) throw new Error('map boxes');
    await p.locator('.tbl-form').screenshot({ path: '/tmp/ui093_table.png' });
    await p.click('#tables-save'); await wait(1500);
    const t = (await boot()).config.tables.find((x) => x.key === 'drones');
    if (t.number.prefix !== 'D') throw new Error(JSON.stringify(t.number));
  });

  await api('/api/survey/start', { name: 'S93', meta: { platform_type: 'Shipboard', platform_name: 'V' } });
  await wait(2500);

  await step('A drone flight is D1 in Drones and in the Log (saved as 1); a link typed D1 shows a D1 chip', async () => {
    const d = (await api('/api/tab/drones/add', { prefill: { Aircraft: 'Other' } })).row;
    if (d.Flight !== '1') throw new Error('saved ' + d.Flight);
    await p.evaluate(() => wsr.showTab('drones')); await wait(500);
    const cell = await p.locator('#pane-drones tbody tr').first().locator('td').nth(1).innerText();
    if (cell.trim() !== 'D1') throw new Error('cell ' + cell);
    const nos = await p.evaluate(() => (wsr.S.tables.events?.rows || []).map((r) => r.EventNo));
    if (!nos.includes('D1')) throw new Error('Log No ' + nos.join(','));
    const bl = (await api('/api/tab/blow/add', { prefill: {} })).row;
    const r = await api('/api/tab/blow/edit', { id: bl.RowID, updates: { Flight: 'D1' } });
    if ((r.row || {}).Flight !== '1') throw new Error(JSON.stringify(r).slice(0, 200));
    await p.evaluate(() => wsr.showTab('blow')); await wait(600);
    const chip = await p.locator('#pane-blow .link-chip').first().innerText();
    if (!/^D1 · /.test(chip)) throw new Error('chip ' + chip);
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
