// 0.74.0: Internet use (Settings → General): Full / Low data / No data, with ? help; the status pill; the map's
// layers menu (cached only, radar and AIS locked, paused and back); notes on the blocked controls; Low data asks
// first; no update check at start-up.
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui074_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const mode = async (m) => { await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(300); await p.check(`#net-${m}`); await p.waitForTimeout(800); };
  const menuLabel = (re) => p.locator('.leaflet-control-layers label').filter({ hasText: re });
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('Settings → General: Internet use, Full by default, three choices each with ?; no status pill', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
    if (!(await p.isChecked('#net-full'))) throw new Error('not Full');
    if (await p.locator('#net-section .net-opt .help-btn').count() !== 3) throw new Error('help buttons');
    if (!(await p.locator('#net-section > p .help-btn').count())) throw new Error('metered help');
    if (await p.isVisible('#sf-net')) throw new Error('pill in Full');
    if ((await boot()).config.settings.internet_use !== 'full') throw new Error('setting');
  });

  await step('About: Check for updates, and no check at start-up', async () => {
    await p.evaluate(() => wsr.showTab('about')); await p.waitForTimeout(400);
    const t = await p.locator('#updates-section').innerText();
    if (/when Spyhop starts/i.test(t) || !(await p.isEnabled('#btn-check-update'))) throw new Error(t.slice(0, 200));
  });

  await step('radar on in Full; Low data pauses it, locks radar and AIS, marks online maps “cached only”', async () => {
    await p.evaluate(() => wsr.online.setOn('us', true)); await p.waitForTimeout(300);
    await mode('low');
    if ((await p.locator('#sf-net').innerText()).trim() !== 'Low data') throw new Error('pill');
    if (await p.evaluate(() => wsr.online.isOn('us'))) throw new Error('radar still on');
    await p.evaluate(() => wsr.map.layerControl.expand()); await p.waitForTimeout(200);
    const radar = menuLabel(/radar, US/i).first();
    if (!(await radar.locator('input').isDisabled())) throw new Error('radar not locked (paused)');   // left unticked while locked (0.74)
    if (!(await menuLabel(/AIS vessels/).first().locator('input').isDisabled())) throw new Error('AIS');
    await p.evaluate(() => wsr.map.layerControl.collapse());
    await p.evaluate(() => wsr.showTab('basemap')); await p.waitForTimeout(400);       // the basemaps are in Settings → Basemap
    if (!(await p.locator('#pane-basemap .net-tag', { hasText: 'cached only' }).count())) throw new Error('no “cached only”');
    await p.evaluate(() => wsr.showTab('overlays')); await p.waitForTimeout(400);
    if (!(await p.locator('#online-overlays .net-note').count()) || !(await p.locator('#online-overlays .net-hint').count())) throw new Error('overlays notes');
  });

  await step('Low data asks before a download (speech-to-text engine)', async () => {
    await p.evaluate(() => wsr.showTab('voicesettings')); await p.waitForTimeout(500);
    const btn = p.locator('#stt-install');
    if (!(await btn.count())) return;                        // installed already in this environment
    await btn.click(); await p.waitForTimeout(300);
    if (!/Low data mode/.test(await p.locator('.modal').innerText())) throw new Error('no question');
    await p.click('.modal-buttons button:has-text("Cancel")');
  });

  await step('No data: pill, notes on updates, map areas, web templates; the server refuses too', async () => {
    await mode('none');
    const pill = p.locator('#sf-net');
    if ((await pill.innerText()).trim() !== 'No data' || !(await pill.evaluate((x) => x.classList.contains('net-none')))) throw new Error('pill');
    await p.evaluate(() => wsr.showTab('about')); await p.waitForTimeout(400);
    if (await p.isEnabled('#btn-check-update') || !(await p.locator('#updates-section .net-note').count())) throw new Error('updates');
    await p.evaluate(() => wsr.showTab('basemap')); await p.waitForTimeout(500);
    if ((await p.locator('#btn-dl').count()) && (await p.isEnabled('#btn-dl') || !(await p.locator('#pane-basemap .net-note').count()))) throw new Error('area download');
    await p.evaluate(() => wsr.showTab('tplonline')); await p.waitForTimeout(400);      // 0.96: Template → Online
    if (!(await p.locator('#pane-tplonline .net-note').count())) throw new Error('templates');
    const r = await api('/api/update/check', {});
    if (r.ok !== false && !/No data/.test(JSON.stringify(r))) throw new Error(JSON.stringify(r));
  });

  await step('the pill opens the setting; Full brings radar back', async () => {
    await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(200);
    await p.click('#sf-net'); await p.waitForTimeout(600);
    if (!(await p.locator('#pane-settings').isVisible()) || !(await p.isChecked('#net-none'))) throw new Error('not the setting');
    await p.check('#net-full'); await p.waitForTimeout(800);
    if (!(await p.evaluate(() => wsr.online.isOn('us')))) throw new Error('radar not back');
    if (await p.isVisible('#sf-net')) throw new Error('pill in Full');
    await p.evaluate(() => wsr.online.setOn('us', false));
  });

  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
