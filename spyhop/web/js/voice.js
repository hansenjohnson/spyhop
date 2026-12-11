// Voice recording (0.64): the record keys and buttons, the floating recorder, Entry → Audio, Settings → Audio,
// the Recordings table's panel (playback) and the whole-survey backup player. The audio itself
// is recorded by Spyhop's Python side (voice.py, voice_service.py), never by the browser.
import { $, $$, el, api, toast, modal, fmtPos, fmtDuration, timeParts, rowHandle } from './util.js';

// what a recording can be for: Sightings, Effort, the template's tables (0.68: Events stands in for Events), a note
const FIXED_LABEL = { sightings: 'Sighting', effort: 'Effort', events: 'Event', note: 'Note' };
const FORMAT_OPTS = [['wav16', 'WAV, 16 kHz mono (about 115 MB an hour)'], ['flac16', 'FLAC, 16 kHz mono (about 30–60 MB an hour)'], ['wav48', 'WAV, 48 kHz mono (about 350 MB an hour)']];
const BACKUP_OPTS = [['flac16', 'FLAC, 16 kHz mono (about 30–60 MB an hour)'], ['wav16', 'WAV, 16 kHz mono (about 115 MB an hour)']];
const mb = (b) => (b >= 1024 ** 3 ? `${(b / 1024 ** 3).toFixed(1)} GB` : `${Math.round((b || 0) / 1024 ** 2)} MB`);

export class VoiceUI {
  constructor(app) {
    this.app = app;
    this.mine = null;            // the recording this window started (its beeps play here)
    this.levelTimer = null;
    this.lastLevel = null;
    this.player = null;
    this.recFilter = 'all';
    this.scriptTab = 'sightings';
    this.scriptDraft = null;
    this.ticks = {};
    try { this.observer = localStorage.getItem('wsr.voice.observer') || ''; } catch { this.observer = ''; }
  }

  get S() { return this.app.S; }
  get st() { return this.S.voice || null; }
  get viewer() { return !!this.S.viewer; }
  get set() { return this.S.config.settings; }
  scripts() { return this.st?.scripts || {}; }

  // ---------------------------------------------------------------- the server says
  onMessage(m) {
    const prev = this.st?.current;
    this.S.voice = m.voice;
    if (m.event === 'start' && this.mine === 'pending') this.mine = m.voice.current?.recno;
    if (m.event === 'stop' && m.stopped) {
      const s = m.stopped;
      if (this.mine === s.recno || (this.mine === null && document.hasFocus())) this.beep(false);
      if (this.mine === s.recno) this.mine = null;
      if (s.why === 'quiet' || s.why === 'longest') toast(`Recording ${s.recno} stopped (${s.why === 'quiet' ? 'quiet' : 'longest recording'}) and saved.`, 'info', 3500);
      if (s.why === 'next') { /* the next one has started */ }
    }
    if (prev && !m.voice.current) this.closePopup(m.stopped?.discarded ? 'Discarded' : `Saved · recording ${prev.recno}${this.set.voice_stt && m.voice.stt?.ready ? ' · transcribing next' : ''}`);
    this.update();
  }

  update() {
    this.updateStatusBar();
    this.syncPopup();
    if (this.app.shown('voice')) this.renderEntry();
    if (this.app.shown('voicesettings')) this.updateSettingsStatus();
    this.wantLevel();
  }

  // every second (app.updateStatus)
  tick() {
    this.updateRecButtons();          // 0.67.1: a survey started or ended changes what they can do
    const c = this.st?.current;
    if (c) {
      const t = Date.now() / 1000 - c.t0;
      const txt = fmtDuration(t);
      const pill = $('#sf-rec .rec-time'); if (pill) pill.textContent = txt;
      const tb = $(`#rec-${c.tab} .rec-time`); if (tb) tb.textContent = txt;
      const pt = $('#voice-rec .rec-time'); if (pt) pt.textContent = txt;
    }
  }

  // ---------------------------------------------------------------- recording
  // 0.68: [[tab, label]] a recording can be for
  targets() {
    const tabs = this.S.schema.tabs;
    return [['sightings', 'Sighting'], ['effort', 'Effort'], ...this.app.customTabs().map((k) => [k, tabs[k].title]), ['note', 'Note only']];
  }
  forLabel(tab) { return FIXED_LABEL[tab] || this.S.schema.tabs[tab]?.title || tab; }

  keyOf(target) {
    const ev = target === this.app.eventTable?.();        // 0.68: record:events records for Events
    const s = this.S.config.shortcuts.find((x) => x.action === `record:${target}`) || (ev && this.S.config.shortcuts.find((x) => x.action === 'record:events'));
    return s ? s.combo.replace('Mod', navigator.platform.includes('Mac') ? '⌘' : 'Ctrl') : '';
  }

  why() {
    const st = this.st;
    if (!st) return 'Voice recording isn’t available.';
    if (!st.available) return st.message;
    if (!this.S.survey) return 'Start or open a survey to record.';
    if (!st.can_record) return this.S.survey.active ? '' : 'This survey has ended: nothing more can be recorded.';
    return '';
  }

  // a record key or button: starts a recording for this table (the same key again stops it)
  async press(target) {
    if (this.viewer) return;
    const c = this.st?.current;
    if (c && c.tab === target && this.set.voice_mode !== 'hold') { await this.stop(); return; }
    const why = this.why();
    if (why) { toast(why, 'warn'); this.beep(false, true); return; }
    this.mine = 'pending';
    this.beep(true);
    try {
      const r = await api('/api/voice/start', { table: target, observer: target === 'sightings' ? this.observer : '' });
      this.S.voice = r.voice;
      this.mine = r.voice.current?.recno ?? null;
      this.update();
    } catch { this.mine = null; this.beep(false, true); }
  }

  // hold to talk: the key (or button) let go
  release(target) {
    const c = this.st?.current;
    if (c && c.tab === target && this.set.voice_mode === 'hold') this.stop();
  }

  async stop(opts = {}) {
    const c = this.st?.current;
    if (!c) return;
    try {
      const r = await api('/api/voice/stop', opts);
      this.S.voice = r.voice;
      if (!r.voice.current) this.closePopup(opts.discard ? 'Discarded' : `Saved · recording ${c.recno}`);
      this.update();
    } catch {}
  }

  // 0.70.2: a slip: start the recording in progress over
  async restart() {
    if (!this.st?.current) return;
    try {
      const r = await api('/api/voice/restart', {});
      this.S.voice = r.voice;
      const k = $('#voice-rec')?.dataset.k;
      if (k) this.ticks[k] = new Set();
      $$('#voice-rec .rec-script li.done').forEach((li) => li.classList.remove('done'));
      this.beep(true);
      this.update();
      toast('Started over: say it again.', 'info', 2500);
    } catch {}
  }

  // 0.70.2: delete a recording and record its row again
  async recordAgain(r) {
    const ok = await modal({ title: `Record ${r.Row || 'its row'} again?`, width: '30em',
      body: el('p', {}, `Recording ${r.RecNo} is deleted and a new one starts for the same row. What it filled in that hasn’t been checked is emptied for the new recording to fill; values you checked or typed stay.`),
      buttons: [{ label: 'Cancel', value: false }, { label: 'Record again', primary: true, value: true }] });
    if (!ok) return;
    try {
      const res = await api('/api/voice/again', { id: r.RowID });
      this.S.voice = res.voice;
      this.mine = res.voice.current?.recno ?? null;
      this.beep(true);
      this.update();
    } catch {}
  }

