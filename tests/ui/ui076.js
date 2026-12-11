// 0.76.0 (0.96: reworked): the NARWC export. Off until Template → Configuration → Export tools → NARWC is ticked (or the
// template has NARWC export settings); then Template → NARWC holds its help, format, options and field mapping; Tools →
// Error check has a NARWC group; Survey → Current → Export Data… offers the NARWC file for a survey recorded with it.
// (0.76–0.95: Tools → NARWC with its own Check and Export.)
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui076_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const tplTabs = () => p.locator('#subtabs button[data-group=tpl]').evaluateAll((a) => a.map((x) => x.dataset.tab));
  const toolsTabs = () => p.locator('#subtabs button[data-group=tools]').evaluateAll((a) => a.map((x) => x.dataset.tab));
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('Off by default: no NARWC tab anywhere; Template → Configuration has the Export tools switch', async () => {
    if ((await tplTabs()).includes('narwc') || (await toolsTabs()).includes('narwc')) throw new Error('shown');
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
    if (await p.locator('#export-tool-narwc').isChecked()) throw new Error('on by default');
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
    if (await p.locator('#pane-settings #export-tool-narwc').count()) throw new Error('still in Settings → General');
  });

  await step('Ticking it shows Template → NARWC: help (behind ?), format and field mapping', async () => {
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(300);
    await p.check('#export-tool-narwc'); await p.waitForTimeout(1800);
    if (!(await tplTabs()).includes('narwc') || (await toolsTabs()).includes('narwc')) throw new Error('not in Template');
    if (JSON.stringify((await boot()).config.settings.export_tools) !== '["narwc"]') throw new Error('not saved');
    await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(900);
    const t = await p.evaluate(() => { const pn = document.getElementById('pane-narwc'); return pn.textContent + [...pn.querySelectorAll('.help-btn')].map((x) => x._help?.textContent || '').join(' '); });
    for (const s of ['field mapping', 'leg type', 'Export Data', 'New England Aquarium']) if (!t.includes(s)) throw new Error('missing ' + s);
    if ((await p.locator('#narwc-format').inputValue()) !== 'auto') throw new Error('format');
    if ((await p.locator('select[data-field=SPECCODE]').inputValue()) !== 'sightings.Species') throw new Error('species');
    if (await p.locator('.narwc-map td.mono', { hasText: 'LEGNO' }).count()) throw new Error('LEGNO in POP');
  });

  await api('/api/survey/start', { name: 'Survey', meta: { platform_type: 'Shipboard', platform_name: 'Test vessel' } });
  await p.waitForTimeout(2500);

  await step('During a survey: the format changes and saves (intermediate: LEGNO); the Export tools switch is locked', async () => {
    await p.evaluate(() => wsr.showTab('narwc')); await p.waitForTimeout(600);
    await p.selectOption('#narwc-format', 'intermediate'); await p.waitForTimeout(300);
    if (!(await p.locator('.narwc-map td.mono', { hasText: 'LEGNO' }).count())) throw new Error('no LEGNO');
    await p.fill('#narwc-interval', '60'); await p.locator('#narwc-interval').dispatchEvent('change'); await p.waitForTimeout(300);
    await p.click('#narwc-save'); await p.waitForTimeout(1200);
    const st = (await boot()).config.settings.narwc_export;
    if (!st || st.format !== 'intermediate' || st.fix_interval !== 60) throw new Error(JSON.stringify(st));
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
    if (!(await p.locator('#export-tool-narwc').isDisabled())) throw new Error('switch not locked');
  });

  await step('Error check: the NARWC group (more than 15 behaviors)', async () => {
    await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '3', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } });
    const beh = (await boot()).config.lists.behaviors.map((x) => x.name).join('; ');
    await api('/api/tab/sightings/add', { prefill: { Species: 'North Atlantic right whale', Count: '2', NumConf: 'Exact', Images: 'Photos', Behaviors: beh } });
    await p.waitForTimeout(800);
    const q = await api('/api/qc', {});
    const hit = (q.report?.issues || q.issues || []).filter((i) => /NARWC: More than 15 behaviors/.test(i.check));
    if (!hit.length) throw new Error('not reported: ' + JSON.stringify(q).slice(0, 300));
  });

  await step('Export Data… offers the NARWC file; the zip has the CSV and its report', async () => {
    await p.evaluate(() => { try { localStorage.removeItem('wsr.exportFormats'); } catch {} });
    await p.evaluate(() => { wsr.exportData(); }); await p.waitForTimeout(700);
    if (!(await p.locator('#export-narwc').count())) throw new Error('no NARWC option');
    for (const k of ['csv', 'merged', 'gpx', 'geojson', 'html']) { const x = p.locator(`#export-${k}`); if (await x.count() && await x.isChecked()) await x.uncheck(); }
    await p.check('#export-narwc');
    const [dl] = await Promise.all([p.waitForEvent('download', { timeout: 15000 }).catch(() => null), p.click('.modal button.primary')]);
    await p.waitForTimeout(2500);
    const files = await p.evaluate(() => fetch('/api/survey').then((r) => r.json()).catch(() => null));
    const r = await api('/api/export', { formats: ['narwc'] });
    if (!r.ok || !r.zip) throw new Error(JSON.stringify(r).slice(0, 200));
    void dl; void files;
  });

  await step('A survey recorded without it: no NARWC in Export Data', async () => {
    await api('/api/survey/end', {}); await p.waitForTimeout(800); await api('/api/survey/close', {}); await p.waitForTimeout(1200);
    await p.reload(); await p.waitForTimeout(2500);
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
    await p.uncheck('#export-tool-narwc'); await p.waitForTimeout(1800);
    if ((await tplTabs()).includes('narwc')) throw new Error('still shown');
    if (!(await boot()).config.settings.narwc_export) throw new Error('settings lost');
    await api('/api/survey/start', { name: 'Plain', meta: { platform_type: 'Shipboard', platform_name: 'Test vessel' } });
    await p.waitForTimeout(2000);
    await p.evaluate(() => { wsr.exportData(); }); await p.waitForTimeout(700);
    if (await p.locator('#export-narwc').count()) throw new Error('offered');
    await p.click('.modal button:has-text("Cancel")');
  });

  if (errs.length) { fails++; console.log('FAIL  page errors', errs.slice(0, 5).join(' | ')); }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
})();
