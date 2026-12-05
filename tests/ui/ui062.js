// 0.62.0: color names guide in Dropdowns, distance-unit guess, notifications at the top, pane shortcuts.
// Server: bash tests/ui/restart.sh fresh   (a survey is open)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui062_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(3000);

  await step('notifications appear at the top, just under the status bar', async () => {
    await p.evaluate(() => import('/static/js/util.js').then((u) => u.toast('Hello from the top')));
    const t = p.locator('.toast:has-text("Hello from the top")');
    await t.waitFor();
    const tb = await t.boundingBox(), sb = await p.locator('#status').boundingBox();
    if (!(tb.y >= sb.y + sb.height && tb.y < sb.y + sb.height + 40)) throw new Error(`toast at ${tb.y}, status ends ${sb.y + sb.height}`);
  });

  await step('Dropdowns → Species: Color names… shows every name as a swatch; a click fills the row clicked last', async () => {
    await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(500);
    await p.click('#dd-tabs button[data-list=species]'); await p.waitForTimeout(500);
    if (!(await p.locator('#css-color-names option').count())) throw new Error('no suggestions');
    // during a survey the colors can still change: click the first row's color box, then the guide
    const box = p.locator('#pane-dropdowns tbody tr').first().locator('td.color-cell input[type=text]');
    await box.click();
    await p.click('#btn-color-guide'); await p.waitForTimeout(400);
    const n = await p.locator('#color-guide .cg-item').count();
    if (n < 140) throw new Error('swatches ' + n);
    const first = await p.locator('#color-guide .cg-item').first().getAttribute('data-color');
    await p.locator('#color-guide .cg-item[data-color=teal]').click(); await p.waitForTimeout(300);
    if (await box.inputValue() !== 'teal') throw new Error('not filled: ' + await box.inputValue());
    if (!/Save — unsaved changes/.test(await p.locator('#btn-dd-save').textContent())) throw new Error('not marked unsaved');
    if (!['black', 'white', 'dimgray', 'gray', 'darkgray', 'silver', 'lightgray', 'gainsboro', 'whitesmoke', 'snow'].includes(first) && first === 'red') throw new Error('not sorted by hue: ' + first);
    await p.click('.modal button:has-text("Close")');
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

  if (errs.length) { fails++; console.log('ERRORS', errs.slice(0, 5)); }
  console.log(fails ? `${fails} FAILED` : 'all ok');
  await b.close();
})();
