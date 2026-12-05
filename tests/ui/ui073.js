// 0.73.0: the team's own drop-down lists (Survey → Dropdowns → + New list) used by a table's choice column;
// Enter / Space on an empty Now cell; Links to resights in Settings → General; Rules before Error check;
// the summary's map without OpenStreetMap or a Sighting lines layer.
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui073_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

  await step('Tools: Rules before Error check; Links to resights in Settings → General', async () => {
    const tools = await p.locator('#subtabs button[data-group=tools]').allTextContents();
    if (tools.indexOf('Error check') !== tools.indexOf('Rules') + 1) throw new Error(tools.join('|'));
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
    if (!(await p.locator('#settings-link-resights').count())) throw new Error('not in General');
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
    if (await p.locator('#tables-link-resights').count()) throw new Error('still in Tables');
  });

  await step('Dropdowns: + New list makes a list of our own; add entries and save', async () => {
    await p.evaluate(() => { wsr.ddTab = 'species'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(300);
    await p.click('#btn-dd-new-list'); await p.waitForTimeout(300);
    await p.fill('.modal input', 'Cameras'); await p.click('.modal-buttons button:has-text("Create")'); await p.waitForTimeout(1500);
    if (!(await p.locator('#dd-tabs button.active[data-list=cameras]').count())) throw new Error('not shown');
    for (const n of ['Nikon D850', 'Canon R5']) {
      await p.click('#pane-dropdowns button:has-text("Add entry")'); await p.waitForTimeout(200);
      const rows = p.locator('#pane-dropdowns tbody tr');
      // the new row goes at the end (after Other)
      await rows.last().locator('input[data-col=name]').fill(n);
    }
    await p.click('#btn-dd-save'); await p.waitForTimeout(1200);
    const l = (await boot()).config.lists.cameras.map((r) => r.name);
    if (!l.includes('Nikon D850') || !l.includes('Canon R5') || !l.includes('Other')) throw new Error(l.join('|'));
    await p.click('#btn-dd-rename-list');
    await p.fill('.modal input', 'Camera bodies'); await p.click('.modal-buttons button:has-text("Rename")'); await p.waitForTimeout(1200);
    if ((await boot()).config.custom_lists[0].label !== 'Camera bodies') throw new Error('rename');
  });

  await step('Tables: a choice column uses the list (Dropdowns: Camera bodies); deleting a list in use is refused', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
    for (const k of ['imagery', 'drones']) { await p.selectOption('#tables-preset', k); await p.click('#tables-add-preset'); await p.waitForTimeout(400); }
    await p.click('#pane-tablesconfig .tbl-item:has-text("Imagery")'); await p.waitForTimeout(300);
    const row = p.locator('#tbl-columns tbody tr', { has: p.locator('input[value=Camera]') });
    const from = row.locator('select').nth(1);
    const opts = await from.locator('option').allTextContents();
    if (!opts.includes('Dropdowns: Camera bodies')) throw new Error(opts.join('|'));
    await from.selectOption('cameras'); await p.waitForTimeout(200);
    await p.click('#tables-save'); await p.waitForTimeout(1500);
    if (await p.locator('.modal').count()) await p.click('.modal-buttons button:has-text("No thanks")');
    const cam = (await boot()).config.tables.find((t) => t.key === 'imagery').columns.find((c) => c.key === 'Camera');
    if (cam.list !== 'cameras') throw new Error(JSON.stringify(cam));
    await p.evaluate(() => { wsr.ddTab = 'cameras'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(400);
    if (!/Imagery → Camera/.test(await p.locator('#pane-dropdowns').innerText())) throw new Error('used by');
    await p.click('#btn-dd-delete-list'); await p.click('.modal-buttons button:has-text("Delete")'); await p.waitForTimeout(1200);
    if (!(await boot()).config.custom_lists.length) throw new Error('deleted although in use');
  });

  await step('in a survey: the Camera drop-down offers the list', async () => {
    await api('/api/survey/start', { name: 'S73', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
    const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1' } })).row;
    await p.reload(); await p.waitForTimeout(2500);
    await p.evaluate((id) => wsr.selectRow('sightings', id), s.RowID); await p.waitForTimeout(300);
    await p.evaluate(() => wsr.showTab('imagery')); await p.waitForTimeout(300);
    await p.click('#pane-imagery .toolbar button.primary'); await p.waitForTimeout(800);
    await p.click('#pane-imagery tbody tr:first-child td[data-key=Camera]'); await p.keyboard.press('Enter'); await p.waitForTimeout(300);
    const items = await p.locator('.dd-list .dd-item, .dropdown .dd-item, .cell-dropdown li, .dd-list li').allInnerTexts().catch(() => []);
    await p.keyboard.press('Escape');
    if (!items.some((t) => /Canon R5/.test(t))) throw new Error(items.join('|'));
  });

  await step('Enter on an empty Now cell gives it the time; Enter again edits it; erased, the Now button is back', async () => {
    await p.evaluate(() => wsr.showTab('drones')); await p.waitForTimeout(300);
    await p.click('#pane-drones .toolbar button.primary'); await p.waitForTimeout(800);
    const cell = () => p.locator('#pane-drones tbody tr:first-child td[data-key=Land]');
    if (!(await cell().locator('.now-btn').count())) throw new Error('no Now button');
    await cell().click({ position: { x: 4, y: 4 } }); await p.waitForTimeout(200);
    await p.keyboard.press('Enter'); await p.waitForTimeout(800);
    const v1 = (await boot()).tables.drones.rows[0].Land;
    if (!v1 || await cell().locator('.now-btn').count()) throw new Error('not set: ' + v1);
    await p.keyboard.press('Enter'); await p.waitForTimeout(300);
    if (!(await p.locator('#pane-drones .cell-editor').count())) throw new Error('no editor');
    await p.locator('#pane-drones .cell-editor').fill(''); await p.keyboard.press('Enter'); await p.waitForTimeout(800);
    if ((await boot()).tables.drones.rows[0].Land || !(await cell().locator('.now-btn').count())) throw new Error('not blank again');
    await cell().click({ position: { x: 4, y: 4 } }); await p.keyboard.press(' '); await p.waitForTimeout(800);
    if (!(await boot()).tables.drones.rows[0].Land) throw new Error('Space');
  });

  await step('the summary’s map: no OpenStreetMap, no Sighting lines layer', async () => {
    await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(800);     // the Summary drawn first, as Save as HTML does
    const html = await p.evaluate(async () => (await import('/static/js/summary_html.js')).buildSummaryHtml(wsr));
    if (/tile\.openstreetmap|OpenStreetMap \(online\)|'Sighting lines'/.test(html)) throw new Error('still there');
    if (!/Esri Ocean/.test(html)) throw new Error('no Esri');
  });

  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
