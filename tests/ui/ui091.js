// 0.91.0: no NARWC template check. With NARWC export settings and a behavior that has no code, saving Survey →
// Dropdowns gives no warning and Start New Survey starts without a "NARWC gaps" dialog.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui091_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('A behavior with no code: saved with no warning', async () => {
    const s = await api('/api/settings', { updates: { narwc_export: { format: 'auto' }, export_tools: ['narwc'] } });
    if (!s.ok || (s.warnings || []).length) throw new Error(JSON.stringify(s).slice(0, 300));
    const rows = (await boot()).config.lists.behaviors.map((r) => ({ ...r }));
    const fs = rows.find((x) => x.name === 'First surfacing') || rows[0]; fs.code = '';
    const r = await api('/api/config/list', { list: 'behaviors', rows });
    if (!r.ok || (r.warnings || []).length) throw new Error(JSON.stringify(r).slice(0, 300));
    if ((await p.evaluate(() => fetch('/api/narwc/template', { method: 'POST', body: '{}' }).then((r) => r.status))) !== 404) throw new Error('the template check route is still there');
  });

  await step('Start New Survey: no NARWC gaps dialog', async () => {
    p.evaluate(() => { wsr.newSurvey(); }); await p.waitForTimeout(900);
    if (await p.locator('#tpl-start-prompt').count()) { await p.click('.modal button:has-text("Start without saving")'); await p.waitForTimeout(800); }
    await p.fill('.modal input[type=text] >> nth=0', 'S91');
    await p.click('.modal button:has-text("Start")'); await p.waitForTimeout(1500);
    for (let i = 0; i < 3 && !(await boot()).survey; i++) {
      if (await p.locator('#narwc-start-gaps').count()) throw new Error('NARWC gaps dialog');
      const btn = p.locator('.modal button').filter({ hasText: /Start anyway|Continue|Start without/ }).first();
      if (await btn.count()) { await btn.click(); await p.waitForTimeout(1000); } else break;
    }
    if (!(await boot()).survey) throw new Error('not started: ' + await p.locator('.modal').innerText().catch(() => ''));
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
