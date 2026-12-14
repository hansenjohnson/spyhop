// 0.53: view-only windows (other devices on the vessel's network; Settings → Sharing on the laptop).
// 0.70: a trusted device has an access level (S.access): events (the template's tables) or full (every data table
// and the survey); the server decides (sharing.allows), and the page unlocks what that access can use.
// The server decides what a viewer may do (sharing.py); this only makes the page fit: nothing that
// changes data or the laptop's settings is offered, and view preferences (text size, map display,
// columns, lat/lon format…) are kept in this browser instead of being sent to the laptop.
import { $, $$, el, setViewer, viewOnlyToast, viewerAllows, toast, modal, VIEW } from './util.js';

const STORE = 'wsr.viewer.prefs';

// Panes whose controls are all turned off for a viewer, and what stays usable in the others.
const LOCKED_PANES = ['survey', 'inputs', 'shortcuts', 'dropdowns', 'templates', 'marks', 'overlays', 'route', 'reminders', 'voice', 'voicesettings', 'tablesconfig', 'datacollection', 'about', 'narwc'];
const PARTLY = {
  settings: '#clock-check button',                                // General: the clock sync (the rest is this browser's view)
  basemap: 'section:not(#basemap-choice)',                        // the map tiles can be chosen; downloads can't
  rules: '.rule-card :is(input, select, textarea), .rule-props button, .rule-cond button, .rule-side > button, #pane-rules > section > .btnrow button, .filebox button',
};
// in a locked pane, these still work (they change nothing)
const KEEP = '.report-tab, details summary, a, .help-btn, .guide-toc button';

function loadPrefs() {
  try { return JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch { return {}; }
}
function savePrefs(p) { try { localStorage.setItem(STORE, JSON.stringify(p)); } catch {} }

export function isViewer(app) { return !!app.S?.viewer; }
export function accessOf(app) { return app.S?.viewer ? app.S.access || 'view' : 'laptop'; }
const ACCESS_WORDS = { view: 'View only', events: 'Events', full: 'Full data entry' };

// 0.70: whether this window may add and edit rows of a table
export function canEdit(app, tab) { return !app.S?.viewer || viewerAllows('POST', `/api/tab/${tab}/edit`); }

// 0.70: the status bar pill: "View only", or this device's name and access; a click asks for data entry
export function paintAccessPill(app) {
  const pill = $('#sf-viewer');
  if (!pill || !isViewer(app)) return;
  const a = accessOf(app), d = app.S.device;
  pill.textContent = d ? `${d.name} · ${ACCESS_WORDS[a]}` : 'View only';
  pill.classList.toggle('editor', a !== 'view');
  pill.title = a === 'view' ? 'This window is view only. Click to ask the laptop for data entry.' : `This device enters data (${ACCESS_WORDS[a]}). Click for details.`;
  pill.onclick = () => accessDialog(app);
}

async function accessDialog(app) {
  const st = await fetch('/viewer/access').then((r) => r.json()).catch(() => null);
  if (!st) { toast('Can’t reach the laptop right now.', 'warn'); return; }
  if (st.trusted) {
    await modal({ title: 'This device', width: '30em', body: el('div', {},
      el('p', {}, el('b', {}, st.name), ` has ${ACCESS_WORDS[st.access]} access${st.access === 'events' ? ': it adds and edits rows of the template’s tables (Events, Drones, Casts, samples…)' : st.access === 'full' ? ': every data table and waypoints, and starting and ending the survey' : ''}.`),
      el('p', { class: 'hint' }, 'The laptop running Spyhop changes or removes it (Settings → Sharing). Voice recording, settings and templates are on the laptop.')),
      buttons: [{ label: 'Close', primary: true, value: true }] });
    return;
  }
  if (st.pending) { toast('Waiting for the laptop to approve this device (Settings → Sharing there).', 'info', 5000); waitForAccess(); return; }
  let name = '';
  try { name = localStorage.getItem('wsr.device.name') || ''; } catch {}
  const box = el('input', { type: 'text', id: 'device-ask-name', value: name, maxlength: 40, placeholder: 'e.g. Back deck tablet', style: { width: '100%' } });
  const ok = await modal({ title: 'Enter data from this device?', width: '30em', body: el('div', {},
    el('p', {}, 'This window is view only. The laptop running Spyhop can trust this device to enter data: events (the template’s tables, e.g. on the back deck) or everything (e.g. a second laptop for sightings and effort).'),
    el('label', { class: 'row' }, 'Name this device ', box),
    el('p', { class: 'hint' }, 'Someone at the laptop approves it and picks its access. It’s remembered on this device and the laptop.')),
    buttons: [{ label: 'Cancel', value: false }, { label: 'Ask the laptop', primary: true, value: true }] });
  if (!ok) return;
  try { localStorage.setItem('wsr.device.name', box.value.trim()); } catch {}
  const r = await fetch('/viewer/request', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: box.value.trim() }) })
    .then((x) => x.json()).catch(() => null);
  if (!r?.ok) { toast(r?.error || 'Couldn’t ask the laptop.', 'error'); return; }
  if (!r.pending) { location.reload(); return; }
  toast('Asked: approve it on the laptop. This window reloads when it’s approved.', 'info', 6000);
  waitForAccess();
}

