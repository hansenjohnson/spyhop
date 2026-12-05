// 0.80.0: minor edits. The Templates list's Description wraps; Settings → General → Audio switches audio recording
// off and on (Settings → Audio, the Audio table, Entry → Voice and the Record buttons go and come back); the default
// template's own events table is called Events; Settings → Inputs → Instrument columns: an instrument reading typed
// in on this computer is left blank with no mark; the NARWC POP template: Event log hidden, audio off, Photos list.
// Server: bash tests/ui/restart.sh fresh   (a survey is open, the simulator on)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui080_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('The default template’s events table is called Events; Settings → Audio is there', async () => {
    const tabs = await p.locator('#tabs button[data-tab]').evaluateAll((bs) => bs.filter((x) => !x.hidden).map((x) => x.firstChild.textContent));
    if (!tabs.includes('Events') || tabs.includes('Other events') || !tabs.includes('Audio')) throw new Error(tabs.join('|'));
    const subs = await p.locator('#subtabs button[data-group=config]').evaluateAll((bs) => bs.map((x) => x.firstChild.textContent));
    if (!subs.includes('Audio') || subs.includes('Voice')) throw new Error(subs.join('|'));
    if (!(await p.locator('#pane-sightings .rec-btn, #rec-sightings').count())) throw new Error('no Record button');
  });

  await step('Audio recording off: Settings → Audio, the Audio table, Entry and Record go; on again: back', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    const box = p.locator('#settings-audio');
    if (!(await box.isChecked())) throw new Error('not on by default');
    await box.uncheck(); await p.waitForTimeout(3000);
    if ((await boot()).config.settings.audio !== false) throw new Error('not saved');
    if (await p.locator('#tabs button[data-tab=recordings]').isVisible()) throw new Error('Audio tab shown');
    if (await p.locator('#subtabs button[data-tab=voicesettings]').count()) throw new Error('Settings → Audio still there');
    if (await p.locator('#util-tabs button[data-group=entry]').count()) throw new Error('Entry still there');
    if (await p.locator('#rec-sightings').count()) throw new Error('Record still there');
    const r = await api('/api/voice/start', { table: 'sightings' });
    if (!/Audio recording is off/.test(JSON.stringify(r))) throw new Error(JSON.stringify(r));
    await p.screenshot({ path: '/tmp/ui080_audio_off.png' });
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    await p.locator('#settings-audio').check(); await p.waitForTimeout(3000);
    if (!(await p.locator('#tabs button[data-tab=recordings]').isVisible()) || !(await p.locator('#subtabs button[data-tab=voicesettings]').count())) throw new Error('not back');
  });

  await step('Settings → Inputs → Instrument columns: Typed in leaves SST blank and unmarked', async () => {
    // an SST column on Effort (needs no survey: end and close it first)
    await api('/api/survey/end', {}); await api('/api/survey/close', {});
    const c = (await boot()).config;
    const eff = JSON.parse(JSON.stringify(c.table_builtins?.effort || { key: 'effort', builtin: true, columns: [] }));
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
    await p.click('#tbl-add-own'); await p.waitForTimeout(200);
    const last = p.locator('#tbl-builtin tbody tr').last();
    await last.locator('.b-key').fill('SST'); await last.locator('.b-label').fill('SST');
    await last.locator('select.tbl-type').selectOption('instrument'); await p.waitForTimeout(300);
    await p.locator('#tbl-builtin tbody tr').last().locator('select.tbl-fill').selectOption('water_temp'); await p.waitForTimeout(300);
    await p.click('#tables-save'); await p.waitForTimeout(1500);
    await p.reload(); await p.waitForTimeout(2500);
    await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(600);
    const tr = p.locator('#inst-columns-table tr[data-fill=water_temp]');
    if (!/Effort: SST \(°C\)/.test(await tr.innerText())) throw new Error(await tr.innerText());
    await tr.locator('select.inst-col-how').selectOption('typed'); await p.waitForTimeout(800);
    if (JSON.stringify((await boot()).config.settings.fill_manual) !== '["water_temp"]') throw new Error('not saved');
    await p.screenshot({ path: '/tmp/ui080_inputs.png' });
    await api('/api/survey/start', { name: 'M1', meta: { platform_type: 'Shipboard' } }); await p.waitForTimeout(3500);
    const r = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } })).row;
    if (r.SST !== '' || /[in]=SST/.test(r.Voice || '')) throw new Error(JSON.stringify([r.SST, r.Voice]));
    await p.evaluate(() => wsr.showTab('inputs')); await p.waitForTimeout(600);
    await p.locator('#inst-columns-table tr[data-fill=water_temp] select.inst-col-how').selectOption('nmea'); await p.waitForTimeout(800);
    const r2 = (await api('/api/tab/effort/add', { prefill: { Effort: 'ON' } })).row;
    if (!/^\d/.test(r2.SST) || !/i=SST/.test(r2.Voice)) throw new Error(JSON.stringify([r2.SST, r2.Voice]));
  });

  await step('The NARWC POP template: Event log hidden, audio off, Photos without Cine; the Description wraps', async () => {
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2500);
    fs.mkdirSync('/tmp/wsrdata/templates/saved', { recursive: true });
    fs.copyFileSync(path.join(__dirname, '..', 'data', 'narwc', 'narwc-pop.spyhop-template.zip'), '/tmp/wsrdata/templates/saved/narwc-pop.spyhop-template.zip');
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1200);
    const desc = p.locator('#tpl-list tr[data-template^="narwc-pop"] td.tpl-desc');
    const w = await desc.evaluate((td) => td.getBoundingClientRect().width);
    const tw = await p.locator('#tpl-list').evaluate((t) => t.getBoundingClientRect().width);
    const pw = await p.locator('#pane-templates').evaluate((t) => t.getBoundingClientRect().width);
    if (w > 520 || tw > pw + 2) throw new Error(`desc ${w}px, table ${tw}px, pane ${pw}px`);
    await p.screenshot({ path: '/tmp/ui080_templates.png' });
    const chk = await api('/api/templates/check', { template: 'narwc-pop.spyhop-template.zip' });
    if (!chk.ok) throw new Error(JSON.stringify(chk).slice(0, 300));
    await api('/api/templates/use', { token: chk.token });
    await p.reload(); await p.waitForTimeout(2500);
    const s = (await boot()).config;
    if (s.settings.event_log !== 'hide' || s.settings.audio !== false) throw new Error(JSON.stringify([s.settings.event_log, s.settings.audio]));
    if (s.lists.photos.map((r) => r.name).join('|') !== 'None|Photos|Video|Photos and video') throw new Error(s.lists.photos.map((r) => r.name).join('|'));
    if (await p.locator('#tabs button[data-tab=events]').isVisible() || await p.locator('#tabs button[data-tab=recordings]').isVisible()) throw new Error('Event log or Audio shown');
    if ((s.rules || []).length !== 8) throw new Error('rules ' + (s.rules || []).length);
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
