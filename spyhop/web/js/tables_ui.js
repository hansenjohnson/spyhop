// Template → Tables (0.65): the template's own data tables (tables.json, its data part). Edited as a draft;
// Save checks everything and lists every problem at once. Locked while a survey is active.
// 0.69: Sightings and Effort too: their columns' labels, which are on, which are required, Effort's watch
// positions and the team's own columns (tables.py: core / feature / position / own).
import { $, el, api, toast, modal, rowHandle, templateLockNote } from './util.js';

// 0.67: the column types, grouped in the Type menu
const TYPE_GROUPS = [
  ['Text and numbers', [['text', 'Text'], ['int', 'Whole number'], ['float', 'Decimal number']]],
  ['Choices', [['choice', 'One choice'], ['multi', 'Several choices'], ['bool', 'Yes / no']]],
  ['Time and place', [['time', 'Time of day'], ['lat', 'Latitude'], ['lon', 'Longitude']]],
  ['Links', [['link', 'Link to a row (a sighting, a flight…)'], ['links', 'Links to several']]],
  ['Calculated', [['derived', 'Calculated (duration, time since, position at a time)']]],
  // 0.79: a decimal-number column with a fill source (spyhop/fill.py), shown as a type of its own
  ['From instruments', [['instrument', 'Instrument reading']]]];
const typeOf = (c) => (c.fill ? 'instrument' : c.type);
function setType(c, v, sources) {
  if (v === 'instrument') {
    const k = Object.keys(sources || {})[0] || 'water_temp';
    c.type = 'float'; c.fill = { instrument: c.fill?.instrument || k }; c.unit = sources?.[c.fill.instrument]?.unit || '';
  } else {
    if (c.fill) { delete c.fill; delete c.unit; }
    c.type = v;
  }
}
// 0.79: which reading, and its unit
function instrumentDetails(c, lock, sources, ch) {
  const src = sources?.[c.fill?.instrument] || { units: [] };
  return el('span', { class: 'inline tbl-instrument' },
    el('select', { 'aria-label': 'Reading', class: 'tbl-fill', disabled: lock, title: 'Filled when a row is added, from the latest reading (at most 60 s old); typed values are kept',
      onchange: (e) => { c.fill = { instrument: e.target.value }; c.unit = sources[e.target.value].unit; ch(true); } },
      Object.entries(sources || {}).map(([k, s]) => el('option', { value: k, selected: c.fill?.instrument === k }, s.label))),
    el('select', { 'aria-label': 'Unit', class: 'tbl-fill-unit', disabled: lock || src.units.length < 2, onchange: (e) => { c.unit = e.target.value; ch(false); } },
      src.units.map((u) => el('option', { value: u, selected: (c.unit || src.unit) === u }, u))));
}
const PRESETS = [['other_events', 'Events'], ['photos', 'Photos'], ['follows', 'Follow'], ['drones', 'Drones'], ['acoustics', 'Acoustics'], ['casts', 'Casts'], ['blow', 'Blow'], ['poop', 'Poop'], ['biopsy', 'Biopsy'], ['matching', 'Matching']];
const clone = (x) => JSON.parse(JSON.stringify(x));
const BUILTINS = ['sightings', 'effort', 'events', 'recordings', 'images'];          // 0.70.3: Events and Recordings too
const DERIVED = new Set(['events', 'recordings', 'images']);
const OWN_TYPES = new Set(['text', 'int', 'float', 'choice', 'multi', 'bool', 'time', 'lat', 'lon', 'instrument']);
// 0.69.1: what each column is: Required (always in the table), Default (can be switched off), a watch position, Custom
const HIDDEN_TITLE = 'Ticked: hidden in the table to start with (still recorded). Each computer can show it with Columns…';
const KIND_LABEL = { core: 'Required', feature: 'Default', position: 'Watch position' };
const GROUP_SHORT = { bearing: 'Bearing group', glare: 'Glare group' };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
// 0.73: a Dropdowns list's name as the Dropdowns tab shows it (the team's own lists too)
const listLabel = (n) => Object.fromEntries(window.wsr?.dropdownLists?.() || [])[n] || n;
const BLANKS_TITLE = 'Unticked: the column must be filled in (the Error check flags a blank cell, and a voice recording marks it “not heard”)';

export class TablesEditor {
  constructor(app) { this.app = app; this.draft = null; this.builtin = null; this.sel = 0; this.selB = null; this.dirty = false; }
  get S() { return this.app.S; }
  get locked() { return !!this.S.survey || !!this.S.viewer; }      // 0.92: while a survey is open, not only active
  get B() { return this.S.config.table_builtins || {}; }

  start() {
    if (!this.draft || !this.dirty) {
      const all = clone(this.S.config.tables || []);
      this.draft = all.filter((x) => !x.builtin);
      // 0.69: Sightings and Effort as the template has them (the default when it doesn't change them)
      this.builtin = {};
      for (const k of BUILTINS) this.builtin[k] = all.find((x) => x.builtin && x.key === k) || clone(this.B[k]?.default || { key: k, builtin: true, columns: [] });
      this.dirty = false;
    }
    if (this.sel >= this.draft.length) this.sel = Math.max(0, this.draft.length - 1);
  }

  mark() {
    this.dirty = true;
    const b = $('#tables-save'); if (b) { b.disabled = false; b.classList.add('dirty'); b.textContent = 'Save — unsaved changes'; }
    const r = $('#tables-revert'); if (r) r.disabled = false;
  }

