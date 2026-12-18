// 0.118: checklists (checklists.py). The template's checklists are shown by their triggers: the ones clicked here
// (Start New Survey…, End Survey, Close Survey, Export Data…, Spyhop opening, Tools → Checklists) and the ones the
// rows call for (Effort on or off, a row added, a column set to a value). Template → Checklists edits them; Tools →
// Checklists lists them and each time one was gone through in the open survey.
// 0.120: an open checklist is a floating panel over Spyhop, not a window that blocks it: the map, the tables and
// the tabs stay usable while it's open. It's dragged by its title and resized from its corner (both kept on this
// computer; lower right at first), folded into a chip in the status bar (–), and closed (✕: finish later). Several
// can be open: one in the panel, the others as chips. On a phone it's a sheet over the bottom of the screen. Only
// the computer or device that opened it shows it: one shown by a row opens where that row was added.
import { el, api, modal, toast, rowHandle, confirmBox } from './util.js';

const ACTION_TABS = { crew: 'dropdowns', dropdowns: 'dropdowns', tables: 'tablesconfig', settings: 'settings', inputs: 'inputs',
  backups: 'backups', details: 'survey', qc: 'qc', summary: 'summary' };
const GEOM_KEY = 'wsr.checklistPanel';

export class Checklists {
  constructor(app) {
    this.app = app;
    this.open = [];           // checklists open here: { key, run, pending, goLabel, resolve, last, sig }
    this.cur = null;          // the one in the panel (null: all folded into chips)
    this.panel = null;
    this.timer = null;
  }

  get S() { return this.app.S; }
  defs() { return this.S.config.checklists || []; }
  info() { return this.S.config.checklists_info || { triggers: {}, kinds: {}, actions: {}, modes: {} }; }
  def(key) { return this.defs().find((c) => c.key === key); }
  has(on) { return this.canTick() && this.defs().some((c) => c.trigger.on === on); }
  state() { return this.S.checklists || { runs: [], pending: [] }; }
  // the laptop, or a phone or tablet with Events or Full access
  canTick() { return !this.S.viewer || ['events', 'full'].includes(this.S.access); }
  // 0.123: deleting a run: the laptop, or a phone or tablet with Full access
  canDelete() { return !this.S.viewer || this.S.access === 'full'; }
  run(key, n, pending) { return (pending ? this.state().pending : this.state().runs).find((r) => r.key === key && r.run === n); }

  // -- messages
  onMessage(m) {
    this.S.checklists = { runs: m.runs || [], pending: m.pending || [] };
    // 0.123: a run deleted (here or elsewhere): its panel closes, and anything waiting on it goes on as Finish later would
    const d = m.deleted;
    if (d) for (const o of this.open.filter((x) => x.key === d.key && x.run === d.run && !!x.pending === !!d.pending)) this.close(o);
    if (!document.activeElement?.closest('.ck-note')) this.draw();
    else this.paintChips();
    if (this.app.shown('checklists')) this.renderTool();
    if (m.due && this.canTick()) this.due(m.due);
  }

  // shown by a row: only where that row was added (this computer, or that phone or tablet)
  due(d) {
    if (!this.def(d.key) || (d.by || 'laptop') !== (this.S.author || 'laptop')) return;
    this.show(d.key, d.run, !!d.pending);
  }

  // the laptop's window opened: the checklists shown when Spyhop opens (once each time Spyhop starts)
  async opened() {
    if (this.S.viewer || !this.defs().some((c) => c.trigger.on === 'open')) return;
    let r; try { r = await api('/api/checklists/opened', {}); } catch { return; }
    for (const run of r.runs || []) this.show(run.key, run.run, run.pending, '', run);
  }

  // Before something clicked here (Start New Survey…, Close Survey, Export Data…): each checklist of that trigger.
  // True: go on (Continue in the panel). A soft checklist lets it go on with required items left; a hard one only
  // once they're done. The panel doesn't block Spyhop while it waits.
  async gate(on, goLabel) {
    if (!this.canTick()) return true;
    for (const c of this.defs().filter((x) => x.trigger.on === on)) {
      let r; try { r = await api('/api/checklists/run', { key: c.key, reason: on }); } catch { return false; }
      if (r.run.complete) continue;               // 0.119.1: done (or passed) already: go on
      if (await this.show(r.run.key, r.run.run, r.run.pending, goLabel, r.run) !== 'go') return false;
    }
    return true;
  }

