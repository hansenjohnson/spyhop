// 0.33.0: three panes: map + Survey/Tools/Settings on top, the data tables across the bottom;
// resize, minimize, maximize, remembered on this computer.   Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui033_fail${fails}.png` }).catch(() => {}); } };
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

  if (errs.length) { console.log('ERRORS', errs.join('\n')); fails++; }
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
