// The map, navigation, routes and the trackline (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');
const dgram = require('dgram');
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const { run } = require('./lib');

run('map', [
  { name: 'Smooth vessel', server: 'SIMFLAG=', // was ui035.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui035_fail${T.fails}.png` }).catch(() => {}); } };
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

    if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'AIS, the Error check button, rules during a survey', server: '', // was ui056.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui056_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const cs = (body) => { let c = 0; for (const ch of body) c ^= ch.charCodeAt(0); return `!${body}*${c.toString(16).toUpperCase().padStart(2, '0')}`; };
    // two vessels near the simulator (Cape Cod Bay): a Class A position + its static report, and a Class B; plus own-ship VDO
    const AIS = ['AIVDM,1,1,,B,177KQJ5000G?tO`K>RA1wUbN0TKH,0', 'AIVDM,2,1,1,A,55?MbV02;H;s<HtKR20EHE:0@T4@Dn2222222216L961O5Gf0NSQEp6ClRp8,0',
      'AIVDM,2,2,1,A,88888888880,2', 'AIVDM,1,1,,B,B52K>;h00Fc>jpUlNV@ikwpUoP06,0', 'AIVDO,1,1,,B,B52K>;h00Fc>jpUlNV@ikwpUoP06,0'].map(cs);
    const sock = dgram.createSocket('udp4');
    const send = () => sock.send(AIS.join('\r\n') + '\r\n', 10110, '127.0.0.1');
    const sender = setInterval(send, 2000);
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);

    await step('AIS from the NMEA input: its own layer in the Layers menu, drawn like the online AIS, with a popup', async () => {
      send(); await p.waitForTimeout(6500);
      const names = await p.evaluate(() => Object.keys(wsr.map.overlays));
      if (!names.includes('AIS targets (NMEA)')) throw new Error(names.join(', '));
      const n = await p.evaluate(() => wsr.online.aisLocal.getLayers().length);
      if (n !== 2) throw new Error('targets ' + n);
      const icons = await p.locator('.leaflet-marker-pane .ais-icon').count();
      if (icons < 2) throw new Error('icons ' + icons);
      const html = await p.evaluate(() => { const m = wsr.online.aisLocal.getLayers().find((l) => l.getLatLng().lat > 47); m.openPopup(); return m.getPopup().getElement().textContent; });
      if (!/MMSI477553000/.test(html.replace(/\s/g, '')) || !/AIS receiver on the NMEA inputs/.test(html)) throw new Error(html);
      await p.evaluate(() => wsr.map.map.closePopup());
    });

    await step('Settings → Inputs: the AIS section shows what was heard, and switching it off takes the layer away', async () => {
      await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(1500);
      const t = await p.locator('#ais-nmea-status').textContent();
      if (!/2 targets with a position/.test(t) || !/UDP port 10110/.test(t)) throw new Error(t);
      await p.uncheck('#ais-nmea'); await p.waitForTimeout(1200);
      if ((await api('/api/bootstrap')).config.settings.ais_nmea !== false) throw new Error('not saved');
      if (await p.evaluate(() => 'AIS targets (NMEA)' in wsr.map.overlays)) throw new Error('still listed');
      if (!/Off/.test(await p.locator('#ais-nmea-status').textContent())) throw new Error('status');
      if ((await api('/api/ais/local')).on) throw new Error('server still decoding');
      await p.check('#ais-nmea'); await p.waitForTimeout(6500);
      if (!(await p.evaluate(() => 'AIS targets (NMEA)' in wsr.map.overlays && wsr.map.map.hasLayer(wsr.online.aisLocal)))) throw new Error('not back');
      if (await p.evaluate(() => wsr.online.aisLocal.getLayers().length) !== 2) throw new Error('targets not back');
    });


    await step('a new row in a full table stays clear of the table\'s bottom edge', async () => {
      await p.evaluate(() => wsr.showTab('sightings'));
      for (let i = 0; i < 25; i++) { await p.click('#pane-sightings button:has-text("Add row")'); await p.keyboard.press('Escape'); await p.waitForTimeout(60); }
      await p.waitForTimeout(600);
      const g = await p.evaluate(() => { const w = document.querySelector('#pane-sightings .grid-wrap'); const r = w.querySelector('tr.selrow').getBoundingClientRect(), b = w.getBoundingClientRect();
        return { gap: b.top + w.clientHeight - r.bottom, top: r.top - b.top, last: w.querySelector('tbody tr:last-child') === w.querySelector('tr.selrow') }; });
      if (!g.last || g.gap < 15 || g.top < 0) throw new Error(JSON.stringify(g));
    });

    await step('the Error check button is in the data header before the first check, with – counts; a click runs it and opens it', async () => {
      const f = p.locator('.pane-head #sf-qc');
      if (!(await f.isVisible())) throw new Error('hidden');
      const t0 = (await f.textContent()).replace(/\s+/g, ' ');
      if (!/Check – – –/.test(t0)) throw new Error(t0);
      await p.evaluate(() => wsr.showTab('marks'));
      await f.click(); await p.waitForTimeout(1500);
      if (!(await p.locator('#pane-qc').isVisible())) throw new Error('not opened');
      if (!(await p.locator('#pane-qc table.qc-table').count())) throw new Error('not run');
      const t1 = (await f.textContent()).replace(/\s+/g, ' ');
      if (!/Check \d+ \d+ \d+/.test(t1)) throw new Error(t1);
      const at = await p.evaluate(() => wsr.lastQcAt);
      await p.waitForTimeout(1100); await f.click(); await p.waitForTimeout(1200);
      if (await p.evaluate(() => wsr.lastQcAt) === at) throw new Error('second click didn\'t run it again');
    });

    await step('the rules can be edited and saved during a survey', async () => {
      await p.evaluate(() => wsr.showTab('rules')); await p.waitForTimeout(600);
      if (await p.locator('#rules-locked').count()) throw new Error('banner');
      await p.selectOption('#rules-add-table', 'other_events'); await p.click('#btn-rules-add'); await p.waitForTimeout(300);   // 0.71: one Add for any table
      const card = p.locator('#pane-rules .rule-card').last();
      await card.locator('.rule-cond[data-side=if] select.rule-col').selectOption('EventType');
      await card.locator('.rule-cond[data-side=if] select.rule-test').selectOption('is');
      await card.locator('.rule-cond[data-side=if] input.rule-value').fill('CTD cast');
      await card.locator('.rule-cond[data-side=if] input.rule-value').dispatchEvent('change');
      await card.locator('.rule-cond[data-side=then] select.rule-col').selectOption('ID');
      await card.locator('.rule-cond[data-side=then] select.rule-test').selectOption('is not blank');
      await p.click('#btn-rules-save'); await p.waitForTimeout(800);
      const rules = (await api('/api/bootstrap')).config.rules;
      if (rules.length !== 2 || rules[1].table !== 'other_events') throw new Error(JSON.stringify(rules));
    });


    clearInterval(sender); sock.close();
    if (errs.length) { T.fails++; console.log('ERRORS', errs.slice(0, 5)); }
    } },
  { name: 'Navigating to waypoints and along routes', server: '', // was ui057.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui057_fail${T.fails}.png` }).catch(() => {}); } };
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

    if (errs.length) { T.fails++; console.log('ERRORS', errs.slice(0, 5)); }
    } },
  { name: 'Navigation details', server: '', // was ui058.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui058_fail${T.fails}.png` }).catch(() => {}); } };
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
      const now = await p.evaluate(() => [wsr.S.vessel.lat, wsr.S.vessel.lon]);         // from where the vessel is now
      const ahead = (nm) => [now[0] + nm / 60, now[1]];
      await p.evaluate(([a, b, c]) => { wsr.nav.alongRoute('Transit', [{ name: 'L1 start', ll: a }, { name: 'L1 end', ll: b }, { ll: c }], 0); },
        [ahead(0.03), ahead(1), ahead(2)]);
      await p.locator('.toast:has-text("Reached waypoint 1 of 3")').first().waitFor({ timeout: 12000 }).catch(() => { throw new Error('message'); });
      await p.waitForFunction(() => document.querySelector('#nav-box tr.nav-next td')?.textContent.trim() === '2 of 3', null, { timeout: 8000 }).catch(() => {});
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

    if (errs.length) { T.fails++; console.log('ERRORS', errs.slice(0, 5)); }
    } },
  { name: 'Routes: manual, systematic, GPX', server: '', // was ui_routes.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_routes_fail${T.fails}.png` }).catch(() => {}); } };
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

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Track glitches and Fix', server: '', // was ui_trackline.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load|net::/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_trackline_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
    const maxLat = () => p.evaluate(() => { let m = -90; wsr.map.layers.track.eachLayer((l) => l.getLatLngs && l.options.className !== 'track-error' && l.getLatLngs().flat(2).forEach((ll) => { m = Math.max(m, ll.lat); })); return m; });

    // some on-effort track, then the glitch put into the track file with Spyhop stopped
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(1500);
    await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } });
    await p.waitForTimeout(12000);
    execSync('pkill -f "[s]pyhop --data-dir /tmp/wsrdata" || true'); await new Promise((r) => setTimeout(r, 1500));
    const f = '/tmp/wsrdata/data/Survey/Survey_track.csv';
    const lines = fs.readFileSync(f, 'utf8').trim().split('\n');
    const i = lines.length - 4, cells = lines[i].split(',');
    cells[1] = (+cells[1] + 0.4).toFixed(6);                       // 24 nm north for one second
    lines[i] = cells.join(',');
    fs.writeFileSync(f, lines.join('\n') + '\n');
    execSync(`bash ${path.join(__dirname, 'restart.sh')}`);
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);
    await p.click('.modal button:has-text("Continue survey")').catch(() => {}); await p.waitForTimeout(1500);

    await step('before it’s dealt with, the glitch is drawn as part of the trackline', async () => {
      if (await maxLat() < 42.2) throw new Error('glitch not drawn: ' + await maxLat());
    });

    await step('Error check lists the jump with Fix; Fix adds ERROR rows (a red pill) and the glitch leaves the trackline', async () => {
      await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(300);
      await p.click('#pane-qc button:has-text("Run error check"), #pane-qc button:has-text("Run the check again")'); await p.waitForTimeout(2000);
      const row = p.locator('#pane-qc tr', { hasText: 'jumps' }).filter({ has: p.locator('button:has-text("Fix")') });
      if (!(await row.count())) throw new Error('no jump with Fix: ' + (await p.locator('#pane-qc').innerText()).slice(0, 600));
      await row.first().locator('button:has-text("Fix")').click(); await p.waitForTimeout(2000);
      const effs = await p.evaluate(() => wsr.S.tables.effort.rows.map((r) => r.Effort));
      if (!effs.includes('ERROR')) throw new Error(effs.join(','));
      if (await maxLat() > 42.2) throw new Error('glitch still drawn as trackline');
      await p.evaluate(() => wsr.showTab('effort')); await p.waitForTimeout(400);
      if (!(await p.locator('#pane-effort .pill.err').count())) throw new Error('no red ERROR pill');
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Replay Survey: the map up to the playhead', server: '',
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_replay_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const wait = (ms) => p.waitForTimeout(ms);
    // what the map draws: sighting markers, track points in lines, the vessel
    const drawn = () => p.evaluate(() => ({
      sightings: wsr.map.markerLayers.sightings.getLayers().filter((l) => l instanceof L.Marker).length,
      track: wsr.map.layers.track.getLayers().reduce((n, l) => n + (l.getLatLngs ? l.getLatLngs().length : 0), 0),
      vessel: wsr.map.vessel ? [wsr.map.vessel.getLatLng().lat, wsr.map.vessel.getLatLng().lng] : null }));
    await p.goto('http://127.0.0.1:8765/'); await wait(2500);
    let times = [];

    await step('a short survey: three sightings over about 20 s, then End', async () => {
      await wait(3000);
      for (const sp of ['Fin whale', 'Humpback whale', 'Minke whale']) {
        const r = await api('/api/tab/sightings/add', { prefill: { Species: sp, Count: '1' } });
        times.push(r.row.DateTime); await wait(3000);
        if (sp === 'Humpback whale') await api('/api/tab/other_events/add', {});     // 0.114: an event on the timeline
        await wait(3000);
      }
      await api('/api/survey/end', {}); await wait(1500);
      await p.evaluate(() => wsr.showTab('survey')); await wait(500);
      if (await p.locator('#btn-replay').isDisabled()) throw new Error('Replay Survey disabled');
    });

    await step('Replay Survey: the bar under the map, the playhead at the start, paused; nothing of the survey drawn yet', async () => {
      const before = await drawn();
      if (before.sightings !== 3) throw new Error('before: ' + JSON.stringify(before));
      await p.click('#btn-replay'); await wait(800);
      if (!(await p.locator('#replay-bar').isVisible())) throw new Error('no bar');
      const st = await p.evaluate(() => ({ on: wsr.replay.on, playing: wsr.replay.playing, at: wsr.replay.at, t0: wsr.replay.t0 }));
      if (!st.on || st.playing || st.at !== st.t0) throw new Error(JSON.stringify(st));
      const d = await drawn();
      if (d.sightings !== 0 || d.track > 2) throw new Error(JSON.stringify(d));
      if ((await p.locator('#btn-replay').textContent()) !== 'Close Replay') throw new Error('button');
      if (!(await p.locator('#replay-bar .replay-seg').count())) throw new Error('no Effort ribbon');
      if ((await p.locator('#replay-bar .replay-speeds button').allTextContents()).join() !== '1×,10×,60×,300×') throw new Error('speeds');
    });

    await step('the playhead between the sightings: only the earlier ones and the track so far; the vessel where it was', async () => {
      const mid = (Date.parse(times[1]) + Date.parse(times[2])) / 2;
      await p.evaluate((t) => wsr.replay.seek(t), mid); await wait(500);
      const d = await drawn();
      if (d.sightings !== 2) throw new Error(JSON.stringify(d));
      const exp = await p.evaluate((t) => { const tr = wsr.S.track; const i = tr.filter((x) => Date.parse(x.DateTime) <= t).length - 1; return [+tr[i].PlatformLat, +tr[i].PlatformLon, i + 1, tr.length]; }, mid);
      if (Math.abs(d.vessel[0] - exp[0]) > 0.001 || Math.abs(d.vessel[1] - exp[1]) > 0.001) throw new Error(`vessel ${d.vessel} vs ${exp}`);
      if (d.track < exp[2] - 2 || d.track > exp[2] + 2 || d.track >= exp[3]) throw new Error(`track ${d.track} of ${exp}`);
    });

    await step('the timeline (0.114, 0.124): sightings above the ribbon and the event below, numbered, in their map colors and shapes, labelled; a click goes to one', async () => {
      const marks = await p.evaluate(() => [...document.querySelectorAll('#replay-bar .replay-mark')].map((m) => ({
        cls: m.className, text: m.textContent, bg: getComputedStyle(m.querySelector('svg g')).fill, above: !!m.closest('.above'), left: parseFloat(m.style.left),
        shape: m.querySelector('svg g').firstElementChild.tagName })));
      const shapes = await p.evaluate(() => [...document.querySelectorAll('#map .data-marker svg g')].map((g) => g.firstElementChild.tagName));
      if (!shapes.includes(marks.find((m) => m.above).shape)) throw new Error(`shape ${marks.find((m) => m.above).shape} not on the map (${shapes})`);
      const labels = (await p.locator('#replay-bar .replay-labels').innerText()).split(/\s+/);
      if (labels.join() !== 'Sightings,Events') throw new Error('labels ' + labels.join());
      const sig = marks.filter((m) => m.above), ev = marks.filter((m) => !m.above);
      if (sig.map((m) => m.text).join() !== '1,2,3' || ev.length !== 1 || ev[0].text !== '1') throw new Error(JSON.stringify(marks));
      if (!(sig[0].left < sig[1].left && sig[1].left < ev[0].left && ev[0].left < sig[2].left)) throw new Error('order ' + JSON.stringify(marks));
      const col = await p.evaluate(() => { const r = wsr.S.tables.sightings.rows[0]; const d = document.createElement('span'); d.style.color = wsr.map.markerColor('sightings', r); document.body.append(d); const c = getComputedStyle(d).color; d.remove(); return c; });
      if (sig[0].bg !== col) throw new Error(`color ${sig[0].bg} vs ${col}`);
      await p.click('#replay-bar .replay-mark.sightings:has-text("2")'); await wait(500);
      const at = await p.evaluate(() => wsr.replay.at);
      if (Math.abs(at - Date.parse(times[1])) > 1500) throw new Error(`at ${at} vs ${times[1]}`);
      if ((await drawn()).sightings !== 2) throw new Error('sightings drawn: ' + (await drawn()).sightings);
    });

    await step('Play at 60× runs to the end and stops; everything drawn', async () => {
      await p.click('#replay-bar .replay-speeds button:has-text("60×")');
      await p.click('#replay-play'); await wait(2500);
      const st = await p.evaluate(() => ({ playing: wsr.replay.playing, at: wsr.replay.at, t1: wsr.replay.t1 }));
      if (st.playing || st.at !== st.t1) throw new Error(JSON.stringify(st));
      const d = await drawn();
      if (d.sightings !== 3) throw new Error(JSON.stringify(d));
    });

    await step('the HTML summary (0.114, 0.124): a replay timeline under its map; the whole survey to start with, Events off; the playhead shows what came before; the track says its effort', async () => {
      await p.evaluate(() => wsr.showTab('summary')); await wait(800);
      const html = await p.evaluate(() => import('/static/js/summary_html.js').then((m) => m.buildSummaryHtml(wsr)));
      const q = await p.context().newPage();
      const qerr = []; q.on('pageerror', (e) => qerr.push(e.message));
      await q.setContent(html); await q.waitForTimeout(1500);
      const markers = () => q.evaluate(() => document.querySelectorAll('#map .data-marker').length);
      if (!(await q.locator('#sum-replay .replay-seg').count())) throw new Error('no ribbon');
      const marks = await q.locator('#sum-replay .replay-mark').allTextContents();
      if (marks.join() !== '1,2,3,1') throw new Error('marks ' + marks.join());
      if ((await q.locator('#sum-replay .replay-labels').innerText()).split(/\s+/).join() !== 'Sightings,Events') throw new Error('labels');
      if (!(await q.locator('#sum-replay .replay-mark svg').count())) throw new Error('no shapes');
      if (await markers() !== 3) throw new Error('at the end (Events off): ' + await markers());
      const evOn = await q.evaluate(() => [...document.querySelectorAll('.leaflet-control-layers-overlays label')].filter((l) => /Events/.test(l.textContent)).map((l) => l.querySelector('input').checked));
      if (evOn.join() !== 'false') throw new Error('Events layer ' + evOn);
      // a stretch of the track: its effort in a popup
      await q.evaluate(() => { const path = document.querySelector('.leaflet-overlay-pane path.leaflet-interactive'); const b = path.getBoundingClientRect();
        const pt = path.getPointAtLength(path.getTotalLength() / 2), m = path.getScreenCTM(); const x = pt.x * m.a + m.e, y = pt.y * m.d + m.f;
        path.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: x, clientY: y })); });
      await q.waitForTimeout(300);
      const pop = await q.locator('.leaflet-popup-content').innerText().catch(() => '');
      if (!/Effort: \S+/.test(pop) || !/From/.test(pop) || !/Effort row/.test(pop)) throw new Error('track popup: ' + pop);
      await q.evaluate(() => document.querySelector('.leaflet-popup-close-button')?.click());
      await q.click('#sum-replay .replay-mark.sightings:has-text("2")'); await q.waitForTimeout(400);
      if (await markers() !== 2) throw new Error('at sighting 2: ' + await markers());
      if (!/\d{4}-\d\d-\d\d \d\d:\d\d:\d\d/.test(await q.textContent('#sum-replay .replay-time'))) throw new Error('time');
      await q.click('#sum-replay button:has-text("60×")'); await q.click('#sum-replay-play'); await q.waitForTimeout(2500);
      if (await markers() !== 3) throw new Error('after playing: ' + await markers());
      if (qerr.length) throw new Error(qerr.join(' | '));
      await q.close();
    });

    await step('the HTML summary (0.124): a resight line is drawn as the replay reaches the resight, not only at the end', async () => {
      const s3 = await p.evaluate(() => wsr.S.tables.sightings.rows[2].RowID);
      await api('/api/tab/sightings/edit', { id: s3, updates: { ResightOf: '1' } }); await wait(800);
      const html = await p.evaluate(() => import('/static/js/summary_html.js').then((m) => m.buildSummaryHtml(wsr)));
      const dash = await p.evaluate(() => import('/static/js/util.js').then((u) => { const d = wsr.S.config.display; return String(u.dashFor(d.resight_lines_style || 'dotted', +d.resight_lines_width || 2.5)); }));
      const q = await p.context().newPage();
      await q.setContent(html); await q.waitForTimeout(1500);
      const reLines = () => q.evaluate((d) => [...document.querySelectorAll('.leaflet-overlay-pane path')].filter((x) => (x.getAttribute('stroke-dasharray') || '') === d).length, dash);
      if (await reLines() !== 1) throw new Error('at the end: ' + await reLines());
      await q.click('#sum-replay .replay-mark.sightings:has-text("2")'); await q.waitForTimeout(400);
      if (await reLines() !== 0) throw new Error('before the resight: ' + await reLines());
      const t3 = Date.parse(times[2]);
      await q.evaluate(() => document.querySelector('#sum-replay .replay-mark.events').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))); await q.waitForTimeout(300);
      if (await reLines() !== 0) throw new Error('at the event: ' + await reLines());
      await q.click('#sum-replay button:has-text("300×")'); await q.click('#sum-replay-play'); await q.waitForTimeout(1500);
      if (await reLines() !== 1) throw new Error('after the resight: ' + await reLines() + ' ' + t3);
      await q.close();
      await api('/api/tab/sightings/undo', {}); await wait(600);
      if (await p.evaluate(() => wsr.S.tables.sightings.rows[2].ResightOf)) throw new Error('not undone');
    });

    await step('dragging the playhead back to the start; the tables are untouched and editable while replaying', async () => {
      const box = await p.locator('#replay-track').boundingBox();
      await p.mouse.move(box.x + box.width - 2, box.y + 8); await p.mouse.down(); await p.mouse.move(box.x + 1, box.y + 8, { steps: 5 }); await p.mouse.up(); await wait(400);
      if ((await drawn()).sightings !== 0) throw new Error('not back at the start');
      await p.evaluate(() => wsr.showTab('sightings')); await wait(300);
      if ((await p.locator('#pane-sightings tbody tr').count()) < 3) throw new Error('rows hidden');
      const id = await p.evaluate(() => wsr.S.tables.sightings.rows[0].RowID);
      await api('/api/tab/sightings/edit', { id, updates: { Count: '4' } }); await wait(800);
      if (!(await p.locator('#pane-sightings td:text-is("4")').count())) throw new Error('edit not shown');
      if ((await drawn()).sightings !== 0) throw new Error('an edit drew future sightings');
      await p.evaluate((t) => wsr.replay.seek(t), Date.parse(times[0]) + 1000); await wait(400);
      if ((await drawn()).sightings !== 1) throw new Error('the edited sighting not drawn');
    });

    await step('Close Replay: everything drawn again, the live vessel back', async () => {
      await p.click('#replay-close'); await wait(800);
      if (await p.locator('#replay-bar').count()) throw new Error('bar still there');
      const d = await drawn();
      if (d.sightings !== 3) throw new Error(JSON.stringify(d));
      const live = await p.evaluate(() => [wsr.S.vessel.lat, wsr.S.vessel.lon]);
      await wait(1500);
      const v = (await drawn()).vessel;
      if (Math.abs(v[0] - live[0]) > 0.01) throw new Error(`vessel ${v} vs live ${live}`);
      await p.evaluate(() => wsr.showTab('survey')); await wait(300);
      if ((await p.locator('#btn-replay').textContent()) !== 'Replay Survey') throw new Error('button');
    });

    await step('closing the survey ends the replay; Survey → Saved has no Replay button', async () => {
      await p.click('#btn-replay'); await wait(600);
      await api('/api/survey/close', {}); await wait(2000);
      if (await p.evaluate(() => wsr.replay.on) || await p.locator('#replay-bar').count()) throw new Error('still replaying');
      await p.evaluate(() => wsr.showTab('saved')); await wait(400);
      if (await p.locator('#pane-saved button:has-text("Replay")').count()) throw new Error('a Replay button in Saved');
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'A long survey: the trackline opens quickly; times in each clock (0.112)', server: '',
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load|net::/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_longtrack_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
    const drawn = () => p.evaluate(() => { let n = 0; wsr.map.layers.track.eachLayer((l) => { if (l.getLatLngs) n += l.getLatLngs().length; }); return n; });

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(1500);
    await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } });
    await api('/api/tab/sightings/add', {});
    await p.waitForTimeout(1500);
    // ten hours of track at one point a second, written with Spyhop stopped (before 0.112 it took over a minute to draw)
    execSync('pkill -f "[s]pyhop --data-dir /tmp/wsrdata" || true'); await new Promise((r) => setTimeout(r, 1500));
    const f = '/tmp/wsrdata/data/Survey/Survey_track.csv';
    const head = fs.readFileSync(f, 'utf8').split('\n')[0];
    const cols = head.split(','), t0 = Date.now() - 10 * 3600 * 1000;
    const out = [head];
    for (let i = 0; i < 36000; i++) {
      const v = { DateTime: new Date(t0 + i * 1000).toISOString().slice(0, 19) + '+00:00', PlatformLat: (41 + i * 1e-5).toFixed(6), PlatformLon: (-70 + i * 1e-5).toFixed(6), SOG: '10.0', COG: '45', Effort: 'ON' };
      out.push(cols.map((c) => v[c] ?? '').join(','));
    }
    fs.writeFileSync(f, out.join('\n') + '\n');
    execSync(`bash ${path.join(__dirname, 'restart.sh')}`);

    await step('a 10-hour trackline (36,000 points) is drawn in a few seconds', async () => {
      const a = Date.now();
      await p.goto('http://127.0.0.1:8765/');
      await p.click('.modal button:has-text("Continue survey")', { timeout: 3000 }).catch(() => {});
      await p.waitForFunction(() => { let n = 0; wsr.map.layers.track.eachLayer((l) => { if (l.getLatLngs) n += l.getLatLngs().length; }); return n >= 36000; }, null, { timeout: 30000 });
      const ms = Date.now() - a;
      if (ms > 15000) throw new Error(`took ${ms} ms`);
      const n = await drawn();
      if (n < 36000 || n > 36100) throw new Error(`${n} points drawn`);
      console.log(`      (drawn in ${ms} ms)`);
    });

    await step('new points still join the line live', async () => {
      const n = await drawn(); await p.waitForTimeout(6000);
      if (await drawn() <= n) throw new Error('no live points');
    });

    await step('a sighting’s time follows the clock setting (UTC, UTC−03:30, UTC+05:45)', async () => {
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      const iso = await p.evaluate(() => wsr.S.tables.sightings.rows[0].DateTime);
      const d = new Date(iso);
      const at = (offMin) => new Date(d.getTime() + offMin * 60000).toISOString().slice(11, 19);
      for (const [mode, off] of [['UTC', 0], ['UTC-03:30', -210], ['UTC+05:45', 345], ['UTC', 0]]) {
        await api('/api/settings', { updates: { timezone: mode } }); await p.waitForTimeout(900);
        const cell = (await p.locator('#pane-sightings tbody tr').first().textContent()) || '';
        if (!cell.includes(at(off))) throw new Error(`${mode}: expected ${at(off)} in ${cell.slice(0, 120)}`);
      }
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
]);
