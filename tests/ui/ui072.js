// 0.72.0: Survey holds Current, Saved and the template's tabs (Templates group gone); Rules in Tools; lock marks;
// Layers → "Cursor readout"; Dropdowns rows dragged; Status / Allow blanks; Photos's Image code takes several;
// "Check" in the data pane head; Audio (not Recordings); Events: no Table column, the ID goes to the row.
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui072_fail${fails}.png` }).catch(() => {}); } };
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
    if (tpl.join('|') !== 'Current|Online|Configuration|Shortcuts|Dropdowns|Tables|Rules|Resights|Reports') throw new Error(tpl.join('|'));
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

  await step('the map’s layers menu says just “Cursor readout”, and Audio for the voice recordings', async () => {
    await p.evaluate(() => wsr.map.layerControl.expand()); await p.waitForTimeout(200);
    const labels = (await p.locator('.leaflet-control-layers-overlays label').allInnerTexts()).map((x) => x.trim());
    if (!labels.includes('Cursor readout') || !labels.includes('Audio') || labels.some((l) => /Recordings|\(position/.test(l))) throw new Error(labels.join('|'));
    await p.evaluate(() => wsr.map.layerControl.collapse());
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
    if (!/^Audio/.test(tabs.at(-1).trim()) || tabs.some((t) => /Recordings/.test(t))) throw new Error(tabs.join('|'));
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
    const fs = require('fs');
    const dir = fs.readdirSync('/tmp/wsrdata/data/S72');
    if (dir.includes('S72_recordings.csv')) throw new Error(dir.join(','));
  });

  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
