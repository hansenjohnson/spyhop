// 0.81.0: Effort codes written in; no AphiaID in Species; (0.82: the altitude settings went back to Settings → General: ui082);
// Effort's Area (was Block) in Template → Tables; Settings → General stays where it was scrolled after a change; unticking
// Export tools → NARWC hides Tools → NARWC (even after using the NARWC template, which ticks it).
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui081_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const toolsTabs = () => p.locator('#subtabs button[data-group=tpl]').evaluateAll((a) => a.map((x) => x.dataset.tab));
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('Effort codes are typed in, the Status its own; Species has no AphiaID; Photos says Photos', async () => {
    await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(500);
    await p.click('#dd-tabs [data-list=effort]'); await p.waitForTimeout(300);
    if (await p.locator('#pane-dropdowns tbody select[data-col=code]').count()) throw new Error('code is still a menu');
    const code = p.locator('#pane-dropdowns tbody input[data-col=code]').nth(1);
    await code.fill('ON-1'); await p.click('#btn-dd-save'); await p.waitForTimeout(700);
    const eff = (await boot()).config.lists.effort;
    if (eff[1].code !== 'ON-1' || eff[1].status !== 'on') throw new Error(JSON.stringify(eff[1]));
    await p.click('#dd-tabs [data-list=species]'); await p.waitForTimeout(300);
    const h = (await p.locator('#pane-dropdowns thead th').allInnerTexts()).filter(Boolean);
    if (h.some((x) => /Aphia/i.test(x))) throw new Error(h.join('|'));
    const photos = (await boot()).config.lists.photos.map((r) => r.name).join('|');
    if (photos !== 'None|Photos|Video|Photos and video') throw new Error(photos);
  });

  await step('Effort has Area (exported as BLOCK) and Stratum in Template → Tables, no Block', async () => {
    const eff = (await boot()).config.table_builtins?.effort;
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
    const keys = await p.locator('#tbl-builtin tbody tr[data-key]').evaluateAll((r) => r.map((x) => x.dataset.key));
    if (!keys.includes('Area') || keys.includes('Block') || !keys.includes('Stratum')) throw new Error(keys.join('|') + JSON.stringify(eff || {}).slice(0, 50));
  });

  await step('Settings → General keeps its place when a setting changes', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    const pane = p.locator('#pane-settings');
    const sel = p.locator('#row-colors');
    await sel.scrollIntoViewIfNeeded(); await p.waitForTimeout(200);
    const before = await pane.evaluate((e) => e.scrollTop);
    if (before < 200) throw new Error('not scrolled down: ' + before);
    await sel.selectOption('alternate'); await p.waitForTimeout(1500);
    const after = await pane.evaluate((e) => e.scrollTop);
    if (Math.abs(after - before) > 5) throw new Error(`${before} → ${after}`);
    await p.locator('#settings-audio').scrollIntoViewIfNeeded(); await p.waitForTimeout(200);
    const b2 = await pane.evaluate((e) => e.scrollTop);
    await p.locator('#settings-audio').uncheck(); await p.waitForTimeout(3000);        // reloads: still in place
    const a2 = await p.locator('#pane-settings').evaluate((e) => e.scrollTop);
    if (Math.abs(a2 - b2) > 5) throw new Error(`after a reload ${b2} → ${a2}`);
    await p.locator('#settings-audio').check(); await p.waitForTimeout(3000);
  });

  await step('The NARWC template ticks Export tools → NARWC; unticking it (Template → Configuration) hides Template → NARWC (0.96)', async () => {
    fs.mkdirSync('/tmp/wsrdata/templates/saved', { recursive: true });
    fs.copyFileSync(require('path').join(__dirname, '..', 'data', 'narwc', 'narwc.spyhop-template.zip'), '/tmp/wsrdata/templates/saved/narwc.spyhop-template.zip');
    const chk = await api('/api/templates/check', { template: 'narwc.spyhop-template.zip' });
    await api('/api/templates/use', { token: chk.token });
    await p.reload(); await p.waitForTimeout(2500);
    if (!(await toolsTabs()).includes('narwc')) throw new Error('not shown after using the template');
    const eff = (await boot()).config.lists.effort.map((r) => r.code).join(',');
    if (!eff.startsWith('0,1,2')) throw new Error(eff);
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(500);
    const box = p.locator('#export-tool-narwc');
    if (!(await box.isChecked())) throw new Error('not ticked');
    await box.uncheck(); await p.waitForTimeout(3000);
    if ((await toolsTabs()).includes('narwc')) throw new Error('still shown');
    if (!(await boot()).config.settings.narwc_export) throw new Error('the template’s settings went');
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
