// 0.75.0: NARWC-coded lists in Template → Dropdowns (label, code, definition, value; groups, Shown, find), the
// Leg_ID of Effort entries, long-list drop-downs (group headings, hidden entries found by typing their code), the
// Behaviors picker's groups and Show all, Cloud and Animal heading columns (Transect off), the new survey details,
// and a template's name and version with the "modified" mark.
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui075_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await api('/api/survey/end', {}); await p.waitForTimeout(800); await api('/api/survey/close', {}); await p.waitForTimeout(800);   // 0.92: the template is locked while it's open

  await step('Dropdowns: the coded lists are there; Species has Label, Code, Group, Scientific name, Shown; no database named', async () => {
    await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(500);
    for (const k of ['count_precision', 'id_reliability', 'photos', 'sea_state', 'cloud', 'glare']) {
      if (!(await p.locator(`#dd-tabs [data-list=${k}]`).count())) throw new Error('no pill ' + k);
    }
    await p.click('#dd-tabs [data-list=species]'); await p.waitForTimeout(300);
    const h = (await p.locator('#pane-dropdowns thead th').allInnerTexts()).filter(Boolean);
    if (h.join('|') !== 'Label|Code|Definition|Group|Scientific name|Shown|Color') throw new Error(h.join('|'));
    if (/NARWC/.test(await p.locator('#pane-dropdowns').innerText())) throw new Error('names a database');    // the shipped default is neutral
    if (await p.locator('#pane-dropdowns tbody input[data-col=shown]').count() !== 32) throw new Error('shown boxes');
  });

  await step('Find by code; Hide these; Save: the hidden entries keep their place; codes may repeat', async () => {
    await p.fill('#dd-search', 'de-'); await p.waitForTimeout(300);
    const vis = await p.locator('#pane-dropdowns tbody tr:not(.dd-filtered) input[data-col=name]').evaluateAll((a) => a.map((i) => i.value));
    if (vis.join('|') !== 'Fishing gear - recovered|Marine debris') throw new Error(vis.join('|'));
    if (!/2 of 32/.test(await p.locator('.dd-tools').innerText())) throw new Error('count');
    await p.click('#btn-dd-hide-all'); await p.waitForTimeout(200);
    await p.fill('#dd-search', ''); await p.waitForTimeout(200);
    const gear = p.locator('#pane-dropdowns tbody tr').filter({ has: p.locator('input[data-col=name][value="Fishing gear - reported"]') });
    await gear.locator('input[data-col=code]').fill('DE-G');                      // the same code as "recovered"
    await p.click('#btn-dd-save'); await p.waitForTimeout(800);
    const sp = (await boot()).config.lists.species;
    const hid = sp.filter((r) => r.shown === 'no').map((r) => r.name);
    if (hid.join('|') !== 'Fishing gear - recovered|Marine debris') throw new Error(hid.join('|'));
    if (sp.filter((r) => r.code === 'DE-G').length !== 2) throw new Error('shared code refused');
    await p.screenshot({ path: '/tmp/ui075_species.png' });
  });

  await step('Effort list: a Code per entry, written in (0.81); Sea state has a Value column', async () => {
    await p.click('#dd-tabs [data-list=effort]'); await p.waitForTimeout(300);
    const codes = await p.locator('#pane-dropdowns tbody input[data-col=code]').evaluateAll((a) => a.map((x) => x.value));
    if (codes[0] !== '0' || codes[2] !== '2') throw new Error(JSON.stringify(codes));
    await p.locator('#pane-dropdowns tbody input[data-col=code]').nth(1).fill('3');
    await p.click('#btn-dd-save'); await p.waitForTimeout(700);
    if ((await boot()).config.lists.effort[1].code !== '3') throw new Error('not saved');
    await p.click('#dd-tabs [data-list=sea_state]'); await p.waitForTimeout(300);
    const h = (await p.locator('#pane-dropdowns thead th').allInnerTexts()).filter(Boolean);
    if (h.join('|') !== 'Label|Code|Value|Definition') throw new Error(h.join('|'));
    await p.locator('#pane-dropdowns tbody input[data-col=value]').first().fill('x');
    if (!(await p.locator('#pane-dropdowns tbody input[data-col=value].invalid').count())) throw new Error('bad value not marked');
    await p.click('#btn-dd-revert');
  });

  await step('New survey: no database codes among the survey details (0.77); Cloud and AnHead columns, Transect off', async () => {
    const keys = JSON.stringify((await boot()).schema.survey_meta);
    if (/platform_code|ddsource|idsource|contact_address/.test(keys) || !/platform_type/.test(keys)) throw new Error(keys);
    const sch = (await boot()).schema.tabs;
    const ek = sch.effort.columns.map((c) => c.key), sk = sch.sightings.columns.map((c) => c.key);
    if (!ek.includes('Cloud') || ek.includes('Transect') || !sk.includes('AnHead')) throw new Error(ek.join(',') + ' / ' + sk.join(','));
  });

  await step('Template: save with a name and version; shown in Templates; a list change marks it modified', async () => {
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(800);
    await p.click('#tpl-save-new'); await p.waitForTimeout(500);
    await p.fill('#tpl-name', 'NARWC POP'); await p.fill('#tpl-id-version', '1.0');
    await p.fill('#tpl-by', 'HJ'); await p.fill('#tpl-notes', 'first');
    await p.click('.modal button:has-text("Save the template")'); await p.waitForTimeout(1500);
    let t = await p.locator('#tpl-identity').innerText();
    if (!/NARWC POP 1\.0/.test(t) || await p.locator('#tpl-modified').count()) throw new Error(t);
    if (!/NARWC POP 1\.0/.test(await p.locator('#tpl-list').innerText())) throw new Error('list');
    const cl = (await boot()).config.lists.cloud.slice(0, 4);
    await api('/api/config/list', { list: 'cloud', rows: cl });
    await p.evaluate(() => wsr.loadTemplates()); await p.waitForTimeout(1200);
    t = await p.locator('#tpl-identity').innerText();
    if (!(await p.locator('#tpl-modified').count()) || !/modified/.test(t)) throw new Error(t);
    await p.screenshot({ path: '/tmp/ui075_templates.png' });
  });

  await step('Survey started: the template name and version (modified) recorded; Survey details fields', async () => {
    await api('/api/survey/start', { name: 'N2', meta: { platform_type: 'Shipboard' } }); await p.waitForTimeout(1200);
    await p.evaluate(() => wsr.showTab('survey')); await p.waitForTimeout(600);
    const txt = await p.locator('#pane-survey').innerText();
    if (!/NARWC POP 1\.0 \(modified\)/.test(txt)) throw new Error(txt.slice(0, 400));
    for (const l of ['Platform code', 'DDSOURCE', 'IDSOURCE', 'Contact address']) if (txt.includes(l)) throw new Error('still ' + l);
  });

  await step('Species drop-down: group headings; hidden entries left out but found by their code', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
    await api('/api/tab/sightings/add', {}); await p.waitForTimeout(600);
    const td = p.locator('#pane-sightings tbody tr:last-child td[data-key="Species"]');
    await td.click(); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
    const heads = await p.locator('.dropdown .dd-group').allInnerTexts();
    if (!heads.map((h) => h.toLowerCase()).includes('large whales') || heads.length < 6) throw new Error(heads.join('|'));
    const names = await p.locator('.dropdown .dd-item').evaluateAll((a) => a.map((n) => n.dataset.name));
    if (names.includes('Marine debris')) throw new Error('hidden shown');
    await p.keyboard.type('de-u'); await p.waitForTimeout(300);
    const first = p.locator('.dropdown .dd-item').first();
    if ((await first.getAttribute('data-name')) !== 'Marine debris' || !/not shown/.test(await first.innerText())) throw new Error(await first.innerText());
    await p.screenshot({ path: '/tmp/ui075_dropdown.png' });
    await p.keyboard.press('Enter'); await p.waitForTimeout(600);
    if ((await p.evaluate(() => wsr.S.tables.sightings.rows.at(-1).Species)) !== 'Marine debris') throw new Error('not saved');
  });

  await step('Prec, IDrel, Photos and AnHead pick from their lists', async () => {
    const r = await api('/api/tab/sightings/add', { prefill: { Species: 'HUWH', Count: '3', NumConf: 'at least', IDrel: '3', Images: 'photos', AnHead: '225' } });
    const row = r.row;
    if ([row.Species, row.NumConf, row.IDrel, row.Images, row.AnHead].join('|') !== 'Humpback whale|At least|Definite|Photos|225') throw new Error(JSON.stringify(row));
    const bad = await api('/api/tab/sightings/edit', { id: row.RowID, updates: { Images: 'Drone' } });
    if (!bad.error) throw new Error('Drone accepted');
  });

  await step('During a survey: Shown can change, codes can’t', async () => {
    await p.evaluate(() => wsr.showTab('dropdowns')); await p.waitForTimeout(400);
    await p.click('#dd-tabs [data-list=behaviors]'); await p.waitForTimeout(300);
    if (!/Only the groups and the Shown ticks can be changed/.test(await p.locator('#dd-locked').innerText())) throw new Error(await p.locator('#dd-locked').innerText());
    if (await p.locator('#pane-dropdowns tbody input[data-col=code]').first().isEnabled()) throw new Error('code editable');
    const row = p.locator('#pane-dropdowns tbody tr').filter({ has: p.locator('input[data-col=name][value="Skim feed"]') });
    await row.locator('input[data-col=shown]').uncheck();
    await p.click('#btn-dd-save'); await p.waitForTimeout(800);
    if ((await boot()).config.lists.behaviors.find((x) => x.name === 'Skim feed').shown !== 'no') throw new Error('not saved');
  });

  await step('Behaviors picker: group headings, the hidden one left out until Show all', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(400);
    const td = p.locator('#pane-sightings tbody tr:last-child td[data-key="Behaviors"]');
    await td.click(); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
    const heads = await p.locator('.modal .dd-group').allInnerTexts();
    if (!heads.map((h) => h.toLowerCase()).includes('feeding')) throw new Error(heads.join('|'));
    let names = await p.locator('.modal .ms-item input').evaluateAll((a) => a.map((i) => i.value));
    if (names.includes('Skim feed')) throw new Error('hidden listed');
    await p.click('#ms-show-all'); await p.waitForTimeout(200);
    names = await p.locator('.modal .ms-item input').evaluateAll((a) => a.map((i) => i.value));
    if (!names.includes('Skim feed')) throw new Error('not after Show all');
    await p.locator('.modal .ms-item').filter({ hasText: 'Skim feed' }).click();
    await p.screenshot({ path: '/tmp/ui075_behaviors.png' });
    await p.keyboard.press('Enter'); await p.waitForTimeout(600);
    if ((await p.evaluate(() => wsr.S.tables.sightings.rows.at(-1).Behaviors)) !== 'Skim feed') throw new Error('not saved');
  });

  await step('Effort: Cloud and the WX weather list; Summary lists cloud', async () => {
    const r = await api('/api/tab/effort/add', { prefill: { Effort: 'ON', SeaState: '2.5', Cloud: 'Broken', Weather: 'Drizzle', Visibility: '5 nm' } });
    if (r.row.Cloud !== 'Broken' || r.row.SeaState !== '2.5') throw new Error(JSON.stringify(r.row));
    await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(800);
    if (!/Cloud\s+Broken/.test(await p.locator('#pane-summary').innerText())) throw new Error('summary');
  });

  console.log(errs.length ? 'ERRORS: ' + errs.join(' | ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