  // After something was done here (End Survey): each checklist of that trigger
  async after(on) {
    if (!this.canTick()) return;
    for (const c of this.defs().filter((x) => x.trigger.on === on)) {
      let r; try { r = await api('/api/checklists/run', { key: c.key, reason: on }); } catch { return; }
      this.show(r.run.key, r.run.run, r.run.pending, '', r.run);
    }
  }

  async manual(key) {
    let r; try { r = await api('/api/checklists/run', { key, reason: 'manual' }); } catch { return; }
    this.show(r.run.key, r.run.run, r.run.pending, '', r.run);
  }

  // -- the panel
  // Open a checklist in the panel (the one there folds into a chip). Resolves 'go' (Continue) or 'later' (closed).
  show(key, n, pending, goLabel = '', given = null) {
    if (given) this.merge(given, !!pending);
    let o = this.open.find((x) => x.key === key && x.run === n && !!x.pending === !!pending);
    if (o?.resolve && goLabel) { o.resolve('later'); o.resolve = null; }    // clicked again: this click waits now
    if (!o) { o = { key, run: n, pending: !!pending, last: given }; this.open.push(o); }
    if (goLabel) o.goLabel = goLabel;
    o.sig = null;
    const done = new Promise((res) => { o.resolve = o.goLabel ? res : null; if (!o.goLabel) res('later'); });
    this.cur = o;
    this.draw();
    this.startPoll();
    return done;
  }

  close(o, res = 'later') {
    this.open = this.open.filter((x) => x !== o);
    if (this.cur === o) this.cur = null;
    o.resolve?.(res);
    o.resolve = null;
    this.draw();
    if (this.app.shown('checklists')) this.renderTool();
  }

  fold() { this.cur = null; this.draw(); }
  redraw() { if (this.cur) this.cur.sig = null; this.draw(); }
  unfold(o) { this.cur = o; o.sig = null; this.draw(); this.startPoll(); }

  startPoll() {
    clearInterval(this.timer);
    this.timer = setInterval(() => this.poll(), 5000);
    this.poll();
  }

  // 0.119: Spyhop's own checks: ask how they stand while the panel shows them (it ticks the ones that are true)
  async poll() {
    const o = this.cur;
    if (!o) { clearInterval(this.timer); return; }
    const run = this.current(o);
    if (!run?.items.some((i) => i.kind === 'check')) return;
    try { const r = await api('/api/checklists/refresh', { key: o.key, run: o.run, pending: o.pending }); this.merge(r.run, o.pending); o.last = r.run; } catch { return; }
    if (!document.activeElement?.closest('.ck-note')) this.draw();
  }

  // the run of an open checklist, as this window knows it (moved into the survey if it started meanwhile)
  current(o) {
    let run = this.run(o.key, o.run, o.pending) || (o.last?.key === o.key && o.last.run === o.run ? o.last : null);
    if (o.pending && !this.run(o.key, o.run, true)) {
      const moved = this.state().runs.filter((r) => r.key === o.key).at(-1);
      if (moved && this.state().pending.length === 0) { run = moved; o.pending = false; o.run = moved.run; }
    }
    if (run) o.last = run;
    return run;
  }

  geom() {
    let g = null;
    try { g = JSON.parse(localStorage.getItem(GEOM_KEY) || 'null'); } catch { /* none kept */ }
    return g && typeof g === 'object' ? g : null;
  }

  saveGeom() {
    const b = this.panel?.getBoundingClientRect();
    if (!b || this.panel.classList.contains('sheet')) return;
    try { localStorage.setItem(GEOM_KEY, JSON.stringify({ left: Math.round(b.left), top: Math.round(b.top), width: Math.round(b.width), height: Math.round(b.height) })); } catch { /* not kept */ }
  }

  // where the panel goes: as kept on this computer (kept inside the window), else the lower right
  place() {
    const p = this.panel, W = window.innerWidth, H = window.innerHeight;
    const sheet = W < 640;
    p.classList.toggle('sheet', sheet);
    if (sheet) { p.style.cssText = ''; return; }
    const g = this.geom();
    const w = Math.min(Math.max(g?.width || 440, 300), W - 16), h = Math.min(Math.max(g?.height || Math.min(620, H - 120), 220), H - 16);
    const left = g ? Math.min(Math.max(g.left, 8), W - w - 8) : W - w - 16;
    const top = g ? Math.min(Math.max(g.top, 8), H - h - 8) : H - h - 16;
    Object.assign(p.style, { left: `${left}px`, top: `${top}px`, width: `${w}px`, height: `${h}px` });
  }

