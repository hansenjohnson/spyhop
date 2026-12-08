// 0.69.0: Sightings and Effort in Templates → Tables: rename (label only), switch features off (groups go
// together), Required, Effort's watch positions, columns of your own; the survey's tables follow; locked during a
// survey; Error check uses Required; Summary uses the watch positions; Back to the built-in columns.
// Server: bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui069_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const row = (key) => p.locator(`#tbl-builtin tr[data-key="${key}"]`);
  const heads = (tab) => p.locator(`#pane-${tab} thead th[data-key]`).evaluateAll((ths) => ths.map((t) => `${t.dataset.key}=${t.textContent.trim()}`));
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);

  await step('Sightings and Effort are in the Tables list; Sightings shows its columns by kind', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(400);
    const names = await p.locator('#pane-tablesconfig .tbl-item.builtin-tab .tbl-name').allTextContents();
    if (!/^Sightings/.test(names[0]) || !/^Effort/.test(names[1])) throw new Error(names.join('|'));
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings] .tbl-name'); await p.waitForTimeout(300);
    const kinds = await p.locator('#tbl-builtin tbody tr').evaluateAll((rs) => rs.map((r) => `${r.dataset.key}:${r.className.match(/kind-(\w+)/)[1]}`));
    if (!kinds.includes('Species:core') || !kinds.includes('Calves:feature') || kinds.some((k) => /^(RowID|Voice|Map|VesHdg):/.test(k))) throw new Error(kinds.join(' '));
    const on = row('Species').locator('.b-on');          // 0.88: a Required column's box is ticked and greyed
    if (!(await on.isChecked()) || !(await on.isDisabled())) throw new Error('core box not ticked and greyed');
  });

  await step('rename Species, Calves off, Bearing off takes Ref/Dist/Unit, IDrel not required, a column of our own', async () => {
    await row('Species').locator('.b-label').fill('Sp');
    await row('Calves').locator('.b-on').uncheck(); await p.waitForTimeout(150);
    await row('Bearing').locator('.b-on').uncheck(); await p.waitForTimeout(150);
    for (const k of ['BrgRef', 'Distance', 'DistUnit']) if (await row(k).locator('.b-on').isChecked()) throw new Error(`${k} still on`);
    await row('IDrel').locator('.b-blank').check();
    await p.click('#tbl-add-own'); await p.waitForTimeout(200);
    const last = p.locator('#tbl-builtin tbody tr').last();
    await last.locator('.b-key').fill('Depth'); await last.locator('.b-label').fill('Depth');
    await last.locator('select.tbl-type').selectOption('float'); await p.waitForTimeout(200);
    await p.locator('#tbl-builtin tbody tr').last().locator('.b-blank').uncheck();
    if (!/modified/.test(await p.textContent('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings]'))) throw new Error('not marked changed');
  });

  await step('Effort: remove Recorder, add a Bow watch position; Save', async () => {
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
    await row('Recorder').locator('button.danger').click(); await p.waitForTimeout(200);
    await p.click('#tbl-add-pos'); await p.waitForTimeout(200);
    const pos = p.locator('#tbl-builtin tbody tr.kind-position').last();
    await pos.locator('.b-key').fill('Bow'); await pos.locator('.b-label').fill('Bow');
    const ks = await p.locator('#tbl-builtin tbody tr.kind-position').evaluateAll((rs) => rs.map((r) => r.querySelector('.b-key')?.value || r.dataset.key));
    if (ks.join('|') !== 'Port|Starboard|Bow') throw new Error(ks.join('|'));
    await p.click('#tables-save'); await p.waitForTimeout(1200);
    if (await p.locator('#tables-problems').count()) throw new Error(await p.textContent('#tables-problems'));
    const t = (await boot()).config.tables;
    if (t.map((x) => x.key).join('|') !== 'sightings|effort|other_events') throw new Error(t.map((x) => x.key).join('|'));
    const s = t[0].columns;
    if (s.find((c) => c.key === 'Species').label !== 'Sp' || !s.find((c) => c.key === 'DistUnit').off || s.at(-1).key !== 'Depth' || !s.at(-1).required) throw new Error(JSON.stringify(s.slice(-2)));
  });

  await step('a new survey has those columns: Sp, no Calves or Bearing, Depth; Effort Port / Stbd / Bow', async () => {
    await api('/api/survey/start', { name: 'U69', meta: { platform_name: 'V', platform_type: 'Shipboard', organization: 'O', chief_scientist: 'C', chief_scientist_email: '' } });
    await p.reload(); await p.waitForTimeout(2500);
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
    const sh = await heads('sightings');
    if (!sh.includes('Species=Sp') || sh.some((h) => /^(Calves|Bearing|BrgRef|Distance|DistUnit)=/.test(h)) || !sh.includes('Depth=Depth')) throw new Error(sh.join(' '));
    await p.evaluate(() => wsr.showTab('effort')); await p.waitForTimeout(300);
    const eh = await heads('effort');
    if (eh.some((h) => /^Recorder=/.test(h)) || !eh.includes('Bow=Bow') || !eh.includes('Starboard=Stbd')) throw new Error(eh.join(' '));
  });

  await step('locked during the survey', async () => {
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=sightings] .tbl-name'); await p.waitForTimeout(300);
    if (!(await row('Calves').locator('.b-on').isDisabled()) || await p.locator('#tbl-add-own').count()) throw new Error('not locked');
  });

  await step('Error check: Depth required, IDrel not; Summary watch positions', async () => {
    const r = await api('/api/tab/sightings/add', { prefill: { Species: 'Humpback whale', Count: '1', NumConf: 'Exact', Observer: 'JS', Images: 'None' } });
    await api('/api/tab/effort/add', { prefill: { Effort: 'ON', Port: 'JS', Starboard: 'AB', Bow: 'CD' } });
    const q = (await api('/api/qc', {})).report;
    const mine = q.issues.filter((i) => i.row_id === r.row.RowID && i.check === 'Blank cells').map((i) => i.column);
    if (mine.join('|') !== 'Depth') throw new Error(mine.join('|'));
    await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(600);
    const th = await p.locator('#pane-summary table:has(th:has-text("Observer")) th').allTextContents();
    if (th.join('|') !== 'Observer|Port|Stbd|Bow|Total') throw new Error(th.join('|'));
  });

  await step('after the survey: Back to the built-in columns', async () => {
    await api('/api/survey/end', {}); await api('/api/survey/close', {}); await p.reload(); await p.waitForTimeout(2000);
    await p.evaluate(() => wsr.showTab('tablesconfig')); await p.waitForTimeout(300);
    await p.click('#pane-tablesconfig .tbl-item.builtin-tab[data-key=effort] .tbl-name'); await p.waitForTimeout(300);
    await p.click('#tbl-builtin-reset'); await p.waitForTimeout(200);
    await p.click('#tables-save'); await p.waitForTimeout(1200);
    const t = (await boot()).config.tables.map((x) => x.key);
    if (t.join('|') !== 'sightings|other_events') throw new Error(t.join('|'));
  });

  console.log(errs.length ? 'errs ' + errs.join(' / ') : 'no page errors');
  console.log(fails ? `${fails} FAILED` : 'ALL OK');
  await b.close();
})();
