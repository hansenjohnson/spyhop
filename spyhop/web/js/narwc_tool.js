// Template → NARWC (0.96; Tools → NARWC 0.76–0.95): the NARWC export's settings (narwc_export: the format, options and
// field mapping), the template's and changeable at any time. Shown once the template has the NARWC export switched on
// (Template → Configuration → Export tools). The file itself is made by Survey → Current → Export Data… (for a survey
// recorded with such a template), and its checks are the NARWC group of Tools → Error check; spyhop/narwc does the
// work, the same as python -m spyhop.narwc.
import { el, api, toast } from './util.js';

export class NarwcTool {
  constructor(app) { this.app = app; this.info = null; this.draft = null; }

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
    this.render();
  }

  render() {
    const pane = document.querySelector('#pane-narwc');
    if (!pane) return;
    if (!this.info) {
      pane.replaceChildren(el('p', { class: 'hint' }, 'Loading…'));
      if (this.info === null && !this._loading) { this._loading = true; this.load().finally(() => { this._loading = false; }); }
      return;
    }
    const I = this.info, d = this.draft, app = this.app;
    const sec = (title, ...kids) => el('section', { class: 'settings-sec' }, el('h3', {}, title), ...kids);
    const set = (k, v) => { d[k] = v; this.render(); };
    const sug = I.suggested;            // 0.88: {format, why} from the open survey's data (one NARWC template for the three)
    const fmt0 = d.format || 'auto';
    const fmt = fmt0 === 'auto' ? (sug?.format || 'pop') : fmt0;
    const short = (k) => I.formats[k].split(' (')[0];
    const row = (label, input, title) => el('label', { class: 'row', title: title || '' }, el('span', { class: 'lbl' }, label), input);

    // -- what it does (behind the ? of the first heading)
    const help = el('p', { class: 'hint help' }, `The North Atlantic Right Whale Consortium’s Sightings and Effort database (${I.guide}) takes data in its own format. `
      + 'A survey recorded with this template can be exported in it from Survey → Current → Export Data… (NARWC Sightings and Effort Database file): the CSV file and a report (HTML and text). '
      + 'Spyhop’s labels are swapped for the codes in the template’s dropdowns (Template → Dropdowns, Code column), the watch stages come from each Effort entry’s code (its leg type), the track is thinned to one fix per block of the clock, '
      + 'and resights are combined into their first sighting (Template → Resights → Combining resights). Nothing in the survey is changed. '
      + 'Run Tools → Error check first: its NARWC group lists what the export can’t turn into the NARWC format (labels with no code, Effort entries with no leg code, a missing aircraft altitude…), and the template’s rules check the data. '
      + 'Then fill in the Consortium’s data submission cover sheet (the report lists the survey details it asks for, with the summary of the day from Survey → Current → Survey notes) and send it with the CSV file to the database’s data manager at the New England Aquarium. '
      + 'These settings are the template’s and can change at any time (also during a survey): export again after changing them.');

    // -- format and options (the altitude unit is in Settings → General, which species were watched for in Template → Configuration)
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
    const formatSec = sec('NARWC export: format', help, el('div', { class: 'grid2' }, ...opts.filter(Boolean)),
      el('p', { class: 'hint' }, 'Aircraft: ALT is in the altitude unit (Settings → General → Altitude and reticles: a sighting’s own Alt, else the GPS altitude if chosen there, else the default observer altitude), and LEGTYPE says whether every species was watched for (Template → Configuration).'),
      el('div', { class: 'btnrow' }, saveBtn, this.settingsSaved() ? null : el('span', { class: 'hint' }, ' Not saved: Error check and Export Data use the saved settings.')),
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

    pane.replaceChildren(formatSec, mapSec);
  }

}