  async discard() {
    const c = this.st?.current;
    if (!c) return;
    const hasRow = c.tab !== 'note';
    const v = await modal({ title: `Discard recording ${c.recno}?`, width: '28em',
      body: el('p', {}, hasRow ? `Its audio is deleted. The ${this.forLabel(c.tab).toLowerCase()} row it made at the press can go too (it was only made by the press), or stay.` : 'Its audio is deleted.'),
      buttons: [{ label: 'Keep recording', value: null }, ...(hasRow ? [{ label: 'Discard, keep the row', value: 'keep' }] : []),
        { label: hasRow ? 'Discard it and the row' : 'Discard', primary: true, value: 'all' }] });
    if (!v) return;
    await this.stop({ discard: true, delete_row: v === 'all' });
  }

  async switchTo(target) {
    try { const r = await api('/api/voice/switch', { table: target }); this.S.voice = r.voice; this.update(); } catch {}
  }

  async setObserver(obs) {
    this.observer = obs;
    try { localStorage.setItem('wsr.voice.observer', obs); } catch {}
    if (this.st?.current) try { await api('/api/voice/observer', { observer: obs }); } catch {}
  }

  // a short rising tone at the start, a falling one at the stop (Settings → Audio → Beeps)
  beep(up, error = false) {
    if (this.set.voice_beeps === false && !error) return;
    try {
      this.ac ||= new (window.AudioContext || window.webkitAudioContext)();
      const a = this.ac, t = a.currentTime, o = a.createOscillator(), g = a.createGain();
      o.connect(g); g.connect(a.destination);
      const [f0, f1] = error ? [300, 200] : up ? [600, 1000] : [1000, 600];
      o.frequency.setValueAtTime(f0, t); o.frequency.exponentialRampToValueAtTime(f1, t + 0.16);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.25, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.2);
      o.start(t); o.stop(t + 0.22);
    } catch { /* no sound here */ }
  }

  // ---------------------------------------------------------------- the status bar
  updateStatusBar() {
    const box = $('#sf-rec'), bk = $('#sf-backup');
    if (!box) return;
    const st = this.st, c = st?.current;
    box.hidden = this.viewer || !st || !c;           // 0.67.1: only while recording (Record is in each table's toolbar)
    this.updateRecButtons();
    if (c) {
      box.className = 'sf rec-on';
      box.title = 'Recording — click to stop and save (Entry → Audio)';
      const t = fmtDuration(Date.now() / 1000 - c.t0);
      const key = `${c.recno}|${c.tab}|${c.observer}`;
      if (box.dataset.k !== key) {
        box.dataset.k = key;
        box.replaceChildren(el('span', { class: 'rec-dot' }, '●'), ' REC ', el('span', { class: 'rec-time' }, t), ` · ${this.forLabel(c.tab)}`, c.observer ? ` · ${c.observer}` : '');
      }
    } else if (st) {
      box.className = 'sf rec-off';
      const k = this.keyOf('sightings');
      const why = this.why();
      box.title = why || `Record a sighting${k ? ` (${k})` : ''} — the other record keys are in Entry → Audio`;
      box.classList.toggle('disabled', !!why);
      if (box.dataset.k !== `off|${k}`) { box.dataset.k = `off|${k}`; box.replaceChildren(el('span', { class: 'rec-dot' }, '●'), ` Record${k ? ` · ${k}` : ''}`); }
    }
    // 0.70.2: busy while a recording is transcribed
    const sp = $('#sf-stt');
    if (sp) {
      const t = st?.stt, busy = !this.viewer && !!(t?.now || t?.waiting);
      sp.hidden = !busy;
      if (busy) {
        const txt = t.now ? `Transcribing ${t.now.recno}${t.waiting ? ` · ${t.waiting} waiting` : ''}` : `${t.waiting} waiting to transcribe`;
        if (sp.dataset.k !== txt) { sp.dataset.k = txt; sp.replaceChildren(el('span', { class: 'spinner', 'aria-hidden': 'true' }), ` ${txt}`); }
        sp.title = t.now ? `Speech to text is reading recording ${t.now.recno} (on this laptop, offline). Click for the Audio table.` : (t.why || 'Waiting for speech to text');
      }
    }
    if (bk) {
      const on = !this.viewer && !!st?.backup?.on;
      bk.hidden = !on && !st?.backup?.error;
      bk.classList.toggle('alert', !!st?.backup?.error);
      bk.textContent = st?.backup?.error ? '● Backup stopped' : '● Backup';
      bk.title = st?.backup?.error || `Recording the whole survey as a backup${st?.backup?.bytes ? ` (${mb(st.backup.bytes)} so far)` : ''} — Settings → Audio`;
    }
  }

  // 0.67.1: ● Record in the toolbar of Sightings, Effort and (0.68) the template's tables: a new row of that table, recorded; ■ Stop while it records
  recButton(tab) {
    const b = el('button', { id: `rec-${tab}`, class: 'rec-btn', onclick: () => {
      const c = this.st?.current;
      if (c && c.tab === tab) this.stop(); else this.press(tab);
    } });
    this.paintRecButton(b, tab);
    return b;
  }

  paintRecButton(b, tab) {
    const c = this.st?.current, on = !!c && c.tab === tab;
    const k = this.keyOf(tab), why = on ? '' : this.why();
    const key = `${on}|${k}|${why}`;
    if (b.dataset.k === key) return;
    b.dataset.k = key;
    b.classList.toggle('recording', on);
    b.classList.toggle('disabled', !!why);
    b.title = on ? `Stop and save recording ${c.recno}${k ? ` (${k})` : ''}` : why || `Record a new ${this.forLabel(tab).toLowerCase()} row: it's added now, and what you say is kept with it${k ? ` (${k})` : ''}`;
    b.replaceChildren(el('span', { class: 'rec-dot' }, on ? '■' : '●'), on ? ' Stop ' : ' Record', on ? el('span', { class: 'rec-time' }, fmtDuration(Date.now() / 1000 - c.t0)) : '');
  }

  updateRecButtons() {
    for (const tab of this.app.rowTabs()) { const b = $(`#rec-${tab}`); if (b) this.paintRecButton(b, tab); }
  }

  onStatusClick() {
    if (this.st?.current) this.stop();
    else this.press('sightings');
  }

  // ---------------------------------------------------------------- the floating recorder
  syncPopup() {
    const c = this.st?.current;
    // 0.67.1: no recording any more but the recorder still shows one (stopped with its own button: the reply came
    // before the broadcast, so onMessage saw nothing to close) → close it
    if (!c) { const open = $('#voice-rec'); if (open?.dataset.k) this.closePopup(`Saved · recording ${open.dataset.k.split('|')[0]}`); return; }
    if (this.viewer) return;
    let box = $('#voice-rec');
    const key = `${c.recno}|${c.tab}`;
    if (box && box.dataset.k === key) { const o = box.querySelector('select.rec-obs'); if (o && document.activeElement !== o) o.value = c.observer || ''; return; }
    const pos = box ? { left: box.style.left, top: box.style.top } : this.popupPos;
    box?.remove();
    const S = this.S, fmt = S.config.settings.latlon_format;
    const p = timeParts(c.press, this.app.clock());
    const obs = (S.config.lists.crew || []).map((o) => o.name);
    const prompts = (this.scripts()[c.tab] || []);
    this.ticks[key] ||= new Set();
    const ticks = this.ticks[key];
    const head = el('div', { class: 'rec-head', title: 'Drag to move' },
      el('span', { class: 'rec-dot' }, '●'), el('b', {}, ` Recording ${c.recno} `), el('span', { class: 'rec-time' }, fmtDuration(Date.now() / 1000 - c.t0)),
      el('span', { class: 'grow' }),
      el('select', { class: 'rec-for', 'aria-label': 'What this recording is for', title: 'What it’s for: changing it moves its row (same time and position)',
        onchange: (e) => this.switchTo(e.target.value) }, this.targets().map(([k, l]) => el('option', { value: k, selected: k === c.tab }, l))));
    box = el('div', { id: 'voice-rec', class: 'voice-rec', 'data-k': key, role: 'dialog', 'aria-label': `Recording ${c.recno}` },
      head,
      el('div', { class: 'rec-captured' },
        el('span', {}, p ? `${p.time} ${p.abbr}` : ''),
        el('span', {}, c.lat ? fmtPos(+c.lat, +c.lon, fmt) : 'no position'),
        c.hdg ? el('span', {}, `HDG ${c.hdg}°`) : null,
        c.effort ? el('span', {}, `Effort ${c.effort}`) : null),
      c.tab === 'sightings' || c.tab === 'note' ? el('label', { class: 'row rec-obs-row' }, 'Observer',
        el('select', { class: 'rec-obs', onchange: (e) => this.setObserver(e.target.value) },
          el('option', { value: '' }, '—'), obs.map((o) => el('option', { value: o, selected: o === (c.observer || '') }, o)))) : null,
      el('div', { class: 'meter', title: 'Microphone level' }, el('div', { class: 'meter-bar' }), el('div', { class: 'meter-clip' })),
      prompts.length ? el('ol', { class: 'rec-script', title: 'The script for this table: a reminder of what to say (tap to tick)' },
        prompts.map((pr, i) => el('li', { class: ticks.has(i) ? 'done' : '', onclick: (e) => { e.currentTarget.classList.toggle('done'); ticks.has(i) ? ticks.delete(i) : ticks.add(i); } },
          el('b', {}, pr.label), pr.example ? el('span', { class: 'hint' }, ` “${pr.example}”`) : null))) : null,
      el('div', { class: 'btnrow' },
        el('button', { class: 'primary', onclick: () => this.stop() }, 'Stop and save'),
        el('button', { id: 'rec-restart', title: 'Start this recording over: what was said so far is dropped (same row, time and position)',
          onclick: () => this.restart() }, '↺ Start over'),
        el('button', { class: 'danger', onclick: () => this.discard() }, 'Discard'),
        el('span', { class: 'hint' }, this.set.voice_mode === 'hold' ? 'Let go of the key to stop.' : `Esc or the same key stops it${+this.set.voice_quiet_s ? `; it stops by itself after ${this.set.voice_quiet_s} s of quiet` : ''}.`)));
    document.body.append(box);
    if (pos?.left) Object.assign(box.style, pos);
    this.dragPopup(box, head);
  }

  dragPopup(box, head) {
    let d = null;
    head.addEventListener('pointerdown', (e) => {
      if (e.target.closest('select')) return;
      const r = box.getBoundingClientRect();
      d = { dx: e.clientX - r.left, dy: e.clientY - r.top };
      head.setPointerCapture(e.pointerId);
    });
    head.addEventListener('pointermove', (e) => {
      if (!d) return;
      const x = Math.max(0, Math.min(innerWidth - 80, e.clientX - d.dx)), y = Math.max(0, Math.min(innerHeight - 40, e.clientY - d.dy));
      Object.assign(box.style, { left: `${x}px`, top: `${y}px`, right: 'auto', bottom: 'auto' });
    });
    head.addEventListener('pointerup', () => { d = null; this.popupPos = { left: box.style.left, top: box.style.top }; });
  }

  closePopup(text) {
    const box = $('#voice-rec');
    if (!box) return;
    box.replaceChildren(el('div', { class: 'rec-saved' }, text));
    box.dataset.k = '';
    setTimeout(() => { if (!this.st?.current && box.isConnected && !box.dataset.k) box.remove(); }, 1500);
  }

  // ---------------------------------------------------------------- the level meters
  wantLevel() {
    const want = !this.viewer && this.st?.running && ($('#voice-rec') || this.app.shown('voice') || this.app.shown('voicesettings'));
    if (want && !this.levelTimer) this.levelTimer = setInterval(() => this.pollLevel(), 150);
    if (!want && this.levelTimer) { clearInterval(this.levelTimer); this.levelTimer = null; }
  }

  async pollLevel() {
    if (this._busy) return;
    this._busy = true;
    try {
      const r = await fetch('/api/voice/level').then((x) => x.json());
      this.lastLevel = r.level;
      for (const m of document.querySelectorAll('.meter')) {
        const pct = Math.max(0, Math.min(100, (r.level.db + 60) / 60 * 100));
        m.querySelector('.meter-bar').style.width = `${pct}%`;
        m.querySelector('.meter-bar').classList.toggle('speech', !!r.level.speech);
        m.classList.toggle('clipping', r.level.peak > -1);
      }
    } catch {} finally { this._busy = false; }
  }

  // ---------------------------------------------------------------- Entry → Audio
  renderEntry() {
    const pane = $('#pane-voice');
    if (!pane) return;
    const st = this.st, why = this.why(), c = st?.current;
    const big = this.targets().map(([k, l]) => {
      const key = this.keyOf(k);
      const b = el('button', { class: `rec-big${c?.tab === k ? ' on' : ''}`, 'data-target': k, disabled: !!why && !c,
        title: why || (c?.tab === k ? 'Recording — press again to stop' : `Record ${k === 'note' ? 'a note (no row)' : `for ${l.toLowerCase()}s: a row is added at the press`}${key ? ` (${key})` : ''}`) },
        el('span', { class: 'rec-dot' }, '●'), el('b', {}, l), el('span', { class: 'key' }, key || 'no key'));
      if (this.set.voice_mode === 'hold') {
        b.addEventListener('pointerdown', (e) => { e.preventDefault(); this.press(k); });
        b.addEventListener('pointerup', () => this.release(k));
        b.addEventListener('pointerleave', () => this.release(k));
      } else b.addEventListener('click', () => this.press(k));
      return b;
    });
    const bk = st?.backup || {};
    pane.replaceChildren(
      el('section', { class: 'settings-sec', id: 'voice-entry' }, el('h3', {}, 'Audio'),
        this.viewer ? el('p', { class: 'warnbox' }, 'Recording is done on the laptop running Spyhop (not on viewers).') : null,
        why && !this.viewer ? el('p', { class: 'warnbox', id: 'voice-why' }, why) : null,
        el('div', { class: 'rec-bigs' }, big),
        el('p', { class: 'hint help' }, `Press a record key or button, speak, and press it again to stop (${this.set.voice_mode === 'hold' ? 'now set to hold to talk: let go to stop' : 'or hold to talk: Settings → Audio'}). A row is added to the table at the press, with the time, position and heading of that moment, and the audio is kept with it in the Audio table (the data pane’s last tab), so you can fill in the row while you listen to it later. A new press while one is recording saves it and starts the next. Note only records without making a row (make one later from the Audio table). With speech to text on (Settings → Audio), each recording is then transcribed and its values filled into the row, tinted until someone checks them.`)),
      el('section', { class: 'settings-sec', id: 'voice-status' }, el('h3', {}, 'Microphone'),
        el('label', { class: 'check' }, el('input', { type: 'checkbox', id: 'voice-on', checked: !!this.set.voice_on, disabled: this.viewer,
          onchange: (e) => this.app.saveSettings({ voice_on: e.target.checked }) }),
          el('span', {}, 'Keep the microphone on (so the first words before a press are kept: the pre-roll)')),
        this.statusLines(),
        el('div', { class: 'meter', title: 'Microphone level' }, el('div', { class: 'meter-bar' }), el('div', { class: 'meter-clip' })),
        el('table', { class: 'kv' },
          el('tr', {}, el('th', {}, 'Speech to text'), el('td', { id: 'voice-stt-line' }, this.sttLine())),
          el('tr', {}, el('th', {}, 'Whole-survey backup'), el('td', { id: 'voice-backup-line' }, this.backupLine())),
          el('tr', {}, el('th', {}, 'Voice recordings'), el('td', {}, `${(this.S.tables.recordings?.rows || []).length} in this survey${bk.clip_bytes ? ` (${mb(bk.clip_bytes)})` : ''}`))),
        el('p', {}, el('a', { href: '#', onclick: (e) => { e.preventDefault(); this.app.showTab('voicesettings'); } }, 'Settings → Audio'), ': the microphone, keys, scripts and the backup.')));
  }

  statusLines() {
    const st = this.st;
    if (!st) return el('p', { class: 'hint' }, 'Voice recording isn’t available.');
    const out = [];
    if (!st.available || st.message) out.push(el('p', { class: 'warnbox voice-msg' }, st.message));
    if (st.fallback) out.push(el('p', { class: 'warnbox voice-fallback' }, `The chosen microphone (${st.wanted}) isn’t there: recording with ${st.device || 'the default'} instead. Spyhop switches back when it returns.`));
    if (st.silent_input) out.push(el('p', { class: 'warnbox voice-silent' }, `The microphone sends only silence. ${st.permission_hint}`));
    out.push(el('p', { class: 'hint', id: 'voice-device-line' }, st.running ? `On: ${st.device}` : 'Off (it turns on at a press, or keep it on above).'));
    return el('div', {}, out);
  }

  backupLine() {
    const st = this.st, b = st?.backup || {};
    if (!b.wanted) return 'Off (Settings → Audio)';
    if (b.error) return b.error;
    const parts = [b.on ? 'Recording' : 'On, waiting for an active survey'];
    if (b.bytes) parts.push(`${mb(b.bytes)} so far`);
    if (b.free != null) parts.push(`${mb(b.free)} free`);
    if (b.warning) parts.push(b.warning);
    return parts.join(' · ');
  }

  // ---------------------------------------------------------------- Settings → Audio
  async renderSettings() {
    const pane = $('#pane-voicesettings');
    if (!pane) return;
    const s = this.set, st = this.st, view = this.viewer;
    let devices = [];
    if (!view) try { const r = await api('/api/voice/devices'); devices = r.devices; this.S.voice = r.voice; } catch {}
    const save = (k, v) => this.app.saveSettings({ [k]: v });
    const sel = (k, opts, label, id) => el('label', { class: 'row' }, label, el('select', { id, disabled: view, onchange: (e) => save(k, e.target.value) },
      opts.map(([v, l]) => el('option', { value: v, selected: String(s[k]) === String(v) }, l))));
    const num = (k, label, lo, hi, id) => el('label', { class: 'row' }, label, el('input', { type: 'number', id, min: lo, max: hi, value: s[k], style: 'width:6em', disabled: view,
      onchange: (e) => { const v = +e.target.value; if (v >= lo && v <= hi) save(k, v); else { toast(`${lo}–${hi}`, 'warn'); e.target.value = s[k]; } } }));
    const chk = (k, label, id) => el('label', { class: 'check' }, el('input', { type: 'checkbox', id, checked: !!s[k], disabled: view, onchange: (e) => save(k, e.target.checked) }), el('span', {}, label));
    const testOut = el('div', { id: 'voice-test-out' });
    const keys = this.S.config.shortcuts.filter((x) => x.action.startsWith('record:'));
    const bk = st?.backup || {};
    pane.replaceChildren(
      // 0.86: the Entry tab (off by default): big record buttons, for a touch screen
      view ? null : el('section', { class: 'settings-sec', id: 'voice-entry-tab-sec' }, el('h3', {}, 'Entry tab'),
        el('div', { class: 'grid2 checks' }, chk('entry_tab', 'Show the Entry tab (Entry → Audio: a big record button for each table, and the microphone’s level)', 'voice-entry-tab')),
        el('p', { class: 'hint help' }, 'Recording works without it, with the record keys and the ● Record buttons beside Add row; the Entry tab is handy on a touch screen. It’s this computer’s own setting.')),
      el('section', { class: 'settings-sec', id: 'voice-mic' }, el('h3', {}, 'Microphone'),
        this.statusLines(),
        el('div', { class: 'grid2' },
          el('label', { class: 'row' }, 'Microphone', el('select', { id: 'voice-device', disabled: view, onchange: (e) => save('voice_device', e.target.value) },
            el('option', { value: '' }, 'The computer’s default'),
            devices.map((d) => el('option', { value: d.label, selected: d.label === s.voice_device }, `${d.label}${d.default ? ' (default)' : ''}`)),
            s.voice_device && !devices.some((d) => d.label === s.voice_device) ? el('option', { value: s.voice_device, selected: true }, `${s.voice_device} (not connected)`) : null)),
          sel('voice_mode', [['press', 'Press to start, press again to stop'], ['hold', 'Hold the key to talk']], 'Start and stop', 'voice-mode'),
          num('voice_quiet_s', 'Also stop after quiet (s, 0 = never)', 0, 60, 'voice-quiet'),
          sel('voice_preroll_s', [['0', 'Off'], ['1.5', '1.5 s'], ['3', '3 s']], 'Pre-roll (kept from before the press)', 'voice-preroll'),
          num('voice_max_s', 'Longest recording (s)', 10, 1800, 'voice-max'),
          sel('voice_format', FORMAT_OPTS, 'File format', 'voice-format')),
        el('div', { class: 'meter', title: 'Microphone level (while it’s on)' }, el('div', { class: 'meter-bar' }), el('div', { class: 'meter-clip' })),
        el('div', { class: 'grid2 checks' }, chk('voice_beeps', 'Beep at the start and the stop', 'voice-beeps')),
        view ? null : el('div', { class: 'btnrow' },
          el('button', { id: 'voice-refresh', onclick: () => this.renderSettings() }, 'Look for microphones again'),
          el('button', { id: 'voice-test', disabled: !!st?.current || st?.available === false, onclick: async (e) => {
            e.target.disabled = true; testOut.replaceChildren(el('p', { class: 'hint' }, 'Recording 5 s: say something…'));
            try {
              const r = (await api('/api/voice/test', {})).test;
              testOut.replaceChildren(el('p', { class: r.silent ? 'warnbox' : 'hint' }, r.silent ? `Nothing was heard (loudest ${r.peak_db} dB). ${r.hint}` : `Recorded ${r.seconds} s (loudest ${r.peak_db} dB): play it back.`),
                el('audio', { controls: true, src: `${r.url}?t=${Date.now()}`, autoplay: true }));
            } catch { testOut.replaceChildren(); }
            e.target.disabled = false;
          } }, 'Test: record 5 s and play back')),
        testOut,
        el('p', { class: 'hint help' }, 'Spyhop records the microphone itself (not the browser). A headset or a lapel microphone close to the mouth works best in a plane or on deck. The first time, the computer may ask whether Spyhop (or Terminal) may use the microphone: say yes. With the pre-roll, the stream stays on so the words just before a press are kept; the noise of wind and engines is left in the audio as it is.')),
      el('section', { class: 'settings-sec', id: 'voice-backup-sec' }, el('h3', {}, 'Record the whole survey'),
        el('div', { class: 'grid2 checks' }, chk('voice_backup', 'Record the whole survey as a backup (while it’s active)', 'voice-backup')),
        el('div', { class: 'grid2' }, sel('voice_backup_format', BACKUP_OPTS, 'Backup format', 'voice-backup-format')),
        el('p', { id: 'voice-backup-status' }, this.backupLine()),
        el('p', { class: 'hint help' }, `The microphone is recorded from the survey’s start to its end, into 10-minute files in the survey folder’s audio/continuous folder, as a safety net for presses that were missed: any row’s “Play the backup” (in the data tables’ toolbar and the map popups) plays it from 30 s before that row’s time. FLAC 16 kHz mono takes about 30–60 MB an hour, WAV 16 kHz about 115 MB. Spyhop warns when under 2 GB are free and stops the backup (not the recordings) under 500 MB.${bk.free != null ? ` Free now: ${mb(bk.free)}.` : ''}`)),
      el('section', { class: 'settings-sec', id: 'voice-keys' }, el('h3', {}, 'Keys'),
        keys.length ? el('table', { class: 'kv' }, keys.map((k) => el('tr', {}, el('th', {}, this.forLabel(k.action.split(':')[1]) || k.action), el('td', { class: 'mono' }, k.combo))))
          : el('p', { class: 'hint' }, 'No record keys yet.'),
        el('p', {}, 'Change them in ', el('a', { href: '#', onclick: (e) => { e.preventDefault(); this.app.showTab('shortcuts'); } }, 'Template → Shortcuts'),
          ' (actions record:sightings, record:effort, record:events, record:note).'),
        view || keys.length ? null : el('button', { id: 'voice-add-keys', onclick: () => this.addDefaultKeys() }, 'Add the usual keys (F9, F10, Shift+F9, Shift+F10)'),
        el('p', { class: 'hint help' }, 'A USB foot pedal or a presenter clicker that sends one of these keys works as a record button. On a Mac, F9 and F10 may need the fn key (or System Settings → Keyboard → Use F1, F2, etc. keys as standard function keys).')),
      this.sttSection(),
      this.scriptsSection());
    this.wantLevel();
  }

  // ---------------------------------------------------------------- 0.66: speech to text (Settings → Audio)
  sttSection() {
    const s = this.set, view = this.viewer;
    const save = (k, v) => this.app.saveSettings({ [k]: v });
    return el('section', { class: 'settings-sec', id: 'voice-stt' }, el('h3', {}, 'Speech to text'),
      el('label', { class: 'check' }, el('input', { type: 'checkbox', id: 'voice-stt-on', checked: !!s.voice_stt, disabled: view,
        onchange: (e) => save('voice_stt', e.target.checked) }), el('span', {}, 'Transcribe recordings on this computer (offline) and fill in their rows')),
      el('div', { id: 'stt-live' }, this.sttLive()),
      el('div', { class: 'grid2' },
        el('label', { class: 'row' }, 'Unsure values', el('select', { id: 'voice-unsure', disabled: view, onchange: (e) => save('voice_unsure', e.target.value) },
          [['guess', 'Fill in the best guess (marked ?)'], ['blank', 'Leave the cell empty (marked “not heard”)']].map(([v, l]) => el('option', { value: v, selected: s.voice_unsure === v }, l)))),
        el('label', { class: 'row' }, 'Transcribe', el('select', { id: 'voice-stt-power', disabled: view, onchange: (e) => { this.app.saveSettings({ voice_stt_power: e.target.value }).then(() => this.renderSettings()); } },
          [['any', 'Always'], ['plugged', 'Only when plugged in'], ['battery', 'When plugged in, or the battery is above…']].map(([v, l]) => el('option', { value: v, selected: s.voice_stt_power === v }, l)))),
        s.voice_stt_power === 'battery' ? el('label', { class: 'row' }, 'Battery above (%)', el('input', { type: 'number', id: 'voice-stt-pct', min: 5, max: 95, value: s.voice_stt_min_pct, style: 'width:6em', disabled: view,
          onchange: (e) => save('voice_stt_min_pct', +e.target.value) })) : null),
      el('div', { class: 'grid2 checks' }, el('label', { class: 'check' }, el('input', { type: 'checkbox', id: 'voice-highpass', checked: s.voice_highpass !== false, disabled: view,
        onchange: (e) => save('voice_highpass', e.target.checked) }), el('span', {}, 'Cut low rumble (wind, engines) from what the transcriber hears (the saved audio is never changed)'))),
      el('label', { class: 'row block' }, 'Extra words the transcriber should know (place names, IDs, vessel names…), besides the Dropdowns lists',
        el('textarea', { id: 'voice-words', rows: 2, disabled: view, placeholder: 'e.g. Stellwagen, Jeffreys Ledge, R/V Shearwater',
          onchange: (e) => save('voice_words', e.target.value) }, s.voice_words || '')),
      el('p', { class: 'hint help' }, 'Speech to text runs on this computer, without the internet, using OpenAI’s Whisper speech recognition (the faster-whisper engine). It isn’t installed with Spyhop: install the engine and download a model here once, while you have internet (at the dock); each computer that transcribes needs them. After each recording, Spyhop transcribes it in the background (one at a time, at low priority, so recording and data entry never wait) and reads the values into its row using the table’s script and the Dropdowns lists. Cells filled from speech are tinted until someone checks them: editing a cell checks it, and so does pressing Enter on it. A ? means a guess (e.g. “about forty”); “not heard” means a value the script asks for wasn’t heard. Speech never overwrites a value someone typed. Words that weren’t used are shown in the recording’s panel, to add to Notes. Larger models are more accurate but slower: Small is recommended when there’s room (Base for slower computers); Test speed shows how long a clip takes here.'));
  }

  sttLive() {
    const t = this.st?.stt, view = this.viewer;
    if (!t) return el('p', { class: 'hint' }, 'Speech to text isn’t available.');
    const e = t.engine, s = this.set;
    const run = async (url, body = {}, btn) => { if (btn) btn.disabled = true; try { return await api(url, body); } catch { return null; } finally { if (btn) btn.disabled = false; } };
    const engine = el('div', { class: 'stt-engine', id: 'stt-engine' },
      el('p', {}, el('b', {}, 'Engine: '), e.installed ? `installed (faster-whisper ${e.version}${e.outdated ? `; this Spyhop wants ${e.wanted}` : ''})`
        : e.busy === 'install' ? 'installing…' : 'not installed (about 100 MB to download, once)'),
      e.error ? el('p', { class: 'warnbox', id: 'stt-error' }, e.error) : null,
      !view && !this.app.netPolicy('install') && (!e.installed || e.outdated || (t.models || []).some((m) => !m.downloaded)) ? this.app.netNote('install', 'Installing the engine and downloading models need the internet.') : null,
      e.busy ? el('pre', { class: 'stt-log', id: 'stt-log' }, (e.log || []).join('\n')) : null,
      view ? null : el('div', { class: 'btnrow' },
        !e.installed || e.outdated ? el('button', { class: 'primary', id: 'stt-install', disabled: !!e.busy || !this.app.netPolicy('install'), onclick: async (ev) => {
          if (!await this.app.netAsk('install', 'Installing the engine downloads about 100 MB.')) return;       // 0.74
          const r = await run('/api/voice/stt/install', {}, ev.target);
          if (r?.ok) toast('The speech-to-text engine is installed.', 'info');
        } }, e.outdated ? 'Update the engine' : 'Install the engine') : null,
        e.installed && !e.fake ? el('button', { id: 'stt-uninstall', disabled: !!e.busy, onclick: async (ev) => {
          const ok = await modal({ title: 'Remove the speech-to-text engine?', body: el('p', {}, 'Its packages are removed from Spyhop’s Python (the models stay until you delete them). Recording still works.'),
            buttons: [{ label: 'Cancel', value: false }, { label: 'Remove', primary: true, value: true }] });
          if (ok) await run('/api/voice/stt/uninstall', {}, ev.target);
        } }, 'Remove the engine') : null));
    const rows = (t.models || []).map((m) => {
      const d = m.downloading;
      const pct = d && d.total ? Math.min(100, Math.round(100 * d.done / d.total)) : 0;
      const sp = m.speed ? `about ${m.speed.seconds} s for a ${m.speed.clip} s clip here` : '';
      const state = d && d.error ? el('span', { class: 'stt-err' }, d.error)
        : d ? el('span', {}, el('progress', { max: 100, value: pct }), ` ${pct} %`)
          : m.downloaded ? `Downloaded${sp ? ` · ${sp}` : ''}` : '';
      const act = view ? null : d ? el('button', { class: 'stt-cancel', onclick: (ev) => run('/api/voice/stt/cancel', { model: m.key }, ev.target) }, d.error ? 'OK' : 'Cancel')
        : m.downloaded ? [el('button', { class: 'stt-speed', disabled: !e.installed, title: e.installed ? 'Time a 10 s clip with this model on this computer' : 'Install the engine first', onclick: async (ev) => {
          ev.target.textContent = 'Testing…'; await run('/api/voice/stt/speed', { model: m.key }, ev.target); ev.target.textContent = 'Test speed'; } }, 'Test speed'),
          el('button', { class: 'stt-delete', onclick: async (ev) => {
            const ok = await modal({ title: `Delete the ${m.label} model?`, body: el('p', {}, `It frees ${mb(m.bytes || m.mb * 1024 * 1024)}. Download it again to use it.`),
              buttons: [{ label: 'Cancel', value: false }, { label: 'Delete', primary: true, value: true }] });
            if (ok) run('/api/voice/stt/delete', { model: m.key }, ev.target);
          } }, 'Delete')]
          : el('button', { class: 'stt-download', disabled: !this.app.netPolicy('install'), onclick: async (ev) => {
            if (await this.app.netAsk('install', `Downloading the ${m.label} model downloads ${mb((m.mb || 0) * 1024 * 1024)}.`)) run('/api/voice/stt/download', { model: m.key }, ev.target);
          } }, 'Download');
      return el('tr', { 'data-model': m.key, class: s.voice_model === m.key ? 'in-use' : '' },
        el('td', {}, el('input', { type: 'radio', name: 'voice-model', value: m.key, checked: s.voice_model === m.key, disabled: view, title: 'Use this model',
          onchange: () => this.app.saveSettings({ voice_model: m.key }) })),
        el('td', {}, el('b', {}, m.label), el('div', { class: 'hint' }, m.key)), el('td', { class: 'num' }, `${m.mb >= 1000 ? `${(m.mb / 1024).toFixed(1)} GB` : `${m.mb} MB`}`),
        el('td', {}, m.note), el('td', { class: 'stt-state' }, state), el('td', { class: 'inline' }, act));
    });
    const now = t.now ? `Transcribing recording ${t.now.recno}…` : '';
    const queue = !s.voice_stt ? 'Off: recordings are kept, not transcribed.'
      : t.ready ? (now || (t.waiting ? `${t.waiting} waiting.` : 'Ready: each recording is transcribed after it stops.')) + (now && t.waiting ? ` ${t.waiting} more waiting.` : '')
        : `${t.why}${t.waiting ? ` (${t.waiting} waiting)` : ''}`;
    return el('div', {}, engine,
      el('div', { class: 'table-scroll' }, el('table', { class: 'track-style stt-models', id: 'stt-models' },
        el('thead', {}, el('tr', {}, ['Use', 'Model', 'Size', '', 'On this computer', ''].map((h) => el('th', {}, h)))), el('tbody', {}, rows))),
      el('p', { id: 'stt-queue', class: t.ready || !s.voice_stt ? 'hint' : 'warnbox' }, queue),
      !view && s.voice_stt && t.untranscribed ? el('button', { id: 'stt-all', onclick: (ev) => run('/api/voice/transcribe', { all: true }, ev.target) },
        `Transcribe the ${t.untranscribed} recording${t.untranscribed === 1 ? '' : 's'} not transcribed yet`) : null);
  }

  sttLine() {
    const t = this.st?.stt;
    if (!t || !this.set.voice_stt) return 'Off — record only (Settings → Audio)';
    const m = (t.models || []).find((x) => x.key === this.set.voice_model);
    if (!t.ready) return t.why;
    return `On (${m?.label || this.set.voice_model} model)${t.now ? ` · transcribing recording ${t.now.recno}` : ''}${t.waiting ? ` · ${t.waiting} waiting` : ''}`;
  }

  updateSettingsStatus() {
    const pane = $('#pane-voicesettings');
    if (!pane) return;
    const live = $('#stt-live'); if (live) live.replaceChildren(this.sttLive());
    const lines = pane.querySelector('#voice-mic > div:not(.grid2):not(.meter)');
    if (lines) lines.replaceWith(this.statusLines());
    const b = $('#voice-backup-status'); if (b) b.textContent = this.backupLine();
    const t = $('#voice-test'); if (t) t.disabled = !!this.st?.current || this.st?.available === false;
  }

  async addDefaultKeys() {
    const want = [['F9', 'record:sightings'], ['F10', 'record:effort'], ['Shift+F9', 'record:events'], ['Shift+F10', 'record:note']];
    const used = new Set(this.S.config.shortcuts.map((x) => x.combo.toLowerCase()));
    const add = want.filter(([c]) => !used.has(c.toLowerCase())).map(([combo, action]) => ({ combo, action, prefill: '', focus: '' }));
    if (!add.length) { toast('Those keys are taken: set the record keys in Template → Shortcuts.', 'warn'); return; }
    try {
      await api('/api/config/shortcuts', { rows: [...this.S.config.shortcuts, ...add] });
      toast(`Added ${add.map((a) => a.combo).join(', ')}.`, 'info');
    } catch {}
  }

  // the scripts: one per table, an ordered list of prompts (label, the columns it fills, an example)
  scriptsSection() {
    const view = this.viewer;
    const all = this.scripts();
    if (!this.scriptDraft) this.scriptDraft = JSON.parse(JSON.stringify(all));
    if (!this.S.schema.tabs[this.scriptTab] || !this.app.rowTabs().includes(this.scriptTab)) this.scriptTab = 'sightings';
    const d = this.scriptDraft, tab = this.scriptTab;
    const cols = this.S.schema.tabs[tab].columns.filter((c) => !c.hidden && !c.readonly && !c.auto && !['Map', 'PlatformLat', 'PlatformLon'].includes(c.key));
    const labelOf = (k) => cols.find((c) => c.key === k)?.label || k;
    const move = (from, to) => { d[tab].splice(to, 0, d[tab].splice(from, 1)[0]); this.redrawScripts(); setTimeout(() => $$('#script-table .drag-handle')[to]?.focus(), 0); };
    const list = d[tab] || [];
    const rows = list.map((p, i) => el('tr', {},
      el('td', { class: 'drag-cell' }, view ? null : rowHandle(i, list.length, move), ` ${i + 1}`),
      el('td', {}, el('input', { type: 'text', value: p.label, class: 'sc-label', 'aria-label': 'Prompt', disabled: view, oninput: (e) => { p.label = e.target.value; } })),
      el('td', {}, el('details', { class: 'sc-cols' }, el('summary', {}, p.columns.map(labelOf).join(', ') || '(no columns)'),
        el('div', {}, cols.map((c) => el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: p.columns.includes(c.key), disabled: view,
          onchange: (e) => { p.columns = cols.map((x) => x.key).filter((k) => k === c.key ? e.target.checked : p.columns.includes(k)); e.target.closest('details').querySelector('summary').textContent = p.columns.map(labelOf).join(', ') || '(no columns)'; } }), el('span', {}, c.label)))))),
      el('td', {}, el('input', { type: 'text', value: p.example, class: 'sc-example', 'aria-label': 'Example', placeholder: 'e.g. “three, one calf”', disabled: view, oninput: (e) => { p.example = e.target.value; } })),
      el('td', { class: 'inline' }, view ? null : [
        el('button', { class: 'danger', title: 'Remove', onclick: () => { d[tab].splice(i, 1); this.redrawScripts(); } }, '✕')])));
    return el('section', { class: 'settings-sec', id: 'voice-scripts' }, el('h3', {}, 'Scripts'),
      el('div', { class: 'sub-tabs' }, this.app.rowTabs().map((k) => [k, this.S.schema.tabs[k].title]).map(([k, l]) =>
        el('button', { class: k === tab ? 'active' : '', 'data-script': k, onclick: () => { this.scriptTab = k; this.redrawScripts(); } }, l))),
      el('div', { class: 'table-scroll' }, el('table', { class: 'track-style', id: 'script-table' },
        el('thead', {}, el('tr', {}, ['#', 'Prompt', 'Columns it fills', 'Example', ''].map((h) => el('th', {}, h)))), el('tbody', {}, rows))),
      view ? null : el('div', { class: 'btnrow' },
        el('button', { id: 'script-add', onclick: () => { (d[tab] ||= []).push({ label: 'New prompt', columns: [], example: '' }); this.redrawScripts(); } }, '+ Prompt'),
        el('button', { id: 'script-rebuild', title: 'One prompt per column of the table, in the order the table shows them here, leaving out the columns hidden with Columns…', onclick: () => {
          // 0.67.1: the table's own column order on this computer, without the columns hidden with Columns…
          const shown = this.app.grids[tab]?.visibleCols?.() || cols;
          d[tab] = shown.filter((c) => cols.some((x) => x.key === c.key) && c.type !== 'seq').map((c) => ({ label: c.label, columns: [c.key], example: '' }));
          this.redrawScripts(); } }, 'Rebuild from the table’s columns'),
        el('button', { id: 'script-defaults', onclick: () => { this.scriptDraft = null; this.app.saveSettings({ voice_scripts: null }).then(() => this.redrawScripts()); } }, 'Use the defaults'),
        el('button', { class: 'primary', id: 'script-save', onclick: () => this.saveScripts() }, 'Save')),
      el('p', { class: 'hint help' }, 'The script is what the observer says, in order: the recorder shows it as numbered prompts with an example of the phrasing, as a memory aid (tap a prompt to tick it). Speech to text also uses it: a number said with no keyword (“humpback, three”) goes to the script’s number columns in order, and the examples help the transcriber with the words. Scripts are part of the template, so the whole team uses the same ones; changing them only affects new recordings.'));
  }

  redrawScripts() {
    const sec = $('#voice-scripts');
    if (sec) sec.replaceWith(this.scriptsSection());
  }

  async saveScripts() {
    try {
      await this.app.saveSettings({ voice_scripts: this.scriptDraft });
      this.scriptDraft = null;
      toast('Scripts saved.', 'info');
      this.redrawScripts();
    } catch {}
  }

  // ---------------------------------------------------------------- the Recordings table
  recRows() { return this.S.tables.recordings?.rows || []; }

  filterRows(rows) {
    return this.recFilter === 'unlinked' ? rows.filter((r) => ['note', 'no-row', 'failed'].includes(r.Status)) : rows;
  }

  recToolbarExtras(tab) {
    return el('span', { class: 'inline rec-filter' }, 'Show: ',
      [['all', 'All'], ['unlinked', 'Not linked']].map(([k, l]) => el('button', { 'data-filter': k, class: this.recFilter === k ? 'active' : '',
        title: k === 'unlinked' ? 'Notes, recordings whose row was deleted, and failed ones' : 'Every recording', onclick: (e) => {
          this.recFilter = k; e.target.parentElement.querySelectorAll('button').forEach((b) => b.classList.toggle('active', b.dataset.filter === k));
          this.app.grids[tab]?.render(); } }, l)));
  }

  // the side panel of the selected recording
  showRecording(id) {
    const pane = $('#pane-recordings');
    if (!pane) return;
    let panel = $('#rec-panel');
    const r = this.recRows().find((x) => x.RowID === id);
    if (!r) { panel?.remove(); pane.classList.remove('with-panel'); return; }
    if (panel?.dataset.id === id && panel.dataset.v === JSON.stringify(r)) return;
    panel?.remove();
    const p = timeParts(r.DateTime, this.app.clock());
    const fmt = this.S.config.settings.latlon_format;
    const url = this.viewer || !r.File || r.Status === 'recording' ? null : `/api/voice/audio/${encodeURIComponent(r.File)}`;
    const audio = url ? el('audio', { controls: true, preload: 'metadata', src: url, class: 'rec-audio' }) : null;
    const linked = r.LinkedTab && r.Status !== 'no-row';
    panel = el('aside', { id: 'rec-panel', 'data-id': id, 'data-v': JSON.stringify(r), 'aria-label': `Recording ${r.RecNo}` },
      el('div', { class: 'rec-panel-head' }, el('b', {}, `Recording ${r.RecNo}`), el('span', { class: `rec-status st-${r.Status}` }, r.Status),
        el('span', { class: 'grow' }), el('button', { class: 'pane-btn', title: 'Close', onclick: () => { this.app.grids.recordings.sel = null; this.showRecording(null); } }, '✕')),
      el('p', { class: 'hint' }, `${p ? `${p.date} ${p.time} ${p.abbr}` : ''} · ${r.PlatformLat ? fmtPos(+r.PlatformLat, +r.PlatformLon, fmt) : 'no position'}${r.Len ? ` · ${r.Len} s` : ''}${r.Obs ? ` · ${r.Obs}` : ''}`),
      audio || el('p', { class: 'hint' }, this.viewer ? 'Voice recordings are played on the laptop running Spyhop.' : r.Status === 'recording' ? 'Still recording…' : 'No audio file.'),
      this.transcriptBlock(r, id),
      el('div', { class: 'btnrow' },
        linked ? el('button', { id: 'rec-goto', onclick: () => { this.app.showTab(r.LinkedTab); this.app.grids[r.LinkedTab]?.select(r.LinkedRowID); } }, `Go to ${r.Row || 'its row'}`) : null,
        !this.viewer && !linked && ['note', 'no-row'].includes(r.Status) ? this.targets().filter(([k]) => k !== 'note').map(([k, l]) =>
          el('button', { class: 'rec-make', 'data-table': k, onclick: async () => { try { const res = await api('/api/voice/make-row', { id, table: k }); this.app.showTab(k); setTimeout(() => this.app.grids[k]?.select(res.row.RowID), 50); } catch {} } }, `Make a ${l.toLowerCase()} row`)) : null,
        this.viewer || !r.File || ['recording', 'waiting', 'transcribing'].includes(r.Status) ? null : el('button', { id: 'rec-transcribe', title: 'Transcribe it (again) and fill in what is still empty or not checked in its row',
          onclick: async (e) => { e.target.disabled = true; try { await api('/api/voice/transcribe', { id }); } catch { e.target.disabled = false; } } }, r.Transcript ? 'Transcribe again' : 'Transcribe'),
        !this.viewer && linked && !['recording', 'waiting', 'transcribing'].includes(r.Status) ? el('button', { id: 'rec-again',
          title: 'Made a mistake? Delete this recording and record its row again', onclick: () => this.recordAgain(r) }, '↺ Record again') : null,
        this.viewer ? null : el('button', { class: 'rec-around', onclick: () => this.playAround(r.DateTime, `Recording ${r.RecNo}`) }, 'Play the backup from 30 s before'),
        this.viewer || r.Status === 'recording' ? null : el('button', { class: 'danger', id: 'rec-delete', onclick: async () => {
          const ok = await modal({ title: `Delete recording ${r.RecNo}?`, body: el('p', {}, 'Its audio file is deleted for good (this can’t be undone). Its row, if it has one, stays.'),
            buttons: [{ label: 'Cancel', value: false }, { label: 'Delete', primary: true, value: true }] });
          if (ok) try { await api('/api/voice/delete', { id }); } catch {}
        } }, 'Delete recording')),
      el('p', { class: 'hint mono' }, r.File));
    pane.append(panel);
    pane.classList.add('with-panel');
  }

  // 0.66: the transcript and what was read from it (loaded from the recording's details file)
  transcriptBlock(r, id) {
    const box = el('div', { class: 'rec-text', id: 'rec-text' });
    const msg = { waiting: 'Waiting to be transcribed…', transcribing: 'Transcribing…', 'no-speech': 'No speech was found in it.',
      recording: '' }[r.Status];
    if (!r.Transcript) {
      const off = !this.set.voice_stt;
      box.append(el('p', { class: 'hint rec-transcript' }, msg ?? (off ? 'Not transcribed: speech to text is off (Settings → Audio).' : 'Not transcribed yet.')));
      if (r.Status === 'failed' && r.Notes) box.append(el('p', { class: 'warnbox' }, r.Notes));
      return box;
    }
    box.append(el('p', { class: 'rec-full rec-transcript' }, r.Transcript));
    if (this.viewer) return box;
    api(`/api/voice/details?id=${encodeURIComponent(id)}`).then(({ details: d }) => {
      if (!d || !box.isConnected) return;
      if (d.transcript) box.querySelector('.rec-transcript').textContent = d.transcript;
      const tab = r.LinkedTab, cols = this.S.schema.tabs[tab]?.columns || [];
      const label = (k) => cols.find((c) => c.key === k)?.label || k;
      const parse = d.parse || {};
      const order = (k) => { const i = cols.findIndex((c) => c.key === k); return i < 0 ? 999 : i; };
      const rows = Object.entries(parse).sort((a, b) => order(a[0]) - order(b[0])).map(([k, v]) => {
        const kept = d.kept?.[k];
        const how = kept != null ? `kept “${kept}” (typed)` : d.skipped?.[k] ? `not used: ${d.skipped[k]}` : !(k in (d.applied || {})) ? 'left empty (unsure)' : v.sure ? '' : 'a guess';
        return el('tr', {}, el('th', {}, label(k)), el('td', {}, String(v.value), v.sure ? '' : el('b', { class: 'vf-q-mark' }, ' ?')),
          el('td', { class: 'heard' }, v.heard ? `“${v.heard}”` : ''), el('td', { class: 'hint' }, how));
      });
      if (rows.length) box.append(el('p', { class: 'hint' }, `Read into ${r.Row || 'its row'}:`), el('table', { class: 'rec-read', id: 'rec-read' }, el('tbody', {}, rows)));
      else if (tab) box.append(el('p', { class: 'hint' }, 'No values were recognised in it.'));
      if (d.leftover) {
        box.append(el('p', { class: 'rec-left' }, el('span', { class: 'hint' }, 'Not used: '), `“${d.leftover}” `,
          tab && r.Status !== 'no-row' ? el('button', { id: 'rec-to-notes', onclick: async (e) => { e.target.disabled = true; try { await api('/api/voice/leftover', { id }); e.target.closest('.rec-left').remove(); } catch { e.target.disabled = false; } } }, 'Add to Notes') : null));
      }
      if (d.engine) box.append(el('p', { class: 'hint' }, `${d.engine}${d.stt?.seconds != null ? `, took ${d.stt.seconds} s` : ''}`));
    }).catch(() => {});
    return box;
  }

  hasRecording(n) { return this.recRows().some((x) => String(x.RecNo) === String(n)); }

  // ▶ in a row of Sightings / Effort / Events made by a recording
  playRow(tab, row) {
    const n = /rec=(\d+)/.exec(row.Voice || '')?.[1];
    const r = n && this.recRows().find((x) => x.RecNo === n);
    if (!r) { toast('That recording isn’t in the Audio table.', 'warn'); return; }
    this.app.showTab('recordings');
    this.app.grids.recordings.select(r.RowID);
    setTimeout(() => $('#rec-panel audio')?.play().catch(() => {}), 150);
  }

  // the whole-survey backup from 30 s before a time, in a small player
  async playAround(when, title) {
    let r;
    try { r = (await api(`/api/voice/around?time=${encodeURIComponent(when)}`)).around; } catch { return; }
    $('#voice-player')?.remove();
    const p = timeParts(when, this.app.clock());
    const audio = el('audio', { controls: true, autoplay: true, src: r.url });
    audio.addEventListener('loadedmetadata', () => { audio.currentTime = r.offset; });
    const box = el('div', { id: 'voice-player', class: 'voice-player', role: 'dialog', 'aria-label': 'Whole-survey backup' },
      el('div', { class: 'rec-head' }, el('b', {}, `Backup · ${title || ''}`), el('span', { class: 'hint' }, ` from 30 s before ${p ? p.time : ''}`), el('span', { class: 'grow' }),
        el('button', { class: 'pane-btn', title: 'Close', onclick: () => box.remove() }, '✕')),
      audio, el('p', { class: 'hint mono' }, `${r.file} at ${fmtDuration(r.offset)}`));
    document.body.append(box);
  }

  // the selected row's time in the backup (the data tables' toolbar)
  playAroundSelected(tab) {
    const g = this.app.grids[tab], r = g?.sel && g.row(g.sel.id);
    if (!r) { toast('Select a row first.', 'warn'); return; }
    this.playAround(r.DateTime, `${this.S.schema.tabs[tab].title} row`);
  }

  updateBackupButtons() {
    const has = !this.viewer && !!(this.st?.backup?.wanted || this.st?.backup?.bytes);
    for (const t of [...this.app.rowTabs(), 'events']) { const b = $(`#backup-${t}`); if (b) b.hidden = !has; }
  }
}