  render() {
    const pane = $('#pane-tablesconfig');
    if (!pane) return;
    this.start();
    const lock = this.locked;
    const d = this.draft;
    const t = this.selB ? null : d[this.sel];
    const list = el('div', { class: 'tbl-list' },
      // 0.69: Sightings and Effort, built in: their columns can change within limits
      ['sightings', 'effort'].map((k) => this.builtinItem(k)),
      d.map((x, i) => el('div', { class: `tbl-item drag-row${!this.selB && i === this.sel ? ' sel' : ''}`, 'data-key': x.key },
        lock ? null : rowHandle(i, d.length, (from, to) => { const cur = d[this.sel]; d.splice(to, 0, d.splice(from, 1)[0]); this.sel = d.indexOf(cur); this.mark(); this.render(); }),
        el('button', { class: 'tbl-name', onclick: () => { this.sel = i; this.selB = null; this.render(); } }, x.label || x.key,
          x.event ? el('span', { class: 'hint' }, ` · events${x.event.type ? `: ${x.event.type}` : ''}`) : null),
        lock ? null : el('span', { class: 'inline' },
          el('button', { class: 'danger', title: 'Remove this table from the template (old surveys keep their files)', onclick: () => { d.splice(i, 1); this.sel = Math.max(0, i - 1); this.mark(); this.render(); } }, '✕')))),
      // 0.70.3: Events (made from the event tables) and Recordings, after the template's tables as in the data pane
      ['events', 'recordings', 'images'].map((k) => this.builtinItem(k)),
      lock ? null : el('div', { class: 'tbl-add' },
        el('select', { id: 'tables-preset', 'aria-label': 'Add a table from a preset' },
          el('option', { value: '' }, 'Add a table from a preset…'),
          PRESETS.map(([k, l]) => el('option', { value: k, disabled: d.some((x) => x.key === k) }, l))),
        el('button', { id: 'tables-add-preset', onclick: () => this.addPreset($('#tables-preset').value) }, 'Add'),
        el('button', { id: 'tables-add-blank', onclick: () => this.addBlank() }, '+ Blank table')));
    pane.replaceChildren(
      el('section', { class: 'settings-sec', id: 'tables-section' }, el('h3', {}, 'Tables'),
        lock ? (this.S.viewer ? el('p', { class: 'warnbox', id: 'tables-locked' }, 'View only.') : templateLockNote('tables-locked')) : null,
        el('p', { class: 'hint help' }, 'Sightings and Effort are standard tables: relabel their columns, switch off the default columns your team doesn’t record, say which may be left blank, set Effort’s watch positions and add custom columns (click them in the list). The tables after them are your template’s own data tables, after Sightings and Effort in the data pane: e.g. other events, drone flights, CTD casts or samples, each saved as its own CSV in the survey folder. A table’s rows can be events (Drones: each row is a Drone flight; Events: the type is chosen in each row): the Events tab shows every event of these tables in time order, and the map shows them. Link columns hold a sighting’s SigNo or another table’s number (Blow → Drones, shown as drones_1), shown as chips you can click; the Links panel shows what links to the selected row. Tables are part of the template, set up before a survey and fixed during it; each survey keeps a copy of the tables it was recorded with.'),
        (this.S.config.table_problems || []).length ? el('div', { class: 'warnbox' }, el('b', {}, 'tables.json has problems: '), this.S.config.table_problems.join(' ')) : null,
        el('div', { class: 'tbl-layout' }, list, this.selB ? this.builtinForm(this.selB, lock)
          : t ? this.tableForm(t, lock) : el('p', { class: 'hint' }, 'No custom tables yet: add one from a preset, or a blank one.')),
        el('div', { id: 'tables-errors' }),
        // (0.73: “Links to resights” is in Settings → General → Resights)
        lock ? null : el('div', { class: 'btnrow' },
          el('button', { class: `primary${this.dirty ? ' dirty' : ''}`, id: 'tables-save', disabled: !this.dirty, onclick: () => this.save() }, this.dirty ? 'Save — unsaved changes' : 'Save'),
          el('button', { id: 'tables-revert', disabled: !this.dirty, onclick: () => { this.draft = null; this.dirty = false; this.render(); } }, 'Revert'))));
  }

  tableForm(t, lock) {
    const set = (k, v) => { t[k] = v; this.mark(); };
    const inp = (label, value, on, attrs = {}) => el('label', { class: 'row' }, label, el('input', { type: 'text', value: value ?? '', disabled: lock, oninput: (e) => on(e.target.value), ...attrs }));
    const ets = (this.S.config.lists.event_types || []).map((r) => r.name);
    t.standard ||= { time: true, position: true, heading: false, notes: true };
    t.number ||= { column: 'No' };
    if (t.number.prefix == null) t.number.prefix = `${t.key}_`;     // 0.94: the key and _ by default
    if (!Array.isArray(t.standard.hidden)) t.standard.hidden = ['PlatformLat', 'PlatformLon'];   // 0.98: the position hidden to start with
    const std = ['time', 'position', 'notes'].map((k) => el('label', { class: 'check' },
      el('input', { type: 'checkbox', class: `tbl-std-${k}`, checked: !!t.standard[k], disabled: lock,
        onchange: (e) => { t.standard[k] = e.target.checked; this.mark(); this.render(); } }),
      el('span', {}, { time: 'Time (when the row is added)', position: 'Vessel position (PlatformLat, PlatformLon)', notes: 'Notes' }[k])));
    // 0.98: the standard columns in the Columns list (only Hidden can change there)
    const stdRow = (key, type, what) => el('tr', { class: 'tbl-std-row', 'data-key': key },
      el('td', {}), el('td', {}, el('code', {}, key)), el('td', { class: 'hint' }, what), el('td', { class: 'hint' }, type), el('td', {}),
      el('td', {}, el('label', { class: 'check', title: 'Hidden in the table to start with (still recorded): Columns… shows it' },
        el('input', { type: 'checkbox', class: 'tbl-std-hidden', checked: t.standard.hidden.includes(key), disabled: lock,
          onchange: (e) => { t.standard.hidden = t.standard.hidden.filter((k) => k !== key); if (e.target.checked) t.standard.hidden.push(key); this.mark(); } }),
        el('span', {}, 'Hidden'))), el('td', {}));
    const stdTop = [t.standard.time ? stdRow('DateTime', 'Time', 'When the row was added') : null,
      ...(t.standard.position ? [stdRow('PlatformLat', 'Latitude', 'Vessel latitude when the row was added'), stdRow('PlatformLon', 'Longitude', 'Vessel longitude when the row was added')] : [])];
    const stdEnd = t.standard.notes ? stdRow('Notes', 'Text', 'Free-text notes') : null;
    const cols = t.columns || (t.columns = []);
    return el('div', { class: 'tbl-form', 'data-key': t.key },
      el('div', { class: 'grid2' },
        inp('Tab name', t.label, (v) => set('label', v), { id: 'tbl-label' }),
        inp('Key (no spaces)', t.key, (v) => {          // 0.94: a default prefix (key_) follows the key
          const pf = document.querySelector('#tbl-prefix');
          if (t.number.prefix === `${t.key}_`) { t.number.prefix = `${v.toLowerCase()}_`; if (pf) pf.value = t.number.prefix; }
          set('key', v.toLowerCase());
        }, { id: 'tbl-key' }),
        inp('File name part', t.file, (v) => set('file', v), { id: 'tbl-file', title: '<survey>_<this>.csv' }),
        inp('Number column', t.number.column, (v) => { t.number.column = v; this.mark(); }, { id: 'tbl-numcol' }),
        // 0.93: the prefix is back (D → D1, D2…; saved as 1, 2…)
        inp('Prefix', t.number.prefix, (v) => { t.number.prefix = v.trim(); this.mark(); },
          { id: 'tbl-prefix', placeholder: 'none', title: `Shown before a row’s number where it’s referred to outside the table (links, the Log, the map): ${t.number.prefix || 'drone_'}1. The table itself and its CSV show the plain number. Any characters but spaces, ; , or #.` }),
        this.eventField(t, lock, ets),
        this.perParentField(t, lock)),
      el('div', { class: 'grid2 checks' }, std, t.event ? this.mapField(t, lock) : null),
      el('h4', {}, 'Columns'),
      el('div', { class: 'table-scroll' }, el('table', { class: 'track-style', id: 'tbl-columns' },
        el('thead', {}, el('tr', {}, ['', 'Key', 'Label', 'Type', 'Details', 'Options', ''].map((h) => el('th', {}, h)))),
        el('tbody', {}, stdTop, cols.map((c, i) => this.colRow(t, c, i, lock)), stdEnd))),
      lock ? null : el('div', { class: 'btnrow' }, el('button', { id: 'tbl-add-col', onclick: () => { cols.push({ key: `Col${cols.length + 1}`, label: `Column ${cols.length + 1}`, type: 'text' }); this.mark(); this.render(); } }, '+ Column')));
  }

