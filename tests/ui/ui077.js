// 0.77.0: the NARWC POP template, the template check (save, Start New Survey, Tools → NARWC → Template), the export
// settings fixed during a survey, Error check's NARWC group, Tools → Resights → Combined values, the export.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui077_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const toolsTabs = () => p.locator('#subtabs button[data-group=tools]').evaluateAll((a) => a.map((x) => x.dataset.tab));
  fs.mkdirSync('/tmp/wsrdata/templates/saved', { recursive: true });
  fs.copyFileSync(require('path').join(__dirname, '..', 'data', 'narwc', 'narwc-pop.spyhop-template.zip'), '/tmp/wsrdata/templates/saved/narwc-pop.spyhop-template.zip');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  let cloudItem;

  await step('Using the NARWC POP template shows Tools → NARWC; its template check is clean', async () => {
    if ((await toolsTabs()).includes('narwc')) throw new Error('shown before');
    const chk = await api('/api/templates/check', { template: 'narwc-pop.spyhop-template.zip' });
    if (!chk.ok) throw new Error(JSON.stringify(chk).slice(0, 300));
    const use = await api('/api/templates/use', { token: chk.token });
    if (!use.ok) throw new Error(JSON.stringify(use).slice(0, 300));
    await p.reload(); await p.waitForTimeout(2500);
    if (!(await toolsTabs()).includes('narwc')) throw new Error('not shown');
    const c = (await boot()).config;
    if (c.settings.narwc_export?.format !== 'pop' || c.lists.species.length < 300) throw new Error('template not used');
    const tc = await api('/api/narwc/template', {});            // 0.78: the tool has no Template section; the check is kept
    if (tc.counts.error || tc.counts.warning) throw new Error(JSON.stringify(tc.findings).slice(0, 300));
  });

  await step('Switching Cloud off in Survey → Tables: a warning, and the template check names CLOUD', async () => {
    const tabs = (await boot()).config.tables;
    const items = JSON.parse(JSON.stringify(tabs));
    let eff = items.find((x) => x.key === 'effort');
    if (!eff) { eff = (await boot()).config.table_builtins.effort.default; items.unshift(eff); }
    cloudItem = JSON.parse(JSON.stringify(items));
    eff.columns.find((c) => c.key === 'Cloud').off = true;
    const r = await api('/api/config/tables', { tables: items });
    if (!r.ok || !(r.warnings || []).some((w) => /no longer covers NARWC POP/.test(w))) throw new Error(JSON.stringify(r).slice(0, 400));
    const t = JSON.stringify((await api('/api/narwc/template', {})).findings);
    if (!/CLOUD/.test(t) || !/switched off/.test(t)) throw new Error(t);
  });

  await step('Start New Survey with the gap: the gaps are listed before starting; Cancel', async () => {
    p.evaluate(() => { wsr.newSurvey(); }); await p.waitForTimeout(900);
    if (await p.locator('#tpl-start-prompt').count()) { await p.click('.modal button:has-text("Start without saving")'); await p.waitForTimeout(800); }
    await p.fill('.modal input[type=text] >> nth=0', 'Gappy');
    await p.click('.modal button:has-text("Start")'); await p.waitForTimeout(1500);
    for (let i = 0; i < 3 && !(await p.locator('#narwc-start-gaps').count()); i++) {     // GPS / clock checks first
      const btn = p.locator('.modal button').filter({ hasText: /Start anyway|Continue|Start without/ }).first();
      if (await btn.count()) { await btn.click(); await p.waitForTimeout(1000); } else break;
    }
    const box = p.locator('#narwc-start-gaps');
    if (!(await box.count()) || !/CLOUD/.test(await box.innerText())) throw new Error('no gaps listed');
    await p.click('.modal button:has-text("Cancel")'); await p.waitForTimeout(500);
    if ((await boot()).survey) throw new Error('started anyway');
    const r = await api('/api/config/tables', { tables: cloudItem });
    if (!r.ok || (r.warnings || []).length) throw new Error(JSON.stringify(r).slice(0, 300));
  });

  await step('During a survey: the export settings are fixed (Save off, a note)', async () => {
    const r = await api('/api/survey/start', { name: 'N1', meta: { platform_type: 'Shipboard', platform_name: 'P' } });
    if (!r.ok) throw new Error(JSON.stringify(r));
    await p.waitForTimeout(1500);
    await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(1200);
    if (!(await p.locator('#narwc-locked').count())) throw new Error('no lock note');
    await p.selectOption('#narwc-format', 'intermediate'); await p.waitForTimeout(400);
    if (await p.locator('#narwc-save').isEnabled()) throw new Error('save enabled');
    const bad = await api('/api/settings', { updates: { narwc_export: { format: 'intermediate' } } });
    if (bad.ok) throw new Error('changed during a survey');
    await p.selectOption('#narwc-format', 'pop'); await p.waitForTimeout(400);
  });

  await step('Error check: the NARWC group (resight values that differ), Show goes to it', async () => {
    await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '3', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear', Glare: 'None' } });
    await p.waitForTimeout(1100);
    await api('/api/tab/sightings/add', { prefill: { Species: 'North Atlantic right whale', Count: '2', NumConf: 'Exact', Images: 'Photos' } });
    await p.waitForTimeout(1100);
    await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '3', NumConf: 'Exact', IDrel: 'Probable', Images: 'Photos', ResightOf: '1' } });
    await p.waitForTimeout(700);
    await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(300);
    await p.evaluate(() => wsr.runQc()); await p.waitForTimeout(2500);
    const row = p.locator('#pane-qc tr', { hasText: 'its resights differ' }).filter({ has: p.locator('.qc-group') }).first();
    if (!(await row.count())) throw new Error('no NARWC row: ' + (await p.locator('#pane-qc').innerText()).slice(0, 900));
    await row.locator('button', { hasText: 'Show' }).click(); await p.waitForTimeout(500);
    if (!(await p.locator('#tabs button[data-tab=sightings].active').count())) throw new Error('not shown');
  });

  await step('Tools → Resights → Combined values: the rule, and a value chosen instead', async () => {
    await p.evaluate(() => wsr.showTab('resights')); await p.waitForTimeout(1500);
    const sel = p.locator('#rs-combined select[data-sightno="1"][data-column=Species]');
    if (!(await sel.count())) throw new Error('no Species choice: ' + await p.locator('#pane-resights').innerText());
    if (!/Rule: Humpback whale/.test(await sel.innerText())) throw new Error('rule: ' + await sel.innerText());
    await sel.selectOption('North Atlantic right whale'); await p.waitForTimeout(1200);
    if (!(await p.locator('#rs-combined .rs-chosen').count())) throw new Error('not marked chosen');
    await p.screenshot({ path: '/tmp/ui077_combined.png' });
  });

  await step('Export: the choice in the report', async () => {
    await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(1200);
    await p.evaluate(() => { delete window.showSaveFilePicker; });      // a plain download
    await p.click('#narwc-export'); await p.waitForTimeout(2500);
    const box = p.locator('#narwc-exported');
    if (!(await box.count())) throw new Error('not exported');
    const [w] = await Promise.all([p.context().waitForEvent('page'), box.locator('button', { hasText: 'Show the report' }).click()]);
    await w.waitForLoadState();
    const html = await w.content();
    if (!/chosen in Tools → Resights/.test(html)) throw new Error('report');
    await w.close();
    await p.screenshot({ path: '/tmp/ui077_tool.png' });
  });

  if (errs.length) { fails++; console.log('FAIL  page errors', errs.slice(0, 5).join(' | ')); }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
})();