let waiting = null;
function waitForAccess() {
  if (waiting) return;
  const t0 = Date.now();
  waiting = setInterval(async () => {
    const st = await fetch('/viewer/access').then((r) => r.json()).catch(() => null);
    if (st?.trusted) { clearInterval(waiting); location.reload(); }
    else if (st && !st.pending) { clearInterval(waiting); waiting = null; toast('The laptop didn’t approve this device.', 'warn', 6000); }
    else if (Date.now() - t0 > 15 * 60 * 1000) { clearInterval(waiting); waiting = null; }
  }, 3000);
}

// after every bootstrap: this browser's view preferences on top of the laptop's
export function applyViewerPrefs(app) {
  if (!isViewer(app)) return;
  setViewer(app.S.viewer_allowed, app.S.access);
  // 0.106: a tap on something this device can't use (a disabled button, box or menu) says why, instead of nothing
  if (!app._blockedTapWatch) {
    app._blockedTapWatch = true;
    // (browsers send a disabled control no events, so they let taps through to what's under them: see app.css)
    document.addEventListener('pointerdown', (e) => {
      if (e.target?.closest?.('.modal')) return;
      const t = $$('.view-locked, button:disabled, input:disabled, select:disabled, textarea:disabled').find((x) => {
        const r = x.getBoundingClientRect();
        return r.width && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
      });
      if (!t) return;
      if (t.classList.contains('view-locked')) viewOnlyToast(`tap on ${t.id || t.textContent?.trim().slice(0, 30) || t.tagName.toLowerCase()} (${app.tab} tab)`);
      else if (t.title) toast(t.title, 'info', 5000);          // off for another reason (a survey is open…): its own words
    }, true);
  }
  const p = loadPrefs();
  // 0.88: the columns (hidden ones, order, widths) are always the laptop's, so every device shows the same table
  const { column_layout: _cl, ...mine } = p.settings || {};
  Object.assign(app.S.config.settings, mine);
  Object.assign(app.S.config.display, p.display || {});
}

// once, when the page starts as a viewer
export function setupViewer(app) {
  if (!isViewer(app) || app._viewerSetup) return;
  app._viewerSetup = true;
  app.viewer = true;
  document.body.classList.add('viewer');
  if (accessOf(app) !== 'view') document.body.classList.add(`access-${accessOf(app)}`);
  document.title = app.S.device ? `Spyhop — ${app.S.device.name}` : 'Spyhop — view only';
  const prefs = loadPrefs();
  prefs.settings ||= {}; prefs.display ||= {};
  if (prefs.settings.column_layout) { delete prefs.settings.column_layout; savePrefs(prefs); }     // 0.88: the laptop's
  // view preferences stay in this browser
  app.saveSettings = async (updates) => {
    const { mag_variation: _m, tracking_interval: _t, ...view } = updates || {};      // data collection: the laptop's
    Object.assign(prefs.settings, view); savePrefs(prefs);
    app.onMessage({ type: 'settings', settings: { ...app.S.config.settings, ...view } });
  };
  app.saveColumnLayout = async (all) => {           // 0.88: for this window only (the laptop's comes back with its next change)
    app.S.config.settings.column_layout = all;
  };
  app.saveDisplay = async (updates) => {
    Object.assign(prefs.display, updates); savePrefs(prefs);
    app.onMessage({ type: 'display', display: { ...app.S.config.display, ...Object.fromEntries(Object.entries(updates).map(([k, v]) => [k, String(v)])) } });
  };
  const onMessage = app.onMessage.bind(app);
  app.onMessage = (m) => {
    if (m.type === 'access') {          // 0.70: the laptop approved, changed or removed this device
      toast(m.denied ? 'The laptop didn’t approve this device.' : m.removed ? 'The laptop took this device’s data entry away.' : 'This device’s access changed: reloading…', m.denied || m.removed ? 'warn' : 'info', 4000);
      setTimeout(() => location.reload(), 1500);
      return undefined;
    }
    if (m.type === 'settings') m = { ...m, settings: { ...m.settings, ...prefs.settings } };
    else if (m.type === 'display') m = { ...m, display: { ...m.display, ...prefs.display } };
    return onMessage(m);
  };
  // anything else that saves settings or the map display (pane sizes, overlays…): kept here too
  VIEW.local = (path, body) => {
    if (path !== '/api/settings' && path !== '/api/display') return null;
    const { mag_variation: _m, tracking_interval: _t, ...view } = body.updates || {};
    Object.assign(path === '/api/settings' ? prefs.settings : prefs.display, view); savePrefs(prefs);
    return { ok: true, settings: app.S.config.settings, display: app.S.config.display };
  };
  app.resetViewerPrefs = () => { savePrefs({}); location.reload(); };
  // turn off what would change anything, as panes are drawn
  let queued = false;
  const lock = () => { queued = false; lockControls(app); };
  new MutationObserver(() => { if (!queued) { queued = true; queueMicrotask(lock); } })
    .observe(document.body, { childList: true, subtree: true });
  lock();
}

