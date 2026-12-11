// Tools → NARWC (0.76): export the open survey for the North Atlantic Right Whale Consortium's Sightings and Effort
// database. Shown once switched on (Settings → General → Export tools) or with a template made for it (one with
// NARWC export settings). The format, options and field mapping are the template's NARWC export settings
// (narwc_export, part of the template's data part since 0.77); the server's spyhop/narwc does the work, the same as
// python -m spyhop.narwc. 0.78: the open survey only; 0.91: no template check anywhere (what the file
// would miss is found by Error check and Export, on the survey's data); Export asks where to save the zip.
import { el, api, toast } from './util.js';

const LEVEL = { error: 'Error', warning: 'Warning', info: 'Note' };

export class NarwcTool {
  constructor(app) { this.app = app; this.info = null; this.result = null; this.exported = null; this.draft = null; }

  async load() {
    try { this.info = await api('/api/narwc/info'); } catch { this.info = null; }
    this.draft = JSON.parse(JSON.stringify(this.info?.settings || {}));
    this.render();
  }

  settingsSaved() { return JSON.stringify(this.draft) === JSON.stringify(this.info?.settings); }

  async saveSettings() {          // 0.95: the template's, changeable at any time (0.77–0.94: locked during a survey)
    await this.app.saveSettings({ narwc_export: this.draft }, true);
    this.info.settings = JSON.parse(JSON.stringify(this.draft));
    toast('Saved in the current template (Template → Current to share it).', 'info', 4000);
    this.result = null;
    this.render();
  }

