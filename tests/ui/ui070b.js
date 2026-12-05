// 0.70.2: long press / press-and-drag on a drop-down cell; the editing bar on a phone (no keyboard for a list,
// above the keyboard for text); Start over while recording; Record again; the transcribing spinner; no "Stopped
// following" message on opening; no table descriptions; a phone on its side: one swipeable row of tabs + buttons.
// Server: bash tests/ui/restart.sh fresh  (a survey open; fake mic)
const { chromium, devices } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui070b_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const rows = async (t) => (await api('/api/bootstrap')).tables[t].rows;
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(1500);
  await api('/api/settings', { updates: { follow_vessel: true } });
  await p.reload(); await p.waitForTimeout(3000);

  await step('opening Spyhop says nothing about following the vessel', async () => {
    const t = await p.locator('#toasts').textContent().catch(() => '');
    if (/Stopped following/.test(t)) throw new Error(t);
  });

  await step('a long press opens a drop-down; dragging onto an item and letting go picks it', async () => {
    await api('/api/tab/sightings/add', { prefill: {} });
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
    const td = p.locator('#pane-sightings tbody tr:last-child td[data-key=Species]');
    const bx = await td.boundingBox();
    await p.mouse.move(bx.x + 20, bx.y + bx.height / 2); await p.mouse.down(); await p.waitForTimeout(650);
    if (!(await p.locator('.dropdown .dd-item').count())) throw new Error('no drop-down after a long press');
    const it = p.locator('.dropdown .dd-item').nth(2);
    const name = await it.getAttribute('data-name');
    const ib = await it.boundingBox();
    await p.mouse.move(ib.x + 30, ib.y + ib.height / 2, { steps: 5 }); await p.mouse.up(); await p.waitForTimeout(800);
    const r = (await rows('sightings')).at(-1);
    if (r.Species !== name) throw new Error(`${r.Species} ≠ ${name}`);
  });

  await step('press and drag down opens it at once (mouse)', async () => {
    const td = p.locator('#pane-sightings tbody tr:last-child td[data-key=IDrel]');
    const bx = await td.boundingBox();
    await p.mouse.move(bx.x + 10, bx.y + 5); await p.mouse.down(); await p.mouse.move(bx.x + 12, bx.y + 40, { steps: 4 }); await p.waitForTimeout(200);
    const it = p.locator('.dropdown .dd-item[data-name=Probable]');
    const ib = await it.boundingBox();
    await p.mouse.move(ib.x + 20, ib.y + ib.height / 2, { steps: 4 }); await p.mouse.up(); await p.waitForTimeout(800);
    if ((await rows('sightings')).at(-1).IDrel !== 'Probable') throw new Error('IDrel');
  });

  await step('no written descriptions on custom tables (toolbar or editor)', async () => {
    await p.evaluate(() => wsr.showTab('other_events')); await p.waitForTimeout(300);
    if (await p.locator('#pane-other_events .table-desc').count()) throw new Error('toolbar description');
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
    await p.click('#pane-tablesconfig .tbl-item.drag-row .tbl-name'); await p.waitForTimeout(300);
    if (/Description/.test(await p.textContent('#pane-tablesconfig .tbl-form'))) throw new Error('editor description');
    await api('/api/survey/start', { name: 'B70', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
    await p.reload(); await p.waitForTimeout(2500);
  });

  await step('recording: ↺ Start over keeps the same recording and row; ↺ Record again makes a new one for the row', async () => {
    await api('/api/settings', { updates: { voice_on: true, voice_quiet_s: 0 } }); await p.waitForTimeout(800);
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
    await p.click('#rec-sightings'); await p.waitForTimeout(1500);
    const n = (await rows('sightings')).length;
    await p.click('#rec-restart'); await p.waitForTimeout(1200);
    const st = (await api('/api/voice/status')).voice;
    if (st.current?.recno !== 1 || (await rows('sightings')).length !== n) throw new Error(JSON.stringify(st.current));
    await p.click('#voice-rec button:has-text("Stop and save")'); await p.waitForTimeout(1500);
    await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(300);
    await p.click('#pane-recordings tbody tr td[data-key=RecNo]'); await p.waitForTimeout(500);
    await p.click('#rec-again'); await p.waitForTimeout(300);
    await p.click('.modal-buttons button:has-text("Record again")'); await p.waitForTimeout(1500);
    const st2 = (await api('/api/voice/status')).voice;
    if (st2.current?.recno !== 2 || (await rows('sightings')).length !== n) throw new Error(JSON.stringify(st2.current));
    await p.click('#voice-rec button:has-text("Stop and save")'); await p.waitForTimeout(1200);
    const recs = await rows('recordings');
    if (recs.map((r) => r.RecNo).join('|') !== '2') throw new Error(recs.map((r) => r.RecNo).join('|'));
  });

  await step('the transcribing spinner shows in the status bar and on the status', async () => {
    await p.evaluate(() => { wsr.S.voice = { ...wsr.S.voice, stt: { ...(wsr.S.voice.stt || {}), now: { recno: 2 }, waiting: 1 } }; wsr.voice.updateStatusBar(); });
    if (!(await p.isVisible('#sf-stt .spinner')) || !/Transcribing 2 · 1 waiting/.test(await p.textContent('#sf-stt'))) throw new Error(await p.textContent('#sf-stt'));
    const anim = await p.evaluate(() => { const s = document.createElement('span'); s.className = 'rec-status st-transcribing'; document.body.append(s); const a = getComputedStyle(s, '::before').animationName; s.remove(); return a; });
    if (anim !== 'spin') throw new Error(anim);
  });

  // a phone
  const P = await (await b.newContext({ ...devices['iPhone 13'] })).newPage();
  P.setDefaultTimeout(8000);
  P.on('pageerror', (e) => errs.push('phone PAGEERR ' + e.message));
  await P.goto('http://127.0.0.1:8765/'); await P.waitForTimeout(3000);

  await step('phone: a list cell edits in a bar at the top, with no keyboard; tapping an item picks it', async () => {
    await P.evaluate(() => wsr.showTab('sightings')); await P.waitForTimeout(300);
    await P.evaluate(() => { const g = wsr.grids.sightings; g.select(g.rows.at(-1).RowID, 'NumConf'); g.startEdit(); }); await P.waitForTimeout(400);
    const bar = await P.locator('.touch-edit').boundingBox();
    if (!bar || bar.y > 5) throw new Error(`bar at ${JSON.stringify(bar)}`);
    if (await P.getAttribute('.touch-edit .cell-editor', 'inputmode') !== 'none') throw new Error('keyboard for a list');
    const dd = await P.locator('.dropdown.touch-list').boundingBox();
    if (!dd || dd.y < bar.y + bar.height - 2) throw new Error('list not under the bar');
    await P.tap('.dropdown .dd-item[data-name=Exact]'); await P.waitForTimeout(800);
    if ((await rows('sightings')).at(-1).NumConf !== 'Exact' || await P.locator('.touch-edit').count()) throw new Error('not picked');
  });

  await step('phone: a text cell edits in the bar (keyboard allowed); Done saves', async () => {
    await P.evaluate(() => { const g = wsr.grids.sightings; g.select(g.rows.at(-1).RowID, 'Notes'); g.startEdit(); }); await P.waitForTimeout(300);
    if (await P.getAttribute('.touch-edit .cell-editor', 'inputmode') === 'none') throw new Error('no keyboard for text');
    await P.fill('.touch-edit .cell-editor', 'near the buoy'); await P.tap('.touch-edit .te-done'); await P.waitForTimeout(800);
    if ((await rows('sightings')).at(-1).Notes !== 'near the buoy') throw new Error('not saved');
  });
  await P.context().close();

  await step('phone on its side: tabs, Error check and □ in one swipeable row; no help line; rows to see', async () => {
    const L = await (await b.newContext({ ...devices['iPhone 13 landscape'] })).newPage();
    await L.goto('http://127.0.0.1:8765/'); await L.waitForTimeout(2500);
    await L.evaluate(() => wsr.showTab('sightings'));
    for (let i = 0; i < 6; i++) await L.evaluate(() => fetch('/api/tab/sightings/add', { method: 'POST', body: '{}' }));
    await L.evaluate(() => wsr.setPaneMax ? wsr.setPaneMax('data', true) : null); await L.waitForTimeout(600);
    const tops = await L.evaluate(() => ['#tabs', '#sf-qc', '#data-pane .pane-head .pane-max'].map((s) => { const e = document.querySelector(s); return e && !e.hidden ? Math.round(e.getBoundingClientRect().top) : null; }));
    const head = await L.evaluate(() => { const h = document.querySelector('#data-pane .pane-head'); return [getComputedStyle(h).flexWrap, getComputedStyle(h).overflowX]; });
    if (head.join() !== 'nowrap,auto') throw new Error(head.join());
    if (Math.abs(tops[0] - tops[2]) > 12) throw new Error(`not one row ${tops}`);
    if (await L.isVisible('#bottom')) throw new Error('help line');
    if (await L.evaluate(() => getComputedStyle(document.querySelector('#pane-sightings .toolbar')).flexWrap) !== 'nowrap') throw new Error('toolbar wraps');
    await L.context().close();
  });

  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
