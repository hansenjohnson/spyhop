// 0.63.0 (rebuilt 0.83): Tools → Reminders and the battery warnings. Weather is there by default and counts from
// the last Effort row; a reminder of our own every minute, shown in the status bar, falls due (a message), and a
// click on it there marks it done; the battery: unplugged and low warnings from a fake reading.
// Server: bash tests/ui/restart.sh fresh   (a survey is open)
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[034]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui063_fail${fails}.png` }).catch(() => {}); } };
  const api = (path, body) => p.evaluate(([path, body]) => fetch(path, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [path, body]);
  const boot = () => api('/api/bootstrap');
  const BAT = '/tmp/spyhop_bat.json';
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);
  await p.evaluate(() => { window._toasts = []; new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => window._toasts.push(n.textContent)))).observe(document.getElementById('toasts'), { childList: true }); });
  const toasts = () => p.evaluate(() => window._toasts.join(' | '));

  await step('Tools → Reminders: Weather every 30 min, counted from the last Effort row, not in the status bar', async () => {
    await p.evaluate(() => wsr.showTab('reminders')); await p.waitForTimeout(500);
    const rows = await p.locator('#reminder-table tbody tr').evaluateAll((rs) => rs.map((r) => r.dataset.id));
    if (rows.join('|') !== 'weather') throw new Error(rows.join('|'));
    const tr = p.locator('#reminder-table tbody tr[data-id=weather]');
    if (await tr.locator('input[type=number]').inputValue() !== '30') throw new Error('every');
    if (!/\d\d:\d\d \(/.test(await tr.locator('.rem-next').innerText())) throw new Error('next ' + await tr.locator('.rem-next').innerText());
    if ((await p.locator('#sf-remind').innerText()).trim()) throw new Error('in the status bar');
  });

  await step('+ Add a reminder: every minute, in the status bar; it counts down there', async () => {
    await p.click('#btn-add-reminder'); await p.waitForTimeout(800);
    const list = (await boot()).config.settings.reminders;
    if (list.length !== 2) throw new Error(JSON.stringify(list));
    const id = list[1].id;
    const tr = p.locator(`#reminder-table tbody tr[data-id="${id}"]`);
    await tr.locator('input[type=number]').fill('1'); await tr.locator('input[type=number]').dispatchEvent('change'); await p.waitForTimeout(600);
    await tr.locator('input.rem-bar').check(); await p.waitForTimeout(800);
    const r = (await boot()).config.settings.reminders[1];
    if (r.every !== 1 || !r.bar) throw new Error(JSON.stringify(r));
    const bar = await p.locator(`#sf-remind .rem[data-id="${id}"]`).innerText();
    if (!/\d/.test(bar)) throw new Error('status bar: ' + bar);
  });

  await step('it falls due: DUE in the status bar, a message; a click there marks it done and the count starts again', async () => {
    const id = (await boot()).config.settings.reminders[1].id;
    const rem = p.locator(`#sf-remind .rem[data-id="${id}"]`);
    for (let i = 0; i < 40 && !(await rem.getAttribute('class')).includes('late'); i++) await p.waitForTimeout(2000);
    if (!/DUE/.test(await rem.innerText())) throw new Error('not due: ' + await rem.innerText());
    if (!/is due/.test(await toasts())) throw new Error('no message: ' + await toasts());
    await rem.click(); await p.waitForTimeout(1200);
    if (!(await boot()).config.settings.reminder_done?.[id]) throw new Error('not marked done');
    if (/DUE/.test(await p.locator(`#sf-remind .rem[data-id="${id}"]`).innerText())) throw new Error('still due');
  });

  await step('battery: unplugged, then low: a message each, and Tools → Reminders says the level', async () => {
    fs.writeFileSync(BAT, JSON.stringify({ percent: 50, plugged: true })); await p.waitForTimeout(3500);
    fs.writeFileSync(BAT, JSON.stringify({ percent: 50, plugged: false })); await p.waitForTimeout(3500);
    if (!/is unplugged: running on battery \(50%\)/.test(await toasts())) throw new Error('no unplugged message: ' + await toasts());
    fs.writeFileSync(BAT, JSON.stringify({ percent: 15, plugged: false })); await p.waitForTimeout(3500);
    if (!/battery is low: 15%/.test(await toasts())) throw new Error('no low message: ' + await toasts());
    if (!/15%, on battery/.test(await p.locator('#battery-now').innerText())) throw new Error(await p.locator('#battery-now').innerText());
    fs.writeFileSync(BAT, JSON.stringify({ percent: 16, plugged: true })); await p.waitForTimeout(3500);
    if (!/plugged in/.test(await p.locator('#battery-now').innerText())) throw new Error('not plugged in');
    fs.unlinkSync(BAT);
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
