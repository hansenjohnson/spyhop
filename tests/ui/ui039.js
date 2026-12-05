// 0.39.0: the Effort list (status, definition, color), help behind ? buttons, the Guide's contents,
// the Routes page (start point, two sections, no right-click start), tab bars that don't scroll.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh   (with the simulator, for a vessel position)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui039_fail${fails}.png` }).catch(() => {}); } };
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

  await step('Settings → General: the trackline has no color choices any more', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(500);
    const heads = await p.locator('table.track-style').first().locator('thead th').allInnerTexts();
    if (heads.join('|') !== '|Show|Width (px)|Line') throw new Error(heads.join('|'));
    if (await p.locator('table.track-style').first().locator('input[type=color]').count()) throw new Error('color input');
  });

  await step('help text sits behind ? buttons: hover shows it, click keeps it, Esc closes', async () => {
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

  await step('Routes: Saved Routes then Create New Route, Save at the bottom, a start point for manual routes', async () => {
    await p.evaluate(() => wsr.showTab('route')); await p.waitForTimeout(800);
    const order = await p.locator('#pane-route h2').allInnerTexts();
    if (order.map((x) => x.replace(/\?$/, '').trim()).join('|') !== 'Saved Routes|Create New Route') throw new Error(order.join('|'));
    const secs = await p.locator('#route-create > section > h3').allInnerTexts();
    if (!/^Save/.test(secs.at(-1))) throw new Error(secs.join('|'));
    if (await p.locator('input[name=plan-start]').count()) throw new Error('start radio still there');
    if (!await p.locator('#pane-route .route-fixed').isVisible()) throw new Error('no start point for manual');
    await p.click('#route-pick-start'); await p.waitForTimeout(300);
    await p.evaluate(() => wsr.map.map.fire('click', { latlng: L.latLng(41.5, -70.5) })); await p.waitForTimeout(500);
    let pts = await p.evaluate(() => wsr.planner.state.manual.points);
    if (pts.length !== 1 || pts[0][0] !== 41.5) throw new Error(JSON.stringify(pts));
    await p.evaluate(() => wsr.planner.state.manual.points.push([41.6, -70.4]));
    await p.click('#route-vessel-start'); await p.waitForTimeout(500);
    pts = await p.evaluate(() => wsr.planner.state.manual.points);
    const v = await p.evaluate(() => [wsr.S.vessel.lat, wsr.S.vessel.lon]);
    if (pts.length !== 2 || Math.abs(pts[0][0] - v[0]) > 0.01 || pts[1][0] !== 41.6) throw new Error(JSON.stringify(pts));
    if (!/^41/.test(await p.locator('#pane-route .route-fixed input').first().inputValue())) throw new Error('lat box');
    await p.locator('#pane-route input[name=plan-mode][value=systematic]').check(); await p.waitForTimeout(400);
    const sys = await p.evaluate(() => wsr.planner.state.sys.start);
    if (!sys || Math.abs(sys[0] - v[0]) > 0.01) throw new Error('start not carried to systematic ' + JSON.stringify(sys));
    await p.screenshot({ path: '/tmp/ui039_route.png', fullPage: false });
  });

  await step('the map’s right-click menu has no “Start route here”', async () => {
    const box = await p.locator('#map').boundingBox();
    await p.mouse.click(box.x + box.width / 2, box.y + box.height / 2, { button: 'right' }); await p.waitForTimeout(300);
    const t = await p.locator('.ctx-menu').innerText();
    if (/Start route here/.test(t) || !/Add sighting here/.test(t)) throw new Error(t);
    await p.keyboard.press('Escape'); await p.mouse.click(box.x + 20, box.y + box.height - 20); await p.waitForTimeout(200);
  });

  await step('the tab bars don’t scroll up and down', async () => {
    const r = await p.evaluate(() => [...document.querySelectorAll('.pane-tabs')].map((x) => [x.id, x.scrollHeight - x.clientHeight, getComputedStyle(x).overflowY]));
    if (r.some(([, d, o]) => d > 0 && o !== 'hidden')) throw new Error(JSON.stringify(r));
    for (const id of r.map(([i]) => i).filter(Boolean)) {
      await p.locator(`#${id}`).hover();
      await p.mouse.wheel(0, 200); await p.waitForTimeout(150);
      const st = await p.evaluate((i) => document.getElementById(i).scrollTop, id);
      if (st) throw new Error(`${id} scrolled ${st}`);
    }
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
