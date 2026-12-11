// 0.57.0: Templates locked during a survey; navigation to a waypoint / along a route (box, highlight, settings).
// Server: bash tests/ui/restart.sh fresh   (a survey is open; the simulator steams north at 10 kn)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui057_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const box = p.locator('#nav-box');
  const rowText = async (cls) => (await box.locator(`tr.${cls} td`).textContent()).trim();
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
  const v = await p.evaluate(() => [wsr.S.vessel.lat, wsr.S.vessel.lon]);
  const north = (nm) => [v[0] + nm / 60, v[1]];

  await step('Templates are greyed out during a survey: nothing can be used, saved or updated', async () => {
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1200);
    if (!(await p.locator('#tpl-locked').isVisible())) throw new Error('no banner');
    for (const id of ['#tpl-save-new', '#btn-tpl-check', '#tpl-url', '#btn-tpl-backup']) if (!(await p.locator(id).isDisabled())) throw new Error(id + ' enabled');
    if (await p.locator('#templates button:text-is("Refresh")').isDisabled()) throw new Error('Refresh disabled');
    const r = await api('/api/templates/save', { by: 'H', notes: 'x', name: 'During' });
    if (r.ok !== false && !r.error) throw new Error(JSON.stringify(r));
    if (!/locked while a survey is open/.test(r.error)) throw new Error(r.error);
  });

  await step('navigate to a waypoint from the Waypoints tab: the box, the arrival circle and the line to it', async () => {
    const wp = north(1.5);
    const row = (await api('/api/tab/marks/add', { prefill: { Name: 'Buoy 7', Lat: String(wp[0]), Lon: String(wp[1]) } })).row;
    await p.evaluate((id) => { wsr.showTab('marks'); wsr.grids.marks.select(id, 'Name'); }, row.RowID);
    await p.click('#btn-nav-mark'); await p.waitForTimeout(1500);
    if (!(await box.isVisible())) throw new Error('no box');
    if (!/To Buoy 7/.test(await box.locator('.nav-head').textContent())) throw new Error('head');
    if (!(await p.locator('path.nav-arrival').count()) || !(await p.locator('path.nav-target').count())) throw new Error('not drawn');
    await p.waitForTimeout(12000);                      // VMG from 10 s of positions
    const vmg = await rowText('nav-vmg'), ttg = await rowText('nav-ttg'), eta = await rowText('nav-eta'), d = await rowText('nav-dist');
    if (!/^(9\.\d|10\.\d) kn/.test(vmg)) throw new Error('vmg ' + vmg);
    if (!/min/.test(ttg) || !/\d\d:\d\d/.test(eta) || !/nm/.test(d)) throw new Error([ttg, eta, d].join(' | '));
    // the waypoint's popup offers it too
    const link = await p.evaluate(() => { const m = wsr.map.markerLayers.marks.getLayers()[0]; m.openPopup(); return !!document.querySelector('.leaflet-popup .nav-to-mark'); });
    await p.evaluate(() => wsr.map.map.closePopup());
    if (!link) throw new Error('no Navigate to in the popup');
  });

  await step('navigate along a route (Tools → Routes): asks first, starts at the waypoint ahead, highlighted, Next/Previous', async () => {
    await p.evaluate(([a, b, c]) => { const pl = wsr.planner; pl.state.mode = 'manual'; pl.state.name = 'Transit'; pl.state.manual.points = [a, b, c]; pl.save(); wsr.showTab('route'); pl.render(); },
      [north(-0.5), north(0.5), [north(0.5)[0], v[1] + 0.03]]);
    await p.click('#route-navigate'); await p.waitForTimeout(400);
    await p.click('.modal button:has-text("Yes")'); await p.waitForTimeout(1500);
    const head = await box.locator('.nav-head').textContent();
    if (!/Transit/.test(head) || !/2\/3/.test(head)) throw new Error(head);
    if (!(await p.locator('path.nav-route').count()) || !(await p.locator('path.nav-leg').count())) throw new Error('route not highlighted');
    if (!/nm ·/.test(await rowText('nav-rest'))) throw new Error('to the end');
    await box.locator('button:has-text("Next")').click(); await p.waitForTimeout(800);
    if (!/3\/3/.test(await box.locator('.nav-head').textContent())) throw new Error('next');
    await box.locator('button:has-text("Previous")').click(); await p.waitForTimeout(800);
    if (!/2\/3/.test(await box.locator('.nav-head').textContent())) throw new Error('previous');
  });

  await step('Settings → General → Navigation: arrival distance, a fixed speed, hiding the box', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    const r0 = await p.evaluate(() => wsr.nav.layer.getLayers().find((l) => l instanceof L.Circle).getRadius());
    await p.fill('#nav-arrival', '0.3'); await p.locator('#nav-arrival').dispatchEvent('change'); await p.waitForTimeout(1500);
    const r1 = await p.evaluate(() => wsr.nav.layer.getLayers().find((l) => l instanceof L.Circle).getRadius());
    if (Math.abs(r0 - 185.2) > 1 || Math.abs(r1 - 555.6) > 1) throw new Error(`${r0} ${r1}`);
    await p.selectOption('#nav-eta-mode', 'fixed'); await p.waitForTimeout(1200);
    await p.fill('#nav-speed', '5'); await p.locator('#nav-speed').dispatchEvent('change'); await p.waitForTimeout(2000);
    if (!/at 5\.0 kn/.test(await rowText('nav-ttg'))) throw new Error(await rowText('nav-ttg'));
    await p.selectOption('#nav-eta-mode', 'measured');
    await p.locator('#nav-settings label:has-text("Show the navigation box") input').uncheck(); await p.waitForTimeout(1500);
    if (await box.isVisible()) throw new Error('box still shown');
    await p.locator('#nav-settings label:has-text("Show the navigation box") input').check(); await p.waitForTimeout(1500);
    if (!(await box.isVisible())) throw new Error('box not back');
    const st = (await api('/api/bootstrap')).config.settings;
    if (st.nav_arrival_nm !== 0.3 || st.nav_eta_speed_kn !== 5) throw new Error(JSON.stringify([st.nav_arrival_nm, st.nav_eta_speed_kn]));
  });

  await p.evaluate(() => { window._toasts = []; new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => window._toasts.push(n.textContent)))).observe(document.getElementById('toasts'), { childList: true }); });
  await step('reaching a waypoint goes on to the next, with a message; the last one stops navigating', async () => {
    await p.evaluate(([a, b]) => { wsr.nav.alongRoute('Short', [{ name: 'Near', ll: a }, { name: 'Far', ll: b }], 0); }, [north(0.05), north(3)]);   // not awaited: it waits for the Yes
    await p.click('.modal button:has-text("Yes")'); await p.waitForTimeout(3000);
    if (!/2\/2/.test(await box.locator('.nav-head').textContent())) throw new Error('not advanced');
    if (!(await p.evaluate(() => (window._toasts || []).some((t) => /Reached (Near|waypoint 1)/.test(t))))) throw new Error('no message: ' + await p.evaluate(() => (window._toasts || []).join(' | ')));
    await p.evaluate((a) => { wsr.nav.toWaypoint('Here', a[0], a[1]); }, north(0.01));
    await p.click('.modal button:has-text("Yes")'); await p.waitForTimeout(3000);
    if (await box.isVisible()) throw new Error('still navigating');
    if (!(await p.evaluate(() => (window._toasts || []).some((t) => /Arrived at Here/.test(t))))) throw new Error('no arrival message');
    if ((await api('/api/bootstrap')).config.settings.nav_active) throw new Error('setting');
  });

  await step('right-click: Navigate here; ✕ stops; navigation survives a reload', async () => {
    await p.mouse.click(400, 250, { button: 'right' }); await p.waitForTimeout(300);
    await p.click('.ctx-item:has-text("Navigate here")'); await p.waitForTimeout(1500);
    { const h = await box.locator('.nav-head').textContent().catch(() => 'no box'); if (!/Map point/i.test(h)) throw new Error('not started: ' + h); }
    await p.reload(); await p.waitForTimeout(3500);
    if (!(await box.isVisible())) throw new Error('lost on reload');
    await box.locator('.nav-stop').click(); await p.waitForTimeout(1200);
    if (await box.isVisible() || await p.locator('path.nav-target').count()) throw new Error('not stopped');
  });

  await step('after the survey ends, the templates can be used again', async () => {
    await api('/api/survey/end', {}); await p.waitForTimeout(1200);
    await api("/api/survey/close", {}); await p.waitForTimeout(1200);
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1000);
    if (await p.locator('#tpl-locked').count()) throw new Error('still locked');
    if (await p.locator('#tpl-save-new').isDisabled()) throw new Error('disabled');
  });

  if (errs.length) { fails++; console.log('ERRORS', errs.slice(0, 5)); }
  console.log(fails ? `${fails} FAILED` : 'all ok');
  await b.close();
})();
