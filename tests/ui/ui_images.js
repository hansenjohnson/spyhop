// Images (0.101: photos and image files, one row each in the Images table; each part starts its own Spyhop).
// Server: parts (lib.js restarts Spyhop for each part)
const path = require('path');
const { run } = require('./lib');

const PIC = path.join(__dirname, '..', 'data', 'image_exif.jpg');
const PLAIN = path.join(__dirname, '..', 'data', 'image_plain.jpg');

function setup(p, T, tag) {
  p.setDefaultTimeout(8000);
  const errs = [];
  p.on('pageerror', (e) => errs.push('PAGEERR ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/40[0134]|204|50[24]|ERR_|Failed to load/.test(m.text())) errs.push(m.text()); });
  const step = async (name, fn) => { try { await fn(); console.log('ok   ', name); } catch (e) { T.fails++; console.log('FAIL ', name, e.message.split('\n').slice(0, 8).join(' / ')); await p.screenshot({ path: `/tmp/ui101${tag}_fail${T.fails}.png` }).catch(() => {}); } };
  const api = (pth, body) => p.evaluate(([pth, body]) => fetch(pth, body ? { method: 'POST', body: JSON.stringify(body) } : {}).then((r) => r.json()), [pth, body]);
  return { errs, step, api };
}

// a photo through the page's own file chooser (the camera's input), and the caption box
async function takePhoto(p, button, file, caption) {
  const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click(button)]);
  await fc.setFiles(file);
  await p.waitForSelector('#img-caption');
  if (caption) await p.fill('#img-caption', caption);
  await p.click('.modal-buttons button:has-text("Add")');
}

async function waitRows(api, n, t = 10000) {
  for (let i = 0; i < t / 250; i++) {
    const rows = (await api('/api/bootstrap')).tables.images.rows;
    if (rows.length >= n) return rows;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`no image row (wanted ${n})`);
}

