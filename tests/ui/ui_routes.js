// Routes (rebuilt 0.83, replacing plan.js and route.js): Tools → Routes. A manual route picked on the map (start,
// then Add points), drawn grey and dotted; Activate: its waypoints on the map with a popup (from the vessel, View the
// route); a systematic design; Export GPX keeps the design, Close route and Import GPX bring it back; a plain GPX from a
// plotter loads as a manual route.
// Server: bash tests/ui/restart.sh fresh   (a survey is open)
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_routes_fail${fails}.png` }).catch(() => {}); } };
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  const box = await p.locator('#map').boundingBox();
  const wps = () => p.locator('.plan-wp').count();
  const discard = () => p.click('.modal button:has-text("Discard changes")').catch(() => {});

  await step('a manual route picked on the map: start, then two points; drawn grey and dotted', async () => {
    await p.evaluate(() => wsr.showTab('route')); await p.waitForTimeout(500);
    if (await p.locator('#pane-route button:has-text("New route")').count() && !(await p.locator('#route-pick-start').count())) {
      await p.click('#pane-route button:has-text("New route")'); await p.waitForTimeout(500);
    }
    await p.click('#route-pick-start'); await p.waitForTimeout(200);
    await p.mouse.click(box.x + 300, box.y + 250); await p.waitForTimeout(400);
    await p.click('#pane-route button:has-text("Add points on the map")'); await p.waitForTimeout(200);
    for (const [x, y] of [[600, 250], [650, 120]]) { await p.mouse.click(box.x + x, box.y + y); await p.waitForTimeout(300); }
    await p.click('#pane-route button:has-text("Stop adding points")').catch(() => {});
    if (await wps() !== 3) throw new Error('waypoints ' + await wps());
    const look = await p.evaluate(() => [...document.querySelectorAll('.leaflet-overlay-pane path')].map((x) => [x.getAttribute('stroke'), x.getAttribute('stroke-dasharray')]).filter(([c]) => c === '#6b6b6b'));
    if (!look.length || look[0][1] !== '1 6') throw new Error('style ' + JSON.stringify(look));
  });

  await step('Activate: a waypoint’s popup gives its distance from the vessel and View the route', async () => {
    await p.click('#pane-route button:has-text("Activate route")'); await p.waitForTimeout(500);
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
    await p.locator('.plan-wp').nth(1).click(); await p.waitForTimeout(400);
    const pop = await p.textContent('.leaflet-popup-content');
    if (!pop.includes('Waypoint 2') || !pop.includes('from the vessel') || !pop.includes('Position')) throw new Error(pop);
    await p.click('.leaflet-popup-content a:has-text("View the route")'); await p.waitForTimeout(400);
    if (await p.evaluate(() => window.wsr.tab) !== 'route') throw new Error('not on Routes');
  });

  await step('a systematic design; Export GPX keeps it; Close route, Import GPX brings it back', async () => {
    await p.click('#pane-route button:has-text("Deactivate")'); await p.waitForTimeout(300);
    await p.click('#pane-route input[value=systematic]'); await p.waitForTimeout(300);
    const la = p.locator('#pane-route input[placeholder=latitude]'), lo = p.locator('#pane-route input[placeholder=longitude]');
    await la.fill('41 50.0 N'); await lo.fill('70 25.0 W'); await lo.dispatchEvent('change'); await p.waitForTimeout(400);
    const [dl] = await Promise.all([p.waitForEvent('download'), p.click('#pane-route button:has-text("Export GPX")')]);
    const gpx = '/tmp/ui_routes_export.gpx'; fs.copyFileSync(await dl.path(), gpx);
    if (!fs.readFileSync(gpx, 'utf8').includes('<spyhop:route>')) throw new Error('no design in the GPX');
    const before = await p.locator('#plan-tables table').first().locator('tbody tr').count();
    await p.click('#pane-route button.route-close:has-text("Close route")'); await p.waitForTimeout(300);
    await p.click('.modal button:has-text("Close")').catch(() => {}); await p.waitForTimeout(400);
    const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#pane-route button:has-text("Import GPX")')]);
    await fc.setFiles(gpx); await p.waitForTimeout(800); await discard(); await p.waitForTimeout(400);
    const mode = await p.evaluate(() => wsr.planner.state.mode);
    const after = await p.locator('#plan-tables table').first().locator('tbody tr').count();
    if (mode !== 'systematic' || after !== before) throw new Error(`${mode} ${before} → ${after}`);
  });

  await step('a plain GPX from a plotter loads as a manual route', async () => {
    fs.writeFileSync('/tmp/ui_routes_plain.gpx', '<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><rte><name>Plotter route</name>'
      + '<rtept lat="41.8" lon="-70.4"/><rtept lat="41.85" lon="-70.3"/><rtept lat="41.9" lon="-70.35"/></rte></gpx>');
    const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#pane-route button:has-text("Import GPX")')]);
    await fc.setFiles('/tmp/ui_routes_plain.gpx'); await p.waitForTimeout(600); await discard(); await p.waitForTimeout(600);
    const st = await p.evaluate(() => [wsr.planner.state.mode, wsr.planner.state.manual.points.length, wsr.planner.state.name]);
    if (st.join() !== 'manual,3,Plotter route') throw new Error(st.join());
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
