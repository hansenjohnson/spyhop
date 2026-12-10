// 0.36.0: one folder per survey with a copy of its template; Save / Open Survey Package; a survey whose
// template differs from the current one.   Server: bash tests/ui/restart.sh fresh  (starts the survey "Survey")
const { chromium } = require('playwright');
const fs = require('fs');
const D = '/tmp/wsrdata/data';
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const ctx = await b.newContext({ viewport: { width: 1360, height: 860 }, acceptDownloads: true });
  const p = await ctx.newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 12).join(' / ')); await p.screenshot({ path: `/tmp/ui036_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const survey = () => p.evaluate(() => { wsr.showTab('survey'); return wsr.S.survey; });
  let pkgPath = '/tmp/ui036_pkg.zip';

  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '2' } });
  await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1' } });
  await p.waitForTimeout(600);

  await step('the survey has a folder of its own, with a copy of its template', async () => {
    const names = fs.readdirSync(`${D}/Survey`);
    for (const n of ['Survey_sightings.csv', 'Survey_effort.csv', 'Survey_metadata.csv', 'Survey_template.zip']) if (!names.includes(n)) throw new Error(names.join(','));
    if (fs.readdirSync(D).some((n) => /_sightings\.csv$/.test(n))) throw new Error('files at the top');
    await survey(); await p.waitForTimeout(400);
    const row = await p.locator('#survey-template-row').innerText();
    if (!/copy is kept with the survey/.test(row) || !/Same as the current template/.test(row)) throw new Error(row);
    if (await p.locator('#survey-template-note').count()) throw new Error('note shown');
    if (!/Survey/.test(await p.locator('#pane-survey tr:has(th:text-is("Folder"))').innerText())) throw new Error('folder row');
  });

  await step('Save Survey Package…: downloads <survey>.spyhop-survey.zip, also kept in the survey’s exports', async () => {
    await p.click('#btn-save-package');
    await p.locator('.modal #pkg-logs').check();
    const [dl] = await Promise.all([p.waitForEvent('download'), p.click('.modal button:has-text("Save")')]);
    if (dl.suggestedFilename() !== 'Survey.spyhop-survey.zip') throw new Error(dl.suggestedFilename());
    await dl.saveAs(pkgPath);
    await p.waitForSelector('.modal:has-text("Survey package saved")');
    await p.click('.modal button:has-text("Done")');
    if (!fs.existsSync(`${D}/Survey/exports/Survey.spyhop-survey.zip`)) throw new Error('not in exports');
    const head = fs.readFileSync(pkgPath).subarray(0, 2).toString();
    if (head !== 'PK') throw new Error('not a zip');
  });

  await step('a survey recorded with another template says so, and its template can be used again', async () => {
    await api('/api/survey/end', {}); await api('/api/survey/close', {});   // 0.92: the template is locked while it's open
    await p.waitForTimeout(500);
    const rows = await p.evaluate(() => wsr.S.config.lists.species);
    const r = await api('/api/config/list', { list: 'species', rows: rows.filter((x) => x.name !== 'Fin whale') });
    if (!r.ok) throw new Error(JSON.stringify(r));
    await api('/api/survey/open', { prefix: 'Survey' });
    await p.evaluate(() => wsr.reload()); await p.waitForTimeout(1200);
    await survey(); await p.waitForTimeout(300);
    const note = await p.locator('#survey-template-note').innerText();
    if (!/different template/.test(note) || !/species\.csv/.test(note)) throw new Error(note);
    if (!/Differs from the current template/.test(await p.locator('#survey-template-row').innerText())) throw new Error('row');
    await p.click('#btn-use-survey-template'); await p.waitForTimeout(400);
    await p.click('.modal button:has-text("Close and compare")'); await p.waitForTimeout(1500);   // 0.92
    if (await p.evaluate(() => wsr.utilTab) !== 'templates') throw new Error('not in Templates');
    const res = await p.locator('#tpl-result').innerText();
    if (!/recorded with/.test(res) || !/species\.csv/.test(res)) throw new Error(res.slice(0, 300));
    p.once('dialog', (d) => d.accept());
    await p.click('#btn-tpl-use'); await p.waitForTimeout(400);
    if (await p.locator('.modal button:has-text("Use it")').count()) await p.click('.modal button:has-text("Use it")');
    await p.waitForTimeout(1500);
    if (!(await p.evaluate(() => wsr.S.config.lists.species.some((x) => x.name === 'Fin whale')))) throw new Error('species not back');
    await api('/api/survey/open', { prefix: 'Survey' }); await p.waitForTimeout(800);
    await survey(); await p.waitForTimeout(300);
    if (await p.locator('#survey-template-note').count()) throw new Error('note still there');
  });

  await step('Open Survey Package…: the name is taken, so it opens under a new name (nothing overwritten)', async () => {
    const before = fs.readFileSync(`${D}/Survey/Survey_sightings.csv`, 'utf8');
    await survey(); await p.waitForTimeout(300);
    await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(400);     // 0.72: Survey → Saved
    const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#btn-open-package')]);
    await fc.setFiles(pkgPath);
    await p.waitForSelector('.modal:has-text("Open survey package?")');
    await p.click('.modal button:has-text("Open")');
    await p.waitForSelector('.modal:has-text("That name is taken")');
    if (await p.inputValue('.modal input[type=text]') !== 'Survey (2)') throw new Error('suggestion ' + await p.inputValue('.modal input[type=text]'));
    await p.click('.modal button:has-text("Open")'); await p.waitForTimeout(1800);
    const sv = await survey();
    if (sv?.prefix !== 'Survey (2)') throw new Error(JSON.stringify(sv?.prefix));
    if (await p.evaluate(() => wsr.S.tables.sightings.rows.map((r) => r.Species).join('|')) !== 'Fin whale|Humpback whale') throw new Error('rows');
    if (!fs.existsSync(`${D}/Survey (2)/Survey (2)_template.zip`)) throw new Error(fs.readdirSync(`${D}/Survey (2)`).join(','));
    if (fs.readFileSync(`${D}/Survey/Survey_sightings.csv`, 'utf8') !== before) throw new Error('original changed');
    await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(500);       // 0.72: the list is in Survey → Saved
    const names = await p.locator('#pane-saved .survey-list tbody td:first-child').allInnerTexts();
    if (!names.includes('Survey') || !names.includes('Survey (2)')) throw new Error(names.join(','));
  });

  await step('a file that isn’t a survey package is refused, with a reason', async () => {
    fs.copyFileSync(`${D}/Survey/Survey_template.zip`, '/tmp/ui036_template.zip');
    await p.evaluate(() => wsr.showTab('saved')); await p.waitForTimeout(400);     // 0.72: Survey → Saved
    const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#btn-open-package')]);
    await fc.setFiles('/tmp/ui036_template.zip');
    await p.waitForSelector('.modal:has-text("Open survey package?")');
    await p.click('.modal button:has-text("Open")');
    await p.waitForSelector('.toast:has-text("isn\'t a Spyhop survey package")', { timeout: 5000 });
  });

  await step('Delete Survey Data… removes the survey’s folder', async () => {
    await survey(); await p.waitForTimeout(300);
    await p.click('#pane-survey button:has-text("Delete Survey Data")');
    await p.click('.modal button:has-text("Continue")');
    await p.fill('.modal input[type=text]', 'Survey (2)');
    await p.click('.modal button:has-text("Delete everything")'); await p.waitForTimeout(1200);
    if (fs.existsSync(`${D}/Survey (2)`)) throw new Error('folder still there');
    if (!fs.existsSync(`${D}/Survey/Survey_sightings.csv`)) throw new Error('the other survey went too');
  });

  if (errs.length) { console.log('page errors:', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} FAILED` : 'all passed');
  await b.close();
  process.exit(fails ? 1 : 0);
})();
