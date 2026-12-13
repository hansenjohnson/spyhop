// Template → Dropdowns (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');

const { run } = require('./lib');

run('dropdowns', [
  { name: 'Coded lists, groups, hidden entries, template name and version', server: '', // was ui075.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui075_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await api('/api/survey/end', {}); await p.waitForTimeout(800); await api('/api/survey/close', {}); await p.waitForTimeout(800);   // 0.92: the template is locked while it's open

    await step('Dropdowns: the coded lists are there; Species has Label, Code, Group, Scientific name, Shown; no database named', async () => {
      await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(500);
      for (const k of ['count_precision', 'id_reliability', 'photos', 'sea_state', 'cloud', 'glare']) {
        if (!(await p.locator(`#dd-tabs [data-list=${k}]`).count())) throw new Error('no pill ' + k);
      }
      await p.click('#dd-tabs [data-list=species]'); await p.waitForTimeout(300);
      const h = (await p.locator('#pane-dropdowns thead th').allInnerTexts()).filter(Boolean);
      if (h.join('|') !== 'Label|Code|Definition|Group|Scientific name|Shown|Color') throw new Error(h.join('|'));
      if (/NARWC/.test(await p.locator('#pane-dropdowns').innerText())) throw new Error('names a database');    // the shipped default is neutral
      if (await p.locator('#pane-dropdowns tbody input[data-col=shown]').count() !== 32) throw new Error('shown boxes');
    });

    await step('Find by code; Hide these; Save: the hidden entries keep their place; codes may repeat', async () => {
      await p.fill('#dd-search', 'de-'); await p.waitForTimeout(300);
      const vis = await p.locator('#pane-dropdowns tbody tr:not(.dd-filtered) input[data-col=name]').evaluateAll((a) => a.map((i) => i.value));
      if (vis.join('|') !== 'Fishing gear - recovered|Marine debris') throw new Error(vis.join('|'));
      if (!/2 of 32/.test(await p.locator('.dd-tools').innerText())) throw new Error('count');
      await p.click('#btn-dd-hide-all'); await p.waitForTimeout(200);
      await p.fill('#dd-search', ''); await p.waitForTimeout(200);
      const gear = p.locator('#pane-dropdowns tbody tr').filter({ has: p.locator('input[data-col=name][value="Fishing gear - reported"]') });
      await gear.locator('input[data-col=code]').fill('DE-G');                      // the same code as "recovered"
      await p.click('#btn-dd-save'); await p.waitForTimeout(800);
      const sp = (await boot()).config.lists.species;
      const hid = sp.filter((r) => r.shown === 'no').map((r) => r.name);
      if (hid.join('|') !== 'Fishing gear - recovered|Marine debris') throw new Error(hid.join('|'));
      if (sp.filter((r) => r.code === 'DE-G').length !== 2) throw new Error('shared code refused');
      await p.screenshot({ path: '/tmp/ui075_species.png' });
    });

    await step('Effort list: a Code per entry, written in (0.81); Sea state has a Value column', async () => {
      await p.click('#dd-tabs [data-list=effort]'); await p.waitForTimeout(300);
      const codes = await p.locator('#pane-dropdowns tbody input[data-col=code]').evaluateAll((a) => a.map((x) => x.value));
      if (codes[0] !== '0' || codes[2] !== '2') throw new Error(JSON.stringify(codes));
      await p.locator('#pane-dropdowns tbody input[data-col=code]').nth(1).fill('3');
      await p.click('#btn-dd-save'); await p.waitForTimeout(700);
      if ((await boot()).config.lists.effort[1].code !== '3') throw new Error('not saved');
      await p.click('#dd-tabs [data-list=sea_state]'); await p.waitForTimeout(300);
      const h = (await p.locator('#pane-dropdowns thead th').allInnerTexts()).filter(Boolean);
      if (h.join('|') !== 'Label|Code|Value|Definition') throw new Error(h.join('|'));
      await p.locator('#pane-dropdowns tbody input[data-col=value]').first().fill('x');
      if (!(await p.locator('#pane-dropdowns tbody input[data-col=value].invalid').count())) throw new Error('bad value not marked');
      await p.click('#btn-dd-revert');
    });

    await step('New survey: no database codes among the survey details (0.77); Cloud and AnHead columns, Transect off', async () => {
      const keys = JSON.stringify((await boot()).schema.survey_meta);
      if (/platform_code|ddsource|idsource|contact_address/.test(keys) || !/platform_type/.test(keys)) throw new Error(keys);
      const sch = (await boot()).schema.tabs;
      const ek = sch.effort.columns.map((c) => c.key), sk = sch.sightings.columns.map((c) => c.key);
      if (!ek.includes('Cloud') || ek.includes('Transect') || !sk.includes('AnHead')) throw new Error(ek.join(',') + ' / ' + sk.join(','));
    });

    await step('Template: save with a name and version; shown in Templates; a list change marks it modified', async () => {
      await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(800);
      await p.click('#tpl-save-new'); await p.waitForTimeout(500);
      await p.fill('#tpl-name', 'NARWC POP'); await p.fill('#tpl-id-version', '1.0');
      await p.fill('#tpl-by', 'HJ'); await p.fill('#tpl-notes', 'first');
      await p.click('.modal button:has-text("Save the template")'); await p.waitForTimeout(1500);
      let t = await p.locator('#tpl-identity').innerText();
      if (!/NARWC POP 1\.0/.test(t) || await p.locator('#tpl-modified').count()) throw new Error(t);
      if (!/NARWC POP 1\.0/.test(await p.locator('#tpl-list').innerText())) throw new Error('list');
      const cl = (await boot()).config.lists.cloud.slice(0, 4);
      await api('/api/config/list', { list: 'cloud', rows: cl });
      await p.evaluate(() => wsr.loadTemplates()); await p.waitForTimeout(1200);
      t = await p.locator('#tpl-identity').innerText();
      if (!(await p.locator('#tpl-modified').count()) || !/modified/.test(t)) throw new Error(t);
      await p.screenshot({ path: '/tmp/ui075_templates.png' });
    });

    await step('Survey started: the template name and version (modified) recorded; Survey details fields', async () => {
      await api('/api/survey/start', { name: 'N2', meta: { platform_type: 'Shipboard' } }); await p.waitForTimeout(1200);
      await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(600);
      const txt = await p.locator('#pane-survey').innerText();
      if (!/NARWC POP 1\.0 \(modified\)/.test(txt)) throw new Error(txt.slice(0, 400));
      for (const l of ['Platform code', 'DDSOURCE', 'IDSOURCE', 'Contact address']) if (txt.includes(l)) throw new Error('still ' + l);
    });

    await step('Species drop-down: group headings; hidden entries left out but found by their code', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
      await api('/api/tab/sightings/add', {}); await p.waitForTimeout(600);
      const td = p.locator('#pane-sightings tbody tr:last-child td[data-key="Species"]');
      await td.click(); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
      const heads = await p.locator('.dropdown .dd-group').allInnerTexts();
      if (!heads.map((h) => h.toLowerCase()).includes('large whales') || heads.length < 6) throw new Error(heads.join('|'));
      const names = await p.locator('.dropdown .dd-item').evaluateAll((a) => a.map((n) => n.dataset.name));
      if (names.includes('Marine debris')) throw new Error('hidden shown');
      await p.keyboard.type('de-u'); await p.waitForTimeout(300);
      const first = p.locator('.dropdown .dd-item').first();
      if ((await first.getAttribute('data-name')) !== 'Marine debris' || !/not shown/.test(await first.innerText())) throw new Error(await first.innerText());
      await p.screenshot({ path: '/tmp/ui075_dropdown.png' });
      await p.keyboard.press('Enter'); await p.waitForTimeout(600);
      if ((await p.evaluate(() => wsr.S.tables.sightings.rows.at(-1).Species)) !== 'Marine debris') throw new Error('not saved');
    });

    await step('Prec, IDrel, Photos and AnHead pick from their lists', async () => {
      const r = await api('/api/tab/sightings/add', { prefill: { Species: 'HUWH', Count: '3', NumConf: 'at least', IDrel: '3', Images: 'photos', AnHead: '225' } });
      const row = r.row;
      if ([row.Species, row.NumConf, row.IDrel, row.Images, row.AnHead].join('|') !== 'Humpback whale|At least|Definite|Photos|225') throw new Error(JSON.stringify(row));
      const bad = await api('/api/tab/sightings/edit', { id: row.RowID, updates: { Images: 'Drone' } });
      if (!bad.error) throw new Error('Drone accepted');
    });

    await step('During a survey: Shown can change, codes can’t', async () => {
      await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(400);
      await p.click('#dd-tabs [data-list=behaviors]'); await p.waitForTimeout(300);
      if (!/Only the groups and the Shown ticks can be changed/.test(await p.locator('#dd-locked').innerText())) throw new Error(await p.locator('#dd-locked').innerText());
      if (await p.locator('#pane-dropdowns tbody input[data-col=code]').first().isEnabled()) throw new Error('code editable');
      const row = p.locator('#pane-dropdowns tbody tr').filter({ has: p.locator('input[data-col=name][value="Skim feed"]') });
      await row.locator('input[data-col=shown]').uncheck();
      await p.click('#btn-dd-save'); await p.waitForTimeout(800);
      if ((await boot()).config.lists.behaviors.find((x) => x.name === 'Skim feed').shown !== 'no') throw new Error('not saved');
    });

    await step('Behaviors picker: group headings, the hidden one left out until Show all', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
      const td = p.locator('#pane-sightings tbody tr:last-child td[data-key="Behaviors"]');
      await td.click(); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
      const heads = await p.locator('.modal .dd-group').allInnerTexts();
      if (!heads.map((h) => h.toLowerCase()).includes('feeding')) throw new Error(heads.join('|'));
      let names = await p.locator('.modal .ms-item input').evaluateAll((a) => a.map((i) => i.value));
      if (names.includes('Skim feed')) throw new Error('hidden listed');
      await p.click('#ms-show-all'); await p.waitForTimeout(200);
      names = await p.locator('.modal .ms-item input').evaluateAll((a) => a.map((i) => i.value));
      if (!names.includes('Skim feed')) throw new Error('not after Show all');
      await p.locator('.modal .ms-item').filter({ hasText: 'Skim feed' }).click();
      await p.screenshot({ path: '/tmp/ui075_behaviors.png' });
      await p.keyboard.press('Enter'); await p.waitForTimeout(600);
      if ((await p.evaluate(() => wsr.S.tables.sightings.rows.at(-1).Behaviors)) !== 'Skim feed') throw new Error('not saved');
    });

    await step('Effort: Cloud and the WX weather list; Summary lists cloud', async () => {
      const r = await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '2.5', Cloud: 'Broken', Weather: 'Drizzle', Visibility: '5 nm' } });
      if (r.row.Cloud !== 'Broken' || r.row.SeaState !== '2.5') throw new Error(JSON.stringify(r.row));
      await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(800);
      if (!/Cloud\s+Broken/.test(await p.locator('#pane-summary').innerText())) throw new Error('summary');
    });

    console.log(errs.length ? 'ERRORS: ' + errs.join(' | ') : 'no page errors');
    } },
  { name: 'Other, locks during a survey, using the template after', server: 'NOSURVEY=1', // was ui040.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui040_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const dd = async (list) => { await p.evaluate((l) => { wsr.ddTab = l; wsr.showTab('dropdowns'); wsr.renderDropdowns(); }, list); await p.waitForTimeout(400); };

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('every open list ends with Other, which can’t be renamed or removed', async () => {
      for (const l of ['species', 'event_types', 'behaviors', 'crew', 'effort', 'cues', 'reticles']) {     // 0.75: the coded lists are closed (no Other)
        await dd(l);
        const names = await p.locator('#pane-dropdowns table.dd-edit tbody input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
        if (!names.includes('Other')) throw new Error(`${l}: ${names.join(',')}`);
        const row = p.locator('#pane-dropdowns table.dd-edit tbody tr', { has: p.locator('input[data-col=name][value="Other"]') });
        if (await row.locator('input[data-col=name]').isEnabled() || await row.locator('button.danger-outline').isEnabled()) throw new Error(`${l}: Other editable`);
      }
    });

    await step('save a template; then change a list, a shortcut and the distance unit', async () => {
      await api('/api/templates/save', { by: 'HJ', notes: 'first', name: 'Team' });
      const w = await p.evaluate(() => wsr.S.config.lists.weather.map((r) => ({ name: r.name })));
      w.splice(1, 0, { name: 'Smoke' });
      const r = await api('/api/config/list', { list: 'weather', rows: w });
      if (r.error) throw new Error(r.error);
      await api('/api/settings', { updates: { distance_unit: 'km' } });
      await p.waitForTimeout(800);
    });

    await step('during a survey only colors can change in Dropdowns', async () => {
      await api('/api/survey/start', { name: 'Parts', meta: {} }); await p.waitForTimeout(1500);
      await dd('species');
      if (!/locked while a survey is open/.test(await p.locator('#dd-locked').innerText())) throw new Error('banner');
      const first = p.locator('#pane-dropdowns table.dd-edit tbody tr').first();
      if (await first.locator('input[data-col=name]').isEnabled()) throw new Error('name editable');
      const cs = first.locator('.color-cell .color-select');          // 0.86: the color chooser
      if (!await cs.isEnabled()) throw new Error('color locked');
      await cs.click(); await p.fill('.color-pop .cs-find', 'olive'); await p.keyboard.press('Enter');
      await p.click('#btn-dd-save'); await p.waitForTimeout(900);
      const c = await p.evaluate(() => wsr.S.config.lists.species[0].color);
      if (c !== 'olive') throw new Error(c);
      const bad = await api('/api/config/list', { list: 'species', rows: [{ name: 'New whale' }, ...await p.evaluate(() => wsr.S.config.lists.species)] });
      if (!/locked while a survey is open/.test(JSON.stringify(bad))) throw new Error(JSON.stringify(bad));
    });

    await step('the Survey tab doesn’t call the template different for preferences or colors', async () => {
      await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(800);
      const note = p.locator('#survey-template-note');
      if (await note.count() && /species/.test(await note.innerText())) throw new Error(await note.innerText());
    });

    await step('Other is offered, and the Error check no longer lists the rows that use it (0.84)', async () => {
      await api('/api/tab/sightings/add', { prefill: { Species: 'Other', Count: '1', Notes: 'a beaked whale?' } });
      await api('/api/tab/effort/add', { prefill: { Effort: 'ON', Weather: 'Other' } });
      await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(500);
      await p.click('#pane-qc button:has-text("Run")'); await p.waitForTimeout(2000);
      const t = await p.locator('#pane-qc').innerText();
      if (/a placeholder/.test(t)) throw new Error(t.slice(0, 600));
    });

    await step('after the survey, the whole template can be used', async () => {
      await api('/api/survey/end', {}); await p.waitForTimeout(1200);
      await api("/api/survey/close", {}); await p.waitForTimeout(1200);
      await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1000);
      await p.locator('#templates tr[data-template="Team.spyhop-template.zip"]').locator('.tpl-use').click(); await p.waitForTimeout(1500);
      if (await p.locator('table.tpl-parts tr.tpl-waits').count()) throw new Error('still waits');
      await p.click('#btn-tpl-use'); await p.waitForTimeout(400);
      await p.click('.modal button:has-text("Use it")'); await p.waitForTimeout(1800);
      const w = await p.evaluate(() => wsr.S.config.lists.weather.map((r) => r.name));
      if (w.includes('Smoke')) throw new Error(w.join(','));
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); T.fails++; }
    } },
  { name: 'Unit guess, survey ends layer, copy forward, effort colors, Alt', server: 'NOSURVEY=1', // was ui084.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui084_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
    await p.click('.modal button:has-text("Not now"), .modal button:has-text("Close")').catch(() => {});



    await step('Survey start and end: in the layers menu, in step with Settings → General', async () => {
      await p.evaluate(() => { wsr.showTab('settings'); if (wsr.paneLayout().max !== 'util') wsr.setPaneMax('util'); }); await p.waitForTimeout(500);
      await p.evaluate(() => { wsr.setPaneMax('util'); }); await p.waitForTimeout(400);
      await p.evaluate(() => wsr.map.layerControl.expand()); await p.waitForTimeout(200);
      const lab = p.locator('.leaflet-control-layers-overlays label:has-text("Survey start and end")');
      if (await lab.locator('input').isChecked()) throw new Error('on by default (0.98: off)');
      await lab.locator('input').check(); await p.waitForTimeout(800);
      if ((await boot()).config.display.show_survey_ends !== '1') throw new Error('not saved from the menu (on)');
      await lab.locator('input').uncheck(); await p.waitForTimeout(800);
      if ((await boot()).config.display.show_survey_ends !== '0') throw new Error('not saved from the menu');
      await p.evaluate(() => wsr.map.layerControl.collapse());
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      if (await p.locator('#show-survey-ends').isChecked()) throw new Error('Settings not in step');
      await p.locator('#show-survey-ends').check(); await p.waitForTimeout(800);
      if (!(await p.evaluate(() => wsr.map.map.hasLayer(wsr.map.layers.surveyLabels)))) throw new Error('the layer is not back on');
    });

    await step('Template → Tables → Effort: Copy forward, saved where it differs from the default', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
      const heads = await p.locator('#tbl-builtin thead th').allInnerTexts();
      if (!heads.includes('Copy forward')) throw new Error(heads.join('|'));
      if (await p.locator('#tbl-builtin tr[data-key=DateTime] .b-copy').count()) throw new Error('Time can be copied');
      if (!(await p.locator('#tbl-builtin tr[data-key=Visibility] .b-copy').isChecked())) throw new Error('Vis not copied by default');
      if (await p.locator('#tbl-builtin tr[data-key=Altitude] .b-copy').isChecked()) throw new Error('Alt copied by default');
      await p.locator('#tbl-builtin tr[data-key=Visibility] .b-copy').uncheck(); await p.waitForTimeout(200);
      await p.click('#tables-save'); await p.waitForTimeout(1500);
      const eff = (await boot()).config.tables.find((t) => t.key === 'effort');
      const vis = eff.columns.find((c) => c.key === 'Visibility');
      if (vis.copy !== false) throw new Error(JSON.stringify(vis));
      await p.locator('#tbl-builtin tr[data-key=Visibility] .b-copy').check(); await p.waitForTimeout(200);
      await p.click('#tables-save'); await p.waitForTimeout(1500);
    });

    await step('Dropdowns: Effort colors are names (the color-name list works), cues are short', async () => {
      const c = (await boot()).config;
      const eff = Object.fromEntries(c.lists.effort.map((r) => [r.name, r.color]));
      if (eff.ON !== 'green' || eff.ERROR !== 'red') throw new Error(JSON.stringify(eff));
      const cues = c.lists.cues.map((r) => r.name).join('|');
      if (cues !== 'Blow|Body|Sub|Splash|Breach|Other') throw new Error(cues);
      await p.evaluate(() => { wsr.ddTab = 'effort'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(500);
      if (!/green/.test(await p.locator('#pane-dropdowns .color-cell .color-select').nth(1).innerText())) throw new Error('not shown by name');   // 0.86: the chooser
    });

    await step('A survey: Alt in Sightings and Effort, the unit fixed with a note; Other not flagged; an inserted sighting has a heading', async () => {
      await api('/api/settings', { updates: { observer_altitude: '10' } });
      await api('/api/survey/start', { name: 'A84', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org' } });
      await p.waitForTimeout(3000);
      const keys = (tab) => p.evaluate((t) => wsr.grids[t].cols.map((c) => c.key), tab);
      if (!(await keys('sightings')).includes('Altitude')) throw new Error('no Alt in Sightings');
      if (!(await keys('effort')).includes('Altitude')) throw new Error('no Alt in Effort');
      const e = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } })).row;
      if (e.Altitude !== '10') throw new Error(JSON.stringify(e.Altitude));
      await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(500);      // 0.85: the unit is in Data collection
      if (!(await p.locator('#altitude-unit').isDisabled())) throw new Error('not locked');
      const s1 = (await api('/api/tab/sightings/add', { prefill: { Species: 'Other', Count: '1', Distance: '800' } })).row;
      if (s1.DistUnit !== 'm') throw new Error('unit not guessed: ' + s1.DistUnit);
      await p.waitForTimeout(1200);
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } });
      const ins = (await api('/api/tab/sightings/insert', { id: s1.RowID, method: 'previous', where: 'after' })).row;
      if (!ins || ins.VesHdg === '' || ins.VesHdg == null) throw new Error('no heading: ' + JSON.stringify(ins));
      const qc = await api('/api/qc', {});
      if ((qc.report || qc).issues.some((i) => /placeholder/.test(i.message))) throw new Error('Other flagged');
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
]);