  build() {
    const p = this.panel = el('section', { class: 'ck-panel', id: 'ck-panel', role: 'dialog', 'aria-label': 'Checklist' });
    document.body.append(p);
    let drag = null;
    p.addEventListener('pointerdown', (e) => {
      if (!e.target.closest('.ck-head') || e.target.closest('button') || p.classList.contains('sheet')) return;
      const b = p.getBoundingClientRect();
      drag = { dx: e.clientX - b.left, dy: e.clientY - b.top };
      p.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    p.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const b = p.getBoundingClientRect();
      p.style.left = `${Math.min(Math.max(e.clientX - drag.dx, 0), window.innerWidth - b.width)}px`;
      p.style.top = `${Math.min(Math.max(e.clientY - drag.dy, 0), window.innerHeight - 40)}px`;
    });
    const end = () => { if (drag) { drag = null; this.saveGeom(); } };
    p.addEventListener('pointerup', end);
    p.addEventListener('pointercancel', end);
    // resized from its corner (CSS resize): kept once the size settles
    let t = null;
    new ResizeObserver(() => { if (p.hidden) return; clearTimeout(t); t = setTimeout(() => this.saveGeom(), 400); }).observe(p);
    window.addEventListener('resize', () => { if (!p.hidden) this.place(); });
    this.place();
  }

  draw() {
    this.paintChips();
    const o = this.cur;
    if (!o) { if (this.panel) this.panel.hidden = true; return; }
    if (!this.panel) this.build();
    const p = this.panel;
    const run = this.current(o);
    const key = o.key;
    const c = this.def(key) || { mode: 'soft', signoff: true, trigger: { on: run?.reason } };
    const sig = run ? JSON.stringify([key, o.run, o.goLabel, run.marks, run.signed, run.live, run.left, run.passed, run.items.length, c.mode, c.signoff, c.items?.map((i) => [i.id, i.action, i.formats])]) : 'none';
    if (!p.hidden && sig === o.sig) return;
    o.sig = sig;
    const was = p.querySelector('.ck-win')?.scrollTop || 0;
    const sameRun = p.dataset.run === `${key}:${o.run}`;
    p.dataset.run = `${key}:${o.run}`;
    const send = async (url, b) => {
      try { const r = await api(url, { key, run: o.run, pending: o.pending, ...b }); this.merge(r.run, o.pending); o.last = r.run; } catch { /* the message says why */ }
      o.sig = null; this.draw();
    };
    const head = el('div', { class: 'ck-head', title: 'Drag to move it' },
      el('b', { class: 'ck-title' }, c.title || run?.title || 'Checklist'),
      el('button', { type: 'button', id: 'ck-fold', class: 'ck-hbtn', 'aria-label': 'Fold it into the status bar', title: 'Fold it into the status bar (click its chip to open it again)', onclick: () => this.fold() }, '–'),
      el('button', { type: 'button', id: 'ck-close', class: 'ck-hbtn', 'aria-label': 'Finish later', title: 'Finish later (Tools → Checklists has it)', onclick: () => this.close(o, 'later') }, '✕'));
    const body = el('div', { class: 'ck-win' });
    const foot = el('div', { class: 'ck-foot' });
    if (!run) {
      body.append(el('p', { class: 'hint' }, 'This checklist isn’t open any more.'));
      foot.append(el('button', { id: 'ck-later', onclick: () => this.close(o) }, 'Close'));
    } else {
      const can = this.canTick();
      const [done, total] = run.done;
      // the Crew list's people (their full names, else their codes), not NA (an empty watch position) or Other
      const crew = (this.S.config.lists.crew || []).filter((r) => r.name && !['Other', 'NA'].includes(r.name) && r.shown !== 'no')
        .map((r) => r.full_name ? `${r.full_name} (${r.name})` : r.name);
      const hardLeft = c.mode === 'hard' && run.left > 0;
      const sign = c.signoff !== false ? el('div', { class: 'ck-sign' },
        el('label', { class: 'row' }, el('span', {}, 'Signed off by'),
          el('select', { id: 'ck-signoff', disabled: !can || (hardLeft && !run.signed), title: hardLeft ? 'Tick the required items (or mark them N/A) first' : '',
            onchange: (e) => send('/api/checklists/signoff', { by: e.target.value }) },
          el('option', { value: '' }, '—'),
          [...new Set([...crew, ...(run.signed?.by ? [run.signed.by] : [])])].map((nm) => el('option', { value: nm, selected: nm === run.signed?.by }, nm)))),
        run.signed ? el('span', { class: 'hint' }, ` at ${this.time(run.signed.at)}`) : null) : null;
      body.append(
        el('p', { class: 'hint' }, this.info().triggers[run.reason] || '', run.row ? ` (${this.rowLabel(c, run.row)})` : '',
          '. Tick each item as it’s done', run.items.some((i) => i.required) ? '; * items are required' : '', '. Ticks are kept with the survey.'),
        el('div', { class: 'ck-progress' }, el('div', { class: 'ck-bar' }, el('div', { style: { width: `${total ? Math.round(100 * done / total) : 100}%` } })),
          el('b', {}, `${done} of ${total} done`), run.left ? el('span', { class: 'ck-req' }, ` · ${run.left} required left`) : null),
        el('div', { class: 'ck-items' }, run.items.map((it) => this.itemRow(it, run, can, send))), sign);
      const ready = !run.left && (c.signoff === false || !!run.signed);
      foot.append(el('button', { id: 'ck-later', title: o.goLabel ? 'Close it without going on (continue with it later)' : '', onclick: () => this.close(o, 'later') }, o.goLabel ? 'Finish later' : 'Close'));
      if (o.goLabel) {
        foot.append(c.mode === 'hard'
          ? el('button', { id: 'ck-go', class: 'primary', disabled: !ready, title: ready ? '' : 'Tick the required items and sign off first', onclick: () => this.close(o, 'go') }, o.goLabel)
          : el('button', { id: 'ck-go', class: ready ? 'primary' : '', title: ready ? '' : 'Go on without finishing it (it’s kept as it is; it won’t ask again for this one)',
            onclick: async () => {
              if (!ready) { try { await api('/api/checklists/pass', { key, run: o.run, pending: o.pending }); } catch { return; } }
              this.close(o, 'go');
            } }, ready ? o.goLabel : `${o.goLabel} anyway (${run.left ? `${run.left} required left` : 'not signed off'})`));
      }
    }
    p.replaceChildren(head, body, foot);
    const showing = p.hidden;
    p.hidden = false;
    if (showing) this.place();
    body.scrollTop = sameRun ? was : 0;
  }

