// Custom linked tables (0.65): link cells as chips, the row pickers for link cells, the Links panel and the
// linked-row tint. Links hold plain numbers: SightNo for Sightings, the table's number column for the
// template's tables (0.68: e.g. Blow's Flight → Drones). A link to a resight is kept as picked, and counted
// for its original. The Events tab is made from the tables, so a selected Events row stands for its own row.
import { $, el, timeParts } from './util.js';

export function isLink(c) { return c && (c.type === 'link' || c.type === 'links'); }
export function linkNums(v) { return String(v || '').split(';').map((s) => s.trim()).filter(Boolean); }

export class Links {
  constructor(app) {
    this.app = app;
    try { this.panelOn = localStorage.getItem('wsr.links.panel') !== '0'; } catch { this.panelOn = true; }
  }

  get S() { return this.app.S; }
  rows(tab) { return this.S.tables[tab]?.rows || []; }
  custom() { return this.S.schema.custom || Object.keys(this.S.schema.tabs).filter((k) => this.S.schema.tabs[k].custom); }

  key(tab) { return tab === 'sightings' ? 'SightNo' : this.S.schema.tabs[tab]?.custom ? this.S.schema.tabs[tab].seq : null; }
  name(tab, no = '') {
    if (tab === 'sightings') return `sighting ${no}`.trim();
    const t = this.S.schema.tabs[tab];
    return t ? `${t.title} row ${t.prefix || ''}${no}`.trim() : `${tab} ${no}`.trim();
  }
  byNo(tab, no) { const k = this.key(tab); return k ? this.rows(tab).find((r) => String(r[k]) === String(no)) : undefined; }
  // 0.68: an Events row stands for its own row (a Drones row, an Other events row)
  source(row) {
    if (!row || !row.SrcTab) return null;
    const r = this.rows(row.SrcTab).find((x) => x.RowID === row.SrcRowID);
    return r ? { tab: row.SrcTab, row: r } : null;
  }
  // a custom row in a few words: "D3 · 10:58 · Drone flight"
  rowWords(tab, r) {
    const t = this.S.schema.tabs[tab];
    const p = timeParts(r.DateTime, this.app.clock());
    const ev = t.event_column ? r[t.event_column] : t.event_type;
    const id = t.columns.find((c) => c.key === 'ID') ? r.ID : '';
    return [`${t.prefix || ''}${r[t.seq] ?? ''}`, p ? p.time.slice(0, 5) : '', ev || '', id || ''].filter(Boolean).join(' · ');
  }

  // the original of a sighting (itself when it isn't a resight)
  originalNo(no) {
    const r = this.byNo('sightings', no);
    return r && r.ResightOf && this.byNo('sightings', r.ResightOf) ? String(r.ResightOf) : String(no);
  }

  // what a chip says: "14 · HW-07", "19 · HW-07 (resight of 18)", "D3 · 10:58 · Drone flight"
  label(tab, no) {
    const r = this.byNo(tab, no);
    const pre = this.S.schema.tabs[tab]?.prefix || '';
    if (!r) return { text: `${tab === 'sightings' ? '' : pre}${no}`, broken: true, title: `There's no ${this.name(tab, no)} (it may have been deleted or renumbered)` };
    if (tab !== 'sightings') return { text: this.rowWords(tab, r), row: r, title: `${this.S.schema.tabs[tab].title} ${pre}${no} — click to go there` };
    const sp = (this.S.config.lists.species || []).find((x) => x.name === r.Species);
    const tag = r.FieldID || sp?.species_code || r.Species || '';
    const re = r.ResightOf && this.byNo('sightings', r.ResightOf);
    return { text: `${no}${tag ? ` · ${tag}` : ''}${re ? ` (resight of ${r.ResightOf})` : ''}`, row: r,
      title: `Sighting ${no}${r.Species ? `: ${r.Species}` : ''}${r.Count ? ` ×${r.Count}` : ''}${re ? `, a resight of ${r.ResightOf}` : ''} — click to go there` };
  }

  chip(tab, no) {
    const l = this.label(tab, no);
    return el('button', { class: `link-chip${l.broken ? ' broken' : ''}`, title: l.title, 'data-target': tab, 'data-no': no,
      onmousedown: (e) => e.stopPropagation(),
      onclick: (e) => { e.stopPropagation(); if (l.row) this.app.selectRow(tab, l.row.RowID, null, { flash: true }); } }, l.text);
  }

  chips(c, v) { return linkNums(v).map((n) => this.chip(c.target, n)); }