  // 0.92: whether a table's events go on the map: a Map column (included by default; without it they aren't on the
  // map) and whether new rows are ticked. 0.93: two checkboxes with the others, always at the platform position (no
  // "Map from"); a table without the position can't have the Map column.
  mapField(t, lock) {
    t.map ||= { column: true, default: '1' };
    const m = t.map, pos = !!t.standard?.position;
    if (!pos) m.column = false;
    return [
      el('label', { class: 'check', title: pos ? 'A Map tick on each row says whether its event is on the map, at the platform position. Without it, the table’s events aren’t on the map.' : 'Its events go on the map at the vessel position, which this table doesn’t record.' },
        el('input', { type: 'checkbox', id: 'tbl-map-col', checked: !!m.column, disabled: lock || !pos, onchange: (e) => { m.column = e.target.checked; this.mark(); this.render(); } }),
        el('span', {}, 'Map column')),
      el('label', { class: 'check', title: 'New rows start with Map ticked (on the map)' },
        el('input', { type: 'checkbox', id: 'tbl-map-default', checked: m.default !== '0', disabled: lock || !m.column, onchange: (e) => { m.default = e.target.checked ? '1' : '0'; this.mark(); } }),
        el('span', {}, 'Map by default'))];
  }

  colRow(t, c, i, lock) {
    const cols = t.columns;
    const ch = () => this.mark();
    const txt = (k, ph, w = '8em') => el('input', { type: 'text', value: c[k] ?? '', placeholder: ph, disabled: lock, style: `width:${w}`, oninput: (e) => { c[k] = e.target.value; ch(); } });
    const flag = (k, label, title) => el('label', { class: 'check', title }, el('input', { type: 'checkbox', checked: !!c[k], disabled: lock, onchange: (e) => { if (e.target.checked) c[k] = true; else delete c[k]; ch(); } }), el('span', {}, label));
    // 0.72: "Allow blanks" (ticked = not required; Mandatory before)
    const blanks = () => el('label', { class: 'check tbl-blanks', title: BLANKS_TITLE }, el('input', { type: 'checkbox', checked: !c.required, disabled: lock,
      onchange: (e) => { if (e.target.checked) delete c.required; else c.required = true; ch(); } }), el('span', {}, 'Allow blanks'));
    let details = null;
    if (c.type === 'choice' || c.type === 'multi') {
      const lists = Object.keys(this.S.config.lists || {});
      details = el('span', { class: 'inline' },
        el('select', { 'aria-label': 'From', disabled: lock, onchange: (e) => { if (e.target.value === '_own') { delete c.list; c.options ||= ['Other']; } else { c.list = e.target.value; delete c.options; } ch(); this.render(); } },
          el('option', { value: '_own', selected: !c.list }, 'Its own options'), lists.map((n) => el('option', { value: n, selected: c.list === n }, `Dropdowns: ${listLabel(n)}`))),
        c.list ? null : el('input', { type: 'text', class: 'tbl-options', value: (c.options || []).join('; '), placeholder: 'A; B; Other', disabled: lock, style: 'width:14em',
          title: 'The choices, separated by ;', oninput: (e) => { c.options = e.target.value.split(';').map((x) => x.trim()).filter(Boolean); ch(); } }));
    } else if (c.type === 'link' || c.type === 'links') {
      details = el('span', { class: 'inline' },
        el('select', { 'aria-label': 'Links to', disabled: lock, onchange: (e) => { c.target = e.target.value; ch(); } },
          [['sightings', 'Sightings (SigNo)'], ...this.draft.filter((x) => x !== t).map((x) => [x.key, `${x.label || x.key} (${x.number?.column || 'No'})`])]
            .map(([v, l]) => el('option', { value: v, selected: (c.target || 'sightings') === v }, l)),
          c.target && c.target !== 'sightings' && !this.draft.some((x) => x.key === c.target) ? el('option', { value: c.target, selected: true }, `${c.target} (not in this template)`) : null),
        txt('where', c.target && c.target !== 'sightings' ? 'only where… e.g. Aircraft is M3T' : 'only where… e.g. Species is Humpback', '15em'));
      c.target ||= 'sightings';
    } else if (c.fill) details = instrumentDetails(c, lock, this.S.config.fill_sources, (re) => { ch(); if (re) this.render(); });
    else if (c.type === 'float') details = txt('unit', 'unit (m, kn…)', '6em');
    else if (c.type === 'derived') {
      const kind = c.derive?.since_prev ? 'since_prev' : c.derive?.surfacing ? 'surfacing' : c.derive?.position_at ? 'position_at' : c.derive?.from_list ? 'from_list' : c.derive?.from_link ? 'from_link' : 'duration';
      const others = cols.filter((x) => x.type === 'time').map((x) => x.key);
      // 0.102: copied from a list of the team's own (its entry chosen in a choice column), or from a linked row
      const own = this.S.config.custom_lists || [];
      const listCols = cols.filter((x) => x.type === 'choice' && own.some((l) => l.key === x.list));
      const linkCols = cols.filter((x) => x.type === 'link');
      const choiceCols = cols.filter((x) => x.type === 'choice');
      const pick = el('select', { disabled: lock, class: 'tbl-derive', onchange: (e) => {
        const v = e.target.value;
        c.derive = v === 'duration' ? { duration: others.slice(0, 2) } : v === 'position_at' ? { position_at: [others[0] || 'DateTime', 'lat'] }
          : v === 'from_list' ? { from_list: [listCols[0]?.key || '', 'name'] } : v === 'from_link' ? { from_link: [linkCols[0]?.key || '', ''] }
          : v === 'surfacing' ? { surfacing: ['up', choiceCols[0]?.key || '', ...linkCols.slice(0, 1).map((x) => x.key)] } : { since_prev: [] };
        ch(); this.render();
      } },
      el('option', { value: 'duration', selected: kind === 'duration' }, 'Duration between'), el('option', { value: 'since_prev', selected: kind === 'since_prev' }, 'Time since the previous row of'),
      el('option', { value: 'position_at', selected: kind === 'position_at' }, 'Platform position at the time in'),
      el('option', { value: 'from_list', selected: kind === 'from_list' }, 'Copied from the list entry in'),
      el('option', { value: 'from_link', selected: kind === 'from_link' }, 'From the linked row of'),
      el('option', { value: 'surfacing', selected: kind === 'surfacing' }, 'Surfacing (blows and dives) from'));
      if (kind === 'surfacing') {
        // 0.115: time up / time down / blows of a follow, from its event column (first blow, blow, dive, end)
        const sf = c.derive.surfacing;
        details = el('span', { class: 'inline' }, pick,
          el('select', { disabled: lock, class: 'tbl-derive-what', 'aria-label': 'What it works out', onchange: (e) => { sf[0] = e.target.value; ch(); } },
            [['up', 'Time up'], ['down', 'Time down'], ['blows', 'Blows']].map(([v, l]) => el('option', { value: v, selected: sf[0] === v }, l))),
          el('select', { disabled: lock, class: 'tbl-derive-src', 'aria-label': 'The event column', onchange: (e) => { sf[1] = e.target.value; ch(); } },
            el('option', { value: '', selected: !sf[1] }, '—'), choiceCols.map((x) => el('option', { value: x.key, selected: sf[1] === x.key }, x.label || x.key))),
          el('span', { class: 'hint' }, ' per '),
          el('input', { type: 'text', disabled: lock, class: 'tbl-derive-group', style: 'width:10em', value: sf.slice(2).join(', '), placeholder: 'group columns, e.g. SigNo, FieldID',
            oninput: (e) => { c.derive.surfacing = [sf[0], sf[1], ...e.target.value.split(',').map((x) => x.trim()).filter(Boolean)]; ch(); } }));
      } else if (kind === 'from_list' || kind === 'from_link') {
        const [src, fld] = c.derive[kind];
        const sc = cols.find((x) => x.key === src);
        let fields = [];
        if (kind === 'from_list') {
          const l = own.find((x) => x.key === sc?.list);
          fields = [['name', 'Label'], ['code', 'Code'], ['definition', 'Definition']].filter(([k]) => !(l?.hide || []).includes(k)).concat((l?.columns || []).map((x) => [x.key, x.label]));
        } else {
          const tg = sc?.target || 'sightings';
          const tcols = tg === 'sightings' ? (this.S.schema.tabs.sightings?.columns || []) : (this.draft.find((x) => x.key === tg)?.columns || this.S.schema.tabs[tg]?.columns || []);
          fields = tcols.filter((x) => !['RowID', 'Voice', 'Map'].includes(x.key) && x.type !== 'hidden').map((x) => [x.key, x.label || x.key]);
        }
        details = el('span', { class: 'inline' }, pick,
          el('select', { disabled: lock, class: 'tbl-derive-src', 'aria-label': kind === 'from_list' ? 'The choice column' : 'The link column', onchange: (e) => { c.derive[kind] = [e.target.value, kind === 'from_list' ? 'name' : '']; ch(); this.render(); } },
            el('option', { value: '', selected: !src }, '—'),
            (kind === 'from_list' ? listCols : linkCols).map((x) => el('option', { value: x.key, selected: src === x.key }, x.label || x.key))),
          el('select', { disabled: lock, class: 'tbl-derive-field', 'aria-label': 'What it copies', onchange: (e) => { c.derive[kind][1] = e.target.value; ch(); } },
            el('option', { value: '', selected: !fld }, '—'), fields.map(([k, l]) => el('option', { value: k, selected: fld === k }, l))),
          el('span', { class: 'hint' }, kind === 'from_list' ? ' copied when the entry is chosen' : ' kept up to date'));
      } else
      // 0.89: the platform's latitude or longitude at another column's time (e.g. a drone's launch), from the trackline
      {
      details = kind === 'position_at' ? el('span', { class: 'inline' }, pick,
        el('select', { disabled: lock, class: 'tbl-derive-time', 'aria-label': 'Time column', onchange: (e) => { c.derive.position_at[0] = e.target.value; ch(); } },
          ['DateTime', ...others].map((k) => el('option', { value: k, selected: c.derive.position_at[0] === k }, k === 'DateTime' ? 'Time (the row’s)' : k))),
        el('select', { disabled: lock, class: 'tbl-derive-which', 'aria-label': 'Latitude or longitude', onchange: (e) => { c.derive.position_at[1] = e.target.value; ch(); } },
          [['lat', 'latitude'], ['lon', 'longitude']].map(([v, l]) => el('option', { value: v, selected: c.derive.position_at[1] === v }, l))))
        : el('span', { class: 'inline' }, pick,
          el('input', { type: 'text', disabled: lock, style: 'width:12em', value: (c.derive?.[kind] || []).join(', '), placeholder: kind === 'duration' ? 'Start, End (time columns)' : 'group columns, e.g. SigNo, FieldID',
            oninput: (e) => { c.derive = { [kind]: e.target.value.split(',').map((x) => x.trim()).filter(Boolean) }; ch(); } }));
      }
    } else if (c.type === 'time') details = flag('now_button', 'Now button', 'An empty cell shows a Now button');
    const opts = el('span', { class: 'inline tbl-flags' },
      blanks(),
      c.type !== 'derived' ? flag('copy_forward', 'Copy forward', 'A new row starts with the value of the row before') : null,
      c.type === 'link' || c.type === 'links' ? flag('from_selection', 'From selection', 'A new row starts with the selected row of the table it links to') : null,
      ['int', 'float'].includes(c.type) ? flag('na', 'NA', 'Also takes NA') : null,
      flag('hidden_by_default', 'Hidden', 'Hidden in the table to start with (still recorded): Columns… shows it'),
      txt('help', 'help line', '10em'));
    const move = (from, to) => { cols.splice(to, 0, cols.splice(from, 1)[0]); ch(); this.render(); setTimeout(() => document.querySelectorAll('#tbl-columns .drag-handle')[to]?.focus(), 0); };
    return el('tr', {},
      el('td', { class: 'drag-cell' }, lock ? null : rowHandle(i, cols.length, move), ` ${i + 1}`),
      el('td', {}, txt('key', 'Key', '7em')),
      el('td', {}, txt('label', 'Label', '8em')),
      el('td', {}, el('select', { 'aria-label': 'Type', class: 'tbl-type', disabled: lock, onchange: (e) => { setType(c, e.target.value, this.S.config.fill_sources); ch(); this.render(); } },
        TYPE_GROUPS.map(([g, types]) => el('optgroup', { label: g }, types.map(([v, l]) => el('option', { value: v, selected: typeOf(c) === v }, l)))))),
      el('td', {}, details),
      el('td', {}, opts),
      el('td', { class: 'inline' }, lock ? null : [
        el('button', { class: 'danger', title: 'Remove the column', onclick: () => { cols.splice(i, 1); ch(); this.render(); } }, '✕')]));
  }

