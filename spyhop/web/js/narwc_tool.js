// Tools → NARWC (0.76): export a survey for the North Atlantic Right Whale Consortium's Sightings and Effort
// database. Shown once switched on (Settings → General → Export tools) or with a template made for it (one with
// NARWC export settings). The format, options and field mapping are the template's NARWC export settings
// (narwc_export); the server's spyhop/narwc does the work, the same as python -m spyhop.narwc.
import { el, api, toast } from './util.js';

const LEVEL = { error: 'Error', warning: 'Warning', info: 'Note' };

export class NarwcTool {
  constructor(app) { this.app = app; this.info = null; this.survey = ''; this.result = null; this.exported = null; this.draft = null; }

  async load() {
    try { this.info = await api('/api/narwc/info'); } catch { this.info = null; }
    this.draft = JSON.parse(JSON.stringify(this.info?.settings || {}));
    this.template = null;
    this.render();
    this.checkTemplate();
  }

  // 0.77: the template check, on the settings shown here
  async checkTemplate() {
    try { this.template = await api('/api/narwc/template', { settings: this.draft, platform_type: this.app.S.survey?.meta?.platform_type || '' }); }
    catch { this.template = null; }
    this.render();
  }

  settingsSaved() { return JSON.stringify(this.draft) === JSON.stringify(this.info?.settings); }

  async saveSettings() {
    if (this.app.S.survey?.active) { toast('The export settings are part of the template: they can’t change during a survey.', 'warn'); return; }
    await this.app.saveSettings({ narwc_export: this.draft }, true);
    this.info.settings = JSON.parse(JSON.stringify(this.draft));
    toast('Saved in the template’s preferences (Survey → Templates to share it).', 'info', 4000);
    this.result = null;
    this.render();
  }

