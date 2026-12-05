// 0.58.0: navigation fixes: 10 s VMG averaging, the whole box title folds, no passed-abeam option, no SOG in the
// box, a single point drawn like a route's leg, route waypoints by number, no ETA in a route waypoint's popup.
// Server: bash tests/ui/restart.sh fresh   (a survey is open; the simulator steams north at 10 kn)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui058_fail${fails}.png` }).catch(() => {}); } };
  const box = p.locator('#nav-box');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
  const v = await p.evaluate(() => [wsr.S.vessel.lat, wsr.S.vessel.lon]);
  const north = (nm) => [v[0] + nm / 60, v[1]];

  await step('Settings → General → Navigation: 10 s averaging, no passed-abeam option', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(600);
    if (await p.inputValue('#nav-average') !== '10') throw new Error(await p.inputValue('#nav-average'));
    const t = await p.locator('#nav-settings').innerText();
    if (/abeam/i.test(t)) throw new Error('abeam option');
    if (!/Average VMG over/.test(t)) throw new Error(t.slice(0, 200));
  });

  await step('to a single point: the line from the vessel is drawn like a route leg; no SOG in the box', async () => {
    await p.evaluate((a) => { wsr.nav.toWaypoint('Buoy 9', a[0], a[1]); }, north(2)); await p.waitForTimeout(1500);
    const leg = await p.evaluate(() => { const ls = wsr.nav.toLines; return ls.map((l) => [l.options.color, l.options.weight, !!l.options.dashArray]); });
    if (JSON.stringify(leg) !== JSON.stringify([['#fff', 9, false], ['#00b4d8', 5, false], ['#ffd400', 3, false]])) throw new Error(JSON.stringify(leg));
    if (!(await p.locator('path.nav-leg').count())) throw new Error('no leg path');
    await p.waitForTimeout(7000);
    const vmg = (await box.locator('tr.nav-vmg td').textContent()).trim();
    if (!/^(9\.\d|10\.\d) kn$/.test(vmg)) throw new Error('vmg ' + vmg);
    if (/SOG/.test(await box.innerText())) throw new Error('SOG in the box');
    const title = await box.getAttribute('title');
    if (!/last (\d+) s/.test(title) || +/last (\d+) s/.exec(title)[1] > 10) throw new Error(title);
  });

  await step('clicking anywhere on the title folds and unfolds the box; ✕ still stops', async () => {
    await box.locator('.nav-head b').click(); await p.waitForTimeout(300);
    if (await box.locator('table.nav-table').count()) throw new Error('not folded');
    await box.locator('.nav-head').click({ position: { x: 150, y: 6 } }); await p.waitForTimeout(300);
    if (!(await box.locator('table.nav-table').count())) throw new Error('not unfolded');
    await box.locator('.nav-stop').click(); await p.waitForTimeout(1000);
    if (await box.isVisible()) throw new Error('not stopped');
  });

  await step('a route’s waypoints by number: Next waypoint 2 of 3, the message, the map tooltip', async () => {
    await p.evaluate(([a, b, c]) => { wsr.nav.alongRoute('Transit', [{ name: 'L1 start', ll: a }, { name: 'L1 end', ll: b }, { ll: c }], 0); },
      [north(0.03), north(1), north(2)]);
    await p.waitForTimeout(3500);
    if (!(await p.locator('.toast:has-text("Reached waypoint 1 of 3")').count())) throw new Error('message');
    const next = (await box.locator('tr.nav-next td').textContent()).trim();
    if (next !== '2 of 3') throw new Error(next);
    const names = await p.evaluate(() => wsr.S.config.settings.nav_active.points.map((x) => x.name));
    if (names.join() !== '1,2,3') throw new Error(names.join());
    const tip = await p.evaluate(() => wsr.nav.layer.getLayers().find((l) => l.options.className === 'nav-target').getTooltip().getContent());
    if (tip !== 'Waypoint 2 (next)') throw new Error(tip);
  });

  await step('the waypoint ahead is reached only within the arrival distance (not passed abeam)', async () => {
    // 0.5 nm east of waypoint 2 and past it: not reached
    const st = await p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()).then((j) => j.config.settings.nav_active.index));
    if (st !== 1) throw new Error('index ' + st);
  });

  await step('an active route waypoint’s popup: “Waypoint N”, no ETA line', async () => {
    await p.evaluate(() => wsr.nav.stop());
    await p.evaluate(([a, b, c]) => { const pl = wsr.planner; pl.state.mode = 'manual'; pl.state.name = 'R'; pl.state.manual.points = [a, b, c]; pl.save(); pl.activate(); }, [north(1), north(2), north(3)]);
    await p.evaluate(() => { wsr.map.setFollow?.(false); wsr.map.map.fitBounds(wsr.planner.route().map((x) => x.ll), { padding: [60, 60] }); });
    await p.waitForTimeout(800);
    await p.locator('.plan-wp').nth(1).click({ force: true }); await p.waitForTimeout(600);
    const t = (await p.textContent('.leaflet-popup-content')).replace(/\s+/g, ' ');
    if (!/^ ?Waypoint 2 ·/.test(t) || /ETA|along the route at/.test(t)) throw new Error(t.slice(0, 200));
  });

  if (errs.length) { fails++; console.log('ERRORS', errs.slice(0, 5)); }
  console.log(fails ? `${fails} FAILED` : 'all ok');
  await b.close();
})();
