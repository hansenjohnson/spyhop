// 0.34.0: resights wording + FieldID, online overlays in Tools → Overlays, conditions check → Effort,
// species colors, Mod+Enter adds to the data table in view, no Columns button, SigNo/ResNo, Guide tab,
// Error check (name, Show, resight swim speed).   Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await (await b.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui034_fail${fails}.png` }).catch(() => {}); } };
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

  await step('Resights tab: resights, not looks; FieldID column', async () => {
    await p.evaluate(() => wsr.showTab('resights')); await p.waitForTimeout(500);
    const heads = await p.locator('#rs-table > thead th').allInnerTexts();
    if (heads[2] !== 'FieldID' || heads[3] !== 'Resights') throw new Error(heads.join('|'));
    const row = p.locator(`#rs-table tr[data-sighting="${fin.SightNo}"]`);
    if (!/FW-1/.test(await row.innerText())) throw new Error(await row.innerText());
    if ((await row.locator('td').nth(3).innerText()).trim() !== '1') throw new Error('resight count');
    await row.locator('.rs-toggle').click(); await p.waitForTimeout(300);
    if (!/look/i.test(await p.locator('#pane-resights').innerText()) === false) throw new Error('still says look: ' + (await p.locator('#pane-resights').innerText()).match(/.{20}look.{20}/i));
    if (!/FieldID/.test(await p.locator('#rs-table .rs-detail thead').innerText())) throw new Error('detail FieldID');
  });

  await step('online overlays are in Tools → Overlays, not Settings → Inputs', async () => {
    await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(500);
    if (await p.locator('#pane-inputs #online-overlays').count()) throw new Error('still in Inputs');
    await p.locator('#pane-inputs a:has-text("Tools → Overlays")').click(); await p.waitForTimeout(500);
    if (!await p.locator('#pane-overlays #online-overlays').isVisible()) throw new Error('not in Overlays');
    if (!await p.locator('#pane-overlays h3:has-text("Offline overlays")').isVisible()) throw new Error('offline heading');
    // ticking an online overlay redraws just that part, and it stays there
    await p.locator('#online-overlays label:has-text("Weather radar, US") input').check(); await p.waitForTimeout(600);
    if (!await p.locator('#online-overlays label:has-text("Weather radar, US") input').isChecked()) throw new Error('not kept');
    await p.locator('#online-overlays label:has-text("Weather radar, US") input').uncheck(); await p.waitForTimeout(300);
  });

  await step('clicking the conditions check opens the Effort table', async () => {
    const rem = (await api('/api/bootstrap')).config.settings.reminders.map((r) => (r.id === 'weather' ? { ...r, bar: true } : r));
    await api('/api/settings', { updates: { reminders: rem } }); await p.waitForTimeout(1500);   // 0.67: in the status bar only if ticked
    await p.evaluate(() => wsr.showTab('sightings'));
    await p.locator('#sf-remind .rem[data-id=weather]').click(); await p.waitForTimeout(300);
    if (await p.evaluate(() => wsr.dataTab) !== 'effort') throw new Error('data tab ' + await p.evaluate(() => wsr.dataTab));
    if (await p.locator('.modal, dialog[open]').count()) throw new Error('a dialog opened');
  });

  await step('markers are colored by species again', async () => {
    const cols = await p.evaluate(() => wsr.S.tables.sightings.rows.slice(0, 3).map((r) => wsr.map.markerColor('sightings', r)));
    if (cols[0] !== 'royalblue' || cols[1] !== 'darkorange' || cols[2] !== 'mediumseagreen') throw new Error(cols.join(','));
    const fills = await p.evaluate(() => [...new Set([...document.querySelectorAll('.leaflet-marker-pane .data-marker svg g')].map((g) => g.getAttribute('fill')))]);
    if (!fills.includes('royalblue') || !fills.includes('darkorange')) throw new Error(fills.join(','));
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

  await step('headers SigNo and ResNo (ResNo after Calves)', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
    const h = await p.locator('#pane-sightings table.grid thead th').allInnerTexts();
    if (!h.includes('SigNo') || !h.includes('ResNo') || h.includes('SightNo') || h.includes('Resight of')) throw new Error(h.join('|'));
    if (h[h.indexOf('Calves') + 1] !== 'ResNo') throw new Error('ResNo after Calves');
  });

  await step('Settings → Guide (left of About) holds the tutorial; About doesn’t', async () => {
    const sub = await p.evaluate(() => { wsr.showTab('about'); return [...document.querySelectorAll('#subtabs button')].map((x) => x.textContent.trim()); });
    if (sub.indexOf('Guide') !== sub.indexOf('About') - 1) throw new Error(sub.join('|'));
    await p.waitForTimeout(500);
    if (await p.locator('#pane-about #tutorial-section').count()) throw new Error('tutorial in About');
    await p.locator('#subtabs button:has-text("Guide")').click(); await p.waitForTimeout(1200);
    const txt = await p.locator('#pane-guide').innerText();
    if (!/simulator/i.test(txt) || /It's also in Spyhop itself/.test(txt)) throw new Error(txt.slice(0, 200));
  });

  await step('Error check: the name, the resight swim speed warning', async () => {
    const sub = await p.evaluate(() => { wsr.showTab('qc'); return [...document.querySelectorAll('#subtabs button')].map((x) => x.textContent.trim()); });
    if (!sub.includes('Error check') || sub.some((s) => /Quality/.test(s))) throw new Error(sub.join('|'));
    await p.locator('#pane-qc button:has-text("Run error check")').click(); await p.waitForTimeout(2500);
    if (!/Error check/.test(await p.locator('#pane-qc h3').first().innerText())) throw new Error('heading');
    const row = p.locator('#pane-qc tr').filter({ hasText: 'would have swum' });
    if (await row.count() !== 1 || !/Warning/.test(await row.innerText())) throw new Error('speed warning ' + await row.count());
  });

  await step('Show selects the row below the sticky header, and it flashes', async () => {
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

  if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
