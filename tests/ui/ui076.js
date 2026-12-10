// 0.76.0: Tools → NARWC. Hidden until Settings → General → Export tools → NARWC is ticked (or the template has NARWC
// export settings); the tool's format, options and field mapping; Check with Show; Export (zip and cover sheet).
// Server: bash tests/ui/restart.sh fresh   (a survey is open, with the simulator's track)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui076_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const toolsTabs = () => p.locator('#subtabs button[data-group=tools]').evaluateAll((a) => a.map((x) => x.dataset.tab));
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('Hidden by default: no NARWC in Tools; Settings → General has the Export tools switch', async () => {
    if ((await toolsTabs()).includes('narwc')) throw new Error('shown');
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
    const sec = p.locator('#pane-settings section.settings-sec').filter({ has: p.locator('h3', { hasText: 'Export tools' }) });
    if (!(await sec.count())) throw new Error('no Export tools section');
    if (await p.locator('#export-tool-narwc').isChecked()) throw new Error('on by default');
    if ((await boot()).config.settings.narwc_export !== null) throw new Error('template has settings');
  });

  await step('Ticking it shows Tools → NARWC, with its help, survey, format and field mapping', async () => {
    await p.check('#export-tool-narwc'); await p.waitForTimeout(1500);
    if (!(await toolsTabs()).includes('narwc')) throw new Error('not shown');
    if (JSON.stringify((await boot()).config.settings.export_tools) !== '["narwc"]') throw new Error('not saved');
    await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(800);
    const t = await p.evaluate(() => { const pn = document.getElementById('pane-narwc'); return pn.textContent + [...pn.querySelectorAll('.help-btn')].map((b) => b._help?.textContent || '').join(' '); });   // the help is behind ? buttons
    for (const s of ['NARWC export', 'leg type', 'Field mapping', 'Error check and export', 'New England Aquarium']) if (!t.includes(s)) throw new Error('missing ' + s);
    if (!/Survey: Survey/.test(await p.locator('#narwc-survey').innerText())) throw new Error('open survey not named');   // 0.78: the open survey only
    if ((await p.locator('#narwc-format').inputValue()) !== 'auto') throw new Error('format');
    const sp = await p.locator('select[data-field=SPECCODE]').inputValue();
    if (sp !== 'sightings.Species') throw new Error('species from ' + sp);
    if (await p.locator('.narwc-map td.mono', { hasText: 'LEGNO' }).count()) throw new Error('LEGNO in POP');
  });

  await step('Check: problems listed, Show goes to the row', async () => {
    await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '3', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } });
    await p.waitForTimeout(1100);
    // 0.84: the NARWC check is about the format (a blank IDrel is the rules' and Blank cells'): every behavior, over NARWC's 15
    const beh = (await boot()).config.lists.behaviors.map((x) => x.name).join('; ');
    await api('/api/tab/sightings/add', { prefill: { Species: 'North Atlantic right whale', Count: '2', NumConf: 'Exact', Images: 'Photos', Behaviors: beh } });
    await p.waitForTimeout(600);
    await p.click('#narwc-check'); await p.waitForTimeout(1500);
    if (!/records/.test(await p.locator('#narwc-summary').innerText())) throw new Error('no summary');
    const row = p.locator('.narwc-issues tr', { hasText: 'More than 15 behaviors' }).first();
    if (!(await row.count())) throw new Error('more than 15 behaviors not reported: ' + await p.locator('#pane-narwc').innerText());
    await row.locator('button', { hasText: 'Show' }).click(); await p.waitForTimeout(600);
    if (!(await p.locator('#tabs button[data-tab=sightings].active').count())) throw new Error('not shown');
  });

  await step('Format and options: intermediate shows BLOCK, STRATUM and LEGNO; fixed during a survey (0.77), saved between surveys', async () => {
    await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(500);
    await p.selectOption('#narwc-format', 'intermediate'); await p.waitForTimeout(300);
    if (!(await p.locator('.narwc-map td.mono', { hasText: 'LEGNO' }).count())) throw new Error('no LEGNO');
    if (!/BLOCK/.test(await p.locator('#pane-narwc').innerText())) throw new Error('no BLOCK');
    if (await p.locator('#narwc-save').isEnabled() || !(await p.locator('#narwc-locked').count())) throw new Error('not fixed during the survey');
    await p.fill('#narwc-interval', '60'); await p.locator('#narwc-interval').dispatchEvent('change'); await p.waitForTimeout(200);
    await api('/api/settings', { updates: { narwc_export: await p.evaluate(() => wsr.narwcTool.draft) } }).then(() => null);
    const before = (await boot()).config.settings.narwc_export;
    if (before && before.format === 'intermediate') throw new Error('changed during the survey');
    await api('/api/survey/end', {}); await p.waitForTimeout(800); await api('/api/survey/close', {}); await p.waitForTimeout(800);   // 0.92: the template is locked while it's open
    await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(500);
    await p.selectOption('#narwc-format', 'intermediate'); await p.fill('#narwc-interval', '60'); await p.locator('#narwc-interval').dispatchEvent('change'); await p.waitForTimeout(300);
    await p.click('#narwc-save'); await p.waitForTimeout(1200);
    const st = (await boot()).config.settings.narwc_export;
    if (!st || st.format !== 'intermediate' || st.fix_interval !== 60) throw new Error(JSON.stringify(st));
    await p.screenshot({ path: '/tmp/ui076_tool.png' });
    await api('/api/survey/open', { prefix: 'Survey' }); await p.waitForTimeout(1200);   // 0.92: reopened to export it
  });

  await step('Export…: asks where to save (here a stand-in for the Save dialog), a copy in exports, Show the report', async () => {
    await p.evaluate(() => { window._saved = null; window.showSaveFilePicker = async (o) => ({ name: o.suggestedName, createWritable: async () => ({ write: async (b) => { window._saved = b.size || b.byteLength || 1; }, close: async () => {} }) }); });
    await p.click('#narwc-export'); await p.waitForTimeout(2500);
    const box = p.locator('#narwc-exported');
    if (!(await box.count())) throw new Error('no result');
    if (!/Saved as .*_narwc_intermediate\.zip/.test(await box.innerText()) || !(await p.evaluate(() => window._saved))) throw new Error(await box.innerText());
    const href = await box.locator('a').first().getAttribute('href');
    if ((await p.evaluate((u) => fetch(u).then((r) => r.status), href)) !== 200) throw new Error('copy not downloadable');
    const [w] = await Promise.all([p.context().waitForEvent('page'), box.locator('button', { hasText: 'Show the report' }).click()]);
    await w.waitForLoadState(); if (!/NARWC export report/.test(await w.content())) throw new Error('report');
    await w.close();
  });

  await step('Unticking the switch hides the tool, even with the template’s NARWC settings (0.81)', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
    await p.uncheck('#export-tool-narwc'); await p.waitForTimeout(1500);
    if ((await toolsTabs()).includes('narwc')) throw new Error('still shown');
    if (!(await boot()).config.settings.narwc_export) throw new Error('settings lost');
  });

  if (errs.length) { fails++; console.log('FAIL  page errors', errs.slice(0, 5).join(' | ')); }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
})();