  // 0.69.1: rows per parent, from the table's links (one or many per sighting, per Drones row…)
  perParentField(t, lock) {
    const parents = [...new Set((t.columns || []).filter((c) => c.type === 'link' || c.type === 'links').map((c) => c.target || 'sightings'))];
    const name = (k) => (k === 'sightings' ? 'sighting' : `${this.draft.find((x) => x.key === k)?.label || k} row`);
    const opts = parents.flatMap((k) => [`one per ${name(k)}`, `many per ${name(k)}`]);
    const cur = t.per_parent || '';
    return el('label', { class: 'row' }, 'Rows per parent',
      el('select', { id: 'tbl-per-parent', disabled: lock, title: 'Shown in the tab’s tooltip: how its rows go with the rows it links to (add a link column for more choices)',
        onchange: (e) => { t.per_parent = e.target.value; this.mark(); } },
        el('option', { value: '', selected: !cur }, parents.length ? '—' : '— (no link columns)'),
        opts.map((o) => el('option', { value: o, selected: cur === o }, o[0].toUpperCase() + o.slice(1))),
        cur && !opts.includes(cur) ? el('option', { value: cur, selected: true }, cur) : null));
  }

  builtinItem(k) {
    return el('div', { class: `tbl-item builtin-tab${this.selB === k ? ' sel' : ''}`, 'data-key': k },
      el('button', { class: 'tbl-name', onclick: () => { this.selB = k; this.render(); } }, this.B[k]?.title || k,
        el('span', { class: 'hint' }, same(this.builtin[k], this.B[k]?.default) ? ' · default' : ' · modified')));
  }

