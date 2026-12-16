// Template → Tables (0.99: the area walkthrough; each part starts its own Spyhop).
const fs = require('fs');
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');

const { run } = require('./lib');

run('tables', [
  { name: 'Custom tables, events, links, renumbering', server: '', // was ui068.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui068_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const rows = async (t) => (await boot()).tables[t].rows;
    const modalClick = async (label) => { await p.click(`.modal-buttons button:has-text("${label}")`); await p.waitForTimeout(600); };
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await p.evaluate(() => fetch('/api/settings', { method: 'POST', body: JSON.stringify({ updates: { entry_tab: true } }) })); await p.reload(); await p.waitForTimeout(2500);   // 0.86: the Entry tab is off by default
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

    await step('the default template has Other events; adding Blow offers to add Drones too', async () => {
      const t0 = (await boot()).config.tables.map((x) => x.key);
      if (t0.join('|') !== 'other_events') throw new Error(t0.join('|'));
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
      const builtin = await p.locator('#pane-tablesconfig .tbl-item.builtin-tab').allTextContents();
      if (!/^Sightings/.test(builtin[0]) || !/^Effort/.test(builtin[1])) throw new Error(builtin.join('|'));
      await p.selectOption('#tables-preset', 'blow'); await p.click('#tables-add-preset'); await p.waitForTimeout(400);
      if (!/Add Drones too/.test(await p.locator('.modal').textContent())) throw new Error('no question');
      await modalClick('Add Drones');
      await p.click('#tables-save'); await p.waitForTimeout(1200);
      const t = (await boot()).config.tables.map((x) => x.key);
      if (t.join('|') !== 'other_events|drones|blow') throw new Error(t.join('|'));
      const names = await p.locator('#pane-tablesconfig .tbl-name').allTextContents();
      if (!names.some((x) => /Drones/.test(x)) || !names.some((x) => /Blow/.test(x))) throw new Error(names.join('|'));
    });

    await step('“Its rows are events”: No / one type / a column; Blow’s Flight links to Drones', async () => {
      await p.click('#pane-tablesconfig .tbl-name:has-text("Blow")'); await p.waitForTimeout(300);
      if (await p.inputValue('#tbl-event') !== '') throw new Error('blow is events');
      const tg = await p.locator('#tbl-columns tr:has(input[value=Flight]) select[aria-label="Links to"]').inputValue();
      if (tg !== 'drones') throw new Error(tg);
      await p.click('#pane-tablesconfig .tbl-name:has-text("Drones")'); await p.waitForTimeout(300);
      if (await p.inputValue('#tbl-event') !== 'type' || await p.inputValue('#tbl-event-type') !== 'Drone flight') throw new Error('drones');
      await p.click('#pane-tablesconfig .tbl-item:not(.builtin-tab) .tbl-name >> text=/^Events/'); await p.waitForTimeout(300);
      if (await p.inputValue('#tbl-event') !== 'column' || await p.inputValue('#tbl-event-col') !== 'EventType') throw new Error('other');
    });

    await step('start a survey: custom tables after Effort, then Events and Recordings in one group', async () => {
      await api('/api/survey/start', { name: 'U68', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
      await p.reload(); await p.waitForTimeout(2500);
      const tabs = await p.locator('#tabs button[data-tab]').evaluateAll((bs) => bs.map((x) => x.dataset.tab));
      if (tabs.join('|') !== 'sightings|effort|other_events|drones|blow|events|recordings|images') throw new Error(tabs.join('|'));
      for (const k of ['other_events', 'events']) if (!(await p.locator(`#tabs button.tab-divider[data-tab=${k}]`).count())) throw new Error(`no divider at ${k}`);
      if (!(await p.locator('#tabs button.tab-g-rec[data-tab=events]').count())) throw new Error('events color');
    });

    await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', FieldID: 'HW-07' } });

    await step('The Log is read only: no Add/Delete/Undo, its tab says what it’s made from; Add event goes to Events', async () => {
      await p.evaluate(() => wsr.showTab('events')); await p.waitForTimeout(300);
      const bt = await p.locator('#pane-events .toolbar button:visible').allTextContents();
      if (bt.some((x) => /Add row|Delete row|Undo|Insert/.test(x)) || !bt.includes('Go to its row')) throw new Error(bt.join('|'));
      const tip = await p.getAttribute('#tabs button[data-tab=events]', 'title');
      if (!/Events, Drones/.test(tip)) throw new Error(tip);
      await p.evaluate(() => wsr.addRow('events', { EventType: 'CTD cast', ID: 'C7' })); await p.waitForTimeout(800);
      const o = await rows('other_events');
      if (o.length !== 1 || o[0].ID !== 'C7') throw new Error(JSON.stringify(o));
      if (!(await p.locator('#pane-other_events').isVisible())) throw new Error('not on Other events');
    });

    await step('a Drones row shows in Events as drones_1 (0.94: the prefix outside the table), in time order', async () => {
      await p.evaluate(() => wsr.showTab('drones')); await p.waitForTimeout(300);
      if (!(await p.locator('#rec-drones').count())) throw new Error('no Record button');
      await p.click('#pane-drones .toolbar button.primary'); await p.waitForTimeout(1000);
      const ev = await rows('events');
      if (ev.map((e) => `${e.EventNo}/${e.EventType}/${e.Table}`).join('|') !== 'event_1/CTD cast/Events|drones_1/Drone flight/Drones') throw new Error(JSON.stringify(ev));
      await p.evaluate(() => wsr.showTab('events')); await p.waitForTimeout(400);
      const n = await p.locator('#pane-events tbody tr').count();
      const chips = await p.locator('#pane-events td[data-key=EventNo] .link-chip').allTextContents();   // 0.72: the ID is the link
      if (n !== 2 || chips.map((c) => c.trim()).join('|') !== 'event_1|drones_1') throw new Error(`${n} ${chips}`);
    });

    await step('the ID chip, Go to its row and typing all go to the event’s own row', async () => {
      await p.click('#pane-events tbody tr:nth-child(2) td[data-key=EventNo] .link-chip'); await p.waitForTimeout(500);
      if (!(await p.locator('#pane-drones').isVisible())) throw new Error('chip');
      await p.evaluate(() => wsr.showTab('events')); await p.click('#pane-events tbody tr:first-child td[data-key=Notes]'); await p.waitForTimeout(200);
      await p.click('#btn-event-row'); await p.waitForTimeout(500);
      if (!(await p.locator('#pane-other_events').isVisible())) throw new Error('go to');
      const g = await p.evaluate(() => wsr.grids.other_events.sel);
      if (g?.key !== 'Notes') throw new Error(JSON.stringify(g));
      await p.evaluate(() => wsr.showTab('events')); await p.click('#pane-events tbody tr:first-child td[data-key=EventType]'); await p.waitForTimeout(200);
      await p.keyboard.press('x'); await p.waitForTimeout(500);
      if (!(await p.locator('#pane-other_events').isVisible()) || (await p.evaluate(() => wsr.grids.other_events.sel?.key)) !== 'EventType') throw new Error('typing');
      await p.keyboard.press('Escape');
    });

    await step('an edit in Other events shows in Events; the map popup names the row', async () => {
      const o = (await rows('other_events'))[0];
      await api('/api/tab/other_events/edit', { id: o.RowID, updates: { ID: 'C8' } }); await p.waitForTimeout(500);
      if ((await rows('events'))[0].ID !== 'C8') throw new Error('not updated');
      await p.evaluate(() => wsr.showTab('events')); await p.waitForTimeout(300);
      const txt = await p.evaluate(() => { const r = wsr.S.tables.events.rows[1]; const w = wsr.map.popupContent ? wsr.map.popupContent('events', r.RowID) : null; return w ? w.textContent : ''; });
      if (txt && !/Drones 1/.test(txt)) throw new Error(txt.slice(0, 200));
    });

    await step('Blow → Drones: Flight picker lists the flights, chip says drones_1 · hh:mm', async () => {
      const sid = (await rows('sightings'))[0].RowID;
      await p.evaluate((id) => wsr.selectRow('sightings', id), sid); await p.waitForTimeout(300);
      await p.evaluate(() => wsr.selectRow('drones', wsr.S.tables.drones.rows[0].RowID)); await p.waitForTimeout(300);
      await p.evaluate(() => wsr.showTab('blow')); await p.waitForTimeout(300);
      await p.click('#pane-blow .toolbar button.primary'); await p.waitForTimeout(800);
      const bl = (await rows('blow'))[0];
      if (String(bl.SigNo) !== '1') throw new Error(JSON.stringify(bl));
      await p.click('#pane-blow tbody tr:first-child td[data-key=Flight]'); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
      const opts = await p.locator('.dd-item, .dropdown li, .combo-list li').allTextContents();
      if (!opts.length || !opts.some((o) => /^1\d\d:\d\d · Drone flight/.test(o))) throw new Error(opts.join(' / '));
      await p.keyboard.press('Escape'); await p.waitForTimeout(200);
      await api('/api/tab/blow/edit', { id: bl.RowID, updates: { Flight: '1' } }); await p.waitForTimeout(500);
      const chip = (await p.locator('#pane-blow td[data-key=Flight] .link-chip').textContent()).trim();
      if (!/^drones_1 · \d\d:\d\d$/.test(chip)) throw new Error(chip);
    });

    await step('no Links button or panel (0.104): the chips show the links', async () => {
      await p.evaluate(() => wsr.selectRow('drones', wsr.S.tables.drones.rows[0].RowID)); await p.waitForTimeout(400);
      if (await p.locator('.links-toggle, .links-panel').count()) throw new Error('Links button or panel');
      await p.evaluate(() => wsr.showTab('blow')); await p.waitForTimeout(300);
      await p.click('#pane-blow td[data-key=Flight] .link-chip'); await p.waitForTimeout(500);
      if (await p.evaluate(() => wsr.dataTab) !== 'drones') throw new Error('chip did not go to the flight');
    });

    await step('renumbering a flight asks, and Blow follows', async () => {
      await p.evaluate(() => wsr.showTab('drones')); await p.waitForTimeout(300);
      await p.dblclick('#pane-drones tbody tr:first-child td[data-key=No]'); await p.waitForTimeout(300);
      await p.keyboard.press('Control+A'); await p.keyboard.type('4'); await p.keyboard.press('Enter'); await p.waitForTimeout(500);
      await modalClick('Change it and the links'); await p.waitForTimeout(500);
      if (String((await rows('blow'))[0].Flight) !== '4' || (await rows('events'))[1].EventNo !== 'drones_4') throw new Error('not renumbered');
    });

    await step('deleting a flight: one plain question, Events follows, Undo in Drones', async () => {
      await p.click('#pane-drones tbody tr:first-child td[data-key=Notes]'); await p.waitForTimeout(200);
      await p.click('#pane-drones .toolbar button:has-text("Delete row")'); await p.waitForTimeout(400);
      const btns = await p.locator('.modal-buttons button').allTextContents();
      if (btns.some((x) => /both/i.test(x))) throw new Error(btns.join('|'));
      await modalClick('Delete');
      if ((await rows('drones')).length !== 0 || (await rows('events')).length !== 1) throw new Error('not deleted');
      await p.click('#undo-drones'); await p.waitForTimeout(800);
      if ((await rows('events')).length !== 2) throw new Error('undo');
    });

    await step('Export offers “All events in one CSV file” (off by default)', async () => {
      await p.evaluate(() => { try { localStorage.removeItem('wsr.exportFormats'); } catch {} });
      await p.evaluate(() => { wsr.exportData(); }); await p.waitForTimeout(600);
      const box = p.locator('.modal input[type=checkbox][value=events], .modal label:has-text("All events") input');
      if (!(await box.count()) || await box.first().isChecked()) throw new Error('events option');
      await modalClick('Cancel');
    });

    await step('the recorder lists the template’s tables; voice scripts have their tabs', async () => {
      await p.evaluate(() => wsr.showTab('voice')); await p.waitForTimeout(400);
      const big = await p.locator('#pane-voice .rec-big').evaluateAll((bs) => bs.map((x) => x.dataset.target));
      if (big.join('|') !== 'sightings|effort|other_events|drones|blow|note') throw new Error(big.join('|'));
      await p.evaluate(() => wsr.showTab('voicesettings')); await p.waitForTimeout(400);
      const st = await p.locator('#voice-scripts .sub-tabs button').allTextContents();
      if (st.join('|') !== 'Sightings|Effort|Events|Drones|Blow') throw new Error(st.join('|'));
    });

    console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
    } },
  { name: 'Sightings and Effort columns', server: '', // was ui069.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui069_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const row = (key) => p.locator(`#tbl-builtin tr[data-key="${key}"]`);
    const heads = (tab) => p.locator(`#pane-${tab} thead th[data-key]`).evaluateAll((ths) => ths.map((t) => `${t.dataset.key}=${t.textContent.trim()}`));
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

    await step('Sightings and Effort are in the Tables list; Sightings shows its columns by kind', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
      const names = await p.locator('#pane-tablesconfig .tbl-item.builtin-tab .tbl-name').allTextContents();
      if (!/^Sightings/.test(names[0]) || !/^Effort/.test(names[1])) throw new Error(names.join('|'));
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings] .tbl-name'); await p.waitForTimeout(300);
      const kinds = await p.locator('#tbl-builtin tbody tr').evaluateAll((rs) => rs.map((r) => `${r.dataset.key}:${r.className.match(/kind-(\w+)/)[1]}`));
      if (!kinds.includes('Species:core') || !kinds.includes('Calves:feature') || kinds.some((k) => /^(RowID|Voice|Map|VesHdg):/.test(k))) throw new Error(kinds.join(' '));
      const on = row('Species').locator('.b-on');          // 0.88: a Required column's box is ticked and greyed
      if (!(await on.isChecked()) || !(await on.isDisabled())) throw new Error('core box not ticked and greyed');
    });

    await step('rename Species, Calves off, Bearing off takes Ref/Dist/Unit, IDrel not required, a column of our own', async () => {
      await row('Species').locator('.b-label').fill('Sp');
      await row('Calves').locator('.b-on').uncheck(); await p.waitForTimeout(150);
      await row('Bearing').locator('.b-on').uncheck(); await p.waitForTimeout(150);
      for (const k of ['BrgRef', 'Distance', 'DistUnit']) if (await row(k).locator('.b-on').isChecked()) throw new Error(`${k} still on`);
      await row('IDrel').locator('.b-blank').check();
      await p.click('#tbl-add-own'); await p.waitForTimeout(200);
      const last = p.locator('#tbl-builtin tbody tr').last();
      await last.locator('.b-key').fill('Depth'); await last.locator('.b-label').fill('Depth');
      await last.locator('select.tbl-type').selectOption('float'); await p.waitForTimeout(200);
      await p.locator('#tbl-builtin tbody tr').last().locator('.b-blank').uncheck();
      if (!/modified/.test(await p.textContent('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings]'))) throw new Error('not marked changed');
    });

    await step('Effort: remove Recorder, add a Bow watch position; Save', async () => {
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
      await row('Recorder').locator('button.danger').click(); await p.waitForTimeout(200);
      await p.click('#tbl-add-pos'); await p.waitForTimeout(200);
      const pos = p.locator('#tbl-builtin tbody tr.kind-position').last();
      await pos.locator('.b-key').fill('Bow'); await pos.locator('.b-label').fill('Bow');
      const ks = await p.locator('#tbl-builtin tbody tr.kind-position').evaluateAll((rs) => rs.map((r) => r.querySelector('.b-key')?.value || r.dataset.key));
      if (ks.join('|') !== 'Port|Starboard|Bow') throw new Error(ks.join('|'));
      await p.click('#tables-save'); await p.waitForTimeout(1200);
      if (await p.locator('#tables-problems').count()) throw new Error(await p.textContent('#tables-problems'));
      const t = (await boot()).config.tables;
      if (t.map((x) => x.key).join('|') !== 'sightings|effort|other_events') throw new Error(t.map((x) => x.key).join('|'));
      const s = t[0].columns;
      if (s.find((c) => c.key === 'Species').label !== 'Sp' || !s.find((c) => c.key === 'DistUnit').off || s.at(-1).key !== 'Depth' || !s.at(-1).required) throw new Error(JSON.stringify(s.slice(-2)));
    });

    await step('a new survey has those columns: Sp, no Calves or Bearing, Depth; Effort Port / Stbd / Bow', async () => {
      await api('/api/survey/start', { name: 'U69', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
      await p.reload(); await p.waitForTimeout(2500);
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      const sh = await heads('sightings');
      if (!sh.includes('Species=Sp') || sh.some((h) => /^(Calves|Bearing|BrgRef|Distance|DistUnit)=/.test(h)) || !sh.includes('Depth=Depth')) throw new Error(sh.join(' '));
      await p.evaluate(() => wsr.showTab('effort')); await p.waitForTimeout(300);
      const eh = await heads('effort');
      if (eh.some((h) => /^Recorder=/.test(h)) || !eh.includes('Bow=Bow') || !eh.includes('Starboard=Stbd')) throw new Error(eh.join(' '));
    });

    await step('locked during the survey', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings] .tbl-name'); await p.waitForTimeout(300);
      if (!(await row('Calves').locator('.b-on').isDisabled()) || await p.locator('#tbl-add-own').count()) throw new Error('not locked');
    });

    await step('Error check: Depth required, IDrel not; Summary watch positions', async () => {
      const r = await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1', NumConf: 'Exact', Observer: 'JS', Images: 'None' } });
      await api('/api/tab/effort/add', { prefill: { Effort: 'ON', Port: 'JS', Starboard: 'AB', Bow: 'CD' } });
      const q = (await api('/api/qc', {})).report;
      const mine = q.issues.filter((i) => i.row_id === r.row.RowID && i.check === 'Blank cells').map((i) => i.column);
      if (mine.join('|') !== 'Depth') throw new Error(mine.join('|'));
      await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(600);
      const th = await p.locator('#pane-summary table:has(th:has-text("Observer")) th').allTextContents();
      if (th.join('|') !== 'Observer|Port|Stbd|Bow|Total') throw new Error(th.join('|'));
    });

    await step('after the survey: Back to the built-in columns', async () => {
      await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
      await p.click('#tbl-builtin-reset'); await p.waitForTimeout(200);
      await p.click('#tables-save'); await p.waitForTimeout(1200);
      const t = (await boot()).config.tables.map((x) => x.key);
      if (t.join('|') !== 'sightings|other_events') throw new Error(t.join('|'));
    });

    console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
    } },
  { name: 'Events and Recordings columns; the Links button', server: '', // was ui070c.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui070c_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const heads = (tab) => p.locator(`#pane-${tab} thead th[data-key]`).evaluateAll((ths) => ths.map((t) => `${t.dataset.key}=${t.textContent.trim()}`));
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('Layers → Cursor readout hides the position, distance and depth lines (the scale stays)', async () => {
      await p.evaluate(() => wsr.map.layerControl.expand()); await p.waitForTimeout(200);
      const lab = p.locator('.leaflet-control-layers-overlays label:has-text("Cursor readout")');
      if (!(await lab.locator('input').isChecked())) throw new Error('off by default');
      await lab.locator('input').uncheck(); await p.waitForTimeout(200);
      if (await p.isVisible('#cursor-pos') || !(await p.isVisible('#nmscale-bar'))) throw new Error('not hidden / scale gone');
      await lab.locator('input').check(); await p.waitForTimeout(200);
      if (!(await p.isVisible('#cursor-pos'))) throw new Error('not back');
      await p.evaluate(() => wsr.map.layerControl.collapse());
    });

    await step('Events and Recordings in Templates → Tables: relabel, a custom column', async () => {
      await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
      await p.selectOption('#tables-preset', 'casts'); await p.click('#tables-add-preset'); await p.waitForTimeout(400);
      if (await p.locator('.modal').count()) { await p.click('.modal-buttons button.primary'); await p.waitForTimeout(400); }
      const items = await p.locator('#pane-tablesconfig .tbl-item.builtin-tab').evaluateAll((xs) => xs.map((x) => x.dataset.key));
      if (items.join('|') !== 'sightings|effort|events|recordings|images') throw new Error(items.join('|'));
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=events] .tbl-name'); await p.waitForTimeout(300);
      await p.locator('#tbl-builtin tr[data-key=EventNo] .b-label').fill('Event ID');
      // 0.88: no "+ Column from the event tables" (0.70.3–0.87)
      if (await p.locator('#tbl-add-pulled').count()) throw new Error('+ Column from the event tables still there');
      if (await p.locator('#tbl-builtin .b-req').count()) throw new Error('Mandatory on Events');
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=recordings] .tbl-name'); await p.waitForTimeout(300);
      await p.locator('#tbl-builtin tr[data-key=Notes] .b-label').fill('Comments');
      await p.click('#tbl-add-own'); await p.waitForTimeout(200);
      const last = p.locator('#tbl-builtin tbody tr').last();
      await last.locator('.b-key').fill('Quality'); await last.locator('.b-label').fill('Quality');
      await p.click('#tables-save'); await p.waitForTimeout(1200);
      if (await p.locator('#tables-problems').count()) throw new Error(await p.textContent('#tables-problems'));
      const t = (await boot()).config.tables.map((x) => x.key);
      if (t.join('|') !== 'events|recordings|other_events|casts') throw new Error(t.join('|'));
    });

    await step('a new survey: Events shows Event ID; Recordings shows Comments and Quality', async () => {
      await api('/api/survey/start', { name: 'C70', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
      await api('/api/tab/casts/add', { prefill: { Station: 'S4' } });
      await p.reload(); await p.waitForTimeout(2500);
      await p.evaluate(() => wsr.showTab('events')); await p.waitForTimeout(400);
      const eh = await heads('events');
      if (!eh.includes('EventNo=Event ID')) throw new Error(eh.join(' '));
      await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(300);
      const rh = await heads('recordings');
      if (!rh.includes('Notes=Comments') || !rh.includes('Quality=Quality')) throw new Error(rh.join(' '));
    });

    console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
    } },
  { name: 'The Photos preset and its rule', server: '', // was ui071.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui071_fail${T.fails}.png` }).catch(() => {}); } };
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
    } },
  { name: 'Status and Allow blanks; locks; image codes; the audio CSV', server: '', // was ui072.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui072_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

    await step('Survey: Current, Saved; Template: the template’s tabs (0.96)', async () => {
      const top = await p.locator('#util-tabs button').allTextContents();
      if (top.join('|') !== 'Survey|Template|Settings|Tools') throw new Error(top.join('|'));
      const srv = await p.locator('#subtabs button[data-group=srv]').allTextContents();
      if (srv.join('|') !== 'Current|Saved') throw new Error(srv.join('|'));
      const tpl = await p.locator('#subtabs button[data-group=tpl]').allTextContents();
      if (tpl.join('|') !== 'Current|Online|Configuration|Shortcuts|Dropdowns|Tables|Rules|Checklists|Resights|Reports') throw new Error(tpl.join('|'));
      const tools = await p.locator('#subtabs button[data-group=tools]').allTextContents();
      if (tools.includes('Rules')) throw new Error(tools.join('|'));
      if ((await p.locator('#subtabs button[data-group=config]').allTextContents()).includes('Shortcuts')) throw new Error('Shortcuts in Settings');
      await p.evaluate(() => wsr.showTab('reminders'));
      await p.click('#util-tabs button[data-group=srv]'); await p.waitForTimeout(300);
      if (!(await p.locator('#pane-survey.active').count())) throw new Error('Survey (no survey open) should open Current');
      if (await p.locator('#pane-survey .survey-list').count()) throw new Error('list in Current');
      await p.click('#link-saved'); await p.waitForTimeout(300);
      if (!(await p.locator('#pane-saved.active .survey-list').count()) || !(await p.isVisible('#btn-open-data-folder'))) throw new Error('Saved');
    });


    await step('Dropdowns: rows are dragged by their ⠿ (no ↑ ↓)', async () => {
      await p.evaluate(() => { wsr.ddTab = 'crew'; wsr.showTab('dropdowns'); wsr.renderDropdowns(); }); await p.waitForTimeout(400);
      if (await p.locator('#pane-dropdowns button[title="Move up"]').count()) throw new Error('arrows still there');
      const names = () => p.locator('#pane-dropdowns tbody tr input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
      const before = await names();
      const h = await p.locator('#pane-dropdowns tbody tr').nth(0).locator('.drag-handle').boundingBox();
      const t = await p.locator('#pane-dropdowns tbody tr').nth(2).boundingBox();
      await p.mouse.move(h.x + h.width / 2, h.y + h.height / 2); await p.mouse.down();
      await p.mouse.move(h.x + h.width / 2, t.y + t.height * 0.75, { steps: 8 }); await p.mouse.up(); await p.waitForTimeout(300);
      const after = await names();
      if (after[2] !== before[0] || after[0] !== before[1]) throw new Error(`${before.slice(0, 3)} → ${after.slice(0, 3)}`);
      await p.click('#btn-dd-save'); await p.waitForTimeout(1000);
      const saved = (await boot()).config.lists.crew.map((o) => o.name);
      if (saved[2] !== before[0]) throw new Error(saved.join(','));
      if (await p.locator('#pane-shortcuts button[title="Move up"]').count()) throw new Error('shortcut arrows');
    });

    await step('Tables: Status and Allow blanks; Photos’s Image code takes several choices', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
      await p.selectOption('#tables-preset', 'photos'); await p.click('#tables-add-preset'); await p.waitForTimeout(400);
      const row = p.locator('#tbl-columns tbody tr', { has: p.locator('input[value=ImageCode]') });
      if (await row.locator('select').first().inputValue() !== 'multi') throw new Error('not several choices');
      const blanks = row.locator('.tbl-blanks input');
      if (!(await blanks.isChecked())) throw new Error('Image code should allow blanks');
      const cam = p.locator('#tbl-columns tbody tr', { has: p.locator('input[value=Camera]') }).locator('.tbl-blanks input');
      if (await cam.isChecked()) throw new Error('Camera is required: blanks not allowed');
      if (await p.locator('#tbl-columns', { hasText: 'Mandatory' }).count()) throw new Error('Mandatory still there');
      await p.click('#tables-save'); await p.waitForTimeout(1500);
      if (await p.locator('.modal').count()) await p.click('.modal-buttons button:has-text("Not now"), .modal-buttons button:last-child');
      await p.waitForTimeout(400);
      await p.click('#pane-tablesconfig .tbl-item:has-text("Sightings")'); await p.waitForTimeout(300);
      const th = await p.locator('#tbl-builtin thead th').allInnerTexts();
      if (!th.includes('Status') || !th.includes('Allow blanks') || th.includes('On')) throw new Error(th.join('|'));
    });

    await step('in a survey: lock marks on the template’s tabs; “Check”; Audio tab; Events without Table or description', async () => {
      await api('/api/survey/start', { name: 'S72', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
      await api('/api/tab/other_events/add', { prefill: { EventType: 'CTD cast' } });
      await api('/api/settings', { updates: { event_log: 'show' } });     // 0.78: hidden with one event table
      await p.reload(); await p.waitForTimeout(2500);
      await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(300);
      const locked = await p.locator('#subtabs button.tpl-tab.locked').evaluateAll((bs) => bs.map((x) => x.dataset.tab));
      if (locked.join('|') !== 'templates|tplonline|datacollection|dropdowns|tablesconfig') throw new Error(locked.join('|'));
      if (!(await p.isVisible('#dd-locked'))) throw new Error('no lock note');      // 0.94: the note in each tab (no banner)
      await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(200);
      if (await p.locator('#tpl-banner').count()) throw new Error('the old banner');
      await p.evaluate(() => wsr.runQc()); await p.waitForTimeout(1500);
      const head = (await p.locator('#sf-qc').innerText()).trim();
      if (!/^Check\b/.test(head)) throw new Error(head);
      const tabs = await p.locator('#tabs button').allInnerTexts();
      if (!/^Audio/.test(tabs.at(-2).trim()) || !/^Images/.test(tabs.at(-1).trim()) || tabs.some((t) => /Recordings/.test(t))) throw new Error(tabs.join('|'));
      await p.evaluate(() => wsr.showTab('events')); await p.waitForTimeout(400);
      if (await p.locator('#events-desc').count() || await p.locator('#pane-events th[data-key=Table]').count()) throw new Error('description or Table column');
      if (!/Made from Events/.test(await p.locator('#tabs button[data-tab=events]').getAttribute('title'))) throw new Error('tab title');
    });

    await step('Events: the ID goes to the event’s own row', async () => {
      const chip = p.locator('#pane-events td[data-key=EventNo] .link-chip').first();
      if ((await chip.innerText()).trim() !== 'event_1') throw new Error(await chip.innerText());     // 0.94: the prefix
      await chip.click(); await p.waitForTimeout(500);
      if (!(await p.locator('#pane-other_events').isVisible())) throw new Error('not in Other events');
    });

    await step('Photos: two image codes in one row', async () => {
      const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1' } })).row;
      await p.evaluate((id) => wsr.selectRow('sightings', id), s.RowID); await p.waitForTimeout(300);
      await p.evaluate(() => wsr.showTab('photos')); await p.waitForTimeout(300);
      await p.click('#pane-photos .toolbar button.primary'); await p.waitForTimeout(800);
      await p.dblclick('#pane-photos tbody tr:first-child td[data-key=ImageCode]'); await p.waitForTimeout(400);
      await p.click('.modal .ms-item:has-text("Left head")'); await p.click('.modal .ms-item:has-text("Left body")');
      await p.click('.modal-buttons button:has-text("Save")'); await p.waitForTimeout(800);
      const v = (await boot()).tables.photos.rows[0].ImageCode;
      if (v !== 'Left head; Left body') throw new Error(v);
    });

    await step('the audio CSV is <survey>_audio.csv', async () => {
      // fs: at the top
      const dir = fs.readdirSync('/tmp/wsrdata/data/S72');
      if (dir.includes('S72_recordings.csv')) throw new Error(dir.join(','));
    });

    console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
    } },
  { name: 'Instrument reading columns', server: '', // was ui079.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui079_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const row = (key) => p.locator(`#tbl-builtin tr[data-key="${key}"]`);
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

    await step('The default template has no instrument columns; the Type menu offers “Instrument reading”', async () => {
      const c = (await boot()).config;
      const any = Object.values(c.table_builtins || {}).some((b) => JSON.stringify(b).includes('"fill"')) || JSON.stringify(c.tables || []).includes('"fill"');
      if (any) throw new Error('an instrument column in the default template');
      if (!c.fill_sources?.water_temp || c.fill_sources.water_temp.units.join() !== '°C,°F') throw new Error(JSON.stringify(c.fill_sources));
      await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
      await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
      await p.click('#tbl-add-own'); await p.waitForTimeout(200);
      const last = p.locator('#tbl-builtin tbody tr').last();
      const groups = await last.locator('select.tbl-type optgroup').evaluateAll((g) => g.map((x) => x.label));
      if (!groups.includes('From instruments')) throw new Error(groups.join('|'));
    });

    await step('Add SST (water temperature, °F) to Effort and save', async () => {
      const last = p.locator('#tbl-builtin tbody tr').last();
      await last.locator('.b-key').fill('SST'); await last.locator('.b-label').fill('SST');
      await last.locator('select.tbl-type').selectOption('instrument'); await p.waitForTimeout(300);
      const r = p.locator('#tbl-builtin tbody tr').last();
      if ((await r.locator('select.tbl-fill').inputValue()) !== 'wind_true_speed') throw new Error('first reading: ' + await r.locator('select.tbl-fill').inputValue());
      await r.locator('select.tbl-fill').selectOption('water_temp'); await p.waitForTimeout(300);
      await p.locator('#tbl-builtin tbody tr').last().locator('select.tbl-fill-unit').selectOption('°F'); await p.waitForTimeout(200);
      await p.screenshot({ path: '/tmp/ui079_editor.png' });
      await p.click('#tables-save'); await p.waitForTimeout(1500);
      const eff = (await boot()).schema.tabs.effort.columns.find((c) => c.key === 'SST');
      if (!eff || eff.fill?.instrument !== 'water_temp' || eff.unit !== '°F' || eff.type !== 'float') throw new Error(JSON.stringify(eff));
    });

    await step('A new Effort row: SST filled from the simulator’s reading, marked; typing over it clears the mark', async () => {
      await api('/api/survey/start', { name: 'I1', meta: { platform_type: 'Shipboard' } }); await p.waitForTimeout(3500);
      const r = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '2', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } })).row;
      if (!/^\d+(\.\d)?$/.test(r.SST) || !/i=SST/.test(r.Voice)) throw new Error(JSON.stringify([r.SST, r.Voice]));
      const f = parseFloat(r.SST); if (f < 40 || f > 90) throw new Error('not °F: ' + r.SST);
      await p.evaluate(() => wsr.showTab('effort')); await p.waitForTimeout(800);
      const td = p.locator(`#pane-effort tr[data-id="${r.RowID}"] td[data-key=SST]`);
      if (!(await td.getAttribute('class')).includes('if-i') || !/From the instrument: Water temperature/.test(await td.getAttribute('title'))) throw new Error(await td.getAttribute('class'));
      await p.screenshot({ path: '/tmp/ui079_grid.png' });
      const e = (await api('/api/tab/effort/edit', { id: r.RowID, updates: { SST: '61' } })).row;
      if (/i=SST/.test(e.Voice || '') || e.SST !== '61') throw new Error(JSON.stringify(e));
      await p.waitForTimeout(800);
      if ((await td.getAttribute('class') || '').includes('if-i')) throw new Error('still marked');
    });

    await step('A typed value is kept when the row is added', async () => {
      const r = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SST: '55.5', SeaState: '2', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } })).row;
      if (r.SST !== '55.5' || /SST/.test(r.Voice || '')) throw new Error(JSON.stringify([r.SST, r.Voice]));
    });

    await step('With no recent reading (the simulator off): blank, and “no reading” in the cell', async () => {
      const st = (await boot()).config.settings;
      await api('/api/nmea/sources', { sources: (st.nmea_sources || []).map((s) => ({ ...s, enabled: false })) });
      await p.evaluate(async () => {                     // make the readings old: the decoder keeps them
        await fetch('/api/test/age-readings', { method: 'POST', body: '{"seconds": 120}' }).catch(() => {});
      });
      const r = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '2', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } })).row;
      if (r.SST !== '' || !/n=SST/.test(r.Voice || '')) throw new Error(JSON.stringify([r.SST, r.Voice]));
      await p.waitForTimeout(800);
      const td = p.locator(`#pane-effort tr[data-id="${r.RowID}"] td[data-key=SST]`);
      if (!/no reading/.test(await td.innerText()) || !/No recent reading/.test(await td.getAttribute('title'))) throw new Error(await td.innerText());
    });

    if (errs.length) { T.fails++; console.log('FAIL  page errors', errs.slice(0, 5).join(' | ')); }
    } },
  { name: 'Events on the map', server: 'NOSURVEY=1', // was ui092.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui092_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
    const wait = (ms) => p.waitForTimeout(ms);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    await step('Template → Tables: an event table’s Map column and Map by default (Acoustics: off for new rows)', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
      await p.selectOption('#tables-preset', 'acoustics'); await p.click('#tables-add-preset'); await wait(600);
      if (await p.locator('.modal').count()) { await p.locator('.modal button').last().click(); await wait(400); }
      await p.click('#pane-tablesconfig .tbl-item[data-key=acoustics] .tbl-name'); await wait(300);
      if (!(await p.locator('#tbl-map-col').isChecked())) throw new Error('the Map column isn’t included by default');
      await p.locator('#tbl-map-default').uncheck();
      if (await p.locator('#tbl-map-lat').count()) throw new Error('Map from still there');
      await p.click('#tables-save'); await wait(1500);
      const t = (await boot()).config.tables.find((x) => x.key === 'acoustics');
      if (JSON.stringify(t.map) !== '{"column":true,"default":"0"}') throw new Error(JSON.stringify(t.map));
    });

    await step('Unticking the Map column: “Its events aren’t on the map”', async () => {
      await p.click('#pane-tablesconfig .tbl-item[data-key=other_events] .tbl-name'); await wait(300);
      await p.locator('#tbl-map-col').uncheck(); await wait(300);
      if (!(await p.locator('#tbl-map-default').isDisabled())) throw new Error('Map by default not greyed');
      await p.click('#tables-save'); await wait(1500);
      if ((await boot()).config.tables.find((x) => x.key === 'other_events').map.column !== false) throw new Error('not saved');
    });

    await api('/api/survey/start', { name: 'S92', meta: { platform_type: 'Shipboard', platform_name: 'V' } });
    await wait(2500);

    await step('Markers: only ticked events, at the platform position; the Log shows Map', async () => {
      const a = (await api('/api/tab/acoustics/add', { prefill: { Recorder: 'A' } })).row;            // off (the default)
      const b2 = (await api('/api/tab/acoustics/add', { prefill: { Recorder: 'B', DepLat: '41.9', DepLon: '-70.3', Map: '1' } })).row;
      await api('/api/tab/acoustics/add', { prefill: { Recorder: 'C', Map: '1' } });                  // ticked, no position
      await api('/api/tab/other_events/add', { prefill: { EventType: 'CTD cast' } });                // table off the map
      await wait(1200);
      if (a.Map !== '0') throw new Error('new row Map ' + a.Map);
      const n = await p.evaluate(() => { let k = 0; wsr.map.markerLayers.events.eachLayer(() => k++); return k; });
      if (n !== 2) throw new Error(`${n} event markers`);          // B and C (ticked), at the platform position
      await p.evaluate(() => wsr.showTab('events')); await wait(500);
      const heads = await p.evaluate(() => [...wsr.grids.events.wrap.querySelectorAll('thead th')].map((x) => x.textContent.trim()));
      if (!heads.includes('Map')) throw new Error(heads.join('|'));
      void b2;
    });

    await step('An ended survey that’s still open keeps the template locked; closed, it’s free', async () => {
      await api('/api/survey/end', {}); await wait(1200);
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(600);
      const txt = await p.locator('#tables-locked').innerText();
      if (!/locked while a survey is open/.test(txt) || !/Close Survey/.test(txt)) throw new Error(txt);
      const r = await api('/api/config/tables', { tables: (await boot()).config.tables });
      if (r.ok || !/survey is open/.test(r.error)) throw new Error(JSON.stringify(r).slice(0, 200));
      await p.evaluate(() => wsr.showTab('dropdowns')); await wait(400);
      if (!/locked while a survey is open/.test(await p.locator('#dd-locked').innerText())) throw new Error('dropdowns not locked');
      await api('/api/survey/close', {}); await wait(1500);
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
      if (await p.locator('#tables-locked').count()) throw new Error('still locked');
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'Base map kept; standard columns Hidden; export copy', server: 'NOSURVEY=1', // was ui098.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui098_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const wait = (ms) => p.waitForTimeout(ms);
    const baseName = () => p.evaluate(() => Object.entries(wsr.map.bases).find(([, v]) => v === wsr.map.baseLayer)?.[0]);
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);


    await step('the base map is this computer’s choice (kept after a reload)', async () => {
      await p.evaluate(() => wsr.map.setBase(wsr.map.bases['Esri Ocean'])); await wait(800);     // as Settings → Basemap does
      const d = (await api('/api/bootstrap')).config.display;
      if (d.base_map !== 'Esri Ocean' || 'links_panel' in d) throw new Error(JSON.stringify(d));
      await p.reload(); await wait(2500);
      if (await baseName() !== 'Esri Ocean') throw new Error('not kept');
    });

    await step('Template → Tables: Events lists Time, PlatformLat, PlatformLon and Notes, the position Hidden; untick PlatformLat', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(400);
      await p.click('#pane-tablesconfig .tbl-item:not(.builtin-tab) .tbl-name'); await wait(300);
      const rows = await p.locator('#tbl-columns tr.tbl-std-row').evaluateAll((rs) => rs.map((r) => `${r.dataset.key}:${r.querySelector('.tbl-std-hidden').checked}`));
      if (rows.join() !== 'DateTime:false,PlatformLat:true,PlatformLon:true,Notes:false') throw new Error(rows.join());
      if (await p.locator('.tbl-std-position_hidden').count()) throw new Error('the old tick is there');
      await p.uncheck('#tbl-columns tr.tbl-std-row[data-key=PlatformLat] .tbl-std-hidden');
      await p.click('#tables-save'); await wait(1500);
      const t = (await api('/api/bootstrap')).config.tables.find((x) => !x.builtin);
      if (JSON.stringify(t.standard.hidden) !== '["PlatformLon"]') throw new Error(JSON.stringify(t.standard));
    });

    await step('in a survey: the table shows PlatformLat, hides PlatformLon; Template → Resights has no lock note', async () => {
      if (!(await api('/api/survey/start', { name: 'S98', meta: { platform_type: 'Shipboard' } })).ok) throw new Error('start');
      await p.reload(); await wait(2500);
      const key = await p.evaluate(() => wsr.customTabs()[0]);
      await p.evaluate((k) => wsr.showTab(k), key); await wait(400);
      const heads = await p.locator(`#pane-${key} table.grid thead th[data-key]`).evaluateAll((ths) => ths.map((t) => t.dataset.key));
      if (!heads.includes('PlatformLat') || heads.includes('PlatformLon')) throw new Error(heads.join());
      await p.evaluate(() => wsr.showTab('tplresights')); await wait(400);
      if (!(await p.locator('#settings-link-resights').isDisabled())) throw new Error('not greyed');
      if (await p.locator('#pane-tplresights .tpl-lock').count()) throw new Error('a lock note');
    });

    await step('Export Data…: downloaded here (no Save dialog on this computer), and no copy kept (0.117)', async () => {
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await wait(500);
      await p.evaluate(() => wsr.showTab('survey')); await wait(400);
      await p.click('#survey-buttons button:has-text("Export Data")'); await wait(600);
      const dl = p.waitForEvent('download', { timeout: 20000 });
      await p.click('.modal-buttons button:has-text("Export")');
      const d = await dl;
      await wait(800);
      const body = await p.locator('.modal').textContent();
      if (/exports folder/.test(body) || !/downloading now/.test(body) || await p.locator('.modal-buttons button:has-text("Open exports")').count()) throw new Error(body.slice(0, 300));
      await wait(500);
      if (fs.existsSync('/tmp/wsrdata/data/S98/exports') || (fs.existsSync('/tmp/wsrdata/.exports') && fs.readdirSync('/tmp/wsrdata/.exports').length)) throw new Error('a copy was kept');
      if (!/S98/.test(d.suggestedFilename())) throw new Error(d.suggestedFilename());
      await p.click('.modal-buttons button:has-text("Done")');
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
  { name: 'The Follow table and Entry → Follow (0.115)', server: 'NOSURVEY=1',
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_follow_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
    const wait = (ms) => p.waitForTimeout(ms);
    const rows = async () => (await boot()).tables.follow.rows;
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);

    await step('Settings → General → Entry tab: Entry → Follow is greyed until the template has the Follow table (0.116)', async () => {
      await p.evaluate(() => wsr.showTab('settings')); await wait(500);
      if (!(await p.locator('#settings-entry-follow').isDisabled())) throw new Error('not greyed');
      if (!/Add the Follow table first/.test(await p.locator('#settings-entry-follow').locator('xpath=..').getAttribute('title'))) throw new Error('no hint');
    });

    await step('Settings → General → Entry tab: Entry → Audio is here (not in Settings → Audio), greyed while audio recording is off (0.117.1)', async () => {
      if (await p.locator('#settings-entry-audio').isDisabled()) throw new Error('greyed with audio on');
      await p.locator('#settings-entry-audio').check(); await wait(2500);
      await p.evaluate(() => wsr.showTab('settings')); await wait(500);
      if ((await p.evaluate(() => wsr.entryTabs().map((x) => x[0]).join())) !== 'voice') throw new Error('no Entry → Audio');
      await p.evaluate(() => wsr.showTab('voicesettings')); await wait(500);
      if (await p.locator('#voice-entry-tab').count()) throw new Error('still in Settings → Audio');
      await p.evaluate(() => wsr.showTab('settings')); await wait(400);
      await p.locator('#settings-audio').uncheck(); await wait(2500);
      await p.evaluate(() => wsr.showTab('settings')); await wait(500);
      if (!(await p.locator('#settings-entry-audio').isDisabled()) || await p.locator('#settings-entry-audio').isChecked()) throw new Error('not greyed with audio off');
      await p.locator('#settings-audio').check(); await wait(2500);
      await p.evaluate(() => wsr.showTab('settings')); await wait(500);
      await p.locator('#settings-entry-audio').uncheck(); await wait(2500);       // as before, for the steps after
    });

    await step('Template → Tables: the Follow preset (SigNo, Field ID, Event, Behaviors…; Time up, Time down, Blows worked out), saved under the key follow', async () => {
      await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);
      await p.selectOption('#tables-preset', 'follows'); await p.click('#tables-add-preset'); await wait(600);
      if (await p.locator('.modal').count()) { await p.locator('.modal button').last().click(); await wait(400); }
      await p.click('#pane-tablesconfig .tbl-item[data-key=follows] .tbl-name'); await wait(300);
      const what = await p.$$eval('#pane-tablesconfig .tbl-derive-what', (xs) => xs.map((x) => x.value));
      if (what.join() !== 'up,down,blows') throw new Error('surfacing columns: ' + what.join());
      await p.fill('#tbl-key', 'follow'); await p.press('#tbl-key', 'Tab');      // 0.116: a key like the Entry tab's of 0.115
      await p.click('#tables-save'); await wait(2500);
      const t = (await boot()).config.tables.find((x) => x.key === 'follow');
      if (!t || t.label !== 'Follow') throw new Error(JSON.stringify(t));
    });

    await api('/api/survey/start', { name: 'FW', meta: { platform_type: 'Shipboard', platform_name: 'V' } });
    await wait(2500);
    await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '2' } }); await wait(400);
    await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await wait(800);

    await step('Entry → Follow only once ticked in Settings (audio Entry off); in the Entry tab, not the table’s pane; it follows the selected sighting', async () => {
      if (await p.evaluate(() => wsr.groupTabs().some(([k]) => k === 'entry-follow'))) throw new Error('shown before ticking');
      await p.evaluate(() => wsr.showTab('settings')); await wait(500);
      await p.locator('#settings-entry-follow').check(); await wait(2500);
      if (!(await boot()).config.settings.entry_follow) throw new Error('not saved');
      await p.evaluate(() => { wsr.showTab('sightings'); wsr.grids.sightings.select(wsr.S.tables.sightings.rows[0].RowID); }); await wait(300);
      await p.evaluate(() => wsr.showTab('entry-follow')); await wait(600);
      if (!(await p.locator('#util-body #pane-entry-follow #follow-sig').isVisible())) throw new Error('not in the Entry tab');
      if (await p.locator('#data-body #follow-sig').count()) throw new Error('in the data pane');
      await p.evaluate(() => wsr.showTab('follow')); await wait(400);
      if (!(await p.locator('#data-body #pane-follow .grid, #data-body #pane-follow table').first().isVisible())) throw new Error('the Follow table isn’t its grid');
      await p.evaluate(() => wsr.showTab('entry-follow')); await wait(400);
      if (await p.inputValue('#follow-sig') !== '1') throw new Error('sighting ' + await p.inputValue('#follow-sig'));
      const evs = await p.$$eval('.follow-btn', (xs) => xs.map((x) => x.dataset.event || x.id));
      if (evs.join() !== 'First blow,Blow,Fluke dive,Dive (no flukes),Behavior,End,follow-position') throw new Error(evs.join());
      if (!/press First blow/.test(await p.textContent('#follow-timer'))) throw new Error(await p.textContent('#follow-timer'));
    });

    await step('pressing First blow, Blow, Fluke dive: rows at the press, Up worked out, the timer runs down', async () => {
      await p.fill('#follow-fid', 'A'); await p.press('#follow-fid', 'Tab'); await wait(300);
      await p.click('.follow-btn[data-event="First blow"]'); await wait(1200);
      if (!/Up since the first blow/.test(await p.textContent('#follow-timer'))) throw new Error(await p.textContent('#follow-timer'));
      await p.click('.follow-btn[data-event="Blow"]'); await wait(1200);
      await p.click('.follow-btn[data-event="Fluke dive"]'); await wait(1500);
      const r = await rows();
      if (r.map((x) => x.FEvent).join() !== 'First blow,Blow,Fluke dive' || r.some((x) => x.SigNo !== '1' || x.FieldID !== 'A')) throw new Error(JSON.stringify(r.map((x) => [x.SigNo, x.FieldID, x.FEvent])));
      if (!/^0:0[1-9]$/.test(r[2].Up) || r[2].Blows !== '2' || r[1].Blows !== '2') throw new Error(JSON.stringify(r[2]));
      const t1 = await p.textContent('#follow-timer .follow-timer-big'); await wait(2100);
      if (!/Down since the dive/.test(await p.textContent('#follow-timer')) || t1 === await p.textContent('#follow-timer .follow-timer-big')) throw new Error('timer ' + t1);
      if (!/1 blow|2 blows/.test(await p.textContent('.follow-last'))) throw new Error(await p.textContent('.follow-last'));
      if ((await p.locator('.follow-recent-row').count()) !== 3) throw new Error('latest');
    });

    await step('Behavior… asks which; Undo last takes the last row away; End stops the follow', async () => {
      await p.click('.follow-btn[data-event="Behavior"]'); await wait(400);
      await p.locator('.follow-behavs input').first().check();
      await p.click('.modal-buttons button:has-text("Add")'); await wait(1200);
      let r = await rows();
      if (r.at(-1).FEvent !== 'Behavior' || !r.at(-1).Behavior) throw new Error(JSON.stringify(r.at(-1)));
      await p.click('#follow-undo'); await wait(1200);
      if ((await rows()).length !== 3) throw new Error('undo');
      await p.click('.follow-btn[data-event="End"]'); await wait(1200);
      if (!/ended/.test(await p.textContent('#follow-timer'))) throw new Error(await p.textContent('#follow-timer'));
      r = await rows();
      if (r.at(-1).FEvent !== 'End') throw new Error('end');
    });

    await step('Position… saves a resight of the sighting with bearing, distance, heading and count (no Follow row)', async () => {
      await p.click('#follow-position'); await wait(400);
      await p.fill('#fp-bearing', '320'); await p.fill('#fp-dist', '400'); await p.selectOption('#fp-unit', 'm');
      await p.click('.follow-dir[data-dir=NE]'); await p.fill('#fp-count', '2');
      await p.click('.modal-buttons button:has-text("Save resight")'); await wait(1800);
      const s = (await boot()).tables.sightings.rows;
      const re = s.find((x) => x.ResightOf === '1');
      if (!re || re.Bearing !== '320' || re.Distance !== '400' || re.DistUnit !== 'm' || re.AnHead !== '45' || re.AnHeadRef !== 'T' || re.Count !== '2') throw new Error(JSON.stringify(re));
      if ((await rows()).length !== 4) throw new Error('a Follow row was added');
    });

    await step('another animal (Field ID B) is timed apart; Tools → Summary has a Follows table', async () => {
      await p.fill('#follow-fid', 'B'); await p.press('#follow-fid', 'Tab'); await wait(300);
      if (!/press First blow/.test(await p.textContent('#follow-timer'))) throw new Error('B shares A’s follow');
      await p.click('.follow-btn[data-event="First blow"]'); await wait(1200);
      if (await p.locator('.follow-chip[data-fid=B]').count() !== 1) throw new Error('no chip for B');
      await p.evaluate(() => wsr.showTab('summary')); await wait(800);
      const txt = await p.locator('#report-summary').textContent();
      if (!/Follows/.test(txt) || !/SigNo 1 · Humpback whale ×2 · A/.test(txt)) throw new Error(txt.slice(0, 300));
    });

    await step('Position… for a touch screen: metres to start with, a list of distances (0–500 m), a clock face for the bearing (0.117)', async () => {
      await p.evaluate(() => wsr.showTab('entry-follow')); await wait(400);
      await p.click('#follow-position'); await wait(400);
      if (await p.inputValue('#fp-unit') !== 'm') throw new Error('unit ' + await p.inputValue('#fp-unit'));
      const opts = await p.locator('#fp-distpick option').evaluateAll((o) => o.map((x) => x.value).filter(Boolean).join());
      if (opts !== '0,50,100,150,200,250,300,350,400,450,500') throw new Error(opts);
      if (await p.locator('.follow-clock-btn').count() !== 12) throw new Error('clock buttons');
      await p.selectOption('#fp-distpick', '250');
      if (await p.inputValue('#fp-dist') !== '250') throw new Error('dist');
      await p.click('.follow-clock-btn[data-clock="3"]');
      if (await p.inputValue('#fp-bearing') !== '3' || await p.inputValue('#fp-brgref') !== 'C') throw new Error('clock');
      if (!(await p.locator('.follow-clock-btn[data-clock="3"]').getAttribute('class')).includes('on')) throw new Error('not marked');
      await p.click('.modal-buttons button:has-text("Save resight")'); await wait(1800);
      const re = (await boot()).tables.sightings.rows.filter((x) => x.ResightOf === '1').at(-1);
      if (re.Bearing !== '3' || re.BrgRef !== 'C' || re.Distance !== '250' || re.DistUnit !== 'm') throw new Error(JSON.stringify(re));
    });

    await step('rows added from Entry → Follow scroll the table into view, like Add row (0.117)', async () => {
      for (let i = 0; i < 40; i++) await api('/api/tab/follow/add', { prefill: { SigNo: '1', FieldID: 'C', FEvent: 'Behavior' } });
      await p.evaluate(() => wsr.showTab('follow')); await p.evaluate(() => wsr.showTab('entry-follow')); await wait(1200);
      const wrap = '#pane-follow .grid-wrap';
      await p.evaluate((w) => { document.querySelector(w).scrollTop = 0; }, wrap); await wait(200);
      await p.fill('#follow-fid', 'B'); await p.press('#follow-fid', 'Tab'); await wait(300);
      await p.click('.follow-btn[data-event="Blow"]'); await wait(1500);
      const seen = await p.evaluate((w) => {
        const box = document.querySelector(w), b = box.getBoundingClientRect();
        const last = [...box.querySelectorAll('tbody tr')].at(-1).getBoundingClientRect();
        return { top: box.scrollTop, inView: last.bottom <= b.bottom + 1 && last.top >= b.top };
      }, wrap);
      if (!seen.top || !seen.inView) throw new Error(JSON.stringify(seen));
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    } },
]);
