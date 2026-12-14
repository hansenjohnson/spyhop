// Settings → Backups (0.86; spyhop/backups.py).
// On the computer running Spyhop: 1. backups to a drive (a folder on this computer, e.g. an external drive), every so
// many minutes while a survey is active; 2. which trusted devices may pull backups; 3. pulling backups from another
// Spyhop (this computer as the backup machine, e.g. a second laptop on the bridge).
// In a browser on a trusted device allowed to pull backups (a viewer window): download a backup now, or (Chrome,
// Edge) save one to a folder every so many minutes while the page is open.
import { $, el, api, toast, timeParts } from './util.js';

const EVERY_LABEL = (n) => (n === 0 ? 'Only when asked' : n < 60 ? `Every ${n} minutes` : n === 60 ? 'Every hour' : `Every ${n / 60} hours`);
const DB = 'spyhop-backups', STORE = 'handles', PREFS = 'wsr.backups.browser';

export class BackupsUI {
  constructor(app) { this.app = app; this.st = null; this.browser = { timer: null, dir: null, last: '', error: '', stamp: null, busy: false }; }

  get S() { return this.app.S; }

  async load() {
    if (this.S.viewer) return;
    try { this.st = (await api('/api/backups')).backups; } catch { this.st = null; }
    if (this.app.shown('backups')) this.render();
  }

  onMessage(st) { this.st = st; if (this.app.shown('backups') && !document.activeElement?.closest('#pane-backups input[type=text], #pane-backups input[type=password]')) this.render(); }

  when(iso) { const p = iso && timeParts(iso, this.app.clock()); return p ? `${p.date} ${p.time} ${p.abbr}` : ''; }

  async save(part, values) {
    try { this.st = (await api('/api/backups/settings', { [part]: values })).backups; } catch { /* toast shown */ }
    this.render();
  }

  async chooseFolder(part, current) {
    let r;
    try { r = await api('/api/pick-folder', { current, prompt: part === 'drive' ? 'Choose the folder for the backups (e.g. on an external drive)' : 'Choose the folder for the pulled backups' }); } catch { return; }
    if (r.path) this.save(part, { folder: r.path });
  }

