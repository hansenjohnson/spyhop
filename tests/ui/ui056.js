// 0.56.0: AIS targets from the NMEA inputs (UDP 10110, the default input), the ais_nmea switch, new rows clear of the
// table's bottom edge, the Error check button before the first check (– counts, a click runs it), rules editable
// during a survey, no Sharing row in the Survey tab.
// Server: bash tests/ui/restart.sh fresh   (a survey is open)
const { chromium } = require('playwright');
const dgram = require('dgram');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui056_fail${fails}.png` }).catch(() => {}); } };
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

  await step('the inputs table has no tall tracker note', async () => {
    if (await p.locator('#pane-inputs .tracker-note').count()) throw new Error('note');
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

  await step('the Survey tab has no Sharing row', async () => {
    await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(500);
    const ths = await p.locator('#pane-survey th').allTextContents();
    if (ths.includes('Sharing')) throw new Error(ths.join(','));
    if (!ths.includes('Template')) throw new Error('rows?');
  });

  clearInterval(sender); sock.close();
  if (errs.length) { fails++; console.log('ERRORS', errs.slice(0, 5)); }
  console.log(fails ? `${fails} FAILED` : 'all ok');
  await b.close();
})();