  // the rows a link cell can pick, newest first; resights indented under their original
  // a link column's "where" (Rules wording): the simple tests are checked here (is, is not, is one of)
  matches(c, r) {
    if (!c.where) return true;
    return c.where.split(/\s+AND\s+/).every((part) => {
      const m = /^(\S+)\s+(is not|is one of|is)\s+(.*)$/.exec(part.trim());
      if (!m) return true;
      const v = String(r[m[1]] ?? '').toLowerCase(), want = m[3].trim().toLowerCase();
      if (m[2] === 'is') return v === want;
      if (m[2] === 'is not') return v !== want;
      return want.split('|').map((x) => x.trim()).includes(v);
    });
  }

  items(c, row) {
    const tab = c.target;
    const rows = [...this.rows(tab)].reverse().filter((r) => this.matches(c, r));
    if (tab !== 'sightings') {             // 0.68: a row of one of the template's tables
      const t = this.S.schema.tabs[tab];
      if (!t) return [];
      return rows.map((r) => { const w = this.rowWords(tab, r);
        return { name: String(r[t.seq] ?? ''), code: `${t.prefix || ''}${r[t.seq] ?? ''}`, extra: w, definition: w }; });
    }
    const out = [];
    const orig = rows.filter((r) => !(r.ResightOf && this.byNo('sightings', r.ResightOf)));
    for (const r of orig) {
      const sp = (this.S.config.lists.species || []).find((x) => x.name === r.Species);
      const p = timeParts(r.DateTime, this.app.clock());
      const desc = [r.Species, r.FieldID, r.Count ? `×${r.Count}` : '', p ? p.time : ''].filter(Boolean).join(' · ');
      out.push({ name: String(r.SightNo), code: sp?.species_code || '', extra: desc, definition: desc });
      if (!this.S.config.settings.link_resights) continue;      // 0.69.1: off by default: only first sightings
      for (const x of rows.filter((y) => String(y.ResightOf) === String(r.SightNo)).reverse()) {
        const q = timeParts(x.DateTime, this.app.clock());
        const d2 = `↳ resight of ${r.SightNo}${x.FieldID ? ` · ${x.FieldID}` : ''}${q ? ` · ${q.time}` : ''}`;
        out.push({ name: String(x.SightNo), code: 'resight', extra: d2, definition: d2 });
      }
    }
    // Drones' Animals: the sightings between launch and landing first
    const a = row && row.Launch, b = row && row.Land;
    if (c.type === 'links' && a) {
      const t0 = Date.parse(a), t1 = b ? Date.parse(b) : Infinity;
      const inside = (n) => { const r = this.byNo('sightings', n); const t = r && Date.parse(r.DateTime); return t >= t0 - 600000 && t <= t1 + 600000; };
      out.sort((x, y) => inside(y.name) - inside(x.name));
    }
    return out;
  }

  // ---------------------------------------------------------------- what links to a row
  // [{tab, col, row}] of custom rows whose link cells point at this row (a sighting's resights included)
  linkedFrom(tab, row) {
    if (!this.key(tab)) return [];
    const no = String(row[this.key(tab)]);
    const nos = new Set([no]);
    if (tab === 'sightings') for (const r of this.rows('sightings')) if (String(r.ResightOf) === no) nos.add(String(r.SightNo));
    const out = [];
    for (const k of this.custom()) {
      for (const c of this.S.schema.tabs[k].columns) {
        if (!isLink(c) || c.target !== tab || c.show_in_links_panel === false) continue;
        for (const r of this.rows(k)) {
          const hit = linkNums(r[c.key]).find((n) => nos.has(n));
          if (hit) out.push({ tab: k, col: c, row: r, via: hit !== no ? hit : null });
        }
      }
    }
    return out;
  }

  // the rows to tint in every tab while a sighting or an event is selected
  tintSet() {
    const s = this.focus;
    if (!s) return null;
    const set = new Set();
    for (const x of this.linkedFrom(s.tab, s.row)) set.add(x.row.RowID);
    if (s.via) set.add(s.via);              // the Events row it was selected from
    return set;
  }

  onSelect(tab, id) {
    const row = this.rows(tab).find((r) => r.RowID === id);
    const prev = this.focus;
    // what other rows link to: a sighting, a row of a table that is linked to, an Events row's own row
    const src = tab === 'events' ? this.source(row) : null;
    const target = (k) => k === 'sightings' || this.custom().some((x) => this.S.schema.tabs[x].columns.some((c) => isLink(c) && c.target === k));
    this.focus = src && target(src.tab) ? { ...src, via: row.RowID } : row && tab !== 'events' && target(tab) ? { tab, row } : (row && tab !== 'events' ? this.focus : null);
    this.selected = row ? { tab, row } : null;
    if ((prev?.row?.RowID || null) !== (this.focus?.row?.RowID || null)) {
      for (const k of [...this.custom(), 'events']) this.app.grids[k]?.render();
    }
    this.renderPanel();
  }