run('images', [
  { name: 'Photos of a row, the Images table and its panel', server: '',
    fn: async ({ b, T }) => {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    const { errs, step, api } = setup(p, T, 'a');
    await p.goto('http://127.0.0.1:8765/'); await p.waitForTimeout(2000);

    await step('off by default: no Images tab; Settings → General → Images turns it on', async () => {
      if (await p.locator('#tabs button[data-tab=images]').isVisible()) throw new Error('Images tab shown');
      await p.evaluate(() => wsr.showTab('settings')); await p.waitForTimeout(400);
      await p.check('#settings-images'); await p.waitForTimeout(2500);
      if (!await p.locator('#tabs button[data-tab=images]').isVisible()) throw new Error('no Images tab');
      if (!await p.locator('#subtabs button[data-tab=imagesettings]').count()) throw new Error('no Settings → Images');
    });

    await step('📷 in Sightings: a photo of the selected sighting, with a caption', async () => {
      await api('/api/tab/sightings/add', { values: { Species: 'Fin whale', Count: '2' } }); await p.waitForTimeout(600);
      await p.evaluate(() => wsr.showTab('sightings')); await p.waitForTimeout(300);
      await p.click('#pane-sightings tbody tr:first-child td[data-key=Species]');
      await takePhoto(p, '#pane-sightings .img-row-btn', PIC, 'Dorsal fin, left side');
      const rows = await waitRows(api, 1);
      const r = rows[0];
      if (r.Row !== 'Sighting 1' || r.Caption !== 'Dorsal fin, left side' || r.TimeFrom !== 'laptop' || !r.PlatformLat) throw new Error(JSON.stringify(r));
      if (r.Camera !== 'TestCam Model 1') throw new Error('EXIF camera: ' + r.Camera);
      await p.waitForTimeout(600);
      if (!await p.locator('#pane-sightings .img-badge').count()) throw new Error('no 📷 on the sighting');
      if (await p.locator('#sf-images').isVisible()) throw new Error('queue pill still shown');
    });

    await step('Taken by in the box (the Crew list); remembered for the next photo; Camera time from the phone’s clock', async () => {
      const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#pane-sightings .img-row-btn')]);
      await fc.setFiles(PLAIN);                                     // no EXIF time, as from a phone's browser
      await p.waitForSelector('#img-taken-by');
      const opts = await p.locator('#img-taken-by option').allTextContents();
      if (!opts.includes('OBS2 · Observer 2')) throw new Error(opts.join(' | '));
      await p.selectOption('#img-taken-by', 'OBS2');
      await p.click('.modal-buttons button:has-text("Add")');
      const r = (await waitRows(api, 2))[1];
      if (r.TakenBy !== 'OBS2') throw new Error('Taken by ' + r.TakenBy);
      if (!/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d\d:\d\d$/.test(r.CaptureTime)) throw new Error('Camera time ' + r.CaptureTime);
      const [fc2] = await Promise.all([p.waitForEvent('filechooser'), p.click('#pane-sightings .img-row-btn')]);
      await fc2.setFiles(PLAIN);
      await p.waitForSelector('#img-taken-by');
      if (await p.inputValue('#img-taken-by') !== 'OBS2') throw new Error('not remembered');
      await p.click('.modal-buttons button:has-text("Cancel")'); await p.waitForTimeout(300);
      // the extra photo is taken out again, so the steps after see one image
      await api('/api/tab/images/delete', { id: r.RowID }); await p.waitForTimeout(600);
    });

    await step('the Images table: a thumbnail; a click only selects (0.122); ⓘ opens its panel; full size with Esc to close', async () => {
      await p.evaluate(() => wsr.showTab('images')); await p.waitForTimeout(600);
      const w = await p.locator('#pane-images img.img-thumb').evaluate((i) => i.complete && i.naturalWidth);
      if (!(w > 0)) throw new Error('thumbnail not loaded');
      const heads = (await p.locator('#pane-images thead th').allTextContents()).map((x) => x.trim());
      if (!heads.includes('Link') || heads.includes('Row')) throw new Error(heads.join('|'));
      await p.click('#pane-images tbody tr:first-child td[data-key=Caption]'); await p.waitForTimeout(600);
      if (await p.locator('#img-panel').count()) throw new Error('a click opened the panel');
      await p.click('#pane-images tbody tr:first-child .row-inspect'); await p.waitForTimeout(600);
      if (!await p.locator('#img-panel').isVisible()) throw new Error('no panel');
      if (!/Go to Sighting 1/.test(await p.textContent('#img-goto'))) throw new Error(await p.textContent('#img-goto'));
      await p.click('#img-open'); await p.waitForTimeout(500);
      const lw = await p.locator('#img-lightbox img').evaluate((i) => i.naturalWidth);
      if (!(lw > 300)) throw new Error('full size not loaded');
      await p.keyboard.press('Escape'); await p.waitForTimeout(200);
      if (await p.locator('#img-lightbox').count()) throw new Error('lightbox still open');
    });

    await step('Change link… to no row; Go to row comes back after linking again', async () => {
      await p.click('#img-relink'); await p.waitForSelector('#img-relink-to');
      await p.selectOption('#img-relink-to', ''); await p.click('.modal-buttons button:has-text("Change")'); await p.waitForTimeout(800);
      let r = (await api('/api/bootstrap')).tables.images.rows[0];
      if (r.Row !== '' || r.LinkedTab !== '') throw new Error(JSON.stringify(r));
      if (await p.locator('#img-goto').count()) throw new Error('Go to still there');
      await p.click('#img-relink'); await p.waitForSelector('#img-relink-to');
      const v = await p.locator('#img-relink-to option').nth(1).getAttribute('value');
      await p.selectOption('#img-relink-to', v); await p.click('.modal-buttons button:has-text("Change")'); await p.waitForTimeout(800);
      r = (await api('/api/bootstrap')).tables.images.rows[0];
      if (r.Row !== 'Sighting 1') throw new Error(JSON.stringify(r));
    });

    await step('Link edited in its cell (0.122): pick from the list, type a name, clear it', async () => {
      await p.click('#img-panel button[title=Close]').catch(() => {}); await p.waitForTimeout(300);
      const cell = '#pane-images tbody tr:first-child td[data-key=Row]';
      await p.dblclick(cell); await p.waitForSelector('.dropdown .dd-item');
      const names = await p.locator('.dropdown .dd-item').evaluateAll((l) => l.map((x) => x.dataset.name));
      if (!names.includes('Sighting 1') || !names.includes('')) throw new Error(names.join('|'));
      await p.locator('.dropdown .dd-item[data-name=""]').click(); await p.waitForTimeout(800);
      let r = (await api('/api/bootstrap')).tables.images.rows[0];
      if (r.Row !== '' || r.LinkedTab !== '') throw new Error(JSON.stringify(r));
      await p.click(cell); await p.keyboard.type('sighting 1'); await p.keyboard.press('Enter'); await p.waitForTimeout(800);
      r = (await api('/api/bootstrap')).tables.images.rows[0];
      if (r.Row !== 'Sighting 1' || r.LinkedTab !== 'sightings') throw new Error(JSON.stringify(r));
      if (await p.locator('#img-panel').count()) throw new Error('editing opened the panel');
      await p.keyboard.press('Escape');
    });

    await step('Add files…: an image file takes its EXIF time; Delete and Undo', async () => {
      const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#img-add')]);
      await fc.setFiles(PLAIN);
      await p.waitForSelector('#img-caption'); await p.click('.modal-buttons button:has-text("Add")');
      const rows = await waitRows(api, 2);
      if (rows[1].TimeFrom !== 'file' || rows[1].Status !== 'time from file date') throw new Error(JSON.stringify(rows[1]));
      await p.waitForTimeout(500);
      await p.click('#pane-images tbody tr:nth-child(2) .row-inspect'); await p.waitForTimeout(300);
      await p.click('#img-delete'); await p.click('.modal-buttons button:has-text("Delete")'); await p.waitForTimeout(800);
      if ((await api('/api/bootstrap')).tables.images.rows.length !== 1) throw new Error('not deleted');
      await p.click('#undo-images'); await p.waitForTimeout(800);
      const back = (await api('/api/bootstrap')).tables.images.rows;
      if (back.length !== 2) throw new Error('undo');
      const st = await p.evaluate((f) => fetch(`/api/images/file/${encodeURIComponent(f)}`).then((r) => r.status), back[1].File);
      if (st !== 200) throw new Error('file not back: ' + st);
    });

    await step('the map (0.122): Map off for new images; ticking it shows the image (its layer comes on); Settings → Images, the Summary', async () => {
      const on = await p.evaluate(() => wsr.map.map.hasLayer(wsr.map.markerLayers.images));
      if (on) throw new Error('Images layer on');
      const rows = (await api('/api/bootstrap')).tables.images.rows;
      if (rows.some((r) => r.Map !== '0')) throw new Error('Map ticked: ' + rows.map((r) => r.Map));
      await p.evaluate(() => wsr.showTab('images')); await p.waitForTimeout(400);
      await p.click('#pane-images tbody tr:first-child td[data-key=Map]'); await p.keyboard.press('Space'); await p.waitForTimeout(1000);
      if ((await api('/api/bootstrap')).tables.images.rows[0].Map !== '1') throw new Error('Map not ticked');
      if (!await p.evaluate(() => wsr.map.map.hasLayer(wsr.map.markerLayers.images))) throw new Error('layer not on');
      if ((await p.locator('.img-marker').count()) !== 1) throw new Error('camera pins: ' + await p.locator('.img-marker').count());
      await p.evaluate(() => wsr.showTab('imagesettings')); await p.waitForTimeout(800);
      if (!/2 images in this survey/.test(await p.textContent('#img-disk'))) throw new Error(await p.textContent('#img-disk'));
      await p.check('input[name=img-size][value=medium]'); await p.waitForTimeout(600);
      if ((await api('/api/bootstrap')).config.settings.images_size !== 'medium') throw new Error('size not saved');
      await p.evaluate(() => wsr.showTab('summary')); await p.waitForTimeout(600);
      if (!/Images by table/.test(await p.textContent('#report-summary'))) throw new Error('no Images in the Summary');
      if (errs.length) throw new Error(errs.join(' | '));
    });
  } },

  { name: 'The queue keeps photos while the laptop can’t be reached; a device with Events access', server: '',
    fn: async ({ b, T }) => {
    const L = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    const { errs, step, api } = setup(L, T, 'b');
    await L.goto('http://127.0.0.1:8765/'); await L.waitForTimeout(2000);
    await api('/api/settings', { updates: { images: true, sharing_enabled: true, viewer_port: 8766 } });
    await L.reload(); await L.waitForTimeout(2500);

    await step('no network: the photo waits (📷 1 to send); back: it arrives with the time it was taken', async () => {
      await L.route('**/api/images/add', (r) => r.abort());
      await L.evaluate(() => wsr.showTab('images')); await L.waitForTimeout(300);
      await takePhoto(L, '#img-take', PLAIN, 'from the queue');
      await L.waitForTimeout(1500);
      if (!/1 to send/.test(await L.textContent('#sf-images'))) throw new Error(await L.textContent('#sf-images'));
      if ((await api('/api/bootstrap')).tables.images.rows.length) throw new Error('arrived while offline');
      await L.unroute('**/api/images/add');
      await L.evaluate(() => wsr.images.pump(true));
      const rows = await waitRows(api, 1);
      if (rows[0].Caption !== 'from the queue') throw new Error(JSON.stringify(rows[0]));
      await L.waitForTimeout(500);
      if (await L.locator('#sf-images').isVisible()) throw new Error('pill still shown');
    });

    await step('a tablet with Events access: Take photo works; no 📷 in Sightings (it can’t edit them)', async () => {
      const V = await (await b.newContext({ viewport: { width: 1200, height: 820 } })).newPage();
      V.setDefaultTimeout(8000);
      await V.goto('http://127.0.0.1:8766/'); await V.waitForTimeout(2500);
      await V.evaluate(() => fetch('/viewer/request', { method: 'POST', body: JSON.stringify({ name: 'Deck phone' }) }));
      await L.waitForTimeout(800);
      const pend = (await api('/api/bootstrap')).sharing.pending[0];
      await L.keyboard.press('Escape').catch(() => {});
      await api('/api/sharing/device', { action: 'approve', id: pend.id, access: 'events', name: 'Deck phone' });
      await V.waitForTimeout(3500);
      await V.goto('http://127.0.0.1:8766/'); await V.waitForTimeout(2500);
      if (!await V.locator('#tabs button[data-tab=images]').isVisible()) throw new Error('no Images tab on the tablet');
      if (await V.locator('#pane-sightings .img-row-btn').count()) throw new Error('📷 in Sightings');
      await V.evaluate(() => wsr.showTab('images')); await V.waitForTimeout(300);
      await takePhoto(V, '#img-take', PIC, 'from the deck');
      const rows = await waitRows(api, 2);
      if (rows[1].Device !== 'Deck phone' || rows[1].Caption !== 'from the deck') throw new Error(JSON.stringify(rows[1]));
      if (errs.length) throw new Error(errs.join(' | '));
    });
  } },
]);
