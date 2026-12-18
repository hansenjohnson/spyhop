// Build a self-contained HTML summary: the Summary tab's contents plus an interactive
// Leaflet map (offline coastline by default). Everything is inlined, so the file opens
// anywhere, without internet and without Spyhop.
//
// { pdf: true } builds the page that is printed to PDF instead: a fixed-size map fitted to
// the survey, on Esri Ocean when its tiles load (else the offline coastline), with no point
// labels or map buttons, and a legend of the point symbols under the map.
/* global topojson */
import { esc, timeParts, trackStates, trackBreaks, dashFor, isOn, effortColor, clockOffsetMin } from './util.js';
import { ribbonSegments, hourMarks, timelineItems } from './replay.js';
import { shapeSvg } from './map.js';
import { Resights } from './resights.js';

const ONLINE = {
  'Esri Ocean (online)': ['https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}',
    'Esri, GEBCO, NOAA, Garmin, HERE', 13],
};

// Sutherland–Hodgman clip of one ring ([[lon,lat],…]) to a lon/lat box.
function clipRing(ring, [w, s, e, n]) {
  const edges = [
    [(p) => p[0] >= w, (a, b) => [w, a[1] + (b[1] - a[1]) * (w - a[0]) / (b[0] - a[0])]],
    [(p) => p[0] <= e, (a, b) => [e, a[1] + (b[1] - a[1]) * (e - a[0]) / (b[0] - a[0])]],
    [(p) => p[1] >= s, (a, b) => [a[0] + (b[0] - a[0]) * (s - a[1]) / (b[1] - a[1]), s]],
    [(p) => p[1] <= n, (a, b) => [a[0] + (b[0] - a[0]) * (n - a[1]) / (b[1] - a[1]), n]],
  ];
  let out = ring;
  for (const [inside, cross] of edges) {
    const input = out;
    out = [];
    if (!input.length) break;
    let prev = input[input.length - 1];
    for (const cur of input) {
      if (inside(cur)) {
        if (!inside(prev)) out.push(cross(prev, cur));
        out.push(cur);
      } else if (inside(prev)) out.push(cross(prev, cur));
      prev = cur;
    }
  }
  const r = out.map((p) => [+p[0].toFixed(4), +p[1].toFixed(4)]);
  if (r.length >= 3) r.push(r[0]);
  return r.length >= 4 ? r : null;
}

function clipLand(gj, box) {
  const polys = [];
  for (const f of gj.features) {
    const g = f.geometry;
    const list = g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : [];
    for (const poly of list) {
      const rings = poly.map((ring) => clipRing(ring, box)).filter(Boolean);
      if (rings.length) polys.push(rings);
    }
  }
  return { type: 'Feature', properties: {}, geometry: { type: 'MultiPolygon', coordinates: polys } };
}

const noScriptClose = (txt) => txt.replace(/<\/script/gi, '<\\/script');

