// The version shown (status bar badge, Settings → About) is the repository's (spyhop/__init__.py), and the survey
// details record it. Nothing to update by hand when the version changes.
// Server: bash tests/ui/restart.sh fresh   (a survey is open)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
(async () => {
  const version = fs.readFileSync(path.join(__dirname, '..', '..', 'spyhop', '__init__.py'), 'utf8').match(/__version__ = "([^"]+)"/)[1];
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  p.setDefaultTimeout(8000);
  const errs = []; p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  let fails = 0;
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui_about_fail${fails}.png` }).catch(() => {}); } };
  await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2500);

  await step(`the status bar and About say Spyhop ${version}`, async () => {
    const badge = (await p.locator('#sf-version').innerText()).trim();
    if (badge !== `Spyhop ${version}`) throw new Error(badge);
    await p.click('#sf-version'); await p.waitForTimeout(600);
    if (!(await p.locator('#pane-about').isVisible()) || !(await p.locator('#pane-about').innerText()).includes(version)) throw new Error('About');
  });

  await step('the survey details record the version it was started with', async () => {
    const m = fs.readFileSync('/tmp/wsrdata/data/Survey/Survey_metadata.csv', 'utf8');
    if (!new RegExp(`spyhop_version_created,[^,]*,${version.replace(/\./g, '\\.')}`).test(m)) throw new Error(m.slice(0, 400));
  });

  if (errs.length) { console.log('ERRORS', errs.slice(0, 5).join(' | ')); fails++; }
  console.log(fails ? `${fails} failed` : 'all passed');
  await b.close();
})();
