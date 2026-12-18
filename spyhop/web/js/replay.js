// 0.100: Replay Survey (Survey → Current, for an ended survey). Only the map changes: a bar under it with a
// playhead, and the map draws only what was recorded up to the playhead (the trackline, sightings, events,
// audio, the survey start and end), with the vessel where it was then. The tables are untouched and can be
// edited as usual; the map shows each change straight away (it is drawn from the same data).
import { el, timeParts, effortColor, isOn, trackStates, esc } from './util.js';
import { shapeSvg } from './map.js';
import { Resights } from './resights.js';

export const SPEEDS = [1, 10, 60, 300];
const DRAW_MS = 250;            // the map's data are redrawn at most this often while playing (the vessel every frame)

export class Replay {
  constructor(app) {
    this.app = app;
    this.at = null;             // the playhead (ms), or null: not replaying
    this.playing = false;
    this.speed = 60;
    this.prefix = null;
  }

  get on() { return this.at !== null; }

  // offered for a survey that has ended (it's still open, and its data can be corrected)
  available() { const sv = this.app.S.survey; return !!(sv && sv.ended && !sv.active && this.span()); }

  // the survey's first and last recorded times: the trackline and the rows of the tables drawn on the map
  span() {
    const S = this.app.S;
    let lo = Infinity, hi = -Infinity;
    const see = (iso) => { const t = Date.parse(iso); if (Number.isFinite(t)) { if (t < lo) lo = t; if (t > hi) hi = t; } };
    if (S.track?.length) { see(S.track[0].DateTime); see(S.track.at(-1).DateTime); }
    for (const tab of ['effort', 'sightings', 'events', 'recordings']) for (const r of S.tables[tab]?.rows || []) see(r.DateTime);
    return hi > lo ? [lo, hi] : null;
  }

  start() {
    const span = this.span();
    if (!span) return;
    [this.t0, this.t1] = span;
    this.prefix = this.app.S.survey.prefix;
    this.at = this.t0;
    this.playing = false;
    this.buildBar();
    this.app.map.setReplay(this.at);
    this.app.map.fitSurvey({ quiet: true });
    this.paint();
    if (this.app.shown('survey')) this.app.renderSurvey();
  }

  stop() {
    if (!this.on) return;
    this.pause();
    this.at = null;
    $bar()?.remove();
    document.getElementById('replay-pill')?.remove();
    document.getElementById('map-pane')?.classList.remove('replaying');
    this.app.map.map.invalidateSize();
    this.app.map.setReplay(null);
    if (this.app.shown('survey')) this.app.renderSurvey();
  }

  // the survey was closed, another one opened, or it was continued (its End row deleted): replay stops
  check() {
    if (!this.on) return;
    const sv = this.app.S.survey;
    if (!sv || sv.prefix !== this.prefix || !sv.ended) { this.stop(); return; }
    const span = this.span();                       // rows edited: the span or the Effort ribbon may have changed
    if (span) { [this.t0, this.t1] = span; this.at = Math.min(Math.max(this.at, this.t0), this.t1); this.drawRibbon(); this.paint(); }
    if (!this.playing) this.app.map.setReplay(this.at);
  }