  // 0.70.3: the columns an Events column can show: those of the event tables (by CSV name), with the tables
  eventColumns() {
    const out = {};
    for (const t of this.draft.filter((x) => x.event)) for (const c of t.columns || []) (out[c.key] ||= []).push(t.label || t.key);
    for (const t of this.draft.filter((x) => x.event)) for (const k of ['DateTime', 'PlatformLat', 'PlatformLon', 'Notes']) delete out[k];
    return out;
  }

  // 0.69: Sightings or Effort: each column's label, on/off, required; watch positions; the team's own columns
  builtinForm(tab, lock) {
    const item = this.builtin[tab];
    const info = this.B[tab]?.info || {};
    const groups = this.B._groups || {};
    const cols = item.columns;
    const ch = () => { this.mark(); this.render(); };
    const typeLabel = (ty) => TYPE_GROUPS.flatMap(([, ts]) => ts).find(([v]) => v === ty)?.[1] || ty;
    const rows = cols.map((c, i) => {
      const inf = info[c.key];
      const kind = inf ? inf.kind : c.position ? 'position' : c.pulled ? 'pulled' : 'own';
      const g = inf?.group;
      const move = (from, to) => { cols.splice(to, 0, cols.splice(from, 1)[0]); this.mark(); this.render(); setTimeout(() => document.querySelectorAll('#tbl-builtin .drag-handle')[to]?.focus(), 0); };
      const setOn = (on) => {
        for (const x of cols) if (x === c || (g && info[x.key]?.group === g)) { if (on) delete x.off; else x.off = true; }
        ch();
      };
      const own = kind === 'own' || kind === 'pulled';
      let details = null;
      if (kind === 'pulled') {        // 0.70.3: Events: which event tables have this column
        const where = this.eventColumns()[c.key];
        details = el('span', { class: where ? 'hint' : 'cell-err' }, where ? `From ${where.join(', ')}` : 'No event table has this column');
      } else if (own) {
        const lists = Object.keys(this.S.config.lists || {});
        details = el('span', { class: 'inline' },
          el('select', { 'aria-label': 'Type', class: 'tbl-type', disabled: lock, onchange: (e) => { setType(c, e.target.value, this.S.config.fill_sources); ch(); } },
            TYPE_GROUPS.map(([gl, types]) => types.some(([v]) => OWN_TYPES.has(v)) ? el('optgroup', { label: gl }, types.filter(([v]) => OWN_TYPES.has(v)).map(([v, l]) => el('option', { value: v, selected: typeOf(c) === v }, l))) : null)),
          c.type === 'choice' || c.type === 'multi' ? el('select', { 'aria-label': 'From', disabled: lock, onchange: (e) => { if (e.target.value === '_own') { delete c.list; c.options ||= ['Other']; } else { c.list = e.target.value; delete c.options; } ch(); } },
            el('option', { value: '_own', selected: !c.list }, 'Its own options'), lists.map((n) => el('option', { value: n, selected: c.list === n }, `Dropdowns: ${listLabel(n)}`))) : null,
          (c.type === 'choice' || c.type === 'multi') && !c.list ? el('input', { type: 'text', class: 'tbl-options', value: (c.options || []).join('; '), placeholder: 'A; B; Other', disabled: lock, style: 'width:12em',
            title: 'The choices, separated by ;', oninput: (e) => { c.options = e.target.value.split(';').map((x) => x.trim()).filter(Boolean); this.mark(); } }) : null,
          c.fill ? instrumentDetails(c, lock, this.S.config.fill_sources, (re) => (re ? ch() : this.mark()))
            : c.type === 'float' ? el('input', { type: 'text', value: c.unit || '', placeholder: 'unit (m, kn…)', disabled: lock, style: 'width:6em', oninput: (e) => { c.unit = e.target.value; this.mark(); } }) : null);
      }
      return el('tr', { class: `${c.off ? 'col-off' : ''} kind-${kind}`, 'data-key': c.key },
        el('td', { class: 'drag-cell' }, lock ? null : rowHandle(i, cols.length, move)),
        el('td', {}, own || (kind === 'position' && !inf) ? el('input', { type: 'text', class: 'b-key', value: c.key, disabled: lock, style: 'width:8em', title: 'Its name in the CSV (letters, digits and _)',
          oninput: (e) => { c.key = e.target.value.trim(); this.mark(); } }) : el('code', { title: 'Its name in the CSV: it doesn’t change' }, c.key)),
        el('td', {}, el('input', { type: 'text', class: 'b-label', value: c.label || '', disabled: lock || c.off, style: 'width:8em', placeholder: inf?.label || '',
          title: inf ? `Shown as… (default: ${inf.label}). The CSV keeps ${c.key}.` : 'Shown as…', oninput: (e) => { c.label = e.target.value; this.mark(); } })),
        el('td', { class: 'hint b-kind', title: [g ? `Switched on and off together: ${groups[g] || g}.` : '', inf?.help || ''].filter(Boolean).join(' ') },
          kind === 'pulled' ? 'From the event tables' : own ? 'Custom' : KIND_LABEL[kind], g ? el('span', { class: 'b-group' }, ` · ${GROUP_SHORT[g] || 'group'}`) : null),
        // 0.88: every column has a Status; a required column's is always on (greyed out)
        el('td', {}, el('label', { class: `check${kind === 'core' ? ' dim' : ''}`, title: kind === 'core' ? 'Required: always recorded' : g ? `Switched on and off together: ${groups[g] || g}` : 'Unticked (off): left out of the table and the CSV' },
          el('input', { type: 'checkbox', class: 'b-on', checked: kind === 'core' || !c.off, disabled: lock || kind === 'core', onchange: (e) => setOn(e.target.checked) }), el('span', {}, 'On'))),
        // 0.97: hidden in the table to start with (still recorded); each computer can show it with Columns…
        el('td', {}, (() => {
          const dflt = !!inf?.hidden, on = c.hidden_by_default ?? dflt;
          return el('label', { class: 'check', title: HIDDEN_TITLE },
            el('input', { type: 'checkbox', class: 'b-hidden', checked: on, disabled: lock || c.off,
              onchange: (e) => { if (e.target.checked === dflt) delete c.hidden_by_default; else c.hidden_by_default = e.target.checked; this.mark(); } }),
            el('span', {}, 'Yes'));
        })()),
        el('td', {}, DERIVED.has(tab) ? el('span', { class: 'hint' }, '—') : el('label', { class: 'check', title: BLANKS_TITLE },
          el('input', { type: 'checkbox', class: 'b-blank', checked: !c.required, disabled: lock || c.off, onchange: (e) => { c.required = !e.target.checked; this.mark(); } }), el('span', {}, 'Yes'))),
        tab === 'effort' ? el('td', {}, (() => {      // 0.84: copied to the next row
          const can = own ? c.type !== 'derived' : kind === 'position' || inf?.copyable;
          if (!can) return el('span', { class: 'hint', title: 'Filled in by Spyhop for each row' }, '—');
          const on = own ? !!c.copy_forward : c.copy ?? (inf ? inf.copy : true);
          return el('label', { class: 'check', title: 'Ticked: a new row starts with this column’s value from the row before (e.g. Area, Vis, the observers)' },
            el('input', { type: 'checkbox', class: 'b-copy', checked: on, disabled: lock || c.off,
              onchange: (e) => { if (own) c.copy_forward = e.target.checked; else if (inf && e.target.checked === inf.copy) delete c.copy; else c.copy = e.target.checked; this.mark(); } }),
            el('span', {}, 'Yes'));
        })()) : null,
        el('td', {}, details),
        el('td', {}, lock || !(own || kind === 'position') ? null : el('button', { class: 'danger', title: kind === 'position' ? 'Remove this watch position' : 'Remove the column', onclick: () => { cols.splice(i, 1); ch(); } }, '✕')));
    });
    const newKey = (base) => { let n = 1; while (cols.some((x) => x.key === `${base}${n}`) || info[`${base}${n}`]) n++; return `${base}${n}`; };
    return el('div', { class: 'tbl-form tbl-builtin-form', 'data-key': tab },
      DERIVED.has(tab) ? el('p', { class: 'hint' }, tab === 'events'
        ? 'Events is made from the tables whose rows are events. Its columns can be relabelled; a column added here shows the column of that CSV name from each event table (e.g. a Station column of Casts and Events), blank where a table has none, and is edited in the event’s own table. The all-events CSV includes it.'
        : tab === 'images' ? 'Images (photos from a camera, or files added) is made by Spyhop. Its columns can be relabelled, and custom columns added for your team (e.g. a quality column), kept in the images CSV and edited in the table.'
        : 'Audio (the voice recordings) is made by Spyhop. Its columns can be relabelled, and custom columns added for your team (e.g. a quality or review column), kept in the audio CSV and edited in the table.') : el('p', { class: 'hint' }, 'Type: ', el('b', {}, 'Required'), ' columns are always recorded and can only be relabelled. ', el('b', {}, 'Default'),
        ' columns can be relabelled or switched off (left out of the table and the CSV); a group is switched on and off together. ',
        tab === 'effort' ? [el('b', {}, 'Watch positions'), ' record who is on watch where (from the Observers list) and can be added, relabelled or removed. '] : null,
        el('b', {}, 'Custom'), ' columns are your team’s own. ', el('b', {}, 'Status'), ': unticked is off. ', el('b', {}, 'Hidden'), ': ticked, the column is hidden in the table to start with (still recorded; Columns… shows it). ', el('b', {}, 'Allow blanks'), ': unticked, the column must be filled in. ', tab === 'effort' ? [el('b', {}, 'Copy forward'), ': ticked, a new row starts with the value of the row before. '] : null, 'A label is only what the table shows: the CSV keeps the CSV name, so scripts reading the files are unaffected. Drag the rows to set the column order in the CSV.'),
      el('div', { class: 'table-scroll' }, el('table', { class: 'track-style', id: 'tbl-builtin' },
        el('thead', {}, el('tr', {}, ['', 'CSV name', 'Label', 'Type', 'Status', 'Hidden', 'Allow blanks', tab === 'effort' ? 'Copy forward' : null, 'Data type', ''].filter((h) => h !== null).map((h) => el('th', {}, h)))),
        el('tbody', {}, rows))),
      lock ? null : el('div', { class: 'btnrow' },
        tab === 'events' ? null      // 0.88: no + Column from the event tables (a column of the event tables shows in their own tabs)
          : el('button', { id: 'tbl-add-own', onclick: () => { const k = newKey('Col'); cols.push({ key: k, label: k, type: 'text', required: false }); ch(); } }, '+ Custom column'),
        tab === 'effort' ? el('button', { id: 'tbl-add-pos', onclick: () => {
          const at = cols.reduce((a, x, j) => (x.position ? j + 1 : a), cols.findIndex((x) => x.key === 'Notes'));
          const k = newKey('Position');
          cols.splice(at < 0 ? cols.length : at, 0, { key: k, label: k, position: true, required: true }); ch();
        } }, '+ Watch position') : null,
        el('button', { id: 'tbl-builtin-reset', disabled: same(item, this.B[tab]?.default), onclick: () => { this.builtin[tab] = clone(this.B[tab].default); ch(); } }, 'Restore defaults')));
  }

