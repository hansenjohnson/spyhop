// 0.68.0: Events made from the tables. Other events in the default template; Drones + Blow added (Blow asks for
// Drones); the tab order (custom tables, then Events and Recordings); Events read only (Go to its row, the Table chip,
// typing goes to the row); Add event → Other events; link chips and the picker for Blow → Drones; Links panel from an
// Events row; delete in the row's own table; the "Its rows are events" field; the map popup; the export option;
// Record buttons on the template's tables. (Replaces ui065, owned events.)
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui068_fail${fails}.png` }).catch(() => {}); } };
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
    if (tabs.join('|') !== 'sightings|effort|other_events|drones|blow|events|recordings') throw new Error(tabs.join('|'));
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

  await step('Links panel: a Drones row (and its Log row) shows “Linked from Blow”', async () => {
    await p.evaluate(() => wsr.selectRow('drones', wsr.S.tables.drones.rows[0].RowID)); await p.waitForTimeout(400);
    if (!(await p.locator('#pane-drones .links-panel').isVisible())) await p.click('#pane-drones .links-toggle');
    await p.waitForTimeout(300);
    let t = await p.locator('.links-panel').textContent();
    if (!/Blow \(1\)/.test(t)) throw new Error(t.slice(0, 300));
    await p.evaluate(() => wsr.selectRow('events', wsr.S.tables.events.rows[1].RowID)); await p.waitForTimeout(400);
    t = await p.locator('#pane-events .links-panel').textContent();
    if (!/Drones 1/.test(t) || !/Blow \(1\)/.test(t) || !/Its row/.test(t)) throw new Error(t.slice(0, 300));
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
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
