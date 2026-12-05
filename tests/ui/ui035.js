// 0.35.0: Smooth vessel movement: the vessel icon, heading vector and range rings glide between fixes
// (drawing only), jump after a big jump or a gap, and the setting (this computer only) turns it off.
// Server: SIMFLAG= bash tests/ui/restart.sh fresh   (no GPS: the fixes are fed in by the test)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await (await b.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui035_fail${fails}.png` }).catch(() => {}); } };
  const fix = (lat, lon, hdg, sog = 10) => p.evaluate(([lat, lon, hdg, sog]) => wsr.map.updateVessel({ lat, lon, best_heading: hdg, sog }), [lat, lon, hdg, sog]);
  const drawn = () => p.evaluate(() => { const m = wsr.map, ll = m.vessel.getLatLng(), rot = m.vessel.getElement().querySelector('.vessel-rot').style.transform;
    const pr = m.predictor.getLatLngs();
    return { lat: ll.lat, lon: ll.lng, rot: rot ? +rot.match(/-?[\d.]+/)[0] : 0, pred0: pr[0] ? [pr[0].lat, pr[0].lng] : null,
      ring: m._rings ? [m._rings[0].circle.getLatLng().lat, m._rings[0].circle.getLatLng().lng] : null }; });
  const LAT = 41.9, LON = -70.3, D = 0.0009;           // 0.0009° of latitude ≈ 100 m

  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await p.evaluate(() => { wsr.map.setFollow(false, false); wsr.map.map.setView([41.9, -70.3], 15, { animate: false }); });

  await step('the setting: on by default, in Settings → General → Map display', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    const box = p.locator('#smooth-vessel');
    if (!await box.isVisible() || !await box.isChecked()) throw new Error('not shown or not on');
    if (await p.evaluate(() => wsr.S.config.settings.smooth_vessel) !== true) throw new Error('default');
  });

  await step('the vessel glides from one fix to the next, heading too', async () => {
    await fix(LAT, LON, 0); await p.waitForTimeout(1000);
    await fix(LAT + D, LON, 90); await p.waitForTimeout(350);
    const mid = await drawn();
    const f = (mid.lat - LAT) / D;
    if (!(f > 0.1 && f < 0.9)) throw new Error('not partway: ' + f.toFixed(2));
    if (!(mid.rot > 5 && mid.rot < 85)) throw new Error('heading not partway: ' + mid.rot);
    if (Math.abs(mid.pred0[0] - mid.lat) > 1e-9) throw new Error('heading vector not with the icon');
    await p.waitForTimeout(1200);
    const end = await drawn();
    if (Math.abs(end.lat - (LAT + D)) > 1e-9 || Math.abs(end.lon - LON) > 1e-9 || end.rot !== 90) throw new Error(JSON.stringify(end));
  });

  await step('heading turns the short way round (350° → 10° through north)', async () => {
    await fix(LAT + D, LON, 350); await p.waitForTimeout(1500);
    await fix(LAT + 2 * D, LON, 10); await p.waitForTimeout(450);
    const r = (await drawn()).rot;
    if (!(r > 340 || r < 20)) throw new Error('went the long way: ' + r);
    await p.waitForTimeout(1200);
    if ((await drawn()).rot !== 10) throw new Error('end ' + (await drawn()).rot);
  });

  await step('range rings move with the drawn vessel', async () => {
    await p.evaluate(() => wsr.map.layers.rings.addTo(wsr.map.map)); await p.waitForTimeout(300);
    await fix(LAT + 3 * D, LON, 0); await p.waitForTimeout(350);
    const d = await drawn();
    if (!d.ring || Math.abs(d.ring[0] - d.lat) > 1e-9 || !(d.lat < LAT + 3 * D - 1e-6)) throw new Error(JSON.stringify(d));
    await p.waitForTimeout(2500);
    if (Math.abs((await drawn()).ring[0] - (LAT + 3 * D)) > 1e-9) throw new Error('rings did not arrive');
    await p.evaluate(() => wsr.map.map.removeLayer(wsr.map.layers.rings));
  });

  await step('a big jump (another input, a GPS glitch) is drawn at once', async () => {
    await fix(LAT + 3 * D + 0.01, LON, 0); await p.waitForTimeout(60);       // ≈ 1.1 km
    if (Math.abs((await drawn()).lat - (LAT + 3 * D + 0.01)) > 1e-9) throw new Error('glided');
  });

  await step('after a gap of more than 5 s it jumps', async () => {
    await p.waitForTimeout(5300);
    await fix(LAT + 4 * D + 0.01, LON, 0); await p.waitForTimeout(60);
    if (Math.abs((await drawn()).lat - (LAT + 4 * D + 0.01)) > 1e-9) throw new Error('glided after a gap');
  });

  await step('switched off: back to hopping, and kept on this computer only', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(300);
    await p.locator('#smooth-vessel').uncheck(); await p.waitForTimeout(800);
    if (await p.evaluate(() => wsr.S.config.settings.smooth_vessel) !== false) throw new Error('not saved');
    await fix(LAT + 4 * D + 0.01, LON, 0); await p.waitForTimeout(1000);
    await fix(LAT + 5 * D + 0.01, LON, 45); await p.waitForTimeout(60);
    const d = await drawn();
    if (Math.abs(d.lat - (LAT + 5 * D + 0.01)) > 1e-9 || d.rot !== 45) throw new Error('still glides ' + JSON.stringify(d));
    await p.reload(); await p.waitForTimeout(2500);
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
    if (await p.locator('#smooth-vessel').isChecked()) throw new Error('not kept');
    await p.locator('#smooth-vessel').check(); await p.waitForTimeout(600);
  });

  if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