  // 0.95: Tools → NARWC (what it does, Error check and Export) and, in Template → Exports, its settings (format and
  // field mapping, the template's: 0.76–0.94 in Tools → NARWC)
  render() {
    const pane = document.querySelector('#pane-narwc'), box = document.querySelector('#narwc-settings-box');
    if (!pane && !box) return;
    if (!this.info) {
      for (const p of [pane, box]) p?.replaceChildren(el('p', { class: 'hint' }, 'Loading…'));
      if (this.info === null && !this._loading) { this._loading = true; this.load().finally(() => { this._loading = false; }); }
      return;
    }
    const I = this.info, d = this.draft, app = this.app;
    const survey = app.S.survey?.prefix || '';
    const sec = (title, ...kids) => el('section', { class: 'settings-sec' }, el('h3', {}, title), ...kids);
    const set = (k, v) => { d[k] = v; this.render(); };
    const sug = I.suggested;            // 0.88: {format, why} from the open survey's data (one NARWC template for the three)
    const fmt0 = d.format || 'auto';
    const fmt = fmt0 === 'auto' ? (sug?.format || 'pop') : fmt0;
    const short = (k) => I.formats[k].split(' (')[0];
    const row = (label, input, title) => el('label', { class: 'row', title: title || '' }, el('span', { class: 'lbl' }, label), input);

    // -- what it does
    const help = sec('NARWC export',
      el('p', { class: 'hint help' }, `Writes the open survey in the format of the North Atlantic Right Whale Consortium’s Sightings and Effort database (${I.guide}), with a report. `
        + 'Spyhop’s labels are swapped for the codes in the survey’s dropdowns (Template → Dropdowns, Code column), the watch stages come from each Effort entry’s code (its leg type), the track is thinned to one fix per block of the clock, '
        + 'and resights are combined into their first sighting. Nothing in the survey is changed.'),
      el('p', { class: 'hint help' }, 'Press Error check first: it lists what the export can’t turn into the NARWC format (labels with no code, Effort entries with no leg code, a missing aircraft altitude…), with Show to go to the row (the same checks are the NARWC group of Tools → Error check). The data checks (counts and calves, conditions on watch, ID reliability…) are the template’s rules: run Tools → Error check too. Export asks where to save a zip (the CSV file and the report, as HTML and text); a copy is kept in the survey’s exports folder. '
        + 'Then fill in the Consortium’s data submission cover sheet (the report lists the survey details it asks for, with the summary of the day from Survey → Current → Survey notes: write it there before exporting) and send it with the CSV file to the database’s data manager at the New England Aquarium.'),
      el('p', { id: 'narwc-survey' }, survey ? ['Survey: ', el('b', {}, survey), app.S.survey?.active ? '' : ' (ended)'] : el('span', { class: 'hint' }, 'Open a survey (Survey → Saved) to check and export it.')));

    // -- format and options (the altitude unit is in Settings → General, which species were watched for in Template → Data collection)
    const opts = [
      row('Format', el('select', { id: 'narwc-format', onchange: (e) => set('format', e.target.value) },
        el('option', { value: 'auto', selected: fmt0 === 'auto' }, sug ? `Suggested by the data: ${short(sug.format)}` : 'Suggested by the data'),
        Object.entries(I.formats).map(([k, l]) => el('option', { value: k, selected: k === fmt0 }, l)))),
      sug ? el('p', { class: `hint${fmt0 !== 'auto' && fmt0 !== sug.format ? ' warn' : ''}`, id: 'narwc-suggested' },
        `The survey’s data suggest ${short(sug.format)}: ${sug.why}.`,
        fmt0 !== 'auto' && fmt0 !== sug.format ? ` ${short(fmt0)} is chosen instead.` : '') : null,
      row('One track fix every (s)', el('input', { type: 'number', id: 'narwc-interval', min: 1, max: 3600, value: d.fix_interval,
        onchange: (e) => set('fix_interval', Math.max(1, Math.min(3600, +e.target.value || 30))) }), 'The first track point in each block of the clock is kept; Effort rows and sightings are always kept.'),
      fmt === 'pop' ? row('Off watch: LEGSTAGE', el('select', { onchange: (e) => set('offwatch', e.target.value) },
        [['0', '0'], ['', 'blank']].map(([v, l]) => el('option', { value: v, selected: d.offwatch === v }, l)))) : null,
    ];
    const saveBtn = el('button', { id: 'narwc-save', class: this.settingsSaved() ? '' : 'primary', disabled: this.settingsSaved() || !!app.S.viewer, onclick: () => this.saveSettings() }, 'Save settings');
    const formatSec = sec('NARWC export: format', el('div', { class: 'grid2' }, ...opts.filter(Boolean)),
      el('p', { class: 'hint' }, 'Aircraft: ALT is in the altitude unit (Settings → General → Altitude and reticles: a sighting’s own Alt, else the GPS altitude if chosen there, else the default observer altitude), and LEGTYPE says whether every species was watched for (Template → Data collection).'),
      el('div', { class: 'btnrow' }, saveBtn, this.settingsSaved() ? null : el('span', { class: 'hint' }, ' Not saved: Tools → NARWC’s Error check and Export use what’s shown here.')),
      el('p', { class: 'hint' }, 'Part of the template, and can change at any time (also during a survey).'));

    // -- field mapping
    const tabCols = (tab) => (app.S.schema.tabs[tab]?.columns || []).filter((c) => !['RowID', 'DateTime', 'Map', 'Voice'].includes(c.key));
    const src = (f) => (d.mapping && f in d.mapping ? d.mapping[f] : (I.mappable[f].default ? `${I.mappable[f].table}.${I.mappable[f].default}` : ''));
    const setMap = (f, v) => {
      const def = I.mappable[f].default ? `${I.mappable[f].table}.${I.mappable[f].default}` : '';
      const m = { ...(d.mapping || {}) };
      if (v === def) delete m[f]; else m[f] = v;
      set('mapping', m);
    };
    const req = new Set(I.required[fmt]);
    const mapRows = I.columns[fmt].filter((f) => !f.startsWith('BEHAV') || f === 'BEHAV1').map((f0) => {
      const f = f0 === 'BEHAV1' ? 'BEHAV' : f0 === 'GLAREL' ? 'GLARE' : f0;
      if (f0 === 'GLARER') return null;
      const name = f === 'BEHAV' ? 'BEHAV1–15' : f === 'GLARE' ? 'GLAREL, GLARER' : f;
      let how;
      if (I.mappable[f] && (I.mappable_for[fmt] || []).includes(f)) {
        const m = I.mappable[f], v = src(f);
        how = el('select', { 'data-field': f, 'aria-label': `${name} from`, onchange: (e) => setMap(f, e.target.value) },
          el('option', { value: '', selected: v === '' }, m.default ? '(blank)' : '(blank: not recorded)'),
          ...tabCols(m.table).map((c) => el('option', { value: `${m.table}.${c.key}`, selected: v === `${m.table}.${c.key}` },
            `${m.table === 'effort' ? 'Effort' : 'Sightings'}: ${c.label || c.key}${c.key === m.default ? ' (default)' : ''}`)));
        how = [how, el('div', { class: 'hint' }, m.label)];
      } else if (I.derived[f]) how = el('span', { class: 'hint' }, 'Worked out: ' + I.derived[f]);
      else how = el('span', { class: 'hint' }, '');
      return el('tr', {}, el('td', { class: 'mono' }, name, req.has(f0) ? el('span', { class: 'req', title: 'Required in this format' }, ' *') : null), el('td', {}, how));
    }).filter(Boolean);
    const mapSec = sec('NARWC export: field mapping',
      el('p', { class: 'hint help' }, 'The file’s columns, in the database’s order, and where each comes from. Change a column only if your template keeps that value under another name, or records one that’s blank by default (declination angles, say). * required in this format. The codes come from each column’s dropdown.'),
      el('table', { class: 'narwc-map' }, el('tbody', {}, ...mapRows)));

    // -- Error check and Export
    const busy = this.busy;
    const r = this.result, x = this.exported;
    const issues = r ? r.issues : [];
    const showable = (i) => i.row_id && i.tab && app.S.tables[i.tab];
    const runSec = sec('Error check and export',
      el('div', { class: 'btnrow' },
        el('button', { id: 'narwc-check', disabled: !survey || busy, onclick: () => this.run('check') }, busy === 'check' ? 'Checking…' : 'Error check'),
        el('button', { id: 'narwc-export', class: 'primary', disabled: !survey || busy, onclick: () => this.exportZip() }, busy === 'export' ? 'Exporting…' : 'Export…')),
      r ? el('p', { id: 'narwc-summary' }, `${r.records} records (${short(r.format)}). `,
        el('span', { class: 'qc-pill error' }, `${r.counts.error} error${r.counts.error === 1 ? '' : 's'}`), ' ',
        el('span', { class: 'qc-pill warning' }, `${r.counts.warning} warning${r.counts.warning === 1 ? '' : 's'}`), ' ',
        el('span', { class: 'qc-pill info' }, `${r.counts.info} note${r.counts.info === 1 ? '' : 's'}`)) : null,
      x ? el('div', { id: 'narwc-exported', class: 'note-box' },
        el('p', {}, x.savedTo ? ['Saved as ', el('b', {}, x.savedTo), ', with a copy in ', el('span', { class: 'mono' }, x.folder), '.'] : ['Saved in ', el('span', { class: 'mono' }, x.folder), ':']),
        el('ul', {},
          el('li', {}, el('a', { href: x.zip_url, download: x.zip }, x.zip), ' — the CSV file (', el('span', { class: 'mono' }, x.csv), ') and the report')),
        el('button', { onclick: () => this.showReport() }, 'Show the report')) : null,
      issues.length ? el('table', { class: 'qc-table narwc-issues' }, el('tbody', {}, ...issues.map((i) => el('tr', { class: `qc-${i.level}` },
        el('td', {}, el('span', { class: `qc-pill ${i.level}` }, LEVEL[i.level])), el('td', {}, i.check), el('td', {}, i.message),
        el('td', {}, showable(i) ? el('button', { class: 'link', onclick: () => app.selectRow(i.tab, i.row_id, null, { flash: true }) }, 'Show') : ''))))) : (r ? el('p', {}, 'No problems found.') : null));

    const where = el('p', { id: 'narwc-settings-link' }, `Format: ${fmt0 === 'auto' ? `suggested by the data${sug ? ` (${short(sug.format)})` : ''}` : short(fmt0)}${this.settingsSaved() ? '' : ' (not saved)'}. The format and field mapping are the template’s: `,
      el('a', { href: '#', onclick: (e) => { e.preventDefault(); app.showTab('exports'); } }, 'Template → Exports'), '.');
    pane?.replaceChildren(help, where, runSec);
    box?.replaceChildren(formatSec, mapSec);
  }

