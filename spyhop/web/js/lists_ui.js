// 0.102: Template → Dropdowns: a list of the team's own can have columns of its own (a catalog's Name, Sex,
// Sample need…): Columns… adds them; their values are typed in the list like its other columns.
import { $, el, modal, toast, api, confirmBox } from './util.js';


export function ownList(app, key) { return (app.S.config.custom_lists || []).find((x) => x.key === key); }

// the columns of a list of the team's own: [{key, label, type, options, picker}]
export function ownColumns(app, key) { return ownList(app, key)?.columns || []; }

// what a list's entry shows beside its label in a table's drop-down (its columns ticked "In the drop-down")
export function pickerText(app, key, r) {
  return ownColumns(app, key).filter((c) => c.picker).map((c) => r[c.key]).filter(Boolean).join(' · ');
}

// the list as saved, with its rows (Other left out: Spyhop always adds it)
function savedList(app, key) {
  const x = ownList(app, key);
  return { key, label: x.label, hide: [...(x.hide || [])], columns: (x.columns || []).map((c) => ({ ...c })), rows: (app.S.config.lists[key] || []).map((r) => ({ ...r })) };
}

async function saveList(app, list) {
  const lists = app.ownLists().map((l) => (l.key === list.key ? list : { ...l, columns: ownColumns(app, l.key) }));
  await api('/api/config/own-lists', { lists });
}

// ---------------------------------------------------------------- Columns…
export async function columnsDialog(app, key) {
  if (app.ddDrafts?.[key]) { toast('Save or revert the list’s changes first.', 'warn'); return; }
  const list = savedList(app, key);
  const cols = list.columns;
  const TYPES = app.S.config.list_column_types || { text: 'Text', number: 'Number', choice: 'One choice', multi: 'Several choices' };
  const body = el('div', { class: 'lc-dlg' });
  // 0.105: Code and Definition can be switched off (a catalog uses neither)
  const used = (k) => list.rows.some((r) => r.name !== 'Other' && String(r[k] || '').trim());
  const base = (k, label, help) => el('label', { class: 'check' }, el('input', { type: 'checkbox', id: `lc-${k}`, checked: !list.hide.includes(k),
    onchange: (e) => { list.hide = e.target.checked ? list.hide.filter((x) => x !== k) : [...list.hide, k]; } }), el('span', {}, label, el('span', { class: 'hint' }, ` — ${help}`)));
  const draw = () => body.replaceChildren(
    el('div', { class: 'checks', id: 'lc-base' }, el('span', { class: 'hint' }, 'Label (always), and:'),
      base('code', 'Code', 'shown beside the label in the drop-down, and found by typing'),
      base('definition', 'Definition', 'shown when the pointer is over an entry')),
    el('p', { class: 'hint' }, 'Columns of the list’s own (e.g. a catalog’s Name, Sex and Sample need). A table can copy them into its rows: in Template → Tables, a Worked out column “Copied from the list entry in…”.'),
    el('table', { class: 'summary edit-table', id: 'lc-table' },
      el('thead', {}, el('tr', {}, ['Name', 'Type', 'Choices (blank: any value)', 'In the drop-down', ''].map((h) => el('th', {}, h)))),
      el('tbody', {}, cols.map((c, i) => el('tr', {},
        el('td', {}, el('input', { type: 'text', value: c.label, size: 14, 'data-f': 'label', oninput: (e) => { c.label = e.target.value; } })),
        el('td', {}, el('select', { 'data-f': 'type', onchange: (e) => { c.type = e.target.value; draw(); } },
          Object.entries(TYPES).map(([v, l]) => el('option', { value: v, selected: c.type === v }, l)))),
        el('td', {}, ['choice', 'multi'].includes(c.type) ? el('input', { type: 'text', size: 22, 'data-f': 'options', value: (c.options || []).join(', '), placeholder: 'e.g. M, F, X',
          oninput: (e) => { c.options = e.target.value.split(/[;,]/).map((x) => x.trim()).filter(Boolean); } }) : null),
        el('td', {}, el('input', { type: 'checkbox', 'data-f': 'picker', checked: !!c.picker, title: 'Shown beside the label in the tables’ drop-down (and found by typing)', onchange: (e) => { c.picker = e.target.checked; } })),
        el('td', {}, el('button', { class: 'danger-outline', title: 'Remove the column (and its values)', onclick: () => { cols.splice(i, 1); draw(); } }, '✕')))))),
    el('button', { id: 'lc-add', onclick: () => { cols.push({ label: '', type: 'text', picker: false }); draw(); setTimeout(() => body.querySelector('tbody tr:last-child input')?.focus(), 0); } }, 'Add column'),
    el('div', { id: 'lc-errors' }));
  draw();
  await modal({ title: `${list.label}: columns`, body, width: 'min(46em, 96vw)',
    buttons: [{ label: 'Cancel', value: false }, { label: 'Save', primary: true, value: 'save' }],
    onOpen: (box, close) => {
      // Save stays in the box on problems (they're shown in it)
      const btn = [...box.querySelectorAll('.modal-buttons button')].at(-1);
      const save = async (e) => {
        e.stopImmediatePropagation(); e.preventDefault();
        const lose = list.hide.filter((k) => !(ownList(app, key).hide || []).includes(k) && used(k));
        if (lose.length && !await confirmBox(`Remove ${lose.map((k) => (k === 'code' ? 'Code' : 'Definition')).join(' and ')}?`,
          `Some entries have ${lose.length > 1 ? 'codes or definitions' : lose[0] === 'code' ? 'a code' : 'a definition'}: they’ll be removed from the list (Undo can’t bring them back).`, 'Remove', true)) return;
        try {
          await saveList(app, { ...list, columns: cols.filter((c) => c.label.trim()).map((c) => ({ ...c, label: c.label.trim() })) });
        } catch (err) {
          $('#lc-errors').replaceChildren(el('div', { class: 'warnbox' }, el('b', {}, 'Not saved:'), el('ul', {}, String(err.message || '').split('\n').map((l) => el('li', {}, l)))));
          return;
        }
        close(true);
        await app.reload?.();
        app.renderDropdowns();
        toast('Columns saved.', 'info');
      };
      btn.addEventListener('click', save, true);
      return false;
    } });
}