  // the status bar: a chip for each checklist open here but folded (and the one in the panel, marked)
  paintChips() {
    const box = document.getElementById('sf-checklists');
    if (!box) return;
    box.hidden = !this.open.length;
    box.replaceChildren(...this.open.map((o) => {
      const run = this.current(o);
      const [d, t] = run?.done || [0, 0];
      const left = run?.left || 0;
      return el('button', { type: 'button', class: `ck-chip${o === this.cur ? ' on' : ''}${left ? ' left' : ''}`, 'data-key': o.key,
        title: o === this.cur ? 'Open in the panel: click to fold it' : 'Click to open it',
        onclick: () => (o === this.cur ? this.fold() : this.unfold(o)) },
      `${this.def(o.key)?.title || run?.title || o.key} · ${d} of ${t}`);
    }));
  }

  merge(run, pending) {
    if (!run) return;
    const st = this.state();
    const lst = pending ? st.pending : st.runs;
    const i = lst.findIndex((r) => r.key === run.key && r.run === run.run);
    if (i >= 0) lst[i] = run; else lst.push(run);
    this.S.checklists = st;
  }

  itemRow(it, run, can, send) {
    if (it.kind === 'section') return el('h4', { class: 'ck-section' }, it.text);
    if (it.kind === 'reminder') return el('div', { class: `ck-reminder${it.level ? ' sub' : ''}` }, it.text);
    const m = run.marks[it.id] || {};
    // a button does what the checklist says now (the record keeps the item's words as they were)
    const now = this.def(run.key)?.items.find((x) => x.id === it.id);
    if (now) it = { ...it, action: now.action, formats: now.formats };
    const act = it.action ? el('button', { type: 'button', class: 'ck-act', onclick: (e) => { e.preventDefault(); this.act(it.action, this.def(run.key)?.items.find((x) => x.id === it.id) || it); } },
      this.info().actions[it.action] || it.action) : null;
    const na = it.na ? el('button', { type: 'button', class: `ck-na${m.done === 'NA' ? ' on' : ''}`, disabled: !can, 'aria-pressed': String(m.done === 'NA'),
      onclick: (e) => { e.preventDefault(); send('/api/checklists/tick', { item: it.id, done: m.done === 'NA' ? '' : 'NA' }); } }, 'N/A') : null;
    const live = it.kind === 'check' ? (run.live || {})[it.id] : null;
    const status = live ? el('span', { class: `ck-live ${live.ok === true ? 'ok' : live.ok === false ? 'no' : 'info'}` }, live.text || '…') : null;
    const note = it.kind === 'note' ? el('input', { type: 'text', class: 'ck-note', value: m.note || '', placeholder: 'Note', disabled: !can,
      onchange: (e) => send('/api/checklists/tick', { item: it.id, done: m.done || '', note: e.target.value }) }) : null;
    return el('div', { class: `ck-item${it.level ? ' sub' : ''}${m.done === 'NA' ? ' na' : ''}`, 'data-item': it.id },
      el('input', { type: 'checkbox', checked: m.done === 'yes', disabled: !can || m.done === 'NA', 'aria-label': it.text,
        onchange: (e) => send('/api/checklists/tick', { item: it.id, done: e.target.checked ? 'yes' : '' }) }),
      el('div', { class: 'ck-text' }, el('span', {}, it.text), it.required ? el('span', { class: 'ck-req' }, ' *') : null, status, act, note),
      el('div', { class: 'ck-who' }, na, m.done ? el('span', {}, `${m.by} · ${this.time(m.at)}`) : null));
  }

