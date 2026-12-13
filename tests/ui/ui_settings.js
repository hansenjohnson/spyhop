// Settings and inputs (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');
const fs = require('fs');
const { run } = require('./lib');

run('settings', [
  { name: 'Named inputs, primary and secondary, failover', server: 'NOSURVEY=1', // was ui041.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui041_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const row = (name) => p.locator(`#pane-inputs tr.nmea-src[data-name="${name}"]`);

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('each input has a name, In use and a role; the --sim input is the primary for the session', async () => {
      await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(1200);
      const names = await p.locator('#pane-inputs input.src-name').evaluateAll((xs) => xs.map((x) => x.value));
      if (!names.includes('UDP port 10110') || !names.includes('Simulator')) throw new Error(names.join(','));
      if (await row('Simulator').locator('select.src-role').inputValue() !== 'primary') throw new Error('sim not primary');
      if (await row('UDP port 10110').locator('select.src-role').inputValue() === 'primary') throw new Error('udp primary too');
    });

    await step('add a named second simulator as a secondary', async () => {
      await p.click('#pane-inputs button:has-text("+ Add input")'); await p.waitForTimeout(300);
      const last = p.locator('#pane-inputs tr.nmea-src').last();
      await last.locator('select.src-kind, td:nth-child(4) select').first().selectOption('sim'); await p.waitForTimeout(200);
      const l2 = p.locator('#pane-inputs tr.nmea-src').last();
      await l2.locator('input.src-name').fill('Chase boat'); await l2.locator('input.src-name').dispatchEvent('change'); await p.waitForTimeout(200);
      const l3 = p.locator('#pane-inputs tr.nmea-src[data-name="Chase boat"]');
      await l3.locator('input.src-lat').fill('41.95'); await l3.locator('input.src-lat').dispatchEvent('change');
      await l3.locator('select.src-role').selectOption('secondary');
      await p.click('#pane-inputs button.primary:has-text("Apply")'); await p.waitForTimeout(3500);
      const srcs = await p.evaluate(() => wsr.S.nmea.all_sources.map((s) => [s.name, s.enabled, s.role]));
      if (!srcs.some(([n, e, r]) => n === 'Chase boat' && e && r === 'secondary')) throw new Error(JSON.stringify(srcs));
      const v = await p.evaluate(() => wsr.S.vessel.lat);
      if (Math.abs(v - 41.95) < 0.02) throw new Error('vessel took the secondary position ' + v);
    });

    await step('names must be unique', async () => {
      const all = await p.evaluate(() => wsr.S.nmea.all_sources);
      const r = await api('/api/nmea/sources', { sources: [...all, { ...all[all.length - 1] }] });
      if (!/Two inputs are called/.test(JSON.stringify(r))) throw new Error(JSON.stringify(r));
    });

    await step('Instruments: lat/lon readings, each naming its input', async () => {
      await p.evaluate(() => wsr.showTab('nmea')); await p.waitForTimeout(1500);
      const lat = await p.locator('.inst[data-key=lat]').innerText();
      if (!/Latitude/.test(lat) || !/Simulator/.test(lat)) throw new Error(lat);
      if (await p.locator('.inst[data-key=lat].plottable').count()) throw new Error('lat plottable');
    });

    await step('the survey’s _nmea.csv has both inputs, with lat/lon and their roles', async () => {
      await api('/api/survey/start', { name: 'Inputs', meta: {} }); await p.waitForTimeout(12000);
      const txt = await p.evaluate(() => fetch('/api/survey/info').then((r) => r.json()).catch(() => null));
      const fs = require('fs'); const path = require('path');
      const dataDir = process.env.SPYHOP_DATA_DIR ? path.join(process.env.SPYHOP_DATA_DIR, 'data') : null;
      const folder = await p.evaluate(() => wsr.S.survey?.folder || wsr.S.survey?.dir || '');
      let file = folder ? path.join(folder, 'Inputs_nmea.csv') : '';
      if (!file || !fs.existsSync(file)) {
        const find = (d) => { for (const n of fs.readdirSync(d, { withFileTypes: true })) { const f = path.join(d, n.name); if (n.isDirectory()) { const r = find(f); if (r) return r; } else if (n.name === 'Inputs_nmea.csv') return f; } return null; };
        file = find(dataDir || '/tmp');
      }
      if (!file) throw new Error('no Inputs_nmea.csv ' + JSON.stringify(txt)?.slice(0, 100));
      const t = fs.readFileSync(file, 'utf8');
      if (!t.startsWith('DateTime,Source,Role,Key,Label,Unit,Value') || !/,Simulator,primary,lat,/.test(t) || !/,Chase boat,secondary,lat,/.test(t)) throw new Error(t.slice(0, 400));
    });

    await step('failover is a choice, off unless ticked', async () => {
      await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(800);
      if (await p.locator('#src-failover').isChecked()) throw new Error('on by default');
      await p.check('#src-failover'); await p.click('#pane-inputs button.primary:has-text("Apply")'); await p.waitForTimeout(1200);
      if (!await p.evaluate(() => wsr.S.config.settings.nmea_failover)) throw new Error('not saved');
      await p.screenshot({ path: '/tmp/ui041_inputs.png' });
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); T.fails++; }
    } },
  { name: 'Reminders and battery', server: '', // was ui063.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui063_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const BAT = '/tmp/spyhop_bat.json';
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    await p.evaluate(() => { window._toasts = []; new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => window._toasts.push(n.textContent)))).observe(document.getElementById('toasts'), { childList: true }); });
    const toasts = () => p.evaluate(() => window._toasts.join(' | '));

    await step('Tools → Reminders: Weather every 30 min, counted from the last Effort row, not in the status bar', async () => {
      await p.evaluate(() => wsr.showTab('reminders')); await p.waitForTimeout(500);
      const rows = await p.locator('#reminder-table tbody tr').evaluateAll((rs) => rs.map((r) => r.dataset.id));
      if (rows.join('|') !== 'weather') throw new Error(rows.join('|'));
      const tr = p.locator('#reminder-table tbody tr[data-id=weather]');
      if (await tr.locator('input[type=number]').inputValue() !== '30') throw new Error('every');
      if (!/\d\d:\d\d \(/.test(await tr.locator('.rem-next').innerText())) throw new Error('next ' + await tr.locator('.rem-next').innerText());
      if ((await p.locator('#sf-remind').innerText()).trim()) throw new Error('in the status bar');
    });

    await step('+ Add a reminder: every minute, in the status bar; it counts down there', async () => {
      await p.click('#btn-add-reminder'); await p.waitForTimeout(800);
      const list = (await boot()).config.settings.reminders;
      if (list.length !== 2) throw new Error(JSON.stringify(list));
      const id = list[1].id;
      const tr = p.locator(`#reminder-table tbody tr[data-id="${id}"]`);
      await tr.locator('input[type=number]').fill('1'); await tr.locator('input[type=number]').dispatchEvent('change'); await p.waitForTimeout(600);
      await tr.locator('input.rem-bar').check(); await p.waitForTimeout(800);
      const r = (await boot()).config.settings.reminders[1];
      if (r.every !== 1 || !r.bar) throw new Error(JSON.stringify(r));
      const bar = await p.locator(`#sf-remind .rem[data-id="${id}"]`).innerText();
      if (!/\d/.test(bar)) throw new Error('status bar: ' + bar);
    });

    await step('it falls due: DUE in the status bar, a message; a click there marks it done and the count starts again', async () => {
      const id = (await boot()).config.settings.reminders[1].id;
      const rem = p.locator(`#sf-remind .rem[data-id="${id}"]`);
      for (let i = 0; i < 40 && !(await rem.getAttribute('class')).includes('late'); i++) await p.waitForTimeout(2000);
      if (!/DUE/.test(await rem.innerText())) throw new Error('not due: ' + await rem.innerText());
      if (!/is due/.test(await toasts())) throw new Error('no message: ' + await toasts());
      await rem.click(); await p.waitForTimeout(1200);
      if (!(await boot()).config.settings.reminder_done?.[id]) throw new Error('not marked done');
      if (/DUE/.test(await p.locator(`#sf-remind .rem[data-id="${id}"]`).innerText())) throw new Error('still due');
    });

    await step('battery: unplugged, then low: a message each, and Tools → Reminders says the level', async () => {
      fs.writeFileSync(BAT, JSON.stringify({ percent: 50, plugged: true })); await p.waitForTimeout(3500);
      fs.writeFileSync(BAT, JSON.stringify({ percent: 50, plugged: false })); await p.waitForTimeout(3500);
      if (!/is unplugged: running on battery \(50%\)/.test(await toasts())) throw new Error('no unplugged message: ' + await toasts());
      fs.writeFileSync(BAT, JSON.stringify({ percent: 15, plugged: false })); await p.waitForTimeout(3500);
      if (!/battery is low: 15%/.test(await toasts())) throw new Error('no low message: ' + await toasts());
      if (!/15%, on battery/.test(await p.locator('#battery-now').innerText())) throw new Error(await p.locator('#battery-now').innerText());
      fs.writeFileSync(BAT, JSON.stringify({ percent: 16, plugged: true })); await p.waitForTimeout(3500);
      if (!/plugged in/.test(await p.locator('#battery-now').innerText())) throw new Error('not plugged in');
      fs.unlinkSync(BAT);
    });

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Internet use', server: '', // was ui074.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui074_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const boot = () => api('/api/bootstrap');
    const mode = async (m) => { await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(300); await p.check(`#net-${m}`); await p.waitForTimeout(800); };
    const menuLabel = (re) => p.locator('.leaflet-control-layers label').filter({ hasText: re });
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('Settings → General: Internet use, Full by default, three choices each with ?; no status pill', async () => {
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
      if (!(await p.isChecked('#net-full'))) throw new Error('not Full');
      if (await p.locator('#net-section .net-opt .help-btn').count() !== 3) throw new Error('help buttons');
      if (!(await p.locator('#net-section > p .help-btn').count())) throw new Error('metered help');
      if (await p.isVisible('#sf-net')) throw new Error('pill in Full');
      if ((await boot()).config.settings.internet_use !== 'full') throw new Error('setting');
    });

    await step('About: Check for updates, and no check at start-up', async () => {
      await p.evaluate(() => wsr.showTab('about')); await p.waitForTimeout(400);
      const t = await p.locator('#updates-section').innerText();
      if (/when Spyhop starts/i.test(t) || !(await p.isEnabled('#btn-check-update'))) throw new Error(t.slice(0, 200));
    });

    await step('radar on in Full; Low data pauses it, locks radar and AIS, marks online maps “cached only”', async () => {
      await p.evaluate(() => wsr.online.setOn('us', true)); await p.waitForTimeout(300);
      await mode('low');
      if ((await p.locator('#sf-net').innerText()).trim() !== 'Low data') throw new Error('pill');
      if (await p.evaluate(() => wsr.online.isOn('us'))) throw new Error('radar still on');
      await p.evaluate(() => wsr.map.layerControl.expand()); await p.waitForTimeout(200);
      const radar = menuLabel(/radar, US/i).first();
      if (!(await radar.locator('input').isDisabled())) throw new Error('radar not locked (paused)');   // left unticked while locked (0.74)
      if (!(await menuLabel(/AIS vessels/).first().locator('input').isDisabled())) throw new Error('AIS');
      await p.evaluate(() => wsr.map.layerControl.collapse());
      await p.evaluate(() => wsr.showTab('basemap')); await p.waitForTimeout(400);       // the basemaps are in Settings → Basemap
      if (!(await p.locator('#pane-basemap .net-tag', { hasText: 'cached only' }).count())) throw new Error('no “cached only”');
      await p.evaluate(() => wsr.showTab('overlays')); await p.waitForTimeout(400);
      if (!(await p.locator('#online-overlays .net-note').count()) || !(await p.locator('#online-overlays .net-hint').count())) throw new Error('overlays notes');
    });

    await step('Low data asks before a download (speech-to-text engine)', async () => {
      await p.evaluate(() => wsr.showTab('voicesettings')); await p.waitForTimeout(500);
      const btn = p.locator('#stt-install');
      if (!(await btn.count())) return;                        // installed already in this environment
      await btn.click(); await p.waitForTimeout(300);
      if (!/Low data mode/.test(await p.locator('.modal').innerText())) throw new Error('no question');
      await p.click('.modal-buttons button:has-text("Cancel")');
    });

    await step('No data: pill, notes on updates, map areas, web templates; the server refuses too', async () => {
      await mode('none');
      const pill = p.locator('#sf-net');
      if ((await pill.innerText()).trim() !== 'No data' || !(await pill.evaluate((x) => x.classList.contains('net-none')))) throw new Error('pill');
      await p.evaluate(() => wsr.showTab('about')); await p.waitForTimeout(400);
      if (await p.isEnabled('#btn-check-update') || !(await p.locator('#updates-section .net-note').count())) throw new Error('updates');
      await p.evaluate(() => wsr.showTab('basemap')); await p.waitForTimeout(500);
      if ((await p.locator('#btn-dl').count()) && (await p.isEnabled('#btn-dl') || !(await p.locator('#pane-basemap .net-note').count()))) throw new Error('area download');
      await p.evaluate(() => wsr.showTab('tplonline')); await p.waitForTimeout(400);      // 0.96: Template → Online
      if (!(await p.locator('#pane-tplonline .net-note').count())) throw new Error('templates');
      const r = await api('/api/update/check', {});
      if (r.ok !== false && !/No data/.test(JSON.stringify(r))) throw new Error(JSON.stringify(r));
    });

    await step('the pill opens the setting; Full brings radar back', async () => {
      await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(200);
      await p.click('#sf-net'); await p.waitForTimeout(600);
      if (!(await p.locator('#pane-settings').isVisible()) || !(await p.isChecked('#net-none'))) throw new Error('not the setting');
      await p.check('#net-full'); await p.waitForTimeout(800);
      if (!(await p.evaluate(() => wsr.online.isOn('us')))) throw new Error('radar not back');
      if (await p.isVisible('#sf-net')) throw new Error('pill in Full');
      await p.evaluate(() => wsr.online.setOn('us', false));
    });

    console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
    } },
  { name: 'Altitude settings and GPS altitude', server: 'NOSURVEY=1', // was ui082.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui082_fail${T.fails}.png` }).catch(() => {}); } };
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

    if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
]);