  // 0.68: whether its rows are events: no, all of one type (Drones: Drone flight), or the type in a column (Events)
  eventField(t, lock, ets) {
    const mode = t.event?.column ? 'column' : t.event?.type ? 'type' : '';
    const choiceCols = (t.columns || []).filter((c) => c.type === 'choice' && c.list === 'event_types');
    const redo = () => { this.mark(); this.render(); };
    return el('div', { class: 'row tbl-event' }, el('span', {}, 'Its rows are events'),
      el('select', { id: 'tbl-event', disabled: lock, title: 'Event rows are shown in the Log and on the map',
        onchange: (e) => {
          const v = e.target.value;
          if (!v) delete t.event;
          else if (v === 'type') t.event = { type: ets.find((n) => n !== 'Other') || ets[0] || '' };
          else {
            let c = choiceCols[0];
            if (!c) { c = { key: 'EventType', label: 'Event', type: 'choice', list: 'event_types', required: true }; (t.columns ||= []).unshift(c); }
            t.event = { column: c.key };
          }
          redo();
        } },
        el('option', { value: '', selected: !mode }, 'No'),
        el('option', { value: 'type', selected: mode === 'type' }, 'Yes, all of one type'),
        el('option', { value: 'column', selected: mode === 'column' }, 'Yes, the type is chosen in each row')),
      mode === 'type' ? el('select', { id: 'tbl-event-type', disabled: lock, 'aria-label': 'Event type', onchange: (e) => { t.event = { type: e.target.value }; this.mark(); } },
        ets.map((n) => el('option', { value: n, selected: t.event.type === n }, n)),
        !ets.includes(t.event.type) ? el('option', { value: t.event.type, selected: true }, `${t.event.type} (not in Event types)`) : null) : null,
      mode === 'column' ? el('select', { id: 'tbl-event-col', disabled: lock, 'aria-label': 'The event type column', title: 'A One choice column from Dropdowns: event_types',
        onchange: (e) => { t.event = { column: e.target.value }; this.mark(); } },
        choiceCols.map((c) => el('option', { value: c.key, selected: t.event.column === c.key }, c.label || c.key)),
        !choiceCols.some((c) => c.key === t.event.column) ? el('option', { value: t.event.column, selected: true }, `${t.event.column} (not a choice from event_types)`) : null) : null);
  }

