// 0.95.0: the template is only the data and the team's protocol, in a Template tab of its own (Current, Data
// collection, Dropdowns, Tables, Rules, Resights, Exports, Shortcuts); Survey is Current and Saved; settings are this
// computer's (changing them doesn't change the template); while a survey is open only the data tabs are locked.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui095_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => p.evaluate(() => fetch('/api/bootstrap').then((r) => r.json()));
  const wait = (ms) => p.waitForTimeout(ms);
  const texts = (g) => p.locator(`#subtabs button[data-group=${g}]`).allTextContents();
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('Survey · Template · Settings · Tools, and what each holds', async () => {
    const top = await p.locator('#util-tabs button').allTextContents();
    if (top.join('|') !== 'Survey|Template|Settings|Tools') throw new Error(top.join('|'));
    if ((await texts('srv')).join('|') !== 'Current|Saved') throw new Error((await texts('srv')).join('|'));
    const tpl = (await texts('tpl')).join('|');
    if (tpl !== 'Current|Online|Configuration|Shortcuts|Dropdowns|Tables|Rules|Resights|Reports') throw new Error(tpl);      // 0.96
    if ((await texts('config')).includes('Shortcuts') || (await texts('tools')).includes('Rules') || (await texts('tools')).includes('Reports')) throw new Error('left behind');
    await p.click('#util-tabs button[data-group=tpl]'); await wait(500);
    if (!(await p.locator('#pane-templates.active').count())) throw new Error('Template opens Current');
    await p.locator('#util-pane').screenshot({ path: '/tmp/ui095_template_tab.png' });
  });

  await step('Changing a setting doesn’t change the template; a template setting does', async () => {
    const s0 = await api('/api/templates/save', { name: 'Team', by: 'T', notes: 'first', changed: 'all' });
    if (!s0.ok) throw new Error(JSON.stringify(s0));
    const st = async () => (await api('/api/templates')).status;
    if (!(await st()).saved) throw new Error('not saved');
    await api('/api/settings', { updates: { latlon_format: 'DD', timezone: 'UTC', distance_unit: 'km', observer_altitude: 500, reminders: [{ name: 'Watch change', every: 45 }] } });
    await api('/api/display', { updates: { marker_radius: '12' } }).catch(() => null);
    const a = await st();
    if (!a.saved || a.modified) throw new Error('settings changed the template: ' + JSON.stringify(a));
    await api('/api/settings', { updates: { resight_combine: { species: 'first' } } });
    const c = await st();
    if (c.saved || !c.modified) throw new Error('a template setting didn’t: ' + JSON.stringify(c));
  });

  await api('/api/survey/start', { name: 'S95', meta: { platform_type: 'Shipboard', platform_name: 'V' } });
  await wait(2500);

  await step('While a survey is open: 🔒 only on the data tabs; Rules, Resights’ combining rules, Reports and Shortcuts change', async () => {
    const locked = await p.locator('#subtabs button.locked').evaluateAll((bs) => bs.map((x) => x.dataset.tab));
    if (locked.join('|') !== 'templates|tplonline|datacollection|dropdowns|tablesconfig') throw new Error(locked.join('|'));
    if (await p.locator('#util-tabs button.locked').count()) throw new Error('the Template tab is marked');
    await p.evaluate(() => wsr.showTab('tplresights')); await wait(800);
    if (!(await p.locator('#settings-link-resights').isDisabled()) || (await p.locator('#links-resights-locked').count())) throw new Error('links not locked, or a lock note (0.98: none)');
    await p.selectOption('#rs-rule-species', 'latest'); await wait(1000);
    if ((await boot()).config.settings.resight_combine?.species !== 'latest') throw new Error('combining rules not saved');
    await p.locator('#pane-tplresights').screenshot({ path: '/tmp/ui095_resights.png' });
    await p.evaluate(() => wsr.showTab('datacollection')); await wait(500);       // 0.96: Configuration, locked
    if (!(await p.locator('#all-species').isDisabled()) || !(await p.locator('#export-tool-narwc').isDisabled())) throw new Error('Configuration not locked');
    const bad = await api('/api/settings', { updates: { link_resights: true } });
    if (bad.ok || !/locked while a survey is open/.test(bad.error)) throw new Error(JSON.stringify(bad));
    await p.evaluate(() => wsr.showTab('rules')); await wait(400);
    if (await p.locator('#btn-rules-add').isDisabled()) throw new Error('rules locked');
    await p.evaluate(() => wsr.showTab('shortcuts')); await wait(400);
    if (!(await p.locator('#pane-shortcuts').isVisible())) throw new Error('no Shortcuts');
  });

  await step('Settings → General: no links to resights (a pointer to Template → Resights), no export tools', async () => {
    await p.evaluate(() => wsr.showTab('settings')); await wait(500);
    if (await p.locator('#pane-settings #settings-link-resights').count()) throw new Error('still in General');
    if (!/Template → Resights/.test(await p.locator('#pane-settings').innerText())) throw new Error('no pointer');
    if (await p.locator('#pane-settings #export-tool-narwc').count()) throw new Error('export tools in General');
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
