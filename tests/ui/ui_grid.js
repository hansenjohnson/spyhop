// Typing in the tables (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');

const { run } = require('./lib');

run('grid', [
  { name: 'Drop-downs, numbers, checklists, undo, insert, delete', server: '', // was ui_grid.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_grid_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
    const rows = async () => (await api('/api/bootstrap')).tables.sightings.rows;
    const cell = (id, key) => p.evaluate(([id, key]) => { wsr.showTab('sightings'); wsr.grids.sightings.select(id, key); }, [id, key]);
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    let id;

    await step('Add row, then type in Species: the list narrows as you type and Enter picks', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      await p.click('#pane-sightings .toolbar button:has-text("Add row")'); await p.waitForTimeout(800);
      id = (await rows())[0].RowID;
      await cell(id, 'Species'); await p.waitForTimeout(200);
      await p.keyboard.type('humpb'); await p.waitForTimeout(400);
      const items = await p.locator('.dropdown .dd-item').evaluateAll((a) => a.map((x) => x.dataset.name));
      if (items[0] !== 'Humpback whale') throw new Error(items.slice(0, 5).join('|'));
      await p.keyboard.press('Enter'); await p.waitForTimeout(700);
      if ((await rows())[0].Species !== 'Humpback whale') throw new Error('not saved');
    });

    await step('a number cell takes a number and refuses a word', async () => {
      await cell(id, 'Count'); await p.keyboard.type('3'); await p.keyboard.press('Enter'); await p.waitForTimeout(700);
      if ((await rows())[0].Count !== '3') throw new Error('count ' + (await rows())[0].Count);
      await cell(id, 'Count'); await p.keyboard.type('lots'); await p.keyboard.press('Enter'); await p.waitForTimeout(700);
      if ((await rows())[0].Count !== '3') throw new Error('a word was saved');
      await p.keyboard.press('Escape');
    });

    await step('Behaviors: several ticked with Space, saved with Enter', async () => {
      await cell(id, 'Behaviors'); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
      const items = p.locator('.ms-list .ms-item:not(.dd-hidden)');
      const want = (await items.evaluateAll((a) => a.map((x) => x.querySelector('span:not(.dd-code)').textContent))).slice(0, 2);
      if (want.length !== 2) throw new Error('no list: ' + want.join('|'));
      await p.keyboard.press('Space'); await p.waitForTimeout(150);              // the first ticked
      await p.keyboard.press('ArrowDown'); await p.keyboard.press('Space'); await p.waitForTimeout(150);
      await p.keyboard.press('Enter'); await p.waitForTimeout(800);
      const got = (await rows())[0].Behaviors.split(';').map((x) => x.trim());
      if (want.some((n) => !got.includes(n))) throw new Error(`${want} → ${got}`);
    });

    await step('Undo takes the last change back; Redo puts it back', async () => {
      const before = (await rows())[0].Behaviors;
      await p.keyboard.press('Escape'); await p.waitForTimeout(200);
      const dis = await p.locator('#undo-sightings').isDisabled();
      await p.click('#undo-sightings'); await p.waitForTimeout(900);
      if ((await rows())[0].Behaviors === before) throw new Error('not undone ' + JSON.stringify([before, dis, (await rows())[0]]));
      await p.click('#redo-sightings'); await p.waitForTimeout(900);
      if ((await rows())[0].Behaviors !== before) throw new Error('not redone');
    });

    await step('Insert row… at a time: the new row goes in time order, with that time', async () => {
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await p.waitForTimeout(500);
      const r0 = await rows();
      const t0 = new Date(r0[0].DateTime), t1 = new Date(r0[1].DateTime);
      const mid = new Date(t0.getTime() + Math.max(1000, (t1 - t0) / 2));
      const hhmmss = await p.evaluate((iso) => { const d = new Date(iso); return d.toTimeString().slice(0, 8); }, mid.toISOString());
      await cell(r0[1].RowID, 'Species');
      await p.click('#pane-sightings .toolbar button:has-text("Insert row")'); await p.waitForTimeout(500);
      await p.locator('.modal input[name=ins-method][value=time]').check();
      await p.fill('#ins-time', hhmmss);
      await p.locator('.modal-buttons button:has-text("Insert")').click(); await p.waitForTimeout(900);
      const r = await rows();
      if (r.length !== 3) throw new Error('rows ' + r.length);
      const times = r.map((x) => new Date(x.DateTime).getTime());
      if (times.join() !== [...times].sort((a, b) => a - b).join()) throw new Error('not in time order');
    });

    await step('Delete row asks first, then the row goes', async () => {
      const r = await rows();
      await cell(r.at(-1).RowID, 'Species');
      await p.click('#pane-sightings .toolbar button:has-text("Delete row")'); await p.waitForTimeout(400);
      if (!(await p.locator('.modal').count())) throw new Error('no question');
      await p.locator('.modal-buttons button.primary, .modal-buttons button:has-text("Delete")').first().click(); await p.waitForTimeout(800);
      if ((await rows()).length !== 2) throw new Error('not deleted');
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Reticles, NA, undo keys', server: 'NOSURVEY=1', // was ui038.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui038_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const MOD = process.platform === 'darwin' ? 'Meta' : 'Control';
    const rows = (tab) => p.evaluate((t) => wsr.S.tables[t].rows.length, tab);

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('Reticles: calibrated marks use degrees between marks; no marks column, no magnification', async () => {
      await p.evaluate(() => { wsr.ddTab = 'reticles'; wsr.showTab('dropdowns'); wsr.renderDropdowns(); }); await p.waitForTimeout(400);
      const heads = await p.locator('#pane-dropdowns table.dd-edit thead th').allInnerTexts();
      if (heads.filter(Boolean).join('|') !== 'Name|How readings are taken|Magnification|Degrees per division|Shown') throw new Error(heads.join('|'));
      await p.click('#pane-dropdowns button:has-text("Add entry")'); await p.waitForTimeout(300);
      let row = p.locator('#pane-dropdowns table.dd-edit tbody tr').last();
      await row.locator('input[data-col=name]').fill('strut');
      await row.locator('select[data-col=method]').selectOption('marks'); await p.waitForTimeout(300);
      row = p.locator('#pane-dropdowns table.dd-edit tbody tr').last();
      if (await row.locator('select[data-col=magnification]').isEnabled()) throw new Error('magnification used for marks');
      const deg = row.locator('input[data-col=deg_per_division]');
      if (!await deg.isEnabled() || !/between one mark and the next/.test(await deg.getAttribute('title'))) throw new Error('degrees field');
      await deg.fill('5');
      await p.click('#btn-dd-save'); await p.waitForTimeout(900);
      const st = await p.evaluate(() => wsr.S.config.lists.reticles.find((r) => r.name === 'strut'));
      if (!st || st.deg_per_division !== '5' || 'marks' in st) throw new Error(JSON.stringify(st));
    });


    await step('Calves takes NA', async () => {
      await api('/api/survey/start', { name: 'Units', meta: { platform_type: 'Aerial' } }); await p.waitForTimeout(1500);
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      const r = await api('/api/tab/sightings/add', { prefill: { Species: 'Vessel sighted', Count: '1' } });
      await p.waitForTimeout(400);
      await p.evaluate((id) => wsr.grids.sightings.select(id, 'Calves'), r.row.RowID); await p.waitForTimeout(200);
      await p.keyboard.type('NA'); await p.keyboard.press('Enter'); await p.waitForTimeout(600);
      const v = await p.evaluate((id) => wsr.S.tables.sightings.rows.find((x) => x.RowID === id).Calves, r.row.RowID);
      if (v !== 'NA') throw new Error(v);
    });

    await step('Mod+Z undoes and Mod+Shift+Z redoes in the table, but not while typing in a box', async () => {
      await p.evaluate(() => { wsr.showTab('sightings'); }); await p.waitForTimeout(200);
      await p.click('#pane-sightings button:has-text("Add row")'); await p.waitForTimeout(600);
      await p.keyboard.press('Escape'); await p.waitForTimeout(200);
      const n = await rows('sightings');
      await p.keyboard.press(`${MOD}+z`); await p.waitForTimeout(700);
      if (await rows('sightings') !== n - 1) throw new Error('undo ' + n + ' → ' + await rows('sightings'));
      await p.keyboard.press(`${MOD}+Shift+z`); await p.waitForTimeout(700);
      if (await rows('sightings') !== n) throw new Error('redo');
      await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
      const box = p.locator('#pane-survey input[type=text]').first();
      await box.click(); await box.type('abc');
      await p.keyboard.press(`${MOD}+z`); await p.waitForTimeout(600);
      if (await rows('sightings') !== n) throw new Error('undid a table row while typing');
      const sc = await p.evaluate(() => wsr.S.config.shortcuts.filter((s) => s.action === 'undo' || s.action === 'redo').map((s) => `${s.action}=${s.combo}`).join(','));
      if (sc !== 'undo=Mod+Z,redo=Mod+Shift+Z') throw new Error(sc);
      await box.fill(''); await box.press('Tab');
    });



    if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'The Cue drop-down', server: '', // was ui059.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui059_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);


    await step('the Cue drop-down offers the list with definitions, and saves the choice', async () => {
      const id = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1' } })).row.RowID;
      await p.waitForTimeout(600);
      await p.evaluate((id) => wsr.grids.sightings.select(id, 'Cue'), id);
      await p.keyboard.press('Enter'); await p.waitForTimeout(400);
      const items = await p.locator('.dd-item').evaluateAll((els) => els.map((e) => e.dataset.name));
      if (items.join('|') !== 'Blow|Body|Sub|Splash|Breach|Other') throw new Error(items.join('|'));
      if (!/blow \(spout\)/.test(await p.locator('.dd-item[data-name="Blow"]').textContent())) throw new Error('no definition');
      await p.keyboard.type('brea'); await p.keyboard.press('Enter'); await p.waitForTimeout(800);
      const row = (await api('/api/bootstrap')).tables.sightings.rows.find((r) => r.RowID === id);
      if (row.Cue !== 'Breach') throw new Error(JSON.stringify(row.Cue));
    });

    await step('Settings → Dropdowns → Cues: the list, locked during the survey', async () => {
      await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(500);
      await p.click('#dd-tabs button[data-list=cues]'); await p.waitForTimeout(500);
      const n = await p.locator('#dd-tabs button[data-list=cues] .count').textContent();
      if (n !== '6') throw new Error('count ' + n);
      const t = await p.evaluate(() => { const pn = document.getElementById('pane-dropdowns'); return pn.innerText + ' ' + [...pn.querySelectorAll('input, textarea')].map((x) => x.value).join(' '); });
      if (!/Splash/.test(t) || !/Splashes, white water/.test(t)) throw new Error(t.slice(0, 300));
      if (!(await p.locator('#pane-dropdowns tbody input').first().isDisabled())) throw new Error('not locked');
    });

    if (errs.length) { T.fails++; console.log('ERRORS', errs.slice(0, 5)); }
    } },
  { name: 'Lists of our own; Now cells', server: '', // was ui073.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui073_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

    await step('Links to resights in Template → Resights (0.95; 0.73–0.94 Settings → General)', async () => {
      await p.evaluate(() => wsr.showTab('tplresights')); await p.waitForTimeout(400);
      if (!(await p.locator('#pane-tplresights #settings-link-resights').count())) throw new Error('not in Template → Resights');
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
      for (const k of ['photos', 'drones']) { await p.selectOption('#tables-preset', k); await p.click('#tables-add-preset'); await p.waitForTimeout(400); }
      await p.click('#pane-tablesconfig .tbl-item:has-text("Photos")'); await p.waitForTimeout(300);
      const row = p.locator('#tbl-columns tbody tr', { has: p.locator('input[value=Camera]') });
      const from = row.locator('select').nth(1);
      const opts = await from.locator('option').allTextContents();
      if (!opts.includes('Dropdowns: Camera bodies')) throw new Error(opts.join('|'));
      await from.selectOption('cameras'); await p.waitForTimeout(200);
      await p.click('#tables-save'); await p.waitForTimeout(1500);
      if (await p.locator('.modal').count()) await p.click('.modal-buttons button:has-text("No thanks")');
      const cam = (await boot()).config.tables.find((t) => t.key === 'photos').columns.find((c) => c.key === 'Camera');
      if (cam.list !== 'cameras') throw new Error(JSON.stringify(cam));
      await p.evaluate(() => { wsr.ddTab = 'cameras'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(400);
      if (!/Photos → Camera/.test(await p.locator('#pane-dropdowns').innerText())) throw new Error('used by');
      await p.click('#btn-dd-delete-list'); await p.click('.modal-buttons button:has-text("Delete")'); await p.waitForTimeout(1200);
      if (!(await boot()).config.custom_lists.length) throw new Error('deleted although in use');
    });

    await step('in a survey: the Camera drop-down offers the list', async () => {
      await api('/api/survey/start', { name: 'S73', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
      const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1' } })).row;
      await p.reload(); await p.waitForTimeout(2500);
      await p.evaluate((id) => wsr.selectRow('sightings', id), s.RowID); await p.waitForTimeout(300);
      await p.evaluate(() => wsr.showTab('photos')); await p.waitForTimeout(300);
      await p.click('#pane-photos .toolbar button.primary'); await p.waitForTimeout(800);
      await p.click('#pane-photos tbody tr:first-child td[data-key=Camera]'); await p.keyboard.press('Enter'); await p.waitForTimeout(300);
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


    console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
    } },
  { name: 'EffNo and SigNo; the COG warning', server: '', // was ui090.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui090_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
    const wait = (ms) => p.waitForTimeout(ms);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);
    const heads = (tab) => p.evaluate((t) => [...wsr.grids[t].wrap.querySelectorAll('thead th')].map((x) => x.textContent.trim()), tab);

    await step('Effort: #, then EffNo (no Seg); a removed row leaves the others’ EffNo', async () => {
      for (let i = 0; i < 3; i++) { await api('/api/tab/effort/add', { prefill: { Effort: i % 2 ? 'OFF' : 'ON' } }); await wait(300); }
      await p.evaluate(() => wsr.showTab('effort')); await wait(500);
      const h = await heads('effort');
      if (h[0] !== '#' || h[1] !== 'EffNo' || h.includes('Seg')) throw new Error(h.join(' | '));
      const rows = (await boot()).tables.effort.rows;
      if (rows.map((r) => r.EffNo).join(',') !== '1,2,3,4') throw new Error(rows.map((r) => r.EffNo).join(','));
      await api('/api/tab/effort/delete', { id: rows[2].RowID }); await wait(600);
      const nums = await p.locator('#pane-effort tbody td.rownum').allInnerTexts();
      const eff = await p.locator('#pane-effort tbody td[data-key=EffNo]').allInnerTexts();
      if (nums.join(',') !== '1,2,3' || eff.join(',') !== '1,2,4') throw new Error(`# ${nums} EffNo ${eff}`);
      await p.locator('#pane-effort').screenshot({ path: '/tmp/ui090_effort.png' });
    });

    await step('Sightings: #, then SigNo', async () => {
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await wait(400);
      const h = await heads('sightings');
      if (h[0] !== '#' || h[1] !== 'SigNo') throw new Error(h.join(' | '));
    });

    await step('Template tables: the Log shows Event and No (0.94: event_1)', async () => {
      await api('/api/tab/other_events/add', { prefill: { EventType: 'CTD cast' } }); await wait(600);
      const ev = (await boot()).tables.events.rows;
      if (ev.at(-1).EventNo !== 'event_1') throw new Error(JSON.stringify(ev.at(-1)));
      const h = await heads('events');
      if (!h.includes('No') || h.includes('ID') && h.indexOf('ID') < h.indexOf('No')) throw new Error(h.join(' | '));
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
      await p.click('#pane-tablesconfig .tbl-item[data-key=other_events] .tbl-name').catch(() => {}); await wait(300);
      if (await p.locator('#tbl-prefix').inputValue() !== 'event_') throw new Error('Events prefix');   // 0.94: event_
    });

    await step('Error check lists Relative bearings and the GPS course; nothing with a heading sensor', async () => {
      const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1', Bearing: '40', BrgRef: 'R', Distance: '1' } })).row;
      await wait(500);
      const rep = (await api('/api/qc', {})).report;
      if (!rep.checks.some((c) => c[0] === 'Relative bearings and the GPS course' || c.name === 'Relative bearings and the GPS course')) throw new Error(JSON.stringify(rep.checks).slice(0, 300));
      if (rep.issues.some((i) => i.check === 'Relative bearings and the GPS course' && i.row_id === s.RowID)) throw new Error('warned with a heading sensor');
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'Row identifiers, NA, # in Columns…, the lock', server: 'NOSURVEY=1', // was ui094.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui094_fail${T.fails}.png` }).catch(() => {}); } };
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

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'Columns…, instruments, shortcuts focus, highlights', server: '', // was ui051.js
    fn: async ({ b, T }) => {
    const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
    const p = await ctx.newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 10).join(' / ')); await p.screenshot({ path: `/tmp/ui051_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3500);

    await step('Instruments: latitude and longitude fit their tiles, in every lat/lon format', async () => {
      await p.evaluate(() => wsr.showTab('nmea')); await p.waitForTimeout(1500);
      for (const f of ['DMS', 'DDM', 'DD']) {
        await api('/api/settings', { updates: { latlon_format: f } }); await p.waitForTimeout(1600);
        const r = await p.evaluate(() => [...document.querySelectorAll('.inst.inst-ll')].map((t) => { const v = t.querySelector('.inst-v'); return [t.dataset.key, v.scrollWidth, v.clientWidth, v.textContent]; }));
        if (r.length !== 2 || r.some(([, sw, cw]) => sw > cw + 1)) throw new Error(f + ' ' + JSON.stringify(r));
      }
      await p.screenshot({ path: '/tmp/ui051_inst.png' });
    });

    await step('Columns…: hide selected columns (still in the data), Show hidden columns brings them back', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
      if (await p.locator('#showcols-sightings').isVisible()) throw new Error('button shown with nothing hidden');
      await p.click('#columns-sightings');
      await p.click('#columns-list .col-chip[data-key=Images]');
      await p.click('#columns-list .col-chip[data-key=FieldID]', { modifiers: [] });
      await p.click('#columns-hide');
      if (await p.locator('#columns-list .col-chip.col-hidden').count() !== 3) throw new Error('not greyed');   // 0.88: and VesHdg, hidden to start with
      await p.click('.modal button:has-text("Save")'); await p.waitForTimeout(600);
      const heads = await p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => t.dataset.key));
      if (heads.includes('Images') || heads.includes('FieldID') || !heads.includes('Species')) throw new Error(heads.join(','));
      if (!(await p.locator('#showcols-sightings').isVisible())) throw new Error('no Show hidden columns button');
      const r = await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', FieldID: 'F-1' } });
      if (r.row.FieldID !== 'F-1') throw new Error('data');
      // reopen: the hidden ones are listed, and Show works on them
      await p.click('#columns-sightings');
      await p.click('#columns-list .col-chip[data-key=FieldID]'); await p.click('#columns-show');
      await p.click('.modal button:has-text("Save")'); await p.waitForTimeout(500);
      let h2 = await p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => t.dataset.key));
      if (!h2.includes('FieldID') || h2.includes('Images')) throw new Error('show one: ' + h2.join(','));
      await p.click('#showcols-sightings'); await p.waitForTimeout(500);
      h2 = await p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => t.dataset.key));
      if (!h2.includes('Images') || await p.locator('#showcols-sightings').isVisible()) throw new Error('show all: ' + h2.join(','));
      const lay = (await api('/api/bootstrap')).config.settings.column_layout?.sightings || {};
      if ((lay.hidden || []).length) throw new Error(JSON.stringify(lay));
    });

    await step('a Resights layer in the map\'s layers menu switches the resights off and on', async () => {
      const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '2' } })).row;
      await api('/api/sightings/resight', { id: s.RowID }); await p.waitForTimeout(1200);
      const n = () => p.evaluate(() => { let k = 0; wsr.map.layers.resights.eachLayer((l) => { if (l instanceof L.Marker) k++; }); return [k, wsr.map.map.hasLayer(wsr.map.layers.resights)]; });
      const [k, on] = await n();
      if (k !== 1 || !on) throw new Error(`resight markers ${k}, on ${on}`);
      const names = await p.evaluate(() => Object.keys(wsr.map.overlays));
      if (!names.includes('Resights')) throw new Error(names.join('|'));
      await p.evaluate(() => wsr.map.map.removeLayer(wsr.map.layers.resights)); await p.waitForTimeout(300);
      // the first sighting stays on the map
      const first = await p.evaluate((id) => wsr.map.map.hasLayer(wsr.map.markerIndex[`sightings:${id}`]), s.RowID);
      if (!first) throw new Error('the first sighting went too');
      await p.evaluate(() => wsr.map.map.addLayer(wsr.map.layers.resights));
    });

    await step('Shortcuts: a Focus column; the new row of that shortcut has that column selected', async () => {
      await p.evaluate(() => wsr.showTab('shortcuts')); await p.waitForTimeout(400);
      const th = await p.locator('#pane-shortcuts thead th').allInnerTexts();
      if (!th.includes('Focus')) throw new Error(th.join('|'));
      const help = await p.locator('#pane-shortcuts').innerText();
      if (!/Command\) on a Mac and Ctrl on Windows/.test(help)) throw new Error('help');
      const rows = (await api('/api/bootstrap')).config.shortcuts.map((s) => ({ ...s }));
      rows.find((s) => s.combo === 'Mod+Shift+H').focus = 'Count';
      const r = await api('/api/config/shortcuts', { rows });
      if (!r.ok) throw new Error(JSON.stringify(r));
      await p.waitForTimeout(1200);
      const idx = await p.evaluate(() => [...document.querySelectorAll('#pane-shortcuts tbody tr')].findIndex((tr) => [...tr.querySelectorAll('input, select')].some((x) => /Humpback/.test(x.value)) || /Humpback/.test(tr.textContent)));
      const sel = p.locator('#pane-shortcuts tbody tr').nth(idx).locator('select.sc-focus');
      if (await sel.inputValue() !== 'Count') throw new Error('focus select ' + await sel.inputValue());
      await p.evaluate(() => wsr.showTab('sightings')); await p.click('#pane-sightings table.grid tbody td[data-key=Species]');
      await p.keyboard.press('Control+Shift+H'); await p.waitForTimeout(1200);
      const g = await p.evaluate(() => [wsr.grids.sightings.sel?.key, wsr.grids.sightings.row(wsr.grids.sightings.sel?.id)?.Species]);
      if (g[0] !== 'Count' || g[1] !== 'Humpback whale') throw new Error(JSON.stringify(g));
      await p.keyboard.press('Control+Shift+S'); await p.waitForTimeout(1000);
      const g2 = await p.evaluate(() => wsr.grids.sightings.sel?.key);
      if (g2 !== 'Species') throw new Error('no focus: ' + g2);
    });

    await step('Error check: Highlight in the tables colors the cells in the level\'s color, and follows the Show filter', async () => {
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '600' } });
      await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(300);
      await p.click('#qc-section button.primary'); await p.waitForTimeout(1500);
      if (await p.locator('#pane-sightings td.qc-hl').count()) throw new Error('highlighted while off');
      await p.check('#qc-highlight'); await p.waitForTimeout(400);
      const cells = await p.evaluate(() => [...document.querySelectorAll('#pane-sightings td.qc-hl')].map((td) => [td.dataset.key || '#', [...td.classList].find((c) => /^qc-hl-/.test(c)), getComputedStyle(td).backgroundColor, td.title]));
      if (!cells.length) throw new Error('none');
      const pill = await p.evaluate(() => Object.fromEntries(['error', 'warning', 'info'].map((k) => [k, getComputedStyle(document.querySelector(`#qc-section .qc-pill.${k}`)).backgroundColor])));
      for (const [, cls, bg] of cells) if (bg !== pill[cls.slice(6)]) throw new Error(`${cls} ${bg} vs ${JSON.stringify(pill)}`);
      const count = cells.find(([k, , , t]) => k === 'Count' && /600|unusually large/.test(t));
      if (!count || count[1] !== 'qc-hl-warning') throw new Error('Count: ' + JSON.stringify(count));
      if (!cells.some(([, c]) => c === 'qc-hl-error')) throw new Error('no error cells ' + JSON.stringify(cells.map((c) => c[0] + c[1])));
      await p.locator('#qc-section label.inline', { hasText: /^Warnings/ }).locator('input').uncheck(); await p.waitForTimeout(300);
      if (await p.locator('#pane-sightings td.qc-hl-warning').count()) throw new Error('warnings still highlighted');
      await p.locator('#qc-section label.inline', { hasText: /^Warnings/ }).locator('input').check();
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      await p.screenshot({ path: '/tmp/ui051_qc.png' });
      await p.evaluate(() => wsr.showTab('qc')); await p.uncheck('#qc-highlight'); await p.waitForTimeout(300);
      if (await p.locator('#pane-sightings td.qc-hl').count()) throw new Error('still highlighted');
    });


    if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); T.fails++; }
    } },
  { name: 'Status boxes, refs filled, yes/no, VesHdg, codes, NARWC format', server: 'NOSURVEY=1', // was ui088.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui088_fail${T.fails}.png` }).catch(() => {}); } };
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

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    void tabs;
    } },
  { name: 'Crew, sorting, position at a time, FieldID, combining, merged, routes', server: 'NOSURVEY=1', // was ui089.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui089_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
    const wait = (ms) => p.waitForTimeout(ms);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    await step('Template → Dropdowns: Crew (was Observers), with Shown; Events and Reticles have Shown', async () => {
      await p.evaluate(() => wsr.showTab('dropdowns')); await wait(500);
      const tabs = await p.locator('#dd-tabs button[data-list]').allInnerTexts();
      if (!tabs.some((t) => /^Crew/.test(t)) || tabs.some((t) => /Observers/.test(t))) throw new Error(tabs.join(' | '));
      for (const k of ['crew', 'event_types', 'reticles']) {
        await p.click(`#dd-tabs button[data-list=${k}]`); await wait(300);
        if (!(await p.locator('.dd-edit input[data-col=shown]').count())) throw new Error('no Shown in ' + k);
      }
    });

    await step('Template → Dropdowns: a heading sorts the list (Shown: the shown ones first)', async () => {
      await p.click('#dd-tabs button[data-list=event_types]'); await wait(300);
      const boxes = p.locator('.dd-edit input[data-col=shown]');
      await boxes.nth(0).uncheck(); await boxes.nth(2).uncheck(); await wait(200);
      await p.click('.dd-edit th button[data-sort=shown]'); await wait(300);
      const shown = await p.locator('.dd-edit input[data-col=shown]').evaluateAll((xs) => xs.map((x) => x.checked));
      const firstOff = shown.indexOf(false);
      if (firstOff < 0 || shown.slice(firstOff).some(Boolean)) throw new Error('not sorted: ' + shown.join(','));
      await p.click('.dd-edit th button[data-sort=name]'); await wait(300);
      const names = await p.locator('.dd-edit input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
      if (names.join('|') !== [...names].sort((a, c) => a.localeCompare(c, undefined, { sensitivity: 'base', numeric: true })).join('|')) throw new Error(names.join('|'));
      await p.click('.dd-edit th button[data-sort=name]'); await wait(300);
      const desc = await p.locator('.dd-edit input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
      if (desc[0] !== names.at(-1)) throw new Error('not reversed');
      await p.locator('#pane-dropdowns .dd-edit').screenshot({ path: '/tmp/ui089_sort.png' });
      await p.click('#btn-dd-revert');
    });

    await step('Template → Tables: a calculated platform position at a time column’s time', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
      await p.selectOption('#tables-preset', 'drones'); await p.click('#tables-add-preset'); await wait(600);
      if (await p.locator('.modal').count()) { await p.locator('.modal button').last().click(); await wait(400); }
      await p.click('#pane-tablesconfig .tbl-item[data-key=drones] .tbl-name'); await wait(300);
      await p.click('#tbl-add-col'); await wait(300);
      const last = p.locator('#pane-tablesconfig .tbl-form tbody tr:not(.tbl-std-row)').last();
      await last.locator('input').first().fill('LaunchLat');
      await last.locator('select.tbl-type').selectOption('derived'); await wait(300);
      const l2 = p.locator('#pane-tablesconfig .tbl-form tbody tr:not(.tbl-std-row)').last();
      await l2.locator('select.tbl-derive').selectOption('position_at'); await wait(300);
      const l3 = p.locator('#pane-tablesconfig .tbl-form tbody tr:not(.tbl-std-row)').last();
      await l3.locator('select.tbl-derive-time').selectOption('Launch');
      await p.click('#tables-save'); await wait(1500);
      if (await p.locator('#tables-problems').count()) throw new Error(await p.textContent('#tables-problems'));
      const d = (await boot()).config.tables.find((t) => t.key === 'drones');
      const c = d.columns.find((x) => x.key === 'LaunchLat');
      if (!c || JSON.stringify(c.derive) !== '{"position_at":["Launch","lat"]}') throw new Error(JSON.stringify(c));
    });

    await api('/api/survey/start', { name: 'S89', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org' } });
    await wait(2500);

    await step('PlatformLat and PlatformLon in Sightings; a drone launch’s position is filled in', async () => {
      const keys = await p.evaluate(() => wsr.S.schema.tabs.sightings.columns.map((c) => c.key));
      if (!keys.includes('PlatformLat') || keys.includes('Lat')) throw new Error(keys.join(','));
      const heads = await p.locator('#pane-sightings thead th[data-key]').evaluateAll((ths) => ths.map((t) => t.textContent.trim()));
      if (!heads.includes('PlatformLat')) throw new Error(heads.join('|'));
      await wait(3000);       // a few track points from the simulator
      const d = (await api('/api/tab/drones/add', { prefill: { Aircraft: 'Other', Launch: new Date(Date.now() - 1000).toISOString() } })).row;
      await wait(1500);
      const r = (await boot()).tables.drones.rows.find((x) => x.RowID === d.RowID);
      if (!r.LaunchLat || Math.abs(+r.LaunchLat - +r.PlatformLat) > 0.01) throw new Error(JSON.stringify([r.LaunchLat, r.PlatformLat]));
    });

    await step('A FieldID typed on a resight goes to its sighting and the other resights', async () => {
      const s1 = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '2', NumConf: 'Estimated' } })).row;
      await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '3', NumConf: 'Exact', ResightOf: s1.SightNo } });
      const s3 = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1', ResightOf: s1.SightNo } })).row;
      await wait(500);
      await p.evaluate((id) => { wsr.showTab('sightings'); wsr.grids.sightings.select(id, 'FieldID'); }, s3.RowID); await wait(300);
      await p.keyboard.type('HW-9'); await p.keyboard.press('Enter'); await wait(1000);
      const ids = (await boot()).tables.sightings.rows.map((x) => x.FieldID);
      if (ids.join('|') !== 'HW-9|HW-9|HW-9') throw new Error(ids.join('|'));
    });

    await step('Template → Resights → Combining resights: rules, and the group combined by them', async () => {
      await p.evaluate(() => wsr.showTab('tplresights')); await wait(1500);
      const row = p.locator('#rs-combined-table tr[data-sightno="1"]');
      const t = await row.innerText();
      if (!/3 \/ Exact/.test(t)) throw new Error('the most precise count: ' + t);
      await p.selectOption('#rs-rule-count', 'largest'); await wait(1500);
      if (!/3 \/ Exact/.test(await row.innerText())) throw new Error('largest: ' + await row.innerText());
      await p.selectOption('#rs-rule-count', 'first'); await wait(1500);
      if (!/2 \/ Estimated/.test(await row.innerText())) throw new Error('first: ' + await row.innerText());
      await p.selectOption('#rs-rule-count', 'precise'); await wait(1000);
      await p.locator('#rs-combined').screenshot({ path: '/tmp/ui089_combining.png' });
    });

    await step('Export Data offers Merged CSV file, resights combined', async () => {
      p.evaluate(() => { wsr.exportData(); }); await wait(1200);
      if (!(await p.locator('.modal :text("Merged CSV file, resights combined")').count())) throw new Error('not offered');
      await p.click('.modal-buttons button:has-text("Cancel")').catch(() => p.keyboard.press('Escape'));
      await wait(400);
      const r = await api('/api/export', { formats: ['merged_combined'] });
      if (!r.ok) throw new Error(JSON.stringify(r));
    });

    await step('Tools → Routes: points snapped to 0.1°, and Systematic – area', async () => {
      await p.evaluate(() => wsr.showTab('route')); await wait(800);
      await p.locator('input[name=plan-mode][value=manual]').check(); await wait(300);
      await p.selectOption('#route-snap', '0.1 deg'); await wait(300);
      await p.evaluate(() => { const pl = wsr.planner || wsr.plan; pl.adding = true; pl.onMapClick({ lat: 41.93, lng: -70.27 }); pl.onMapClick({ lat: 42.06, lng: -70.12 }); pl.adding = false; });
      await wait(400);
      const pts = await p.evaluate(() => (wsr.planner || wsr.plan).state.manual.points);
      if (JSON.stringify(pts) !== '[[41.9,-70.3],[42.1,-70.1]]') throw new Error(JSON.stringify(pts));
      await p.locator('input[name=plan-mode][value=area]').check(); await wait(300);
      await p.selectOption('#route-snap', '0'); await wait(200);
      await p.click('#route-draw-area'); await wait(200);
      await p.evaluate(() => { const pl = wsr.planner || wsr.plan; for (const [a, c] of [[42.0, -70.4], [42.0, -70.1], [41.8, -70.1], [41.8, -70.4]]) pl.onMapClick({ lat: a, lng: c }); });
      await p.click('#route-draw-area'); await wait(300);
      await p.fill('#pane-route input[type=number] >> nth=0', '10').catch(() => {});
      const r = await p.evaluate(() => (wsr.planner || wsr.plan).route());
      const lines = r.filter((x) => x.survey).length;
      const poly = await p.evaluate(() => wsr.planner.state.area.polygon.length);
      if (poly !== 4 || lines < 4 || r.length !== lines * 2) throw new Error(`${poly} corners, ${lines} lines, ${r.length} points`);
      if (!/survey lines/.test(await p.locator('#route-area-summary').innerText())) throw new Error('no summary');
      await p.screenshot({ path: '/tmp/ui089_area.png' });
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
]);
