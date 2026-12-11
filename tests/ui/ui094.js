// 0.94.0: row identifiers (No 1, 2, 3… in the table, drones_1 outside it; typed ones like 1B; the prefix follows the
// key), NA in any cell (a fixed list too), Glare None → Gref NA, # in Columns… (hide, move), and one template lock
// note whether the survey is under way or has ended.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui094_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  const wait = (ms) => p.waitForTimeout(ms);
  const LOCK = 'The template is locked while a survey is open: close the survey (Survey → Close Survey…) to change it.';
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('Template → Tables: No and the prefix drones_ by default; a blank table’s prefix follows its key', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
    for (const k of ['drones', 'blow']) {
      await p.selectOption('#tables-preset', k); await p.click('#tables-add-preset'); await wait(600);
      if (await p.locator('.modal').count()) { await p.locator('.modal button').last().click(); await wait(400); }
    }
    await p.click('#pane-tablesconfig .tbl-item[data-key=drones] .tbl-name'); await wait(300);
    if (await p.locator('#tbl-numcol').inputValue() !== 'No' || await p.locator('#tbl-prefix').inputValue() !== 'drones_') throw new Error('defaults');
    await p.click('#tables-add-blank'); await wait(400);
    await p.fill('#tbl-key', 'casts2'); await wait(200);
    if (await p.locator('#tbl-prefix').inputValue() !== 'casts2_') throw new Error('prefix ' + await p.locator('#tbl-prefix').inputValue());
    await p.locator('.tbl-form').screenshot({ path: '/tmp/ui094_table.png' });
    await p.click('#tables-save'); await wait(1500);
    const t = (await boot()).config.tables.find((x) => x.key === 'casts2');
    if (!t || t.number.prefix !== 'casts2_' || t.number.column !== 'No') throw new Error(JSON.stringify(t?.number));
  });

  await api('/api/survey/start', { name: 'S94', meta: { platform_type: 'Shipboard', platform_name: 'V' } });
  await wait(2500);

  await step('A flight is 1 in Drones; typed as 1B, a Blow link to drones_1B shows “drones_1B · hh:mm”', async () => {
    const d = (await api('/api/tab/drones/add', { prefill: { Aircraft: 'Other' } })).row;
    await p.evaluate(() => wsr.showTab('drones')); await wait(500);
    const cell = () => p.locator('#pane-drones tbody tr').first().locator('td[data-key=No]').innerText();
    if ((await cell()).trim() !== '1') throw new Error('cell ' + await cell());
    await p.dblclick('#pane-drones tbody tr:first-child td[data-key=No]'); await wait(300);
    await p.keyboard.press('Control+A'); await p.keyboard.type('1B'); await p.keyboard.press('Enter'); await wait(500);
    if (await p.locator('.modal').count()) { await p.locator('.modal button.primary').click(); await wait(600); }
    if ((await cell()).trim() !== '1B') throw new Error('typed ' + await cell());
    const nos = await p.evaluate(() => (wsr.S.tables.events?.rows || []).map((r) => r.EventNo));
    if (!nos.includes('drones_1B')) throw new Error('Log ' + nos.join(','));
    const bl = (await api('/api/tab/blow/add', { prefill: {} })).row;
    const r = await api('/api/tab/blow/edit', { id: bl.RowID, updates: { Flight: 'drones_1B' } });
    if ((r.row || {}).Flight !== '1B') throw new Error(JSON.stringify(r).slice(0, 200));
    await p.evaluate(() => wsr.showTab('blow')); await wait(600);
    const chip = (await p.locator('#pane-blow .link-chip').first().innerText()).trim();
    if (!/^drones_1B · \d\d:\d\d$/.test(chip)) throw new Error('chip ' + chip);
    const n2 = (await api('/api/tab/drones/add', { prefill: { Aircraft: 'Other' } })).row.No;
    if (n2 !== '2') throw new Error('next ' + n2);
    void d;
  });

  await step('NA in a fixed list’s cell (Sea state), typed in the table; Glare None makes Gref NA', async () => {
    const e = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } })).row;
    await p.evaluate(() => wsr.showTab('effort')); await wait(500);
    const td = `#pane-effort tbody tr[data-id="${e.RowID}"] td[data-key=SeaState]`;
    await p.click(td); await p.keyboard.type('na'); await p.keyboard.press('Enter'); await wait(800);
    const v = (await boot()).tables.effort.rows.find((x) => x.RowID === e.RowID).SeaState;
    if (v !== 'NA') throw new Error('SeaState ' + v);
    const g = (await api('/api/tab/effort/edit', { id: e.RowID, updates: { Glare: 'None' } })).row;
    if ([g.GlareStart, g.GlareEnd, g.GlareRef].join() !== 'NA,NA,NA') throw new Error([g.GlareStart, g.GlareEnd, g.GlareRef].join());
  });

  await step('Columns…: # is a column: hidden, then moved after the third column', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await wait(400);
    await p.click('#columns-sightings'); await wait(400);
    const first = await p.locator('#columns-list .col-chip').first().getAttribute('data-key');
    if (first !== '#') throw new Error('first chip ' + first);
    await p.click('#columns-list .col-chip[data-key="#"]'); await p.click('#columns-hide');
    await p.locator('.modal').screenshot({ path: '/tmp/ui094_columns.png' });
    await p.click('.modal button:has-text("Save")'); await wait(600);
    if (await p.locator('#pane-sightings th.rownum').count()) throw new Error('# still shown');
    await p.click('#columns-sightings'); await wait(400);
    await p.click('#columns-list .col-chip[data-key="#"]'); await p.click('#columns-show');
    for (let i = 0; i < 3; i++) await p.click('#columns-right');
    await p.click('.modal button:has-text("Save")'); await wait(600);
    const heads = await p.locator('#pane-sightings thead th').allTextContents();
    if (heads[3].trim() !== '#') throw new Error(heads.slice(0, 5).join('|'));
    if (await p.locator('#pane-sightings th.rownum.sticky').count()) throw new Error('sticky while moved');
  });

  await step('One lock note, during the survey and after its End (with 🔒 on the tabs)', async () => {
    const note = async (tab, id) => { await p.evaluate((t) => wsr.showTab(t), tab); await wait(400); return (await p.locator(`#${id}`).innerText()).trim(); };
    const ids = [['tablesconfig', 'tables-locked'], ['dropdowns', 'dd-locked'], ['templates', 'tpl-locked'], ['datacollection', 'dc-locked']];
    const during = [];
    for (const [t, id] of ids) during.push(await note(t, id));
    await api('/api/survey/end', {}); await wait(1500);
    const after = [];
    for (const [t, id] of ids) after.push(await note(t, id));
    for (const x of [...during, ...after]) if (!x.startsWith('🔒') || !x.includes(LOCK)) throw new Error(x);
    if (during.join('|') !== after.join('|')) throw new Error('differs: ' + during.join('|') + ' / ' + after.join('|'));
    const locks = await p.locator('#subtabs button.tpl-tab.locked').count();
    if (locks !== 5) throw new Error(`${locks} locked tabs`);      // 0.96: + Online
    if (await p.locator('#tpl-banner').count()) throw new Error('the old banner');
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(300);
    await p.locator('#pane-tablesconfig').screenshot({ path: '/tmp/ui094_lock.png' });
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
