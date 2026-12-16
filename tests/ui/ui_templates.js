// Templates (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');
const fs = require('fs');
const http = require('http');
const path = require('path');
const { run } = require('./lib');

run('templates', [
  { name: 'Save, modified, compare, use with a backup', server: 'NOSURVEY=1', // was ui_templates.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_templates_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
    const boot = () => api('/api/bootstrap');
    const observers = async () => (await boot()).config.lists.crew.map((o) => o.name);
    const teamRow = () => p.locator('#tpl-list tr', { hasText: 'Team' });
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('Save as a new template: name, version, description and notes; it’s listed, in use', async () => {
      await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(800);
      await p.click('#tpl-save-new'); await p.waitForTimeout(500);
      await p.fill('#tpl-name', 'Team'); await p.fill('#tpl-id-version', '1.0');
      await p.fill('#tpl-id-description', 'Our ship surveys.');
      await p.fill('#tpl-by', 'HJ'); await p.fill('#tpl-notes', 'first');
      await p.click('.modal button:has-text("Save the template")'); await p.waitForTimeout(1500);
      const t = await teamRow().innerText();
      if (!/Our ship surveys/.test(t) || !/first/.test(t)) throw new Error(t);
      if (!/Team 1\.0/.test(await p.locator('#tpl-identity').innerText()) || await p.locator('#tpl-modified').count()) throw new Error('identity');
    });

    await step('a list changed: the template in use is modified, and Update Team… is offered', async () => {
      const obs = (await boot()).config.lists.crew.map((o) => ({ ...o }));
      obs.splice(0, 0, { name: 'ZZ', full_name: 'Zed Zed' });
      const r = await api('/api/config/list', { list: 'crew', rows: obs });
      if (r.ok === false) throw new Error(JSON.stringify(r));
      await p.evaluate(() => wsr.loadTemplates()); await p.waitForTimeout(1200);
      if (!(await p.locator('#tpl-modified').count())) throw new Error('not marked modified');
      if (!/Update Team/.test(await p.locator('#tpl-update').innerText())) throw new Error('no Update');
    });

    await step('Select shows what using it would change (crew.csv); Use it with a backup puts it back', async () => {
      await teamRow().locator('.tpl-use').click(); await p.waitForTimeout(1500);
      const changed = await p.locator('#tpl-result table.tpl-parts tr', { hasText: 'crew.csv' }).innerText();
      if (!/crew\.csv/.test(changed)) throw new Error('crew not listed');
      if (!(await p.locator('#tpl-backup').isChecked())) throw new Error('backup not offered');
      await p.click('#btn-tpl-use'); await p.waitForTimeout(500);
      await p.locator('.modal-buttons button.primary').first().click().catch(() => {}); await p.waitForTimeout(1800);
      if ((await observers()).includes('ZZ')) throw new Error('not put back');
    });

    await step('the backup restores what was there before', async () => {
      await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(800);
      const r = await api('/api/templates');
      const list = r.backups || r.items || r;
      const name = Array.isArray(list) ? (list[0]?.name || list[0]) : null;
      if (!name) throw new Error('no backup: ' + JSON.stringify(r).slice(0, 200));
      const chk = await api('/api/templates/check', { backup: name });
      if (!chk.ok) throw new Error(JSON.stringify(chk).slice(0, 200));
      await api('/api/templates/use', { token: chk.token });
      if (!(await observers()).includes('ZZ')) throw new Error('not restored');
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Official templates and web templates', server: 'SPYHOP_OFFICIAL_TEMPLATES=http://127.0.0.1:8798/index.json NOSURVEY=1', // was ui085.js
    fn: async ({ b, T }) => {
    // the stand-in repository: index.json and the NARWC POP template's zip
    const zip = fs.readFileSync(path.join(__dirname, '..', 'data', 'narwc', 'narwc.spyhop-template.zip'));
    const index = { format: 1, templates: [
      { name: 'narwc', version: '3.3', description: 'NARWC formats.', min_spyhop: '0.96.0', file: 'zips/narwc.spyhop-template.zip' },
      { name: 'future', version: '1.0', description: 'Needs a newer Spyhop.', min_spyhop: '9.0.0', file: 'zips/future.spyhop-template.zip' }] };
    const srv = http.createServer((req, res) => {
      if (req.url === '/index.json') { res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(index)); return; }
      if (req.url === '/zips/narwc.spyhop-template.zip') { res.writeHead(200, { 'Content-Type': 'application/zip' }); res.end(zip); return; }
      res.writeHead(404); res.end();
    }).listen(8798);

    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui085_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
    await p.click('.modal button:has-text("Not now"), .modal button:has-text("Close")').catch(() => {});

    await step('Template → Configuration has the altitude unit; Settings → General shows it with a link', async () => {
      await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
      await p.locator('#pane-datacollection #altitude-unit').selectOption('m'); await p.waitForTimeout(1000);
      if ((await boot()).config.settings.altitude_unit !== 'm') throw new Error('not saved');
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      if (await p.locator('#pane-settings #altitude-unit').count()) throw new Error('still a box in Settings');
      if (!/meters/.test(await p.locator('#altitude-unit-note').innerText())) throw new Error(await p.locator('#altitude-unit-note').innerText());
      await p.click('#link-altitude-unit'); await p.waitForTimeout(400);
      if (!(await p.locator('#pane-datacollection #altitude-unit').isVisible())) throw new Error('the link went nowhere');
    });

    await step('Template → Online: the official list, with Check (the result in Current); a newer-Spyhop template can’t be checked (0.96)', async () => {
      await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1500);
      const cur = await p.locator('#pane-templates h4').allInnerTexts();
      if (cur[0] !== 'Templates on this computer' || cur.some((h) => /Official|from the web/.test(h))) throw new Error(cur.join('|'));
      await p.evaluate(() => wsr.showTab('tplonline')); await p.waitForTimeout(2000);
      const heads = await p.locator('#pane-tplonline h4').allInnerTexts();
      if (heads.join('|') !== 'Official templates|A template from the web') throw new Error(heads.join('|'));
      const rows = p.locator('#tpl-official tr[data-official]');
      if (await rows.count() !== 2) throw new Error('rows: ' + await rows.count());
      if (await p.locator('#tpl-official tr[data-official=future] .tpl-official-check').count()) throw new Error('future can be checked');
      await p.locator('#tpl-official tr[data-official=narwc] .tpl-official-check').click(); await p.waitForTimeout(2500);
      if (!(await p.locator('#pane-templates.active #tpl-result').count())) throw new Error('no result in Current');
      await p.click('#btn-tpl-use'); await p.waitForTimeout(400);
      await p.click('.modal button:has-text("Use it")'); await p.waitForTimeout(2500);
      const st = (await boot()).config;
      if (!st.settings.narwc_export) throw new Error('not used');
      await p.evaluate(() => wsr.showTab('tplonline')); await p.waitForTimeout(800);
      const state = await p.locator('#tpl-official tr[data-official=narwc] td').nth(2).innerText();
      if (!/narwc 3\.3/.test(state) || !/in use/.test(state)) throw new Error(state);
      await p.locator('#tpl-official').screenshot({ path: '/tmp/ui085_official.png' });
    });

    await step('Saving a changed template raises its version, which can be edited', async () => {
      await api('/api/settings', { updates: { all_species: true } });      // 0.95: a template setting (the altitude is this computer's)
      await p.evaluate(() => { wsr.loadTemplates(); wsr.showTab('templates'); }); await p.waitForTimeout(800);
      await p.click('#tpl-save-new'); await p.waitForTimeout(800);
      const v = await p.locator('#tpl-id-version').inputValue();
      if (v !== '3.4') throw new Error('version ' + v);
      if (!/went up from 3\.3/.test(await p.locator('#tpl-version-hint').innerText())) throw new Error('no hint');
      await p.fill('#tpl-id-version', '3.0');
      await p.fill('#tpl-name', 'mine'); await p.fill('#tpl-by', 'Tester'); await p.fill('#tpl-notes', 'altitude');
      await p.click('.modal button:has-text("Save the template")'); await p.waitForTimeout(1500);
      const r = await api('/api/templates');
      const t = r.templates.find((x) => x.name.startsWith('mine'));
      if (!t || t.info.identity.version !== '3.0') throw new Error(JSON.stringify(t?.info?.identity));
    });

    await step('With No data, the official list says it needs the internet', async () => {
      await api('/api/settings', { updates: { internet_use: 'none' } }); await p.waitForTimeout(800);
      await p.evaluate(() => { wsr.tpl.official = null; wsr.renderTemplates(); }); await p.waitForTimeout(500);
      if (await p.locator('#tpl-official').count()) throw new Error('list shown offline');
      await api('/api/settings', { updates: { internet_use: 'full' } });
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    srv.close();
    } },
  { name: 'Template vs settings; locks', server: 'NOSURVEY=1', // was ui095.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui095_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
    const wait = (ms) => p.waitForTimeout(ms);
    const texts = (g) => p.locator(`#subtabs button[data-group=${g}]`).allTextContents();
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    await step('Survey · Template · Settings · Tools, and what each holds', async () => {
      const top = await p.locator('#util-tabs button').allTextContents();
      if (top.join('|') !== 'Survey|Template|Settings|Tools') throw new Error(top.join('|'));
      if ((await texts('srv')).join('|') !== 'Current|Saved') throw new Error((await texts('srv')).join('|'));
      const tpl = (await texts('tpl')).join('|');
      if (tpl !== 'Current|Online|Configuration|Shortcuts|Dropdowns|Tables|Rules|Checklists|Resights|Reports') throw new Error(tpl);      // 0.96
      if ((await texts('config')).includes('Shortcuts') || (await texts('tools')).includes('Rules') || (await texts('tools')).includes('Reports')) throw new Error('left behind');
      await p.click('#util-tabs button[data-group=tpl]'); await wait(500);
      if (!(await p.locator('#pane-templates.active').count())) throw new Error('Template opens Current');
      await p.locator('#util-pane').screenshot({ path: '/tmp/ui095_template_tab.png' });
    });

    await step('Changing a setting doesn’t change the template; a template setting does', async () => {
      const s0 = await api('/api/templates/save', { name: 'Team', by: 'T', notes: 'first', changed: 'all' });
      if (!s0.ok) throw new Error(JSON.stringify(s0));
      const st = async () => (await api('/api/templates')).status;
      if (!(await st()).saved) throw new Error('not saved');
      await api('/api/settings', { updates: { latlon_format: 'DD', timezone: 'UTC', distance_unit: 'km', observer_altitude: 500, reminders: [{ name: 'Watch change', every: 45 }] } });
      await api('/api/display', { updates: { marker_radius: '12' } }).catch(() => null);
      const a = await st();
      if (!a.saved || a.modified) throw new Error('settings changed the template: ' + JSON.stringify(a));
      await api('/api/settings', { updates: { resight_combine: { species: 'first' } } });
      const c = await st();
      if (c.saved || !c.modified) throw new Error('a template setting didn’t: ' + JSON.stringify(c));
    });

    await api('/api/survey/start', { name: 'S95', meta: { platform_type: 'Shipboard', platform_name: 'V' } });
    await wait(2500);

    await step('While a survey is open: 🔒 only on the data tabs; Rules, Resights’ combining rules, Reports and Shortcuts change', async () => {
      const locked = await p.locator('#subtabs button.locked').evaluateAll((bs) => bs.map((x) => x.dataset.tab));
      if (locked.join('|') !== 'templates|tplonline|datacollection|dropdowns|tablesconfig') throw new Error(locked.join('|'));
      if (await p.locator('#util-tabs button.locked').count()) throw new Error('the Template tab is marked');
      await p.evaluate(() => wsr.showTab('tplresights')); await wait(800);
      if (!(await p.locator('#settings-link-resights').isDisabled()) || (await p.locator('#links-resights-locked').count())) throw new Error('links not locked, or a lock note (0.98: none)');
      await p.selectOption('#rs-rule-species', 'latest'); await wait(1000);
      if ((await boot()).config.settings.resight_combine?.species !== 'latest') throw new Error('combining rules not saved');
      await p.locator('#pane-tplresights').screenshot({ path: '/tmp/ui095_resights.png' });
      await p.evaluate(() => wsr.showTab('datacollection')); await wait(500);       // 0.96: Configuration, locked
      if (!(await p.locator('#all-species').isDisabled()) || !(await p.locator('#export-tool-narwc').isDisabled())) throw new Error('Configuration not locked');
      const bad = await api('/api/settings', { updates: { link_resights: true } });
      if (bad.ok || !/locked while a survey is open/.test(bad.error)) throw new Error(JSON.stringify(bad));
      await p.evaluate(() => wsr.showTab('rules')); await wait(400);
      if (await p.locator('#btn-rules-add').isDisabled()) throw new Error('rules locked');
      await p.evaluate(() => wsr.showTab('shortcuts')); await wait(400);
      if (!(await p.locator('#pane-shortcuts').isVisible())) throw new Error('no Shortcuts');
    });


    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'The Template tab; reports in the template', server: 'NOSURVEY=1', // was ui096.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui096_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const wait = (ms) => p.waitForTimeout(ms);
    const texts = (g) => p.locator(`#subtabs button[data-group=${g}]`).allTextContents();
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    await step('Template’s tabs in order; Reports moved from Tools; NARWC only once switched on', async () => {
      const tpl = (await texts('tpl')).join('|');
      if (tpl !== 'Current|Online|Configuration|Shortcuts|Dropdowns|Tables|Rules|Checklists|Resights|Reports') throw new Error(tpl);
      const tools = await texts('tools');
      if (tools.includes('Reports') || tools.includes('NARWC')) throw new Error(tools.join('|'));
      await p.evaluate(() => wsr.showTab('datacollection')); await wait(400);
      if ((await p.locator('#pane-datacollection h3').first().innerText()).trim() !== 'Configuration') throw new Error('title');
      for (const id of ['#tracking_interval, #pane-datacollection input[type=number]', '#all-species', '#export-tool-narwc', '#altitude-unit'])
        if (!(await p.locator(id).count())) throw new Error('missing ' + id);
      await p.check('#export-tool-narwc'); await wait(1800);
      if ((await texts('tpl')).at(-1) !== 'NARWC') throw new Error((await texts('tpl')).join('|'));
      await p.locator('#util-pane').screenshot({ path: '/tmp/ui096_configuration.png' });
    });


    await step('Saved reports are in the template again: saving one makes the template differ', async () => {
      const s0 = await api('/api/templates/save', { name: 'Team', by: 'T', notes: 'first', changed: 'all' });
      if (!s0.ok) throw new Error(JSON.stringify(s0));
      if (!(await api('/api/templates')).status.saved) throw new Error('not saved');
      await p.evaluate(() => wsr.showTab('reports')); await wait(600);
      if (!(await p.locator('#pane-reports').isVisible())) throw new Error('no Reports pane');
      const r = await api('/api/reports/save', { spec: { name: 'Fins', table: 'sightings', codes: ['FIWH'], columns: ['time'] } });
      if (!r.ok) throw new Error(JSON.stringify(r).slice(0, 200));
      const st = (await api('/api/templates')).status;
      if (st.saved || !st.modified) throw new Error(JSON.stringify(st));
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'The default template; audio off; the NARWC template', server: '', // was ui080.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui080_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('The default template’s events table is called Events; Settings → Audio is there', async () => {
      const tabs = await p.locator('#tabs button[data-tab]').evaluateAll((bs) => bs.filter((x) => !x.hidden).map((x) => x.firstChild.textContent));
      if (!tabs.includes('Events') || tabs.includes('Other events') || !tabs.includes('Audio')) throw new Error(tabs.join('|'));
      const subs = await p.locator('#subtabs button[data-group=config]').evaluateAll((bs) => bs.map((x) => x.firstChild.textContent));
      if (!subs.includes('Audio') || subs.includes('Voice')) throw new Error(subs.join('|'));
      if (!(await p.locator('#pane-sightings .rec-btn, #rec-sightings').count())) throw new Error('no Record button');
    });

    await step('Audio recording off: Settings → Audio, the Audio table, Entry and Record go; on again: back', async () => {
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      const box = p.locator('#settings-audio');
      if (!(await box.isChecked())) throw new Error('not on by default');
      await box.uncheck(); await p.waitForTimeout(3000);
      if ((await boot()).config.settings.audio !== false) throw new Error('not saved');
      if (await p.locator('#tabs button[data-tab=recordings]').isVisible()) throw new Error('Audio tab shown');
      if (await p.locator('#subtabs button[data-tab=voicesettings]').count()) throw new Error('Settings → Audio still there');
      if (await p.locator('#util-tabs button[data-group=entry]').count()) throw new Error('Entry still there');
      if (await p.locator('#rec-sightings').count()) throw new Error('Record still there');
      const r = await api('/api/voice/start', { table: 'sightings' });
      if (!/Audio recording is off/.test(JSON.stringify(r))) throw new Error(JSON.stringify(r));
      await p.screenshot({ path: '/tmp/ui080_audio_off.png' });
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      await p.locator('#settings-audio').check(); await p.waitForTimeout(3000);
      if (!(await p.locator('#tabs button[data-tab=recordings]').isVisible()) || !(await p.locator('#subtabs button[data-tab=voicesettings]').count())) throw new Error('not back');
    });

    await step('The NARWC template: Photos without Cine, its rules; this computer’s settings untouched; the Description wraps', async () => {
      await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2500);
      fs.mkdirSync('/tmp/wsrdata/templates/saved', { recursive: true });
      fs.copyFileSync(path.join(__dirname, '..', 'data', 'narwc', 'narwc.spyhop-template.zip'), '/tmp/wsrdata/templates/saved/narwc.spyhop-template.zip');
      await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1200);
      const desc = p.locator('#tpl-list tr[data-template^="narwc"] td.tpl-desc');
      const w = await desc.evaluate((td) => td.getBoundingClientRect().width);
      const tw = await p.locator('#tpl-list').evaluate((t) => t.getBoundingClientRect().width);
      const pw = await p.locator('#pane-templates').evaluate((t) => t.getBoundingClientRect().width);
      if (w > 520 || tw > pw + 2) throw new Error(`desc ${w}px, table ${tw}px, pane ${pw}px`);
      await p.screenshot({ path: '/tmp/ui080_templates.png' });
      const chk = await api('/api/templates/check', { template: 'narwc.spyhop-template.zip' });
      if (!chk.ok) throw new Error(JSON.stringify(chk).slice(0, 300));
      await api('/api/templates/use', { token: chk.token });
      await p.reload(); await p.waitForTimeout(2500);
      const s = (await boot()).config;
      // 0.95: a template no longer sets this computer's Log tab or audio (0.80–0.94 it hid the Log and switched audio off)
      if (s.settings.event_log !== 'auto' || s.settings.audio !== true) throw new Error(JSON.stringify([s.settings.event_log, s.settings.audio]));
      if (s.lists.photos.map((r) => r.name).join('|') !== 'None|Photos|Video|Photos and video') throw new Error(s.lists.photos.map((r) => r.name).join('|'));
      if ((s.rules || []).length !== 9) throw new Error('rules ' + (s.rules || []).length);
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Effort codes, Area/Stratum, the NARWC switch', server: 'NOSURVEY=1', // was ui081.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui081_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const toolsTabs = () => p.locator('#subtabs button[data-group=tpl]').evaluateAll((a) => a.map((x) => x.dataset.tab));
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);


    await step('Effort has Area (exported as BLOCK) and Stratum in Template → Tables, no Block', async () => {
      const eff = (await boot()).config.table_builtins?.effort;
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
      const keys = await p.locator('#tbl-builtin tbody tr[data-key]').evaluateAll((r) => r.map((x) => x.dataset.key));
      if (!keys.includes('Area') || keys.includes('Block') || !keys.includes('Stratum')) throw new Error(keys.join('|') + JSON.stringify(eff || {}).slice(0, 50));
    });

    await step('Settings → General keeps its place when a setting changes', async () => {
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      const pane = p.locator('#pane-settings');
      const sel = p.locator('#row-colors');
      await sel.scrollIntoViewIfNeeded(); await p.waitForTimeout(200);
      const before = await pane.evaluate((e) => e.scrollTop);
      if (before < 200) throw new Error('not scrolled down: ' + before);
      await sel.selectOption('alternate'); await p.waitForTimeout(1500);
      const after = await pane.evaluate((e) => e.scrollTop);
      if (Math.abs(after - before) > 5) throw new Error(`${before} → ${after}`);
      await p.locator('#settings-audio').scrollIntoViewIfNeeded(); await p.waitForTimeout(200);
      const b2 = await pane.evaluate((e) => e.scrollTop);
      await p.locator('#settings-audio').uncheck(); await p.waitForTimeout(3000);        // reloads: still in place
      const a2 = await p.locator('#pane-settings').evaluate((e) => e.scrollTop);
      if (Math.abs(a2 - b2) > 5) throw new Error(`after a reload ${b2} → ${a2}`);
      await p.locator('#settings-audio').check(); await p.waitForTimeout(3000);
    });

    await step('The NARWC template ticks Export tools → NARWC; unticking it (Template → Configuration) hides Template → NARWC (0.96)', async () => {
      fs.mkdirSync('/tmp/wsrdata/templates/saved', { recursive: true });
      fs.copyFileSync(require('path').join(__dirname, '..', 'data', 'narwc', 'narwc.spyhop-template.zip'), '/tmp/wsrdata/templates/saved/narwc.spyhop-template.zip');
      const chk = await api('/api/templates/check', { template: 'narwc.spyhop-template.zip' });
      await api('/api/templates/use', { token: chk.token });
      await p.reload(); await p.waitForTimeout(2500);
      if (!(await toolsTabs()).includes('narwc')) throw new Error('not shown after using the template');
      const eff = (await boot()).config.lists.effort.map((r) => r.code).join(',');
      if (!eff.startsWith('0,1,2')) throw new Error(eff);
      await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(500);
      const box = p.locator('#export-tool-narwc');
      if (!(await box.isChecked())) throw new Error('not ticked');
      await box.uncheck(); await p.waitForTimeout(3000);
      if ((await toolsTabs()).includes('narwc')) throw new Error('still shown');
      if (!(await boot()).config.settings.narwc_export) throw new Error('the template’s settings went');
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
]);
