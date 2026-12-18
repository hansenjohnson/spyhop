// Surveys: start, end, close, open, packages, folders (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { run } = require('./lib');

run('survey', [
  { name: 'Start, add, end, close, open, delete', server: 'NOSURVEY=1', // was ui_survey.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_survey_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
    const boot = () => api('/api/bootstrap');
    const modalBtn = async (re) => { await p.locator('.modal-buttons button').filter({ hasText: re }).first().click(); await p.waitForTimeout(700); };
    const status = () => p.locator('#status').innerText();
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('no survey open: the status bar says so; Start New Survey… asks for the name and details', async () => {
      if (!/No survey open/i.test(await status())) throw new Error(await status());
      await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
      await p.locator('#pane-survey button:has-text("Start New Survey…")').first().click(); await p.waitForTimeout(800);
      if (await p.locator('.modal-buttons button:has-text("Start without saving")').count()) await modalBtn(/Start without saving/);
      await p.locator('.modal .stack input[type=text]').fill('Day 1');
      const form = p.locator('.modal .meta-form');
      await form.locator('label[data-meta=platform_name] input').fill('R/V Test');
      await form.locator('label[data-meta=platform_type] select').selectOption('Shipboard');
      await form.locator('label[data-meta=organization] input').fill('Test org');
      await form.locator('label[data-meta=chief_scientist] input').fill('A. Person');
      await modalBtn(/^Start$/);
      for (let i = 0; i < 3 && !(await boot()).survey; i++) {          // the GPS and clock checks, if they ask
        const go = p.locator('.modal-buttons button').filter({ hasText: /Start anyway|Continue|Start/ });
        if (await go.count()) await go.first().click();
        await p.waitForTimeout(1200);
      }
      const s = await boot();
      if (s.survey?.prefix !== 'Day 1' || !s.survey.active) throw new Error(JSON.stringify(s.survey));
      if (s.tables.effort.rows[0]?.Effort !== 'Start') throw new Error('no Start row');
      if (!/Survey: Day 1/.test(await status()) || !/Tracking/.test(await status())) throw new Error(await status());
    });

    await step('Add row in Sightings makes a numbered sighting at the vessel’s position', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      await p.click('#pane-sightings .toolbar button:has-text("Add row")'); await p.waitForTimeout(800);
      const r = (await boot()).tables.sightings.rows;
      if (r.length !== 1 || r[0].SightNo !== '1' || !r[0].PlatformLat || !r[0].PlatformLon) throw new Error(JSON.stringify(r));
    });

    await step('End Survey…: an End row, the survey ended (no new rows), tracking off', async () => {
      await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
      await p.click('#pane-survey button:has-text("End Survey…")'); await p.waitForTimeout(400);
      await modalBtn(/End survey/);
      const s = await boot();
      if (s.tables.effort.rows.at(-1).Effort !== 'End' || s.survey.active) throw new Error(JSON.stringify(s.survey));
      if (!/ended/.test(await status())) throw new Error(await status());
      const r = await api('/api/tab/sightings/add', {});
      if (r.ok !== false) throw new Error('a row was added to an ended survey');
    });

    await step('Close Survey…, then Survey → Saved lists it; Open brings it back', async () => {
      await p.click('#pane-survey button:has-text("Close Survey…")'); await p.waitForTimeout(400);
      await modalBtn(/Close survey/);
      if ((await boot()).survey) throw new Error('still open');
      await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(600);
      const row = p.locator('#pane-saved .survey-list tbody tr', { hasText: 'Day 1' });
      if (!(await row.count())) throw new Error(await p.locator('#pane-saved').innerText());
      await row.locator('button:has-text("Open")').click(); await p.waitForTimeout(1500);
      if ((await boot()).survey?.prefix !== 'Day 1') throw new Error('not opened');
    });

    await step('Delete Survey Data…: two confirmations (the name typed), then the folder is gone', async () => {
      await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
      await p.click('#pane-survey button:has-text("Delete Survey Data…")'); await p.waitForTimeout(400);
      await p.locator('.modal-buttons button.primary, .modal-buttons button.danger').first().click(); await p.waitForTimeout(500);
      await p.locator('.modal input').fill('Day 1');
      await modalBtn(/Delete everything/); await p.waitForTimeout(800);
      if ((await boot()).survey) throw new Error('still open');
      if (fs.existsSync('/tmp/wsrdata/data/Day 1/Day 1_sightings.csv')) throw new Error('files still there');
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'The version recorded with a survey', server: '', // was ui_about.js
    fn: async ({ b, T }) => {
    const version = fs.readFileSync(path.join(__dirname, '..', '..', 'spyhop', '__init__.py'), 'utf8').match(/__version__ = "([^"]+)"/)[1];
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_about_fail${T.fails}.png` }).catch(() => {}); } };
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step(`the status bar and About say Spyhop ${version}`, async () => {
      const badge = (await p.locator('#sf-version').innerText()).trim();
      if (badge !== `Spyhop ${version}`) throw new Error(badge);
      await p.click('#sf-version'); await p.waitForTimeout(600);
      if (!(await p.locator('#pane-about').isVisible()) || !(await p.locator('#pane-about').innerText()).includes(version)) throw new Error('About');
    });

    await step('the survey details record the version it was started with', async () => {
      const m = fs.readFileSync('/tmp/wsrdata/data/Survey/Survey_metadata.csv', 'utf8');
      if (!new RegExp(`spyhop_version_created,[^,]*,${version.replace(/\./g, '\\.')}`).test(m)) throw new Error(m.slice(0, 400));
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'One folder per survey; survey packages', server: '', // was ui036.js
    fn: async ({ b, T }) => {
  const D = '/tmp/wsrdata/data';
    const ctx = await b.newContext({ viewport: { width: 1360, height: 860 }, acceptDownloads: true });
    const p = await ctx.newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui036_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const survey = () => p.evaluate(() => { wsr.showTab('survey'); return wsr.S.survey; });
    let pkgPath = '/tmp/ui036_pkg.zip';

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '2' } });
    await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1' } });
    await p.waitForTimeout(600);

    await step('the survey has a folder of its own, with a copy of its template', async () => {
      const names = fs.readdirSync(`${D}/Survey`);
      for (const n of ['Survey_sightings.csv', 'Survey_effort.csv', 'Survey_metadata.csv', 'Survey_template.zip']) if (!names.includes(n)) throw new Error(names.join(','));
      if (fs.readdirSync(D).some((n) => /_sightings\.csv$/.test(n))) throw new Error('files at the top');
      await survey(); await p.waitForTimeout(400);
      const row = await p.locator('#survey-template-row').innerText();
      if (!/copy is kept with the survey/.test(row) || !/Same as the current template/.test(row)) throw new Error(row);
      if (await p.locator('#survey-template-note').count()) throw new Error('note shown');
      if (!/Survey/.test(await p.locator('#pane-survey tr:has(th:text-is("Folder"))').innerText())) throw new Error('folder row');
    });

    await step('Save Survey Package…: downloads <survey>.spyhop-survey.zip; no copy kept (0.117)', async () => {
      await p.click('#btn-save-package');
      await p.locator('.modal #pkg-logs').check();
      const [dl] = await Promise.all([p.waitForEvent('download'), p.click('.modal button:has-text("Save")')]);
      if (dl.suggestedFilename() !== 'Survey.spyhop-survey.zip') throw new Error(dl.suggestedFilename());
      await dl.saveAs(pkgPath);
      await p.waitForSelector('.modal:has-text("Survey package saved")');
      await p.click('.modal button:has-text("Done")');
      await p.waitForTimeout(500);
      if (fs.existsSync(`${D}/Survey/exports`) || fs.readdirSync(`${D}/../.exports`).length) throw new Error('a copy was kept');
      const head = fs.readFileSync(pkgPath).subarray(0, 2).toString();
      if (head !== 'PK') throw new Error('not a zip');
    });

    await step('a survey recorded with another template says so, and its template can be used again', async () => {
      await api('/api/survey/end', {}); await api('/api/survey/close', {});   // 0.92: the template is locked while it's open
      await p.waitForTimeout(500);
      const rows = await p.evaluate(() => wsr.S.config.lists.species);
      const r = await api('/api/config/list', { list: 'species', rows: rows.filter((x) => x.name !== 'Fin whale') });
      if (!r.ok) throw new Error(JSON.stringify(r));
      await api('/api/survey/open', { prefix: 'Survey' });
      await p.evaluate(() => wsr.reload()); await p.waitForTimeout(1200);
      await survey(); await p.waitForTimeout(300);
      const note = await p.locator('#survey-template-note').innerText();
      if (!/different template/.test(note) || !/species\.csv/.test(note)) throw new Error(note);
      if (!/Differs from the current template/.test(await p.locator('#survey-template-row').innerText())) throw new Error('row');
      await p.click('#btn-use-survey-template'); await p.waitForTimeout(400);
      await p.click('.modal button:has-text("Close and compare")'); await p.waitForTimeout(1500);   // 0.92
      if (await p.evaluate(() => wsr.utilTab) !== 'templates') throw new Error('not in Templates');
      const res = await p.locator('#tpl-result').innerText();
      if (!/recorded with/.test(res) || !/species\.csv/.test(res)) throw new Error(res.slice(0, 300));
      p.once('dialog', (d) => d.accept());
      await p.click('#btn-tpl-use'); await p.waitForTimeout(400);
      if (await p.locator('.modal button:has-text("Use it")').count()) await p.click('.modal button:has-text("Use it")');
      await p.waitForTimeout(1500);
      if (!(await p.evaluate(() => wsr.S.config.lists.species.some((x) => x.name === 'Fin whale')))) throw new Error('species not back');
      await api('/api/survey/open', { prefix: 'Survey' }); await p.waitForTimeout(800);
      await survey(); await p.waitForTimeout(300);
      if (await p.locator('#survey-template-note').count()) throw new Error('note still there');
    });

    await step('Open Survey Package…: the name is taken, so it opens under a new name (nothing overwritten)', async () => {
      const before = fs.readFileSync(`${D}/Survey/Survey_sightings.csv`, 'utf8');
      await survey(); await p.waitForTimeout(300);
      await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(400);     // 0.72: Survey → Saved
      const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#btn-open-package')]);
      await fc.setFiles(pkgPath);
      await p.waitForSelector('.modal:has-text("Open survey package?")');
      await p.click('.modal button:has-text("Open")');
      await p.waitForSelector('.modal:has-text("That name is taken")');
      if (await p.inputValue('.modal input[type=text]') !== 'Survey (2)') throw new Error('suggestion ' + await p.inputValue('.modal input[type=text]'));
      await p.click('.modal button:has-text("Open")'); await p.waitForTimeout(1800);
      const sv = await survey();
      if (sv?.prefix !== 'Survey (2)') throw new Error(JSON.stringify(sv?.prefix));
      if (await p.evaluate(() => wsr.S.tables.sightings.rows.map((r) => r.Species).join('|')) !== 'Fin whale|Humpback whale') throw new Error('rows');
      if (!fs.existsSync(`${D}/Survey (2)/Survey (2)_template.zip`)) throw new Error(fs.readdirSync(`${D}/Survey (2)`).join(','));
      if (fs.readFileSync(`${D}/Survey/Survey_sightings.csv`, 'utf8') !== before) throw new Error('original changed');
      await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(500);       // 0.72: the list is in Survey → Saved
      const names = await p.locator('#pane-saved .survey-list tbody td:first-child').allInnerTexts();
      if (!names.includes('Survey') || !names.includes('Survey (2)')) throw new Error(names.join(','));
    });

    await step('a file that isn’t a survey package is refused, with a reason', async () => {
      fs.copyFileSync(`${D}/Survey/Survey_template.zip`, '/tmp/ui036_template.zip');
      await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(400);     // 0.72: Survey → Saved
      const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#btn-open-package')]);
      await fc.setFiles('/tmp/ui036_template.zip');
      await p.waitForSelector('.modal:has-text("Open survey package?")');
      await p.click('.modal button:has-text("Open")');
      await p.waitForSelector('.toast:has-text("isn\'t a Spyhop survey package")', { timeout: 5000 });
    });

    await step('Delete Survey Data… removes the survey’s folder', async () => {
      await survey(); await p.waitForTimeout(300);
      await p.click('#pane-survey button:has-text("Delete Survey Data")');
      await p.click('.modal button:has-text("Continue")');
      await p.fill('.modal input[type=text]', 'Survey (2)');
      await p.click('.modal button:has-text("Delete everything")'); await p.waitForTimeout(1200);
      if (fs.existsSync(`${D}/Survey (2)`)) throw new Error('folder still there');
      if (!fs.existsSync(`${D}/Survey/Survey_sightings.csv`)) throw new Error('the other survey went too');
    });

    if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Behaviors with commas; # and the number column', server: 'NOSURVEY=1', // was ui087.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui087_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const wait = (ms) => p.waitForTimeout(ms);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    // a behavior with a comma (lists are fixed during a survey: added first)
    const list = (await api('/api/bootstrap')).config.lists.behaviors;
    await api('/api/config/list', { list: 'behaviors', rows: [...list, { name: 'Logging, resting', code: 'LR', definition: 'Lying still at the surface.' }] });
    await api('/api/survey/start', { name: 'S87', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org' } });
    await wait(2500);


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




    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'The data folder holds only surveys; Hidden columns; the cell editor keeps widths', server: 'NOSURVEY=1', // was ui097.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui097_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const wait = (ms) => p.waitForTimeout(ms);
    const heads = () => p.locator('#pane-sightings table.grid thead th[data-key]').evaluateAll((ths) => ths.map((t) => t.dataset.key));
    const row = (key) => p.locator(`#tbl-builtin tr[data-key="${key}"]`);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    await step('no survey: the data folder is empty, waypoints go to waypoints/, no raw NMEA log', async () => {
      await api('/api/tab/marks/add', { prefill: { Name: 'WP1' } }); await wait(300);
      if (!fs.existsSync('/tmp/wsrdata/waypoints/waypoints.csv')) throw new Error('no waypoints/waypoints.csv');
      if (fs.existsSync('/tmp/wsrdata/data') && fs.readdirSync('/tmp/wsrdata/data').length) throw new Error('data: ' + fs.readdirSync('/tmp/wsrdata/data'));
      const r = await api('/api/nmea/log', { enabled: true });
      if (r.log?.on) throw new Error('logging with no survey');
      await p.evaluate(() => wsr.showTab('nmea')); await wait(600);
      if (!/no survey is open/.test(await p.textContent('#rawlog-status'))) throw new Error(await p.textContent('#rawlog-status'));
      await api('/api/nmea/log', { enabled: false });
    });

    await step('Template → Tables → Sightings: Hidden for Notes; the table starts without it, Columns… shows it here', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(400);
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings] .tbl-name'); await wait(300);
      const hb = row('Notes').locator('.b-hidden');
      if (await hb.isChecked()) throw new Error('hidden to start with');
      await hb.check(); await p.click('#tables-save'); await wait(1500);
      if (!(await api('/api/survey/start', { name: 'S97', meta: { platform_type: 'Shipboard' } })).ok) throw new Error('start');
      await p.reload(); await wait(2500);
      await p.evaluate(() => wsr.showTab('sightings')); await wait(400);
      if ((await heads()).includes('Notes')) throw new Error('Notes shown');
      if (await p.locator('#showcols-sightings').isVisible()) throw new Error('Show hidden columns for a template default');
      await p.click('#columns-sightings');
      await p.click('#columns-list .col-chip[data-key=Notes]'); await p.click('#columns-show');
      await p.click('.modal button:has-text("Save")'); await wait(600);
      if (!(await heads()).includes('Notes')) throw new Error('not shown by Columns…');
      const lay = (await api('/api/bootstrap')).config.settings.column_layout?.sightings || {};
      if (JSON.stringify(lay.shown) !== '["Notes"]' || (lay.hidden || []).length) throw new Error(JSON.stringify(lay));
    });

    await step('editing a cell keeps every column’s width', async () => {
      for (const sp of ['Fin whale', 'Humpback whale']) await api('/api/tab/sightings/add', { prefill: { Species: sp, Count: '2' } });
      await wait(1200);
      const widths = () => p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => Math.round(t.getBoundingClientRect().width)));
      const tbl = () => p.locator('#pane-sightings table.grid').evaluate((t) => Math.round(t.getBoundingClientRect().width));
      const before = [await widths(), await tbl()];
      for (const key of ['Count', 'Notes', 'Species']) {
        await p.dblclick(`#pane-sightings tbody tr:first-child td[data-key=${key}]`); await wait(300);
        if (!(await p.locator('#pane-sightings td.editing .cell-editor').count())) throw new Error('no editor ' + key);
        const now = [await widths(), await tbl()];
        if (JSON.stringify(now) !== JSON.stringify(before)) throw new Error(`${key}: ${JSON.stringify(before)} → ${JSON.stringify(now)}`);
        if (key === 'Count') await p.locator('#pane-sightings td.editing').screenshot({ path: '/tmp/ui097_edit.png' });
        await p.keyboard.press('Escape'); await wait(200);
      }
      await p.dblclick('#pane-sightings tbody tr:first-child td[data-key=Count]'); await wait(200);
      await p.keyboard.press('Control+A'); await p.keyboard.type('5'); await p.keyboard.press('Enter'); await wait(800);
      const rows = (await api('/api/bootstrap')).tables.sightings.rows;
      if (!rows.some((r) => r.Count === '5')) throw new Error('not saved');
    });

    await step('closed: no exports folder; Export GPX of a route downloads', async () => {
      await api('/api/survey/end', {}); await api('/api/survey/close', {}); await wait(500);
      const o = await api('/api/open', { what: 'exports' });
      if (o.ok) throw new Error(JSON.stringify(o));   // 0.117: there's no exports folder at all
      if ((await p.evaluate(() => fetch('/api/plan/gpx', { method: 'POST', body: '{}' }).then((r) => r.status))) !== 404) throw new Error('plan/gpx still there');
      const dirs = fs.readdirSync('/tmp/wsrdata/data');
      if (dirs.join() !== 'S97') throw new Error('data: ' + dirs);
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'Checklists: edited in the template, shown by their triggers, ticked, signed off and kept (0.118)', server: 'NOSURVEY=1 CHECKLISTS=1',
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_survey_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
    const boot = () => api('/api/bootstrap');
    const wait = (ms) => p.waitForTimeout(ms);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    await step('Template → Checklists: Spyhop’s two (Before and After a survey); a new one shown when Species is Humpback whale', async () => {
      await p.evaluate(() => wsr.showTab('tplchecklists')); await wait(500);
      const names = await p.locator('#pane-tplchecklists .ck-ed-pick b').allInnerTexts();
      if (names.join() !== 'Before a survey,After a survey') throw new Error(names.join());
      if (await p.inputValue('#ck-trigger') !== 'start') throw new Error(await p.inputValue('#ck-trigger'));
      await p.click('#ck-new'); await wait(300);
      await p.fill('#ck-title', 'Entangled whale');
      await p.selectOption('#ck-trigger', 'value'); await wait(300);
      await p.selectOption('#ck-trig-table', 'sightings'); await wait(300);
      await p.selectOption('#ck-trig-column', 'Species'); await wait(300);
      await p.fill('#ck-trig-value', 'Humpback whale');
      await p.locator('#pane-tplchecklists .ck-ed-text').first().fill('Call the entanglement hotline');
      await p.locator('#pane-tplchecklists .ck-ed-req').first().check();
      await p.click('#ck-add-item'); await wait(300);
      await p.locator('#pane-tplchecklists .ck-ed-text').nth(1).fill('Photograph the gear');
      await p.locator('#pane-tplchecklists .ck-ed-indent').nth(1).click(); await wait(300);
      await p.click('#ck-save'); await wait(1500);
      const c = (await boot()).config.checklists.find((x) => x.key === 'entangled_whale');
      if (!c || c.trigger.column !== 'Species' || c.trigger.value !== 'Humpback whale' || c.items.length !== 2 || !c.items[0].required || c.items[1].level !== 1) throw new Error(JSON.stringify(c));
    });

    await step('Start New Survey… shows Before a survey first: required left, ticks, N/A, a note, signed off from the Crew list; then the survey details', async () => {
      await p.evaluate(() => wsr.showTab('survey')); await wait(400);
      await p.locator('#pane-survey button:has-text("Start New Survey…")').first().click(); await wait(800);
      if (await p.locator('.modal-buttons button:has-text("Start without saving")').count()) { await p.locator('.modal-buttons button:has-text("Start without saving")').click(); await wait(700); }
      if (!/Before a survey/.test(await p.locator('#ck-panel .ck-title').innerText())) throw new Error(await p.locator('#ck-panel .ck-title').innerText());
      if (!/anyway \(1 required left\)/.test(await p.innerText('#ck-go'))) throw new Error(await p.innerText('#ck-go'));   // 0.119: the GPS one ticked by Spyhop
      const gps = p.locator('.ck-item').nth(3);
      if (!(await gps.locator('input[type=checkbox]').isChecked()) || !/Spyhop/.test(await gps.locator('.ck-who').innerText()) || !/Position \d+ s old/.test(await gps.locator('.ck-live.ok').innerText())) throw new Error(await gps.innerText());
      const items = p.locator('.ck-item');
      await items.nth(0).locator('input[type=checkbox]').check(); await wait(600);
      await items.nth(1).locator('.ck-note').fill('J. Ortiz, every 2 h'); await items.nth(1).locator('.ck-note').press('Tab'); await wait(600);
      await items.nth(2).locator('.ck-na').click(); await wait(600);
      await items.nth(3).locator('input[type=checkbox]').check(); await wait(600);
      if (!/Laptop/.test(await items.nth(0).locator('.ck-who').innerText())) throw new Error('who');
      if (!/anyway \(not signed off\)/.test(await p.innerText('#ck-go'))) throw new Error(await p.innerText('#ck-go'));
      await p.selectOption('#ck-signoff', 'Observer 1 (OBS1)'); await wait(800);
      if (await p.innerText('#ck-go') !== 'Continue to the survey details') throw new Error(await p.innerText('#ck-go'));
      await p.click('#ck-go'); await wait(800);
      await p.locator('.modal .stack input[type=text]').fill('Day 1');
      await p.locator('.modal .meta-form label[data-meta=platform_type] select').selectOption('Shipboard');
      await p.locator('.modal-buttons button').filter({ hasText: /^Start$/ }).click(); await wait(1000);
      for (let i = 0; i < 3 && !(await boot()).survey; i++) {
        const go = p.locator('.modal-buttons button').filter({ hasText: /Start anyway|Continue|Start/ });
        if (await go.count()) await go.first().click();
        await wait(1200);
      }
      const s = await boot();
      const run = s.checklists.runs[0];
      if (!s.survey || s.checklists.pending.length || run?.key !== 'before' || run.signed?.by !== 'Observer 1 (OBS1)' || run.left) throw new Error(JSON.stringify(s.checklists));
    });

    await step('a Humpback whale sighting shows Entangled whale at once (from the row); the gear item is a sub-item', async () => {
      await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale' } }); await wait(1500);
      if (!/Entangled whale/.test(await p.locator('#ck-panel .ck-title').innerText())) throw new Error('not shown');
      if (!/Sightings row 1/.test(await p.locator('.ck-win .hint').first().innerText())) throw new Error(await p.locator('.ck-win .hint').first().innerText());
      if (await p.locator('.ck-item.sub').count() !== 1) throw new Error('sub');
      await p.locator('.ck-item').first().locator('input[type=checkbox]').check(); await wait(500);
      await p.click('#ck-later'); await wait(500);
    });

    await step('End Survey… then After a survey; a button opens the part of Spyhop (Error check) and the panel stays open (0.120)', async () => {
      await p.click('#pane-survey button:has-text("End Survey…")'); await wait(400);
      await p.locator('.modal-buttons button').filter({ hasText: /End survey/ }).click(); await wait(1800);
      if (!/After a survey/.test(await p.locator('#ck-panel .ck-title').innerText())) throw new Error('not shown');
      await p.locator('.ck-act').first().click(); await wait(800);
      if (!(await p.locator('#pane-qc').isVisible())) throw new Error('not Error check');
      const q = (await api('/api/qc', {})).report.issues.filter((x) => x.check === 'Checklists').map((x) => x.message);
      if (q.length !== 1 || !/^After a survey \(time 1\): 2 required items not ticked/.test(q[0])) throw new Error(JSON.stringify(q));
    });

    await step('After a survey shows how Spyhop’s checks stand; its Export Data… button ticks the template’s boxes, and saving it ticks the item (0.119)', async () => {
      const cl = (await boot()).config.checklists;
      cl.find((c) => c.key === 'after').items.find((i) => i.check === 'exported').formats = ['merged', 'gpx'];
      const r = await api('/api/config/checklists', { checklists: cl });
      if (!r.ok) throw new Error(JSON.stringify(r));
      await wait(1500);
      await p.evaluate(() => wsr.showTab('checklists')); await wait(400);
      if (!/After a survey/.test(await p.locator('#ck-panel .ck-title').innerText())) throw new Error('the panel didn’t stay open');
      const live = await p.locator('.ck-live').allInnerTexts();
      if (!live.some((t) => /^\d+ errors?, \d+ warnings?$/.test(t)) || !live.includes('No survey notes yet') || !live.includes('Not saved yet')) throw new Error(live.join(' | '));
      await p.locator('.ck-item:has-text("Data exported") .ck-act').click(); await wait(1000);
      const ticked = await p.locator('.export-choices input[type=checkbox]:checked').evaluateAll((xs) => xs.map((x) => x.id).join());
      if (ticked !== 'export-merged,export-gpx') throw new Error(ticked);
      const dl = p.waitForEvent('download');
      await p.locator('.modal-buttons button.primary').click();
      await dl; await wait(1500);
      await p.locator('.modal-buttons button:has-text("Done")').click().catch(() => {}); await wait(400);
      const run = (await boot()).checklists.runs.find((x) => x.key === 'after');
      const it = run.items.find((i) => i.check === 'exported');
      if (run.marks[it.id]?.done !== 'yes' || run.marks[it.id].by !== 'Spyhop') throw new Error(JSON.stringify(run.marks));
    });

    await step('Tools → Checklists lists them and the times gone through; the survey keeps them in its checklists file', async () => {
      await p.evaluate(() => wsr.showTab('checklists')); await wait(500);
      const txt = await p.locator('#pane-checklists').innerText();
      if (!/Gone through in Day 1/.test(txt) || !/Signed off by Observer 1/.test(txt) || !/After a survey\s+\S+\s+1 of 5 · 1 required left/.test(txt)) throw new Error(txt.slice(0, 500));
      await p.click('#ck-close'); await wait(300);
      await p.locator('#pane-checklists .ck-runs button:not(.ck-delete)').last().click(); await wait(500);
      if (!/After a survey|Entangled whale|Before a survey/.test(await p.locator('#ck-panel .ck-title').innerText())) throw new Error('not opened');
      await p.click('#ck-later'); await wait(300);
      const csv = fs.readFileSync('/tmp/wsrdata/data/Day 1/Day 1_checklists.csv', 'utf8');
      if (!/Observer 1 \(OBS1\)/.test(csv) || !/J\. Ortiz, every 2 h/.test(csv) || !/entangled_whale/.test(csv) || !/,NA,/.test(csv)) throw new Error(csv.slice(0, 600));
    });

    await step('Edited after it started: Delete the run (it asks; the record loses it; its panel closes), then Review starts it from the edited checklist (0.123)', async () => {
      const cl = (await boot()).config.checklists;
      cl.find((c) => c.key === 'after').items.push({ id: 'logbook', kind: 'tick', text: 'Logbook filled in', level: 0, required: false, na: false, action: '' });
      if (!(await api('/api/config/checklists', { checklists: cl })).ok) throw new Error('not saved');
      await wait(800);
      let runs = (await boot()).checklists.runs.filter((r) => r.key === 'after');
      if (runs.length !== 1 || runs[0].items.some((i) => i.id === 'logbook')) throw new Error('the started one changed: ' + JSON.stringify(runs.map((r) => r.items.length)));
      await p.evaluate(() => wsr.showTab('checklists')); await wait(400);
      const heads = await p.locator('#pane-checklists .ck-defs button').allInnerTexts();
      if (!heads.every((t) => t === 'Review')) throw new Error(heads.join('|'));
      const row = p.locator('#pane-checklists .ck-runs tr', { hasText: 'After a survey' });
      if (!/Continue/.test(await row.locator('button').first().innerText())) throw new Error('not Continue');
      await row.locator('button').first().click(); await wait(400);          // open in the panel: Delete closes it
      if (!await p.locator('#ck-panel').isVisible()) throw new Error('panel not open');
      await p.click('#ck-fold'); await wait(300);                              // folded to its chip (the panel can lie over the list)
      if (!/After a survey/.test(await p.locator('#sf-checklists').innerText())) throw new Error('no chip');
      await row.locator('.ck-delete').click(); await p.waitForSelector('.modal');
      if (!/can't be undone/.test(await p.locator('.modal').innerText())) throw new Error(await p.locator('.modal').innerText());
      await p.click('.modal-buttons button:has-text("Delete")'); await wait(900);
      runs = (await boot()).checklists.runs.filter((r) => r.key === 'after');
      if (runs.length) throw new Error('still there');
      if (await p.locator('#ck-panel').isVisible()) throw new Error('its panel stayed open');
      if (/After a survey/.test(await p.locator('#sf-checklists').innerText().catch(() => ''))) throw new Error('its chip stayed');
      const csv = fs.readFileSync('/tmp/wsrdata/data/Day 1/Day 1_checklists.csv', 'utf8');
      if (/,after,/.test(csv) || !/entangled_whale/.test(csv)) throw new Error(csv.slice(0, 600));
      await p.locator('#pane-checklists .ck-defs tr[data-key=after] button').click(); await wait(800);
      runs = (await boot()).checklists.runs.filter((r) => r.key === 'after');
      if (runs.length !== 1 || !runs[0].items.some((i) => i.id === 'logbook')) throw new Error('not from the edited checklist');
      if (!/Logbook filled in/.test(await p.locator('#ck-panel').innerText())) throw new Error('not shown');
      await p.click('#ck-later'); await wait(300);
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'A finished checklist lets Start New Survey… go on: no loop (0.119.1)', server: 'NOSURVEY=1 CHECKLISTS=1',
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_survey_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
    const boot = () => api('/api/bootstrap');
    const wait = (ms) => p.waitForTimeout(ms);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);
    const start = async () => {
      await p.evaluate(() => wsr.showTab('survey')); await wait(400);
      await p.locator('#pane-survey button:has-text("Start New Survey…")').first().click(); await wait(1200);
      if (await p.locator('.modal-buttons button:has-text("Start without saving")').count()) { await p.locator('.modal-buttons button:has-text("Start without saving")').click(); await wait(900); }
      return (await p.locator('.modal h3').count()) ? p.locator('.modal h3').first().innerText() : p.locator('#ck-panel:not([hidden]) .ck-title').innerText();
    };

    await step('a long Before a survey (20 items): ticked and signed off at the bottom; the list stays where it was scrolled while Spyhop checks', async () => {
      const items0 = [{ kind: 'section', text: 'Safety' }, { kind: 'note', text: 'Ground contact', required: true },
        ...Array.from({ length: 14 }, (_, i) => ({ kind: 'tick', text: `Check ${i + 1}`, na: i % 3 === 0 })),
        { kind: 'check', check: 'gps', text: 'GPS', required: true }, { kind: 'check', check: 'internet', text: 'Internet use' },
        { kind: 'check', check: 'template', text: 'Template saved' }, { kind: 'reminder', text: 'Sampling priorities' }];
      const cl = { checklists: [{ title: 'Before a survey', trigger: { on: 'start' }, signoff: true, items: items0 }] };
      if (!(await api('/api/config/checklists', cl)).ok) throw new Error('not saved');
      await wait(1500);
      if (!/Before a survey/.test(await start())) throw new Error('not shown');
      const items = p.locator('.ck-item');
      for (let i = 0; i < await items.count(); i++) {
        const cb = items.nth(i).locator('input[type=checkbox]');
        if (!(await cb.isChecked()) && !(await cb.isDisabled())) { await cb.check(); await wait(300); }
      }
      await p.locator('#ck-signoff').scrollIntoViewIfNeeded();
      const before = await p.locator('.ck-win').evaluate((e) => e.scrollTop);
      await wait(6000);                                                     // a check every 5 s
      const after = await p.locator('.ck-win').evaluate((e) => e.scrollTop);
      if (!before || Math.abs(after - before) > 2) throw new Error(`scrolled ${before} → ${after}`);
      await p.selectOption('#ck-signoff', { index: 1 }); await wait(800);
      if (await p.innerText('#ck-go') !== 'Continue to the survey details') throw new Error(await p.innerText('#ck-go'));
    });

    await step('closed with Finish later, then Start New Survey… again: straight to the survey details (the finished one counts)', async () => {
      await p.click('#ck-later'); await wait(500);
      const t = await start();
      if (t !== 'Start new survey') throw new Error(t);
      await p.locator('.modal-buttons button').filter({ hasText: /^Cancel$/ }).click(); await wait(500);
      if (await start() !== 'Start new survey') throw new Error('asked again after cancelling the details');
      await p.locator('.modal .stack input[type=text]').fill('Loop');
      await p.locator('.modal .meta-form label[data-meta=platform_type] select').selectOption('Shipboard');
      await p.locator('.modal-buttons button').filter({ hasText: /^Start$/ }).click(); await wait(1000);
      for (let i = 0; i < 3 && !(await boot()).survey; i++) {
        const go = p.locator('.modal-buttons button').filter({ hasText: /Start anyway|Continue|Start/ });
        if (await go.count()) await go.first().click();
        await wait(1200);
      }
      const s = await boot();
      if (!s.survey || s.checklists.runs[0]?.signed?.by == null) throw new Error(JSON.stringify(s.checklists).slice(0, 300));
    });

    await step('the next survey: a new checklist; Continue anyway (ignoring it) goes on, and isn’t asked again if the details are cancelled', async () => {
      await api('/api/survey/end', {}); await wait(1500);
      if (await p.locator('#ck-panel:not([hidden]) #ck-later').count()) { await p.click('#ck-later'); await wait(400); }
      await api('/api/survey/close', {}); await wait(1500);
      if (!/Before a survey/.test(await start())) throw new Error('not shown for the next survey');
      if (!/anyway/.test(await p.innerText('#ck-go'))) throw new Error(await p.innerText('#ck-go'));
      await p.click('#ck-go'); await wait(800);
      if (await p.locator('.modal h3').first().innerText() !== 'Start new survey') throw new Error('not the details');
      await p.locator('.modal-buttons button').filter({ hasText: /^Cancel$/ }).click(); await wait(500);
      if (await start() !== 'Start new survey') throw new Error('asked again');
      await p.locator('.modal-buttons button').filter({ hasText: /^Cancel$/ }).click(); await wait(300);
    });

    await step('the panel doesn’t block Spyhop: lower right at first; rows can be added under it; folded into a status-bar chip and opened again (0.120)', async () => {
      const st = await api('/api/survey/start', { name: 'Panel', meta: { platform_type: 'Shipboard' } });
      if (!st.ok) throw new Error(JSON.stringify(st));
      await wait(1500);
      await p.evaluate(() => { localStorage.removeItem('wsr.checklistPanel'); wsr.checklists.manual('before_a_survey'); }); await wait(1200);
      const box = await p.locator('#ck-panel').boundingBox();
      if (!box || Math.abs(box.x + box.width - 1424) > 4 || Math.abs(box.y + box.height - 884) > 4) throw new Error(JSON.stringify(box));
      const n0 = (await boot()).tables.sightings.rows.length;
      await p.evaluate(() => wsr.showTab('sightings')); await wait(300);
      await p.locator('#pane-sightings button:has-text("Add row")').click(); await wait(1000);
      if ((await boot()).tables.sightings.rows.length !== n0 + 1) throw new Error('no row added with the panel open');
      await p.click('#ck-fold'); await wait(300);
      if (await p.locator('#ck-panel').isVisible()) throw new Error('not folded');
      const chip = p.locator('#sf-checklists .ck-chip');
      if (await chip.count() !== 1 || !/Before a survey · \d+ of \d+/.test(await chip.innerText())) throw new Error('no chip');
      await chip.click(); await wait(500);
      if (!(await p.locator('#ck-panel').isVisible())) throw new Error('not opened from the chip');
    });

    await step('moved and resized: kept on this computer, there again after a reload (0.120)', async () => {
      const h = await p.locator('#ck-panel .ck-head').boundingBox();
      await p.mouse.move(h.x + 60, h.y + 12); await p.mouse.down(); await p.mouse.move(300, 200, { steps: 6 }); await p.mouse.up(); await wait(300);
      await p.locator('#ck-panel').evaluate((e) => { e.style.width = '520px'; e.style.height = '400px'; }); await wait(900);
      const kept = await p.evaluate(() => JSON.parse(localStorage.getItem('wsr.checklistPanel')));
      if (Math.abs(kept.left - 240) > 4 || Math.abs(kept.top - 188) > 4 || kept.width !== 520 || kept.height !== 400) throw new Error(JSON.stringify(kept));
      await p.reload(); await wait(2500);
      await p.evaluate(() => { wsr.checklists.manual('before_a_survey'); }); await wait(1000);
      const b2 = await p.locator('#ck-panel').boundingBox();
      if (Math.abs(b2.x - kept.left) > 2 || Math.abs(b2.y - kept.top) > 2 || Math.abs(b2.width - 520) > 2) throw new Error(JSON.stringify(b2));
      await p.click('#ck-close'); await wait(300);
      if (await p.locator('#sf-checklists .ck-chip').count()) throw new Error('chip left after closing');
    });

    await step('Survey notes stay in their box once saved (clicking away) and after the pane is drawn again (0.121)', async () => {
      await p.evaluate(() => wsr.showTab('survey')); await wait(400);
      await p.fill('#survey-notes', 'Calm day, good sightings.');
      await p.click('#pane-survey h3 >> nth=0'); await wait(1500);
      if (await p.inputValue('#survey-notes') !== 'Calm day, good sightings.') throw new Error(JSON.stringify(await p.inputValue('#survey-notes')));
      await p.evaluate(() => wsr.renderSurvey()); await wait(300);
      if (await p.inputValue('#survey-notes') !== 'Calm day, good sightings.') throw new Error('gone after drawing again');
      if ((await boot()).survey.meta.survey_notes !== 'Calm day, good sightings.') throw new Error('not saved');
    });

    if (errs.length) { console.log('page errors:', errs.slice(0, 5)); T.fails++; }
    } },
]);