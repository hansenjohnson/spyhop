// Templates → Tables (0.65): the template's own data tables (tables.json, its data part). Edited as a draft;
// Save checks everything and lists every problem at once. Locked while a survey is active.
import { $, el, api, toast, modal, rowHandle } from './util.js';

// 0.67: the column types, grouped in the Type menu
const TYPE_GROUPS = [
  ['Text and numbers', [['text', 'Text'], ['int', 'Whole number'], ['float', 'Decimal number']]],
  ['Choices', [['choice', 'One choice'], ['multi', 'Several choices'], ['bool', 'Yes / no']]],
  ['Time and place', [['time', 'Time of day'], ['lat', 'Latitude'], ['lon', 'Longitude']]],
  ['Links', [['link', 'Link to a sighting or event'], ['links', 'Links to several']]],
  ['Calculated', [['derived', 'Calculated (duration, time since)']]]];
const PRESETS = [['follows', 'Follows'], ['drones', 'Drones'], ['acoustics', 'Acoustics'], ['casts', 'Casts'], ['blow', 'Blow'], ['poop', 'Poop'], ['biopsy', 'Biopsy']];
const clone = (x) => JSON.parse(JSON.stringify(x));

export class TablesEditor {
  constructor(app) { this.app = app; this.draft = null; this.sel = 0; this.dirty = false; }
  get S() { return this.app.S; }
  get locked() { return !!this.S.survey?.active || !!this.S.viewer; }

  start() {
    if (!this.draft || !this.dirty) { this.draft = clone(this.S.config.tables || []); this.dirty = false; }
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
    const t = d[this.sel];
    const list = el('div', { class: 'tbl-list' },
      el('div', { class: 'tbl-item builtin', title: 'Built in (always there)' }, 'Sightings · Effort · Events'),
      d.map((x, i) => el('div', { class: `tbl-item drag-row${i === this.sel ? ' sel' : ''}`, 'data-key': x.key },
        lock ? null : rowHandle(i, d.length, (from, to) => { const cur = d[this.sel]; d.splice(to, 0, d.splice(from, 1)[0]); this.sel = d.indexOf(cur); this.mark(); this.render(); }),
        el('button', { class: 'tbl-name', onclick: () => { this.sel = i; this.render(); } }, x.label || x.key,
          x.owns_event ? el('span', { class: 'hint' }, ` · owns ${x.owns_event.type}`) : null),
        lock ? null : el('span', { class: 'inline' },
          el('button', { class: 'danger', title: 'Remove this table from the template (old surveys keep their files)', onclick: () => { d.splice(i, 1); this.sel = Math.max(0, i - 1); this.mark(); this.render(); } }, '✕')))),
      lock ? null : el('div', { class: 'tbl-add' },
        el('select', { id: 'tables-preset', 'aria-label': 'Add a table from a preset' },
          el('option', { value: '' }, 'Add a table from a preset…'),
          PRESETS.map(([k, l]) => el('option', { value: k, disabled: d.some((x) => x.key === k) }, l))),
        el('button', { id: 'tables-add-preset', onclick: () => this.addPreset($('#tables-preset').value) }, 'Add'),
        el('button', { id: 'tables-add-blank', onclick: () => this.addBlank() }, '+ Blank table')));
    pane.replaceChildren(
      el('section', { class: 'settings-sec', id: 'tables-section' }, el('h3', {}, 'Tables'),
        lock ? el('p', { class: 'warnbox', id: 'tables-locked' }, this.S.viewer ? 'View only.'
          : 'A survey is under way, so the tables can’t change until it ends: they’re part of the template’s data part, and the survey records into them.') : null,
        el('p', { class: 'hint help' }, 'Your template’s own data tables, after Sightings, Effort and Events in the data pane: e.g. drone flights, CTD casts or samples, each saved as its own CSV in the survey folder. Link columns hold a sighting’s SigNo or an event’s EventNo, shown as chips you can click; the Links panel shows what links to the selected row. A table can own an event type (Drones → Drone flight): each of its rows comes with its event, and the other way round. Tables are part of the template, set up before a survey and fixed during it; each survey keeps a copy of the tables it was recorded with.'),
        (this.S.config.table_problems || []).length ? el('div', { class: 'warnbox' }, el('b', {}, 'tables.json has problems: '), this.S.config.table_problems.join(' ')) : null,
        el('div', { class: 'tbl-layout' }, list, t ? this.tableForm(t, lock) : el('p', { class: 'hint' }, 'No tables of your own yet: add one from a preset, or a blank one.')),
        el('div', { id: 'tables-errors' }),
        lock ? null : el('div', { class: 'btnrow' },
          el('button', { class: `primary${this.dirty ? ' dirty' : ''}`, id: 'tables-save', disabled: !this.dirty, onclick: () => this.save() }, this.dirty ? 'Save — unsaved changes' : 'Save'),
          el('button', { id: 'tables-revert', disabled: !this.dirty, onclick: () => { this.draft = null; this.dirty = false; this.render(); } }, 'Revert'))));
  }