  render() {
    const pane = document.querySelector('#pane-narwc');
    if (!pane) return;
    if (!this.info) { pane.replaceChildren(el('p', { class: 'hint' }, 'Loading…')); if (this.info === null && !this._loading) { this._loading = true; this.load().finally(() => { this._loading = false; }); } return; }
    const I = this.info, d = this.draft, app = this.app;
    const cur = app.S.survey?.prefix || '';
    if (!this.survey || !I.surveys.includes(this.survey)) this.survey = cur || I.surveys[0] || '';
    const sec = (title, ...kids) => el('section', { class: 'settings-sec' }, el('h3', {}, title), ...kids);
    const locked = !!app.S.survey?.active;      // 0.77: part of the template's data part
    const set = (k, v) => { d[k] = v; this.render(); this.checkTemplate(); };
    const fmt = d.format || 'pop';
    const row = (label, input, title) => el('label', { class: 'row', title: title || '' }, el('span', { class: 'lbl' }, label), input);

    // -- what it does
    const help = sec('NARWC export',
      el('p', { class: 'hint help' }, `Writes a survey in the format of the North Atlantic Right Whale Consortium’s Sightings and Effort database (${I.guide}), with a report. `
        + 'Spyhop’s labels are swapped for the codes in the survey’s dropdowns (Survey → Dropdowns, Code column), the watch stages come from each Effort entry’s Leg_ID, the track is thinned to one fix per block of the clock, '
        + 'and resights are combined into their first sighting. Nothing in the survey is changed.'),
      el('p', { class: 'hint help' }, 'Check first: it lists what’s missing or has no code, with Show to go to the row. Export writes a zip (the CSV file and the report, as HTML and text) to the survey’s exports folder. '
        + 'Then fill in the Consortium’s data submission cover sheet with the team’s own summary of the day (the report lists the survey details it asks for) and send it with the CSV file to the database’s data manager at the New England Aquarium.'));

    // -- survey
    const surveySec = sec('Survey',
      row('Survey', el('select', { id: 'narwc-survey', onchange: (e) => { this.survey = e.target.value; this.result = null; this.exported = null; this.render(); } },
        I.surveys.length ? I.surveys.map((p) => el('option', { value: p, selected: p === this.survey }, p + (p === cur ? ' (open)' : ''))) : [el('option', { value: '' }, 'No surveys yet')])),
      el('p', { class: 'hint' }, 'The open survey or a saved one. Its own dropdowns (the template copy kept with it) give the codes; the settings below are this template’s.'));

    // -- format and options
    const opts = [
      row('Format', el('select', { id: 'narwc-format', onchange: (e) => set('format', e.target.value) },
        Object.entries(I.formats).map(([k, l]) => el('option', { value: k, selected: k === fmt }, l)))),
      row('One track fix every (s)', el('input', { type: 'number', id: 'narwc-interval', min: 1, max: 3600, value: d.fix_interval,
        onchange: (e) => set('fix_interval', Math.max(1, Math.min(3600, +e.target.value || 30))) }), 'The first track point in each block of the clock is kept; Effort rows and sightings are always kept.'),
      fmt === 'pop' ? row('Off watch: LEGSTAGE', el('select', { onchange: (e) => set('offwatch', e.target.value) },
        [['0', '0'], ['', 'blank']].map(([v, l]) => el('option', { value: v, selected: d.offwatch === v }, l)))) : null,
      row('Aircraft altitude in', el('select', { onchange: (e) => set('alt_unit', e.target.value) },
        [['m', 'meters'], ['ft', 'feet']].map(([v, l]) => el('option', { value: v, selected: d.alt_unit === v }, l))), 'Aircraft only: ALT, and the cover sheet’s Altitude.'),
      el('label', { class: 'check', title: 'Aircraft POP recording only some species: LEGTYPE 9 instead of 7.' },
        el('input', { type: 'checkbox', checked: !!d.restricted, onchange: (e) => set('restricted', e.target.checked) }), el('span', {}, 'Aircraft: restricted (only some species recorded)')),
      fmt !== 'pop' ? row('BLOCK', el('input', { type: 'text', maxlength: 10, value: d.block, onchange: (e) => set('block', e.target.value.trim()) })) : null,
      fmt !== 'pop' ? row('STRATUM', el('input', { type: 'text', maxlength: 10, value: d.stratum, onchange: (e) => set('stratum', e.target.value.trim()) })) : null,
    ];
    const saveBtn = el('button', { id: 'narwc-save', class: this.settingsSaved() ? '' : 'primary', disabled: this.settingsSaved() || locked, onclick: () => this.saveSettings() }, 'Save settings');
    const formatSec = sec('Format', el('div', { class: 'grid2' }, ...opts.filter(Boolean)),
      el('div', { class: 'btnrow' }, saveBtn, this.settingsSaved() ? null : el('span', { class: 'hint' }, ' Not saved: Check and Export use what’s shown here.')),
      locked ? el('p', { class: 'hint', id: 'narwc-locked' }, '🔒 These settings are part of the template, so they’re fixed during a survey (like the lists and tables). You can still try other settings for Check and Export; they’re not saved.') : null);

    // -- the template check (0.77)
    const T = this.template;
    const tplSec = sec('Template',
      el('p', { class: 'hint help' }, 'Can this template still produce a NARWC file? It checks the columns the field mapping uses (there, switched on, the right kind), the codes in the dropdowns behind them, and that every Effort entry has a Leg_ID. It needs no data. Spyhop also checks when Survey → Tables or Dropdowns is saved and at Start New Survey; it warns, never blocks. Problems in the data are in Check below and in Tools → Error check.'),
      el('div', { class: 'btnrow' }, el('button', { id: 'narwc-template-check', onclick: () => this.checkTemplate() }, 'Check the template again')),
      !T ? el('p', { class: 'hint' }, 'Checking…')
        : (T.findings.length ? el('table', { class: 'qc-table narwc-issues', id: 'narwc-template' }, el('tbody', {}, ...T.findings.map((f) => el('tr', { class: `qc-${f.level}` },
          el('td', {}, el('span', { class: `qc-pill ${f.level}` }, LEVEL[f.level])), el('td', { class: 'mono' }, f.field || ''),
          el('td', {}, f.message, f.fix ? el('div', { class: 'hint' }, f.fix) : null)))))
          : el('p', { id: 'narwc-template', class: 'ok-line' }, '✓ The template covers every field of this format.')));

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
          el('option', { value: '', selected: v === '' }, '(blank)'),
          ...tabCols(m.table).map((c) => el('option', { value: `${m.table}.${c.key}`, selected: v === `${m.table}.${c.key}` },
            `${m.table === 'effort' ? 'Effort' : 'Sightings'}: ${c.label || c.key}${c.key === m.default ? ' (default)' : ''}`)));
        how = [how, el('div', { class: 'hint' }, m.label)];
      } else if (I.derived[f]) how = el('span', { class: 'hint' }, 'Worked out: ' + I.derived[f]);
      else if (I.constant[f]) how = el('span', { class: 'hint' }, I.constant[f]);
      else if (I.blank[f]) how = el('span', { class: 'hint' }, I.blank[f]);
      else how = el('span', { class: 'hint' }, '');
      return el('tr', {}, el('td', { class: 'mono' }, name, req.has(f0) ? el('span', { class: 'req', title: 'Required in this format' }, ' *') : null), el('td', {}, how));
    }).filter(Boolean);
    const mapSec = sec('Field mapping',
      el('p', { class: 'hint help' }, 'The file’s columns, in the database’s order, and where each comes from. Change a column only if your template keeps that value under another name. * required in this format. The codes come from each column’s dropdown.'),
      el('table', { class: 'narwc-map' }, el('tbody', {}, ...mapRows)));

    // -- check and export
    const busy = this.busy;
    const r = this.result, x = this.exported;
    const issues = r ? r.issues : [];
    const showable = (i) => i.row_id && i.tab && this.survey === cur && app.S.tables[i.tab];
    const runSec = sec('Check and export',
      el('div', { class: 'btnrow' },
        el('button', { id: 'narwc-check', disabled: !this.survey || busy, onclick: () => this.run('check') }, busy === 'check' ? 'Checking…' : 'Check'),
        el('button', { id: 'narwc-export', class: 'primary', disabled: !this.survey || busy, onclick: () => this.run('export') }, busy === 'export' ? 'Exporting…' : 'Export')),
      r ? el('p', { id: 'narwc-summary' }, `${r.records} records (${I.formats[r.format].split(' (')[0]}). `,
        el('span', { class: 'qc-pill error' }, `${r.counts.error} error${r.counts.error === 1 ? '' : 's'}`), ' ',
        el('span', { class: 'qc-pill warning' }, `${r.counts.warning} warning${r.counts.warning === 1 ? '' : 's'}`), ' ',
        el('span', { class: 'qc-pill info' }, `${r.counts.info} note${r.counts.info === 1 ? '' : 's'}`)) : null,
      x ? el('div', { id: 'narwc-exported', class: 'note-box' },
        el('p', {}, 'Saved in ', el('span', { class: 'mono' }, x.folder), ':'),
        el('ul', {},
          el('li', {}, el('a', { href: x.zip_url, download: x.zip }, x.zip), ' — the CSV file (', el('span', { class: 'mono' }, x.csv), ') and the report')),
        el('button', { onclick: () => this.showReport() }, 'Show the report')) : null,
      issues.length ? el('table', { class: 'qc-table narwc-issues' }, el('tbody', {}, ...issues.map((i) => el('tr', { class: `qc-${i.level}` },
        el('td', {}, el('span', { class: `qc-pill ${i.level}` }, LEVEL[i.level])), el('td', {}, i.check), el('td', {}, i.message),
        el('td', {}, showable(i) ? el('button', { class: 'link', onclick: () => app.selectRow(i.tab, i.row_id, null, { flash: true }) }, 'Show') : ''))))) : (r ? el('p', {}, 'No problems found.') : null));

    pane.replaceChildren(help, surveySec, formatSec, mapSec, tplSec, runSec);
  }

  async run(what) {
    this.busy = what; this.render();
    try {
      const body = { survey: this.survey, settings: this.draft };
      const res = await api(`/api/narwc/${what}`, body);
      this.result = res;
      if (what === 'export') { this.exported = res; toast(`Exported ${res.records} records: ${res.zip}`, 'info', 5000); }
    } catch { /* the message is shown */ } finally { this.busy = null; this.render(); }
  }

  showReport() {
    const w = window.open('', '_blank');
    if (!w) { toast('The browser blocked the report window: open narwc_report.html in the zip instead.', 'warn'); return; }
    w.document.write(this.exported.report);
    w.document.close();
  }
}