  act(a, it = {}) {
    const app = this.app;
    if (a === 'replay') { if (app.replay?.span()) app.replay.start(); else app.showTab('survey'); return; }
    if (a === 'export') { app.exportData({ skipChecklists: true, formats: it.formats }); return; }     // 0.119: the template's boxes
    if (a === 'package') { app.savePackage(); return; }
    if (a === 'crew') app.ddTab = 'crew';
    if (ACTION_TABS[a]) app.showTab(ACTION_TABS[a]);
  }

  time(iso) { return (iso || '').slice(11, 16); }

  rowLabel(c, rowId) {
    const tab = c.trigger?.table || (c.trigger?.on?.startsWith('effort') ? 'effort' : '');
    const t = this.S.tables?.[tab];
    const i = t?.rows?.findIndex((r) => r.RowID === rowId) ?? -1;
    return i >= 0 ? `${this.S.schema.tabs[tab]?.title || tab} row ${i + 1}` : 'a row';
  }

  // -- Tools → Checklists
  renderTool() {
    const pane = document.getElementById('pane-checklists');
    if (!pane) return;
    const st = this.state(), I = this.info(), can = this.canTick();
    const all = [...st.pending.map((r) => ({ ...r, pending: true })), ...st.runs];
    pane.replaceChildren(
      el('section', { class: 'settings-sec' }, el('h3', {}, 'Checklists'),
        el('p', { class: 'hint help' }, 'The template’s checklists (Template → Checklists). Each shows by itself when its trigger happens; click Review to go through any of them at any time. Each time one is gone through is kept with the survey (its checklists file, in packages and in Export Data’s CSV files). A checklist already started keeps its items as they were: after editing it, Delete the started one, and the next one starts from the new version.'),
        this.defs().length ? el('table', { class: 'ck-defs' }, el('tbody', {}, this.defs().map((c) => el('tr', { 'data-key': c.key },
          el('td', {}, el('b', {}, c.title)), el('td', { class: 'hint' }, I.triggers[c.trigger.on] || c.trigger.on, this.triggerDetail(c)),
          el('td', {}, el('button', { class: 'ck-run', disabled: !can, onclick: () => this.manual(c.key) }, 'Review'))))))
          : el('p', { class: 'hint' }, 'The template has no checklists.')),
      el('section', { class: 'settings-sec' }, el('h3', {}, this.S.survey ? `Gone through in ${this.S.survey.prefix}` : 'Gone through (for the next survey)'),
        all.length ? el('table', { class: 'ck-runs' }, el('tbody', {}, all.map((r) => el('tr', {},
          el('td', {}, el('b', {}, r.title), r.run > 1 ? ` (${r.run})` : ''), el('td', { class: 'hint' }, `${this.time(r.started)}${r.pending ? ' · waiting for the survey to start' : ''}`),
          el('td', {}, `${r.done[0]} of ${r.done[1]}`, r.left ? el('span', { class: 'ck-req' }, ` · ${r.left} required left`) : ''),
          el('td', { class: 'hint' }, r.signed ? `Signed off by ${r.signed.by}` : 'Not signed off'),
          el('td', { class: 'ck-run-btns' }, el('button', { onclick: () => { const o = this.open.find((x) => x.key === r.key && x.run === r.run); if (o) this.unfold(o); else this.show(r.key, r.run, !!r.pending); } }, r.signed ? 'View' : 'Continue'),
            this.canDelete() ? el('button', { class: 'ck-delete danger-outline', title: 'Delete this run of the checklist (its ticks, notes and sign-off). Its next trigger starts it again from the checklist as it is now.', onclick: () => this.deleteRun(r) }, 'Delete') : null)))))
          : el('p', { class: 'hint' }, 'None yet.')));
  }