  render() {
    const pane = $('#pane-backups');
    if (!pane) return;
    if (this.S.viewer) { this.renderBrowser(pane); return; }
    if (!this.st) { pane.replaceChildren(el('p', { class: 'hint' }, 'Reading the backup settings…')); this.load(); return; }
    const { drive: d, pull: p } = this.st;
    const sec = (title, id, ...kids) => el('section', { class: 'settings-sec', id }, el('h3', {}, title), ...kids);
    const every = (part, cur, zero) => el('select', { class: `bk-every`, onchange: (e) => this.save(part, { every_min: +e.target.value }) },
      this.st.every.filter((n) => zero || n).map((n) => el('option', { value: n, selected: n === cur }, EVERY_LABEL(n))));
    const keep = (part, cur) => el('input', { type: 'number', class: 'bk-keep', min: 1, max: 500, value: cur, style: 'width:5em',
      onchange: (e) => this.save(part, { keep: +e.target.value }) });
    const folder = (part, cur) => el('span', { class: 'inline bk-folder' },
      el('input', { type: 'text', class: 'bk-folder-path', value: cur, placeholder: part === 'drive' ? 'e.g. /Volumes/BACKUP or E:\\Spyhop' : 'a folder on this computer', style: 'width:22em',
        onchange: (e) => this.save(part, { folder: e.target.value.trim() }) }),
      el('button', { class: 'bk-choose', onclick: () => this.chooseFolder(part, cur) }, 'Choose…'));
    const status = (s, kind) => el('p', { class: s.error ? 'warnbox' : 'hint', id: `bk-${kind}-status` },
      s.busy ? (kind === 'drive' ? 'Saving a backup…' : 'Pulling a backup…')
        : s.error ? s.error
          : s.last ? ['Last backup ', this.when(s.last), ': ', el('span', { class: 'mono' }, s.last_file)]
            : kind === 'drive' ? 'No backup saved yet.' : 'No backup pulled yet.',
      kind === 'pull' && s.checked && !s.busy ? ` (last checked ${this.when(s.checked)})` : '');

    // 1. to a drive
    const drive = sec('Backups to a drive', 'bk-drive',
      el('div', { class: 'grid2 checks' }, el('label', { class: 'check' }, el('input', { type: 'checkbox', id: 'bk-drive-on', checked: d.on,
        onchange: (e) => this.save('drive', { on: e.target.checked }) }), el('span', {}, 'Back up the open survey to a folder on this computer while it’s active'))),
      el('div', { class: 'grid2' },
        el('label', { class: 'row' }, 'Folder', folder('drive', d.folder)),
        el('p', { class: 'hint', id: 'bk-drive-advice' }, 'We recommend a folder on an external hard drive (or a USB stick) plugged into this computer, not the drive Spyhop’s data folder is on: then the backups survive if this computer’s drive fails.'),
        el('label', { class: 'row' }, 'How often', every('drive', d.every_min, false)),
        el('label', { class: 'row' }, 'Keep the latest', keep('drive', d.keep), el('span', { class: 'hint' }, 'backups of each survey')),
        el('label', { class: 'row' }, 'Audio recordings', el('select', { id: 'bk-drive-audio', onchange: (e) => this.save('drive', { audio: e.target.value === '1' }) },
          el('option', { value: '1', selected: d.audio }, 'Included'), el('option', { value: '0', selected: !d.audio }, 'Left out (smaller backups)'))),
        el('label', { class: 'row' }, 'Images', el('select', { id: 'bk-drive-images', onchange: (e) => this.save('drive', { images: e.target.value === '1' }) },     // 0.101
          el('option', { value: '1', selected: d.images !== false }, 'Included'), el('option', { value: '0', selected: d.images === false }, 'Left out (smaller backups)')))),
      el('div', { class: 'btnrow' }, el('button', { id: 'bk-drive-now', disabled: !this.S.survey || d.busy || !d.folder, onclick: async () => {
        try { const r = await api('/api/backups/drive-now', {}); this.st = r.backups; toast(`Backup saved: ${r.path}`, 'info', 5000); } catch { /* shown */ }
        this.render();
      } }, 'Back up now')),
      status(d, 'drive'),
      el('p', { class: 'hint help' }, 'Each backup is the survey as a survey package (<survey>_<date>-<time>.spyhop-survey.zip: its tables, track, details, NMEA readings, template copy and, if you like, its audio recordings and images, but not the whole-survey recording). Open one with Survey → Saved → Open Survey Package… on any computer. Spyhop saves one at the chosen interval while the survey is active (only when something has changed) and one when it ends, keeps the latest few, and warns if the folder can’t be written (e.g. the drive was unplugged). Use a drive other than the one Spyhop’s data folder is on. These settings are this computer’s own.'));

    // 2. devices that may pull backups
    const devs = this.S.sharing?.devices || [];
    const sharingOn = !!this.S.sharing?.enabled;
    const pulls = this.st.pulls || {};
    const allowed = sec('Backups pulled by other devices', 'bk-allowed',
      !sharingOn ? el('p', { class: devs.length ? 'warnbox' : 'hint', id: 'bk-sharing-off' }, `Sharing is off, so ${devs.length ? 'these devices can’t' : 'no other device can'} reach this computer. Switch it on in `,
        el('a', { href: '#', onclick: (e) => { e.preventDefault(); this.app.showTab('sharing'); } }, 'Settings → Sharing'), '.') : null,
      devs.length ? el('table', { class: 'summary', id: 'bk-devices' },
        el('thead', {}, el('tr', {}, ['Trusted device', 'May pull backups', 'Last pulled'].map((h) => el('th', {}, h)))),
        el('tbody', {}, devs.map((x) => el('tr', { 'data-id': x.id },
          el('td', {}, el('span', { class: `dev-dot${x.online ? ' on' : ''}` }), ' ', x.name, el('span', { class: 'hint' }, ` (${x.browser})`)),
          el('td', {}, el('input', { type: 'checkbox', class: 'bk-device-allow', checked: !!x.backup, 'aria-label': `${x.name} may pull backups`,
            onchange: (e) => this.app.deviceAction('set', x.id, x.access, x.name, e.target.checked) })),
          el('td', {}, this.when(pulls[x.id]) || '—')))))
        : el('p', { class: 'hint', id: 'bk-no-devices' }, 'No trusted devices yet.'),
      el('p', { class: 'hint help' }, 'A trusted device (Settings → Sharing) that may pull backups can copy the open survey from this computer over the network, so a second computer keeps a copy if this one fails. It can be: another computer running Spyhop (in its Settings → Backups, under Pull backups from another Spyhop: it asks this computer, which approves it, and then pulls on its own schedule into a folder there); or a browser on a laptop or tablet that opened Spyhop at this computer’s sharing address and asked for access (its Settings → Backups downloads a backup, or in Chrome and Edge saves one to a folder every so many minutes while the page is open). A backup never changes anything here.'));

    // 3. this computer pulling from another Spyhop
    const conn = p.connected;
    const addr = el('input', { type: 'text', id: 'bk-pull-address', value: p.address, placeholder: 'e.g. http://192.168.1.20:8766', style: 'width:20em' });
    const nm = el('input', { type: 'text', id: 'bk-pull-name', value: p.name, placeholder: 'e.g. Bridge laptop', maxlength: 40, style: 'width:14em' });
    const pin = el('input', { type: 'password', id: 'bk-pull-pin', placeholder: 'only if it has one', style: 'width:10em' });
    const state = !conn ? null : p.pending ? el('p', { class: 'warnbox', id: 'bk-pull-state' }, 'Waiting for the other Spyhop to approve this computer (a prompt there, or its Settings → Sharing). ',
      el('button', { id: 'bk-pull-check', onclick: () => this.act('check') }, 'Check again'))
      : p.trusted === false ? el('p', { class: 'warnbox', id: 'bk-pull-state' }, 'The other Spyhop doesn’t trust this computer (it was denied or removed). Connect again to ask.')
        : p.backup === false ? el('p', { class: 'warnbox', id: 'bk-pull-state' }, 'Trusted, but not allowed to pull backups: on the other Spyhop, tick it in Settings → Backups.')
          : el('p', { class: 'okbox', id: 'bk-pull-state' }, `Connected to ${p.address}${p.survey ? `; its survey: ${p.survey}` : ''}.`);
    const pullSec = sec('Pull backups from another Spyhop', 'bk-pull',
      el('p', { class: 'hint' }, 'Use this on a second computer (e.g. a laptop on the bridge) to keep copies of the survey running on the main one.'),
      el('div', { class: 'grid2' },
        el('label', { class: 'row' }, 'Its address', addr, el('span', { class: 'hint' }, 'as its Settings → Sharing shows it')),
        el('label', { class: 'row' }, 'This computer’s name', nm),
        conn ? null : el('label', { class: 'row' }, 'Its PIN', pin)),
      el('div', { class: 'btnrow' },
        el('button', { id: 'bk-pull-connect', class: conn ? '' : 'primary', onclick: () => this.act('connect', { address: addr.value, name: nm.value, pin: pin.value }) }, conn ? 'Connect again' : 'Connect'),
        conn ? el('button', { id: 'bk-pull-disconnect', onclick: () => this.act('disconnect') }, 'Disconnect') : null),
      state,
      conn ? el('div', { class: 'grid2' },
        el('label', { class: 'row' }, 'Save them in', folder('pull', p.folder)),
        el('label', { class: 'row' }, 'How often', every('pull', p.every_min, true)),
        el('label', { class: 'row' }, 'Keep the latest', keep('pull', p.keep), el('span', { class: 'hint' }, 'backups of each survey')),
        el('label', { class: 'row' }, 'Audio recordings', el('select', { id: 'bk-pull-audio', onchange: (e) => this.save('pull', { audio: e.target.value === '1' }) },
          el('option', { value: '1', selected: p.audio }, 'Included'), el('option', { value: '0', selected: !p.audio }, 'Left out (smaller, quicker over Wi-Fi)'))),
        el('label', { class: 'row' }, 'Images', el('select', { id: 'bk-pull-images', onchange: (e) => this.save('pull', { images: e.target.value === '1' }) },     // 0.101
          el('option', { value: '1', selected: p.images !== false }, 'Included'), el('option', { value: '0', selected: p.images === false }, 'Left out (smaller, quicker over Wi-Fi)')))) : null,
      conn ? el('div', { class: 'btnrow' }, el('button', { id: 'bk-pull-now', disabled: p.busy || !p.folder, onclick: () => this.act('now') }, 'Pull a backup now')) : null,
      conn ? status(p, 'pull') : null,
      el('p', { class: 'hint help' }, 'Connect asks the other Spyhop to trust this computer for backups: someone there approves it (it can only pull backups and watch). Then this computer pulls the open survey there at the chosen interval (only when it has changed), into a folder of the survey’s name inside the one chosen here, keeping the latest few. Both computers need to be on the same network, with sharing on at the other one. The backups open with Survey → Saved → Open Survey Package….'));

    pane.replaceChildren(drive, allowed, pullSec);
  }

