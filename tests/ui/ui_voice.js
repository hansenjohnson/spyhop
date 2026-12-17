// Audio recording and touch input (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium, devices } = require('playwright');

const { run } = require('./lib');

run('voice', [
  { name: 'Recording with the microphone', server: '', // was ui064.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui064_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await p.evaluate(() => fetch('/api/settings', { method: 'POST', body: JSON.stringify({ updates: { entry_tab: true } }) })); await p.reload(); await p.waitForTimeout(2500);   // 0.86: the Entry tab is off by default

    await step('Settings → Audio: the microphone (the fake one) and Test; Entry → Audio: a big button per table and Note', async () => {
      await p.evaluate(() => wsr.showTab('voicesettings')); await p.waitForTimeout(800);
      if (!(await p.locator('#voice-device').count()) || !(await p.locator('#voice-test').count())) throw new Error('no device or Test');
      await p.evaluate(() => wsr.showTab('voice')); await p.waitForTimeout(500);
      const big = await p.locator('#pane-voice .rec-big').evaluateAll((bs) => bs.map((x) => x.dataset.target));
      if (big.join('|') !== 'sightings|effort|other_events|note') throw new Error(big.join('|'));
    });

    let rowId;
    await step('● Record in Sightings: a draft row with its recording, the recorder, REC in the status bar', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      await p.click('#rec-sightings'); await p.waitForTimeout(1200);
      if (!(await p.locator('#voice-rec').isVisible())) throw new Error('no recorder');
      if (!/REC/.test(await p.locator('#sf-rec').innerText())) throw new Error('status bar: ' + await p.locator('#sf-rec').innerText());
      const s = (await boot()).tables.sightings.rows;
      if (s.length !== 1 || !/rec=1/.test(s[0].Voice)) throw new Error(JSON.stringify(s));
      rowId = s[0].RowID;
    });

    await step('the quiet after the tone stops it: saved, its length, the recorder closed', async () => {
      let rec;
      for (let i = 0; i < 20; i++) {
        rec = (await boot()).tables.recordings.rows[0];
        if (rec && rec.Status !== 'recording') break;
        await p.waitForTimeout(1000);
      }
      if (!rec || !/saved|waiting|note/.test(rec.Status) || !(+rec.Len > 0)) throw new Error(JSON.stringify(rec));
      if (rec.LinkedRowID !== rowId) throw new Error('not linked: ' + JSON.stringify(rec));
      await p.waitForTimeout(800);
      if (await p.locator('#voice-rec').isVisible()) throw new Error('recorder still open');
    });

    await step('▶ on the row; the Audio table’s panel plays it and goes to the row', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(500);
      if (!(await p.locator('#pane-sightings .voice-play').count())) throw new Error('no ▶');
      await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(500);
      await p.click('#pane-recordings tbody tr:first-child td[data-key=Status]'); await p.waitForTimeout(800);
      if (await p.locator('#rec-panel').count()) throw new Error('a click opened the panel (0.122: its ⓘ does)');
      await p.click('#pane-recordings tbody tr:first-child .row-inspect'); await p.waitForTimeout(800);
      if (!(await p.locator('#rec-panel audio').count())) throw new Error('no audio in the panel');
      const src = await p.locator('#rec-panel audio').getAttribute('src');
      if ((await p.evaluate((u) => fetch(u).then((r) => r.status), src)) !== 200) throw new Error('audio not served');
      await p.click('#rec-goto'); await p.waitForTimeout(600);
      if (!(await p.locator('#pane-sightings').isVisible())) throw new Error('not on Sightings');
    });

    await step('deleting the recording unlinks its row (the row stays)', async () => {
      await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(400);
      await p.click('#pane-recordings tbody tr:first-child .row-inspect'); await p.waitForTimeout(500);
      await p.click('#rec-delete'); await p.waitForTimeout(400);
      await p.locator('.modal-buttons button.primary, .modal-buttons button:has-text("Delete")').first().click(); await p.waitForTimeout(1200);
      const t = (await boot()).tables;
      if (t.recordings.rows.length !== 0) throw new Error('not deleted');
      if (t.sightings.rows.length !== 1 || /rec=/.test(t.sightings.rows[0].Voice || '')) throw new Error(JSON.stringify(t.sightings.rows));
    });

    await step('the Audio table (0.114, 0.122): ● Record audio (no Show filter) records a note; Duration (s) and Link, no Alt or Table', async () => {
      await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(400);
      if (await p.locator('#pane-recordings .rec-filter').count()) throw new Error('Show filter still there');
      const heads = (await p.locator('#pane-recordings thead th').allTextContents()).map((x) => x.trim());
      if (!heads.includes('Duration (s)') || !heads.includes('Link') || heads.includes('Table') || heads.includes('Row') || heads.includes('Alt') || heads.includes('For') || heads.includes('Len (s)')) throw new Error(heads.join('|'));
      if (!/Record audio/.test(await p.textContent('#rec-note'))) throw new Error(await p.textContent('#rec-note'));
      await p.click('#rec-note'); await p.waitForTimeout(1200);
      if (!/Stop/.test(await p.textContent('#rec-note'))) throw new Error('not recording: ' + await p.textContent('#rec-note'));
      let rec;
      for (let i = 0; i < 20; i++) {
        rec = (await boot()).tables.recordings.rows[0];
        if (rec && rec.Status !== 'recording') break;
        await p.waitForTimeout(1000);
      }
      if (!rec || rec.For !== 'Note' || rec.LinkedTab || 'Alt' in rec) throw new Error(JSON.stringify(rec));
      if ((await boot()).tables.sightings.rows.length !== 1) throw new Error('a note made a row');
      await p.waitForTimeout(800);
      if (!/Record audio/.test(await p.textContent('#rec-note'))) throw new Error('button not back');
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Touch drop-downs, recording again, phone editing', server: '', // was ui070b.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui070b_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const rows = async (t) => (await api('/api/bootstrap')).tables[t].rows;
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(1500);
    await api('/api/settings', { updates: { follow_vessel: true } });
    await p.reload(); await p.waitForTimeout(3000);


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
      await p.click('#pane-recordings tbody tr .row-inspect'); await p.waitForTimeout(500);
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
    } },
]);