  play() {
    if (this.playing) return;
    if (this.at >= this.t1) this.seek(this.t0);
    this.playing = true;
    let last = performance.now(), drawn = 0;
    const step = (now) => {
      if (!this.playing) return;
      this.at = Math.min(this.t1, this.at + (now - last) * this.speed);
      last = now;
      const full = now - drawn >= DRAW_MS || this.at >= this.t1;
      if (full) drawn = now;
      this.app.map.setReplay(this.at, { data: full });
      this.paint();
      if (this.at >= this.t1) { this.pause(); return; }
      this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
    this.paint();
  }

  pause() {
    this.playing = false;
    cancelAnimationFrame(this.raf);
    if (this.on) { this.app.map.setReplay(this.at); this.paint(); }
  }

  seek(t) {
    this.at = Math.min(Math.max(t, this.t0), this.t1);
    this.app.map.setReplay(this.at);
    this.paint();
  }

  setSpeed(s) { this.speed = s; this.paint(); }

  // ---------------------------------------------------------------- the bar under the map
  buildBar() {
    $bar()?.remove();
    document.getElementById('replay-pill')?.remove();
    const body = document.querySelector('#map-pane .pane-body');
    const ribbon = el('div', { class: 'replay-ribbon' });
    const head = el('div', { class: 'replay-head', 'aria-hidden': 'true' });
    // 0.114: the sightings above the ribbon and the events below it, in their map colors, with their numbers
    const above = el('div', { class: 'replay-marks above' }), below = el('div', { class: 'replay-marks below' });
    const track = el('div', { class: 'replay-track', id: 'replay-track', role: 'slider', tabindex: '0', 'aria-label': 'Replay time',
      onpointerdown: (e) => this.drag(e), onkeydown: (e) => this.key(e) }, above, ribbon, below, head);
    // 0.124: "Sightings" by the marks above, "Events" by those below
    const lane = el('div', { class: 'replay-lane' },
      el('div', { class: 'replay-labels', 'aria-hidden': 'true' }, el('span', {}, 'Sightings'), el('span', {}, 'Events')), track);
    const bar = el('div', { id: 'replay-bar' },
      el('div', { class: 'replay-row' },
        el('button', { id: 'replay-start', title: 'Back to the start', 'aria-label': 'Back to the start', onclick: () => { this.pause(); this.seek(this.t0); } }, '⏮'),
        el('button', { id: 'replay-play', class: 'primary', onclick: () => (this.playing ? this.pause() : this.play()) }, '▶'),
        el('div', { class: 'replay-speeds', role: 'group', 'aria-label': 'Speed' },
          SPEEDS.map((s) => el('button', { 'data-speed': String(s), onclick: () => this.setSpeed(s) }, `${s}×`))),
        el('span', { id: 'replay-time', class: 'mono' }),
        el('span', { class: 'tabs-spacer' }),
        el('button', { id: 'replay-close', onclick: () => this.stop() }, '✕ Close replay')),
      lane,
      el('div', { class: 'replay-hours mono', id: 'replay-hours' }));
    body.append(bar);
    document.querySelector('#map-pane .pane-title')?.after(el('span', { id: 'replay-pill', class: 'pill on' }, 'Replay'));
    document.getElementById('map-pane').classList.add('replaying');
    this.app.map.map.invalidateSize();
    this.drawRibbon();
  }

  // the Effort states along the survey (in their colors) under the playhead, with the hours below
  drawRibbon() {
    const S = this.app.S, ribbon = document.querySelector('#replay-bar .replay-ribbon'), hours = $('#replay-hours');
    if (!ribbon) return;
    const span = this.t1 - this.t0, pct = (t) => `${((t - this.t0) / span) * 100}%`;
    ribbon.replaceChildren(...ribbonSegments(S).map((s) => el('span', {
      class: `replay-seg ${s.on ? 'on' : 'off'}`, title: s.st,
      style: `left:${pct(s.from)};width:${((s.to - s.from) / span) * 100}%;background:${s.color}` })));
    const marks = hourMarks(this.t0, this.t1, this.app.clock()).map((m) => el('span',
      m.pos === 'first' || m.pos === 'last' ? { class: m.pos } : { style: `left:${pct(m.t)}` }, m.label));
    hours.replaceChildren(...marks);
    // 0.114: a click on a sighting or event moves the playhead to it
    const items = timelineItems(this.app);
    for (const [cls, tab] of [['above', 'sightings'], ['below', 'events']]) {
      const box = document.querySelector(`#replay-bar .replay-marks.${cls}`);
      if (!box) continue;
      box.replaceChildren(...items.filter((m) => m.tab === tab && m.t >= this.t0 && m.t <= this.t1).map((m) => el('span', {
        class: `replay-mark ${tab}`, 'data-id': m.id, title: m.title, style: `left:${pct(m.t)}`, html: m.html,
        onpointerdown: (e) => { e.stopPropagation(); this.pause(); this.seek(m.t); } })));
    }
  }

  paint() {
    if (!this.on) return;
    const p = timeParts(new Date(this.at).toISOString(), this.app.clock());
    const time = $('#replay-time');
    if (time) time.textContent = p ? `${p.date} ${p.time} ${p.abbr}` : '';
    const play = $('#replay-play');
    if (play) { play.textContent = this.playing ? '❚❚' : '▶'; play.setAttribute('aria-label', this.playing ? 'Pause' : 'Play'); }
    for (const b of document.querySelectorAll('#replay-bar .replay-speeds button')) b.classList.toggle('active', +b.dataset.speed === this.speed);
    const head = document.querySelector('#replay-bar .replay-head');
    if (head) head.style.left = `${((this.at - this.t0) / (this.t1 - this.t0)) * 100}%`;
    const tr = $('#replay-track');
    if (tr) { tr.setAttribute('aria-valuetext', time?.textContent || ''); }
  }

  // drag the playhead (or click anywhere along the bar)
  drag(e) {
    const tr = e.currentTarget, box = tr.getBoundingClientRect();
    const to = (x) => this.seek(this.t0 + Math.min(1, Math.max(0, (x - box.left) / box.width)) * (this.t1 - this.t0));
    const was = this.playing;
    this.pause();
    to(e.clientX);
    tr.setPointerCapture?.(e.pointerId);
    const move = (ev) => to(ev.clientX);
    const up = () => { tr.removeEventListener('pointermove', move); tr.removeEventListener('pointerup', up); if (was) this.play(); };
    tr.addEventListener('pointermove', move);
    tr.addEventListener('pointerup', up);
  }

  key(e) {
    const stepMs = e.shiftKey ? 600e3 : 60e3;          // a minute (ten with Shift)
    if (e.key === 'ArrowLeft') { e.preventDefault(); this.pause(); this.seek(this.at - stepMs); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); this.pause(); this.seek(this.at + stepMs); }
    else if (e.key === 'Home') { e.preventDefault(); this.pause(); this.seek(this.t0); }
    else if (e.key === 'End') { e.preventDefault(); this.pause(); this.seek(this.t1); }
    else if (e.key === ' ') { e.preventDefault(); this.playing ? this.pause() : this.play(); }
  }
}