  async act(what, body = {}) {
    try {
      const r = await api(`/api/backups/pull/${what}`, body);
      this.st = r.backups;
      if (what === 'now') toast(r.skipped || `Backup saved: ${r.path}`, 'info', 5000);
      if (what === 'connect') toast(this.st.pull.pending ? 'Asked: approve this computer on the other Spyhop.' : 'Connected.', 'info', 5000);
    } catch { /* toast shown */ }
    this.render();
  }

  // ---- in a browser on a trusted device (a viewer window)
  prefs() { try { return { every: 30, keep: 10, audio: true, images: true, ...JSON.parse(localStorage.getItem(PREFS) || '{}') }; } catch { return { every: 30, keep: 10, audio: true, images: true }; } }
  setPrefs(p) { try { localStorage.setItem(PREFS, JSON.stringify({ ...this.prefs(), ...p })); } catch {} }

  renderBrowser(pane) {
    const dev = this.S.device, ok = !!dev?.backup, b = this.browser, pr = this.prefs();
    const sec = (title, id, ...kids) => el('section', { class: 'settings-sec', id }, el('h3', {}, title), ...kids);
    if (!ok) {
      pane.replaceChildren(sec('Backups', 'bk-browser',
        el('p', {}, dev ? `${dev.name} isn’t allowed to pull backups yet.` : 'This window is view only.'),
        el('p', { class: 'hint help' }, dev ? 'On the laptop running Spyhop, tick it under Settings → Backups → Backups pulled by other devices; this window then reloads.'
          : 'To keep backups of the survey here, first ask the laptop to trust this device (click “View only” in the status bar), then have it tick this device under Settings → Backups on the laptop.')));
      return;
    }
    const fsOk = typeof window.showDirectoryPicker === 'function';
    const audio = `audio=${pr.audio ? '1' : '0'}&images=${pr.images !== false ? '1' : '0'}`;     // 0.101: and the images
    pane.replaceChildren(sec('Backups', 'bk-browser',
      el('p', {}, `${dev.name} may pull backups of the survey open on the laptop.`),
      el('div', { class: 'grid2' },
        el('label', { class: 'row' }, 'Audio recordings', el('select', { id: 'bk-browser-audio', onchange: (e) => { this.setPrefs({ audio: e.target.value === '1' }); this.render(); } },
          el('option', { value: '1', selected: pr.audio }, 'Included'), el('option', { value: '0', selected: !pr.audio }, 'Left out (smaller, quicker over Wi-Fi)'))),
        el('label', { class: 'row' }, 'Images', el('select', { id: 'bk-browser-images', onchange: (e) => { this.setPrefs({ images: e.target.value === '1' }); this.render(); } },
          el('option', { value: '1', selected: pr.images !== false }, 'Included'), el('option', { value: '0', selected: pr.images === false }, 'Left out (smaller, quicker over Wi-Fi)')))),
      el('div', { class: 'btnrow' }, el('a', { class: 'button primary', id: 'bk-browser-download', href: `/api/backup/pull?${audio}`, download: '' }, 'Download a backup now')),
      el('h4', {}, 'Save to a folder automatically'),
      fsOk ? el('div', {},
        el('div', { class: 'grid2' },
          el('label', { class: 'row' }, 'How often', el('select', { id: 'bk-browser-every', onchange: (e) => { this.setPrefs({ every: +e.target.value }); this.schedule(); this.render(); } },
            [5, 10, 15, 30, 60, 120].map((n) => el('option', { value: n, selected: n === pr.every }, EVERY_LABEL(n))))),
          el('label', { class: 'row' }, 'Keep the latest', el('input', { type: 'number', id: 'bk-browser-keep', min: 1, max: 200, value: pr.keep, style: 'width:5em',
            onchange: (e) => this.setPrefs({ keep: Math.max(1, Math.min(200, +e.target.value || 10)) }) }))),
        el('div', { class: 'btnrow' },
          el('button', { id: 'bk-browser-folder', class: b.dir ? '' : 'primary', onclick: () => this.pickDir() }, b.dir ? `Saving to “${b.dir.name}” — change…` : 'Choose a folder and start'),
          b.dir ? el('button', { id: 'bk-browser-stop', onclick: () => { this.stopAuto(); this.render(); } }, 'Stop') : null,
          !b.dir && this._savedDir ? el('button', { id: 'bk-browser-resume', onclick: () => this.resume() }, `Carry on saving to “${this._savedDir.name}”`) : null),
        el('p', { class: b.error ? 'warnbox' : 'hint', id: 'bk-browser-status' }, b.busy ? 'Saving a backup…' : b.error || (b.last ? `Last backup saved ${this.when(b.last)}.` : b.dir ? 'Waiting for the first backup…' : 'Not saving automatically.')),
        el('p', { class: 'hint help' }, 'While this page is open, the browser saves a backup of the open survey into the folder at the chosen interval (only when the survey has changed), keeping the latest few. After reloading the page, press Carry on saving (the browser asks again for the folder). For backups that keep going with no page open, run Spyhop on this computer too and use Pull backups from another Spyhop.'))
        : el('p', { class: 'hint', id: 'bk-browser-nofs' }, 'This browser can’t save to a folder by itself (Chrome and Edge on a computer can). Download a backup now and then, or run Spyhop on this computer and use Pull backups from another Spyhop.'),
      el('p', { class: 'hint help' }, 'A backup is the survey as a survey package (.spyhop-survey.zip), which opens with Survey → Saved → Open Survey Package… in Spyhop.')));
    if (fsOk && !b.dir && this._savedDir === undefined) this.loadSavedDir();
  }