  tableForm(t, lock) {
    const set = (k, v) => { t[k] = v; this.mark(); };
    const inp = (label, value, on, attrs = {}) => el('label', { class: 'row' }, label, el('input', { type: 'text', value: value ?? '', disabled: lock, oninput: (e) => on(e.target.value), ...attrs }));
    const ets = (this.S.config.lists.event_types || []).map((r) => r.name);
    t.standard ||= { time: true, position: true, heading: false, notes: true };
    t.number ||= { column: 'No', prefix: '' };
    const std = ['time', 'position', 'heading', 'notes'].map((k) => el('label', { class: 'check' },
      el('input', { type: 'checkbox', checked: !!t.standard[k], disabled: lock, onchange: (e) => { t.standard[k] = e.target.checked; this.mark(); } }),
      el('span', {}, { time: 'Time (when the row is added)', position: 'Vessel position (Lat, Lon)', heading: 'Vessel heading (hidden)', notes: 'Notes' }[k])));
    const cols = t.columns || (t.columns = []);
    return el('div', { class: 'tbl-form', 'data-key': t.key },
      el('div', { class: 'grid2' },
        inp('Tab name', t.label, (v) => set('label', v), { id: 'tbl-label' }),
        inp('Key (no spaces)', t.key, (v) => set('key', v.toLowerCase()), { id: 'tbl-key' }),
        inp('File name part', t.file, (v) => set('file', v), { id: 'tbl-file', title: '<survey>_<this>.csv' }),
        inp('Number column', t.number.column, (v) => { t.number.column = v; this.mark(); }, { id: 'tbl-numcol' }),
        inp('Number prefix (e.g. D → D1)', t.number.prefix, (v) => { t.number.prefix = v; this.mark(); }, { id: 'tbl-prefix' }),
        el('label', { class: 'row' }, 'Owns an event type', el('select', { id: 'tbl-owns', disabled: lock, onchange: (e) => set('owns_event', e.target.value ? { type: e.target.value } : undefined) },
          el('option', { value: '' }, '— none'), ets.map((n) => el('option', { value: n, selected: t.owns_event?.type === n }, n)),
          t.owns_event && !ets.includes(t.owns_event.type) ? el('option', { value: t.owns_event.type, selected: true }, `${t.owns_event.type} (not in Event types)`) : null)),
        inp('Rows per parent', t.per_parent, (v) => set('per_parent', v), { placeholder: 'e.g. many per sighting' }),
        inp('Description', t.description, (v) => set('description', v))),
      el('div', { class: 'grid2 checks' }, std),
      el('h4', {}, 'Columns'),
      el('div', { class: 'table-scroll' }, el('table', { class: 'track-style', id: 'tbl-columns' },
        el('thead', {}, el('tr', {}, ['', 'Key', 'Label', 'Type', 'Details', 'Options', ''].map((h) => el('th', {}, h)))),
        el('tbody', {}, cols.map((c, i) => this.colRow(t, c, i, lock))))),
      lock ? null : el('div', { class: 'btnrow' }, el('button', { id: 'tbl-add-col', onclick: () => { cols.push({ key: `Col${cols.length + 1}`, label: `Column ${cols.length + 1}`, type: 'text' }); this.mark(); this.render(); } }, '+ Column')));
  }

