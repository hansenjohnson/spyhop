// 0.70.3: Layers → Cursor readout on/off; the Links button only on tables with link columns; Events and Recordings
// in Templates → Tables (relabel; Events: a column from the event tables; Recordings: a custom column).
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui070c_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const heads = (tab) => p.locator(`#pane-${tab} thead th[data-key]`).evaluateAll((ths) => ths.map((t) => `${t.dataset.key}=${t.textContent.trim()}`));
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('Layers → Cursor readout hides the position, distance and depth lines (the scale stays)', async () => {
    await p.evaluate(() => wsr.map.layerControl.expand()); await p.waitForTimeout(200);
    const lab = p.locator('.leaflet-control-layers-overlays label:has-text("Cursor readout")');
    if (!(await lab.locator('input').isChecked())) throw new Error('off by default');
    await lab.locator('input').uncheck(); await p.waitForTimeout(200);
    if (await p.isVisible('#cursor-pos') || !(await p.isVisible('#nmscale-bar'))) throw new Error('not hidden / scale gone');
    await lab.locator('input').check(); await p.waitForTimeout(200);
    if (!(await p.isVisible('#cursor-pos'))) throw new Error('not back');
    await p.evaluate(() => wsr.map.layerControl.collapse());
  });

  await step('Events and Recordings in Templates → Tables: relabel, a column from the event tables, a custom column', async () => {
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
    await p.selectOption('#tables-preset', 'casts'); await p.click('#tables-add-preset'); await p.waitForTimeout(400);
    if (await p.locator('.modal').count()) { await p.click('.modal-buttons button.primary'); await p.waitForTimeout(400); }
    const items = await p.locator('#pane-tablesconfig .tbl-item.builtin-tab').evaluateAll((xs) => xs.map((x) => x.dataset.key));
    if (items.join('|') !== 'sightings|effort|events|recordings') throw new Error(items.join('|'));
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=events] .tbl-name'); await p.waitForTimeout(300);
    await p.locator('#tbl-builtin tr[data-key=EventNo] .b-label').fill('Event ID');
    const opts = await p.locator('#tbl-add-pulled-key option').evaluateAll((os) => os.map((o) => o.value));
    if (!opts.includes('ID') || !opts.includes('Station')) throw new Error(opts.join('|'));
    await p.selectOption('#tbl-add-pulled-key', 'Station'); await p.click('#tbl-add-pulled'); await p.waitForTimeout(300);
    if (!/From Casts/.test(await p.textContent('#tbl-builtin tr[data-key=Station]'))) throw new Error('where');
    if (await p.locator('#tbl-builtin .b-req').count()) throw new Error('Mandatory on Events');
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=recordings] .tbl-name'); await p.waitForTimeout(300);
    await p.locator('#tbl-builtin tr[data-key=Notes] .b-label').fill('Comments');
    await p.click('#tbl-add-own'); await p.waitForTimeout(200);
    const last = p.locator('#tbl-builtin tbody tr').last();
    await last.locator('.b-key').fill('Quality'); await last.locator('.b-label').fill('Quality');
    await p.click('#tables-save'); await p.waitForTimeout(1200);
    if (await p.locator('#tables-problems').count()) throw new Error(await p.textContent('#tables-problems'));
    const t = (await boot()).config.tables.map((x) => x.key);
    if (t.join('|') !== 'events|recordings|other_events|casts') throw new Error(t.join('|'));
  });

  await step('a new survey: Events shows Event ID and Station; Recordings shows Comments and Quality', async () => {
    await api('/api/survey/start', { name: 'C70', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
    await api('/api/tab/casts/add', { prefill: { Station: 'S4' } });
    await p.reload(); await p.waitForTimeout(2500);
    await p.evaluate(() => wsr.showTab('events')); await p.waitForTimeout(400);
    const eh = await heads('events');
    if (!eh.includes('EventNo=Event ID') || !eh.includes('Station=Station')) throw new Error(eh.join(' '));
    if ((await p.textContent('#pane-events tbody tr:first-child td[data-key=Station]')).trim() !== 'S4') throw new Error('Station value');
    await p.evaluate(() => wsr.showTab('recordings')); await p.waitForTimeout(300);
    const rh = await heads('recordings');
    if (!rh.includes('Notes=Comments') || !rh.includes('Quality=Quality')) throw new Error(rh.join(' '));
  });

  await step('the Links button: only on tables with link columns', async () => {
    await p.evaluate(() => wsr.showTab('casts')); await p.waitForTimeout(200);
    if (await p.isVisible('#pane-casts .links-toggle')) throw new Error('Casts has no links');
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(200);
    if (await p.isVisible('#pane-sightings .links-toggle')) throw new Error('nothing links to sightings');
  });

  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