const $ = (s) => document.querySelector(s);

// 0.114: the Effort states along the trackline: [{st, on, color, from, to}] (Replay's ribbon, the HTML summary's)
export function ribbonSegments(S) {
  const pts = S.track || [], states = trackStates(pts, S.tables.effort?.rows);
  const segs = [];
  pts.forEach((p, i) => {
    const t = Date.parse(p.DateTime);
    if (!Number.isFinite(t)) return;
    const st = states[i], last = segs.at(-1);
    if (last && last.st === st) last.to = t;
    else { if (last) last.to = t; segs.push({ st, on: isOn(st), color: effortColor(st), from: t, to: t }); }
  });
  return segs.filter((x) => x.to > x.from);
}

// times along the bar: the start and the end, and round times between (about eight at most): [{t, label, pos}]
export function hourMarks(t0, t1, clock) {
  const span = t1 - t0;
  const hhmm = (t, secs) => { const p = timeParts(new Date(t).toISOString(), clock); return p ? p.time.slice(0, secs ? 8 : 5) : ''; };
  const stepMs = [60e3, 300e3, 600e3, 1800e3, 3600e3, 7200e3, 14400e3].find((x) => span / x <= 8) || 14400e3;
  const short = span < 600e3;
  const out = [{ t: t0, label: hhmm(t0, short), pos: 'first' }, { t: t1, label: hhmm(t1, short), pos: 'last' }];
  for (let t = Math.ceil(t0 / stepMs) * stepMs; t <= t1; t += stepMs) {
    const f = (t - t0) / span;
    if (f > 0.07 && f < 0.93) out.push({ t, label: hhmm(t), pos: '' });
  }
  return out;
}

// 0.114: the sightings and events along a survey's timeline (Replay, and the HTML summary's): the ones the map
// shows (Map ticked, with a position), at their time, in their map color, numbered as in their table
export function timelineItems(app) {
  const S = app.S, map = app.map, out = [], rs = new Resights(S.tables.sightings?.rows);
  for (const tab of ['sightings', 'events']) {
    for (const r of S.tables[tab]?.rows || []) {
      const t = Date.parse(r.DateTime);
      if (r.Map === '0' || !Number.isFinite(t) || !map.rowPos(tab, r)) continue;
      let num = tab === 'sightings' ? r.SightNo : r.EventNo;
      const pre = tab === 'events' ? S.schema.tabs[r.SrcTab]?.prefix : '';
      if (pre && String(num).startsWith(pre)) num = String(num).slice(pre.length);
      // 0.124: in the map's shape (a resight hollow, as on the map, when Settings → General → Resights says so)
      const look = map.markerLook(tab, r, rs) || { shape: S.config.display[`${tab}_marker_shape`] || 'Diamond', fill: 'filled' };
      const color = map.markerColor(tab, r);
      out.push({ tab, t, num: String(num ?? ''), color, title: map.title(tab, r) || '', id: r.RowID, html: markHtml(look.shape, color, look.fill, String(num ?? '')) });
    }
  }
  return out;
}
// 0.124: a timeline mark: the map's shape in its color, the number over it
export function markHtml(shape, color, fill, num) {
  return `${shapeSvg(shape, color, 7, '#000', fill === 'hollow' ? 'hollow' : 'filled')}<b class="${fill === 'hollow' ? 'dark' : ''}">${esc(num)}</b>`;
}
const $bar = () => document.getElementById('replay-bar');

// The vessel at time t from the recorded trackline: between the points either side (its course from them),
// or null before the first point
export function vesselAt(track, t) {
  if (!track?.length) return null;
  let lo = 0, hi = track.length - 1;
  if (!(Date.parse(track[0].DateTime) <= t)) return null;
  while (lo < hi) {                                   // the last point at or before t
    const mid = (lo + hi + 1) >> 1;
    if (Date.parse(track[mid].DateTime) <= t) lo = mid; else hi = mid - 1;
  }
  const a = track[lo], b = track[lo + 1];
  const pa = [+a.PlatformLat, +a.PlatformLon];
  if (!b) return { ll: pa, cog: +a.COG || 0, sog: +a.SOG || 0, i: lo };
  const ta = Date.parse(a.DateTime), tb = Date.parse(b.DateTime), pb = [+b.PlatformLat, +b.PlatformLon];
  const f = tb > ta && tb - ta <= 120e3 ? Math.min(1, (t - ta) / (tb - ta)) : 0;   // no gliding across a gap in the track
  return { ll: [pa[0] + (pb[0] - pa[0]) * f, pa[1] + (pb[1] - pa[1]) * f], cog: +a.COG || 0, sog: +a.SOG || 0, i: lo };
}