  // the folder handle is kept in IndexedDB, so a reloaded page can carry on (after asking the browser again)
  db() {
    return new Promise((res, rej) => { const r = indexedDB.open(DB, 1); r.onupgradeneeded = () => r.result.createObjectStore(STORE); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  }
  async storeDir(h) { try { const d = await this.db(); d.transaction(STORE, 'readwrite').objectStore(STORE).put(h, 'dir'); } catch {} }
  async loadSavedDir() {
    this._savedDir = null;
    try { const d = await this.db(); const h = await new Promise((res) => { const r = d.transaction(STORE).objectStore(STORE).get('dir'); r.onsuccess = () => res(r.result || null); r.onerror = () => res(null); }); this._savedDir = h; } catch {}
    if (this._savedDir && this.app.shown('backups')) this.render();
  }
  async pickDir() {
    try { this.browser.dir = await window.showDirectoryPicker({ id: 'spyhop-backups', mode: 'readwrite' }); } catch { return; }
    await this.storeDir(this.browser.dir); this._savedDir = this.browser.dir;
    this.browser.error = ''; this.browser.stamp = null;
    this.schedule(true); this.render();
  }
  async resume() {
    const h = this._savedDir;
    if (!h) return;
    try { if ((await h.requestPermission({ mode: 'readwrite' })) !== 'granted') return; } catch { return; }
    this.browser.dir = h; this.browser.error = '';
    this.schedule(true); this.render();
  }
  stopAuto() { clearInterval(this.browser.timer); this.browser.timer = null; this.browser.dir = null; }
  schedule(now = false) {
    clearInterval(this.browser.timer);
    if (!this.browser.dir) return;
    this.browser.timer = setInterval(() => this.saveToDir(), this.prefs().every * 60000);
    if (now) this.saveToDir();
  }
  async saveToDir() {
    const b = this.browser, pr = this.prefs();
    if (!b.dir || b.busy) return;
    b.busy = true; if (this.app.shown('backups')) this.render();
    try {
      const info = await (await fetch('/api/backup/info')).json();
      if (!info.ok) throw new Error(info.error);
      if (!info.survey) { b.error = 'No survey is open on the laptop.'; return; }
      if (info.stamp && info.stamp === b.stamp) { b.error = ''; return; }
      const r = await fetch(`/api/backup/pull?audio=${pr.audio ? '1' : '0'}&images=${pr.images !== false ? '1' : '0'}`);
      if (!r.ok) { let m = `error ${r.status}`; try { m = (await r.json()).error || m; } catch {} throw new Error(m); }
      const name = r.headers.get('X-Spyhop-Backup') || `${info.survey}.spyhop-survey.zip`;
      const blob = await r.blob();
      const fh = await b.dir.getFileHandle(name, { create: true });
      const w = await fh.createWritable(); await w.write(blob); await w.close();
      // keep the latest few of this survey
      const mine = [];
      for await (const [n] of b.dir.entries()) if (n.startsWith(`${info.survey}_`) && n.endsWith('.spyhop-survey.zip')) mine.push(n);
      mine.sort();
      for (const n of mine.slice(0, Math.max(0, mine.length - pr.keep))) { try { await b.dir.removeEntry(n); } catch {} }
      b.stamp = info.stamp; b.last = new Date().toISOString(); b.error = '';
    } catch (e) {
      b.error = `The backup couldn’t be saved: ${e.message || e}`;
    } finally {
      b.busy = false;
      if (this.app.shown('backups')) this.render();
    }
  }
}
