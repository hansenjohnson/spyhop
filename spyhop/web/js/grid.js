// Spreadsheet-style editable grid for one data tab.
import { el, fmtCoord, timeParts, api, modal, confirmBox, isModalOpen, isOn, effortInfo, viewOnlyToast, voiceFlags } from './util.js';
import { shapeSvg } from './map.js';
import { Resights } from './resights.js';

const PRINTABLE = /^.$/u;
const GRID_BOTTOM_GAP = 22;     // px kept clear under a selected row (0.56)
// clock bearings (Ref C): each hour is 30° from the bow
const CLOCK_ITEMS = Array.from({ length: 12 }, (_, i) => i + 1).map((h) => ({ name: String(h),
  extra: `${h} o’clock · ${h * 30 % 360}° ${h === 12 ? '(dead ahead)' : h === 3 ? '(starboard beam)' : h === 6 ? '(astern)' : h === 9 ? '(port beam)' : h < 6 ? 'to starboard' : 'to port'}` }));

// 0.94: # (the row's place, 1, 2, 3… as shown) as a column of Columns… (shown, hidden or moved like the others)
export const ROWNUM = { key: '#', label: '#', type: 'rownum', help: 'The row’s place in the table as shown (1, 2, 3…): it changes as rows are added or deleted. Click it to select the row.' };

export class Grid {
  constructor(app, tab, container) {
    this.app = app;
    this.tab = tab;
    this.spec = app.S.schema.tabs[tab];
    this.cols = this.visibleCols();
    this.container = container;
    this.sel = null;          // {id, key}
    this.editing = null;      // {td, input, col, row, original}
    this.pendingRender = false;
    this.dropdown = null;
    this.wrap = el('div', { class: 'grid-wrap', tabindex: '0' });
    this.container.append(this.wrap);
    this.wrap.addEventListener('keydown', (e) => this.onKey(e));
    this.wrap.addEventListener('mousedown', (e) => this.onMouse(e));
    this.wrap.addEventListener('dblclick', (e) => this.onDbl(e));
    // 0.70.2: a long press opens a cell's editor (its drop-down), and the drop-down can be picked by dragging
    this.wrap.addEventListener('pointerdown', (e) => this.onPress(e));
    this.wrap.addEventListener('contextmenu', (e) => { if (Date.now() - (this.pressedAt || 0) < 1500) e.preventDefault(); });
  }

  // 0.70.2: a phone or tablet (no mouse): edits happen in a bar at the top of what's visible, above the keyboard
  static touch() { return matchMedia('(hover: none) and (pointer: coarse)').matches; }

