// 0.51.0: Instruments lat/lon fit; Columns… hide/show and Show hidden columns; a Resights map layer;
// a shortcut's Focus column; on a Mac the Control key gets an accurate message; Error check highlights
// cells in the tables.
// Server: bash tests/ui/restart.sh fresh  (a survey open, with --sim)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 10).join(' / ')); await p.screenshot({ path: `/tmp/ui051_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3500);

  await step('Instruments: latitude and longitude fit their tiles, in every lat/lon format', async () => {
    await p.evaluate(() => wsr.showTab('nmea')); await p.waitForTimeout(1500);
    for (const f of ['DMS', 'DDM', 'DD']) {
      await api('/api/settings', { updates: { latlon_format: f } }); await p.waitForTimeout(1600);
      const r = await p.evaluate(() => [...document.querySelectorAll('.inst.inst-ll')].map((t) => { const v = t.querySelector('.inst-v'); return [t.dataset.key, v.scrollWidth, v.clientWidth, v.textContent]; }));
      if (r.length !== 2 || r.some(([, sw, cw]) => sw > cw + 1)) throw new Error(f + ' ' + JSON.stringify(r));
    }
    await p.screenshot({ path: '/tmp/ui051_inst.png' });
  });

  await step('Columns…: hide selected columns (still in the data), Show hidden columns brings them back', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
    if (await p.locator('#showcols-sightings').isVisible()) throw new Error('button shown with nothing hidden');
    await p.click('#columns-sightings');
    await p.click('#columns-list .col-chip[data-key=Images]');
    await p.click('#columns-list .col-chip[data-key=FieldID]', { modifiers: [] });
    await p.click('#columns-hide');
    if (await p.locator('#columns-list .col-chip.col-hidden').count() !== 3) throw new Error('not greyed');   // 0.88: and VesHdg, hidden to start with
    await p.click('.modal button:has-text("Save")'); await p.waitForTimeout(600);
    const heads = await p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => t.dataset.key));
    if (heads.includes('Images') || heads.includes('FieldID') || !heads.includes('Species')) throw new Error(heads.join(','));
    if (!(await p.locator('#showcols-sightings').isVisible())) throw new Error('no Show hidden columns button');
    const r = await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', FieldID: 'F-1' } });
    if (r.row.FieldID !== 'F-1') throw new Error('data');
    // reopen: the hidden ones are listed, and Show works on them
    await p.click('#columns-sightings');
    await p.click('#columns-list .col-chip[data-key=FieldID]'); await p.click('#columns-show');
    await p.click('.modal button:has-text("Save")'); await p.waitForTimeout(500);
    let h2 = await p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => t.dataset.key));
    if (!h2.includes('FieldID') || h2.includes('Images')) throw new Error('show one: ' + h2.join(','));
    await p.click('#showcols-sightings'); await p.waitForTimeout(500);
    h2 = await p.locator('#pane-sightings table.grid thead th').evaluateAll((ths) => ths.map((t) => t.dataset.key));
    if (!h2.includes('Images') || await p.locator('#showcols-sightings').isVisible()) throw new Error('show all: ' + h2.join(','));
    const lay = (await api('/api/bootstrap')).config.settings.column_layout?.sightings || {};
    if ((lay.hidden || []).length) throw new Error(JSON.stringify(lay));
  });

  await step('a Resights layer in the map\'s layers menu switches the resights off and on', async () => {
    const s = (await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '2' } })).row;
    await api('/api/sightings/resight', { id: s.RowID }); await p.waitForTimeout(1200);
    const n = () => p.evaluate(() => { let k = 0; wsr.map.layers.resights.eachLayer((l) => { if (l instanceof L.Marker) k++; }); return [k, wsr.map.map.hasLayer(wsr.map.layers.resights)]; });
    const [k, on] = await n();
    if (k !== 1 || !on) throw new Error(`resight markers ${k}, on ${on}`);
    const names = await p.evaluate(() => Object.keys(wsr.map.overlays));
    if (!names.includes('Resights')) throw new Error(names.join('|'));
    await p.evaluate(() => wsr.map.map.removeLayer(wsr.map.layers.resights)); await p.waitForTimeout(300);
    // the first sighting stays on the map
    const first = await p.evaluate((id) => wsr.map.map.hasLayer(wsr.map.markerIndex[`sightings:${id}`]), s.RowID);
    if (!first) throw new Error('the first sighting went too');
    await p.evaluate(() => wsr.map.map.addLayer(wsr.map.layers.resights));
  });

  await step('Shortcuts: a Focus column; the new row of that shortcut has that column selected', async () => {
    await p.evaluate(() => wsr.showTab('shortcuts')); await p.waitForTimeout(400);
    const th = await p.locator('#pane-shortcuts thead th').allInnerTexts();
    if (!th.includes('Focus')) throw new Error(th.join('|'));
    const help = await p.locator('#pane-shortcuts').innerText();
    if (!/Command\) on a Mac and Ctrl on Windows/.test(help)) throw new Error('help');
    const rows = (await api('/api/bootstrap')).config.shortcuts.map((s) => ({ ...s }));
    rows.find((s) => s.combo === 'Mod+Shift+H').focus = 'Count';
    const r = await api('/api/config/shortcuts', { rows });
    if (!r.ok) throw new Error(JSON.stringify(r));
    await p.waitForTimeout(1200);
    const idx = await p.evaluate(() => [...document.querySelectorAll('#pane-shortcuts tbody tr')].findIndex((tr) => [...tr.querySelectorAll('input, select')].some((x) => /Humpback/.test(x.value)) || /Humpback/.test(tr.textContent)));
    const sel = p.locator('#pane-shortcuts tbody tr').nth(idx).locator('select.sc-focus');
    if (await sel.inputValue() !== 'Count') throw new Error('focus select ' + await sel.inputValue());
    await p.evaluate(() => wsr.showTab('sightings')); await p.click('#pane-sightings table.grid tbody td[data-key=Species]');
    await p.keyboard.press('Control+Shift+H'); await p.waitForTimeout(1200);
    const g = await p.evaluate(() => [wsr.grids.sightings.sel?.key, wsr.grids.sightings.row(wsr.grids.sightings.sel?.id)?.Species]);
    if (g[0] !== 'Count' || g[1] !== 'Humpback whale') throw new Error(JSON.stringify(g));
    await p.keyboard.press('Control+Shift+S'); await p.waitForTimeout(1000);
    const g2 = await p.evaluate(() => wsr.grids.sightings.sel?.key);
    if (g2 !== 'Species') throw new Error('no focus: ' + g2);
  });

  await step('Error check: Highlight in the tables colors the cells in the level\'s color, and follows the Show filter', async () => {
    await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '600' } });
    await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(300);
    await p.click('#qc-section button.primary'); await p.waitForTimeout(1500);
    if (await p.locator('#pane-sightings td.qc-hl').count()) throw new Error('highlighted while off');
    await p.check('#qc-highlight'); await p.waitForTimeout(400);
    const cells = await p.evaluate(() => [...document.querySelectorAll('#pane-sightings td.qc-hl')].map((td) => [td.dataset.key || '#', [...td.classList].find((c) => /^qc-hl-/.test(c)), getComputedStyle(td).backgroundColor, td.title]));
    if (!cells.length) throw new Error('none');
    const pill = await p.evaluate(() => Object.fromEntries(['error', 'warning', 'info'].map((k) => [k, getComputedStyle(document.querySelector(`#qc-section .qc-pill.${k}`)).backgroundColor])));
    for (const [, cls, bg] of cells) if (bg !== pill[cls.slice(6)]) throw new Error(`${cls} ${bg} vs ${JSON.stringify(pill)}`);
    const count = cells.find(([k, , , t]) => k === 'Count' && /600|unusually large/.test(t));
    if (!count || count[1] !== 'qc-hl-warning') throw new Error('Count: ' + JSON.stringify(count));
    if (!cells.some(([, c]) => c === 'qc-hl-error')) throw new Error('no error cells ' + JSON.stringify(cells.map((c) => c[0] + c[1])));
    await p.locator('#qc-section label.inline', { hasText: /^Warnings/ }).locator('input').uncheck(); await p.waitForTimeout(300);
    if (await p.locator('#pane-sightings td.qc-hl-warning').count()) throw new Error('warnings still highlighted');
    await p.locator('#qc-section label.inline', { hasText: /^Warnings/ }).locator('input').check();
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
    await p.screenshot({ path: '/tmp/ui051_qc.png' });
    await p.evaluate(() => wsr.showTab('qc')); await p.uncheck('#qc-highlight'); await p.waitForTimeout(300);
    if (await p.locator('#pane-sightings td.qc-hl').count()) throw new Error('still highlighted');
  });

  await step('on a Mac, pressing Control in Shortcuts says to use ⌘ instead', async () => {
    const mac = await b.newContext({ viewport: { width: 1440, height: 900 } });
    await mac.addInitScript(() => Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' }));
    const q = await mac.newPage();
    await q.goto('http://127.0.0.1:8765/'); await q.waitForTimeout(3000);
    await q.evaluate(() => wsr.showTab('shortcuts')); await q.waitForTimeout(400);
    await q.locator('#pane-shortcuts button.combo').first().click();
    await q.keyboard.press('Control+K'); await q.waitForTimeout(400);
    const t = await q.locator('.toast').allInnerTexts();
    if (!t.some((x) => /On a Mac, shortcuts use ⌘ \(Command\)/.test(x))) throw new Error(t.join('|'));
    await q.keyboard.press('Escape');
    await mac.close();
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