  async addPreset(key) {
    if (!key) { toast('Choose a preset first.', 'warn'); return; }
    const presets = this.S.config.table_presets || {};
    const p = presets[key];
    if (!p) return;
    this.start();
    const add = [clone(p)];
    // 0.68: a link to a table that isn't here (Blow's Flight → Drones): add that table too, or leave the column out
    for (const c of [...add[0].columns]) {
      const tg = (c.type === 'link' || c.type === 'links') && c.target !== 'sightings' ? c.target : null;
      if (!tg || this.draft.some((x) => x.key === tg) || add.some((x) => x.key === tg)) continue;
      const tl = presets[tg]?.label || tg;
      const v = await modal({ title: `Add ${tl} too?`, width: '30em',
        body: el('p', {}, `${p.label}’s ${c.label || c.key} column links to the ${tl} table, which isn’t in this template. Add ${tl} as well, or leave the column out?`),
        buttons: [{ label: 'Cancel', value: null }, { label: `Leave ${c.label || c.key} out`, value: 'drop' }, presets[tg] ? { label: `Add ${tl}`, primary: true, value: 'add' } : null].filter(Boolean) });
      if (!v) return;
      if (v === 'add') add.unshift(clone(presets[tg]));
      else add[0].columns = add[0].columns.filter((x) => x !== c);
    }
    // its event type must be in Event types
    const ets = this.S.config.lists.event_types || [];
    const need = [...new Set(add.map((x) => x.event?.type).filter((et) => et && !ets.some((r) => r.name === et)))];
    if (need.length) {
      const ok = await modal({ title: `Add ${need.map((x) => `“${x}”`).join(' and ')} to Event types?`,
        body: el('p', {}, `Each row of ${add.filter((x) => need.includes(x.event?.type)).map((x) => x.label).join(' and ')} is a ${need.join(' / ')} event, so it needs that event type in Template → Dropdowns → Event types.`),
        buttons: [{ label: 'Cancel', value: false }, { label: 'Add', primary: true, value: true }] });
      if (!ok) return;
      const extra = need.map((et) => { const info = (this.S.config.table_event_types || {})[et] || ['', '']; return { name: et, color: info[0], code: info[1] }; });
      const rows = [...ets.filter((r) => r.name !== 'Other'), ...extra, ...ets.filter((r) => r.name === 'Other')];
      try { await api('/api/config/list', { list: 'event_types', rows }); } catch { return; }
    }
    // 0.102: the drop-down list it uses (Matching: Whale catalog), added empty when the template hasn't one
    const pl = (this.S.config.table_preset_lists || {})[key];
    if (pl && !(this.S.config.custom_lists || []).some((x) => x.key === pl.key)) {
      const lists = (this.S.config.custom_lists || []).map((x) => ({ ...x, rows: this.S.config.lists[x.key] || [] }));
      try { await api('/api/config/own-lists', { lists: [...lists, clone(pl)] }); } catch { return; }
      await this.app.reload?.();
      toast(`${pl.label} added to Template → Dropdowns, empty: add your catalog’s entries there.`, 'info', 7000);
    }
    this.draft.push(...add);
    this.sel = this.draft.length - 1;
    this.selB = null;
    this.mark();
    this.render();
  }

