// Window layout, panes, help and keyboard (0.99: the area walkthrough; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const { chromium } = require('playwright');

const { run } = require('./lib');

run('layout', [
  { name: 'Panes: resize, minimize, maximize, reset', server: '', // was ui033.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui033_fail${T.fails}.png` }).catch(() => {}); } };
    const box = (sel) => p.locator(sel).boundingBox();
    const mode = (k) => p.locator(`#${k}-pane`).getAttribute('data-mode');
    const lay = () => p.evaluate(() => wsr.S.config.settings.pane_layout);

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('three panes: map left and Survey/Tools/Settings right on top, data tables full width below', async () => {
      const m = await box('#map-pane'), u = await box('#util-pane'), d = await box('#data-pane'), main = await box('#main');
      if (!(m.x < u.x && Math.abs(m.y - u.y) < 2)) throw new Error('top row ' + JSON.stringify([m, u]));
      if (!(d.y > m.y + m.height - 1 && Math.abs(d.width - main.width) < 3)) throw new Error('data pane ' + JSON.stringify([d, main]));
      if (await p.locator('#util-tabs button').allInnerTexts().then((t) => t.join('|')) !== 'Survey|Template|Settings|Tools') throw new Error('util tabs');      // 0.95: Template; 0.86: Entry only when Settings → Audio shows it
      const dt = await p.locator('#tabs button[data-tab]').evaluateAll((bs) => bs.filter((x) => !x.hidden).map((x) => x.dataset.tab));
      if (dt.join('|') !== 'sightings|effort|other_events|recordings') throw new Error('data tabs ' + dt.join('|'));
    });

    await step('a data tab and a Tools tab show at the same time', async () => {
      await p.evaluate(() => { wsr.showTab('summary'); wsr.showTab('effort'); }); await p.waitForTimeout(500);
      if (!await p.locator('#pane-summary').isVisible() || !await p.locator('#pane-effort').isVisible()) throw new Error('not both');
      if (!await p.locator('#subtabs button[data-tab="summary"].active').isVisible()) throw new Error('subtab');
    });

    await step('drag the bars to resize; the layout is saved on this computer', async () => {
      const v = await box('#split-v'), main = await box('#main');
      await p.mouse.move(v.x + 5, v.y + v.height / 2); await p.mouse.down();
      await p.mouse.move(main.x + main.width * 0.4, v.y + v.height / 2, { steps: 6 }); await p.mouse.up(); await p.waitForTimeout(600);
      const h = await box('#split-h');
      await p.mouse.move(main.x + 300, h.y + 5); await p.mouse.down();
      await p.mouse.move(main.x + 300, main.y + main.height * 0.35, { steps: 6 }); await p.mouse.up(); await p.waitForTimeout(800);
      const l = await lay();
      if (Math.abs(l.fx - 0.4) > 0.03 || Math.abs(l.fy - 0.35) > 0.03) throw new Error(JSON.stringify(l));
      const local = await p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()).then((d) => d.config.settings.pane_layout));
      if (Math.abs(local.fx - 0.4) > 0.03) throw new Error('not saved ' + JSON.stringify(local));
      await p.reload(); await p.waitForTimeout(2500);
      const m = await box('#map-pane'), main2 = await box('#main');
      if (Math.abs(m.width / main2.width - 0.4) > 0.03) throw new Error('not kept after reload ' + m.width / main2.width);
    });

    await step('arrow keys on a focused bar', async () => {
      await p.locator('#split-v').focus(); await p.keyboard.press('ArrowRight'); await p.waitForTimeout(600);
      const l = await lay();
      if (Math.abs(l.fx - 0.42) > 0.03) throw new Error(JSON.stringify(l));
    });

    await step('minimize the map: a strip on the left, Survey/Tools/Settings fills the top; the strip brings it back', async () => {
      await p.click('.pane-min[data-pane="map"]'); await p.waitForTimeout(500);
      if (await mode('map') !== 'vstrip') throw new Error(await mode('map'));
      const m = await box('#map-pane'), u = await box('#util-pane');
      if (m.width > 40 || u.x > 50) throw new Error(JSON.stringify([m, u]));
      await p.click('#map-pane .strip-btn'); await p.waitForTimeout(500);
      if (await mode('map') !== 'full') throw new Error('not back');
    });

    await step('minimize the data tables (and Mod+Shift+M): only their tabs; a tab click brings them back', async () => {
      await p.click('.pane-min[data-pane="data"]'); await p.waitForTimeout(500);
      if (await mode('data') !== 'head' || await p.locator('#data-body').isVisible()) throw new Error('not minimized');
      const d = await box('#data-pane');
      if (d.height > 40) throw new Error('height ' + d.height);
      await p.click('#tabs button[data-tab="other_events"]'); await p.waitForTimeout(500);
      if (await mode('data') !== 'full' || !await p.locator('#pane-other_events').isVisible()) throw new Error('not back');
      await p.locator('body').click({ position: { x: 5, y: 5 } });
      await p.keyboard.press('Control+Shift+M'); await p.waitForTimeout(500);
      if (await mode('data') !== 'head') throw new Error('shortcut');
      await p.keyboard.press('Control+Shift+M'); await p.waitForTimeout(500);
      if (await mode('data') !== 'full') throw new Error('shortcut back');
    });

    await step('maximize one pane, restore; showing a tab in another pane restores too', async () => {
      await p.click('.pane-max[data-pane="data"]'); await p.waitForTimeout(500);
      if (await mode('data') !== 'full' || await mode('map') !== 'hidden' || await mode('util') !== 'hidden') throw new Error('max');
      const d = await box('#data-pane'), main = await box('#main');
      if (Math.abs(d.height - main.height) > 3) throw new Error('not full');
      await p.click('.pane-max[data-pane="data"]'); await p.waitForTimeout(500);
      if (await mode('map') !== 'full') throw new Error('restore');
      await p.click('.pane-max[data-pane="util"]'); await p.waitForTimeout(400);
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(500);
      if (await mode('data') !== 'full' || await mode('util') !== 'full' || (await lay()).max) throw new Error('showTab did not restore');
    });

    await step('both top panes minimized: the data tables get the window', async () => {
      await p.click('.pane-min[data-pane="map"]'); await p.waitForTimeout(300);
      await p.click('.pane-min[data-pane="util"]'); await p.waitForTimeout(500);
      if (await mode('map') !== 'hstrip' || await mode('util') !== 'hstrip') throw new Error(`${await mode('map')} ${await mode('util')}`);
      const d = await box('#data-pane'), main = await box('#main');
      if (d.height < main.height - 50) throw new Error('data ' + d.height);
      await p.screenshot({ path: '/tmp/ui033_datafull.png' });
      await p.click('#util-pane .strip-btn'); await p.waitForTimeout(400);
      await p.click('#map-pane .strip-btn'); await p.waitForTimeout(400);
    });

    await step('Reset panes', async () => {
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);       // Settings → General
      await p.click('#btn-reset-panes'); await p.waitForTimeout(600);
      const m = await box('#map-pane'), main = await box('#main');
      if (Math.abs(m.width / main.width - 0.62) > 0.02) throw new Error(m.width / main.width);
      await p.screenshot({ path: '/tmp/ui033_default.png' });
    });

    await step('the map still works in its pane (zoom on the map itself)', async () => {
      if (!await p.locator('#map .leaflet-control-zoom-in').isVisible()) throw new Error('no zoom control');
      const z0 = await p.evaluate(() => wsr.map.map.getZoom());
      await p.click('#map .leaflet-control-zoom-in'); await p.waitForTimeout(600);
      if (await p.evaluate(() => wsr.map.map.getZoom()) <= z0) throw new Error('zoom');
    });

    if (errs.length) { console.log('ERRORS', errs.join('\n')); T.fails++; }
    } },
  { name: 'Adding rows from anywhere; Show; the conditions check', server: '', // was ui034.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui034_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    const MOD = process.platform === 'darwin' ? 'Meta' : 'Control';

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
    const fin = (await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1', FieldID: 'FW-1', SigLat: '41.9', SigLon: '-70.3' } })).row;
    await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '2' } });
    for (let i = 0; i < 22; i++) await api('/api/tab/sightings/add', { prefill: { Species: 'Minke whale', Count: '1' } });
    const re = (await api('/api/sightings/resight', { id: fin.RowID })).row;
    const t = new Date(new Date(fin.DateTime).getTime() + 120000).toISOString();
    await api('/api/tab/sightings/edit', { id: re.RowID, updates: { DateTime: t, SigLat: '42.0', SigLon: '-70.3' } });
    await p.waitForTimeout(800);



    await step('clicking the conditions check opens the Effort table', async () => {
      const rem = (await api('/api/bootstrap')).config.settings.reminders.map((r) => (r.id === 'weather' ? { ...r, bar: true } : r));
      await api('/api/settings', { updates: { reminders: rem } }); await p.waitForTimeout(1500);   // 0.67: in the status bar only if ticked
      await p.evaluate(() => wsr.showTab('sightings'));
      await p.locator('#sf-remind .rem[data-id=weather]').click(); await p.waitForTimeout(300);
      if (await p.evaluate(() => wsr.dataTab) !== 'effort') throw new Error('data tab ' + await p.evaluate(() => wsr.dataTab));
      if (await p.locator('.modal, dialog[open]').count()) throw new Error('a dialog opened');
    });


    await step('Mod+Enter adds a row to the data table in view, even from Settings; never a waypoint', async () => {
      await p.evaluate(() => { wsr.showTab('events'); wsr.showTab('marks'); }); await p.waitForTimeout(300);
      const n = await p.evaluate(() => ({ ev: wsr.S.tables.events.rows.length, wp: wsr.S.tables.marks.rows.length }));
      await p.locator('#pane-marks').click({ position: { x: 5, y: 5 } }).catch(() => {});
      await p.keyboard.press(`${MOD}+Enter`); await p.waitForTimeout(800);
      let m = await p.evaluate(() => ({ ev: wsr.S.tables.events.rows.length, wp: wsr.S.tables.marks.rows.length }));
      if (m.ev !== n.ev + 1 || m.wp !== n.wp) throw new Error('from waypoints ' + JSON.stringify([n, m]));
      await p.keyboard.press('Escape');
      await p.evaluate(() => { wsr.showTab('effort'); wsr.showTab('settings'); }); await p.waitForTimeout(300);
      await p.locator('#pane-settings h3').first().click();
      const e0 = await p.evaluate(() => wsr.S.tables.effort.rows.length);
      await p.keyboard.press(`${MOD}+Enter`); await p.waitForTimeout(800);
      if (await p.evaluate(() => wsr.S.tables.effort.rows.length) !== e0 + 1) throw new Error('from Settings');
      if (await p.evaluate(() => wsr.grids.effort.sel?.id) !== await p.evaluate(() => wsr.S.tables.effort.rows.at(-1).RowID)) throw new Error('new row not selected');
      await p.keyboard.press('Escape');
    });




    await step('Show selects the row below the sticky header, and it flashes', async () => {
      await p.evaluate(() => wsr.showTab('qc'));
      await p.locator('#pane-qc button:has-text("Run error check")').click(); await p.waitForTimeout(2500);
      await p.evaluate(() => { const w = wsr.grids.sightings.wrap; w.scrollTop = w.scrollHeight; }); await p.waitForTimeout(200);
      const btn = p.locator('#pane-qc tr:has(td:text-is("Sighting 1"))').filter({ hasText: 'blank' }).first().locator('button:has-text("Show")');
      await btn.click(); await p.waitForTimeout(250);
      const st = await p.evaluate(() => { const g = wsr.grids.sightings, td = g.wrap.querySelector('td.sel'), th = g.wrap.querySelector('thead');
        const r = td.getBoundingClientRect(), h = th.getBoundingClientRect(), w = g.wrap.getBoundingClientRect();
        const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return { id: g.sel.id, first: wsr.S.tables.sightings.rows[0].RowID, below: r.top >= h.bottom - 1, inside: r.bottom <= w.bottom, hit: td.contains(hit), flash: td.parentElement.classList.contains('flash'), qc: !!document.querySelector('#pane-qc').offsetParent }; });
      if (st.id !== st.first || !st.below || !st.inside || !st.hit || !st.flash || !st.qc) throw new Error(JSON.stringify(st));
      // the swim speed one goes to the resight's SigLat
      await p.locator('#pane-qc tr').filter({ hasText: 'would have swum' }).locator('button:has-text("Show")').click(); await p.waitForTimeout(300);
      const s2 = await p.evaluate(() => wsr.grids.sightings.sel);
      if (s2.id !== (await p.evaluate(() => wsr.S.tables.sightings.rows.at(-1).RowID)) || s2.key !== 'SigLat') throw new Error(JSON.stringify(s2));
    });

    if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); T.fails++; }
    } },
  { name: 'Effort list rules, help behind ?, the Guide', server: 'NOSURVEY=1', // was ui039.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui039_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);

    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

    await step('Dropdowns → Effort: name, status, definition, color; Start/End/ERROR fixed', async () => {
      await p.evaluate(() => { wsr.ddTab = 'effort'; wsr.showTab('dropdowns'); wsr.renderDropdowns(); }); await p.waitForTimeout(400);
      const heads = (await p.locator('#pane-dropdowns table.dd-edit thead th').allInnerTexts()).filter(Boolean).join('|');
      if (heads !== 'Label|Status|Code|Definition|Color') throw new Error(heads);
      const names = await p.locator('#pane-dropdowns table.dd-edit tbody input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
      if (names[0] !== 'Start' || !names.includes('End') || !names.includes('ERROR') || !names.includes('ON')) throw new Error(names.join(','));
      const start = p.locator('#pane-dropdowns table.dd-edit tbody tr').first();
      if (await start.locator('input[data-col=name]').isEnabled() || await start.locator('select[data-col=status]').isEnabled()
        || await start.locator('button.danger-outline').isEnabled()) throw new Error('Start can be changed');
      await p.click('#pane-dropdowns button:has-text("Add entry")'); await p.waitForTimeout(300);
      const row = p.locator('#pane-dropdowns table.dd-edit tbody tr').last();
      if (await row.locator('select[data-col=status]').inputValue() !== 'on') throw new Error('new entry not on');
      await row.locator('input[data-col=name]').fill('SURVEY-AIR');
      await row.locator('input[data-col=definition]').fill('Aerial survey leg.');
      await row.locator('.color-cell .color-select').click(); await p.fill('.color-pop .cs-find', 'teal'); await p.keyboard.press('Enter');   // 0.86: the chooser
      await p.click('#btn-dd-save'); await p.waitForTimeout(900);
      const e = await p.evaluate(() => wsr.S.config.lists.effort.find((r) => r.name === 'SURVEY-AIR'));
      if (!e || e.status !== 'on' || e.color !== 'teal') throw new Error(JSON.stringify(e));
    });

    await step('the effort list must keep Start, End and ERROR and one on-effort entry', async () => {
      const r = await p.evaluate(() => fetch('/api/config/list', { method: 'POST', body: JSON.stringify({ list: 'effort', rows: [{ name: 'Start', status: 'off' }, { name: 'ON', status: 'on' }] }) }).then((x) => x.json()));
      if (!/must include End, ERROR/.test(JSON.stringify(r))) throw new Error(JSON.stringify(r));
      const r2 = await p.evaluate(() => fetch('/api/config/list', { method: 'POST', body: JSON.stringify({ list: 'effort', rows: [{ name: 'Start', status: 'on' }, { name: 'OFF', status: 'off' }, { name: 'End' }, { name: 'ERROR' }] }) }).then((x) => x.json()));
      if (!/At least one entry must be on effort/.test(JSON.stringify(r2))) throw new Error(JSON.stringify(r2));
    });

    await step('the Effort drop-down offers the list (not Start/End/ERROR) with definitions; status drives on effort and the track color', async () => {
      await api('/api/survey/start', { name: 'Eff', meta: {} }); await p.waitForTimeout(1500);
      const r = await api('/api/tab/effort/add', {}); await p.waitForTimeout(400);
      await p.evaluate((id) => { wsr.showTab('effort'); wsr.grids.effort.select(id, 'Effort'); }, r.row.RowID); await p.waitForTimeout(300);
      await p.keyboard.press('Enter'); await p.waitForTimeout(400);
      const t = (await p.locator('.dropdown .dd-item').allInnerTexts()).join(' | ');
      if (/\bStart\b|\bEnd\b|ERROR/.test(t.replace(/survey/gi, '')) || !/SURVEY-AIR\s*on effort: Aerial survey leg/.test(t) ) throw new Error(t);
      await p.keyboard.type('SURVEY-AIR'); await p.keyboard.press('Enter'); await p.waitForTimeout(700);
      if (!await p.evaluate(() => fetch('/api/tab/effort/add', { method: 'POST', body: JSON.stringify({ prefill: { Effort: 'LINE' } }) }).then((x) => x.json()).then((j) => /choose one of/.test(JSON.stringify(j))))) throw new Error('LINE accepted');
      await p.waitForTimeout(4500);       // a few track points on SURVEY-AIR
      const colors = await p.evaluate(() => wsr.map.layers.track.getLayers().map((l) => l.options.color));
      if (!colors.includes('teal')) throw new Error(colors.join(','));
      const pill = await p.locator('#sf-effort .pill').evaluate((x) => getComputedStyle(x).backgroundColor);
      if (pill !== 'rgb(0, 128, 128)') throw new Error(pill);
      await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(1500);
      const sum = await p.locator('#pane-summary').innerText();
      if (!/Observers on watch|Time on effort/.test(sum)) throw new Error('summary');
      const toggled = await api('/api/toggle-effort', {});
      if (toggled.row && toggled.row.Effort !== 'OFF') throw new Error(JSON.stringify(toggled.row));
    });


    await step('help text sits behind ? buttons: hover shows it, click keeps it, Esc closes', async () => {
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      const visible = await p.locator('#pane-settings p.help').count();
      if (visible) throw new Error(`${visible} help paragraphs still in the page`);
      const btns = p.locator('#pane-settings h3 .help-btn');
      if (await btns.count() < 3) throw new Error('few ? buttons: ' + await btns.count());
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      const h = p.locator('#pane-settings h3 .help-btn').first();
      await h.hover(); await p.waitForTimeout(250);
      if (!await p.locator('#help-pop').isVisible() || !(await p.locator('#help-pop').innerText()).trim()) throw new Error('hover');
      await h.click(); await p.mouse.move(5, 5); await p.waitForTimeout(500);
      if (!await p.locator('#help-pop').isVisible()) throw new Error('not kept open');
      await p.keyboard.press('Escape'); await p.waitForTimeout(200);
      if (await p.locator('#help-pop').isVisible()) throw new Error('not closed');
      await p.evaluate(() => wsr.showTab('route')); await p.waitForTimeout(600);
      if (await p.locator('#pane-route p.help').count()) throw new Error('route help shown');
      await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(400);
      if (await p.locator('#pane-dropdowns .settings-sec > p.help').count()) throw new Error('dropdowns help shown');
      await p.screenshot({ path: '/tmp/ui039_help.png' });
    });

    await step('the Guide has a contents list that jumps to each section', async () => {
      await p.evaluate(() => wsr.showTab('guide')); await p.waitForTimeout(1200);
      const links = p.locator('nav.guide-toc ol a');
      const n = await links.count();
      if (n < 8) throw new Error('contents ' + n);
      const name = 'Templates';
      const link = links.filter({ hasText: new RegExp(`^${name}$`) }).first();
      if (!(await link.count())) throw new Error((await links.allInnerTexts()).join('|'));
      const href = await link.getAttribute('href');
      await link.evaluate((a) => a.click()); await p.waitForTimeout(900);
      const top = await p.evaluate((id) => { const h = document.getElementById(id); const pane = h.closest('.tab-pane'); return h.getBoundingClientRect().top - pane.getBoundingClientRect().top; }, href.slice(1));
      if (top < -5 || top > 200) throw new Error('not scrolled: ' + top);
      if (!/active/.test(await link.getAttribute('class') || '')) throw new Error('not marked');
      await p.screenshot({ path: '/tmp/ui039_guide.png' });
    });




    if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); T.fails++; }
    } },
  { name: 'Notifications, color chooser, unit guess, pane shortcuts', server: '', // was ui062.js
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    p.setDefaultTimeout(8000);
    const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
    const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui062_fail${T.fails}.png` }).catch(() => {}); } };
    const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);

    await step('notifications appear at the top, just under the status bar', async () => {
      await p.evaluate(() => import('/static/js/util.js').then((u) => u.toast('Hello from the top')));
      const t = p.locator('.toast:has-text("Hello from the top")');
      await t.waitFor();
      const tb = await t.boundingBox(), sb = await p.locator('#status').boundingBox();
      if (!(tb.y >= sb.y + sb.height && tb.y < sb.y + sb.height + 40)) throw new Error(`toast at ${tb.y}, status ends ${sb.y + sb.height}`);
    });

    await step('Dropdowns → Species: the color chooser lists every name with its swatch, by hue; a click sets the row (0.86)', async () => {
      await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(500);
      await p.click('#dd-tabs button[data-list=species]'); await p.waitForTimeout(500);
      const cell = p.locator('#pane-dropdowns tbody tr').first().locator('td.color-cell');
      if (await cell.locator('input').count() || await cell.locator('.swatch').count() !== 1) throw new Error('not one swatch');
      await cell.locator('.color-select').click(); await p.waitForTimeout(300);
      const n = await p.locator('.color-pop .cs-item').count();
      if (n < 140) throw new Error('swatches ' + n);
      const first = await p.locator('.color-pop .cs-item').nth(1).getAttribute('data-color');
      if (!['black', 'dimgray', 'gray', 'darkgray', 'silver', 'lightgray', 'gainsboro', 'whitesmoke', 'white', 'snow'].includes(first)) throw new Error('not greys first: ' + first);
      await p.fill('.color-pop .cs-find', 'teal'); await p.keyboard.press('Enter'); await p.waitForTimeout(300);
      if (!/teal/.test(await cell.innerText())) throw new Error('not set: ' + await cell.innerText());
      if (!/Save — unsaved changes/.test(await p.locator('#btn-dd-save').textContent())) throw new Error('not marked unsaved');
      await p.click('#pane-dropdowns button:has-text("Revert")');
    });

    await step('Settings → General: guess the distance unit; a sighting gets m for 800 and nm for 2', async () => {
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
      await p.locator('#unit-guess-row input').check(); await p.waitForTimeout(800);
      if ((await api('/api/bootstrap')).config.settings.unit_guess !== true) throw new Error('not saved');
      const id = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1', Bearing: '20', Distance: '800' } })).row.RowID;
      const r1 = (await api('/api/bootstrap')).tables.sightings.rows.find((r) => r.RowID === id);
      if (r1.DistUnit !== 'm') throw new Error('800 → ' + r1.DistUnit);
      await api(`/api/tab/sightings/edit`, { id, updates: { Distance: '2' } });
      const r2 = (await api('/api/bootstrap')).tables.sightings.rows.find((r) => r.RowID === id);
      if (r2.DistUnit !== 'nm') throw new Error('2 → ' + r2.DistUnit);
      await p.fill('#unit-guess-below', '20'); await p.locator('#unit-guess-below').dispatchEvent('change'); await p.waitForTimeout(800);
      if (!(await p.locator('.toast.error, .toast.warn').count())) throw new Error('below > above was accepted');
    });

    await step('Shortcuts: actions to minimize / maximize the map and Survey · Tools · Settings, and they work', async () => {
      await p.evaluate(() => wsr.showTab('shortcuts')); await p.waitForTimeout(500);
      const opts = await p.locator('#pane-shortcuts select').first().locator('option').allTextContents();
      for (const want of ['Minimize / restore the map', 'Maximize / restore the map', 'Minimize / restore Survey · Tools · Settings', 'Maximize / restore Survey · Tools · Settings'])
        if (!opts.includes(want)) throw new Error('missing ' + want);
      await p.evaluate(() => wsr.runAction('toggle-map')); await p.waitForTimeout(400);
      if (!(await p.evaluate(() => wsr.paneLayout().min.map))) throw new Error('map not minimized');
      await p.evaluate(() => wsr.runAction('toggle-map')); await p.waitForTimeout(400);
      await p.evaluate(() => wsr.runAction('max-util')); await p.waitForTimeout(400);
      if (await p.evaluate(() => wsr.paneLayout().max) !== 'util') throw new Error('util not maximized');
      await p.evaluate(() => wsr.runAction('max-util')); await p.waitForTimeout(400);
      if (await p.evaluate(() => wsr.paneLayout().max)) throw new Error('not restored');
      const r = await api('/api/config/shortcuts', { rows: [...(await api('/api/bootstrap')).config.shortcuts, { combo: 'Mod+Shift+9', action: 'max-map', prefill: '', focus: '' }] });
      if (!r.ok) throw new Error(JSON.stringify(r));
    });

    if (errs.length) { T.fails++; console.log('ERRORS', errs.slice(0, 5)); }
    } },
]);