export async function buildSummaryHtml(app, { pdf = false } = {}) {
  const S = app.S, sv = S.survey, disp = S.config.display;
  const [leafletCss, leafletJs, appCss, topo] = await Promise.all([
    fetch('/static/vendor/leaflet/leaflet.css').then((r) => r.text()),
    fetch('/static/vendor/leaflet/leaflet.js').then((r) => r.text()),
    fetch('/static/css/app.css').then((r) => r.text()),
    fetch('/static/vendor/land-10m.json').then((r) => r.json()),
  ]);

  // ---- map data
  const popup = (tab, r) => {        // the same essentials as the app's popups (no live distance here)
    const rows = app.map.popupFields(tab, r).filter(([, v]) => v).map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join('');
    return `<b>${esc(app.map.popupHeading(tab, r))}</b><table class="pop">${rows}</table>`;
  };
  const rs = new Resights(S.tables.sightings?.rows);
  const items = (tab) => (S.tables[tab]?.rows || []).filter((r) => r.Map !== '0').map((r) => {
    const pos = app.map.rowPos(tab, r);
    if (!pos) return null;
    const color = app.map.markerColor(tab, r);
    const look = app.map.markerLook(tab, r, rs);       // resights: Settings → General → Resights
    if (!look) return null;
    const re = tab === 'sightings' && rs.isResight(r);
    return { t: Date.parse(r.DateTime), lat: pos[0], lon: pos[1], svg: shapeSvg(look.shape, color, look.r, '#000', look.fill), size: look.r * 2 + 4, color,
      kind: tab === 'sightings' ? `${r.Species || ''}${re ? ' (resight)' : ''}` : (r.EventType || ''),
      label: look.label ? app.map.label(tab, r) : '', popup: popup(tab, r), old: false,
      ves: tab === 'sightings' && r.PlatformLat && r.SigLat && (r.PlatformLat !== r.SigLat || r.PlatformLon !== r.SigLon) ? [+r.PlatformLat, +r.PlatformLon] : null };
  }).filter(Boolean);
  const data = {
    // [lat, lon, on effort?, break before this point?, color]; ERROR stretches are left out
    track: (() => {
      const st = trackStates(S.track, S.tables.effort.rows), tb = trackBreaks(S.track, S.tables.effort.rows), out = [];
      // 0.124: the Effort row in force at each point (its EffNo, for the track's popups): rows in time order, walked once
      const eff = (S.tables.effort.rows || []).map((r) => [Date.parse(r.DateTime), r.EffNo || '']).filter((x) => Number.isFinite(x[0])).sort((a, b) => a[0] - b[0]);
      let prev = null, prevSt = null, k = -1;
      S.track.forEach((p, i) => {
        if (isNaN(+p.PlatformLat)) return;
        if (st[i] === 'ERROR') { prev = p; prevSt = 'ERROR'; return; }
        const t = Date.parse(p.DateTime);
        while (k + 1 < eff.length && eff[k + 1][0] <= t) k++;
        const brk = !prev || prevSt === 'ERROR' || tb[i];      // 0.46: the same breaks as the map
        // 0.114: + time; 0.124: + the effort state and the Effort row's EffNo
        out.push([+p.PlatformLat, +p.PlatformLon, isOn(st[i]) ? 1 : 0, brk ? 1 : 0, effortColor(st[i]), t, st[i] || '', k >= 0 ? eff[k][1] : '']);
        prev = p; prevSt = st[i];
      });
      return out;
    })(),
    sightings: items('sightings'), events: items('events'),          // marks belong to no survey: left out
    // each sighting through its resights, oldest to newest: [color, [[lat, lon]…]]
    // 0.47: the ERROR stretches as lines in ERROR's color, when Map display → Trackline shows them
    errorLines: disp.show_track_errors !== '1' ? [] : (() => {
      const st = trackStates(S.track, S.tables.effort.rows), tb = trackBreaks(S.track, S.tables.effort.rows), out = [];
      let cur = null;
      S.track.forEach((p, i) => {
        if (i && !isNaN(+p.PlatformLat) && (tb[i] || st[i] === 'ERROR')) {
          if (!cur) { cur = [[+S.track[i - 1].PlatformLat, +S.track[i - 1].PlatformLon]]; out.push(cur); }
          cur.push([+p.PlatformLat, +p.PlatformLon]);
          if (st[i] !== 'ERROR') cur = null;
        } else cur = null;
      });
      return out.filter((l) => l.length > 1);
    })(),
    errorColor: effortColor('ERROR'),
    // 0.124: [lat, lon, time] each, so the replay draws them as it goes
    resightLines: disp.resight_lines === '0' ? [] : rs.groups().map((g) => [app.map.markerColor('sightings', g[0]),
      g.filter((r) => r.Map !== '0').sort((a, b) => new Date(a.DateTime) - new Date(b.DateTime))
        .map((r) => { const p = app.map.rowPos('sightings', r); return p && [p[0], p[1], Date.parse(r.DateTime)]; }).filter(Boolean)])
      .filter(([, pts]) => pts.length > 1),
    style: { width: +disp.track_width || 3,
      offWidth: +disp.track_off_width || 1.5,
      onDash: dashFor(disp.track_on_style || 'solid', +disp.track_width || 3), offDash: dashFor(disp.track_off_style || 'solid', +disp.track_off_width || 1.5),
      showOn: disp.show_track_on !== '0', showOff: disp.show_track_off !== '0', lines: disp.sighting_lines !== '0',
      lineW: +disp.sighting_lines_width || 1.5, lineDash: dashFor(disp.sighting_lines_style || 'dashed', +disp.sighting_lines_width || 1.5),
      reW: +disp.resight_lines_width || 2.5, reDash: dashFor(disp.resight_lines_style || 'dotted', +disp.resight_lines_width || 2.5),
      labelSize: +disp.label_size || 12 },
    online: ONLINE,
    pdf,
    // 0.124: the survey clock for the track's popups (its offset and abbreviation at the survey's start)
    tz: (() => { const t = S.track[0]?.DateTime || S.tables.effort.rows[0]?.DateTime, c = app.clock();
      return t ? { off: clockOffsetMin(new Date(t), c), abbr: timeParts(t, c)?.abbr || '' } : { off: 0, abbr: 'UTC' }; })(),
  };
  // 0.114: the replay timeline under the map (not in the PDF): the Effort ribbon, the sightings above it and the
  // events below, the hours; the page's clock is the survey clock's offset at the start (its abbreviation too)
  if (!pdf) {
    const ts = [...data.track.map((p) => p[5]), ...data.sightings.map((m) => m.t), ...data.events.map((m) => m.t)].filter(Number.isFinite);
    if (ts.length > 1) {
      let t0 = Infinity, t1 = -Infinity;
      for (const t of ts) { if (t < t0) t0 = t; if (t > t1) t1 = t; }
      if (t1 > t0) {
        const clock = app.clock(), at0 = timeParts(new Date(t0).toISOString(), clock);
        data.replay = { t0, t1, off: clockOffsetMin(new Date(t0), clock), abbr: at0?.abbr || '',
          segs: ribbonSegments(S).map((x) => [x.from, x.to, x.color, x.on ? 1 : 0, x.st]),
          hours: hourMarks(t0, t1, clock).map((m) => [m.t, m.label, m.pos]),
          marks: timelineItems(app).map((m) => [m.tab === 'sightings' ? 1 : 0, m.t, m.num, m.color, m.title, m.html]) };     // 0.124: + its shape
      }
    }
  }
  // the PDF's legend: one entry per point symbol, named by its species / event type when the
  // symbol stands for just one (colors by species), else "Sightings" / "Events"
  const legend = [];
  for (const [tab, title] of [['sightings', 'Sightings'], ['events', 'Events']]) {
    const by = new Map();
    for (const m of data[tab]) {
      const g = by.get(m.svg) || { svg: m.svg, kinds: new Set(), n: 0 };
      g.kinds.add(m.kind || `(no ${tab === 'sightings' ? 'species' : 'type'})`); g.n += 1; by.set(m.svg, g);
    }
    const groups = [...by.values()].map((g) => ({ svg: g.svg, n: g.n,
      label: g.kinds.size === 1 ? [...g.kinds][0] : (by.size === 1 ? title : [...g.kinds].sort().join(', ')) }))
      .sort((a, b) => a.label.localeCompare(b.label));
    if (groups.length) legend.push({ title, groups });
  }
  // survey extent (with a generous margin) for the coastline clip and the initial view
  const pts = [...data.track.map((p) => [p[0], p[1]]), ...data.sightings.map((x) => [x.lat, x.lon]),
    ...data.events.map((x) => [x.lat, x.lon])];
  if (!pts.length && S.vessel?.lat != null) pts.push([S.vessel.lat, S.vessel.lon]);
  let box = [-180, -85, 180, 85];
  if (pts.length) {
    const lats = pts.map((p) => p[0]), lons = pts.map((p) => p[1]);
    const s = Math.min(...lats), n = Math.max(...lats), w = Math.min(...lons), e = Math.max(...lons);
    const pad = Math.max(1.5, (n - s) * 1.5, (e - w) * 1.5);
    box = [w - pad, Math.max(-85, s - pad), e + pad, Math.min(85, n + pad)];
    data.bounds = [[s, w], [n, e]];
  }
  data.land = clipLand(topojson.feature(topo, topo.objects.land), box);

  // ---- summary content (as shown in the app, without its buttons)
  const pane = document.querySelector('#report-summary').cloneNode(true);
  pane.querySelectorAll('.no-print, button').forEach((n) => n.remove());
  pane.querySelectorAll('.print-only').forEach((n) => n.remove());
  pane.querySelectorAll('.card.live').forEach((n) => n.classList.remove('live'));
  pane.querySelectorAll('.card-l').forEach((n) => { n.textContent = n.textContent.replace(/^● /, ''); });
  pane.querySelectorAll('p.hint').forEach((n) => {
    n.textContent = n.textContent.replace(/On effort now — counters marked ● are running\. /, '');
  });
  const gen = timeParts(new Date(), app.clock());
  // the map goes at the top, right under the survey title; the rest keeps the Summary tab's order
  const head = pane.querySelector('.summary-head');
  const mapDiv = document.createElement('div');
  mapDiv.id = 'map';
  if (head) head.after(mapDiv); else pane.prepend(mapDiv);
  if (pdf) mapDiv.insertAdjacentHTML('afterend', '<div id="legend-slot"></div>');
  else if (data.replay) mapDiv.insertAdjacentHTML('afterend', '<div id="sum-replay" class="no-print"></div>');     // 0.114

  const script = `
(function () {
  var D = ${JSON.stringify(data)};
  var map = L.map('map', { zoomSnap: D.pdf ? 0.25 : 0.5, worldCopyJump: true, zoomControl: !D.pdf });
  map.attributionControl.setPrefix('Spyhop · <a href="https://leafletjs.com">Leaflet</a>');
  var coast = L.geoJSON(D.land, { interactive: false, style: { color: '#6b5b3e', weight: 1, fillColor: '#e8dcb5', fillOpacity: 1 } });
  var bases = { 'Coastline (offline)': L.layerGroup([coast]) };
  Object.keys(D.online).forEach(function (k) {
    var o = D.online[k];
    bases[k] = L.tileLayer(o[0], { attribution: o[1], maxNativeZoom: o[2], maxZoom: 19 });
  });
  // 0.124: Esri Ocean to start with (the coastline when its tiles can't be reached: offline)
  if (!D.pdf) {
    var esri = bases['Esri Ocean (online)'], esriOk = false;
    esri.on('tileload', function () { esriOk = true; });
    esri.on('tileerror', function () { if (!esriOk && map.hasLayer(esri)) { map.removeLayer(esri); bases['Coastline (offline)'].addTo(map); } });
    esri.addTo(map);
  }
  var track = L.layerGroup(), lines = L.layerGroup();
  // the trackline up to a time (0.114: the replay timeline; Infinity: all of it), each line drawn once
  function drawTrack(upTo) {
    track.clearLayers();
    var seg = null, todo = [];
    for (var i = 0; i < D.track.length; i++) {
      var p = D.track[i];
      if (p[5] > upTo) break;
      var on = p[2] === 1;
      if (p[3] === 1) seg = null;
      if (!seg || seg.on !== on || seg.color !== p[4] || seg.st !== p[6] || seg.eff !== p[7]) {
        var show = on ? D.style.showOn : D.style.showOff;
        seg = { on: on, color: p[4], st: p[6], eff: p[7], t0: p[5], pts: seg ? [seg.pts[seg.pts.length - 1]] : [], show: show };
        todo.push(seg);
      }
      seg.pts.push([p[0], p[1]]);
      seg.t1 = p[5];
    }
    todo.forEach(function (s) {
      if (!s.show) return;
      var ln = L.polyline(s.pts, { color: s.color, weight: s.on ? D.style.width : D.style.offWidth, dashArray: s.on ? D.style.onDash : D.style.offDash, interactive: !D.pdf }).addTo(track);
      // 0.124: click a stretch of the track for its effort
      if (!D.pdf) ln.bindPopup('<b>Effort: ' + escH(s.st || (s.on ? 'on' : 'off')) + '</b><table class="pop"><tr><th>From</th><td>' + clockT(s.t0) + '</td></tr><tr><th>To</th><td>' + clockT(s.t1)
        + '</td></tr><tr><th>Duration</th><td>' + dur(s.t1 - s.t0) + '</td></tr><tr><th>Effort row</th><td>' + (s.eff ? 'EffNo ' + escH(s.eff) : '—') + '</td></tr></table>');
    });
    if (upTo === Infinity) (D.errorLines || []).forEach(function (l) { L.polyline(l, { color: D.errorColor, weight: D.style.width, opacity: 0.9 }).addTo(track); });
  }
  function escH(x) { return String(x).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function clockT(t) { var d = new Date(t + D.tz.off * 60000).toISOString(); return d.slice(0, 10) + ' ' + d.slice(11, 19) + (D.tz.abbr ? ' ' + D.tz.abbr : ''); }
  function dur(ms) { var m = Math.round(ms / 60000); return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min'; }
  drawTrack(Infinity);
  var placed = [];                // [marker, its line or null, time, group]: shown up to the replay's playhead
  function markers(list) {
    var g = L.layerGroup();
    list.forEach(function (m) {
      var label = D.pdf || !m.label ? '' : '<span class="mlabel" style="font-size:' + D.style.labelSize + 'px;left:' + m.size + 'px">' + m.label.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }) + '</span>';
      var icon = L.divIcon({ className: 'data-marker', iconSize: [m.size, m.size], iconAnchor: [m.size / 2, m.size / 2], html: m.svg + label });
      var mk = L.marker([m.lat, m.lon], { icon: icon, riseOnHover: true, interactive: !D.pdf });
      if (!D.pdf) mk.bindPopup(m.popup, { maxWidth: 360 });
      mk.addTo(g);
      var ln = m.ves && D.style.lines ? L.polyline([m.ves, [m.lat, m.lon]], { color: m.color, weight: D.style.lineW, dashArray: D.style.lineDash, interactive: false }).addTo(lines) : null;
      placed.push([mk, ln, m.t, g]);
    });
    return g;
  }
  var reLines = L.layerGroup().addTo(lines);
  // 0.124: each sighting's line through its resights, as far as the replay's playhead (Infinity: all of it)
  function drawResights(upTo) {
    reLines.clearLayers();
    (D.resightLines || []).forEach(function (l) {
      var pts = l[1].filter(function (p) { return !(p[2] > upTo); }).map(function (p) { return [p[0], p[1]]; });
      if (pts.length > 1) L.polyline(pts, { color: l[0], weight: D.style.reW, dashArray: D.style.reDash, lineCap: 'round', interactive: false }).addTo(reLines);
    });
  }
  drawResights(Infinity);
  // 0.73: the lines to and through the sightings go with Sightings (as in Spyhop's map), not a layer of their own
  var overlays = { 'Track': track, 'Sightings': L.layerGroup([markers(D.sightings), lines]), 'Events': markers(D.events) };
  // 0.124: Events off to start with on the page (in the layers menu); the PDF shows them
  Object.keys(overlays).forEach(function (k) { if (D.pdf || k !== 'Events') overlays[k].addTo(map); });
  L.control.scale({ imperial: false }).addTo(map);
  if (D.pdf) {
    // fitted to the survey itself; Esri Ocean if its tiles load (needs internet), else the coastline
    var fit = function (maxZoom) {
      if (D.bounds) map.fitBounds(D.bounds, { maxZoom: maxZoom, padding: [24, 24] });
      else map.setView([41.8, -70], 6);
    };
    var o = D.online['Esri Ocean (online)'], done = false;
    var useCoast = function () {
      if (done) return; done = true;
      coast.addTo(map); fit(14);
      document.getElementById('basemap-note').textContent = 'Basemap: offline coastline (Natural Earth 1:10m, approximate). Esri Ocean wasn’t reachable.';
      document.documentElement.setAttribute('data-basemap', 'coastline');
    };
    var probe = new Image();
    probe.onload = function () {
      if (done) return; done = true;
      L.tileLayer(o[0], { attribution: o[1], maxNativeZoom: o[2], maxZoom: o[2] }).addTo(map); fit(o[2]);
      document.getElementById('basemap-note').textContent = 'Basemap: Esri Ocean (' + o[1] + ').';
      document.documentElement.setAttribute('data-basemap', 'esri');
    };
    probe.onerror = useCoast;
    setTimeout(useCoast, 4000);
    probe.src = o[0].replace('{z}', '0').replace('{y}', '0').replace('{x}', '0');
  } else {
    L.control.layers(bases, overlays, { collapsed: true }).addTo(map);
    if (D.bounds) map.fitBounds(L.latLngBounds(D.bounds).pad(0.6), { maxZoom: 11, paddingTopLeft: [50, 50], paddingBottomRight: [60, 40] });
    else map.setView([41.8, -70], 6);
  }
  if (D.replay) replayBar();

  // 0.114: the replay timeline: drag the playhead (or play) and the map shows what was recorded up to then, with
  // the vessel; at the end (where it starts) the whole survey, as before
  function replayBar() {
    var R = D.replay, at = R.t1, playing = false, speed = 60, raf = 0, vessel = null;
    var box = document.getElementById('sum-replay');
    var pct = function (t) { return ((t - R.t0) / (R.t1 - R.t0)) * 100 + '%'; };
    var h = function (tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
    var row = h('div', 'replay-row'), play = h('button', 'primary', '▶'), time = h('span', 'mono replay-time');
    play.id = 'sum-replay-play';
    var speeds = h('div', 'replay-speeds');
    [1, 10, 60, 300].forEach(function (x) {
      var b = h('button', x === speed ? 'active' : '', x + '×');
      b.onclick = function () { speed = x; Array.prototype.forEach.call(speeds.children, function (c) { c.classList.toggle('active', c === b); }); };
      speeds.appendChild(b);
    });
    var start = h('button', '', '⏮'); start.title = 'Back to the start';
    start.onclick = function () { pause(); seek(R.t0); };
    var all = h('button', '', 'Whole survey'); all.title = 'Show the whole survey';
    all.onclick = function () { pause(); seek(R.t1); };
    row.append(start, play, speeds, time, h('span', 'tabs-spacer'), all);
    var trackEl = h('div', 'replay-track'), above = h('div', 'replay-marks above'), below = h('div', 'replay-marks below');
    var ribbon = h('div', 'replay-ribbon'), head = h('div', 'replay-head');
    R.segs.forEach(function (x) { var s = h('span', 'replay-seg ' + (x[3] ? 'on' : 'off')); s.title = x[4];
      s.style.left = pct(x[0]); s.style.width = ((x[1] - x[0]) / (R.t1 - R.t0)) * 100 + '%'; s.style.background = x[2]; ribbon.appendChild(s); });
    R.marks.forEach(function (m) {
      var s = h('span', 'replay-mark ' + (m[0] ? 'sightings' : 'events'));
      s.innerHTML = m[5]; s.title = m[4]; s.style.left = pct(m[1]);
      s.onpointerdown = function (e) { e.stopPropagation(); pause(); seek(m[1]); };
      (m[0] ? above : below).appendChild(s);
    });
    trackEl.append(above, ribbon, below, head);
    var lane = h('div', 'replay-lane'), labels = h('div', 'replay-labels');      // 0.124: "Sightings" above, "Events" below
    labels.append(h('span', '', 'Sightings'), h('span', '', 'Events'));
    lane.append(labels, trackEl);
    var hours = h('div', 'replay-hours mono');
    R.hours.forEach(function (x) { var s = h('span', x[2], x[1]); if (!x[2]) s.style.left = pct(x[0]); hours.appendChild(s); });
    box.append(row, lane, hours);
    function fmt(t) { var d = new Date(t + R.off * 60000).toISOString(); return d.slice(0, 10) + ' ' + d.slice(11, 19) + (R.abbr ? ' ' + R.abbr : ''); }
    function vesselAt(t) {
      var T = D.track, lo = 0, hi = T.length - 1;
      if (!T.length || T[0][5] > t) return null;
      while (lo < hi) { var mid = (lo + hi + 1) >> 1; if (T[mid][5] <= t) lo = mid; else hi = mid - 1; }
      var a = T[lo], b = T[lo + 1];
      if (!b || b[5] - a[5] > 120000) return [a[0], a[1]];
      var f = (t - a[5]) / (b[5] - a[5]);
      return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
    }
    var lastDraw = -1;
    function draw(full) {
      var end = at >= R.t1;
      if (full) {
        drawTrack(end ? Infinity : at);
        placed.forEach(function (x) {
          var show = end || !(x[2] > at);
          if (show && !x[3].hasLayer(x[0])) x[3].addLayer(x[0]); else if (!show && x[3].hasLayer(x[0])) x[3].removeLayer(x[0]);
          if (x[1]) { if (show && !lines.hasLayer(x[1])) lines.addLayer(x[1]); else if (!show && lines.hasLayer(x[1])) lines.removeLayer(x[1]); }
        });
        drawResights(end ? Infinity : at);
      }
      var v = end ? null : vesselAt(at);
      if (v) { if (!vessel) vessel = L.circleMarker(v, { radius: 6, color: '#fff', weight: 2, fillColor: '#d00', fillOpacity: 1, interactive: false }).addTo(map); else vessel.setLatLng(v); }
      else if (vessel) { map.removeLayer(vessel); vessel = null; }
      head.style.left = pct(at);
      time.textContent = fmt(at);
      play.textContent = playing ? '❚❚' : '▶';
    }
    function seek(t) { at = Math.min(R.t1, Math.max(R.t0, t)); draw(true); }
    function pause() { playing = false; cancelAnimationFrame(raf); draw(true); }
    play.onclick = function () {
      if (playing) { pause(); return; }
      if (at >= R.t1) at = R.t0;
      playing = true;
      var last = performance.now();
      var step = function (now) {
        if (!playing) return;
        at = Math.min(R.t1, at + (now - last) * speed); last = now;
        var full = now - lastDraw > 250 || at >= R.t1;
        if (full) lastDraw = now;
        draw(full);
        if (at >= R.t1) { playing = false; draw(true); return; }
        raf = requestAnimationFrame(step);
      };
      raf = requestAnimationFrame(step);
    };
    trackEl.onpointerdown = function (e) {
      var r = trackEl.getBoundingClientRect(), was = playing;
      var to = function (x) { seek(R.t0 + Math.min(1, Math.max(0, (x - r.left) / r.width)) * (R.t1 - R.t0)); };
      pause(); to(e.clientX);
      if (trackEl.setPointerCapture) trackEl.setPointerCapture(e.pointerId);
      var move = function (ev) { to(ev.clientX); };
      var up = function () { trackEl.removeEventListener('pointermove', move); trackEl.removeEventListener('pointerup', up); if (was) play.onclick(); };
      trackEl.addEventListener('pointermove', move); trackEl.addEventListener('pointerup', up);
    };
    draw(false);
  }
})();`;
  const legendHtml = !pdf ? '' : `<div id="map-legend">${legend.map((sec) => `<div class="lg-sec"><b>${esc(sec.title)}</b>${
    sec.groups.map((g) => `<span class="lg-item">${g.svg}<span>${esc(g.label)} (${g.n})</span></span>`).join('')}</div>`).join('')
    || '<span class="hint">No sightings or events to show.</span>'}<div id="basemap-note" class="hint"></div></div>`;

  const title = `${sv.prefix} — survey summary`;
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="Spyhop ${esc(app.S.about?.spyhop || '')}">
<title>${esc(title)}</title>
<style>${leafletCss}</style>
<style>${appCss}</style>
<style>
  html, body { height: auto; overflow: auto; background: #fff; }
  body { max-width: 1100px; margin: 0 auto; padding: 1.2em 1.5em 3em; }
  #map { position: relative; inset: auto; width: 100%; height: 520px; border: 1px solid #cfd6dd; border-radius: 6px; margin: 1em 0 1.5em; background: #b9d3e6; }
  .leaflet-control-layers { font-size: 12px; }
  /* the layers button icon (Leaflet's own is an image file, not embedded) */
  .leaflet-control-layers-toggle { background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 26 26'%3E%3Cg fill='none' stroke='%23333' stroke-width='1.6' stroke-linejoin='round'%3E%3Cpath d='M13 4 23 9 13 14 3 9Z' fill='%23fff'/%3E%3Cpath d='M3 13l10 5 10-5'/%3E%3Cpath d='M3 17l10 5 10-5'/%3E%3C/g%3E%3C/svg%3E") !important; background-size: 26px 26px; }
  .generated { color: #5d6d7e; font-size: 0.9em; }
  /* 0.114: the replay timeline under the map (app.css's replay-* look) */
  #sum-replay { margin: -1em 0 1.5em; padding: 6px 12px 4px; border: 1px solid #cfd6dd; border-radius: 6px; display: flex; flex-direction: column; gap: 4px; }
  #sum-replay .replay-row { display: flex; align-items: center; gap: 6px; }
  #sum-replay .replay-row button { min-width: 34px; height: 28px; }
  #sum-replay .replay-speeds { display: flex; margin-left: 4px; }
  #sum-replay .replay-speeds button { border-radius: 0; margin: 0; }
  #sum-replay .replay-speeds button + button { border-left-width: 0; }
  #sum-replay .replay-speeds button.active { background: var(--sel); font-weight: 700; }
  #sum-replay .replay-time { font-weight: 700; margin-left: 8px; }
  #sum-replay .tabs-spacer { flex: 1; }
  @media print { #sum-replay { display: none; } }
  @media print { #map, #map.leaflet-container { display: block !important; height: 420px; page-break-inside: avoid; } #map .leaflet-control-layers, #map .leaflet-control-zoom { display: none !important; } body { padding: 0; } }
${pdf ? `  /* the PDF: the map keeps one size on screen and on paper, so the fit to the survey holds */
  body { max-width: 700px; }
  #map, #map.leaflet-container { width: 700px !important; height: 540px !important; margin-bottom: 0.4em; }
  #map-legend { display: flex; flex-wrap: wrap; gap: 0.3em 1.6em; font-size: 12px; margin: 0 0 1.4em; page-break-inside: avoid; }
  #map-legend .lg-sec { display: flex; flex-wrap: wrap; align-items: center; gap: 0.3em 1em; }
  #map-legend .lg-item { display: inline-flex; align-items: center; gap: 0.35em; }
  #map-legend svg { width: 14px; height: 14px; flex: none; }
  #map-legend #basemap-note { flex-basis: 100%; font-size: 11px; }
  @media print { #map, #map.leaflet-container { width: 700px !important; height: 540px !important; } }` : ''}
</style>
</head>
<body>
<div id="summary">${pdf ? pane.innerHTML.replace('<div id="legend-slot"></div>', legendHtml) : pane.innerHTML}</div>
<p class="generated">Generated by Spyhop ${esc(app.S.about?.spyhop || '')} on ${esc(`${gen.date} ${gen.time} ${gen.abbr}`)}. ${pdf ? 'Not for navigation.' : 'The offline coastline is approximate (Natural Earth 1:10m) — not for navigation. Online layers need an internet connection.'}</p>
<script>${noScriptClose(leafletJs)}</script>
<script>${noScriptClose(script)}</script>
</body>
</html>
`;
}
