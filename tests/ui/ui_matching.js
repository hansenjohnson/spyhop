// Matching (0.102: the Matching preset; a list with columns of its own; columns copied from the list entry and from
// the linked sighting).
// Server: parts (lib.js restarts Spyhop for each part)
const path = require('path');
const fs = require('fs');
const { run } = require('./lib');

run('matching', [
  { name: 'The Matching preset, its catalog list typed in and edited as a file, a whale matched to a sighting', server: '',
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui102_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (pth, body) => p.evaluate(([pth, body]) => fetch(pth, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [pth, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

    await step('Template → Tables → Matching: the table and an empty Whale catalog list', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
      await p.selectOption('#tables-preset', 'matching'); await p.click('#tables-add-preset'); await p.waitForTimeout(1500);
      await p.click('#tables-save'); await p.waitForTimeout(1200);
      const c = (await boot()).config;
      if (!c.tables.some((x) => x.key === 'matching')) throw new Error(c.tables.map((x) => x.key).join('|'));
      const l = c.custom_lists.find((x) => x.key === 'whale_catalog');
      if (!l || l.columns.map((x) => x.label).join('|') !== 'Name|Sex|Sample need') throw new Error(JSON.stringify(l));
      if (c.lists.whale_catalog.length !== 1) throw new Error('not empty: ' + c.lists.whale_catalog.length);   // Other only
      const t = c.tables.find((x) => x.key === 'matching');
      if (t.columns.some((x) => x.key === 'Status') || t.columns.find((x) => x.key === 'WhaleID').label !== 'Whale ID') throw new Error('columns');
    });

    await step('Dropdowns → Whale catalog → Columns…: add a number column', async () => {
      await p.evaluate(() => { wsr.ddTab = 'whale_catalog'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(500);
      await p.click('#btn-dd-columns'); await p.waitForSelector('#lc-table');
      if ((await p.locator('#lc-table tbody tr').count()) !== 3) throw new Error('3 columns');
      if (await p.isChecked('#lc-code') || await p.isChecked('#lc-definition')) throw new Error('Code / Definition on');   // 0.105
      await p.click('#lc-add');
      await p.locator('#lc-table tbody tr:last-child input[data-f=label]').fill('Last seen');
      await p.locator('#lc-table tbody tr:last-child select[data-f=type]').selectOption('number');
      await p.click('.modal-buttons button:has-text("Save")'); await p.waitForTimeout(1200);
      const l = (await boot()).config.custom_lists.find((x) => x.key === 'whale_catalog');
      if (l.columns[3]?.key !== 'last_seen' || l.columns[3].type !== 'number') throw new Error(JSON.stringify(l.columns));
      if (!(await p.locator('.dd-edit th:has-text("Last seen")').count())) throw new Error('no column in the editor');
      const heads = await p.locator('.dd-edit thead th').allTextContents();
      if (heads.some((h) => /Code|Definition/.test(h))) throw new Error(heads.join('|'));
    });

    await step('the list’s entries typed in: Label, Name, Sex (its choices) and Sample need', async () => {
      const add = async (label, name, sex, need) => {
        await p.click('#pane-dropdowns button:has-text("Add entry")'); await p.waitForTimeout(200);
        const tr = p.locator('#pane-dropdowns .dd-edit tbody tr:last-child');
        await tr.locator('input[data-col=name]').fill(label);
        if (name) await tr.locator('input[data-col=whale_name]').fill(name);
        if (sex) await tr.locator('select[data-col=sex]').selectOption(sex);
        if (need) await tr.locator('input[data-col=sample_need]').fill(need);
      };
      await add('9001', 'ALPHA', 'F', 'Dart');
      await add('9002', '', 'M', '');
      await add('9003', 'GAMMA', 'X', 'Dart, Photogrammetry');
      await p.click('#btn-dd-save'); await p.waitForTimeout(1200);
      const rows = (await boot()).config.lists.whale_catalog;
      const g = rows.find((r) => r.name === '9003');
      if (rows.length !== 4 || g.whale_name !== 'GAMMA' || g.sex !== 'X' || g.sample_need !== 'Dart; Photogrammetry') throw new Error(JSON.stringify(rows));
      if (rows.at(-1).name !== 'Other') throw new Error('Other not last');
    });

    await step('Many changes at once: whale_catalog.csv edited and reloaded', async () => {
      const c = (await boot()).config;
      const dir = c.current_dir || c.root;
      const f = path.join(dir, 'whale_catalog.csv');
      const text = fs.readFileSync(f, 'utf8');
      if (!/^Label,Name,Sex,Sample need,Last seen/.test(text)) throw new Error(text.split('\n')[0]);
      if (!await p.locator('#pane-dropdowns .filebox:has-text("whale_catalog.csv")').count()) throw new Error('no file box');
      fs.writeFileSync(f, text.replace('\nOther,', '\n9004,DELTA,F,Blow,2025\n9005,,M,,2026,extra\nOther,'));
      await p.click('#pane-dropdowns .filebox button:has-text("Reload from the file")'); await p.waitForTimeout(1500);
      const rows = (await boot()).config.lists.whale_catalog;
      const d = rows.find((r) => r.name === '9004');
      if (rows.length !== 6 || d.whale_name !== 'DELTA' || d.sample_need !== 'Blow' || d.last_seen !== '2025') throw new Error(JSON.stringify(rows.map((r) => r.name)));
      if (!(await p.locator('.dd-edit input[value=DELTA]').count())) throw new Error('not shown');
    });

    await step('Columns…: Code switched off on a list that has codes asks first, then removes them', async () => {
      const lists = await p.evaluate(() => wsr.ownLists());
      lists.push({ label: 'Cameras', rows: [{ name: 'Nikon', code: 'NK', definition: 'D850' }] });
      await api('/api/config/own-lists', { lists }); await p.reload(); await p.waitForTimeout(2500);
      await p.evaluate(() => { wsr.ddTab = 'cameras'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(500);
      await p.click('#btn-dd-columns'); await p.waitForSelector('#lc-code');
      if (!await p.isChecked('#lc-code') || !await p.isChecked('#lc-definition')) throw new Error('an older list should keep both');
      await p.uncheck('#lc-code');
      await p.click('.modal-buttons button:has-text("Save")'); await p.waitForTimeout(500);
      if (!/Remove Code\?/.test(await p.locator('.modal h3').last().textContent())) throw new Error('no question');
      await p.locator('.modal-buttons button:has-text("Remove")').last().click(); await p.waitForTimeout(1500);
      const c = (await boot()).config;
      if (c.lists.cameras[0].code !== '' || c.lists.cameras[0].definition !== 'D850' || c.list_columns.cameras.join() !== 'name,definition,shown') throw new Error(JSON.stringify(c.lists.cameras[0]));
    });

    await step('a survey: Add row from the selected sighting; the Whale ID picker shows the name; Name, Sex, Sample need and Field ID copied', async () => {
      await api('/api/survey/start', { name: 'Match', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1', FieldID: 'F7' } });
      await p.reload(); await p.waitForTimeout(2500);
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      await p.click('#pane-sightings tbody tr:first-child td[data-key=Species]');
      await p.evaluate(() => wsr.showTab('matching')); await p.waitForTimeout(300);
      await p.click('#pane-matching .toolbar button:first-child'); await p.waitForTimeout(800);
      let r = (await boot()).tables.matching.rows[0];
      if (r.SigNo !== '1' || r.FieldID !== 'F7') throw new Error(JSON.stringify(r));
      await p.dblclick('#pane-matching tbody tr:first-child td[data-key=WhaleID]'); await p.waitForTimeout(300);
      await p.keyboard.type('gamm'); await p.waitForTimeout(300);
      const first = await p.locator('.dd-item').first().textContent();
      if (!/9003.*GAMMA.*X.*Dart; Photogrammetry/.test(first)) throw new Error(first);
      await p.keyboard.press('Enter'); await p.waitForTimeout(800);
      r = (await boot()).tables.matching.rows[0];
      if (r.WhaleID !== '9003' || r.WhaleName !== 'GAMMA' || r.Sex !== 'X' || r.SampleNeed !== 'Dart; Photogrammetry') throw new Error(JSON.stringify(r));
      const shown = await p.textContent('#pane-matching tbody tr:first-child td[data-key=SampleNeed]');
      if (!/Dart; Photogrammetry/.test(shown)) throw new Error(shown);
      await api('/api/tab/sightings/edit', { id: (await boot()).tables.sightings.rows[0].RowID, updates: { FieldID: 'F8' } }); await p.waitForTimeout(800);
      if (!/F8/.test(await p.textContent('#pane-matching tbody tr:first-child td[data-key=FieldID]'))) throw new Error('Field ID not followed');
    });

    await step('in a survey the list is locked: no Columns…, no Add entry', async () => {
      await p.evaluate(() => { wsr.ddTab = 'whale_catalog'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(400);
      if (await p.locator('#btn-dd-columns').count()) throw new Error('Columns… while locked');
      if (!await p.locator('#pane-dropdowns button:has-text("Add entry")').isDisabled()) throw new Error('Add entry while locked');
    });

    await step('Shown (0.113): during the survey a whale can be hidden from the drop-down, and is still found by typing', async () => {
      const row = p.locator('#pane-dropdowns tbody tr').filter({ has: p.locator('input[data-col=name][value="9003"]') });
      const box = row.locator('input[data-col=shown]');
      if (!await box.isChecked() || await box.isDisabled()) throw new Error('Shown tick');
      await box.uncheck(); await p.click('#btn-dd-save'); await p.waitForTimeout(1200);
      const e = (await boot()).config.lists.whale_catalog.find((x) => x.name === '9003');
      if (e?.shown !== 'no') throw new Error('not saved: ' + JSON.stringify(e));
      await p.evaluate(() => wsr.showTab('matching')); await p.waitForTimeout(400);
      await p.dblclick('#pane-matching tbody tr:first-child td[data-key=WhaleID]'); await p.waitForTimeout(400);
      await p.keyboard.press('Control+A'); await p.keyboard.press('Backspace'); await p.waitForTimeout(300);
      const all = (await p.locator('.dd-item').allTextContents()).join(' | ');
      if (/9003/.test(all) || !/9001/.test(all)) throw new Error('drop-down: ' + all);
      await p.keyboard.type('9003'); await p.waitForTimeout(300);
      if (!/9003/.test(await p.locator('.dd-item').first().textContent())) throw new Error('not found by typing');
      await p.keyboard.press('Escape'); await p.waitForTimeout(300);
      if (errs.length) throw new Error(errs.join(' | '));
    });
  } },
]);
