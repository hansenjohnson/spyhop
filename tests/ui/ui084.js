// 0.84.0: Settings one setting a line; Guess the distance unit on by default (below 5 → nm, above 5 → m) and its row
// no longer grey once ticked; the altitude unit says why it's fixed during a survey; Alt in Sightings and Effort (no
// Altitude column setting); Survey start and end in the layers menu, in step with Settings; no Instrument columns in
// Settings → Inputs; Template → Tables → Effort: Copy forward; Effort colors as color names; short cue names; Other not
// flagged by the Error check; an inserted sighting gets the vessel heading.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh   (no survey, the simulator on)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui084_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
  await p.click('.modal button:has-text("Not now"), .modal button:has-text("Close")').catch(() => {});

  await step('Settings → General: one setting a line, the boxes lined up; the unit guess on, 5 and 5, not grey', async () => {
    await p.evaluate(() => { wsr.showTab('settings'); if (wsr.paneLayout().max !== 'util') wsr.setPaneMax('util'); }); await p.waitForTimeout(800);
    const xs = await p.locator('section.settings-sec:has(h3:has-text("Bearings, distances")) label.row select').evaluateAll((a) => a.map((s) => Math.round(s.getBoundingClientRect().left)));
    if (xs.length < 4 || new Set(xs).size !== 1) throw new Error('not lined up: ' + xs.join(','));
    const ys = await p.locator('section.settings-sec:has(h3:has-text("Bearings, distances")) label.row').evaluateAll((a) => a.map((s) => Math.round(s.getBoundingClientRect().top)));
    if (new Set(ys).size !== ys.length) throw new Error('two on a line: ' + ys.join(','));
    const st = (await boot()).config.settings;
    if (st.unit_guess !== true || st.unit_guess_below !== 5 || st.unit_guess_above !== 5) throw new Error(JSON.stringify([st.unit_guess, st.unit_guess_below, st.unit_guess_above]));
    if (await p.locator('#unit-guess.off').count()) throw new Error('grey while on');
    await p.locator('#unit-guess-on').uncheck(); await p.waitForTimeout(400);
    if (!(await p.locator('#unit-guess.off').count())) throw new Error('not grey when off');
    await p.locator('#unit-guess-on').check(); await p.waitForTimeout(400);
    if (await p.locator('#unit-guess.off').count()) throw new Error('still grey once ticked');
    if ((await boot()).config.settings.unit_guess !== true) throw new Error('not saved');
    if (await p.locator('select', { has: p.locator('option:text-is("Automatic")') }).filter({ hasText: 'Always shown' }).count()) throw new Error('the Altitude column choice is still there');
    await p.locator('section.settings-sec:has(h3:has-text("Bearings, distances"))').screenshot({ path: '/tmp/ui084_bearings.png' });
  });

  await step('Settings → Inputs has no Instrument columns', async () => {
    await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(500);
    if (await p.locator('#inst-columns').count()) throw new Error('still there');
  });

  await step('Survey start and end: in the layers menu, in step with Settings → General', async () => {
    await p.evaluate(() => { wsr.setPaneMax('util'); }); await p.waitForTimeout(400);
    await p.evaluate(() => wsr.map.layerControl.expand()); await p.waitForTimeout(200);
    const lab = p.locator('.leaflet-control-layers-overlays label:has-text("Survey start and end")');
    if (await lab.locator('input').isChecked()) throw new Error('on by default (0.98: off)');
    await lab.locator('input').check(); await p.waitForTimeout(800);
    if ((await boot()).config.display.show_survey_ends !== '1') throw new Error('not saved from the menu (on)');
    await lab.locator('input').uncheck(); await p.waitForTimeout(800);
    if ((await boot()).config.display.show_survey_ends !== '0') throw new Error('not saved from the menu');
    await p.evaluate(() => wsr.map.layerControl.collapse());
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    if (await p.locator('#show-survey-ends').isChecked()) throw new Error('Settings not in step');
    await p.locator('#show-survey-ends').check(); await p.waitForTimeout(800);
    if (!(await p.evaluate(() => wsr.map.map.hasLayer(wsr.map.layers.surveyLabels)))) throw new Error('the layer is not back on');
  });

  await step('Template → Tables → Effort: Copy forward, saved where it differs from the default', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
    const heads = await p.locator('#tbl-builtin thead th').allInnerTexts();
    if (!heads.includes('Copy forward')) throw new Error(heads.join('|'));
    if (await p.locator('#tbl-builtin tr[data-key=DateTime] .b-copy').count()) throw new Error('Time can be copied');
    if (!(await p.locator('#tbl-builtin tr[data-key=Visibility] .b-copy').isChecked())) throw new Error('Vis not copied by default');
    if (await p.locator('#tbl-builtin tr[data-key=Altitude] .b-copy').isChecked()) throw new Error('Alt copied by default');
    await p.locator('#tbl-builtin tr[data-key=Visibility] .b-copy').uncheck(); await p.waitForTimeout(200);
    await p.click('#tables-save'); await p.waitForTimeout(1500);
    const eff = (await boot()).config.tables.find((t) => t.key === 'effort');
    const vis = eff.columns.find((c) => c.key === 'Visibility');
    if (vis.copy !== false) throw new Error(JSON.stringify(vis));
    await p.locator('#tbl-builtin tr[data-key=Visibility] .b-copy').check(); await p.waitForTimeout(200);
    await p.click('#tables-save'); await p.waitForTimeout(1500);
  });

  await step('Dropdowns: Effort colors are names (the color-name list works), cues are short', async () => {
    const c = (await boot()).config;
    const eff = Object.fromEntries(c.lists.effort.map((r) => [r.name, r.color]));
    if (eff.ON !== 'green' || eff.ERROR !== 'red') throw new Error(JSON.stringify(eff));
    const cues = c.lists.cues.map((r) => r.name).join('|');
    if (cues !== 'Blow|Body|Sub|Splash|Breach|Other') throw new Error(cues);
    await p.evaluate(() => { wsr.ddTab = 'effort'; wsr.showTab('dropdowns'); }); await p.waitForTimeout(500);
    if (!/green/.test(await p.locator('#pane-dropdowns .color-cell .color-select').nth(1).innerText())) throw new Error('not shown by name');   // 0.86: the chooser
  });

  await step('A survey: Alt in Sightings and Effort, the unit fixed with a note; Other not flagged; an inserted sighting has a heading', async () => {
    await api('/api/settings', { updates: { observer_altitude: '10' } });
    await api('/api/survey/start', { name: 'A84', meta: { platform_type: 'Shipboard', platform_name: 'V', organization: 'O', chief_scientist: 'C', chief_scientist_email: 'c@example.org' } });
    await p.waitForTimeout(3000);
    const keys = (tab) => p.evaluate((t) => wsr.grids[t].cols.map((c) => c.key), tab);
    if (!(await keys('sightings')).includes('Altitude')) throw new Error('no Alt in Sightings');
    if (!(await keys('effort')).includes('Altitude')) throw new Error('no Alt in Effort');
    const e = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } })).row;
    if (e.Altitude !== '10') throw new Error(JSON.stringify(e.Altitude));
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(500);      // 0.85: the unit is in Data collection
    if (!(await p.locator('#altitude-unit').isDisabled())) throw new Error('not locked');
    const s1 = (await api('/api/tab/sightings/add', { prefill: { Species: 'Other', Count: '1', Distance: '800' } })).row;
    if (s1.DistUnit !== 'm') throw new Error('unit not guessed: ' + s1.DistUnit);
    await p.waitForTimeout(1200);
    await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } });
    const ins = (await api('/api/tab/sightings/insert', { id: s1.RowID, method: 'previous', where: 'after' })).row;
    if (!ins || ins.VesHdg === '' || ins.VesHdg == null) throw new Error('no heading: ' + JSON.stringify(ins));
    const qc = await api('/api/qc', {});
    if ((qc.report || qc).issues.some((i) => /placeholder/.test(i.message))) throw new Error('Other flagged');
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