  // ---------------------------------------------------------------- the Links panel
  togglePanel() {
    this.panelOn = !this.panelOn;
    try { localStorage.setItem('wsr.links.panel', this.panelOn ? '1' : '0'); } catch {}
    document.querySelectorAll('.links-toggle').forEach((b) => b.classList.toggle('active', this.panelOn));
    this.renderPanel();
  }

  hasLinks() { return this.custom().some((k) => this.S.schema.tabs[k].columns.some(isLink)); }

  renderPanel() {
    document.querySelectorAll('.links-panel').forEach((p) => p.remove());
    document.querySelectorAll('.tab-pane.with-links').forEach((p) => p.classList.remove('with-links'));
    const sel = this.selected;
    if (!this.panelOn || !sel || !this.hasLinks()) return;
    const pane = $(`#pane-${sel.tab}`);
    if (pane?.querySelector('.links-toggle')?.hidden) return;          // 0.70.3: no Links button on this table, no panel
    let { tab } = sel;
    let row = this.rows(tab).find((r) => r.RowID === sel.row.RowID);
    if (tab === 'events') ({ tab, row } = this.source(row) || {});    // 0.68: the Events row's own row
    if (!row || !pane || !(tab === 'sightings' || this.S.schema.tabs[tab]?.custom)) return;
    const spec = this.S.schema.tabs[tab];
    const title = tab === 'sightings' ? `Sighting ${row.SightNo}` : `${spec.title} ${spec.prefix || ''}${row[spec.seq] ?? ''}`;
    const to = [];
    const problems = [];
    if (spec.custom) {
      for (const c of spec.columns.filter(isLink)) {
        const nums = linkNums(row[c.key]);
        to.push(el('div', { class: 'lp-line' }, el('span', { class: 'lp-col' }, c.label), nums.length ? this.chips(c, row[c.key]) : el('span', { class: 'hint' }, '—')));
        for (const n of nums) if (!this.byNo(c.target, n)) problems.push(`${c.label}: there's no ${this.name(c.target, n)}.`);
      }
    }
    if (sel.tab === 'events') to.unshift(el('div', { class: 'lp-line' }, el('span', { class: 'lp-col' }, 'Its row'), this.chip(tab, row[spec.seq])));
    if (tab === 'sightings' && row.ResightOf) to.push(el('div', { class: 'lp-line' }, el('span', { class: 'lp-col' }, 'Resight of'), this.chip('sightings', row.ResightOf)));
    // linked from: grouped by table (and by column when a table links here twice)
    const from = this.linkedFrom(tab, row);
    const groups = new Map();
    for (const x of from) {
      const t = this.S.schema.tabs[x.tab];
      const twice = t.columns.filter((c) => isLink(c) && c.target === tab).length > 1;
      const g = `${t.title}${twice ? ` · ${x.col.group || x.col.label}` : ''}`;
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g).push(x);
    }
    const fromEls = [...groups].map(([g, xs]) => el('div', { class: 'lp-group' }, el('b', {}, `${g} (${xs.length})`),
      el('div', { class: 'lp-chips' }, xs.map((x) => {
        const t = this.S.schema.tabs[x.tab];
        const p = timeParts(x.row.DateTime, this.app.clock());
        return el('button', { class: 'link-chip from', title: `Go to ${t.title} ${t.prefix || ''}${x.row[t.seq]}${x.via ? ` (linked to resight ${x.via})` : ''}`,
          onclick: () => this.app.selectRow(x.tab, x.row.RowID, null, { flash: true }) },
        `${t.prefix || ''}${x.row[t.seq]}${p ? ` · ${p.time.slice(0, 5)}` : ''}${x.via ? ` (via ${x.via})` : ''}`);
      }))));
    const panel = el('aside', { class: 'links-panel', 'aria-label': 'Links' },
      el('div', { class: 'lp-head' }, el('b', {}, `Links · ${title}`), el('span', { class: 'grow' }),
        el('button', { class: 'pane-btn', title: 'Hide the Links panel (the Links button shows it again)', onclick: () => this.togglePanel() }, '✕')),
      to.length ? el('div', { class: 'lp-sec' }, el('h5', {}, 'Links to'), to) : null,
      el('div', { class: 'lp-sec' }, el('h5', {}, 'Linked from'), fromEls.length ? fromEls : el('p', { class: 'hint' }, 'Nothing links here.')),
      problems.length ? el('div', { class: 'lp-sec lp-problems' }, el('h5', {}, 'Problems'), problems.map((p) => el('p', {}, p))) : null);
    pane.append(panel);
    pane.classList.add('with-links');
  }
}
