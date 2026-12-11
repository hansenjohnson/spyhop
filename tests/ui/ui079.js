// 0.79.0: columns filled from instruments. Template → Tables: an own Effort column of the type "Instrument reading"
// (water temperature, °F); none in the default template; filled when a row is added (the simulator sends MTW and
// MWV), marked in the grid; typed over: the mark goes; no recent reading: blank, "no reading"; a custom table too.
// Server: bash tests/ui/restart.sh fresh   (a survey is open, the simulator on)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui079_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const row = (key) => p.locator(`#tbl-builtin tr[data-key="${key}"]`);
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

  await step('The default template has no instrument columns; the Type menu offers “Instrument reading”', async () => {
    const c = (await boot()).config;
    const any = Object.values(c.table_builtins || {}).some((b) => JSON.stringify(b).includes('"fill"')) || JSON.stringify(c.tables || []).includes('"fill"');
    if (any) throw new Error('an instrument column in the default template');
    if (!c.fill_sources?.water_temp || c.fill_sources.water_temp.units.join() !== '°C,°F') throw new Error(JSON.stringify(c.fill_sources));
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
    await p.click('#tbl-add-own'); await p.waitForTimeout(200);
    const last = p.locator('#tbl-builtin tbody tr').last();
    const groups = await last.locator('select.tbl-type optgroup').evaluateAll((g) => g.map((x) => x.label));
    if (!groups.includes('From instruments')) throw new Error(groups.join('|'));
  });

  await step('Add SST (water temperature, °F) to Effort and save', async () => {
    const last = p.locator('#tbl-builtin tbody tr').last();
    await last.locator('.b-key').fill('SST'); await last.locator('.b-label').fill('SST');
    await last.locator('select.tbl-type').selectOption('instrument'); await p.waitForTimeout(300);
    const r = p.locator('#tbl-builtin tbody tr').last();
    if ((await r.locator('select.tbl-fill').inputValue()) !== 'wind_true_speed') throw new Error('first reading: ' + await r.locator('select.tbl-fill').inputValue());
    await r.locator('select.tbl-fill').selectOption('water_temp'); await p.waitForTimeout(300);
    await p.locator('#tbl-builtin tbody tr').last().locator('select.tbl-fill-unit').selectOption('°F'); await p.waitForTimeout(200);
    await p.screenshot({ path: '/tmp/ui079_editor.png' });
    await p.click('#tables-save'); await p.waitForTimeout(1500);
    const eff = (await boot()).schema.tabs.effort.columns.find((c) => c.key === 'SST');
    if (!eff || eff.fill?.instrument !== 'water_temp' || eff.unit !== '°F' || eff.type !== 'float') throw new Error(JSON.stringify(eff));
  });

  await step('A new Effort row: SST filled from the simulator’s reading, marked; typing over it clears the mark', async () => {
    await api('/api/survey/start', { name: 'I1', meta: { platform_type: 'Shipboard' } }); await p.waitForTimeout(3500);
    const r = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '2', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } })).row;
    if (!/^\d+(\.\d)?$/.test(r.SST) || !/i=SST/.test(r.Voice)) throw new Error(JSON.stringify([r.SST, r.Voice]));
    const f = parseFloat(r.SST); if (f < 40 || f > 90) throw new Error('not °F: ' + r.SST);
    await p.evaluate(() => wsr.showTab('effort')); await p.waitForTimeout(800);
    const td = p.locator(`#pane-effort tr[data-id="${r.RowID}"] td[data-key=SST]`);
    if (!(await td.getAttribute('class')).includes('if-i') || !/From the instrument: Water temperature/.test(await td.getAttribute('title'))) throw new Error(await td.getAttribute('class'));
    await p.screenshot({ path: '/tmp/ui079_grid.png' });
    const e = (await api('/api/tab/effort/edit', { id: r.RowID, updates: { SST: '61' } })).row;
    if (/i=SST/.test(e.Voice || '') || e.SST !== '61') throw new Error(JSON.stringify(e));
    await p.waitForTimeout(800);
    if ((await td.getAttribute('class') || '').includes('if-i')) throw new Error('still marked');
  });

  await step('A typed value is kept when the row is added', async () => {
    const r = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SST: '55.5', SeaState: '2', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } })).row;
    if (r.SST !== '55.5' || /SST/.test(r.Voice || '')) throw new Error(JSON.stringify([r.SST, r.Voice]));
  });

  await step('With no recent reading (the simulator off): blank, and “no reading” in the cell', async () => {
    const st = (await boot()).config.settings;
    await api('/api/nmea/sources', { sources: (st.nmea_sources || []).map((s) => ({ ...s, enabled: false })) });
    await p.evaluate(async () => {                     // make the readings old: the decoder keeps them
      await fetch('/api/test/age-readings', { method: 'POST', body: '{"seconds": 120}' }).catch(() => {});
    });
    const r = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '2', Visibility: '5 nm', Cloud: 'Clear', Weather: 'Clear' } })).row;
    if (r.SST !== '' || !/n=SST/.test(r.Voice || '')) throw new Error(JSON.stringify([r.SST, r.Voice]));
    await p.waitForTimeout(800);
    const td = p.locator(`#pane-effort tr[data-id="${r.RowID}"] td[data-key=SST]`);
    if (!/no reading/.test(await td.innerText()) || !/No recent reading/.test(await td.getAttribute('title'))) throw new Error(await td.innerText());
  });

  if (errs.length) { fails++; console.log('FAIL  page errors', errs.slice(0, 5).join(' | ')); }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
})();
