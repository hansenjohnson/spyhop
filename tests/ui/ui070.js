// 0.70.0: trusted devices enter data. A laptop window (8765) and a "tablet" (8766): the tablet asks from its status
// bar, the laptop approves it (Events), the tablet adds an Other events row but can't touch Sightings; the laptop
// changes it to Full (the tablet reloads, adds a sighting, sees the Survey pane unlocked); removed → view only.
// Server: bash tests/ui/restart.sh fresh  (a survey open)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const lctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const vctx = await b.newContext({ viewport: { width: 1280, height: 820 } });
  const L = await lctx.newPage(), V = await vctx.newPage();
  for (const p of [L, V]) p.setDefaultTimeout(8000);
  const errs = [];
  for (const [n, p] of [['laptop', L], ['tablet', V]]) {
    p.on('pageerror', (e) => errs.push(`${n} PAGEERR ${e.message}`));
    p.on('console', (m) => { if (m.type() === 'error' && !/40[0134]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(`${n} ${m.text()}`); });
  }
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await L.screenshot({ path: `/tmp/ui070_fail${fails}L.png` }).catch(() => {}); await V.screenshot({ path: `/tmp/ui070_fail${fails}V.png` }).catch(() => {}); } };
  const api = (path, body) => L.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const rows = async (t) => (await api('/api/bootstrap')).tables[t].rows;
  await L.goto('http://127.0.0.1:8765/'); await L.waitForTimeout(2500);
  await api('/api/settings', { updates: { sharing_enabled: true, viewer_port: 8766 } }); await L.waitForTimeout(1500);
  await V.goto('http://127.0.0.1:8766/'); await V.waitForTimeout(2500);

  await step('the tablet starts view only; its pill asks the laptop', async () => {
    if ((await V.textContent('#sf-viewer')).trim() !== 'View only') throw new Error(await V.textContent('#sf-viewer'));
    await V.evaluate(() => wsr.showTab('other_events')); await V.waitForTimeout(300);
    if (!(await V.locator('#pane-other_events .toolbar button.primary').isDisabled())) throw new Error('Add row enabled');
    await V.click('#sf-viewer'); await V.waitForTimeout(300);
    await V.fill('#device-ask-name', 'Back deck tablet');
    await V.click('.modal-buttons button:has-text("Ask the laptop")'); await V.waitForTimeout(1200);
  });

  await step('the laptop gets a prompt and approves it with Events access', async () => {
    const t = await L.locator('.modal').textContent();
    if (!/Back deck tablet/.test(t) || !/asks to add and edit data/.test(t)) throw new Error(t.slice(0, 200));
    if (await L.inputValue('#device-access') !== 'events') throw new Error('default access');
    await L.click('.modal-buttons button:has-text("Approve")'); await L.waitForTimeout(3500);   // the tablet reloads
    await L.evaluate(() => wsr.showTab('sharing')); await L.waitForTimeout(400);
    const tr = await L.locator('#sharing-trusted tbody tr').count();
    if (tr !== 1 || await L.inputValue('#sharing-trusted .dev-access') !== 'events') throw new Error('trusted list');
  });

  await step('Events: the tablet adds an Other events row; Sightings stays locked', async () => {
    await V.waitForTimeout(1500);
    const pill = (await V.textContent('#sf-viewer')).trim();
    if (pill !== 'Back deck tablet · Events') throw new Error(pill);
    await V.evaluate(() => wsr.showTab('other_events')); await V.waitForTimeout(300);
    await V.click('#pane-other_events .toolbar button.primary'); await V.waitForTimeout(1000);
    if ((await rows('other_events')).length !== 1) throw new Error('no row');
    await V.evaluate(() => wsr.showTab('sightings')); await V.waitForTimeout(300);
    if (!(await V.locator('#pane-sightings .toolbar button.primary').isDisabled())) throw new Error('sightings Add row enabled');
    const r = await V.evaluate(() => fetch('/api/tab/sightings/add', { method: 'POST', body: '{}' }).then((x) => x.status));
    if (r !== 403) throw new Error(`sightings add ${r}`);
  });

  await step('Full: the tablet reloads, adds a sighting, and its Survey pane is unlocked', async () => {
    await L.selectOption('#sharing-trusted .dev-access', 'full'); await L.waitForTimeout(3500);
    await V.waitForTimeout(1000);
    if (!/Full data entry/.test(await V.textContent('#sf-viewer'))) throw new Error(await V.textContent('#sf-viewer'));
    await V.evaluate(() => wsr.showTab('sightings')); await V.waitForTimeout(300);
    await V.click('#pane-sightings .toolbar button.primary'); await V.waitForTimeout(1000);
    if ((await rows('sightings')).length !== 1) throw new Error('no sighting');
    await V.evaluate(() => wsr.showTab('survey')); await V.waitForTimeout(400);
    if (!(await V.locator('#pane-survey input:not(.view-locked)').count())) throw new Error('survey still locked');
  });

  await step('removed: the tablet is view only again', async () => {
    L.once('dialog', (d) => d.accept());
    await L.click('#sharing-trusted button.danger'); await L.waitForTimeout(300);
    await L.click('.modal-buttons button:has-text("Remove")'); await L.waitForTimeout(3500);
    await V.waitForTimeout(1000);
    if ((await V.textContent('#sf-viewer')).trim() !== 'View only') throw new Error(await V.textContent('#sf-viewer'));
  });

  await api('/api/settings', { updates: { sharing_enabled: false } });
  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
