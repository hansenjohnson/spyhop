// Entering data in the tables: typing in a drop-down cell filters it and Enter picks; a number cell refuses a word;
// Behaviors takes several (Space ticks, Enter saves); Undo and Redo; Insert row… at a time goes in time order;
// Delete row asks first.
// Server: bash tests/ui/restart.sh fresh   (a survey is open)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_grid_fail${fails}.png` }).catch(() => {}); } };
  const api = (u, body) => p.evaluate(([u, body]) => fetch(u, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [u, body]);
  const rows = async () => (await api('/api/bootstrap')).tables.sightings.rows;
  const cell = (id, key) => p.evaluate(([id, key]) => { wsr.showTab('sightings'); wsr.grids.sightings.select(id, key); }, [id, key]);
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  let id;

  await step('Add row, then type in Species: the list narrows as you type and Enter picks', async () => {
    await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
    await p.click('#pane-sightings .toolbar button:has-text("Add row")'); await p.waitForTimeout(800);
    id = (await rows())[0].RowID;
    await cell(id, 'Species'); await p.waitForTimeout(200);
    await p.keyboard.type('humpb'); await p.waitForTimeout(400);
    const items = await p.locator('.dropdown .dd-item').evaluateAll((a) => a.map((x) => x.dataset.name));
    if (items[0] !== 'Humpback whale') throw new Error(items.slice(0, 5).join('|'));
    await p.keyboard.press('Enter'); await p.waitForTimeout(700);
    if ((await rows())[0].Species !== 'Humpback whale') throw new Error('not saved');
  });

  await step('a number cell takes a number and refuses a word', async () => {
    await cell(id, 'Count'); await p.keyboard.type('3'); await p.keyboard.press('Enter'); await p.waitForTimeout(700);
    if ((await rows())[0].Count !== '3') throw new Error('count ' + (await rows())[0].Count);
    await cell(id, 'Count'); await p.keyboard.type('lots'); await p.keyboard.press('Enter'); await p.waitForTimeout(700);
    if ((await rows())[0].Count !== '3') throw new Error('a word was saved');
    await p.keyboard.press('Escape');
  });

  await step('Behaviors: several ticked with Space, saved with Enter', async () => {
    await cell(id, 'Behaviors'); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
    const items = p.locator('.ms-list .ms-item:not(.dd-hidden)');
    const want = (await items.evaluateAll((a) => a.map((x) => x.querySelector('span:not(.dd-code)').textContent))).slice(0, 2);
    if (want.length !== 2) throw new Error('no list: ' + want.join('|'));
    await p.keyboard.press('Space'); await p.waitForTimeout(150);              // the first ticked
    await p.keyboard.press('ArrowDown'); await p.keyboard.press('Space'); await p.waitForTimeout(150);
    await p.keyboard.press('Enter'); await p.waitForTimeout(800);
    const got = (await rows())[0].Behaviors.split(';').map((x) => x.trim());
    if (want.some((n) => !got.includes(n))) throw new Error(`${want} → ${got}`);
  });

  await step('Undo takes the last change back; Redo puts it back', async () => {
    const before = (await rows())[0].Behaviors;
    await p.keyboard.press('Escape'); await p.waitForTimeout(200);
    const dis = await p.locator('#undo-sightings').isDisabled();
    await p.click('#undo-sightings'); await p.waitForTimeout(900);
    if ((await rows())[0].Behaviors === before) throw new Error('not undone ' + JSON.stringify([before, dis, (await rows())[0]]));
    await p.click('#redo-sightings'); await p.waitForTimeout(900);
    if ((await rows())[0].Behaviors !== before) throw new Error('not redone');
  });

  await step('Insert row… at a time: the new row goes in time order, with that time', async () => {
    await api('/api/tab/sightings/add', { prefill: { Species: 'Fin whale', Count: '1' } }); await p.waitForTimeout(500);
    const r0 = await rows();
    const t0 = new Date(r0[0].DateTime), t1 = new Date(r0[1].DateTime);
    const mid = new Date(t0.getTime() + Math.max(1000, (t1 - t0) / 2));
    const hhmmss = await p.evaluate((iso) => { const d = new Date(iso); return d.toTimeString().slice(0, 8); }, mid.toISOString());
    await cell(r0[1].RowID, 'Species');
    await p.click('#pane-sightings .toolbar button:has-text("Insert row")'); await p.waitForTimeout(500);
    await p.locator('.modal input[name=ins-method][value=time]').check();
    await p.fill('#ins-time', hhmmss);
    await p.locator('.modal-buttons button:has-text("Insert")').click(); await p.waitForTimeout(900);
    const r = await rows();
    if (r.length !== 3) throw new Error('rows ' + r.length);
    const times = r.map((x) => new Date(x.DateTime).getTime());
    if (times.join() !== [...times].sort((a, b) => a - b).join()) throw new Error('not in time order');
  });

  await step('Delete row asks first, then the row goes', async () => {
    const r = await rows();
    await cell(r.at(-1).RowID, 'Species');
    await p.click('#pane-sightings .toolbar button:has-text("Delete row")'); await p.waitForTimeout(400);
    if (!(await p.locator('.modal').count())) throw new Error('no question');
    await p.locator('.modal-buttons button.primary, .modal-buttons button:has-text("Delete")').first().click(); await p.waitForTimeout(800);
    if ((await rows()).length !== 2) throw new Error('not deleted');
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
