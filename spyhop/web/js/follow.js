// 0.115: Entry → Follow: big buttons that add a row to the Follow table (Template → Tables, the Follow preset) at the
// moment of the press, for the sighting (and the animal, by Field ID) being followed; live time up / time down;
// Position… saves where it is as a resight in Sightings. Laptop, and phones or tablets with Events access.
import { $, el, api, toast, modal, viewerAllows, timeParts } from './util.js';

// how a "surfacing" worked-out column reads the events (as tables.follow_kind on the laptop)
export function followKind(event) {
  const e = String(event || '').trim().toLowerCase();
  if (!e) return '';
  if (e.includes('first') && e.includes('blow')) return 'first';
  if (e.includes('blow')) return 'blow';
  if (e.includes('dive') || e.includes('sound')) return 'dive';
  if (['end', 'stop', 'stopped', 'lost'].includes(e) || /^(end |stop|lost)/.test(e)) return 'end';
  return '';
}

// The follow table of the template: a custom table with a "surfacing" worked-out column, and what it reads
export function followSpec(S) {
  for (const k of Object.keys(S.schema.tabs).filter((x) => S.schema.tabs[x].custom)) {
    const tabs = S.schema.tabs[k];
    const c = tabs?.columns?.find((x) => x.derive?.surfacing);
    if (!c) continue;
    const [, ev, ...grp] = c.derive.surfacing;
    const sig = tabs.columns.find((x) => x.type === 'link' && (x.target || 'sightings') === 'sightings')?.key || 'SigNo';
    const fid = grp.find((g) => g !== sig) || '';
    return { tab: k, ev, sig, fid, title: tabs.title || k };
  }
  return null;
}

