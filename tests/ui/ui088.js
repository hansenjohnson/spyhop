// 0.88.0: Template → Tables: a Status box on every column (Required ones greyed); the Log (was Event log) and no
// "+ Column from the event tables"; references blank until a value; VesHdg hidden in Sightings and Effort, not in the
// template's tables; yes/no columns hold yes/no; rules can be dragged; Entries without a code; NARWC: the format
// suggested by the data.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui088_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  const wait = (ms) => p.waitForTimeout(ms);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('Template → Tables: every column has a Status box; Required ones ticked and greyed', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(600);
    await p.click('.tbl-item.builtin-tab[data-key=sightings] .tbl-name'); await wait(400);
    const boxes = await p.locator('#pane-tablesconfig input.b-on').evaluateAll((xs) => xs.map((x) => [x.checked, x.disabled, x.closest('label').classList.contains('dim')]));
    const core = boxes.filter((x) => x[2]);
    if (boxes.length < 15 || !core.length || core.some((x) => !x[0] || !x[1])) throw new Error(JSON.stringify(boxes));
    if (!boxes.some((x) => !x[2] && !x[1])) throw new Error('no box to switch off');
    await p.locator('#pane-tablesconfig .tbl-form, #pane-tablesconfig').first().screenshot({ path: '/tmp/ui088_status.png' });
  });

  await step('The Log (was Event log): its name in Template → Tables, no "+ Column from the event tables"', async () => {
    const names = await p.locator('#pane-tablesconfig .tbl-item .tbl-name').allInnerTexts();
    if (!names.some((n) => /^Log\b/.test(n)) || names.some((n) => /Event log/.test(n))) throw new Error(names.join(' | '));
    await p.click('.tbl-item.builtin-tab[data-key=events] .tbl-name'); await wait(400);
    if (await p.locator('#pane-tablesconfig button:has-text("Column from the event tables")').count()) throw new Error('button still there');
    if (/Event log/.test(await p.locator('#pane-settings, body').first().innerText())) throw new Error('Event log somewhere');
  });

  await step('Rules: dragged by the ⠿ handle, which doesn’t open the rule', async () => {
    await p.evaluate(() => wsr.showTab('rules')); await wait(500);
    for (let i = 0; i < 2; i++) { await p.click('#btn-rules-add'); await wait(300); }
    await p.evaluate(() => { wsr.rulesOpen = new Set(); wsr.renderRules(); }); await wait(300);
    const cards = p.locator('#pane-rules .rule-card');
    const n = await cards.count();
    if (n < 2) throw new Error('rules: ' + n);
    await p.evaluate(() => { const d = wsr.rulesDraft || wsr.S.config.rules; d[0].message = 'FIRST'; wsr.renderRules(); }).catch(() => {});
    await wait(300);
    const before = await cards.first().locator('.rule-desc').innerText();
    const h = cards.first().locator('.drag-handle');
    await h.click(); await wait(200);
    if (await cards.first().getAttribute('open') !== null) throw new Error('the handle opened the rule');
    const hb = await h.boundingBox(), lb = await cards.nth(1).boundingBox();
    await p.mouse.move(hb.x + hb.width / 2, hb.y + hb.height / 2); await p.mouse.down();
    await p.mouse.move(hb.x + hb.width / 2, lb.y + lb.height - 2, { steps: 8 }); await p.mouse.up(); await wait(400);
    const after = await cards.nth(1).locator('.rule-desc').innerText();
    if (after !== before) throw new Error(`not moved: ${before} / ${await cards.first().locator('.rule-desc').innerText()} / ${after}`);
    await p.click('#pane-rules button:has-text("Revert")').catch(() => {});
    await p.evaluate(() => { wsr.rulesDraft = null; wsr.renderRules(); });
  });

  // a template table with a yes/no column, then a survey
  const tabs = (await boot()).config.tables || [];
  await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
  await p.selectOption('#tables-preset', 'drones'); await p.click('#tables-add-preset'); await wait(600);
  const modalBtn = p.locator('.modal button').last();
  if (await modalBtn.count()) { await modalBtn.click(); await wait(400); }
  await p.click('#pane-tablesconfig button:has-text("Save")'); await wait(1500);
  await api('/api/survey/start', { name: 'S88', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org', survey_notes: 'Calm.' } });
  await wait(2500);

  await step('Sightings: Ref and Unit blank on a new row, filled once Bearing and Dist are typed', async () => {
    const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } })).row;
    if (s.BrgRef !== '' || s.DistUnit !== '' || s.AnHeadRef !== '') throw new Error(JSON.stringify([s.BrgRef, s.DistUnit, s.AnHeadRef]));
    await api('/api/tab/sightings/edit', { id: s.RowID, updates: { Bearing: '40', Distance: '1.5' } });
    const r = (await boot()).tables.sightings.rows.find((x) => x.RowID === s.RowID);
    if (!r.BrgRef || r.DistUnit !== 'nm') throw new Error(JSON.stringify([r.BrgRef, r.DistUnit]));
    const e = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', Glare: 'None' } })).row;
    if (e.GlareRef !== 'NA') throw new Error('Gref ' + e.GlareRef);      // 0.94: Glare None → Gref NA
    if (e.VesHdg === undefined) throw new Error('Effort has no VesHdg');
  });

  await step('Drones: no VesHdg; Calibration (yes/no) holds no, then yes', async () => {
    const d = (await api('/api/tab/drones/add', { prefill: {} })).row;
    if (!d) throw new Error('no Drones table');
    if ('VesHdg' in d) throw new Error('VesHdg in Drones');
    if (d.Calibration !== 'no') throw new Error('Calibration ' + d.Calibration);
    await p.evaluate((id) => { wsr.showTab('drones'); wsr.grids.drones.select(id, 'Calibration'); }, d.RowID); await wait(300);
    await p.keyboard.press(' '); await wait(800);
    const r = (await boot()).tables.drones.rows.find((x) => x.RowID === d.RowID);
    if (r.Calibration !== 'yes') throw new Error('after a click: ' + r.Calibration);
  });

  await step('VesHdg: hidden in Sightings and Effort, offered by Columns…', async () => {
    const st = await p.evaluate(() => ['sightings', 'effort'].map((t) => {
      const g = wsr.grids[t];
      return [g.visibleCols().some((c) => c.key === 'VesHdg'), g.orderedCols().some((c) => c.key === 'VesHdg')];
    }));
    if (JSON.stringify(st) !== '[[false,true],[false,true]]') throw new Error(JSON.stringify(st));
  });

  await step('Error check: Entries without a code (Other), no duplicate events', async () => {
    await api('/api/tab/sightings/add', { prefill: { Species: 'Other', Count: '1' } }); await wait(400);
    const issues = (await api('/api/qc', {})).report.issues;
    if (!issues.some((i) => i.check === 'Entries without a code' && i.column === 'Species')) throw new Error(issues.map((i) => i.check).join(', '));
    if (issues.some((i) => i.check === 'No duplicate records' && i.tab !== 'sightings')) throw new Error('an event duplicate');
  });

  await step('NARWC: the format suggested by the data, with why', async () => {
    // 0.96: the export tools are the template's (Configuration, locked while a survey is open): close, switch on, reopen
    const sv = (await p.evaluate(() => wsr.S.survey.prefix));
    await p.evaluate(() => fetch('/api/survey/close', { method: 'POST', body: '{}' })); await wait(1000);
    await p.evaluate(() => fetch('/api/settings', { method: 'POST', body: JSON.stringify({ updates: { export_tools: ['narwc'] } }) })); await wait(500);
    await p.evaluate((x) => fetch('/api/survey/open', { method: 'POST', body: JSON.stringify({ prefix: x }) }), sv);
    await p.reload(); await wait(2500);
    await p.evaluate(() => wsr.showTab('narwc')); await wait(1200);
    if ((await p.locator('#narwc-format').inputValue()) !== 'auto') throw new Error('not auto');
    const opt = await p.locator('#narwc-format option[value=auto]').innerText();
    if (!/Suggested by the data: POP/.test(opt)) throw new Error(opt);
    if (!/no Effort entry is on a survey line/.test(await p.locator('#narwc-suggested').innerText())) throw new Error('no reason');
    await p.locator('#pane-narwc section').first().screenshot({ path: '/tmp/ui088_narwc.png' });
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  void tabs;
  await b.close();
})();