  addBlank() {
    this.start();
    let n = 1;
    while (this.draft.some((x) => x.key === `table${n}`)) n++;
    this.draft.push({ key: `table${n}`, label: `Table ${n}`, file: `table${n}`, number: { column: 'No' },
      standard: { time: true, position: true, heading: false, notes: true }, columns: [] });
    this.sel = this.draft.length - 1;
    this.selB = null;
    this.mark();
    this.render();
  }

  async save() {
    const box = $('#tables-errors');
    try {
      // 0.69: Sightings and Effort first (the server leaves them out when they're the default)
      const r = await fetch('/api/config/tables', { method: 'POST', body: JSON.stringify({ tables: [...BUILTINS.map((k) => this.builtin[k]), ...this.draft] }) }).then((x) => x.json());
      if (!r.ok) {
        box.replaceChildren(el('div', { class: 'warnbox', id: 'tables-problems' }, el('b', {}, 'Not saved — please fix:'), el('ul', {}, String(r.error || '').split('\n').map((p) => el('li', {}, p)))));
        return;
      }
      box.replaceChildren();
      this.draft = null; this.dirty = false;
      toast(`Tables saved (${r.tables.filter((x) => !x.builtin).length} custom${r.tables.some((x) => x.builtin) ? '; ' + r.tables.filter((x) => x.builtin).map((x) => this.B[x.key]?.title || x.key).join(' and ') + ' modified' : ''}). They’re used from the next survey you start.`, 'info');
      if (r.tables.some((x) => x.key === 'photos')) setTimeout(() => this.offerPhotosRule(), 600);
    } catch { toast('Saving the tables failed.', 'error'); }
  }

  // 0.71: with an Photos table, a rule that a sighting with images has an Photos row linked to it (once)
  async offerPhotosRule() {
    const rules = this.S.config.rules || [];
    if (rules.some((x) => [...x.if, ...x.then].some((c) => c.column === '@photos'))) return;
    if (!(this.S.config.rules_info?.columns?.sightings || []).some((c) => c.key === '@photos')) return;
    if (!(this.S.schema.tabs.sightings?.columns || []).some((c) => c.key === 'Images')) return;
    try { if (localStorage.getItem('wsr.photosRuleAsked')) return; localStorage.setItem('wsr.photosRuleAsked', '1'); } catch {}
    const ok = await modal({ title: 'Add a rule for Photos?', width: '32em',
      body: el('div', {}, el('p', {}, 'Add a rule to Template → Rules: when a sighting’s Images isn’t None, at least one Photos row must link to it. The Error check then lists sightings with images but no Photos rows.'),
        el('p', { class: 'hint' }, 'You can change it or switch it off in Template → Rules.')),
      buttons: [{ label: 'No thanks', value: false }, { label: 'Add the rule', primary: true, value: true }] });
    if (!ok) return;
    const rule = { on: true, table: 'sightings', level: 'warning', if: [{ column: 'Images', test: 'is not', value: 'None' }],
      then: [{ column: '@photos', test: '>=', value: '1' }], message: 'Images were taken but no Photos row links to this sighting.', resights: 'include' };
    try { await api('/api/config/rules', { rules: [...rules, rule] }); toast('Rule added (Template → Rules).', 'info'); } catch {}
  }
}
