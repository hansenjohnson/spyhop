// 0.82.0: the altitude settings back in Settings → General → Altitude and reticles (0.85: the unit in Template → Data collection, fixed during a survey; the
// default observer altitude changeable); New sightings' Alt from the GPS altitude (the simulator's GGA: 5 m), marked.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh   (no survey, the simulator on)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui082_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
  await p.click('.modal button:has-text("Not now"), .modal button:has-text("Close")').catch(() => {});

  await step('Settings → General → Altitude and reticles has the unit, the default and New sightings’ Alt; Data collection has neither', async () => {
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(400);
    if (await p.locator('#pane-datacollection #observer-altitude').count()) throw new Error('still in Data collection');
    await p.locator('#pane-datacollection #altitude-unit').selectOption('m'); await p.waitForTimeout(1200);      // 0.85: the unit is here
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    const sec = p.locator('section.settings-sec:has(h3:has-text("Altitude and reticles"))');
    for (const id of ['#observer-altitude', '#altitude-source']) if (!(await sec.locator(id).count())) throw new Error('no ' + id);
    await p.locator('#observer-altitude').fill('300'); await p.locator('#observer-altitude').dispatchEvent('change'); await p.waitForTimeout(800);
    const st = (await boot()).config.settings;
    if (st.altitude_unit !== 'm' || st.observer_altitude !== '300') throw new Error(JSON.stringify([st.altitude_unit, st.observer_altitude]));
    if (!/Default observer altitude \(m\)/.test(await sec.innerText())) throw new Error('unit not in the label');
    await sec.screenshot({ path: '/tmp/ui082_section.png' });
  });

  await step('During a survey: the unit is fixed, the default can change; GPS altitude fills Alt (marked), else the default', async () => {
    const r0 = await api('/api/survey/start', { name: 'Air', meta: { platform_type: 'Aerial' } }); await p.waitForTimeout(3000);
    if (r0.ok === false) throw new Error(JSON.stringify(r0));
    await p.reload(); await p.waitForTimeout(3000);
    await p.evaluate(() => wsr.showTab('datacollection')); await p.waitForTimeout(500);
    if (!(await p.locator('#altitude-unit').isDisabled())) throw new Error('unit not fixed');
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    if (await p.locator('#observer-altitude').isDisabled()) throw new Error('default fixed');
    await p.locator('#observer-altitude').fill('250'); await p.locator('#observer-altitude').dispatchEvent('change'); await p.waitForTimeout(800);
    if ((await boot()).config.settings.observer_altitude !== '250') throw new Error('not changed during the survey');
    let r = (await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale' } })).row;
    if (r.Altitude !== '250') throw new Error('default: ' + r.Altitude);
    await p.locator('#altitude-source').selectOption('gps'); await p.waitForTimeout(800);
    r = (await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale' } })).row;
    if (r.Altitude !== '5' || !/i=Altitude/.test(r.Voice)) throw new Error('gps: ' + JSON.stringify([r.Altitude, r.Voice]));
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(800);
    const td = p.locator(`#pane-sightings tr[data-id="${r.RowID}"] td.if-i`);
    if (!(await td.count())) throw new Error('not marked in the grid');
    if (!/GPS altitude/.test(await td.first().getAttribute('title'))) throw new Error(await td.first().getAttribute('title'));
    await p.screenshot({ path: '/tmp/ui082_grid.png' });
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