function lockControls(app) {
  const off = (e) => { if (!e.classList.contains('view-locked') && !e.matches(KEEP)) { e.disabled = true; e.classList.add('view-locked'); } };
  const full = accessOf(app) === 'full';
  // 0.70: a device with full access runs the survey and the waypoints too (the laptop refuses the rest)
  for (const t of LOCKED_PANES.filter((x) => !(full && (x === 'survey' || x === 'marks')))) $$(`#pane-${t} :is(input, select, textarea, button)`).forEach(off);
  for (const [t, sel] of Object.entries(PARTLY)) {
    $$(`#pane-${t} ${sel}`).forEach((x) => (x.matches('input, select, textarea, button') ? off(x) : x.querySelectorAll('input, select, textarea, button').forEach(off)));
  }
  // the data tables: Add row, Insert, Delete, Undo, Redo and Add resight (Columns… is a view choice)
  // 0.70: not in the tables this device enters data in
  $$('.toolbar > button:not(.columns-btn):not(.showcols-btn):not(#btn-event-row)').forEach((b) => {
    const pane = b.closest('.tab-pane');
    const tab = pane?.id?.replace(/^pane-/, '');
    if (!(tab && canEdit(app, tab) && !b.classList.contains('rec-btn'))) off(b);
  });
  const note = $('#pane-settings #viewer-prefs-note');
  if ($('#pane-settings .settings-sec') && !note) {
    $('#pane-settings').prepend(el('p', { class: 'warnbox', id: 'viewer-prefs-note' },
      el('b', {}, 'View only. '), 'Changes here only change how Spyhop looks in this browser (text size, the map, formats); the laptop’s settings and the data collection settings stay as they are. ',
      el('button', { onclick: () => app.resetViewerPrefs() }, 'Use the laptop’s settings again')));
  }
}

// the shortcuts a viewer can use (they only move around)
export const VIEWER_ACTIONS = new Set(['tab', 'next-tab', 'prev-tab', 'toggle-log', 'max-log', 'toggle-map', 'max-map', 'toggle-util', 'max-util', 'center-vessel', 'measure']);

export function viewerRefuses(app, action) {
  if (!app.viewer) return false;
  if (VIEWER_ACTIONS.has(String(action).split(':')[0])) return false;
  // 0.70: a device that enters data uses the other keys too (the laptop refuses what its access doesn't cover);
  // recording is the laptop's
  if (accessOf(app) !== 'view' && !String(action).startsWith('record')) return false;
  viewOnlyToast();
  return true;
}

// a banner while the websocket is down (any window; "the laptop" for a viewer)
export function connectionBanner(app, down, why = '') {
  VIEW.down = !!down && !!app.viewer;              // 0.106: a blocked change says why
  let b = $('#conn-banner');
  if (!down) { b?.remove(); return; }
  const text = `${why || (app.viewer ? 'Lost connection to the laptop running Spyhop' : 'Lost connection to Spyhop')} — retrying…`;
  if (!b) {
    b = el('div', { id: 'conn-banner', role: 'alert' });
    document.body.prepend(b);
  }
  b.textContent = text;
}
