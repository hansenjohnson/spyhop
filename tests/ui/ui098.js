// 0.98.0: new defaults (Seascape and the Links panel kept by this computer, survey start and end off, the map doesn't
// move to a selected row, a GPS simulator listed); a custom table's standard columns with Hidden ticks (the position
// hidden by default); no lock note in Template → Resights; Export Data offers a copy where you choose (here the
// computer has no Save dialog, so the browser downloads it).
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui098_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const wait = (ms) => p.waitForTimeout(ms);
  const baseName = () => p.evaluate(() => Object.entries(wsr.map.bases).find(([, v]) => v === wsr.map.baseLayer)?.[0]);
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('defaults: Seascape, the Links panel on, survey start and end off, no move to a selected row, a GPS simulator listed', async () => {
    const d = await p.evaluate(() => wsr.S.config.display);
    if (await baseName() !== 'Seascape depths (feet)' || d.base_map !== 'Seascape depths (feet)') throw new Error(`base ${await baseName()} / ${d.base_map}`);
    if (!(await p.evaluate(() => wsr.links.panelOn)) || d.links_panel !== '1') throw new Error('links panel off');
    if (d.show_survey_ends !== '0' || await p.evaluate(() => wsr.map.map.hasLayer(wsr.map.layers.surveyLabels))) throw new Error('survey ends on');
    if (d.focus_selected !== '0') throw new Error('focus_selected ' + d.focus_selected);
    const srcs = (await api('/api/bootstrap')).config.settings.nmea_sources;
    const sim = srcs.find((x) => x.name === 'GPS simulator');
    if (!sim || sim.type !== 'sim' || sim.enabled) throw new Error(JSON.stringify(srcs));
  });

  await step('the base map and the Links panel are this computer’s choices (kept after a reload)', async () => {
    await p.evaluate(() => wsr.map.setBase(wsr.map.bases['Esri Ocean'])); await wait(800);     // as Settings → Basemap does
    await p.evaluate(() => wsr.links.togglePanel()); await wait(500);
    const d = (await api('/api/bootstrap')).config.display;
    if (d.base_map !== 'Esri Ocean' || d.links_panel !== '0') throw new Error(JSON.stringify([d.base_map, d.links_panel]));
    await p.reload(); await wait(2500);
    if (await baseName() !== 'Esri Ocean' || await p.evaluate(() => wsr.links.panelOn)) throw new Error('not kept');
    await p.evaluate(() => wsr.links.togglePanel()); await wait(300);
  });

  await step('Template → Tables: Events lists Time, PlatformLat, PlatformLon and Notes, the position Hidden; untick PlatformLat', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await wait(400);
    await p.click('#pane-tablesconfig .tbl-item:not(.builtin-tab) .tbl-name'); await wait(300);
    const rows = await p.locator('#tbl-columns tr.tbl-std-row').evaluateAll((rs) => rs.map((r) => `${r.dataset.key}:${r.querySelector('.tbl-std-hidden').checked}`));
    if (rows.join() !== 'DateTime:false,PlatformLat:true,PlatformLon:true,Notes:false') throw new Error(rows.join());
    if (await p.locator('.tbl-std-position_hidden').count()) throw new Error('the old tick is there');
    await p.uncheck('#tbl-columns tr.tbl-std-row[data-key=PlatformLat] .tbl-std-hidden');
    await p.click('#tables-save'); await wait(1500);
    const t = (await api('/api/bootstrap')).config.tables.find((x) => !x.builtin);
    if (JSON.stringify(t.standard.hidden) !== '["PlatformLon"]') throw new Error(JSON.stringify(t.standard));
  });

  await step('in a survey: the table shows PlatformLat, hides PlatformLon; Template → Resights has no lock note', async () => {
    if (!(await api('/api/survey/start', { name: 'S98', meta: { platform_type: 'Shipboard' } })).ok) throw new Error('start');
    await p.reload(); await wait(2500);
    const key = await p.evaluate(() => wsr.customTabs()[0]);
    await p.evaluate((k) => wsr.showTab(k), key); await wait(400);
    const heads = await p.locator(`#pane-${key} table.grid thead th[data-key]`).evaluateAll((ths) => ths.map((t) => t.dataset.key));
    if (!heads.includes('PlatformLat') || heads.includes('PlatformLon')) throw new Error(heads.join());
    await p.evaluate(() => wsr.showTab('tplresights')); await wait(400);
    if (!(await p.locator('#settings-link-resights').isDisabled())) throw new Error('not greyed');
    if (await p.locator('#pane-tplresights .tpl-lock').count()) throw new Error('a lock note');
  });

  await step('Export Data…: kept in the exports folder; a copy (downloaded here: no Save dialog on this computer)', async () => {
    await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await wait(500);
    await p.evaluate(() => wsr.showTab('survey')); await wait(400);
    await p.click('#survey-buttons button:has-text("Export Data")'); await wait(600);
    const dl = p.waitForEvent('download', { timeout: 20000 });
    await p.click('.modal-buttons button:has-text("Export")');
    const d = await dl;
    await wait(800);
    const body = await p.locator('.modal').textContent();
    if (!/exports folder/.test(body) || !/A copy is downloading now/.test(body)) throw new Error(body.slice(0, 300));
    if (!/S98/.test(d.suggestedFilename())) throw new Error(d.suggestedFilename());
    await p.click('.modal-buttons button:has-text("Done")');
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