  // 0.123: a run deleted, e.g. after the checklist was edited (a run keeps the items it started with)
  async deleteRun(r) {
    const name = `${r.title}${r.run > 1 ? ` (${r.run})` : ''}`;
    if (!await confirmBox('Delete checklist?', `Delete “${name}”? Its ticks, notes and sign-off are removed from ${r.pending ? 'the checklists waiting for the next survey' : 'this survey’s checklist record'}. This can't be undone.\n\nThe next time it comes up (or when you click Review), it starts again from the checklist as it is now.`, 'Delete', true)) return;
    try { await api('/api/checklists/delete', { key: r.key, run: r.run, pending: !!r.pending }); } catch { /* api shows why */ }
  }

  triggerDetail(c) {
    const t = c.trigger;
    if (t.on === 'row') return `: ${this.S.schema.tabs[t.table]?.title || t.table}`;
    if (t.on === 'value') return `: ${this.S.schema.tabs[t.table]?.title || t.table} → ${t.column} is ${t.value}`;
    return '';
  }

  // 0.119: the boxes Export Data… ticks when a checklist's button opens it
  async pickFormats(cur, done) {
    const F = this.info().export_formats || {};
    const boxes = Object.entries(F).map(([k, l]) => el('label', { class: 'check' }, el('input', { type: 'checkbox', value: k, checked: cur.includes(k) }), el('span', {}, l)));
    const ok = await modal({ title: 'Export Data… from this item', body: el('div', { class: 'ck-formats' },
      el('p', { class: 'hint' }, 'The boxes ticked when this item’s button opens Export Data… (those a survey doesn’t have, like images or the NARWC file, are left out). None: the last ones used on the computer.'), boxes),
      buttons: [{ label: 'Cancel', value: false }, { label: 'OK', primary: true, value: true }] });
    if (ok) done(boxes.map((b) => b.querySelector('input')).filter((x) => x.checked).map((x) => x.value));
  }

  // -- Template → Checklists
  tables() {
    return Object.entries(this.S.schema.tabs).filter(([k, t]) => !t.derived && !['marks', 'recordings', 'images', 'events'].includes(k)).map(([k, t]) => [k, t.title || k]);
  }