  onPress(e) {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    const td = e.target.closest('td');
    if (!td || td.classList.contains('rownum') || this.editing?.td === td || !td.closest('tbody')) return;
    const c = this.cols.find((x) => x.key === td.dataset.key);
    const mouse = e.pointerType === 'mouse' && (c?.type === 'choice' || c?.type === 'link');   // drag down: drop-down cells only
    const x0 = e.clientX, y0 = e.clientY;
    clearTimeout(this.pressT);
    const off = () => { clearTimeout(this.pressT); window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', off); window.removeEventListener('pointercancel', off); };
    const move = (ev) => {
      const dx = ev.clientX - x0, dy = ev.clientY - y0;
      if (mouse && dy > 7 && Math.abs(dx) < dy) { off(); this.longPress(td); return; }      // the mouse: press and drag down
      if (Math.hypot(dx, dy) > 8) off();                                                    // a swipe scrolls instead
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', off);
    window.addEventListener('pointercancel', off);
    this.pressT = setTimeout(() => { off(); this.longPress(td); }, 450);
  }

  longPress(td) {
    if (!td.isConnected) return;
    const col = this.cols.find((c) => c.key === td.dataset.key);
    if (!col || col.type === 'bool') return;
    this.pressedAt = Date.now();
    if (this.editing) this.commit();
    this.select(td.parentElement.dataset.id, col.key);
    this.startEdit();
    if (this.dropdown) { navigator.vibrate?.(10); this.dragPick(); }
  }

  // while the finger or button stays down, the item under it is highlighted; letting go on one picks it
  dragPick() {
    const itemAt = (x, y) => document.elementFromPoint(x, y)?.closest('.dropdown .dd-item');
    const over = (x, y) => { const li = itemAt(x, y); if (li && this.dropdown) this.highlight(+li.dataset.i, false); };
    const pm = (ev) => over(ev.clientX, ev.clientY);
    const tm = (ev) => { ev.preventDefault(); const t = ev.touches[0]; if (t) over(t.clientX, t.clientY); };
    const end = (x, y) => {
      window.removeEventListener('pointermove', pm); window.removeEventListener('pointerup', pu);
      window.removeEventListener('touchmove', tm); window.removeEventListener('touchend', te);
      const li = itemAt(x, y);
      if (li && this.editing) this.commit(li.dataset.name);
    };
    const pu = (ev) => { if (ev.pointerType === 'mouse') end(ev.clientX, ev.clientY); };
    const te = (ev) => { const t = ev.changedTouches[0]; if (t) end(t.clientX, t.clientY); };
    window.addEventListener('pointermove', pm);
    window.addEventListener('pointerup', pu);
    window.addEventListener('touchmove', tm, { passive: false });
    window.addEventListener('touchend', te);
  }

  // the editing bar: the column's name, the input, ⌨ (for a drop-down) and Done, kept at the top of the visible area
  touchBar(col, r, input, list) {
    const bar = el('div', { class: 'touch-edit', role: 'group', 'aria-label': `Editing ${col.label}` },
      el('span', { class: 'te-label' }, col.label, el('span', { class: 'hint' }, ` · ${this.spec.seq ? (this.spec.prefix ? `${this.spec.prefix}${r[this.spec.seq] ?? ''}` : `${this.spec.title} ${r[this.spec.seq] ?? ''}`) : `${this.spec.title} row ${this.rows.indexOf(r) + 1}`}`)), input);
    if (list) {
      input.setAttribute('inputmode', 'none');       // pick from the list: no keyboard unless asked for
      bar.append(el('button', { class: 'te-kb', title: 'Type instead (shows the keyboard)', onmousedown: (e) => e.preventDefault(),
        onclick: () => { input.setAttribute('inputmode', 'text'); input.blur(); input.focus(); this.placeTouchBar(); } }, '⌨'));
    }
    bar.append(el('button', { class: 'primary te-done', onmousedown: (e) => e.preventDefault(), onclick: () => this.commit(this.pendingValue()) }, 'Done'),
      el('button', { class: 'te-cancel', title: 'Cancel', onmousedown: (e) => e.preventDefault(), onclick: () => this.cancel() }, '✕'));
    document.body.append(bar);
    this.touch = { bar, onVV: () => this.placeTouchBar() };
    window.visualViewport?.addEventListener('resize', this.touch.onVV);
    window.visualViewport?.addEventListener('scroll', this.touch.onVV);
    this.placeTouchBar();
  }

  placeTouchBar() {
    const t = this.touch;
    if (!t) return;
    const vv = window.visualViewport;
    Object.assign(t.bar.style, { top: `${vv ? vv.offsetTop : 0}px`, left: `${vv ? vv.offsetLeft : 0}px`, width: `${vv ? vv.width : innerWidth}px` });
    this.positionDropdown();
  }

  endTouchBar() {
    const t = this.touch;
    if (!t) return;
    this.touch = null;
    window.visualViewport?.removeEventListener('resize', t.onVV);
    window.visualViewport?.removeEventListener('scroll', t.onVV);
    t.bar.remove();
  }

  // columns shown: not hidden, and optional ones (e.g. Altitude) only when Settings → General says so;
  // in this computer's order (dragged headers or Columns…), a column not in that order after the
  // column it follows in the schema
  // 0.51: hidden with Columns… (still in the data). 0.71: until then, the columns the table hides by default
  // (e.g. Photos's vessel position)
  // 0.97: this computer keeps only its changes from the template's defaults (hidden: also hidden here; shown:
  // a column the template hides, shown here), so a change to the template's Hidden ticks reaches every computer
  defaultHidden() { return this.spec.columns.filter((c) => c.hidden_by_default).map((c) => c.key); }
  hiddenKeys() {
    const l = this.layout(), shown = new Set(l.shown || []);
    return [...new Set([...this.defaultHidden().filter((k) => !shown.has(k)), ...(l.hidden || [])])];
  }

  // the data columns shown (not #); 0.94: numAt is where # goes among them (-1: hidden with Columns…)
  visibleCols() {
    const hide = new Set(this.hiddenKeys());
    let all = this.orderedCols().filter((c) => !hide.has(c.key));
    if (!all.some((c) => c !== ROWNUM)) all = this.orderedCols();
    this.numAt = all.indexOf(ROWNUM);
    return all.filter((c) => c !== ROWNUM);
  }
  // every column that can be shown, in this computer's order, hidden ones (Columns…) included; 0.94: with # (the
  // row's place), first unless moved
  orderedCols() {
    const cols = [ROWNUM, ...this.spec.columns.filter((c) => !c.hidden && this.app.columnShown(c))];
    const order = this.layout().order || [];
    if (!order.length) return cols;
    const out = order.map((k) => cols.find((c) => c.key === k)).filter(Boolean);
    cols.forEach((c, i) => {
      if (out.includes(c)) return;
      const before = cols.slice(0, i).reverse().find((x) => out.includes(x));
      out.splice(before ? out.indexOf(before) + 1 : 0, 0, c);
    });
    return out;
  }
  layout() { return (this.app.S.config.settings.column_layout || {})[this.tab] || {}; }
  widthOf(c) { return +(this.layout().widths || {})[c.key] || 0; }
  layoutSig() { return JSON.stringify([this.visibleCols().map((c) => c.key), this.numAt, this.layout().widths || {}]); }
  refreshColumns() {
    if (this.layoutSig() === this._sig) return;
    this.cols = this.visibleCols();
    this.render();
  }

  // save this table's column order and widths (spyhop-local.json: this computer only)
  async saveLayout(lay) {
    const all = { ...(this.app.S.config.settings.column_layout || {}) };
    if (lay) all[this.tab] = lay; else delete all[this.tab];
    this.app.S.config.settings.column_layout = all;
    this.cols = this.visibleCols();
    this.render();
    await this.app.saveColumnLayout(all);
  }

  moveColumn(key, toIndex) {
    const keys = this.cols.map((c) => c.key);
    const from = keys.indexOf(key);
    if (from < 0) return;
    keys.splice(from, 1);
    toIndex = Math.max(0, Math.min(keys.length, toIndex));
    // hidden columns (0.51) keep their places in the full order: put the column before the shown one it lands on
    const full = this.orderedCols().map((c) => c.key).filter((k) => k !== key);
    const at = toIndex < keys.length ? full.indexOf(keys[toIndex]) : full.length;
    full.splice(at, 0, key);
    return this.saveLayout({ ...this.layout(), order: full });
  }

  setWidth(key, w) {
    const widths = { ...(this.layout().widths || {}) };
    if (w) widths[key] = Math.round(Math.max(30, Math.min(800, w))); else delete widths[key];
    return this.saveLayout({ ...this.layout(), widths });
  }

  // drag a header's right edge to resize it, or the header itself to move the column
  wireHeader(th, c) {
    const grip = el('span', { class: 'col-grip', title: 'Drag to resize · double-click for the default width' });
    th.append(grip);
    grip.addEventListener('mousedown', (e) => {
      e.preventDefault(); e.stopPropagation();
      const x0 = e.clientX, w0 = th.getBoundingClientRect().width;
      const set = (w) => { const v = `${Math.round(Math.max(30, Math.min(800, w)))}px`; Object.assign(th.style, { width: v, minWidth: v, maxWidth: v }); };
      const mv = (ev) => set(w0 + ev.clientX - x0);
      const up = (ev) => {
        document.removeEventListener('mousemove', mv); document.removeEventListener('mouseup', up);
        document.body.classList.remove('col-resizing');
        if (Math.abs(ev.clientX - x0) > 2) this.setWidth(c.key, w0 + ev.clientX - x0);
      };
      document.body.classList.add('col-resizing');
      document.addEventListener('mousemove', mv); document.addEventListener('mouseup', up);
    });
    grip.addEventListener('dblclick', (e) => { e.stopPropagation(); this.setWidth(c.key, 0); });
    th.draggable = true;
    th.addEventListener('dragstart', (e) => {
      if (document.body.classList.contains('col-resizing')) { e.preventDefault(); return; }
      e.dataTransfer.setData('text/x-spyhop-col', c.key); e.dataTransfer.effectAllowed = 'move';
      th.classList.add('dragging');
    });
    th.addEventListener('dragend', () => { th.classList.remove('dragging'); this.wrap.querySelectorAll('.drop-before,.drop-after').forEach((n) => n.classList.remove('drop-before', 'drop-after')); });
    th.addEventListener('dragover', (e) => {
      if (!e.dataTransfer.types.includes('text/x-spyhop-col')) return;
      e.preventDefault();
      const r = th.getBoundingClientRect(), after = e.clientX > r.left + r.width / 2;
      this.wrap.querySelectorAll('.drop-before,.drop-after').forEach((n) => n.classList.remove('drop-before', 'drop-after'));
      th.classList.add(after ? 'drop-after' : 'drop-before');
    });
    th.addEventListener('drop', (e) => {
      const key = e.dataTransfer.getData('text/x-spyhop-col');
      if (!key || key === c.key) return;
      e.preventDefault();
      const r = th.getBoundingClientRect(), after = e.clientX > r.left + r.width / 2;
      const keys = this.cols.map((x) => x.key).filter((k) => k !== key);
      this.moveColumn(key, keys.indexOf(c.key) + (after ? 1 : 0));
    });
  }

  // Sightings row colors (Settings → General → Tables): none | alternate | resights | groups
  rowTint(r, i, rs) {
    if (this.tab !== 'sightings') return '';
    const mode = this.app.S.config.display.sightings_row_colors || 'resights';
    if (mode === 'alternate') return i % 2 ? 'tint-alt' : '';
    if (mode === 'resights') return rs?.isResight(r) ? 'resight-tint' : '';
    if (mode === 'groups') {
      const g = this._groupTint?.get(rs.original(r).RowID);
      return g === undefined ? '' : `tint-g${g}`;
    }
    return '';
  }

  get rows() { return this.app.S.tables[this.tab].rows; }
  // rows in the order shown: Sightings can nest each sighting's resights under it (Settings → General)
  shownRows() {
    if (this.tab !== 'sightings') return { rows: this.rows, rs: null };
    const rs = new Resights(this.rows);
    return { rows: this.app.S.config.display.resight_order === 'nested' ? rs.nested() : this.rows, rs };
  }
  row(id) { return this.rows.find((r) => r.RowID === id); }
  get custom() { return !!this.spec?.custom; }          // 0.65: a template's own table

  // 0.122: the rows an Audio or Images row can be linked to (named as the server names them: Sighting 12, Effort
  // 14:02:11, biopsy_3), newest first, of the tables this window may edit; blank unlinks it
  rowLinkItems() {
    const S = this.app.S, out = [{ name: '', extra: 'No row (unlinked)', group: 'None' }];
    for (const tab of this.app.rowTabs()) {
      if (!this.app.canEdit(tab)) continue;
      const spec = S.schema.tabs[tab] || {};
      for (const r of [...(S.tables[tab]?.rows || [])].reverse()) {
        const n = r[spec.seq] ?? '';
        const name = tab === 'sightings' ? `Sighting ${r.SightNo ?? ''}` : tab === 'effort' ? `Effort ${(r.DateTime || '').slice(11, 19)}`
          : spec.prefix && n ? `${spec.prefix}${n}` : `${spec.title || tab} ${n}`.trim();
        const t = timeParts(r.DateTime, this.app.clock());
        out.push({ name, extra: [t ? t.time.slice(0, 5) : '', tab === 'sightings' ? r.Species : tab === 'effort' ? r.Effort : spec.title].filter(Boolean).join(' · '), group: spec.title || tab });
      }
    }
    return out;
  }

  // ---------------------------------------------------------------- display
  listInfo(name) {
    const S = this.app.S;
    // Unit: the units, then one reticles-<name> for each entry of the reticles list (0.37)
    if (name === 'distunit') {
      const UNITS = { m: 'meters', km: 'kilometers', nm: 'nautical miles', mi: 'statute miles', yd: 'yards' };
      const ret = (r) => {
        const m = (S.schema.reticle?.methods || {})[r.method] || r.method;
        return r.method === 'binoculars' ? `${m}, ${r.deg_per_division}° per division` : r.method === 'marks' ? `${m}, ${r.deg_per_division}° between marks` : m;
      };
      return [...S.schema.fixed_lists.distunit.map((n) => ({ name: n, extra: UNITS[n] || '' })),
        ...(S.config.lists.reticles || []).map((r) => ({ name: `reticles-${r.name}`, extra: ret(r), hidden: r.shown === 'no' }))];   // 0.89: Shown
    }
    if (name === 'effort') {          // Start and End are set by Start/End survey, ERROR by Error check → Fix
      return (S.config.lists.effort || []).filter((r) => !['Start', 'End', 'ERROR'].includes(r.name))
        .map((r) => ({ name: r.name, extra: `${r.status === 'on' ? 'on' : 'off'} effort${r.definition ? ': ' + r.definition : ''}`, color: r.color }));
    }
    if (S.schema.fixed_lists[name]) return S.schema.fixed_lists[name].map((n) => ({ name: n, color: name === 'colors' ? n : undefined }));
    if (name === 'cues') return (S.config.lists.cues || []).map((r) => ({ name: r.name, extra: r.definition || '' }));   // 0.59
    // 0.75: groups (headings in the drop-down), Shown (hidden entries are found by typing), the code shown for
    // species, behaviors, events and the team's own lists (the condition codes would only be noise)
    const showCode = ['species', 'behaviors', 'event_types'].includes(name) || (S.config.custom_lists || []).some((x) => x.key === name);
    // 0.102: a list of the team's own: its columns ticked “In the drop-down” beside the label (and found by typing)
    const pick = ((S.config.custom_lists || []).find((x) => x.key === name)?.columns || []).filter((c) => c.picker).map((c) => c.key);
    return (S.config.lists[name] || []).map((r) => ({
      name: r.name, code: showCode ? r.code || '' : '', search: [r.code, r.scientific_name].filter(Boolean).join(' '),
      extra: pick.length ? pick.map((k) => r[k]).filter(Boolean).join(' · ') : r.full_name || '', color: r.color, definition: r.definition || '', group: r.group || '', hidden: r.shown === 'no' }));
  }

  // 0.75: a list's entries in their groups (in order of each group's first entry), with a heading per group
  static grouped(items) {
    const order = [], by = new Map();
    for (const it of items) {
      const g = it.group || '';
      if (!by.has(g)) { by.set(g, []); order.push(g); }
      by.get(g).push(it);
    }
    return order.length > 1 || order[0] ? order.flatMap((g) => by.get(g)) : items;
  }

  display(col, v) {
    const fmt = this.app.S.config.settings.latlon_format;
    switch (col.type) {
      case 'datetime': { const p = timeParts(v, this.app.clock()); return p ? `${p.time} ${p.abbr}` : v; }
      case 'lat': return fmtCoord(v, true, fmt);
      case 'lon': return fmtCoord(v, false, fmt);
      case 'bool': return v === '1' || v === 'yes' ? '☑' : '☐';
      default: return v ?? '';
    }
  }

  editText(col, v) {
    const fmt = this.app.S.config.settings.latlon_format;
    if (col.type === 'datetime') { const p = timeParts(v, this.app.clock()); return p ? `${p.date} ${p.time}` : v; }
    if (col.type === 'lat') return fmtCoord(v, true, fmt);
    if (col.type === 'lon') return fmtCoord(v, false, fmt);
    return v ?? '';
  }

  render() {
    if (this.editing) { this.pendingRender = true; return; }
    this.pendingRender = false;
    const scroll = [this.wrap.scrollLeft, this.wrap.scrollTop];
    const colors = {};
    for (const s of this.app.S.config.lists.species || []) colors[s.name] = s.color;
    const evColors = {};
    for (const s of this.app.S.config.lists.event_types || []) evColors[s.name] = s.color;

    this._sig = this.layoutSig();
    // 0.90: every table shows # (the row's place: count the rows) and its number column (SigNo, EffNo, a table's ID:
    // it stays with its row) as an ordinary column (0.87–0.89: the number column took #'s place)
    // 0.94: # can be moved or hidden with Columns… (numAt); it stays at the left edge only while it's first
    const numCls = `rownum${this.numAt === 0 ? ' sticky' : ''}`;
    const ths = this.cols.map((c) => {
      const w = this.widthOf(c);
      const th = el('th', {
        'data-key': c.key, title: `${c.key}${c.auto || c.readonly ? ' (filled in automatically)' : ''} · drag to move, drag the edge to resize`,
        style: w ? { width: `${w}px`, minWidth: `${w}px`, maxWidth: `${w}px` } : c.width ? { minWidth: `${c.width}px` } : null }, c.label);
      this.wireHeader(th, c);
      return th;
    });
    if (this.numAt >= 0) ths.splice(this.numAt, 0, el('th', { class: numCls, title: ROWNUM.help }, '#'));
    const thead = el('thead', {}, el('tr', {}, ths));
    const tbody = el('tbody');
    const { rows, rs } = this.shownRows();
    const nested = rows !== this.rows;
    if (rs) {          // a tint for each sighting that has resights, in turn (group resights)
      this._groupTint = new Map();
      let n = 0;
      for (const g of rs.groups()) if (g.length > 1) this._groupTint.set(g[0].RowID, n++ % 6);
    }
    const qc = this.app.qcCells?.(this.tab);      // 0.51: Error check → Highlight in the tables
    const LV = { error: 'Error', warning: 'Warning', info: 'Note' };
    const mark = (td, hit) => { td.classList.add(`qc-hl`, `qc-hl-${hit.level}`); td.title = hit.msgs.map((m) => `${LV[hit.level]}: ${m}`).join('\n'); };
    rows.forEach((r, i) => {
      const re = rs?.isResight(r);
      const cls = [this.sel?.id === r.RowID ? 'selrow' : '', re ? 'resight' : '', re && nested ? 'nested' : '', this.rowTint(r, i, rs)].filter(Boolean).join(' ');
      const tr = el('tr', { 'data-id': r.RowID, class: cls || null });
      const num = el('td', { class: numCls, title: 'Select row' }, i + 1,
        // 0.122: Audio's and Images' panel opens from its ⓘ, not on every click (browsing and editing stay quick)
        this.tab === 'recordings' || this.tab === 'images' ? el('button', { type: 'button', class: 'row-inspect', 'aria-label': 'Open its panel',
          title: this.tab === 'images' ? 'Open the image’s panel (larger image, go to its row, download, delete)' : 'Open the recording’s panel (play it, its transcript, go to its row, delete)',
          onmousedown: (e) => e.stopPropagation(), onclick: (e) => { e.stopPropagation(); this.select(r.RowID, this.sel?.key); this.app.openPanel(this.tab, r.RowID); } }, 'ⓘ') : null);
      const rowHit = qc?.get(`${r.RowID}|#`);
      if (rowHit) mark(num, rowHit);
      if (r.Voice && /rec=\d+/.test(r.Voice) && !this.app.S.viewer && this.app.voice?.hasRecording(/rec=(\d+)/.exec(r.Voice)[1])) {      // 0.64: made by a recording: ▶ plays it
        num.append(el('button', { class: 'voice-play', title: `Play its recording (${/rec=(\d+)/.exec(r.Voice)[0].replace('rec=', 'recording ')})`,
          onmousedown: (e) => e.stopPropagation(), onclick: (e) => { e.stopPropagation(); this.app.voice?.playRow(this.tab, r); } }, '▶'));
      }
      const ib = this.tab !== 'images' ? this.app.images?.badge(this.tab, r) : null;     // 0.101: 📷 its images
      if (ib) num.append(ib);
      const cells = [];
      const vf = r.Voice ? voiceFlags(r.Voice) : null;        // 0.66: cells filled from speech
      for (const c of this.cols) {
        const v = r[c.key] ?? '';
        const td = el('td', { 'data-key': c.key, class: `t-${c.type}${c.auto || c.readonly ? ' auto' : ''}` });
        if (c.key === 'DateTime' && v) { const p = timeParts(v, this.app.clock()); td.title = p ? `${p.date} ${p.time} ${p.abbr}` : v; }
        if (c.list === 'species' && v) {
          td.append(el('span', { class: 'swatch', style: { background: colors[v] || 'transparent' } }), this.display(c, v));
        } else if (c.list === 'event_types' && v) {
          td.append(el('span', { class: 'swatch', style: { background: evColors[v] || 'transparent' } }), this.display(c, v));
        } else if (c.list === 'colors' && v) {
          td.append(el('span', { class: 'swatch', style: { background: v } }), v);
        } else if (c.list === 'shapes' && v) {
          td.append(el('span', { class: 'shape-icon', html: shapeSvg(v, r.Color || 'gray', 6) }), v);
        } else if (c.key === 'ResightOf' && v) {
          td.textContent = `↳ ${v}`;
          if (!re) { td.classList.add('dangling'); td.title = `There is no sighting ${v}: this row is counted as a sighting of its own`; }
        } else if ((c.type === 'link' || c.type === 'links') && v && this.app.links) {     // 0.65: link chips
          td.append(...this.app.links.chips(c, v));
        } else if (this.tab === 'events' && c.key === 'EventNo' && v && r.SrcTab) {      // 0.68 (the Table column; 0.72 the ID): goes to the event's own row
          td.append(el('button', { class: 'link-chip owner', title: `Go to ${v} in ${r.Table || this.app.S.schema.tabs[r.SrcTab]?.title || 'its table'} (Events are made from the tables: edit them there)`,
            onmousedown: (e) => e.stopPropagation(), onclick: (e) => { e.stopPropagation(); this.app.goToEventRow(r); } }, v));
        } else if (c.now_button && !v && this.app.canEdit(this.tab)) {
          td.append(el('button', { class: 'now-btn', title: `${c.label}: now`, onmousedown: (e) => e.stopPropagation(),
            onclick: (e) => { e.stopPropagation(); this.save(r.RowID, c, 'now'); } }, 'Now'));
        } else if (this.tab === 'images' && c.key === 'File' && v && this.app.images) {      // 0.101: the thumbnail
          td.append(this.app.images.cell(r));
        } else if (this.tab === 'images' && c.key === 'Status' && v && v !== 'ok') {
          td.append(el('span', { class: `rec-status st-${v === 'no row' ? 'no-row' : 'note'}` }, v));
        } else if (this.tab === 'recordings' && c.key === 'Status' && v) {
          td.append(el('span', { class: `rec-status st-${v}` }, v));
        } else if (c.key === 'Effort' && v) {
          td.append(el('span', { class: `pill ${isOn(v) ? 'on' : v === 'ERROR' ? 'err' : 'off'}`, style: effortInfo(v).color ? { background: effortInfo(v).color, color: '#fff' } : null }, v));
        } else {
          td.textContent = this.display(c, v);
        }
        const fl = vf?.count ? vf.of(c.key) : '';
        if (fl) {
          td.classList.add('vf', `vf-${fl}`);
          if (fl === 'm' && !v) td.append(el('span', { class: 'vf-none' }, 'not heard'));
          if (fl === 'q') td.append(el('span', { class: 'vf-q-mark' }, '?'));
          td.title = `${fl === 'q' ? 'A guess from speech' : fl === 'm' ? 'Not heard in the recording' : 'Filled from speech'} (recording ${vf.rec}): not checked yet. `
            + (fl === 'm' ? 'Type the value (or press Enter twice to leave it as it is).' : 'Press Enter to keep it as it is, or edit it.');
        }
        // 0.79: a column filled from an instrument; 0.82: Alt from the GPS altitude (Settings → General)
        const altGps = c.key === 'Altitude' && !c.fill;
        const ins = (c.fill || altGps) && vf ? vf.instOf(c.key) : '';
        if (ins && !fl) {
          const fk = c.fill?.instrument || 'gps_alt';
          const src = this.app.S.config.fill_sources?.[fk]?.label || fk;
          td.classList.add(ins === 'i' ? 'if-i' : 'if-n');
          if (ins === 'n' && !v) td.append(el('span', { class: 'if-none' }, 'no reading'));
          td.title = ins === 'i' ? `From the instrument: ${src}, when the row was added. Type a value to replace it.`
            : altGps ? `No recent GPS altitude when the row was added (none in the 60 s before, or near the row’s time)${v ? ': this is the default observer altitude' : ''}. Type the value if you have it.`
            : `No recent reading of ${src} when the row was added (none in the 60 s before, or near the row’s time). Type the value if you have it. If this vessel’s network never has it, make it an ordinary number column (Template → Tables).`;
        }
        const hit = qc?.get(`${r.RowID}|${c.key}`);
        if (hit) mark(td, hit);
        if (this.sel && this.sel.id === r.RowID && this.sel.key === c.key) td.classList.add('sel');
        cells.push(td);
      }
      if (this.numAt >= 0) cells.splice(this.numAt, 0, num);
      else { for (const pb of num.querySelectorAll('.voice-play, .img-badge')) if (cells[0]) cells[0].prepend(pb); }   // # hidden: ▶ in the first cell
      tr.append(...cells);
      tbody.append(tr);
    });
    const table = el('table', { class: 'grid' }, thead, tbody);
    this.wrap.replaceChildren(table);
    if (!this.rows.length) {
      const none = !this.app.S.survey && this.tab !== 'marks';
      this.wrap.append(el('div', { class: 'empty' }, none
        ? 'No survey open — start a new survey or open one in the Survey tab.'
        : this.tab === 'recordings' ? 'No recordings yet. Press a record key, or use Entry → Audio.'
        : this.tab === 'images' ? 'No images yet. Use 📷 Take photo or Add files…, or drop image files here.'
        : `No ${this.spec.title.toLowerCase()} yet.${this.app.canEdit(this.tab) ? " Use “Add row” or a keyboard shortcut." : ""}`));
    }
    [this.wrap.scrollLeft, this.wrap.scrollTop] = scroll;
    this.showNewRows();
    // 0.88: only for columns hidden here (not the ones a table hides to start with, such as VesHdg)
    const dflt = new Set(this.defaultHidden());
    document.getElementById(`showcols-${this.tab}`)?.classList.toggle('hidden', !this.hiddenKeys().some((k) => !dflt.has(k)));
  }

  td(id, key) {
    return this.wrap.querySelector(`tr[data-id="${CSS.escape(id)}"] td[data-key="${CSS.escape(key)}"]`);
  }

  select(id, key, { scroll = true, focus = true, center = false } = {}) {
    if (!id) return;
    key = key || this.sel?.key || this.cols[0].key;
    this.sel = { id, key };
    this.wrap.querySelectorAll('.sel').forEach((n) => n.classList.remove('sel'));
    this.wrap.querySelectorAll('.selrow').forEach((n) => n.classList.remove('selrow'));
    const td = this.td(id, key);
    if (td) {
      td.classList.add('sel');
      td.parentElement.classList.add('selrow');
      if (scroll) {
        this.scrollTo(td, center);
        // again once the layout has settled (a new row's height, an editor opening below it)
        requestAnimationFrame(() => { if (td.isConnected && this.sel?.id === id) this.scrollTo(td, false); });
      }
    }
    if (focus && !this.editing) this.wrap.focus({ preventScroll: true });
    this.app.onRowSelected(this.tab, id);
    this.app.showHelp(this.tab, key);
  }

  // 0.117: rows added by any route (Entry → Follow, voice, another device, the map…), not only Add row: when the
  // table is in view, scroll it (up and down only, the selection unchanged) so the newest of them shows. Not for
  // the first drawing, nor when every row is new (another survey was opened).
  showNewRows() {
    const ids = new Set((this.app.S.tables[this.tab]?.rows || []).map((r) => r.RowID));
    const before = this._ids;
    this._ids = ids;
    if (!before || !this.wrap.clientHeight) return;
    const added = [...ids].filter((id) => !before.has(id));
    if (!added.length || (before.size && added.length === ids.size)) return;
    const trs = added.map((id) => this.wrap.querySelector(`tr[data-id="${CSS.escape(id)}"]`)).filter(Boolean);
    if (!trs.length) return;                              // filtered out of view
    const tr = trs.reduce((a, t) => (t.offsetTop > a.offsetTop ? t : a));
    const w = this.wrap, r = tr.getBoundingClientRect(), b = w.getBoundingClientRect();
    const head = w.querySelector('thead')?.getBoundingClientRect().height || 0;
    const top = b.top + head, bottom = b.top + w.clientHeight - GRID_BOTTOM_GAP;
    if (r.bottom > bottom) w.scrollTop += r.bottom - bottom;
    else if (r.top < top) w.scrollTop -= top - r.top;
  }

  // scroll the table (only the table: scrollIntoView would also scroll the panes around it) to show a cell
  scrollTo(td, center = false) {
    const w = this.wrap, r = td.getBoundingClientRect(), b = w.getBoundingClientRect();
    const head = w.querySelector('thead')?.getBoundingClientRect().height || 0;
    // 0.56: keep clear of the bottom edge: an overlay scroll bar (macOS) or the edge itself hid part of a new
    // last row; the table has room below its last row (CSS .grid-wrap::after) so it can scroll that far
    const top = b.top + head, bottom = b.top + w.clientHeight - GRID_BOTTOM_GAP;
    if (center && (r.top < top || r.bottom > bottom)) w.scrollTop += r.top - (top + bottom) / 2 + r.height / 2;
    else if (r.top < top) w.scrollTop -= top - r.top;
    else if (r.bottom > bottom) w.scrollTop += r.bottom - bottom;
    const left = b.left + (w.querySelector('td.rownum.sticky')?.getBoundingClientRect().width || 0), right = b.left + w.clientWidth;
    if (r.left < left) w.scrollLeft -= left - r.left;
    else if (r.right > right) w.scrollLeft += Math.min(r.right - right, r.left - left);
  }

  firstEmptyEditable(row) {
    const c = this.cols.find((c) => !c.auto && !c.skip && c.type !== 'seq' && c.type !== 'bool' && !row[c.key]);
    return (c || this.cols.find((c) => !c.auto) || this.cols[0]).key;
  }

  move(dRow, dCol) {
    const rows = this.shownRows().rows;
    if (!rows.length) return;
    if (!this.sel || !this.row(this.sel.id)) { this.select(rows.at(-1).RowID, this.cols[0].key); return; }
    let ri = rows.findIndex((r) => r.RowID === this.sel.id);
    let ci = this.cols.findIndex((c) => c.key === this.sel.key);
    ri = Math.max(0, Math.min(rows.length - 1, ri + dRow));
    ci = Math.max(0, Math.min(this.cols.length - 1, ci + dCol));
    this.select(rows[ri].RowID, this.cols[ci].key);
  }

  // ---------------------------------------------------------------- events
  onMouse(e) {
    const td = e.target.closest('td');
    if (!td || this.editing?.td === td) return;
    if (this.editing) this.commit();
    const tr = td.parentElement;
    const id = tr.dataset.id;
    if (td.classList.contains('rownum')) { this.select(id, this.sel?.key); return; }
    const key = td.dataset.key;
    this.select(id, key);
    const col = this.cols.find((c) => c.key === key);
    if (col.type === 'bool') { e.preventDefault(); this.toggleBool(id, col); }
  }

  onDbl(e) {
    const td = e.target.closest('td');
    if (!td || td.classList.contains('rownum')) return;
    const col = this.cols.find((c) => c.key === td.dataset.key);
    if (col && col.type !== 'bool') this.startEdit();
  }

  onKey(e) {
    if (this.editing || isModalOpen() || this.multiOpen) return;   // editor/dialog handles its own keys
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key;
    const moves = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    if (moves[k]) { e.preventDefault(); this.move(...moves[k]); return; }
    if (k === 'Tab') { e.preventDefault(); this.move(0, e.shiftKey ? -1 : 1); return; }
    if (k === 'Home') { e.preventDefault(); this.move(0, -999); return; }
    if (k === 'End') { e.preventDefault(); this.move(0, 999); return; }
    if (!this.sel) return;
    const col = this.cols.find((c) => c.key === this.sel.key);
    // 0.73: Enter or Space on an empty time cell with a Now button presses it; once it has a time, Enter edits it
    if ((k === 'Enter' || k === ' ') && col?.now_button && this.app.canEdit(this.tab) && !this.row(this.sel.id)?.[col.key]) {
      e.preventDefault();
      this.save(this.sel.id, col, 'now');
      return;
    }
    if (k === 'Enter' || k === 'F2') {
      e.preventDefault();
      const row = this.rows.find((x) => x.RowID === this.sel.id);
      const fl = k === 'Enter' && row?.Voice ? voiceFlags(row.Voice).of(col.key) : '';
      if (fl === 'u' || fl === 'q') { this.confirmVoice(row.RowID, col.key); return; }     // 0.66: Enter keeps a value from speech
      if (col.type === 'bool') this.toggleBool(this.sel.id, col); else this.startEdit();
      return;
    }
    if (k === ' ' && col.type === 'bool') { e.preventDefault(); this.toggleBool(this.sel.id, col); return; }
    if (k === 'Delete' || k === 'Backspace') {
      e.preventDefault();
      if (col.type === 'seq' || col.readonly) return;
      this.save(this.sel.id, col, '');
      return;
    }
    if (PRINTABLE.test(k) && col.type !== 'bool') {
      e.preventDefault();
      this.startEdit(k);
    }
  }

  // ---------------------------------------------------------------- editing
  async toggleBool(id, col) {
    if (!this.app.canEdit(this.tab)) { viewOnlyToast(`edit ${this.tab}`); return; }        // 0.53: view only (0.70: unless this device enters data here)
    const r = this.row(id);
    const on = r[col.key] === '1' || r[col.key] === 'yes';
    await this.save(id, col, col.yesno ? (on ? 'no' : 'yes') : (on ? '0' : '1'));     // 0.88: a template column: yes / no
  }

  startEdit(initial) {
    if (!this.sel) return;
    const r = this.row(this.sel.id);
    const col = this.cols.find((c) => c.key === this.sel.key);
    if (!r || !col) return;
    if (this.tab === 'events' && this.app.canEdit(r.SrcTab)) { this.app.goToEventRow(r, col.key, true); return; }     // 0.68: edit it in its own table
    if (!this.app.canEdit(this.tab)) { viewOnlyToast(`edit ${this.tab}`); return; }          // 0.70: a trusted device edits the tables its access covers
    if (col.readonly) { this.app.toastReadonly?.(col); return; }
    if (col.type === 'multi' || col.type === 'links') { this.editMulti(r, col, initial); return; }
    const td = this.td(r.RowID, col.key);
    const original = this.editText(col, r[col.key]);
    const input = el('input', { type: 'text', class: 'cell-editor', spellcheck: 'false', autocomplete: 'off' });
    input.value = initial !== undefined ? initial : original;
    const clock = (this.tab === 'sightings' && ((col.key === 'Bearing' && r.BrgRef === 'C') || (col.key === 'AnHead' && r.AnHeadRef === 'C')))
      || (this.tab === 'effort' && (col.key === 'GlareStart' || col.key === 'GlareEnd') && r.GlareRef === 'C');
    const touch = Grid.touch() && initial === undefined;
    if (touch) this.touchBar(col, r, input, col.type === 'choice' || col.type === 'link' || clock);     // 0.70.2: above the keyboard
    else {
      // 0.97: the cell keeps its content (hidden) so its size, and so the table's column widths, don't change;
      // the editor lies over it (an input in the cell made the browser lay the whole table out again)
      const ghost = el('span', { class: 'cell-ghost' });
      ghost.append(...td.childNodes);
      if (!ghost.childNodes.length) ghost.textContent = '\u00a0';
      td.replaceChildren(ghost, input);
    }
    td.classList.add('editing');
    this.editing = { td, input, col, row: r, original };
    input.focus({ preventScroll: touch });
    if (initial === undefined) input.select();
    if (col.type === 'choice') this.openDropdown(col, input.value, initial === undefined);
    else if (col.type === 'link' && this.app.links) this.openDropdown(col, input.value, initial === undefined, this.app.links.items(col, r));   // 0.65
    else if (col.row_link) this.openDropdown(col, input.value, initial === undefined, this.rowLinkItems());       // 0.122: Audio's and Images' Link
    // a clock bearing (Ref C): pick 1–12 o'clock from a list (or type it)
    else if (clock) this.openDropdown(col, input.value, initial === undefined, CLOCK_ITEMS, { pick: false });
    input.addEventListener('keydown', (e) => this.onEditKey(e));
    input.addEventListener('input', () => { if (this.dropdown) this.filterDropdown(input.value); });
    input.addEventListener('blur', () => setTimeout(() => {
      if (this.editing?.input === input && document.activeElement !== input) this.commit();
    }, 120));
  }

  onEditKey(e) {
    const ed = this.editing;
    if (!ed) return;
    e.stopPropagation();
    const dd = this.dropdown;
    if (e.key === 'Escape') { e.preventDefault(); this.cancel(); return; }
    if (dd && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault();
      this.highlight(dd.hi + (e.key === 'ArrowDown' ? 1 : -1));
      return;
    }
    if (dd && (e.key === 'PageDown' || e.key === 'PageUp')) {
      e.preventDefault();
      this.highlight(dd.hi + (e.key === 'PageDown' ? 8 : -8));
      return;
    }
    if (e.key === 'Enter' || e.key === 'Tab') {
      e.preventDefault();
      let value = ed.input.value;
      if (dd && dd.hi >= 0 && dd.items[dd.hi]) value = dd.items[dd.hi].name;
      const after = e.key === 'Tab' ? [0, e.shiftKey ? -1 : 1] : null;
      this.commit(value, after);
      return;
    }
    if (!dd && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault();
      this.commit(undefined, [e.key === 'ArrowDown' ? 1 : -1, 0]);
    }
    if (e.ctrlKey || e.metaKey) {
      // allow app shortcuts while editing: commit first
      if (e.shiftKey || /^(Page|Digit)/.test(e.code)) this.commit();
    }
  }

  // pick: false (0.63, clock bearings) highlights nothing while you type, so Enter saves the typed text
  // (a degree value stays a degree value); arrow keys or the mouse still pick an hour
  openDropdown(col, text, showAll, list = null, { pick = true } = {}) {
    this.closeDropdown();
    const items = list || this.listInfo(col.list);
    const box = el('div', { class: 'dropdown' });
    box.addEventListener('mousedown', (e) => {
      e.preventDefault();
      const li = e.target.closest('.dd-item');
      if (li) this.commit(li.dataset.name);
    });
    // one highlight only: the mouse moves it (a pointer that was already over the list when it opened
    // by keyboard does nothing until it moves)
    box.addEventListener('mousemove', (e) => {
      const li = e.target.closest('.dd-item');
      if (li && this.dropdown && +li.dataset.i !== this.dropdown.hi) this.highlight(+li.dataset.i, false);
    });
    document.body.append(box);
    this.dropdown = { box, all: items, items: [], hi: -1, pick };
    this.filterDropdown(showAll ? '' : text, showAll ? text : null);
    this.positionDropdown();
  }

  positionDropdown() {
    if (!this.dropdown || !this.editing) return;
    const box = this.dropdown.box;
    if (this.touch) {            // 0.70.2: under the editing bar, down to the keyboard
      const r = this.touch.bar.getBoundingClientRect(), vv = window.visualViewport;
      const bottom = vv ? vv.offsetTop + vv.height : innerHeight;
      Object.assign(box.style, { left: `${r.left}px`, top: `${r.bottom}px`, bottom: '', minWidth: `${r.width}px`, maxWidth: `${r.width}px`,
        maxHeight: `${Math.max(120, bottom - r.bottom - 4)}px` });
      box.classList.add('touch-list');
      return;
    }
    const r = this.editing.td.getBoundingClientRect();
    box.style.minWidth = `${Math.max(r.width, 180)}px`;
    box.style.left = `${Math.min(r.left, window.innerWidth - 260)}px`;
    const below = window.innerHeight - r.bottom;
    if (below < 200 && r.top > below) {
      box.style.top = ''; box.style.bottom = `${window.innerHeight - r.top}px`;
      box.style.maxHeight = `${Math.min(320, r.top - 8)}px`;
    } else {
      box.style.bottom = ''; box.style.top = `${r.bottom}px`;
      box.style.maxHeight = `${Math.min(320, below - 8)}px`;
    }
  }

  filterDropdown(text, current = null) {
    const dd = this.dropdown;
    const q = (text || '').trim().toLowerCase();
    let items = dd.all;
    if (q) {
      // 0.75: by label or code (the codes of every entry, shown or not; scientific names too); hidden entries last
      const score = (it) => {
        const n = it.name.toLowerCase(), c = (it.search || it.code || '').toLowerCase(), x = (it.extra || '').toLowerCase();
        const codes = c.split(/\s+/);
        if (c && codes.includes(q)) return 0;
        if (n.startsWith(q)) return 1;
        if (codes.some((w) => w.startsWith(q))) return 2;
        if (n.split(/[\s/().-]+/).some((w) => w.startsWith(q))) return 3;
        if (n.includes(q) || x.includes(q) || c.includes(q)) return 4;
        return 99;
      };
      items = items.map((it) => [score(it) + (it.hidden ? 10 : 0), it]).filter(([s]) => s < 99)
        .sort((a, b) => a[0] - b[0]).map(([, it]) => it);
    } else {
      items = Grid.grouped(items.filter((it) => !it.hidden || it.name === current));   // the drop-down: shown entries, in groups
    }
    dd.items = items;
    const rows = [];
    let g = null;
    items.forEach((it, i) => {
      if (!q && (it.group || '') !== g && items.some((x) => x.group)) {
        g = it.group || '';
        rows.push(el('div', { class: 'dd-group' }, g || 'Other entries'));
      }
      rows.push(el('div', { class: `dd-item${it.hidden ? ' dd-hidden' : ''}`, 'data-name': it.name, 'data-i': i, title: it.definition || null },
        it.color ? el('span', { class: 'swatch', style: { background: it.color } }) : null,
        el('span', {}, it.name), it.code ? el('span', { class: 'dd-code' }, it.code) : null,
        it.extra ? el('span', { class: 'dd-code' }, it.extra) : null,
        it.hidden ? el('span', { class: 'dd-code' }, 'not shown') : null));
    });
    dd.box.replaceChildren(...rows);
    if (!items.length) dd.box.append(el('div', { class: 'dd-none' }, 'No match — Enter saves what you typed'));
    let hi = q && dd.pick ? 0 : -1;
    if (current) hi = items.findIndex((it) => it.name === current);
    this.highlight(items.length ? hi : -1);
  }

  highlight(i, scroll = true) {
    const dd = this.dropdown;
    if (!dd) return;
    if (!dd.items.length || (i < 0 && !dd.pick)) i = -1;          // a clock bearing: nothing picked until you arrow (0.63)
    else i = Math.max(0, Math.min(dd.items.length - 1, i));
    dd.hi = i;
    dd.box.querySelectorAll('.dd-item').forEach((n) => n.classList.toggle('hi', +n.dataset.i === i));
    if (scroll) dd.box.querySelector('.hi')?.scrollIntoView({ block: 'nearest' });
  }

  closeDropdown() {
    if (this.dropdown) { this.dropdown.box.remove(); this.dropdown = null; }
  }

  // What Enter would save right now: the highlighted dropdown choice, else the typed text.
  pendingValue() {
    const ed = this.editing, dd = this.dropdown;
    if (!ed) return undefined;
    if (dd && dd.hi >= 0 && dd.items[dd.hi]) return dd.items[dd.hi].name;
    return ed.input.value;
  }

  cancel() {
    this.closeDropdown();
    this.endTouchBar();
    const ed = this.editing;
    this.editing = null;
    this.render();
    if (ed) this.select(ed.row.RowID, ed.col.key);
  }

  async commit(value, after) {
    const ed = this.editing;
    if (!ed) return;
    if (value === undefined) value = ed.input.value;
    this.closeDropdown();
    this.endTouchBar();
    this.editing = null;
    const changed = value.trim() !== String(ed.original).trim();
    if (changed) await this.save(ed.row.RowID, ed.col, value);
    else if (voiceFlags(ed.row.Voice).of(ed.col.key)) await this.confirmVoice(ed.row.RowID, ed.col.key);
    else this.render();
    this.select(ed.row.RowID, ed.col.key);
    if (after) this.move(...after);
  }

  // 0.66: a value from speech is kept as it is: its flag is cleared (one undo step)
  async confirmVoice(id, key) {
    if (!this.app.canEdit(this.tab)) return;
    try { await api(`/api/tab/${this.tab}/validate`, { id, columns: [key] }); } catch { this.render(); }
  }

  async save(id, col, value) {
    let relink = false;
    if (col.type === 'seq') {
      // 0.65: what links to this number (custom tables, an original's resights) can be changed with it
      let refs = [];
      if (this.tab === 'sightings' || this.custom) {
        try { refs = (await api(`/api/tab/${this.tab}/partner?id=${encodeURIComponent(id)}`)).refs || []; } catch {}
      }
      if (refs.length) {
        const where = [...new Set(refs.map((x) => this.app.S.schema.tabs[x.tab]?.title || x.tab))].join(', ');
        const v = await modal({ title: `Change ${col.label} to “${value}”?`, width: '30em',
          body: el('p', {}, `${refs.length} cell${refs.length > 1 ? 's' : ''} link${refs.length > 1 ? '' : 's'} to this ${col.label} (${where}). Change ${refs.length > 1 ? 'them' : 'it'} too, so the links stay right? (One Undo puts everything back.)`),
          buttons: [{ label: 'Cancel', value: null }, { label: 'Change only this', value: 'only' }, { label: 'Change it and the links', primary: true, value: 'all' }] });
        if (!v) { this.render(); return; }
        relink = v === 'all';
      } else {
        const ok = await confirmBox(`Change ${col.label}?`,
          `${col.label} numbers link sightings to photos and other records. Change it to “${value}”?`, 'Change');
        if (!ok) { this.render(); return; }
      }
    }
    try {
      await api(`/api/tab/${this.tab}/edit`, { id, updates: { [col.key]: value }, relink });
    } catch (e) {
      this.render();
    }
  }

  async editMulti(r, col, initial) {
    if (this.multiOpen) return;
    this.multiOpen = true;
    try { await this._editMulti(r, col, initial); } finally { this.multiOpen = false; }
  }

  async _editMulti(r, col, initial) {
    const items = col.type === 'links' ? this.app.links.items(col, r) : this.listInfo(col.list);    // 0.65: links
    const current = new Set((r[col.key] || '').split(';').map((s) => s.trim()).filter(Boolean));
    const extra = [...current].filter((v) => !items.some((it) => it.name === v));
    const everything = [...items, ...extra.map((n) => ({ name: n, code: col.type === 'links' ? 'missing' : 'not in list',
      definition: col.type === 'links' ? 'There’s no such row (deleted?).' : 'Not in the list (Template → Dropdowns).' }))];
    // 0.75: entries not shown (Template → Dropdowns → Shown) only when ticked, or after “Show all”; groups as headings
    const ticked = new Set(current);
    const nHidden = everything.filter((it) => it.hidden && !current.has(it.name)).length;
    let all = [], rows = [];
    const list = el('div', { class: 'ms-list', tabindex: '0', role: 'listbox', 'aria-multiselectable': 'true' });
    const build = (showAll) => {
      all = Grid.grouped(everything.filter((it) => showAll || !it.hidden || current.has(it.name)));
      rows = all.map((it, i) => el('div', { class: `ms-item${it.hidden ? ' dd-hidden' : ''}`, 'data-i': i, role: 'option' },
        el('input', { type: 'checkbox', value: it.name, checked: ticked.has(it.name), tabindex: '-1' }),
        el('span', {}, it.name), it.code ? el('span', { class: 'dd-code' }, it.code) : null));
      const kids = [];
      let g = null;
      rows.forEach((n, i) => {
        if ((all[i].group || '') !== g && all.some((x) => x.group)) { g = all[i].group || ''; kids.push(el('div', { class: 'dd-group' }, g || 'Other entries')); }
        kids.push(n);
      });
      list.replaceChildren(...kids);
    };
    build(false);
    const showAllBtn = nHidden ? el('button', { type: 'button', class: 'small', id: 'ms-show-all',
      onclick: (e) => { build(true); e.target.remove(); list.focus(); show(0); } }, `Show all (${nHidden} not shown in the list)`) : null;
    const def = el('div', { class: 'ms-def' });
    let hi = -1;
    const show = (i, scroll = true) => {
      if (!rows.length) return;
      hi = Math.max(0, Math.min(rows.length - 1, i));
      rows.forEach((n, j) => n.classList.toggle('hi', j === hi));
      if (scroll) rows[hi].scrollIntoView({ block: 'nearest' });
      const it = all[hi];
      def.replaceChildren(el('b', {}, it.name), it.definition ? ` — ${it.definition}` : el('span', { class: 'hint' }, ' — no definition (add one in Template → Dropdowns)'));
    };
    const toggle = (i) => { const cb = rows[i].querySelector('input'); cb.checked = !cb.checked; if (cb.checked) ticked.add(cb.value); else ticked.delete(cb.value); };
    let typed = '', typedAt = 0;
    const jump = (ch) => {
      const now = Date.now();
      typed = (now - typedAt < 800 ? typed : '') + ch.toLowerCase();
      typedAt = now;
      // the same letter again (b, b…) cycles through the entries starting with it; letters typed quickly spell a name
      const same = [...typed].every((c) => c === typed[0]);
      const q = same ? typed[0] : typed;
      const starts = (it) => it.name.toLowerCase().startsWith(q) || (it.code || '').toLowerCase().startsWith(q);
      const from = same ? hi + 1 : Math.max(hi, 0);
      for (let k = 0; k < all.length; k++) {
        const j = (from + k) % all.length;
        if (starts(all[j])) { show(j); return; }
      }
    };
    list.addEventListener('keydown', (e) => {
      const page = Math.max(1, Math.floor(list.clientHeight / (rows[0]?.offsetHeight || 20)) - 1);
      const moves = { ArrowDown: 1, ArrowUp: -1, PageDown: page, PageUp: -page };
      if (moves[e.key] !== undefined) { e.preventDefault(); show(hi < 0 ? 0 : hi + moves[e.key]); }
      else if (e.key === 'Home') { e.preventDefault(); show(0); }
      else if (e.key === 'End') { e.preventDefault(); show(rows.length - 1); }
      else if (e.key === ' ') { e.preventDefault(); if (hi < 0) show(0); else toggle(hi); }
      else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); jump(e.key); }
    });
    list.addEventListener('mousemove', (e) => { const n = e.target.closest('.ms-item'); if (n && +n.dataset.i !== hi) show(+n.dataset.i, false); });
    list.addEventListener('mousedown', (e) => {
      const n = e.target.closest('.ms-item');
      if (!n) return;
      e.preventDefault();               // keep the focus on the list
      list.focus();
      show(+n.dataset.i, false);
      toggle(+n.dataset.i);
    });
    list.addEventListener('click', (e) => { if (e.target.matches('input')) e.preventDefault(); });   // mousedown already toggled it
    const res = await modal({
      title: `${col.label} — row ${this.rows.indexOf(r) + 1}`,
      width: 'min(34em, 94vw)',
      body: el('div', {}, list, def, showAllBtn,
        el('p', { class: 'hint' }, 'Tick all that apply: ↑/↓ move, Space ticks, a letter or a code jumps to it, Enter saves.')),
      buttons: [{ label: 'Clear', value: '' }, { label: 'Cancel', value: undefined },
        { label: 'Save', primary: true, value: () => everything.map((it) => it.name).filter((n) => ticked.has(n)).join('; ') }],
      onOpen: () => {
        list.focus();
        const first = rows.findIndex((n) => n.querySelector('input').checked);
        show(first >= 0 ? first : 0);
        if (initial && initial.trim()) { hi = -1; jump(initial); }   // the key that opened it jumps to its entry
        return true;
      },
    });
    if (res !== undefined && res !== r[col.key]) await this.save(r.RowID, col, res);
    this.select(r.RowID, col.key);
  }
}
