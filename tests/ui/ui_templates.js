// Templates (rebuilt 0.83, replacing ui014, ui022 and ui028): Save as a new template (name, version, description,
// notes); the list shows it in use; a change to a list makes it "modified" and offers Update; Select shows what using
// it would change (observers.csv); Use it (with a backup) puts the saved lists back; the backup can be restored.
// Templates can't be used during a survey (ui057).
// Server: NOSURVEY=1 bash tests/ui/restart.sh fresh
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_templates_fail${fails}.png` }).catch(() => {}); } };
  const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
  const boot = () => api('/api/bootstrap');
  const observers = async () => (await boot()).config.lists.observers.map((o) => o.name);
  const teamRow = () => p.locator('#tpl-list tr', { hasText: 'Team' });
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step('Save as a new template: name, version, description and notes; it’s listed, in use', async () => {
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(800);
    await p.click('#tpl-save-new'); await p.waitForTimeout(500);
    await p.fill('#tpl-name', 'Team'); await p.fill('#tpl-id-name', 'Team survey'); await p.fill('#tpl-id-version', '1.0');
    await p.fill('#tpl-id-description', 'Our ship surveys.');
    await p.fill('#tpl-by', 'HJ'); await p.fill('#tpl-notes', 'first');
    await p.click('.modal button:has-text("Save the template")'); await p.waitForTimeout(1500);
    const t = await teamRow().innerText();
    if (!/Our ship surveys/.test(t) || !/first/.test(t)) throw new Error(t);
    if (!/Team survey 1\.0/.test(await p.locator('#tpl-identity').innerText()) || await p.locator('#tpl-modified').count()) throw new Error('identity');
  });

  await step('a list changed: the template in use is modified, and Update Team… is offered', async () => {
    const obs = (await boot()).config.lists.observers.map((o) => ({ ...o }));
    obs.splice(0, 0, { name: 'ZZ', full_name: 'Zed Zed' });
    const r = await api('/api/config/list', { list: 'observers', rows: obs });
    if (r.ok === false) throw new Error(JSON.stringify(r));
    await p.evaluate(() => wsr.loadTemplates()); await p.waitForTimeout(1200);
    if (!(await p.locator('#tpl-modified').count())) throw new Error('not marked modified');
    if (!/Update Team/.test(await p.locator('#tpl-update').innerText())) throw new Error('no Update');
  });

  await step('Select shows what using it would change (observers.csv); Use it with a backup puts it back', async () => {
    await teamRow().locator('.tpl-use').click(); await p.waitForTimeout(1500);
    const changed = await p.locator('#tpl-result table.tpl-parts tr', { hasText: 'observers.csv' }).innerText();
    if (!/observers\.csv/.test(changed)) throw new Error('observers not listed');
    if (!(await p.locator('#tpl-backup').isChecked())) throw new Error('backup not offered');
    await p.click('#btn-tpl-use'); await p.waitForTimeout(500);
    await p.locator('.modal-buttons button.primary').first().click().catch(() => {}); await p.waitForTimeout(1800);
    if ((await observers()).includes('ZZ')) throw new Error('not put back');
  });

  await step('the backup restores what was there before', async () => {
    await p.evaluate(() => wsr.showTab('templates')); await p.waitForTimeout(800);
    const r = await api('/api/templates');
    const list = r.backups || r.items || r;
    const name = Array.isArray(list) ? (list[0]?.name || list[0]) : null;
    if (!name) throw new Error('no backup: ' + JSON.stringify(r).slice(0, 200));
    const chk = await api('/api/templates/check', { backup: name });
    if (!chk.ok) throw new Error(JSON.stringify(chk).slice(0, 200));
    await api('/api/templates/use', { token: chk.token });
    if (!(await observers()).includes('ZZ')) throw new Error('not restored');
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