const fmt = (sec) => {
  sec = Math.max(0, Math.round(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
};
const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);

// A follow's story, from its rows (one sighting and Field ID): surfacings and dives, the state now
export function followStory(rows, ev) {
  const rs = rows.map((r) => ({ r, t: Date.parse(r.DateTime) })).filter((x) => Number.isFinite(x.t)).sort((a, b) => a.t - b.t);
  const out = { state: null, since: null, blows: 0, surfacings: [], dives: [], intervals: [], first: rs[0]?.t ?? null, last: rs.at(-1)?.t ?? null, ended: false };
  let lastBlow = null;
  for (const { r, t } of rs) {
    const k = followKind(r[ev]);
    if (k === 'first' || (k === 'blow' && out.state !== 'up')) {
      if (out.state === 'down' && out.since != null) out.dives.push((t - out.since) / 1000);
      Object.assign(out, { state: 'up', since: t, blows: 1, ended: false });
      lastBlow = t;
    } else if (k === 'blow') {
      out.blows++;
      if (lastBlow != null) out.intervals.push((t - lastBlow) / 1000);
      lastBlow = t;
    } else if (k === 'dive') {
      if (out.state === 'up' && out.since != null) out.surfacings.push({ up: (t - out.since) / 1000, blows: out.blows, fluke: /fluke/i.test(r[ev] || '') });
      Object.assign(out, { state: 'down', since: t, blows: 0, ended: false });
      lastBlow = null;
    } else if (k === 'end') {
      Object.assign(out, { state: null, since: null, blows: 0, ended: true });
      lastBlow = null;
    }
  }
  return out;
}

// Each followed sighting / animal: [{sig, fid, rows, story}] (Tools → Summary, and the chips here)
export function followGroups(S, spec) {
  const by = new Map();
  for (const r of S.tables[spec.tab]?.rows || []) {
    const sig = String(r[spec.sig] || '').trim(), fid = spec.fid ? String(r[spec.fid] || '').trim() : '';
    if (!sig) continue;
    const k = `${sig}\u0000${fid}`;
    if (!by.has(k)) by.set(k, { sig, fid, rows: [] });
    by.get(k).rows.push(r);
  }
  return [...by.values()].map((g) => ({ ...g, story: followStory(g.rows, spec.ev) }));
}

export class FollowEntry {
  constructor(app) {
    this.app = app;
    this.cur = null;          // {sig, fid}
    this.tick = null;
  }

  spec() { return followSpec(this.app.S); }
  // a phone or tablet may use it only with access to the follow table (Events or Full); Position… needs Sightings
  canWrite(spec) { return !this.app.S.viewer || viewerAllows('POST', `/api/tab/${spec.tab}/add`); }
  canPosition() { return !this.app.S.viewer || viewerAllows('POST', '/api/sightings/resight'); }

  sightingLabel(sig) {
    const r = (this.app.S.tables.sightings?.rows || []).find((x) => String(x.SightNo) === String(sig) && !x.ResightOf);
    if (!r) return `SigNo ${sig}`;
    return `SigNo ${sig}${r.Species ? ` · ${r.Species}` : ''}${r.Count && r.Count !== '1' ? ` ×${r.Count}` : ''}`;
  }

  // the follow to show: the one chosen; else the selected sighting; else the latest follow still going; else the latest sighting
  pickCurrent(spec, groups) {
    if (this.cur) return;
    const S = this.app.S, sel = this.app.grids.sightings?.sel?.id;
    const rows = S.tables.sightings?.rows || [];
    let r = sel ? rows.find((x) => x.RowID === sel) : null;
    if (r?.ResightOf) r = rows.find((x) => String(x.SightNo) === String(r.ResightOf)) || r;
    const going = groups.filter((g) => g.story.state).sort((a, b) => b.story.last - a.story.last)[0];
    const sig = r?.SightNo || going?.sig || rows.filter((x) => !x.ResightOf).at(-1)?.SightNo;
    this.cur = sig ? { sig: String(sig), fid: going && going.sig === String(sig) ? going.fid : '' } : null;
  }

  stop() { clearInterval(this.tick); this.tick = null; }
  hms(iso) { return timeParts(iso, this.app.clock())?.time?.slice(0, 8) || ''; }

  render() {
    const pane = $('#pane-entry-follow');
    if (!pane) return;
    const spec = this.spec();
    if (!spec) { pane.replaceChildren(el('p', { class: 'hint' }, 'Add the Follow table (Template → Tables → Add a table → Follow) to time surfacings, blows and dives here.')); return; }
    const groups = followGroups(this.app.S, spec);
    this.pickCurrent(spec, groups);
    const write = this.canWrite(spec);
    const S = this.app.S;
    const sightings = (S.tables.sightings?.rows || []).filter((x) => !x.ResightOf && x.SightNo);
    // the follows still going, as chips (the latest first), plus a menu of every sighting
    const going = groups.filter((g) => g.story.state).sort((a, b) => b.story.last - a.story.last).slice(0, 6);
    const isCur = (g) => this.cur && g.sig === this.cur.sig && g.fid === this.cur.fid;
    const chip = (g) => el('button', { class: `follow-chip${isCur(g) ? ' on' : ''}`, 'data-sig': g.sig, 'data-fid': g.fid,
      onclick: () => { this.cur = { sig: g.sig, fid: g.fid }; this.render(); } }, this.sightingLabel(g.sig) + (g.fid ? ` · ${g.fid}` : ''));
    const sigSel = el('select', { id: 'follow-sig', 'aria-label': 'The sighting followed', onchange: (e) => { this.cur = { sig: e.target.value, fid: '' }; this.render(); } },
      el('option', { value: '', selected: !this.cur }, sightings.length ? 'Choose a sighting…' : 'No sightings yet'),
      sightings.slice(-40).reverse().map((r) => el('option', { value: r.SightNo, selected: this.cur?.sig === String(r.SightNo) }, this.sightingLabel(r.SightNo))));
    const fids = [...new Set(groups.filter((g) => g.sig === this.cur?.sig && g.fid).map((g) => g.fid))];
    const fidBox = spec.fid ? el('input', { type: 'text', id: 'follow-fid', list: 'follow-fids', value: this.cur?.fid || '', placeholder: 'all of the sighting', style: 'width:9em',
      'aria-label': S.schema.tabs[spec.tab].columns.find((c) => c.key === spec.fid)?.label || 'Field ID',
      onchange: (e) => { if (this.cur) { this.cur.fid = e.target.value.trim(); this.render(); } } }) : null;
    const g = this.cur ? groups.find((x) => x.sig === this.cur.sig && x.fid === this.cur.fid) : null;
    const st = g?.story || followStory([], spec.ev);
    const big = el('div', { class: `follow-timer ${st.state || 'none'}`, id: 'follow-timer' });
    const last = st.surfacings.at(-1);
    const info = el('div', { class: 'follow-last' },
      el('div', { class: 'hint' }, 'Last surfacing'),
      el('div', { class: 'follow-last-big' }, last ? `${last.blows} blow${last.blows === 1 ? '' : 's'} · up ${fmt(last.up)}` : '—'),
      el('div', { class: 'hint' }, [
        st.intervals.length ? `blow interval ${fmt(mean(st.intervals))}` : '',
        st.surfacings.length ? `${st.surfacings.length} surfacing${st.surfacings.length === 1 ? '' : 's'}` : '',
      ].filter(Boolean).join(' · ') || ' '));
    const paint = () => {
      const now = Date.now();
      const sub = st.state === 'down' ? [st.dives.length ? `last dive ${fmt(st.dives.at(-1))}` : '', st.dives.length ? `mean ${fmt(mean(st.dives))} (${st.dives.length})` : ''].filter(Boolean).join(' · ')
        : st.state === 'up' ? `${st.blows} blow${st.blows === 1 ? '' : 's'} so far` : '';
      const since = st.since ? new Date(st.since).toISOString() : '';
      const at = since ? this.hms(since) : '';
      big.replaceChildren(
        el('div', { class: 'follow-timer-what' }, st.state === 'down' ? `Down since the dive at ${at}` : st.state === 'up' ? `Up since the first blow at ${at}`
          : !this.cur ? 'Choose the sighting to follow' : st.ended ? 'The follow was ended: a new event starts it again' : 'Not started: press First blow'),
        el('div', { class: 'follow-timer-big mono' }, st.since ? fmt((now - st.since) / 1000) : '–:––'),
        el('div', { class: 'follow-timer-sub' }, sub || ' '));
    };
    paint();
    this.stop();
    if (st.since) this.tick = setInterval(() => { if (!document.body.contains(big)) { this.stop(); return; } paint(); }, 1000);
    // one button per entry of the event column's list (renamed entries still work): Behavior… asks which, End stops
    const evCol = S.schema.tabs[spec.tab].columns.find((c) => c.key === spec.ev);
    const entries = (this.app.grids[spec.tab]?.listInfo(evCol?.list) || []).filter((x) => !x.hidden);
    const why = !this.cur ? 'Choose the sighting first' : !write ? 'This device can’t add rows to the Follow table' : '';
    const btns = entries.map((x) => {
      const k = followKind(x.name), behav = /behav/i.test(x.name);
      return el('button', { class: `follow-btn ${k || (behav ? 'behav' : 'other')}`, 'data-event': x.name, disabled: !!why, title: why || `Add a ${x.name} row now`,
        onclick: () => (behav ? this.behavior(spec, x.name) : this.add(spec, { [spec.ev]: x.name })) },
      el('b', {}, x.name + (behav ? '…' : '')));
    });
    const pwhy = !this.cur ? 'Choose the sighting first' : !this.canPosition() ? 'This device can’t add sightings (it needs Full access)' : '';
    btns.push(el('button', { class: 'follow-btn position', id: 'follow-position', disabled: !!pwhy, title: pwhy || 'Where it is now: a resight of the sighting in Sightings',
      onclick: () => this.position(spec) }, el('b', {}, 'Position…'), el('span', { class: 'hint' }, 'a resight')));
    const recent = (g?.rows || []).slice().sort((a, b) => Date.parse(b.DateTime) - Date.parse(a.DateTime)).slice(0, 5);
    const list = el('div', { class: 'follow-recent' },
      el('div', { class: 'follow-recent-head' }, el('b', {}, 'Latest'),
        el('button', { id: 'follow-undo', disabled: !write || !recent.length, onclick: () => this.undo(spec), title: 'Undo your last change to the Follow table' }, '↶ Undo last')),
      recent.length ? recent.map((r) => el('div', { class: 'follow-recent-row' },
        el('span', { class: 'mono hint' }, this.hms(r.DateTime)),
        el('b', { class: `k-${followKind(r[spec.ev]) || 'other'}` }, r[spec.ev] || ''),
        el('span', { class: 'hint' }, [r.Up && `up ${r.Up}`, r.Down && `down ${r.Down}`, followKind(r[spec.ev]) === 'blow' && r.SincePrev, r.Behavior].filter(Boolean).join(' · '))))
        : el('div', { class: 'follow-recent-row hint' }, 'Nothing yet for this follow.'));
    pane.replaceChildren(el('section', { class: 'follow' },
      el('div', { class: 'follow-who' }, el('span', { class: 'lbl' }, 'Following'), going.map(chip), sigSel,
        fidBox ? el('label', { class: 'inline' }, ' Field ID ', fidBox, el('datalist', { id: 'follow-fids' }, fids.map((f) => el('option', { value: f })))) : null),
      el('div', { class: 'follow-cards' }, big, info),
      el('div', { class: 'follow-btns' }, btns),
      list,
      el('p', { class: 'hint' }, `Each press adds a row to ${spec.title} at the time of the press, for the sighting${spec.fid ? ' and Field ID' : ''} above. End stops the follow; any later event starts it again.`)));
  }

  async add(spec, values) {
    if (!this.cur) return null;
    const prefill = { [spec.sig]: this.cur.sig, ...values };
    if (spec.fid) prefill[spec.fid] = this.cur.fid || '';
    try {
      const res = await api(`/api/tab/${spec.tab}/add`, { prefill });
      return res.row;
    } catch (e) { toast(e.message, 'error'); return null; }
  }

  async undo(spec) {
    try {
      const r = await api(`/api/tab/${spec.tab}/undo`, {});
      if (!r.done) toast(r.message || 'Nothing to undo', 'info', r.message ? 4000 : 1500);
    } catch (e) { toast(e.message, 'error'); }
  }

  async behavior(spec, name) {
    const S = this.app.S;
    const items = (S.config.lists.behaviors || []).filter((r) => r.shown !== 'no');
    const boxes = items.map((r) => el('label', { class: 'follow-behav' }, el('input', { type: 'checkbox', value: r.name }), ' ', r.name));
    const ok = await modal({ title: `${name}: what did it do?`, width: '32em',
      body: el('div', { class: 'follow-behavs' }, boxes.length ? boxes : el('p', { class: 'hint' }, 'The Behaviors list is empty (Template → Dropdowns).')),
      buttons: [{ label: 'Cancel', value: false }, { label: 'Add', value: true, primary: true }] });
    if (!ok) return;
    const picked = boxes.map((b) => b.querySelector('input')).filter((i) => i.checked).map((i) => i.value);
    await this.add(spec, { [spec.ev]: name, Behavior: picked.join('; ') });
  }

  // Position…: a resight of the followed sighting (Sightings), with its bearing, distance, heading and count
  async position(spec) {
    const S = this.app.S, rows = S.tables.sightings?.rows || [];
    const orig = rows.find((x) => String(x.SightNo) === String(this.cur?.sig) && !x.ResightOf);
    if (!orig) { toast('That sighting no longer exists.', 'warn'); return; }
    const latest = rows.filter((x) => String(x.ResightOf) === String(orig.SightNo)).at(-1) || orig;
    const brg = el('input', { type: 'text', id: 'fp-bearing', inputmode: 'decimal', style: 'width:6em' });
    // 0.117: for a touch screen or a small screen: a clock face (Bearing = the hour, BrgRef C) and a list of
    // distances (0–500 m in 50s), beside the boxes for typing
    const ref = el('select', { id: 'fp-brgref' }, ['R', 'T', 'M', 'C'].map((v) => el('option', { value: v, selected: v === (S.config.settings.bearing_reference || 'R') },
      { R: 'Relative', T: 'True', M: 'Magnetic', C: 'Clock (1–12)' }[v])));
    const dist = el('input', { type: 'text', id: 'fp-dist', inputmode: 'decimal', style: 'width:6em' });
    const units = S.schema.fixed_lists.distunit || ['m', 'km', 'nm'];
    const unit = el('select', { id: 'fp-unit' }, units.map((v) => el('option', { value: v, selected: v === (units.includes('m') ? 'm' : units[0]) }, v)));
    const pick = el('select', { id: 'fp-distpick', title: 'Pick a distance in metres', onchange: () => {
      if (pick.value === '') return;
      dist.value = pick.value; unit.value = 'm';
    } }, el('option', { value: '' }, 'Pick (m)…'), Array.from({ length: 11 }, (_, i) => el('option', { value: String(i * 50) }, `${i * 50} m`)));
    dist.addEventListener('input', () => { pick.value = ''; });
    unit.addEventListener('change', () => { if (unit.value !== 'm') pick.value = ''; });
    const clockBtns = Array.from({ length: 12 }, (_, i) => {
      const h = i + 1, a = h / 12 * 2 * Math.PI;
      return el('button', { type: 'button', class: 'follow-clock-btn', 'data-clock': String(h), title: `${h} o’clock`,
        style: { left: `calc(50% + ${(Math.sin(a) * 4.6).toFixed(2)}em)`, top: `calc(50% - ${(Math.cos(a) * 4.6).toFixed(2)}em)` },
        onclick: (e) => {
          brg.value = String(h); ref.value = 'C';
          clockBtns.forEach((b) => b.classList.toggle('on', b === e.currentTarget));
        } }, String(h));
    });
    const clock = el('div', { class: 'follow-clock', title: 'Clock bearing: 12 is the bow' }, el('span', { class: 'follow-clock-bow' }, '▲', el('br'), 'bow'), clockBtns);
    brg.addEventListener('input', () => clockBtns.forEach((b) => b.classList.remove('on')));
    ref.addEventListener('change', () => { if (ref.value !== 'C') clockBtns.forEach((b) => b.classList.remove('on')); });
    const head = el('input', { type: 'text', id: 'fp-head', inputmode: 'decimal', style: 'width:6em', placeholder: '°' });
    let headRef = '';
    const dirs = [['N', 0], ['NE', 45], ['E', 90], ['SE', 135], ['S', 180], ['SW', 225], ['W', 270], ['NW', 315]];
    const dirBtns = dirs.map(([l, d]) => el('button', { type: 'button', class: 'follow-dir', 'data-dir': l, onclick: (e) => {
      head.value = String(d); headRef = 'T';
      e.target.parentElement.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b === e.target));
    } }, l));
    head.addEventListener('input', () => { headRef = ''; dirBtns.forEach((b) => b.classList.remove('on')); });
    const count = el('input', { type: 'text', id: 'fp-count', inputmode: 'numeric', style: 'width:6em', value: latest.Count || '' });
    const row = (label, ...kids) => el('label', { class: 'row' }, el('span', { class: 'lbl' }, label), ...kids);
    const ok = await modal({ title: `Position of ${this.sightingLabel(orig.SightNo)}`, width: '34em',
      body: el('div', { class: 'follow-pos' },
        el('p', { class: 'hint' }, 'Saved as a resight of the sighting in Sightings, at this time and the vessel’s position, so it’s on the map, combined and exported like any resight. It doesn’t add a Follow row.'),
        el('div', { class: 'row' }, el('span', { class: 'lbl' }, 'Bearing'), el('div', {}, el('span', { class: 'inline' }, brg, ref), clock)),
        row('Distance', el('span', { class: 'inline' }, dist, unit, pick)),
        el('div', { class: 'row' }, el('span', { class: 'lbl' }, 'Animal heading'), el('div', {}, el('div', { class: 'follow-dirs' }, dirBtns), el('span', { class: 'inline' }, head, el('span', { class: 'hint' }, ' ° (the compass buttons: true)')))),
        row('Count', count)),
      buttons: [{ label: 'Cancel', value: false }, { label: 'Save resight', value: true, primary: true }] });
    if (!ok) return;
    try {
      const res = await api('/api/sightings/resight', { id: latest.RowID });
      const upd = {};
      if (brg.value.trim()) { upd.Bearing = brg.value.trim(); upd.BrgRef = ref.value; }
      if (dist.value.trim()) { upd.Distance = dist.value.trim(); upd.DistUnit = unit.value; }
      if (head.value.trim()) { upd.AnHead = head.value.trim(); if (headRef) upd.AnHeadRef = headRef; }
      if (count.value.trim()) upd.Count = count.value.trim();
      if (Object.keys(upd).length) await api('/api/tab/sightings/edit', { id: res.row.RowID, updates: upd });
      toast(`Resight saved (SigNo ${res.row.SightNo})`, 'info', 2500);
    } catch (e) { toast(e.message, 'error'); }
  }
}
