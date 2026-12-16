// Shared devices and backups (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { spawn, execSync } = require('child_process');
const { run } = require('./lib');

run('sharing', [
  { name: 'A trusted tablet enters data', server: '', // was ui070.js
    fn: async ({ b, T }) => {
    const lctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
    const vctx = await b.newContext({ viewport: { width: 1280, height: 820 } });
    const L = await lctx.newPage(), V = await vctx.newPage();
    for (const p of [L, V]) p.setDefaultTimeout(8000);
    const errs = [];
    for (const [n, p] of [['laptop', L], ['tablet', V]]) {
      p.on('pageerror', (e) => errs.push(`${n} PAGEERR ${e.message}`));
      p.on('console', (m) => { if (m.type() === 'error' && !/40[0134]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(`${n} ${m.text()}`); });
    }
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await L.screenshot({ path: `/tmp/ui070_fail${T.fails}L.png` }).catch(() => {}); await V.screenshot({ path: `/tmp/ui070_fail${T.fails}V.png` }).catch(() => {}); } };
    const api = (path, body) => L.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const rows = async (t) => (await api('/api/bootstrap')).tables[t].rows;
    await L.goto('http://127.0.0.1:8765/'); await L.waitForTimeout(2500);
    await api('/api/settings', { updates: { sharing_enabled: true, viewer_port: 8766 } }); await L.waitForTimeout(1500);
    await V.goto('http://127.0.0.1:8766/'); await V.waitForTimeout(2500);

    await step('the tablet starts view only; its pill asks the laptop', async () => {
      if ((await V.textContent('#sf-viewer')).trim() !== 'View only') throw new Error(await V.textContent('#sf-viewer'));
      await V.evaluate(() => wsr.showTab('other_events')); await V.waitForTimeout(300);
      if (!(await V.locator('#pane-other_events .toolbar button.primary').isDisabled())) throw new Error('Add row enabled');
      await V.click('#sf-viewer'); await V.waitForTimeout(300);
      await V.fill('#device-ask-name', 'Back deck tablet');
      await V.click('.modal-buttons button:has-text("Ask the laptop")'); await V.waitForTimeout(1200);
    });

    await step('the laptop gets a prompt and approves it with Events access', async () => {
      const t = await L.locator('.modal').textContent();
      if (!/Back deck tablet/.test(t) || !/asks to add and edit data/.test(t)) throw new Error(t.slice(0, 200));
      if (await L.inputValue('#device-access') !== 'events') throw new Error('default access');
      await L.click('.modal-buttons button:has-text("Approve")'); await L.waitForTimeout(3500);   // the tablet reloads
      await L.evaluate(() => wsr.showTab('sharing')); await L.waitForTimeout(400);
      const tr = await L.locator('#sharing-trusted tbody tr').count();
      if (tr !== 1 || await L.inputValue('#sharing-trusted .dev-access') !== 'events') throw new Error('trusted list');
    });

    await step('Events: the tablet adds an Other events row; Sightings stays locked', async () => {
      await V.waitForTimeout(1500);
      const pill = (await V.textContent('#sf-viewer')).trim();
      if (pill !== 'Back deck tablet · Events') throw new Error(pill);
      await V.evaluate(() => wsr.showTab('other_events')); await V.waitForTimeout(300);
      await V.click('#pane-other_events .toolbar button.primary'); await V.waitForTimeout(1000);
      if ((await rows('other_events')).length !== 1) throw new Error('no row');
      await V.evaluate(() => wsr.showTab('sightings')); await V.waitForTimeout(300);
      if (!(await V.locator('#pane-sightings .toolbar button.primary').isDisabled())) throw new Error('sightings Add row enabled');
      const r = await V.evaluate(() => fetch('/api/tab/sightings/add', { method: 'POST', body: '{}' }).then((x) => x.status));
      if (r !== 403) throw new Error(`sightings add ${r}`);
    });

    await step('Full: the tablet reloads, adds a sighting, and its Survey pane is unlocked', async () => {
      await L.selectOption('#sharing-trusted .dev-access', 'full'); await L.waitForTimeout(3500);
      await V.waitForTimeout(1000);
      if (!/Full data entry/.test(await V.textContent('#sf-viewer'))) throw new Error(await V.textContent('#sf-viewer'));
      await V.evaluate(() => wsr.showTab('sightings')); await V.waitForTimeout(300);
      await V.click('#pane-sightings .toolbar button.primary'); await V.waitForTimeout(1000);
      if ((await rows('sightings')).length !== 1) throw new Error('no sighting');
      await V.evaluate(() => wsr.showTab('survey')); await V.waitForTimeout(400);
      if (!(await V.locator('#pane-survey input:not(.view-locked)').count())) throw new Error('survey still locked');
    });

    await step('Undo on the tablet: only its own change; then says nothing of its own is left', async () => {
      await api('/api/tab/sightings/add', {}); await L.waitForTimeout(800);        // the laptop's, after the tablet's
      const before = await rows('sightings');
      if (before.length !== 2) throw new Error(`rows ${before.length}`);
      await V.evaluate(() => wsr.showTab('sightings')); await V.waitForTimeout(300);
      await V.click('#undo-sightings'); await V.waitForTimeout(1000);
      const after = await rows('sightings');
      if (after.length !== 1 || after[0].RowID !== before[1].RowID) throw new Error('the laptop\'s row was undone');
      await V.click('#undo-sightings');
      await V.locator('.toast:has-text("Nothing of yours to undo")').first().waitFor({ timeout: 4000 }).catch(() => { throw new Error('no message'); });
      if ((await rows('sightings')).length !== 1) throw new Error('undid the laptop\'s row');
    });

    await step('removed: the tablet is view only again', async () => {
      L.once('dialog', (d) => d.accept());
      await L.click('#sharing-trusted button.danger'); await L.waitForTimeout(300);
      await L.click('.modal-buttons button:has-text("Remove")'); await L.waitForTimeout(3500);
      await V.waitForTimeout(1000);
      if ((await V.textContent('#sf-viewer')).trim() !== 'View only') throw new Error(await V.textContent('#sf-viewer'));
    });

    await api('/api/settings', { updates: { sharing_enabled: false } });
    console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
    } },
  { name: 'Backups to a drive and pulled by another Spyhop or browser', server: 'SIMFLAG=--sim', // was ui086.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[0134]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui086_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body, port = 8765) => p.evaluate(([path, body, port]) => fetch(`http://127.0.0.1:${port}${path}`, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body, port]);
    const boot = () => api('/api/bootstrap');
    const wait = (ms) => p.waitForTimeout(ms);
    for (const d of ['/tmp/ui086_drive', '/tmp/ui086_pull', '/tmp/ui086_B', '/tmp/ui086_lock']) { fs.rmSync(d, { recursive: true, force: true }); fs.mkdirSync(d, { recursive: true }); }
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);



    await step('Rules: numbered items with a switch and what they check; open for the details', async () => {
      await p.evaluate(() => wsr.showTab('rules')); await wait(500);
      const first = p.locator('#pane-rules .rule-card').first();
      if (await first.getAttribute('open') !== null) throw new Error('open to start with');
      if (!/^1\./.test(await first.locator('.rule-num').innerText())) throw new Error('not numbered');
      if (!(await first.locator('.rule-desc').innerText()).trim()) throw new Error('no description');
      await first.locator('.switch').click(); await wait(300);
      if (await first.getAttribute('open') !== null) throw new Error('the switch opened it');
      if (await first.locator('.rule-on').isChecked()) throw new Error('not switched off');
      await p.locator('#pane-rules .rule-card').first().locator('summary').click(); await wait(300);
      if (!(await p.locator('#pane-rules .rule-card').first().locator('select.rule-table').isVisible())) throw new Error('details not shown');
      await p.click('#btn-rules-add'); await wait(400);
      if (await p.locator('#pane-rules .rule-card').last().getAttribute('open') === null) throw new Error('a new rule is closed');
      await p.click('#pane-rules button:has-text("Revert")').catch(() => {});
      await p.evaluate(() => { wsr.rulesDraft = null; wsr.renderRules(); });
    });


    await step('Templates: one name (the file’s), saved as the template’s name', async () => {
      await api('/api/survey/end', {}); await wait(1500); await api('/api/survey/close', {}); await wait(1500);
      await p.evaluate(() => wsr.showTab('templates')); await wait(600);
      await p.click('#tpl-save-new'); await wait(500);
      await p.fill('#tpl-name', 'ship-2027'); await p.fill('#tpl-id-version', '1.0'); await p.fill('#tpl-by', 'T'); await p.fill('#tpl-notes', 'x');
      await p.click('.modal button:has-text("Save the template")'); await wait(1500);
      const st = (await api('/api/templates')).status;
      if (st.identity.name !== 'ship-2027' || st.identity.version !== '1.0') throw new Error(JSON.stringify(st.identity));
      await api('/api/survey/start', { name: 'Two', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org' } }); await wait(2500);
    });

    await step('Backups to a drive: settings, Back up now, the file in the folder', async () => {
      await p.evaluate(() => wsr.showTab('backups')); await wait(800);
      await p.locator('#bk-drive-on').check(); await wait(500);
      await p.locator('#bk-drive .bk-folder-path').fill('/tmp/ui086_drive'); await p.locator('#bk-drive .bk-folder-path').dispatchEvent('change'); await wait(700);
      await p.click('#bk-drive-now'); await wait(2500);
      const files = fs.readdirSync('/tmp/ui086_drive');
      if (!files.some((f) => /^Two_\d{8}-\d{6}\.spyhop-survey\.zip$/.test(f))) throw new Error(files.join(','));
      if (!/Last backup/.test(await p.locator('#bk-drive-status').innerText())) throw new Error(await p.locator('#bk-drive-status').innerText());
      await p.locator('#bk-drive .bk-folder-path').fill('/tmp/ui086_none'); await p.locator('#bk-drive .bk-folder-path').dispatchEvent('change'); await wait(700);
      await p.click('#bk-drive-now'); await wait(1500);
      if (!/no folder/i.test(await p.locator('#bk-drive-status').innerText())) throw new Error('no error shown');
      await api('/api/backups/settings', { drive: { on: false, folder: '/tmp/ui086_drive' } });
    });

    // a second Spyhop pulls backups from this one
    await api('/api/settings', { updates: { sharing_enabled: true } }); await wait(2000);
    const B = spawn('python3', ['-m', 'spyhop', '--data-dir', '/tmp/ui086_B', '--port', '8771', '--no-browser'],
      { cwd: path.join(__dirname, '..', '..'), env: { ...process.env, SPYHOP_LOCK_DIR: '/tmp/ui086_lock' }, stdio: 'ignore' });
    await wait(5000);
    const pb = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    pb.setDefaultTimeout(8000);
    await step('A second Spyhop: Connect, approved on the laptop for backups, Pull a backup now', async () => {
      await pb.goto('http://127.0.0.1:8771/'); await pb.waitForTimeout(3000);
      await pb.evaluate(() => wsr.showTab('backups')); await pb.waitForTimeout(800);
      await pb.fill('#bk-pull-address', '127.0.0.1:8766'); await pb.fill('#bk-pull-name', 'Bridge laptop');
      await pb.click('#bk-pull-connect'); await pb.waitForTimeout(1500);
      if (!/Waiting/.test(await pb.locator('#bk-pull-state').innerText())) throw new Error(await pb.locator('#bk-pull-state').innerText());
      // the laptop's prompt: a computer asks to pull backups
      await p.locator('.modal:has-text("asks to pull backups") button:has-text("Approve")').click({ timeout: 6000 }); await wait(1200);
      await pb.click('#bk-pull-check'); await pb.waitForTimeout(1200);
      if (!/Connected/.test(await pb.locator('#bk-pull-state').innerText())) throw new Error(await pb.locator('#bk-pull-state').innerText());
      await pb.locator('#bk-pull .bk-folder-path').fill('/tmp/ui086_pull'); await pb.locator('#bk-pull .bk-folder-path').dispatchEvent('change'); await pb.waitForTimeout(700);
      await pb.click('#bk-pull-now'); await pb.waitForTimeout(3000);
      const files = fs.readdirSync('/tmp/ui086_pull/Two');
      if (!files.some((f) => /^Two_.*\.spyhop-survey\.zip$/.test(f))) throw new Error(files.join(','));
      await p.evaluate(() => wsr.backupsUI.load()); await wait(800);
      const row = p.locator('#bk-devices tr', { hasText: 'Bridge laptop' });
      if (!(await row.locator('.bk-device-allow').isChecked()) || /—/.test(await row.locator('td').nth(2).innerText())) throw new Error(await row.innerText());
      await pb.screenshot({ path: '/tmp/ui086_pull.png' });
    });
    B.kill();

    await step('A trusted browser: Settings → Backups says it isn’t allowed, then downloads a backup once allowed', async () => {
      const v = await (await b.newContext({ viewport: { width: 1200, height: 900 }, acceptDownloads: true })).newPage();
      v.setDefaultTimeout(8000);
      await v.goto('http://127.0.0.1:8766/'); await v.waitForTimeout(2500);
      await v.evaluate(() => fetch('/viewer/request', { method: 'POST', body: JSON.stringify({ name: 'Bridge tablet' }) }));
      const pend = (await api('/api/sharing')).sharing.pending.find((x) => x.name === 'Bridge tablet');
      await p.keyboard.press('Escape').catch(() => {});
      await api('/api/sharing/device', { action: 'approve', id: pend.id, access: 'view', name: 'Bridge tablet' });
      await v.reload(); await v.waitForTimeout(2500);
      await v.evaluate(() => wsr.showTab('backups')); await v.waitForTimeout(600);
      if (!/isn’t allowed/.test(await v.locator('#pane-backups').innerText())) throw new Error(await v.locator('#pane-backups').innerText());
      const id = (await api('/api/sharing')).sharing.devices.find((x) => x.name === 'Bridge tablet').id;
      await api('/api/sharing/device', { action: 'set', id, backup: true });
      await v.waitForTimeout(3000);
      await v.evaluate(() => wsr.showTab('backups')); await v.waitForTimeout(600);
      const [dl] = await Promise.all([v.waitForEvent('download'), v.click('#bk-browser-download')]);
      if (!/^Two_.*\.spyhop-survey\.zip$/.test(dl.suggestedFilename())) throw new Error(dl.suggestedFilename());
      await v.screenshot({ path: '/tmp/ui086_browser.png' });
    });

    if (errs.length) { console.log('console errors:', errs.slice(0, 5)); T.fails++; }
    try { execSync('pkill -f "[s]pyhop --data-dir /tmp/ui086_B"'); } catch {}
    } },
  { name: 'A phone: why a tap does nothing, the connection banner, errors in the laptop’s log', server: '',
    fn: async ({ b, T }) => {
    const fs = require('fs');
    const { devices } = require('playwright');
    const L = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    L.setDefaultTimeout(8000);
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 6).join(' / ')); } };
    const api = (pth, body) => L.evaluate(([pth, body]) => fetch(pth, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [pth, body]);
    const logText = () => { try { return fs.readFileSync('/tmp/wsrdata/logs/spyhop.log', 'utf8'); } catch { return ''; } };
    await L.goto('http://127.0.0.1:8765/'); await L.waitForTimeout(2000);
    await api('/api/settings', { updates: { sharing_enabled: true, viewer_port: 8766 } }); await L.waitForTimeout(1500);
    const V = await (await b.newContext({ ...devices['iPhone 13'] })).newPage();
    V.setDefaultTimeout(8000);
    await V.goto('http://127.0.0.1:8766/'); await V.waitForTimeout(2500);

    await step('editing a cell on a view-only phone says why, and the laptop’s log hears of it', async () => {
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await V.waitForTimeout(800);
      await V.evaluate(() => wsr.showTab('sightings')); await V.waitForTimeout(300);
      const cell = V.locator('#pane-sightings tbody tr:first-child td[data-key=Count]');
      await cell.tap(); await V.waitForTimeout(250); await cell.tap(); await V.waitForTimeout(250); await cell.dblclick(); await V.waitForTimeout(400);
      const t = await V.locator('.toast').last().textContent();
      if (!/View only: tap “View only”/.test(t)) throw new Error(t);
      await V.waitForTimeout(11000);          // the page sends its reports every 10 s
      if (!/spyhop\.viewer.*blocked on this device \(view\): edit sightings/.test(logText())) throw new Error('not in the log');
    });

    await step('the Lost connection banner is at the bottom and lets taps through to View only', async () => {
      await V.evaluate(() => import('/static/js/viewer.js').then((m) => m.connectionBanner(wsr, true)));
      await V.waitForTimeout(200);
      const bb = await V.locator('#conn-banner').boundingBox(), vh = V.viewportSize().height;
      if (bb.y + bb.height < vh - 2) throw new Error(`banner at y=${bb.y}`);
      if (await V.locator('#conn-banner').evaluate((e) => getComputedStyle(e).pointerEvents) !== 'none') throw new Error('banner takes taps');
      await V.locator('#sf-viewer').tap(); await V.waitForTimeout(500);
      if (!/Enter data from this device\?/.test(await V.locator('.modal').textContent())) throw new Error('no dialog');
      await V.locator('.modal-buttons button').first().click(); await V.waitForTimeout(300);
      await V.evaluate(() => { wsr.S.config.lastToast = 0; });
      await V.evaluate(() => import('/static/js/util.js').then((m) => { m.VIEW.lastToast = 0; m.viewOnlyToast('test'); }));
      if (!/Not connected to the laptop/.test(await V.locator('.toast').last().textContent())) throw new Error('not-connected message');
      await V.evaluate(() => import('/static/js/viewer.js').then((m) => m.connectionBanner(wsr, false)));
    });

    await step('an Events phone: a tap on a locked control says its access doesn’t include it', async () => {
      await V.evaluate(() => fetch('/viewer/request', { method: 'POST', body: JSON.stringify({ name: 'Deck phone' }) }));
      await L.waitForTimeout(800);
      const pend = (await api('/api/bootstrap')).sharing.pending[0];
      await L.keyboard.press('Escape').catch(() => {});
      await api('/api/sharing/device', { action: 'approve', id: pend.id, access: 'events', name: 'Deck phone' });
      await V.waitForTimeout(3500); await V.goto('http://127.0.0.1:8766/'); await V.waitForTimeout(2500);
      if (await V.locator('#pane-sightings .toolbar button.primary').isVisible()) throw new Error('Sightings Add row shown');
      let btn = null;
      for (const tab of ['survey', 'marks', 'settings', 'overlays']) {
        await V.evaluate((t) => wsr.showTab(t), tab); await V.waitForTimeout(500);
        const c = V.locator(`#pane-${tab} .view-locked:visible`);
        if (await c.count()) { btn = c.first(); break; }
      }
      if (!btn) throw new Error('nothing locked found');
      const box = await btn.boundingBox();
      await V.evaluate(() => import('/static/js/util.js').then((m) => { m.VIEW.lastToast = 0; }));
      await V.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2); await V.waitForTimeout(400);
      const t = await V.locator('.toast').last().textContent();
      if (!/Events access, which doesn’t include this/.test(t)) throw new Error(t);
    });

    await step('a page error on the phone goes to the laptop’s log, with the device', async () => {
      await V.evaluate(() => setTimeout(() => { throw new Error('phone test error 106'); }, 0));
      await V.waitForTimeout(11500);
      if (!/spyhop\.viewer.*\(Safari on iPhone.*phone test error 106/.test(logText())) throw new Error(logText().split('\n').filter((l) => /viewer/.test(l)).slice(-3).join(' | '));
    });

    await step('Entry → Follow on the Events phone (0.115): its buttons add Follow rows; Position… needs Full access', async () => {
      await api('/api/survey/end', {}); await api('/api/survey/close', {}); await L.waitForTimeout(800);
      const cfg = (await L.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()))).config;
      const r1 = await api('/api/config/tables', { tables: [...cfg.tables, cfg.table_presets.follows] });
      if (!r1.ok) throw new Error('tables ' + JSON.stringify(r1));
      await api('/api/settings', { updates: { entry_follow: true } });
      await api('/api/survey/start', { name: 'PF', meta: { platform_type: 'Shipboard', platform_name: 'V' } }); await L.waitForTimeout(1500);
      await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale' } }); await L.waitForTimeout(1500);
      await V.goto('http://127.0.0.1:8766/'); await V.waitForTimeout(3000);
      await V.evaluate(() => wsr.showTab('entry-follow')); await V.waitForTimeout(800);
      if (await V.inputValue('#follow-sig') !== '1') throw new Error('sighting ' + await V.inputValue('#follow-sig'));
      await V.tap('.follow-btn[data-event="First blow"]'); await V.waitForTimeout(1500);
      const rows = (await L.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()))).tables.follows.rows;
      if (rows.length !== 1 || rows[0].FEvent !== 'First blow' || rows[0].SigNo !== '1') throw new Error(JSON.stringify(rows));
      if (!(await V.locator('#follow-position').isDisabled()) || !/Full access/.test(await V.getAttribute('#follow-position', 'title'))) throw new Error('Position… open to an Events phone');
      await V.screenshot({ path: '/tmp/ui_follow_phone.png' });
    });
  } },
]);