  renderEditor() {
    const pane = document.getElementById('pane-tplchecklists');
    if (!pane) return;
    const I = this.info();
    const saved = JSON.parse(JSON.stringify(this.defs()));
    const list = this.draft || saved;
    const dirty = !!this.draft && JSON.stringify(this.draft) !== JSON.stringify(saved);
    const edit = () => { if (!this.draft) this.draft = JSON.parse(JSON.stringify(list)); return this.draft; };
    const redraw = () => this.renderEditor();
    const mark = () => { const b = document.getElementById('ck-save'); if (b) { b.classList.add('dirty'); b.textContent = 'Save — unsaved changes'; } };
    if (this.sel == null || this.sel >= list.length) this.sel = 0;
    const c = list[this.sel];
    const sel = (opts, val, attrs, on) => el('select', { ...attrs, onchange: on }, opts.map(([v, l]) => el('option', { value: v, selected: v === val }, l)));
    const side = el('div', { class: 'ck-ed-list' },
      list.map((x, i) => el('button', { class: `ck-ed-pick${i === this.sel ? ' on' : ''}`, 'data-key': x.key, onclick: () => { this.sel = i; redraw(); } },
        el('b', {}, x.title || '(no name)'), el('span', { class: 'hint' }, I.triggers[x.trigger?.on] || ''))),
      el('button', { id: 'ck-new', onclick: () => { edit().push({ title: 'New checklist', trigger: { on: 'manual' }, mode: 'soft', signoff: true, items: [{ kind: 'tick', text: '' }] }); this.sel = this.draft.length - 1; redraw(); } }, '+ New checklist'));
    let main;
    if (!c) main = el('p', { class: 'hint' }, 'No checklists yet: + New checklist adds one.');
    else {
      const t = c.trigger || { on: 'manual' };
      const cols = t.table ? (this.S.schema.tabs[t.table]?.columns || []).filter((x) => !x.hidden && x.key !== 'RowID') : [];
      const col = cols.find((x) => x.key === t.column);
      const opts = col ? (col.options || (col.list ? (this.S.config.lists[col.list] || []).map((r) => r.name) : [])) : [];
      const trig = el('div', { class: 'ck-trig' },
        sel(Object.entries(I.triggers), t.on, { id: 'ck-trigger' }, (e) => { const d = edit()[this.sel]; d.trigger = { on: e.target.value }; if (['row', 'value'].includes(e.target.value)) d.trigger.table = this.tables()[0]?.[0] || ''; redraw(); }),
        ['row', 'value'].includes(t.on) ? sel([['', '— table —'], ...this.tables()], t.table || '', { id: 'ck-trig-table' }, (e) => { const d = edit()[this.sel]; d.trigger.table = e.target.value; d.trigger.column = ''; redraw(); }) : null,
        t.on === 'value' ? sel([['', '— column —'], ...cols.map((x) => [x.key, x.label || x.key])], t.column || '', { id: 'ck-trig-column' }, (e) => { edit()[this.sel].trigger.column = e.target.value; redraw(); }) : null,
        t.on === 'value' ? el('span', {}, ' is ', el('input', { type: 'text', id: 'ck-trig-value', value: t.value || '', list: 'ck-trig-values', style: { width: '12em' },
          oninput: (e) => { edit()[this.sel].trigger.value = e.target.value; mark(); } }), el('datalist', { id: 'ck-trig-values' }, opts.map((o) => el('option', { value: o })))) : null);
      const move = (from, to) => { const it = edit()[this.sel].items; it.splice(to, 0, it.splice(from, 1)[0]); redraw(); };
      const items = c.items || [];
      const rows = items.map((it, j) => el('tr', { class: it.kind === 'section' ? 'ck-ed-sec' : '' },
        el('td', {}, rowHandle(j, items.length, move)),
        el('td', {}, el('div', { style: { paddingLeft: it.level ? '1.8em' : '0' } }, el('input', { type: 'text', class: 'ck-ed-text', value: it.text || '', placeholder: it.kind === 'section' ? 'Section heading' : 'What to do or check',
          oninput: (e) => { edit()[this.sel].items[j].text = e.target.value; mark(); } }))),
        el('td', {}, sel(Object.entries(I.kinds), it.kind || 'tick', { class: 'ck-ed-kind' }, (e) => { const x = edit()[this.sel].items[j]; x.kind = e.target.value; if (x.kind === 'section') x.level = 0; if (x.kind === 'check' && !x.check) x.check = 'gps'; redraw(); }),
          it.kind === 'check' ? sel(Object.entries(I.checks || {}), it.check || 'gps', { class: 'ck-ed-check', title: 'What Spyhop checks: it ticks the item when it’s true' }, (e) => { edit()[this.sel].items[j].check = e.target.value; mark(); }) : null),
        el('td', {}, it.kind === 'section' ? null : el('button', { type: 'button', class: 'ck-ed-indent', title: it.level ? 'Back out (not a sub-item)' : 'Make it a sub-item of the one above',
          onclick: () => { const x = edit()[this.sel].items[j]; x.level = x.level ? 0 : 1; redraw(); } }, it.level ? '⇤' : '⇥')),
        el('td', { class: 'c' }, ['tick', 'note', 'check'].includes(it.kind || 'tick') ? el('input', { type: 'checkbox', class: 'ck-ed-req', checked: !!it.required, 'aria-label': 'Required',
          onchange: (e) => { edit()[this.sel].items[j].required = e.target.checked; mark(); } }) : null),
        el('td', { class: 'c' }, ['tick', 'note', 'check'].includes(it.kind || 'tick') ? el('input', { type: 'checkbox', class: 'ck-ed-na', checked: !!it.na, 'aria-label': 'N/A allowed',
          onchange: (e) => { edit()[this.sel].items[j].na = e.target.checked; mark(); } }) : null),
        el('td', {}, it.kind === 'section' ? null : sel(Object.entries(I.actions), it.action || '', { class: 'ck-ed-action' }, (e) => { edit()[this.sel].items[j].action = e.target.value; redraw(); }),
          it.action === 'export' ? el('button', { type: 'button', class: 'ck-ed-formats', title: 'The boxes Export Data… ticks when opened from this item',
            onclick: () => this.pickFormats(it.formats || [], (f) => { edit()[this.sel].items[j].formats = f; redraw(); }) }, it.formats?.length ? `Formats (${it.formats.length})…` : 'Formats…') : null),
        el('td', {}, el('button', { type: 'button', class: 'ck-ed-del', 'aria-label': 'Remove', onclick: () => { edit()[this.sel].items.splice(j, 1); redraw(); } }, '✕'))));
      main = el('div', { class: 'ck-ed-main' },
        el('div', { class: 'ck-ed-form' },
          el('label', { class: 'row' }, el('span', {}, 'Name'), el('input', { type: 'text', id: 'ck-title', value: c.title || '', oninput: (e) => { edit()[this.sel].title = e.target.value; mark(); } })),
          el('label', { class: 'row' }, el('span', {}, 'Shows'), trig),
          el('label', { class: 'row' }, el('span', {}, 'Required items'), sel(Object.entries(I.modes), c.mode || 'soft', { id: 'ck-mode' }, (e) => { edit()[this.sel].mode = e.target.value; mark(); })),
          el('label', { class: 'row' }, el('span', {}, 'Sign-off'), el('span', {}, el('input', { type: 'checkbox', id: 'ck-signoff-on', checked: c.signoff !== false,
            onchange: (e) => { edit()[this.sel].signoff = e.target.checked; mark(); } }), ' A Signed off by box at the bottom (a name from the Crew list)'))),
        el('table', { class: 'ck-ed-items' }, el('thead', {}, el('tr', {}, el('th', {}), el('th', {}, 'Item'), el('th', {}, 'Kind'), el('th', {}), el('th', {}, 'Required'), el('th', {}, 'N/A'), el('th', {}, 'Button'), el('th', {}))), el('tbody', {}, rows)),
        el('div', { class: 'button-row' },
          el('button', { id: 'ck-add-item', onclick: () => { edit()[this.sel].items.push({ kind: 'tick', text: '' }); redraw(); } }, '+ Item'),
          el('button', { id: 'ck-add-section', onclick: () => { edit()[this.sel].items.push({ kind: 'section', text: '' }); redraw(); } }, '+ Section'),
          el('button', { id: 'ck-delete', class: 'danger', onclick: () => { edit().splice(this.sel, 1); this.sel = 0; redraw(); } }, 'Delete this checklist')));
    }
    pane.replaceChildren(el('section', { class: 'settings-sec' }, el('h3', {}, 'Checklists'),
      el('p', { class: 'hint help' }, 'Lists of things to do and tick, shown when their trigger happens (starting or ending a survey, Effort going on or off, an event, a column set to a value…), on this computer and on phones and tablets with Events or Full access. They’re part of the template, so every team using it sees the same lists; they aren’t locked, so they can change during a survey. Each time one is gone through is kept with the survey.'),
      el('div', { class: 'ck-ed' }, side, main),
      el('div', { class: 'button-row' },
        el('button', { id: 'ck-save', class: `primary${dirty ? ' dirty' : ''}`, onclick: async () => {
          try { await api('/api/config/checklists', { checklists: this.draft || list }); this.draft = null; toast('Checklists saved'); } catch { /* the message says why */ }
        } }, dirty ? 'Save — unsaved changes' : 'Save'),
        el('button', { id: 'ck-revert', disabled: !dirty, onclick: () => { this.draft = null; redraw(); } }, 'Undo changes'))));
  }
}
