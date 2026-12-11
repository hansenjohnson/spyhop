// 0.85.0: the altitude unit in Template → Configuration (locked during a survey); Template → Current in three parts:
// on this computer, the official templates (here a stand-in for the spyhop-templates repository's index.json, served
// by this script) and a template from the web; saving a changed template raises its version (editable).
// Server: SPYHOP_OFFICIAL_TEMPLATES=http://127.0.0.1:8798/index.json NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const http = require('http');
(async () => {
  // the stand-in repository: index.json and the NARWC POP template's zip
  const zip = fs.readFileSync(path.join(__dirname, '..', 'data', 'narwc', 'narwc.spyhop-template.zip'));
  const index = { format: 1, templates: [
    { name: 'narwc', version: '3.1', description: 'NARWC formats.', min_spyhop: '0.96.0', file: 'zips/narwc.spyhop-template.zip' },
    { name: 'future', version: '1.0', description: 'Needs a newer Spyhop.', min_spyhop: '9.0.0', file: 'zips/future.spyhop-template.zip' }] };
  const srv = http.createServer((req, res) => {
    if (req.url === '/index.json') { res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(index)); return; }
    if (req.url === '/zips/narwc.spyhop-template.zip') { res.writeHead(200, { 'Content-Type': 'application/zip' }); res.end(zip); return; }
    res.writeHead(404); res.end();
  }).listen(8798);

  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui085_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
  await p.click('.modal button:has-text("Not now"), .modal button:has-text("Close")').catch(() => {});

  await step('Template → Configuration has the altitude unit; Settings → General shows it with a link', async () => {
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
    await p.locator('#pane-datacollection #altitude-unit').selectOption('m'); await p.waitForTimeout(1000);
    if ((await boot()).config.settings.altitude_unit !== 'm') throw new Error('not saved');
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    if (await p.locator('#pane-settings #altitude-unit').count()) throw new Error('still a box in Settings');
    if (!/meters/.test(await p.locator('#altitude-unit-note').innerText())) throw new Error(await p.locator('#altitude-unit-note').innerText());
    await p.click('#link-altitude-unit'); await p.waitForTimeout(400);
    if (!(await p.locator('#pane-datacollection #altitude-unit').isVisible())) throw new Error('the link went nowhere');
  });

  await step('Template → Online: the official list, with Check (the result in Current); a newer-Spyhop template can’t be checked (0.96)', async () => {
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1500);
    const cur = await p.locator('#pane-templates h4').allInnerTexts();
    if (cur[0] !== 'Templates on this computer' || cur.some((h) => /Official|from the web/.test(h))) throw new Error(cur.join('|'));
    await p.evaluate(() => wsr.showTab('tplonline')); await p.waitForTimeout(2000);
    const heads = await p.locator('#pane-tplonline h4').allInnerTexts();
    if (heads.join('|') !== 'Official templates|A template from the web') throw new Error(heads.join('|'));
    const rows = p.locator('#tpl-official tr[data-official]');
    if (await rows.count() !== 2) throw new Error('rows: ' + await rows.count());
    if (await p.locator('#tpl-official tr[data-official=future] .tpl-official-check').count()) throw new Error('future can be checked');
    await p.locator('#tpl-official tr[data-official=narwc] .tpl-official-check').click(); await p.waitForTimeout(2500);
    if (!(await p.locator('#pane-templates.active #tpl-result').count())) throw new Error('no result in Current');
    await p.click('#btn-tpl-use'); await p.waitForTimeout(400);
    await p.click('.modal button:has-text("Use it")'); await p.waitForTimeout(2500);
    const st = (await boot()).config;
    if (!st.settings.narwc_export) throw new Error('not used');
    await p.evaluate(() => wsr.showTab('tplonline')); await p.waitForTimeout(800);
    const state = await p.locator('#tpl-official tr[data-official=narwc] td').nth(2).innerText();
    if (!/narwc 3\.1/.test(state) || !/in use/.test(state)) throw new Error(state);
    await p.locator('#tpl-official').screenshot({ path: '/tmp/ui085_official.png' });
  });

  await step('Saving a changed template raises its version, which can be edited', async () => {
    await api('/api/settings', { updates: { all_species: true } });      // 0.95: a template setting (the altitude is this computer's)
    await p.evaluate(() => { wsr.loadTemplates(); wsr.showTab('templates'); }); await p.waitForTimeout(800);
    await p.click('#tpl-save-new'); await p.waitForTimeout(800);
    const v = await p.locator('#tpl-id-version').inputValue();
    if (v !== '3.2') throw new Error('version ' + v);
    if (!/went up from 3\.1/.test(await p.locator('#tpl-version-hint').innerText())) throw new Error('no hint');
    await p.fill('#tpl-id-version', '3.0');
    await p.fill('#tpl-name', 'mine'); await p.fill('#tpl-by', 'Tester'); await p.fill('#tpl-notes', 'altitude');
    await p.click('.modal button:has-text("Save the template")'); await p.waitForTimeout(1500);
    const r = await api('/api/templates');
    const t = r.templates.find((x) => x.name.startsWith('mine'));
    if (!t || t.info.identity.version !== '3.0') throw new Error(JSON.stringify(t?.info?.identity));
  });

  await step('With No data, the official list says it needs the internet', async () => {
    await api('/api/settings', { updates: { internet_use: 'none' } }); await p.waitForTimeout(800);
    await p.evaluate(() => { wsr.tpl.official = null; wsr.renderTemplates(); }); await p.waitForTimeout(500);
    if (await p.locator('#tpl-official').count()) throw new Error('list shown offline');
    await api('/api/settings', { updates: { internet_use: 'full' } });
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close(); srv.close();
  process.exit(fails ? 1 : 0);
})();