  async run(what) {
    this.busy = what; this.render();
    let res = null;
    try {
      res = await api(`/api/narwc/${what}`, { settings: this.draft });
      this.result = res;
    } catch { /* the message is shown */ } finally { this.busy = null; this.render(); }
    return res;
  }

  // 0.78: Export asks where to save the zip (Chrome and Edge: the system's Save dialog; elsewhere a download).
  // The dialog opens first, while the click still counts as the user's; a copy always goes to the exports folder.
  async exportZip() {
    const f = this.draft?.format && this.draft.format !== 'auto' ? this.draft.format : (this.info?.suggested?.format || 'pop');
    const name = `${this.app.S.survey?.prefix || 'survey'}_narwc_${f}.zip`;
    let handle = null;
    if (window.showSaveFilePicker) {
      try { handle = await window.showSaveFilePicker({ suggestedName: name, types: [{ description: 'Zip file', accept: { 'application/zip': ['.zip'] } }] }); }
      catch (e) { if (e?.name === 'AbortError') return; handle = null; }
    }
    const res = await this.run('export');
    if (!res) return;
    try {
      const blob = await (await fetch(res.zip_url)).blob();
      if (handle) {
        const w = await handle.createWritable(); await w.write(blob); await w.close();
        res.savedTo = handle.name;
      } else {
        const a = el('a', { href: URL.createObjectURL(blob), download: res.zip }); document.body.append(a); a.click(); a.remove();
      }
    } catch (e) { toast(`Couldn’t save it there (${e.message || e}); it’s in the survey’s exports folder.`, 'warn', 6000); }
    this.exported = res;
    toast(`Exported ${res.records} records${res.savedTo ? `: ${res.savedTo}` : ''}`, 'info', 5000);
    this.render();
  }

  showReport() {
    const w = window.open('', '_blank');
    if (!w) { toast('The browser blocked the report window: open narwc_report.html in the zip instead.', 'warn'); return; }
    w.document.write(this.exported.report);
    w.document.close();
  }
}
