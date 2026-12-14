// Custom linked tables (0.65): link cells as chips and the row pickers for link cells (0.104: no Links panel; 0.73.2:
// no linked-row tint). Links hold plain numbers: SightNo for Sightings, the table's number column for the
// template's tables (0.68: e.g. Blow's Flight → Drones). A link to a resight is kept as picked, and counted
// for its original. The Events tab is made from the tables, so a selected Events row stands for its own row.
import { el, timeParts } from './util.js';

export function isLink(c) { return c && (c.type === 'link' || c.type === 'links'); }
export function linkNums(v) { return String(v || '').split(';').map((s) => s.trim()).filter(Boolean); }

export class Links {
  constructor(app) {
    this.app = app;
  }

  // 0.98: this computer's choice (the map display), shown by default; was the browser's

  get S() { return this.app.S; }
  rows(tab) { return this.S.tables[tab]?.rows || []; }
  custom() { return this.S.schema.custom || Object.keys(this.S.schema.tabs).filter((k) => this.S.schema.tabs[k].custom); }

  key(tab) { return tab === 'sightings' ? 'SightNo' : this.S.schema.tabs[tab]?.custom ? this.S.schema.tabs[tab].seq : null; }
  // 0.94: a row's number as shown outside its table, with the table's prefix (drones_3; saved as 3)
  shown(tab, no) { const p = tab === 'sightings' ? '' : this.S.schema.tabs[tab]?.prefix || ''; return no === '' || no == null ? '' : `${p}${no}`; }
  name(tab, no = '') {
    if (tab === 'sightings') return `sighting ${no}`.trim();
    const t = this.S.schema.tabs[tab];
    return t ? (t.prefix ? this.shown(tab, no) : `${t.title} row ${no}`.trim()) : `${tab} ${no}`.trim();
  }
  byNo(tab, no) { const k = this.key(tab); return k ? this.rows(tab).find((r) => String(r[k]) === String(no)) : undefined; }
  // 0.68: an Events row stands for its own row (a Drones row, an Events row)
  source(row) {
    if (!row || !row.SrcTab) return null;
    const r = this.rows(row.SrcTab).find((x) => x.RowID === row.SrcRowID);
    return r ? { tab: row.SrcTab, row: r } : null;
  }
  // a custom row in a few words: "drones_3 · 10:58" (0.94; 0.68–0.93 added the event type and ID)
  rowWords(tab, r) {
    const t = this.S.schema.tabs[tab];
    const p = timeParts(r.DateTime, this.app.clock());
    return [this.shown(tab, r[t.seq]), p ? p.time.slice(0, 5) : ''].filter(Boolean).join(' · ');
  }
  // its event type and ID, for a chip's title
  rowMore(tab, r) {
    const t = this.S.schema.tabs[tab];
    const ev = t.event_column ? r[t.event_column] : t.event_type;
    const id = t.columns.find((c) => c.key === 'ID') ? r.ID : '';
    return [ev, id].filter(Boolean).join(', ');
  }

  // what a chip says: "14 · HW-07", "19 · HW-07 (resight of 18)", "drones_3 · 10:58"
  label(tab, no) {
    const r = this.byNo(tab, no);
    if (!r) return { text: this.shown(tab, no), broken: true, title: `There's no ${this.name(tab, no)} (it may have been deleted or renumbered)` };
    if (tab !== 'sightings') { const more = this.rowMore(tab, r); return { text: this.rowWords(tab, r), row: r, title: `${this.S.schema.tabs[tab].title} ${no}${more ? ` (${more})` : ''} — click to go there` }; }
    const sp = (this.S.config.lists.species || []).find((x) => x.name === r.Species);
    const tag = r.FieldID || sp?.code || r.Species || '';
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
        const more = this.rowMore(tab, r);
        return { name: String(r[t.seq] ?? ''), code: '', extra: [w.split(' · ').slice(1).join(' · '), more].filter(Boolean).join(' · '), definition: [w, more].filter(Boolean).join(' · ') }; });
    }
    const out = [];
    const orig = rows.filter((r) => !(r.ResightOf && this.byNo('sightings', r.ResightOf)));
    for (const r of orig) {
      const sp = (this.S.config.lists.species || []).find((x) => x.name === r.Species);
      const p = timeParts(r.DateTime, this.app.clock());
      const desc = [r.Species, r.FieldID, r.Count ? `×${r.Count}` : '', p ? p.time : ''].filter(Boolean).join(' · ');
      out.push({ name: String(r.SightNo), code: sp?.code || '', extra: desc, definition: desc });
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

}