  colRow(t, c, i, lock) {
    const cols = t.columns;
    const ch = () => this.mark();
    const txt = (k, ph, w = '8em') => el('input', { type: 'text', value: c[k] ?? '', placeholder: ph, disabled: lock, style: `width:${w}`, oninput: (e) => { c[k] = e.target.value; ch(); } });
    const flag = (k, label, title) => el('label', { class: 'check', title }, el('input', { type: 'checkbox', checked: !!c[k], disabled: lock, onchange: (e) => { if (e.target.checked) c[k] = true; else delete c[k]; ch(); } }), el('span', {}, label));
    let details = null;
    if (c.type === 'choice' || c.type === 'multi') {
      const lists = Object.keys(this.S.config.lists || {});
      details = el('span', { class: 'inline' },
        el('select', { 'aria-label': 'From', disabled: lock, onchange: (e) => { if (e.target.value === '_own') { delete c.list; c.options ||= ['Other']; } else { c.list = e.target.value; delete c.options; } ch(); this.render(); } },
          el('option', { value: '_own', selected: !c.list }, 'Its own options'), lists.map((n) => el('option', { value: n, selected: c.list === n }, `Dropdowns: ${n}`))),
        c.list ? null : el('input', { type: 'text', class: 'tbl-options', value: (c.options || []).join('; '), placeholder: 'A; B; Other', disabled: lock, style: 'width:14em',
          title: 'The choices, separated by ;', oninput: (e) => { c.options = e.target.value.split(';').map((x) => x.trim()).filter(Boolean); ch(); } }));
    } else if (c.type === 'link' || c.type === 'links') {
      details = el('span', { class: 'inline' },
        el('select', { 'aria-label': 'Links to', disabled: lock, onchange: (e) => { c.target = e.target.value; ch(); } },
          [['sightings', 'Sightings (SigNo)'], ['events', 'Events (EventNo)']].map(([v, l]) => el('option', { value: v, selected: (c.target || 'sightings') === v }, l))),
        txt('where', 'only where… e.g. EventType is Drone flight', '15em'));
      c.target ||= 'sightings';
    } else if (c.type === 'float') details = txt('unit', 'unit (m, kn…)', '6em');
    else if (c.type === 'derived') {
      const kind = c.derive?.since_prev ? 'since_prev' : 'duration';
      const others = cols.filter((x) => x.type === 'time').map((x) => x.key);
      details = el('span', { class: 'inline' },
        el('select', { disabled: lock, onchange: (e) => { c.derive = e.target.value === 'duration' ? { duration: others.slice(0, 2) } : { since_prev: [] }; ch(); this.render(); } },
          el('option', { value: 'duration', selected: kind === 'duration' }, 'Duration between'), el('option', { value: 'since_prev', selected: kind === 'since_prev' }, 'Time since the previous row of')),
        el('input', { type: 'text', disabled: lock, style: 'width:12em', value: (c.derive?.[kind] || []).join(', '), placeholder: kind === 'duration' ? 'Start, End (time columns)' : 'group columns, e.g. Follow, Animal',
          oninput: (e) => { c.derive = { [kind]: e.target.value.split(',').map((x) => x.trim()).filter(Boolean) }; ch(); } }));
    } else if (c.type === 'time') details = flag('now_button', 'Now button', 'An empty cell shows a Now button');
    const opts = el('span', { class: 'inline tbl-flags' },
      flag('required', 'Required', 'The Error check flags it when blank (in a later version)'),
      c.type !== 'derived' ? flag('copy_forward', 'Copy forward', 'A new row starts with the value of the row before') : null,
      flag('skip', 'Skip', 'The cursor of a new row jumps over it'),
      c.type === 'link' || c.type === 'links' ? flag('from_selection', 'From selection', 'A new row starts with the selected row of the table it links to') : null,
      ['int', 'float'].includes(c.type) ? flag('na', 'NA', 'Also takes NA') : null,
      txt('help', 'help line', '10em'));
    const move = (from, to) => { cols.splice(to, 0, cols.splice(from, 1)[0]); ch(); this.render(); setTimeout(() => document.querySelectorAll('#tbl-columns .drag-handle')[to]?.focus(), 0); };
    return el('tr', {},
      el('td', { class: 'drag-cell' }, lock ? null : rowHandle(i, cols.length, move), ` ${i + 1}`),
      el('td', {}, txt('key', 'Key', '7em')),
      el('td', {}, txt('label', 'Label', '8em')),
      el('td', {}, el('select', { 'aria-label': 'Type', class: 'tbl-type', disabled: lock, onchange: (e) => { c.type = e.target.value; ch(); this.render(); } },
        TYPE_GROUPS.map(([g, types]) => el('optgroup', { label: g }, types.map(([v, l]) => el('option', { value: v, selected: c.type === v }, l)))))),
      el('td', {}, details),
      el('td', {}, opts),
      el('td', { class: 'inline' }, lock ? null : [
        el('button', { class: 'danger', title: 'Remove the column', onclick: () => { cols.splice(i, 1); ch(); this.render(); } }, '✕')]));
  }

