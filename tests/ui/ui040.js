// 0.40.0: a template's data part and preferences, color-only list changes during a survey, Other in every list.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui040_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const dd = async (list) => { await p.evaluate((l) => { wsr.ddTab = l; wsr.showTab('dropdowns'); wsr.renderDropdowns(); }, list); await p.waitForTimeout(400); };

  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('every open list ends with Other, which can’t be renamed or removed', async () => {
    for (const l of ['species', 'event_types', 'behaviors', 'crew', 'effort', 'cues', 'reticles']) {     // 0.75: the coded lists are closed (no Other)
      await dd(l);
      const names = await p.locator('#pane-dropdowns table.dd-edit tbody input[data-col=name]').evaluateAll((xs) => xs.map((x) => x.value));
      if (!names.includes('Other')) throw new Error(`${l}: ${names.join(',')}`);
      const row = p.locator('#pane-dropdowns table.dd-edit tbody tr', { has: p.locator('input[data-col=name][value="Other"]') });
      if (await row.locator('input[data-col=name]').isEnabled() || await row.locator('button.danger-outline').isEnabled()) throw new Error(`${l}: Other editable`);
    }
  });

  await step('save a template; then change a list, a shortcut and the distance unit', async () => {
    await api('/api/templates/save', { by: 'HJ', notes: 'first', name: 'Team' });
    const w = await p.evaluate(() => wsr.S.config.lists.weather.map((r) => ({ name: r.name })));
    w.splice(1, 0, { name: 'Smoke' });
    const r = await api('/api/config/list', { list: 'weather', rows: w });
    if (r.error) throw new Error(r.error);
    await api('/api/settings', { updates: { distance_unit: 'km' } });
    await p.waitForTimeout(800);
  });

  await step('during a survey only colors can change in Dropdowns', async () => {
    await api('/api/survey/start', { name: 'Parts', meta: {} }); await p.waitForTimeout(1500);
    await dd('species');
    if (!/locked while a survey is open/.test(await p.locator('#dd-locked').innerText())) throw new Error('banner');
    const first = p.locator('#pane-dropdowns table.dd-edit tbody tr').first();
    if (await first.locator('input[data-col=name]').isEnabled()) throw new Error('name editable');
    const cs = first.locator('.color-cell .color-select');          // 0.86: the color chooser
    if (!await cs.isEnabled()) throw new Error('color locked');
    await cs.click(); await p.fill('.color-pop .cs-find', 'olive'); await p.keyboard.press('Enter');
    await p.click('#btn-dd-save'); await p.waitForTimeout(900);
    const c = await p.evaluate(() => wsr.S.config.lists.species[0].color);
    if (c !== 'olive') throw new Error(c);
    const bad = await api('/api/config/list', { list: 'species', rows: [{ name: 'New whale' }, ...await p.evaluate(() => wsr.S.config.lists.species)] });
    if (!/locked while a survey is open/.test(JSON.stringify(bad))) throw new Error(JSON.stringify(bad));
  });

  await step('the Survey tab doesn’t call the template different for preferences or colors', async () => {
    await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(800);
    const note = p.locator('#survey-template-note');
    if (await note.count() && /species/.test(await note.innerText())) throw new Error(await note.innerText());
  });

  await step('Other is offered, and the Error check no longer lists the rows that use it (0.84)', async () => {
    await api('/api/tab/sightings/add', { prefill: { Species: 'Other', Count: '1', Notes: 'a beaked whale?' } });
    await api('/api/tab/effort/add', { prefill: { Effort: 'ON', Weather: 'Other' } });
    await p.evaluate(() => wsr.showTab('qc')); await p.waitForTimeout(500);
    await p.click('#pane-qc button:has-text("Run")'); await p.waitForTimeout(2000);
    const t = await p.locator('#pane-qc').innerText();
    if (/a placeholder/.test(t)) throw new Error(t.slice(0, 600));
  });

  await step('after the survey, the whole template can be used', async () => {
    await api('/api/survey/end', {}); await p.waitForTimeout(1200);
    await api("/api/survey/close", {}); await p.waitForTimeout(1200);
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(1000);
    await p.locator('#templates tr[data-template="Team.spyhop-template.zip"]').locator('.tpl-use').click(); await p.waitForTimeout(1500);
    if (await p.locator('table.tpl-parts tr.tpl-waits').count()) throw new Error('still waits');
    await p.click('#btn-tpl-use'); await p.waitForTimeout(400);
    await p.click('.modal button:has-text("Use it")'); await p.waitForTimeout(1800);
    const w = await p.evaluate(() => wsr.S.config.lists.weather.map((r) => r.name));
    if (w.includes('Smoke')) throw new Error(w.join(','));
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 8)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
