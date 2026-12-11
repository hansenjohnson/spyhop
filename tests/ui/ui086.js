// 0.86.0: Settings → Backups (to a drive; pulled by a second Spyhop; downloaded by a trusted browser); the Entry tab off
// by default (Settings → Audio), its tab called Audio; the color chooser (one swatch, names with swatches); Group typed in;
// a template's name is its file's; the Photos table (was Imagery); rules as numbered items that open.
// Server: SIMFLAG=--sim bash tests/ui/restart.sh fresh   (a survey is open; a second Spyhop is started on port 8771 by this script)
const { chromium } = require('playwright');
const fs = require('fs');
const { spawn, execSync } = require('child_process');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[0134]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui086_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body, port = 8765) => p.evaluate(([path, body, port]) => fetch(`http://127.0.0.1:${port}${path}`, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body, port]);
  const boot = () => api('/api/bootstrap');
  const wait = (ms) => p.waitForTimeout(ms);
  for (const d of ['/tmp/ui086_drive', '/tmp/ui086_pull', '/tmp/ui086_B', '/tmp/ui086_lock']) { fs.rmSync(d, { recursive: true, force: true }); fs.mkdirSync(d, { recursive: true }); }
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('The Entry tab is off by default; Settings → Audio shows it, as Entry → Audio', async () => {
    if (await p.locator('#util-tabs button[data-group=entry], #util-tabs button:has-text("Entry")').count()) throw new Error('Entry shown');
    await p.evaluate(() => wsr.showTab('voicesettings')); await wait(600);
    await p.locator('#voice-entry-tab').check(); await wait(3500);
    if ((await boot()).config.settings.entry_tab !== true) throw new Error('not saved');
    await p.evaluate(() => wsr.showTab('voice')); await wait(600);
    if (!(await p.locator('#subtabs button[data-tab=voice]:has-text("Audio")').count())) throw new Error('not called Audio');
    if (!/Audio/.test(await p.locator('#voice-entry h3').innerText())) throw new Error('heading');
    await api('/api/settings', { updates: { entry_tab: false } }); await wait(3000);
  });

  await step('Dropdowns: one swatch per color; Group is typed in (no list)', async () => {
    await p.evaluate(() => { wsr.ddTab = 'effort'; wsr.showTab('dropdowns'); }); await wait(600);
    const cell = p.locator('#pane-dropdowns tbody tr').first().locator('td.color-cell');
    if (await cell.locator('.swatch').count() !== 1 || await cell.locator('input[type=color], input[type=text]').count()) throw new Error('two swatches');
    await p.evaluate(() => { wsr.ddTab = 'species'; wsr.renderDropdowns(); }); await wait(500);
    const g = p.locator('#pane-dropdowns tbody input[data-col=group]').first();
    if (await g.getAttribute('list')) throw new Error('group has a list');
  });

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

  await step('Template → Tables offers Photos (was Imagery); Templates: one name (the file’s), saved as the template’s name', async () => {
    await p.evaluate(() => wsr.showTab('templates')); await wait(800);
    await api('/api/survey/end', {}); await wait(1500); await api('/api/survey/close', {}); await wait(1500);   // 0.92: the template is locked while it's open
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(500);        // Template → Tables: Photos (was Imagery)
    const opts = await p.locator('#tables-preset option').allTextContents();
    if (!opts.includes('Photos') || opts.includes('Imagery')) throw new Error(opts.join('|'));
    await p.evaluate(() => wsr.showTab('templates')); await wait(600);
    await p.click('#tpl-save-new'); await wait(500);
    if (await p.locator('#tpl-id-name').count()) throw new Error('two names');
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

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  try { execSync('pkill -f "[s]pyhop --data-dir /tmp/ui086_B"'); } catch {}
  await b.close();
  process.exit(fails ? 1 : 0);
})();
