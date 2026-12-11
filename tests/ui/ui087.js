// 0.87.0: Survey → Current: the buttons above the survey details; a behavior with a comma in its name; Survey →
// Templates: no Download, and Select lined up in every row; the number column (SigNo, a table's ID) in place of #;
// a new table's number column is ID; Settings → Backups advises an external drive.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui087_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const wait = (ms) => p.waitForTimeout(ms);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  // a behavior with a comma (lists are fixed during a survey: added first)
  const list = (await api('/api/bootstrap')).config.lists.behaviors;
  await api('/api/config/list', { list: 'behaviors', rows: [...list, { name: 'Logging, resting', code: 'LR', definition: 'Lying still at the surface.' }] });
  await api('/api/survey/start', { name: 'S87', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org' } });
  await wait(2500);

  await step('Survey → Current: the buttons come before the survey details', async () => {
    await p.evaluate(() => wsr.showTab('survey')); await wait(500);
    const yb = (await p.locator('#survey-buttons').boundingBox()).y;
    const yd = (await p.locator('#pane-survey h4:has-text("Survey details")').boundingBox()).y;
    const yt = (await p.locator('#pane-survey table.kv').boundingBox()).y;
    if (!(yb < yt && yb < yd)) throw new Error(`${yb} ${yt} ${yd}`);
  });

  await step('A behavior whose name has a comma stays one behavior', async () => {
    const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } })).row;
    await wait(500);
    await p.evaluate((id) => { wsr.showTab('sightings'); wsr.grids.sightings.select(id, 'Behaviors'); }, s.RowID); await wait(300);
    await p.keyboard.press('Enter'); await wait(400);
    await p.locator('.ms-list [role=option]:has-text("Logging, resting")').click(); await wait(200);
    await p.keyboard.press('Enter'); await wait(800);
    const r = (await api('/api/bootstrap')).tables.sightings.rows.find((x) => x.RowID === s.RowID);
    if (r.Behaviors !== 'Logging, resting') throw new Error(JSON.stringify(r.Behaviors));
  });

  await step('Every table has # (0.90; 0.87–0.89: the number column took its place), then its number column', async () => {
    const heads = (tab) => p.evaluate((t) => [...wsr.grids[t].wrap.querySelectorAll('thead th')].slice(0, 2).map((x) => x.textContent.trim()), tab);
    for (const [tab, no] of [['sightings', 'SigNo'], ['effort', 'EffNo'], ['other_events', 'No']]) {
      const h = await heads(tab);
      if (h[0] !== '#' || h[1] !== no) throw new Error(`${tab}: ${h.join(' | ')}`);
    }
  });

  await step('Template → Tables: a new table’s number column is No (0.94; 0.87–0.93: ID)', async () => {
    await api('/api/survey/end', {}); await wait(1500); await api('/api/survey/close', {}); await p.waitForTimeout(1500);   // 0.92: the template is locked while it's open
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
    await p.click('#tables-add-blank'); await wait(400);
    if (await p.locator('#tbl-numcol').inputValue() !== 'No') throw new Error(await p.locator('#tbl-numcol').inputValue());
    await p.click('#pane-tablesconfig button:has-text("Revert")').catch(() => {});
  });

  await step('Template → Current: no Download; Select lines up in every row', async () => {
    await api('/api/templates/save', { name: 'One', by: 'T', notes: 'x', identity: { version: '1.0' } });
    await api('/api/templates/save', { name: 'Two', by: 'T', notes: 'x', identity: { version: '1.0' } });
    await p.evaluate(() => { wsr.showTab('templates'); wsr.loadTemplates(); }); await wait(1200);
    if (await p.locator('#tpl-list a:has-text("Download")').count()) throw new Error('Download still there');
    const xs = await p.locator('#tpl-list .tpl-use').evaluateAll((a) => a.map((x) => Math.round(x.getBoundingClientRect().left)));
    if (xs.length < 2 || new Set(xs).size !== 1) throw new Error(xs.join(','));
    const cells = await p.locator('#tpl-list tbody tr').evaluateAll((rs) => rs.map((r) => r.children.length));
    if (new Set(cells).size !== 1) throw new Error('cells ' + cells.join(','));
    await p.locator('#tpl-list').screenshot({ path: '/tmp/ui087_templates.png' });
  });

  await step('Settings → Backups advises an external drive', async () => {
    await p.evaluate(() => wsr.showTab('backups')); await wait(800);
    if (!/external hard drive/.test(await p.locator('#bk-drive-advice').innerText())) throw new Error('no advice');
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