  async addPreset(key) {
    if (!key) { toast('Choose a preset first.', 'warn'); return; }
    const p = (this.S.config.table_presets || {})[key];
    if (!p) return;
    const et = p.owns_event?.type;
    const ets = this.S.config.lists.event_types || [];
    if (et && !ets.some((r) => r.name === et)) {
      const ok = await modal({ title: `Add “${et}” to Event types?`, body: el('p', {}, `The ${p.label} table owns a “${et}” event for each row, so it needs that event type in Templates → Dropdowns → Event types.`),
        buttons: [{ label: 'Cancel', value: false }, { label: `Add ${et}`, primary: true, value: true }] });
      if (!ok) return;
      const info = (this.S.config.table_event_types || {})[et] || ['', ''];
      const rows = [...ets.filter((r) => r.name !== 'Other'), { name: et, color: info[0], event_code: info[1] }, ...ets.filter((r) => r.name === 'Other')];
      try { await api('/api/config/list', { list: 'event_types', rows }); } catch { return; }
    }
    this.start();
    this.draft.push(clone(p));
    this.sel = this.draft.length - 1;
    this.mark();
    this.render();
  }

  addBlank() {
    this.start();
    let n = 1;
    while (this.draft.some((x) => x.key === `table${n}`)) n++;
    this.draft.push({ key: `table${n}`, label: `Table ${n}`, file: `table${n}`, number: { column: 'No', prefix: '' },
      standard: { time: true, position: true, heading: false, notes: true }, columns: [] });
    this.sel = this.draft.length - 1;
    this.mark();
    this.render();
  }

  async save() {
    const box = $('#tables-errors');
    try {
      const r = await fetch('/api/config/tables', { method: 'POST', body: JSON.stringify({ tables: this.draft }) }).then((x) => x.json());
      if (!r.ok) {
        box.replaceChildren(el('div', { class: 'warnbox', id: 'tables-problems' }, el('b', {}, 'Not saved — please fix:'), el('ul', {}, String(r.error || '').split('\n').map((p) => el('li', {}, p)))));
        return;
      }
      box.replaceChildren();
      this.draft = null; this.dirty = false;
      toast(`Tables saved (${r.tables.length}). They’re used from the next survey you start.`, 'info');
    } catch { toast('Saving the tables failed.', 'error'); }
  }
}
