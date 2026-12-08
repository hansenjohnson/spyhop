// A survey's life through the window: Start New Survey… (details, the Start row, tracking), a sighting, End Survey…
// (the End row, ended), Close Survey…, Survey → Saved (Open it again), Delete Survey Data… (two confirmations).
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh   (no survey; the simulator on)
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_survey_fail${fails}.png` }).catch(() => {}); } };
  const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
  const boot = () => api('/api/bootstrap');
  const modalBtn = async (re) => { await p.locator('.modal-buttons button').filter({ hasText: re }).first().click(); await p.waitForTimeout(700); };
  const status = () => p.locator('#status').innerText();
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('no survey open: the status bar says so; Start New Survey… asks for the name and details', async () => {
    if (!/No survey open/i.test(await status())) throw new Error(await status());
    await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
    await p.locator('#pane-survey button:has-text("Start New Survey…")').first().click(); await p.waitForTimeout(800);
    if (await p.locator('.modal-buttons button:has-text("Start without saving")').count()) await modalBtn(/Start without saving/);
    await p.locator('.modal .stack input[type=text]').fill('Day 1');
    const form = p.locator('.modal .meta-form');
    await form.locator('label[data-meta=platform_name] input').fill('R/V Test');
    await form.locator('label[data-meta=platform_type] select').selectOption('Shipboard');
    await form.locator('label[data-meta=organization] input').fill('Test org');
    await form.locator('label[data-meta=chief_scientist] input').fill('A. Person');
    await modalBtn(/^Start$/);
    for (let i = 0; i < 3 && !(await boot()).survey; i++) {          // the GPS and clock checks, if they ask
      const go = p.locator('.modal-buttons button').filter({ hasText: /Start anyway|Continue|Start/ });
      if (await go.count()) await go.first().click();
      await p.waitForTimeout(1200);
    }
    const s = await boot();
    if (s.survey?.prefix !== 'Day 1' || !s.survey.active) throw new Error(JSON.stringify(s.survey));
    if (s.tables.effort.rows[0]?.Effort !== 'Start') throw new Error('no Start row');
    if (!/Survey: Day 1/.test(await status()) || !/Tracking/.test(await status())) throw new Error(await status());
  });

  await step('Add row in Sightings makes a numbered sighting at the vessel’s position', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
    await p.click('#pane-sightings .toolbar button:has-text("Add row")'); await p.waitForTimeout(800);
    const r = (await boot()).tables.sightings.rows;
    if (r.length !== 1 || r[0].SightNo !== '1' || !r[0].PlatformLat || !r[0].PlatformLon) throw new Error(JSON.stringify(r));
  });

  await step('End Survey…: an End row, the survey ended (no new rows), tracking off', async () => {
    await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
    await p.click('#pane-survey button:has-text("End Survey…")'); await p.waitForTimeout(400);
    await modalBtn(/End survey/);
    const s = await boot();
    if (s.tables.effort.rows.at(-1).Effort !== 'End' || s.survey.active) throw new Error(JSON.stringify(s.survey));
    if (!/ended/.test(await status())) throw new Error(await status());
    const r = await api('/api/tab/sightings/add', {});
    if (r.ok !== false) throw new Error('a row was added to an ended survey');
  });

  await step('Close Survey…, then Survey → Saved lists it; Open brings it back', async () => {
    await p.click('#pane-survey button:has-text("Close Survey…")'); await p.waitForTimeout(400);
    await modalBtn(/Close survey/);
    if ((await boot()).survey) throw new Error('still open');
    await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(600);
    const row = p.locator('#pane-saved .survey-list tbody tr', { hasText: 'Day 1' });
    if (!(await row.count())) throw new Error(await p.locator('#pane-saved').innerText());
    await row.locator('button:has-text("Open")').click(); await p.waitForTimeout(1500);
    if ((await boot()).survey?.prefix !== 'Day 1') throw new Error('not opened');
  });

  await step('Delete Survey Data…: two confirmations (the name typed), then the folder is gone', async () => {
    await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(400);
    await p.click('#pane-survey button:has-text("Delete Survey Data…")'); await p.waitForTimeout(400);
    await p.locator('.modal-buttons button.primary, .modal-buttons button.danger').first().click(); await p.waitForTimeout(500);
    await p.locator('.modal input').fill('Day 1');
    await modalBtn(/Delete everything/); await p.waitForTimeout(800);
    if ((await boot()).survey) throw new Error('still open');
    if (fs.existsSync('/tmp/wsrdata/data/Day 1/Day 1_sightings.csv')) throw new Error('files still there');
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
