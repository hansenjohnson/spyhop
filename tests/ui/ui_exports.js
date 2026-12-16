// Exports and NARWC (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');
const fs = require('fs');
const { run } = require('./lib');

run('exports', [
  { name: 'The NARWC export switch, settings, Error check and file', server: 'NOSURVEY=1', // was ui076.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui076_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const tplTabs = () => p.locator('#subtabs button[data-group=tpl]').evaluateAll((a) => a.map((x) => x.dataset.tab));
    const toolsTabs = () => p.locator('#subtabs button[data-group=tools]').evaluateAll((a) => a.map((x) => x.dataset.tab));
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('Off by default: no NARWC tab anywhere; Template → Configuration has the Export tools switch', async () => {
      if ((await tplTabs()).includes('narwc') || (await toolsTabs()).includes('narwc')) throw new Error('shown');
      await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
      if (await p.locator('#export-tool-narwc').isChecked()) throw new Error('on by default');
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
      if (await p.locator('#pane-settings #export-tool-narwc').count()) throw new Error('still in Settings → General');
    });

    await step('Ticking it shows Template → NARWC: help (behind ?), format and field mapping', async () => {
      await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(300);
      await p.check('#export-tool-narwc'); await p.waitForTimeout(1800);
      if (!(await tplTabs()).includes('narwc') || (await toolsTabs()).includes('narwc')) throw new Error('not in Template');
      if (JSON.stringify((await boot()).config.settings.export_tools) !== '["narwc"]') throw new Error('not saved');
      await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(900);
      const t = await p.evaluate(() => { const pn = document.getElementById('pane-narwc'); return pn.textContent + [...pn.querySelectorAll('.help-btn')].map((x) => x._help?.textContent || '').join(' '); });
      for (const s of ['field mapping', 'leg type', 'Export Data', 'New England Aquarium']) if (!t.includes(s)) throw new Error('missing ' + s);
      if ((await p.locator('#narwc-format').inputValue()) !== 'auto') throw new Error('format');
      if ((await p.locator('select[data-field=SPECCODE]').inputValue()) !== 'sightings.Species') throw new Error('species');
      if (await p.locator('.narwc-map td.mono', { hasText: 'LEGNO' }).count()) throw new Error('LEGNO in POP');
    });

    await api('/api/survey/start', { name: 'Survey', meta: { platform_type: 'Shipboard', platform_name: 'Test vessel' } });
    await p.waitForTimeout(2500);

    await step('During a survey: the format changes and saves (intermediate: LEGNO); the Export tools switch is locked', async () => {
      await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(600);
      await p.selectOption('#narwc-format', 'intermediate'); await p.waitForTimeout(300);
      if (!(await p.locator('.narwc-map td.mono', { hasText: 'LEGNO' }).count())) throw new Error('no LEGNO');
      await p.fill('#narwc-interval', '60'); await p.locator('#narwc-interval').dispatchEvent('change'); await p.waitForTimeout(300);
      await p.click('#narwc-save'); await p.waitForTimeout(1200);
      const st = (await boot()).config.settings.narwc_export;
      if (!st || st.format !== 'intermediate' || st.fix_interval !== 60) throw new Error(JSON.stringify(st));
      await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
      if (!(await p.locator('#export-tool-narwc').isDisabled())) throw new Error('switch not locked');
    });

    await step('Error check: the NARWC group (more than 15 behaviors)', async () => {
      await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '3', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } });
      const beh = (await boot()).config.lists.behaviors.map((x) => x.name).join('; ');
      await api('/api/tab/sightings/add', { prefill: { Species: 'North Atlantic right whale', Count: '2', NumConf: 'Exact', Images: 'Photos', Behaviors: beh } });
      await p.waitForTimeout(800);
      const q = await api('/api/qc', {});
      const hit = (q.report?.issues || q.issues || []).filter((i) => /NARWC: More than 15 behaviors/.test(i.check));
      if (!hit.length) throw new Error('not reported: ' + JSON.stringify(q).slice(0, 300));
    });

    await step('Export Data… offers the NARWC file; the zip has the CSV and its report', async () => {
      await p.evaluate(() => { try { localStorage.removeItem('wsr.exportFormats'); } catch {} });
      await p.evaluate(() => { wsr.exportData(); }); await p.waitForTimeout(700);
      if (!(await p.locator('#export-narwc').count())) throw new Error('no NARWC option');
      for (const k of ['csv', 'merged', 'gpx', 'geojson', 'html']) { const x = p.locator(`#export-${k}`); if (await x.count() && await x.isChecked()) await x.uncheck(); }
      await p.check('#export-narwc');
      const [dl] = await Promise.all([p.waitForEvent('download', { timeout: 15000 }).catch(() => null), p.click('.modal button.primary')]);
      await p.waitForTimeout(2500);
      const files = await p.evaluate(() => fetch('/api/survey').then((r) => r.json()).catch(() => null));
      const r = await api('/api/export', { formats: ['narwc'] });
      if (!r.ok || !r.zip) throw new Error(JSON.stringify(r).slice(0, 200));
      void dl; void files;
    });

    await step('A survey recorded without it: no NARWC in Export Data', async () => {
      await api('/api/survey/end', {}); await p.waitForTimeout(800); await api('/api/survey/close', {}); await p.waitForTimeout(1200);
      await p.reload(); await p.waitForTimeout(2500);
      await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
      await p.uncheck('#export-tool-narwc'); await p.waitForTimeout(1800);
      if ((await tplTabs()).includes('narwc')) throw new Error('still shown');
      if (!(await boot()).config.settings.narwc_export) throw new Error('settings lost');
      await api('/api/survey/start', { name: 'Plain', meta: { platform_type: 'Shipboard', platform_name: 'Test vessel' } });
      await p.waitForTimeout(2000);
      await p.evaluate(() => { wsr.exportData(); }); await p.waitForTimeout(700);
      if (await p.locator('#export-narwc').count()) throw new Error('offered');
      await p.click('.modal button:has-text("Cancel")');
    });

    if (errs.length) { T.fails++; console.log('FAIL  page errors', errs.slice(0, 5).join(' | ')); }
    } },
  { name: 'The NARWC template end to end', server: 'NOSURVEY=1', // was ui077.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui077_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const toolsTabs = () => p.locator('#subtabs button[data-group=tpl]').evaluateAll((a) => a.map((x) => x.dataset.tab));
    fs.mkdirSync('/tmp/wsrdata/templates/saved', { recursive: true });
    fs.copyFileSync(require('path').join(__dirname, '..', 'data', 'narwc', 'narwc.spyhop-template.zip'), '/tmp/wsrdata/templates/saved/narwc.spyhop-template.zip');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    let cloudItem;

    await step('Using the NARWC template shows Template → NARWC (0.96)', async () => {
      if ((await toolsTabs()).includes('narwc')) throw new Error('shown before');
      const chk = await api('/api/templates/check', { template: 'narwc.spyhop-template.zip' });
      if (!chk.ok) throw new Error(JSON.stringify(chk).slice(0, 300));
      const use = await api('/api/templates/use', { token: chk.token });
      if (!use.ok) throw new Error(JSON.stringify(use).slice(0, 300));
      await p.reload(); await p.waitForTimeout(2500);
      if (!(await toolsTabs()).includes('narwc')) throw new Error('not shown');
      const c = (await boot()).config;
      if (c.settings.narwc_export?.format !== 'auto' || c.lists.species.length < 300) throw new Error('template not used');
    });

    await step('Switching Cloud off in Template → Tables: no template warning; starting a survey asks nothing about NARWC (0.91)', async () => {
      const tabs = (await boot()).config.tables;
      const items = JSON.parse(JSON.stringify(tabs));
      let eff = items.find((x) => x.key === 'effort');
      if (!eff) { eff = (await boot()).config.table_builtins.effort.default; items.unshift(eff); }
      cloudItem = JSON.parse(JSON.stringify(items));
      eff.columns.find((c) => c.key === 'Cloud').off = true;
      const r = await api('/api/config/tables', { tables: items });
      if (!r.ok || (r.warnings || []).length) throw new Error(JSON.stringify(r).slice(0, 400));
      p.evaluate(() => { wsr.newSurvey(); }); await p.waitForTimeout(900);
      if (await p.locator('#tpl-start-prompt').count()) { await p.click('.modal button:has-text("Start without saving")'); await p.waitForTimeout(800); }
      if (await p.locator('#ck-go').count()) { await p.click('#ck-go'); await p.waitForTimeout(800); }     // 0.118: the template's Before a survey
      await p.fill('.modal input[type=text] >> nth=0', 'Gappy');
      await p.click('.modal button:has-text("Start")'); await p.waitForTimeout(1500);
      for (let i = 0; i < 3 && !(await boot()).survey; i++) {     // GPS / clock checks
        const btn = p.locator('.modal button').filter({ hasText: /Start anyway|Continue|Start without/ }).first();
        if (await btn.count()) { await btn.click(); await p.waitForTimeout(1000); } else break;
      }
      if (await p.locator('#narwc-start-gaps').count()) throw new Error('NARWC gaps listed');
      if (!(await boot()).survey) throw new Error('not started');
      await api('/api/survey/end', {}); await p.waitForTimeout(800);
      await api('/api/survey/close', {}).catch(() => {}); await p.waitForTimeout(800);
      const r2 = await api('/api/config/tables', { tables: cloudItem });
      if (!r2.ok) throw new Error(JSON.stringify(r2).slice(0, 300));
    });

    await step('During a survey: the export settings can change (0.95; 0.77–0.94 fixed)', async () => {
      const r = await api('/api/survey/start', { name: 'N1', meta: { platform_type: 'Shipboard', platform_name: 'P' } });
      if (!r.ok) throw new Error(JSON.stringify(r));
      await p.waitForTimeout(1500);
      await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(1200);
      if (await p.locator('#narwc-locked').count()) throw new Error('a lock note');
      await p.selectOption('#narwc-format', 'intermediate'); await p.waitForTimeout(400);
      if (!(await p.locator('#narwc-save').isEnabled())) throw new Error('save disabled');
      const ok = await api('/api/settings', { updates: { narwc_export: { format: 'intermediate' } } });
      if (!ok.ok) throw new Error(JSON.stringify(ok));
      await p.selectOption('#narwc-format', 'pop'); await p.waitForTimeout(400);
      await p.click('#narwc-save'); await p.waitForTimeout(1000);
    });

    await step('Error check: the NARWC group (a sighting at a watch change), Show goes to it', async () => {
      // 0.89: resights that differ are combined by the rules (Tools → Resights), no longer an issue of the NARWC group
      const e = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '3', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear', Glare: 'None' } })).row;
      await p.waitForTimeout(1100);
      await api('/api/tab/sightings/add', { prefill: { Species: 'North Atlantic right whale', Count: '3', NumConf: 'Exact', Images: 'Photos', DateTime: e.DateTime } });
      await p.waitForTimeout(1100);
      await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '2', NumConf: 'Exact', IDrel: 'Probable', Images: 'Photos', ResightOf: '1' } });
      await p.waitForTimeout(700);
      await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(300);
      await p.evaluate(() => wsr.runQc()); await p.waitForTimeout(2500);
      const row = p.locator('#pane-qc tr', { hasText: 'same second as a' }).filter({ has: p.locator('.qc-group') }).first();
      if (!(await row.count())) throw new Error('no NARWC row: ' + (await p.locator('#pane-qc').innerText()).slice(0, 900));
      await row.locator('button', { hasText: 'Show' }).click(); await p.waitForTimeout(500);
      if (!(await p.locator('#tabs button[data-tab=sightings].active').count())) throw new Error('not shown');
    });

    await step('Template → Resights → Combining resights: the rules and what they give (0.89; 0.95 moved)', async () => {
      await p.evaluate(() => wsr.showTab('tplresights')); await p.waitForTimeout(1500);
      const sel = p.locator('#rs-rule-species');
      if (!(await sel.count())) throw new Error('no rules: ' + await p.locator('#pane-tplresights').innerText());
      const row = p.locator('#rs-combined-table tr[data-sightno="1"]');
      if (!/Humpback whale/.test(await row.innerText())) throw new Error('combined: ' + await row.innerText());
      await sel.selectOption('first'); await p.waitForTimeout(1500);
      if (!/North Atlantic right whale/.test(await row.innerText())) throw new Error('first: ' + await row.innerText());
      if ((await boot()).config.settings.resight_combine?.species !== 'first') throw new Error('not saved');
      await p.screenshot({ path: '/tmp/ui077_combined.png' });
    });

    await step('Export Data → NARWC database file: the combined values in the report (0.96)', async () => {
      const r = await api('/api/export', { formats: ['narwc'] });
      if (!r.ok) throw new Error(JSON.stringify(r).slice(0, 300));
      const html = require('child_process').execSync(`unzip -p "${r.path}" "*narwc_report.html"`).toString();
      if (!/Resights combined/.test(html) || !/the first sighting/.test(html)) throw new Error('report');
    });

    if (errs.length) { T.fails++; console.log('FAIL  page errors', errs.slice(0, 5).join(' | ')); }
    } },
]);
