// 0.71.0: the Photos preset (position recorded but hidden), the offered rule (a sighting with images needs an Photos
// row), Settings → Rules with the template's tables and "linked rows" counts, and the Error check using them.
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui071_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await p.evaluate(() => { try { localStorage.removeItem('wsr.photosRuleAsked'); } catch {} });
  await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

  await step('the Photos preset: its columns, position hidden by default; saving offers the rule', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
    await p.selectOption('#tables-preset', 'photos'); await p.click('#tables-add-preset'); await p.waitForTimeout(400);
    const keys = await p.locator('#tbl-columns tr input[type=text]:first-child').evaluateAll((xs) => xs.map((x) => x.value));
    for (const k of ['SigNo', 'Camera', 'FrameStart', 'FrameEnd', 'ImageCode', 'Photographer']) if (!keys.includes(k)) throw new Error(`${k} missing: ${keys}`);
    for (const k of ['PlatformLat', 'PlatformLon']) if (!(await p.isChecked(`#tbl-columns tr.tbl-std-row[data-key=${k}] .tbl-std-hidden`))) throw new Error(`${k} not hidden`);   // 0.98: the Hidden ticks
    await p.click('#tables-save'); await p.waitForTimeout(1500);
    if (!/Add a rule for Photos/.test(await p.locator('.modal').textContent())) throw new Error('no offer');
    await p.click('.modal-buttons button:has-text("Add the rule")'); await p.waitForTimeout(1000);
    const rules = (await boot()).config.rules;
    if (!rules.some((r) => r.then.some((c) => c.column === '@photos'))) throw new Error(JSON.stringify(rules));
  });

  await step('Settings → Rules: the Photos rule reads in words; rules can be made for the template’s tables', async () => {
    await p.evaluate(() => wsr.showTab('rules')); await p.waitForTimeout(400);
    const card = p.locator('#pane-rules .rule-card').last();
    const sent = await card.locator('.rule-sentence').textContent();
    if (!/Photos rows linked to it ≥ 1/.test(sent)) throw new Error(sent);
    const tabs = await p.locator('#rules-add-table option').evaluateAll((os) => os.map((o) => o.value));
    if (!tabs.includes('photos') || !tabs.includes('other_events')) throw new Error(tabs.join('|'));
    await p.selectOption('#rules-add-table', 'photos'); await p.click('#btn-rules-add'); await p.waitForTimeout(300);
    const nc = p.locator('#pane-rules .rule-card').last();
    if (await nc.locator('select.rule-table').inputValue() !== 'photos') throw new Error('table');
    const cols = await nc.locator('select.rule-col').first().locator('option').allTextContents();
    if (!cols.includes('Last frame') || !cols.includes('Camera')) throw new Error(cols.join('|'));
    await nc.locator('.rule-side').nth(0).locator('select.rule-col').selectOption('FrameStart');
    await p.waitForTimeout(150);
    await p.locator('#pane-rules .rule-card').last().locator('.rule-side').nth(0).locator('.rule-value').fill('0');
    await p.locator('#pane-rules .rule-card').last().locator('.rule-side').nth(1).locator('select.rule-col').selectOption('FrameEnd');
    await p.waitForTimeout(150);
    await p.locator('#pane-rules .rule-card').last().locator('.rule-side').nth(1).locator('.rule-value').fill('[FrameStart]');
    await p.click('#btn-rules-save'); await p.waitForTimeout(1000);
    const r = (await boot()).config.rules.at(-1);
    if (r.table !== 'photos' || r.then[0].value !== '[FrameStart]') throw new Error(JSON.stringify(r));
  });

  await step('in a survey: Photos hides Lat/Lon; the Error check wants an Photos row; adding one from the sighting clears it', async () => {
    await api('/api/survey/start', { name: 'I71', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
    const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1', Images: 'Photos' } })).row;
    await p.reload(); await p.waitForTimeout(2500);
    await p.evaluate(() => wsr.showTab('photos')); await p.waitForTimeout(300);
    const hk = await p.locator('#pane-photos thead th[data-key]').evaluateAll((ths) => ths.map((t) => t.dataset.key));
    if (hk.includes('PlatformLat') || !hk.includes('SigNo')) throw new Error(hk.join('|'));
    let q = await api('/api/qc', {});
    if (!q.report.issues.some((i) => i.check === 'Rules' && i.row_id === s.RowID && /no Photos row/.test(i.message))) throw new Error('no issue');
    await p.evaluate((id) => wsr.selectRow('sightings', id), s.RowID); await p.waitForTimeout(300);
    await p.evaluate(() => wsr.showTab('photos')); await p.waitForTimeout(200);
    await p.click('#pane-photos .toolbar button.primary'); await p.waitForTimeout(800);
    const im = (await boot()).tables.photos.rows;
    if (im.length !== 1 || String(im[0].SigNo) !== String(s.SightNo)) throw new Error(JSON.stringify(im));
    q = await api('/api/qc', {});
    if (q.report.issues.some((i) => i.check === 'Rules')) throw new Error(JSON.stringify(q.report.issues.filter((i) => i.check === 'Rules')));
  });

  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
