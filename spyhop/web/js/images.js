// 0.101: Images — photos from this device's camera, or image files added, one row each in the Images table
// (spyhop/images.py). The page reads each image's EXIF, makes the stored JPEG (2560 or 1600 px on its long edge,
// or the original file: Settings → Images) and a 320 px thumbnail, and sends them to the laptop. Images wait in
// this browser's queue (IndexedDB) until the laptop has them, so a phone that loses the network keeps taking
// photos; the 📷 pill in the status bar shows what is waiting.
import { $, el, api, modal, toast, timeParts, fmtPos, confirmBox, viewerAllows } from './util.js';
import { readExif } from './exif.js';

const DB = 'spyhop-images', STORE = 'queue';
const BACKOFF = [2, 5, 15, 30, 60];
const ACCEPT = 'image/jpeg,image/png,image/webp,image/*';

function openDb() {
  return new Promise((res, rej) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE, { keyPath: 'id' });
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const gb = (n) => (n >= 1073741824 ? `${(n / 1073741824).toFixed(1)} GB` : kb(n));

export class Images {
  constructor(app) {
    this.app = app;
    this.mem = new Map();          // the queue when IndexedDB isn't available (a private window)
    this.db = null;
    this.busy = false;
    this.timer = null;
    this.items = [];
    this.cam = el('input', { type: 'file', accept: 'image/*', capture: 'environment', hidden: true, id: 'img-camera',
      onchange: (e) => this.picked(e.target, true) });
    this.files = el('input', { type: 'file', accept: ACCEPT, multiple: true, hidden: true, id: 'img-files',
      onchange: (e) => this.picked(e.target, false) });
    document.body.append(this.cam, this.files);
    openDb().then((db) => { this.db = db; this.pump(); }).catch(() => this.pump());
    window.addEventListener('online', () => this.pump(true));
  }

  get S() { return this.app.S; }
  get set() { return this.S.config.settings; }
  on() { return !!this.set?.images; }
  // this window may add images (the laptop; a device with Events or Full access)
  canAdd() { return !this.S.viewer || viewerAllows('POST', '/api/images/add'); }
  rows() { return this.S.tables.images?.rows || []; }
  of(tab, rowId) { return this.rows().filter((r) => r.LinkedTab === tab && r.LinkedRowID === rowId && r.Status !== 'no row'); }

  // ---------------------------------------------------------------- taking and adding
  // link: { tab, row } (the row the image shows) or null; ask: show the caption box
  take(link = null) { if (this.ready()) { this.link = link; this.cam.value = ''; this.cam.click(); } }
  addFiles(link = null) { if (this.ready()) { this.link = link; this.files.value = ''; this.files.click(); } }

  ready() {
    if (!this.on()) { toast('Images are off (Settings → General → Images).', 'warn'); return false; }
    if (!this.S.survey) { toast('Start or open a survey first.', 'warn'); return false; }
    if (this.S.survey.ended) { toast('This survey has ended, so no images can be added.', 'warn'); return false; }
    if (!this.canAdd()) { toast('This device can’t add images (its access is set in Settings → Sharing on the laptop).', 'warn'); return false; }
    return true;
  }

  // the row selected in the data table in view (Sightings, Effort, a template's table; an Events row: its own row)
  selectedLink() {
    const tab = this.app.dataTab, g = this.app.grids[tab];
    const id = g?.sel?.id;
    if (!id) return null;
    if (tab === 'events') {
      const r = this.S.tables.events.rows.find((x) => x.RowID === id);
      return r?.SrcTab ? { tab: r.SrcTab, row: r.SrcRowID } : null;
    }
    return this.app.rowTabs().includes(tab) ? { tab, row: id } : null;
  }

  async picked(input, fromCamera) {
    const files = [...(input.files || [])];
    input.value = '';
    if (files.length) await this.add(files, { fromCamera, link: this.link });
  }

  // a dropped or picked set of files: read, make the stored image and thumbnail, queue
  async add(files, { fromCamera = false, link = null } = {}) {
    const at = Date.now();
    files = files.filter((f) => /^image\//.test(f.type) || /\.(jpe?g|png|webp|heic|heif)$/i.test(f.name));
    if (!files.length) { toast('Those aren’t image files.', 'warn'); return; }
    let ask = { caption: '', link, takenBy: this.lastTakenBy() };
    if (this.set.images_caption !== false) {
      ask = await this.askDetails(files, link);
      if (!ask) return;
    }
    let n = 0;
    for (const f of files) {
      try {
        const p = await this.process(f);
        const id = `${at.toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
        const meta = {
          client_id: id, from_camera: fromCamera, taken_at: fromCamera ? at : null, file_time: f.lastModified || null,
          orig_name: f.name || '', caption: ask.caption, link_tab: ask.link?.tab || '', link_row: ask.link?.row || '',
          taken_by: ask.takenBy || '', tz_offset_min: -new Date(at).getTimezoneOffset(),
          width: p.width, height: p.height, exif: p.exif,
        };
        await this.put({ id, meta, image: p.image, thumb: p.thumb, tries: 0, next: 0, error: '', added: at });
        n++;
      } catch (e) {
        toast(e.message || `${f.name} can’t be read as an image.`, 'error');
      }
    }
    if (n) this.pump(true);
  }

  // 0.113: who took the images, remembered by this browser for the next ones
  lastTakenBy() { try { return localStorage.getItem('wsr.images.takenBy') || ''; } catch { return ''; } }

  // the caption box: a caption, who took it (0.113) and the row the image shows
  async askDetails(files, link) {
    const opts = this.linkOptions(link);
    const sel = el('select', { id: 'img-link' }, opts.map(([v, l]) => el('option', { value: v, selected: v === (link ? `${link.tab}|${link.row}` : '') }, l)));
    const last = this.lastTakenBy();
    const crew = (this.S.config.lists.crew || []).filter((r) => r.name && (r.shown !== 'no' || r.name === last));
    const who = el('select', { id: 'img-taken-by' }, el('option', { value: '' }, '—'),
      crew.map((r) => el('option', { value: r.name, selected: r.name === last }, r.full_name ? `${r.name} · ${r.full_name}` : r.name)));
    const cap = el('input', { type: 'text', id: 'img-caption', maxlength: 500, placeholder: 'What it shows (optional)' });
    const previews = el('div', { class: 'img-previews' });
    for (const f of files.slice(0, 6)) {
      const url = URL.createObjectURL(f);
      previews.append(el('img', { src: url, alt: f.name, onload: () => URL.revokeObjectURL(url), onerror: () => URL.revokeObjectURL(url) }));
    }
    const ok = await modal({ title: files.length > 1 ? `Add ${files.length} images` : 'Add an image', width: 'min(30em, 94vw)',
      body: el('div', { class: 'img-ask' }, previews, files.length > 6 ? el('p', { class: 'hint' }, `and ${files.length - 6} more`) : null,
        el('label', { class: 'row' }, el('span', { class: 'lbl' }, 'Caption'), cap),
        el('label', { class: 'row' }, el('span', { class: 'lbl' }, 'Taken by'), who),
        el('label', { class: 'row' }, el('span', { class: 'lbl' }, 'Shows'), sel),
        el('p', { class: 'hint' }, 'The row the image shows (Change link… in its panel changes it later). Settings → Images can skip this box.')),
      buttons: [{ label: 'Cancel', value: false }, { label: 'Add', primary: true, value: true }],
      onOpen: () => { setTimeout(() => cap.focus(), 0); return true; } });
    if (!ok) return null;
    const [tab, row] = sel.value ? sel.value.split('|') : [];
    try { localStorage.setItem('wsr.images.takenBy', who.value); } catch { /* private browsing: not remembered */ }
    return { caption: cap.value.trim(), takenBy: who.value, link: tab ? { tab, row } : null };
  }

  // rows an image can show: the one asked for and the last few of each table this window can edit
  linkOptions(link) {
    const out = [['', 'No row']];
    const seen = new Set();
    const push = (tab, r) => {
      const k = `${tab}|${r.RowID}`;
      if (seen.has(k)) return;
      seen.add(k);
      const p = timeParts(r.DateTime, this.app.clock());
      out.push([k, `${this.label(tab, r)}${p ? ` · ${p.time.slice(0, 5)}` : ''}`]);
    };
    if (link) { const r = this.S.tables[link.tab]?.rows.find((x) => x.RowID === link.row); if (r) push(link.tab, r); }
    for (const tab of this.app.rowTabs()) {
      if (!this.app.canEdit(tab)) continue;
      for (const r of (this.S.tables[tab]?.rows || []).slice(-8).reverse()) push(tab, r);
    }
    return out;
  }

  label(tab, r) {
    const spec = this.S.schema.tabs[tab];
    if (tab === 'sightings') return `Sighting ${r.SightNo ?? ''}`;
    if (tab === 'effort') return `Effort ${r.EffNo ?? ''}${r.Effort ? ` (${r.Effort})` : ''}`;
    return spec?.prefix && r[spec.seq] ? `${spec.prefix}${r[spec.seq]}` : `${spec?.title || tab} ${r[spec?.seq] ?? ''}`;
  }

  // the stored image (resized, or the original JPEG), its thumbnail, and its EXIF
  async process(file) {
    const buf = await file.arrayBuffer();
    const head = new Uint8Array(buf, 0, Math.min(3, buf.byteLength));
    const jpeg = head[0] === 0xff && head[1] === 0xd8 && head[2] === 0xff;
    const exif = jpeg ? readExif(buf) : {};
    let bmp;
    try { bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }); }
    catch { throw new Error(`${file.name || 'That file'} can’t be read as an image${/\.hei[cf]$/i.test(file.name) ? ' (export a HEIC photo as JPEG first)' : ''}.`); }
    const size = this.set.images_size || 'large', q = +this.set.images_quality || 0.85;
    let image;
    if (size === 'original' && jpeg) image = new Blob([buf], { type: 'image/jpeg' });
    else image = await this.encode(bmp, size === 'medium' ? 1600 : size === 'original' ? 100000 : 2560, q);
    const thumb = await this.encode(bmp, 320, 0.7);
    const res = { image, thumb, width: bmp.width, height: bmp.height, exif };
    bmp.close?.();
    if (image.size > 40 * 1048576) throw new Error(`${file.name} is larger than 40 MB.`);
    return res;
  }

  encode(bmp, max, q) {
    const k = Math.min(1, max / Math.max(bmp.width, bmp.height));
    const w = Math.max(1, Math.round(bmp.width * k)), h = Math.max(1, Math.round(bmp.height * k));
    const c = el('canvas', { width: w, height: h });
    const ctx = c.getContext('2d');
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(bmp, 0, 0, w, h);
    return new Promise((res, rej) => c.toBlob((b) => (b ? res(b) : rej(new Error('The image couldn’t be made.'))), 'image/jpeg', q));
  }

  // ---------------------------------------------------------------- the queue
  async put(item) {
    if (!this.db) { this.mem.set(item.id, item); return; }
    await new Promise((res, rej) => { const t = this.db.transaction(STORE, 'readwrite'); t.objectStore(STORE).put(item); t.oncomplete = res; t.onerror = () => rej(t.error); })
      .catch(() => this.mem.set(item.id, item));
  }

  async drop(id) {
    this.mem.delete(id);
    if (this.db) await new Promise((res) => { const t = this.db.transaction(STORE, 'readwrite'); t.objectStore(STORE).delete(id); t.oncomplete = res; t.onerror = res; });
  }

  async all() {
    const out = [...this.mem.values()];
    if (this.db) {
      out.push(...await new Promise((res) => {
        const r = this.db.transaction(STORE).objectStore(STORE).getAll();
        r.onsuccess = () => res(r.result || []); r.onerror = () => res([]);
      }));
    }
    return out.sort((a, b) => a.added - b.added);
  }

  // send what's waiting, one at a time; now: don't wait for an item's next try
  async pump(now = false) {
    clearTimeout(this.timer);
    if (this.busy) { this.again = this.again || now; return; }
    this.busy = true;
    try {
      for (;;) {
        this.items = await this.all();
        this.paint();
        const due = this.items.find((x) => !x.error && (now || x.next <= Date.now()));
        if (!due) break;
        await this.send(due);
      }
    } finally {
      this.busy = false;
      const wait = this.items.filter((x) => !x.error).map((x) => x.next - Date.now());
      if (this.again) { this.again = false; this.pump(true); }
      else if (wait.length) this.timer = setTimeout(() => this.pump(), Math.max(500, Math.min(...wait)));
    }
  }

  async send(item) {
    const fd = new FormData();
    fd.append('meta', new Blob([JSON.stringify({ ...item.meta, sent_at: Date.now() })], { type: 'application/json' }), 'meta.json');
    fd.append('image', item.image, 'image.jpg');
    fd.append('thumb', item.thumb, 'thumb.jpg');
    let data;
    try {
      const r = await fetch('/api/images/add', { method: 'POST', body: fd });
      data = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}`, retry: r.status >= 500 || r.status === 0 }));
    } catch {
      data = null;                                            // no network: try again later
    }
    if (!data || data.retry) {
      item.tries++;
      item.next = Date.now() + BACKOFF[Math.min(item.tries - 1, BACKOFF.length - 1)] * 1000;
      await this.put(item);
      return;
    }
    if (!data.ok) {
      item.error = data.error || 'The laptop refused it.';
      await this.put(item);
      toast(`Image not added: ${item.error}`, 'error');
      return;
    }
    await this.drop(item.id);
    (data.warnings || []).forEach((w) => toast(w, 'warn'));
    if (!data.repeat) toast(`Image ${data.row?.ImageNo ?? ''} added${data.row?.Row ? ` (${data.row.Row})` : ''}.`, 'info', 1800);
  }

  // the status bar: what is waiting to be sent, and what the laptop refused
  paint() {
    let pill = $('#sf-images');
    if (!pill) {
      const bar = $('#sf-rec')?.parentElement;
      if (!bar) return;
      pill = el('div', { class: 'sf', id: 'sf-images', role: 'button', tabindex: 0, onclick: () => this.queueDialog() });
      bar.insertBefore(pill, $('#sf-rec'));
    }
    const wait = this.items.filter((x) => !x.error).length, bad = this.items.length - wait;
    pill.hidden = !this.items.length;
    pill.classList.toggle('alert', bad > 0);
    pill.textContent = `📷 ${[wait ? `${wait} to send` : '', bad ? `${bad} not added` : ''].filter(Boolean).join(', ')}`;
    pill.title = 'Images on this device that the laptop doesn’t have yet. Click for details.';
  }

  async queueDialog() {
    const items = await this.all();
    const body = el('div', { class: 'img-queue' }, items.length ? items.map((x) => {
      const url = URL.createObjectURL(x.thumb);
      return el('div', { class: 'img-q-row' }, el('img', { src: url, alt: '', onload: () => URL.revokeObjectURL(url) }),
        el('div', { class: 'grow' }, el('div', {}, x.meta.orig_name || 'Camera image', ` · ${kb(x.image.size)}`),
          el('div', { class: x.error ? 'warnbox' : 'hint' }, x.error || (x.tries ? `Trying again (${x.tries} tries so far)…` : 'Waiting to be sent…'))),
        el('button', { class: 'danger', title: 'Remove it from this device (the laptop never gets it)', onclick: async (e) => {
          if (!await confirmBox('Discard this image?', 'It is removed from this device, and the laptop never gets it.', 'Discard', true)) return;
          await this.drop(x.id); e.target.closest('.img-q-row').remove(); this.pump();
        } }, 'Discard'));
    }) : el('p', { class: 'hint' }, 'Nothing waiting.'));
    const retry = await modal({ title: 'Images to send', body, width: 'min(32em, 94vw)', closeOnOutside: true,
      buttons: [{ label: 'Close', value: false }, { label: 'Try again now', primary: true, value: true }] });
    if (retry) {
      for (const x of await this.all()) { x.error = ''; x.next = 0; await this.put(x); }
      this.pump(true);
    }
  }

  // ---------------------------------------------------------------- the Images table
  fileUrl(r, thumb = false) { return r?.File ? `/api/images/${thumb ? 'thumb' : 'file'}/${encodeURIComponent(r.File)}` : ''; }

  // the toolbar of the Images table
  toolbar(app, tab) {
    const add = this.canAdd();
    return el('div', { class: 'toolbar' },
      add ? el('button', { class: 'primary', id: 'img-take', onclick: () => this.take(this.selectedLink()), title: 'Take a photo with this device’s camera (on a laptop: choose an image)' }, '📷 Take photo') : null,
      add ? el('button', { id: 'img-add', onclick: () => this.addFiles(null), title: 'Add image files (from a camera’s card, a phone…): their time is when they were taken' }, 'Add files…') : null,
      add ? el('button', { onclick: () => app.deleteRow(tab), title: 'Delete the selected image (its file is kept in images/deleted; you can undo this)' }, 'Delete row') : null,
      el('button', { id: `undo-${tab}`, onclick: () => app.undo(tab), title: 'Undo' }, '↶ Undo'),
      el('button', { id: `redo-${tab}`, onclick: () => app.redo(tab), title: 'Redo' }, '↷ Redo'),
      el('button', { id: `columns-${tab}`, class: 'columns-btn', onclick: () => app.columnsDialog(tab), title: 'Change the order of this table’s columns, or hide some' }, 'Columns…'),
      el('button', { id: `showcols-${tab}`, class: 'showcols-btn hidden', onclick: () => app.showHiddenColumns(tab), title: 'Show the hidden columns' }, 'Show hidden columns'));
  }

  // a row table's 📷 button: a photo of the selected row
  rowButton(tab) {
    return el('button', { class: 'img-row-btn', 'data-table': tab, title: 'Take a photo of the selected row (or choose an image): it goes in the Images table, linked to the row',
      onclick: () => {
        const id = this.app.grids[tab]?.sel?.id;
        this.take(id ? { tab, row: id } : null);
      } }, '📷');
  }

  // drop image files on the Images table (or a row table: they show its selected row)
  wireDrop(pane, tab) {
    pane.addEventListener('dragover', (e) => {
      if (!this.on() || ![...(e.dataTransfer?.types || [])].includes('Files')) return;
      e.preventDefault(); pane.classList.add('img-drop');
    });
    pane.addEventListener('dragleave', (e) => { if (e.target === pane) pane.classList.remove('img-drop'); });
    pane.addEventListener('drop', (e) => {
      pane.classList.remove('img-drop');
      if (!this.on() || !e.dataTransfer?.files?.length) return;
      e.preventDefault();
      if (!this.ready()) return;
      const id = tab !== 'images' && this.app.grids[tab]?.sel?.id;
      this.add([...e.dataTransfer.files], { link: id ? { tab, row: id } : null });
    });
  }

  // a cell of the File column: the thumbnail
  cell(r) {
    return el('img', { class: 'img-thumb', src: this.fileUrl(r, true), alt: r.Caption || `Image ${r.ImageNo}`, loading: 'lazy',
      title: 'Open full size', onmousedown: (e) => e.stopPropagation(), onclick: (e) => { e.stopPropagation(); this.lightbox(r.RowID); } });
  }

  // 📷N in a row of another table: its images
  badge(tab, r) {
    if (!this.on()) return null;
    const imgs = this.of(tab, r.RowID);
    if (!imgs.length) return null;
    return el('button', { class: 'img-badge', title: `${imgs.length} image${imgs.length > 1 ? 's' : ''} of this row: click to see ${imgs.length > 1 ? 'them' : 'it'}`,
      onmousedown: (e) => e.stopPropagation(), onclick: (e) => { e.stopPropagation(); this.lightbox(imgs[0].RowID, imgs); } }, `📷${imgs.length > 1 ? imgs.length : ''}`);
  }

  // the side panel of the selected image
  show(id) {
    const pane = $('#pane-images');
    if (!pane) return;
    let panel = $('#img-panel');
    const r = this.rows().find((x) => x.RowID === id);
    if (!r) { panel?.remove(); pane.classList.remove('with-panel'); return; }
    if (panel?.dataset.id === id && panel.dataset.v === JSON.stringify(r)) return;
    panel?.remove();
    const p = timeParts(r.DateTime, this.app.clock());
    const fmt = this.set.latlon_format;
    const linked = r.LinkedTab && r.Status !== 'no row';
    const edit = this.canAdd() && (!linked || this.app.canEdit(r.LinkedTab));
    panel = el('aside', { id: 'img-panel', 'data-id': id, 'data-v': JSON.stringify(r), 'aria-label': `Image ${r.ImageNo}` },
      el('div', { class: 'rec-panel-head' }, el('b', {}, `Image ${r.ImageNo}`),
        r.Status !== 'ok' ? el('span', { class: `rec-status st-${r.Status === 'no row' ? 'no-row' : 'note'}` }, r.Status) : null,
        el('span', { class: 'grow' }), el('button', { class: 'pane-btn', title: 'Close', onclick: () => { this.app.grids.images.sel = null; this.show(null); } }, '✕')),
      el('img', { class: 'img-panel-pic', src: this.fileUrl(r), alt: r.Caption || `Image ${r.ImageNo}`, onclick: () => this.lightbox(id) }),
      r.Caption ? el('p', { class: 'img-caption' }, r.Caption) : null,
      el('p', { class: 'hint' }, [p ? `${p.date} ${p.time} ${p.abbr}` : '', r.PlatformLat ? fmtPos(+r.PlatformLat, +r.PlatformLon, fmt) : 'no position',
        r.Width ? `${r.Width} × ${r.Height}` : '', r.SizeKB ? kb(+r.SizeKB * 1024) : '', r.Camera, r.Device && r.Device !== 'laptop' ? `from ${r.Device}` : ''].filter(Boolean).join(' · ')),
      el('p', {}, el('span', { class: 'hint' }, 'Shows: '), linked ? `${r.Row}${r.Sighting && r.Sighting !== r.Row ? ` (${r.Sighting})` : ''}` : r.LinkedTab ? 'its row was deleted' : 'no row'),
      el('div', { class: 'btnrow' },
        linked ? el('button', { id: 'img-goto', onclick: () => this.app.selectRow(r.LinkedTab, r.LinkedRowID, null, { flash: true }) }, `Go to ${r.Row || 'its row'}`) : null,
        edit ? el('button', { id: 'img-relink', onclick: () => this.relink(r) }, 'Change link…') : null,
        el('button', { id: 'img-open', onclick: () => this.lightbox(id) }, 'Open full size'),
        el('a', { class: 'button', id: 'img-download', href: this.fileUrl(r), download: r.File }, 'Download'),
        this.canAdd() ? el('button', { class: 'danger', id: 'img-delete', onclick: () => this.app.deleteRow('images') }, 'Delete') : null),
      el('p', { class: 'hint mono' }, r.File, r.OrigName ? ` (was ${r.OrigName})` : ''));
    pane.append(panel);
    pane.classList.add('with-panel');
  }

  async relink(r) {
    const opts = this.linkOptions(r.LinkedTab && r.Status !== 'no row' ? { tab: r.LinkedTab, row: r.LinkedRowID } : null);
    const sel = el('select', { id: 'img-relink-to' }, opts.map(([v, l]) => el('option', { value: v, selected: v === `${r.LinkedTab}|${r.LinkedRowID}` }, l)));
    const ok = await modal({ title: `Image ${r.ImageNo}: the row it shows`, body: el('div', {}, sel,
      el('p', { class: 'hint' }, 'The latest rows of each table, and the one it shows now. (Not an undo step: change it back here.)')),
      buttons: [{ label: 'Cancel', value: false }, { label: 'Change', primary: true, value: true }] });
    if (!ok) return;
    const [tab, row] = sel.value ? sel.value.split('|') : ['', ''];
    try { await api('/api/images/link', { id: r.RowID, tab, row }); } catch {}
  }

  // full size, with ← → through the images (of a row, or all of them)
  lightbox(id, list = null) {
    list = list || this.rows();
    let i = Math.max(0, list.findIndex((x) => x.RowID === id));
    $('#img-lightbox')?.remove();
    const img = el('img', { alt: '' }), cap = el('div', { class: 'img-lb-cap' });
    const draw = () => {
      const r = list[i];
      img.src = this.fileUrl(r);
      img.alt = r.Caption || `Image ${r.ImageNo}`;
      const p = timeParts(r.DateTime, this.app.clock());
      cap.textContent = [`Image ${r.ImageNo}`, p ? `${p.time} ${p.abbr}` : '', r.Row, r.Caption, list.length > 1 ? `${i + 1} of ${list.length}` : ''].filter(Boolean).join(' · ');
    };
    const close = () => { box.remove(); document.removeEventListener('keydown', key, true); };
    const step = (d) => { i = (i + d + list.length) % list.length; draw(); };
    const key = (e) => {
      if (e.key === 'Escape') close();
      else if (e.key === 'ArrowLeft') step(-1);
      else if (e.key === 'ArrowRight') step(1);
      else return;
      e.preventDefault(); e.stopPropagation();
    };
    const box = el('div', { id: 'img-lightbox', role: 'dialog', 'aria-label': 'Image', onclick: (e) => { if (e.target === box || e.target === img) close(); } },
      img, cap,
      list.length > 1 ? el('button', { class: 'img-lb-prev', title: 'Previous (←)', onclick: () => step(-1) }, '‹') : null,
      list.length > 1 ? el('button', { class: 'img-lb-next', title: 'Next (→)', onclick: () => step(1) }, '›') : null,
      el('button', { class: 'img-lb-close', title: 'Close (Esc)', onclick: close }, '✕'));
    document.body.append(box);
    document.addEventListener('keydown', key, true);
    draw();
  }

  // ---------------------------------------------------------------- Settings → Images
  renderSettings(pane) {
    const st = this.set;
    const radio = (v, label, help) => el('label', { class: 'check' },
      el('input', { type: 'radio', name: 'img-size', value: v, checked: (st.images_size || 'large') === v, onchange: () => this.app.saveSettings({ images_size: v }) }),
      el('span', {}, label, el('span', { class: 'hint' }, ` — ${help}`)));
    const disk = el('p', { id: 'img-disk', class: 'hint' }, 'Checking the disk…');
    pane.replaceChildren(
      el('h3', {}, 'Images'),
      el('p', { class: 'hint help' }, 'Photos from this computer’s or a phone’s camera, or image files added, each a row of the Images table (📷 Take photo, Add files…, or 📷 in a table’s toolbar for its selected row). They are kept in the survey’s images folder and go with its backups and packages. These settings are kept on this computer.'),
      el('h4', {}, 'Size kept'),
      el('div', { class: 'checks' }, radio('large', 'Large (2560 px)', 'plenty for photo-ID; about 0.5–1.5 MB each'),
        radio('medium', 'Medium (1600 px)', 'smaller files; fine for most records'),
        radio('original', 'Original file', 'as the camera made it (a JPEG; others are kept at full size)')),
      el('label', { class: 'row' }, el('span', { class: 'lbl' }, 'JPEG quality'),
        el('input', { type: 'range', id: 'img-quality', min: 0.6, max: 0.95, step: 0.05, value: st.images_quality ?? 0.85,
          onchange: (e) => this.app.saveSettings({ images_quality: +e.target.value }) })),
      el('h4', {}, 'Adding images'),
      el('label', { class: 'check' }, el('input', { type: 'checkbox', id: 'img-ask', checked: st.images_caption !== false,
        onchange: (e) => this.app.saveSettings({ images_caption: e.target.checked }) }),
      el('span', {}, 'Ask for a caption, who took it and the row it shows when an image is added')),
      el('h4', {}, 'Disk'), disk);
    api('/api/images/status').then((s) => {
      if (!disk.isConnected) return;
      disk.textContent = `${s.count} image${s.count === 1 ? '' : 's'} in this survey (${gb(s.bytes)}). Free on the laptop’s disk: ${s.free == null ? 'unknown' : gb(s.free)}.`;
      disk.className = s.low ? 'warnbox' : 'hint';
      if (s.full) disk.textContent += ' Images can’t be saved until some space is freed.';
      else if (s.low) disk.textContent += ' Less than 2 GB free: images will stop being saved below 500 MB.';
    }).catch(() => { disk.textContent = ''; });
  }
}
