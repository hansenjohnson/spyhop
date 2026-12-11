// 0.96.0: Template tab order (Current, Online, Configuration, Shortcuts, …, Reports, NARWC); Template → Current's
// description behind its ?; Template → Online (official templates and a web address); Configuration (was Data
// collection) with Monitoring all species and the Export tools switch; Reports in the template again; no Tools → NARWC.
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui096_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const wait = (ms) => p.waitForTimeout(ms);
  const texts = (g) => p.locator(`#subtabs button[data-group=${g}]`).allTextContents();
  await p.goto('http://127.0.0.1:8765/'); await wait(2500);

  await step('Template’s tabs in order; Reports moved from Tools; NARWC only once switched on', async () => {
    const tpl = (await texts('tpl')).join('|');
    if (tpl !== 'Current|Online|Configuration|Shortcuts|Dropdowns|Tables|Rules|Resights|Reports') throw new Error(tpl);
    const tools = await texts('tools');
    if (tools.includes('Reports') || tools.includes('NARWC')) throw new Error(tools.join('|'));
    await p.evaluate(() => wsr.showTab('datacollection')); await wait(400);
    if ((await p.locator('#pane-datacollection h3').first().innerText()).trim() !== 'Configuration') throw new Error('title');
    for (const id of ['#tracking_interval, #pane-datacollection input[type=number]', '#all-species', '#export-tool-narwc', '#altitude-unit'])
      if (!(await p.locator(id).count())) throw new Error('missing ' + id);
    await p.check('#export-tool-narwc'); await wait(1800);
    if ((await texts('tpl')).at(-1) !== 'NARWC') throw new Error((await texts('tpl')).join('|'));
    await p.locator('#util-pane').screenshot({ path: '/tmp/ui096_configuration.png' });
  });

  await step('Template → Current: the description behind ?; Online holds the official templates and a web address', async () => {
    await p.evaluate(() => wsr.showTab('templates')); await wait(1200);
    const vis = await p.locator('#pane-templates > section > p').allInnerTexts();
    if (vis.some((t) => /A template is your team’s data collection/.test(t))) throw new Error('description in the open');
    const help = await p.evaluate(() => [...document.querySelectorAll('#pane-templates .help-btn')].map((x) => x._help?.textContent || '').join(' '));
    if (!/A template is your team’s data collection/.test(help)) throw new Error('no ? with the description');
    if (await p.locator('#pane-templates #tpl-url').count()) throw new Error('web address still in Current');
    await p.evaluate(() => wsr.showTab('tplonline')); await wait(1200);
    if (!(await p.locator('#pane-tplonline #tpl-url').count()) || !(await p.locator('#pane-tplonline #tpl-official-head').count())) throw new Error('Online');
    await p.locator('#pane-tplonline').screenshot({ path: '/tmp/ui096_online.png' });
  });

  await step('Saved reports are in the template again: saving one makes the template differ', async () => {
    const s0 = await api('/api/templates/save', { name: 'Team', by: 'T', notes: 'first', changed: 'all' });
    if (!s0.ok) throw new Error(JSON.stringify(s0));
    if (!(await api('/api/templates')).status.saved) throw new Error('not saved');
    await p.evaluate(() => wsr.showTab('reports')); await wait(600);
    if (!(await p.locator('#pane-reports').isVisible())) throw new Error('no Reports pane');
    const r = await api('/api/reports/save', { spec: { name: 'Fins', table: 'sightings', codes: ['FIWH'], columns: ['time'] } });
    if (!r.ok) throw new Error(JSON.stringify(r).slice(0, 200));
    const st = (await api('/api/templates')).status;
    if (st.saved || !st.modified) throw new Error(JSON.stringify(st));
  });

  if (errs.length) { console.log('console errors:', errs.slice(0, 5)); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
