# Spyhop for developers

Spyhop is a small local web server (Python 3.10–3.15, `aiohttp`) with the interface in a browser window. The browser code is plain ES modules with no build step and no framework. Leaflet and the coastline are bundled in `spyhop/web/vendor/`, so everything works offline.

## Running from source

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock       # Windows: .venv\Scripts\pip install -r requirements.lock
.venv/bin/python -m spyhop --sim                 # add the GPS simulator
.venv/bin/pip install pytest && .venv/bin/python -m pytest tests
```

Useful options:

- `--data-dir PATH` keeps a test setup apart from your real Spyhop folder.
- `--no-browser` doesn't open a window.
- `-v` gives debug logging.

The server listens on <http://127.0.0.1:8765/>.

## Layout

```
spyhop/
  __main__.py     command line and start-up
  server.py       aiohttp routes, websocket push (vessel state every second, table changes as they happen)
  sharing.py      sharing (Settings → Sharing): the viewer listener, the list of requests viewers may make, the PIN, what viewers don't get; 0.70: trusted devices (access view / events / full: tabs_for, allows, allowed_list; requests, approvals, the token's SHA-256 in trusted_devices)
  backups.py      0.86: Settings → Backups: survey packages to a drive at an interval; pulled by trusted devices (/api/backup/*); pulling from another Spyhop
  recorder.py     every edit goes through here: validation, computed fields, surveys (a folder each, with their template copy), survey packages, tracker, export
  store.py        CSV tables with atomic writes and undo/redo; the track file
  schema.py       the columns of each table, and the fixed lists (0.75: only Spyhop's own: units, bearing refs, shapes…); STRICT_LISTS; set_custom_tables() adds the custom tables' tabs (CUSTOM)
  tables.py       custom tables (0.65): tables.json in the template's data part, the presets, clean() (every problem at once), schema_tab() (a definition → a schema tab; inline options → FIXED_LISTS entries named tbl:<table>.<col>)
  config.py       Spyhop's folder; the current template (templates/current) and this computer's settings (spyhop-local.json)
  nmea.py         NMEA 0183 parser, vessel state, instrument readings, raw log
  sources.py      inputs: serial, UDP, TCP, gpsd, file replay, simulator
  nav.py          navigation to a waypoint or along a route (0.57): the target (setting nav_active), VMG/ETA every second, arrival
  ais.py          AIS from the NMEA inputs (!AIVDM, given to it by nmea.py): 6-bit payloads, multi-part messages, targets by MMSI, /api/ais/local
  battery.py      this computer's battery (0.63; pmset on macOS, GetSystemPowerStatus on Windows, /sys/class/power_supply on Linux, psutil if installed) for the low-battery warning
  voice.py        voice recording (0.64): the microphone stream (sounddevice; one stream, its callback only queues blocks), the worker thread (pre-roll, level, quiet detection), clip and backup writers (WAV while recording, FLAC on close; leftovers converted after a crash)
  voice_parse.py  speech into rows (0.66): tokens and spoken numbers, list matching (difflib, word endings), keywords, the script-order fallback → {column: {value, sure, heard}} + leftover; the Voice column's flags (u / q / m)
  voice_stt.py    speech to text (0.66), main process: the optional engine (pip install of requirements-voice.lock, --no-deps), Whisper model downloads into <Spyhop folder>/models (Hugging Face tree API, sha256 checked), the one-process worker pool
  stt_worker.py   speech to text (0.66), worker process: the clip as 16 kHz float32 (high-pass), a silence check, faster-whisper (int8, CPU, word timings), the speed test; the only module imported there
  voice_service.py  voice recording in the survey: a press → a draft row (Recorder.new_row with _extra) and an Audio row (table key `recordings`, file `<survey>_audio.csv`; system_add: no undo entry), stop/switch/discard/note → row, the whole-survey backup and continuous.csv, the /api/voice/* routes' logic
  trackers.py     satellite trackers (SPOT feeds, inReach MapShare): parse the feeds, poll them in the background, hand device fixes to the "other" path
  qc.py           the error check (thresholds in LIMITS); run_rules() checks the rules
  rules.py        rules (Tools → Rules, rules.csv): parse, check and evaluate "if … then …" conditions on one row
  resights.py     resights: ResightOf → the first sighting, groups (the same rules as web/js/resights.js)
  reticle.py      Unit = reticle: angle below the horizon/horizontal → distance (Lerczak & Hobbs 1998), presets, calibrated marks
  narwc/          0.76: the NARWC export (0.77: `narwc_export` is in LOCKED_SETTINGS: the template's data part, fixed during a survey and kept in its template copy; qc.run_narwc adds the export's checks to Error check as the NARWC group, checks named "NARWC: …") (Tools → NARWC, and `python -m spyhop.narwc <survey folder> [--format] [--out] [--check]`). Hidden until Settings → General → Export tools → NARWC is ticked (setting export_tools) or the template has NARWC export settings (shared setting narwc_export). It reads the survey folder's own files and its template copy (source.py), so the command line and the tool give the same file.
    fields.py     the guide's formats and column order (FORMAT_VERSION: change it, and the CHANGELOG, if the order changes), the field mapping (MAPPABLE: field → table, default column, kind), clean_settings()
    source.py     a survey folder → Survey (details, tables, track, the copy's lists, settings and columns)
    convert.py    the records: recorder.merge_records(), resights left out and combined into their first sighting (consolidate(), resight_note()), clock-aligned thinning (the first track point in each fix_interval block; none in an event's second), LEGTYPE/LEGSTAGE from the Effort entries' Leg_ID, labels → codes (Coder), BEHAV1–15, GLAREL/GLARER (glare_sides()), EVENTNO; then the checks (Issue: level, check, message, tab, row_id)
    (0.78: the open survey only in the app (`_narwc_folder`); the settings lost `restricted`, `alt_unit`, `block`, `stratum`: an aircraft's LEGTYPE 7/9 comes from the setting `all_species`, ALT is in `altitude_unit` as recorded, BLOCK/STRATUM come from the Effort columns Block/Stratum, and ANGLEL/ANGLER/STRIP can be mapped (blank by default); ANHEAD is worked out from AnHead + AnHeadRef with geo.to_true_bearing → 16 points, codes 0–15 (`r["_ANHEAD"]`, used by consolidate); the effort list's leg is its `code` (fields.LEG_OF_CODE); the tool's Template section is gone (the check runs on save and at Start New Survey); Export asks where to save (window.showSaveFilePicker, a download elsewhere) and keeps the copy in exports/)
    __init__.py   check(), export() (a zip: `<survey>_narwc_<format>.csv` and narwc_report.html/.txt; no cover sheet: the field team writes it), to_csv(), the report (with the note that the database accepts shipboard POP), survey_details() (what the cover sheet asks for, listed in the report)
    template_check.py  0.77: the template check (no data): mapped columns there, switched on and of the right kind, list codes present and in the guide (codes.VALID), every Effort entry with a Leg_ID, survey lines for intermediate/line-transect, ALT for aircraft; check_config(cfg), summary() (the save warning). Shown on save of Survey → Tables / Dropdowns / own lists (the routes' `warnings`, only with a NARWC template), at Start New Survey (app.js checkNarwcTemplateBeforeStart) and in Tools → NARWC → Template (POST /api/narwc/template)
    codes.py      0.77: the codes the guide allows per coded field (made from the NARWC templates' full lists)
    overrides.py  0.77: `<survey>_consolidated.csv` (SightNo, column, value, time): values chosen in Tools → Resights → Combined values; Survey.overrides, applied last in convert.consolidate; convert.conflicts() lists the groups whose values differ (GET /api/narwc/resights, POST /api/narwc/resights/override)
  reports.py      Tools → Reports: report specs → rows and columns, CSV/HTML pages; saved reports in the current template (Config.reports)
  report_defs/    the starting saved reports of a new current template
  routes.py       the routes folder (Tools → Routes): list, read, save, delete GPX files
  feeds.py        map feeds (Tools → Overlays): ArcGIS / GeoJSON fetch, presets, the saved copy in <Spyhop>/feeds
  templates.py    templates (Survey → Templates): spyhop-config.json + the list CSVs (+ waypoints, routes, overlays); read, compare, use, save (templates/saved), fetch from the web, backups (templates/backups), current_status
  browser.py      finds Chrome/Edge for the app window and for PDF printing (headless --print-to-pdf)
  tzguess.py      the clock's time zone from the platform's position (tzfpy)
  diag.py         diagnostic logs, crash capture, performance snapshots, the diagnostics bundle
  shortcut.py     makes the Spyhop icon (Mac app, Windows shortcuts, Linux menu entry)
  geo.py          lat/lon parsing and formatting, bearings, destinations, magnetic variation
  tiles.py        tile cache proxy (raster and MapLibre styles), area downloads into charts-folder MBTiles files (ChartWriter), MBTiles reader
  web/
    index.html  css/app.css
    js/app.js            the application: tabs, panes, dialogs, websocket handling
    js/grid.js           the data tables
    js/resights.js       resights: first sighting, groups, nested order, summary counts
    js/resight_tool.js   Tools → Resights: swim speeds and dive times
    js/map.js            the Leaflet map, markers, track, tools
    js/depth.js          the water depth at the cursor, read from Seascape's depth tiles
    js/planning.js       Tools → Routes: the route editor, activation, and the saved routes (/api/routes*)
    js/reminders.js      Tools → Reminders (0.63): Weather and the team's reminders, the status bar countdowns, chimes; the battery warning
    js/voice.js          voice recording (0.64): record keys and buttons, the floating recorder, Entry → Audio, Settings → Audio, the Audio panel, the backup player, beeps
    js/backups_ui.js     Settings → Backups (0.86): the laptop's sections, and a trusted browser's download / save-to-folder
    js/nav.js            navigation (0.57): the navigated route drawn, the arrival circle, the box on the map (/api/nav/*)
    js/online.js         online overlays: AIS (/api/ais; and AIS from the NMEA inputs, /api/ais/local), radar (NEXRAD tiles, /api/radar/rainviewer), map feeds (/api/feeds*)
    js/narwc_tool.js     Tools → NARWC (0.76): format, options, field mapping (saved as narwc_export), Check with Show, Export (/api/narwc/*; not for viewers)
    js/reports.js        Tools → Reports and Run Reports (runs reports on the server, /api/reports*)
    js/plot.js           instrument time-series plots
    js/summary_html.js   the self-contained Summary page (HTML export)
    js/util.js           formatting, geodesy and small helpers (api() also keeps view-only windows to their allowed requests)
    js/links.js          custom tables (0.65): link chips, the link picker and checklist, the Links panel (0.73.2: no linked-rows tint)
    js/tables_ui.js      Survey → Tables (0.65): the table editor (presets, columns), saved with POST /api/config/tables
    js/viewer.js         view-only windows: locked controls, view preferences kept in the browser, the connection banner
    vendor/              Leaflet, the Natural Earth coastline, qrcode-generator (MIT, for Settings → Sharing)
## View-only sharing

Spyhop always listens on 127.0.0.1:8765, so only the laptop can enter or change data. With Settings → Sharing on (or `python -m spyhop --viewers [PORT]` for one session), a second listener on 0.0.0.0:8766 serves `App.build(viewer=True)`: the same handlers and state behind `sharing.gate`, which allows only the `(method, route)` pairs in `sharing.ALLOWED` and refuses everything else with 403. Whether a request is a viewer's depends only on which listener it arrived on. When adding a route, leave it off `ALLOWED` unless a viewer needs it and it changes nothing; `test_viewer_port_allows_only_its_list` checks every registered route.

docs/            USER_GUIDE.md (shown in Settings → Guide), TEMPLATES.md, this file
tests/test_core.py   pytest (tests/data: recorded SPOT JSON and inReach KML samples)
tests/ui/            browser walkthroughs (Playwright; see tests/ui/README.md)
CHANGELOG.md     changes in each version (shown in Settings → About)
```

## Conventions

- **The version** is in `spyhop/__init__.py` (`__version__`, `VERSION_DATE`), and `pyproject.toml` reads it from there. MINOR is for features and PATCH for fixes. Add a CHANGELOG entry with every change.
- **Data files** are plain CSV with ISO 8601 times carrying their UTC offset.
  - The working files have a hidden `RowID` column; exports leave it out.
  - Column changes migrate existing files automatically (by column name, keeping a `.bak-<time>` copy).
- **Backwards compatibility:** until 1.0.0, don't keep code that reads or converts the files of older versions (old columns, old list entries, old template formats, old setting names). 0.61 removed all of it. The one general mechanism kept is the by-name column migration in `store.Table.load` (a table file with other columns is rewritten in the current layout, with a `.bak-<time>` copy), because columns change during development too.
- **Settings** are one dict in memory (`Config.settings`); `Config.save()` writes the shared ones (`SHARED_SETTINGS`, the network inputs, map feeds, online overlays) with the map display, saved reports and record of changes to `templates/current/spyhop-config.json`, and the rest to `spyhop-local.json`. A new setting belongs in `DEFAULT_SETTINGS`; add it to `SHARED_SETTINGS` if a team should share it.
- **Validation** happens on the server (`recorder.py`), never only in the browser.
- **State in the window:** settings panes redraw on every settings broadcast. Keep half-typed values in JS, not only in the DOM.
- **Map markers:** never set CSS `position` on a marker's icon class; it breaks Leaflet's placement.
- **Reports:** a group's report is a saved JSON spec (table, codes, columns, conditions), made in the app, not code. Keep `reports.py` independent of the rest; it reads the open survey through `rec.tables`, `rec.cfg` and `rec.tz()`.
- **Launchers** (`Start Spyhop (Mac).command`, `Start Spyhop (Windows).bat`, `start-spyhop.sh`) make `.venv` on first run with the newest *released* Python from 3.10 to 3.15 they find (`PY_OK`), and install `requirements.lock`. They reinstall it when it changes, so a new dependency or version reaches existing installs. A `.venv` made with an untested Python gets a warning (also printed by `spyhop/__main__.py`).

## Custom tables

- **Definitions:** `tables.json` in the current template (templates.JSON_FILES: a JSON file in the data part, compared and fingerprinted like the CSVs). A survey's tables are those in its template copy `<prefix>_template.zip` (0.67; 0.65–0.66 kept a separate `<prefix>_tables.json`): `Recorder.table_defs` reads `tables.json` from that zip (a survey with files and no copy gets none; a survey starting gets the current template's), and `sync_tables()` rebuilds `schema.TABS` and the open tables whenever the definitions in force change (survey open/close, template use, config reload).
- **Columns:** every custom tab has RowID, its number column (`seq`, stored as plain ints; the prefix is display only), the standard columns that are switched on, the custom columns (`custom_type`, `target`, `where`, `derive`, `now_button`), Notes and a hidden readonly Voice column. Custom tabs come after Effort and before the derived Events and Recordings (`schema.set_custom_tables`).
- **Internet use (0.74):** `net.py`: `MODES` full/low/none (local setting `internet_use`), `KINDS`, `POLICY` (True / "ask" / False), `NET_KIND` (contextvar read by `TileService._download`, the one place tiles, styles, AIS, RainViewer and feeds go out; callers set it: `ais`, `radar`, `feeds`, `area` for the prefetch task), `allows`, `message`, `policy_public` (bootstrap `net`). `App.net_check(kind)` refuses in the routes (updates, speech-to-text install/download, prefetch, AIS, radar, web templates); `TrackerPoller.allowed`; `feed_data` hourly in Low, the saved copy in No data. Window: app.js `netMode/netPolicy/netOk/netNote/netAsk/applyNet/netSection`, `#sf-net`; map.js `GroupedLayers._netMarks` (and `_checkDisabledLayers` keeps the locks); online.js `applyNet` (`layer._netPaused` counts as on in `saveOverlayState`). The update check at start-up was removed (0.74).
- **Own lists (0.73):** `tables.clean_lists` / `load_lists` / `dump(tabs, lists)`: the team's lists live in tables.json's `lists` (so templates, the survey's template copy and the survey lock cover them); `tables.clean` counts a doc's own list keys as Dropdowns lists. `Config.custom_lists`, `self.lists[key]` = its rows; `save_custom_lists` (refuses removing a list a column uses: the tables are cleaned against the new lists), `save_list` passes an own list on; `public()` `custom_lists`, `list_columns`/`list_labels` for them. Route `POST /api/config/own-lists`. app.js `dropdownLists()` adds them; `newOwnList`/`renameOwnList`/`deleteOwnList`.
- **Tabs (0.72):** app.js `tabGroups()`: `srv` Survey (Current = pane `survey`, Saved = `saved` (`renderSaved`; not for viewers), then `TPL_TABS` datacollection, dropdowns, tablesconfig, templates: `tpl-tab`, `.locked` (🔒) and `#tpl-banner` while a survey is active), `config` Settings, `tools` Tools (Rules after Error check), `entry`. Pane keys are unchanged, so `tab:` shortcuts keep working. Row order everywhere is `util.rowHandle` (⠿ drag, ↑/↓ on the focused handle).
- **Coded lists (0.75):** `config.DEFAULT_LISTS` holds every coded list (a small set of standard codes as the defaults). Lists use one column set: `name` (the label stored in the tables), `code`, `definition`, plus `value` (visibility, sea state), `group`/`shown` (species, behaviors), `scientific_name` (species), `status` and `code` (effort; the code written in since 0.81). `CODED_LISTS` (to the client as `config.coded_lists`); `UNIQUE_COLUMNS` is only `name` (codes may repeat); `OTHER_LISTS` have Other (the closed coded lists don't); `COLOR_COLUMNS` (`color`, `group`, `shown`) may change during a survey. `save_list` checks `shown` (yes/no), `value` (a number), `leg_id`. `schema.STRICT_LISTS` refuse values not in them, like the fixed lists. `Recorder.label_of_code` turns a code typed or said into its label when only one entry has it (not a number in a list whose labels are numbers). `qc.list_value` / `visibility_nm(v, lists)` read the entries' values. The grid's `listInfo` passes `group`/`hidden`/`search`; `Grid.grouped` orders by group for the headings; `filterDropdown` leaves hidden entries out until typed; the Behaviors picker has **Show all** (`#ms-show-all`). The Dropdowns editor: `#dd-search` (`this.ddQuery`), Show/Hide all, Shown checkboxes and the Leg_ID select. Schema columns may be `off=True` (feature columns off in the default template: Transect); `tables.builtin_default` copies it.
- **Template identity (0.75):** `templates.clean_identity` / `identity(cfg)` (setting `template_identity`) / `identity_label`; `config_doc` writes `identity`, `_read_config` reads it into `info.identity`, `apply_all` sets it (data part), `save_template(..., ident)` sets it before zipping. `current_status` → `_status` adds `identity`, `modified` (differs from the template it came from) and `label`. A new survey records `template_identity` (SYSTEM_META); `template_status` returns it.
- **Rules (0.71):** `rules.tables()` = sightings, effort, events and `schema.CUSTOM`; `rules.columns(table)` adds `@<table>` (kind `count`, number tests) for each template table with a link column targeting it (`rules.linking`); `LinkCounter(tables, link_resights)` indexes the linking rows (Sightings: a row counts links to itself and its resights, and a resight its first sighting's when links to resights are off); `with_counts` puts the counts in the row a rule reads; `broken(rule, rows, is_resight, counter)`; a broken count points at the row's number column. `Config.reload_rules()` runs again from `Recorder._open_tables`/`sync_tables`, since rules are checked against the tables in use. `rules_info.tables` lists them for the Rules tab.
- **Sightings and Effort from the template (0.69):** `tables.EDITABLE`; `kind(tab, key)` is core / feature / position / fixed; `builtin_default`, `builtin_info` (to the client as `config.table_builtins`), `clean_builtin` (checks, puts back a missing core or feature column, switches GROUPS together) and `builtin_schema` (→ schema columns, the off keys, inline option lists). `schema.set_custom_tables(defs)` applies the builtin items too (the default when absent); `schema.OFF[tab]` keeps the switched-off keys: `store.Table` writes `schema.headers(tab)` (without them) but every row in memory has them, blank (`schema.row_keys`), so code reading e.g. `r["Calves"]` keeps working. `schema.positions()` (Effort's watch positions) and the columns' `required` flags replace the fixed Port/Recorder/Starboard and `qc.OPTIONAL` (now only the derived Events). `Recorder.merged_columns()` builds the merged CSV's effort and sighting columns. `Recorder.sync_tables` compares `tables_source["builtin:<tab>"]` and reopens Sightings / Effort when they change.
- **Event tables (0.68):** a table's `event` is `{"type": "Drone flight"}` (every row) or `{"column": "EventType"}` (a choice column from `event_types`; at most one such table, `schema.event_table()`, takes new events with no table of their own). `schema.event_tabs()` lists them.
- **Instrument columns (0.79):** `spyhop/fill.py` (SOURCES: key → label, the reading's unit, the units a column may use; `convert`, `text`, `clean`, `public` → config `fill_sources`). A column `{"type": "float", "fill": {"instrument": key}, "unit": u}` (tables._clean_col checks it; _schema_col copies `fill`). `Recorder._fill_instruments(tab, row, typed)` from `new_row`: not typed (prefill/_extra) → the decoder's latest reading if ≤ fill.MAX_AGE_S (60 s, wall clock) old, or for a row whose time is more than 60 s from `now()` the nearest `inst_hist` point (the survey's `_nmea.csv`, 5-s samples) within 60 s, adding "<labels> from the survey's instrument record." to an *Inserted:* note. The Voice column marks them: `i=` filled, `n=` no reading (voice_parse.INST_KEYS: not voice flags; `clear_flags(..., keys=ALL_KEYS)` on edit). grid.js: `.if-i` / `.if-n` with titles; tables_ui.js: the pseudo-type `instrument` (typeOf / setType / instrumentDetails). NARWC SURFTEMP is derived (not mappable): the record's own water_temp instrument column on Effort or Sightings (°F converted), never carried forward. (0.80–0.83: a local `fill_manual` setting, Settings → Inputs → Instrument columns, let a computer type a reading in; removed in 0.84: the table's columns decide.)
- **Audio switch (0.80):** shared setting `audio` (default true). `VoiceService.audio_on()`: off, `_check_can_record` refuses, the stream isn't opened for `voice_on`, `backup_wanted()` is false. app.js `audioOn()` hides Settings → Audio (`voicesettings`), Entry and the `recordings` tab, the Record buttons, and ignores `record:` shortcuts; `saveSettings` reloads when it flips. `event_log` is shared too (0.80).
- **0.81:** effort codes are free text (config.save_list only forces Start/End/ERROR off; `LEGS`/`LEG_CODES` gone from config, `narwc.fields.LEGS`/`LEG_OF_CODE` remain; template_check warns when Status and a NARWC leg code disagree). `observer_altitude` is a LOCKED setting shown in Survey → Data collection. Effort's `Block` column is `Area` (narwc BLOCK maps to it). Species lists have no `aphia_id`. app.js `keepScroll(pane, fn)` / `holdScroll(pane, top)`: panes redrawn whole (renderPane, renderSettings, the wrapped render* methods at the end of app.js, and reload) keep their scroll, re-applied for ~1 s unless the user scrolls. `narwcShown()` is `export_tools` only; `templates.apply_all` adds "narwc" to export_tools when the template has `narwc_export`.
- **0.82:** `observer_altitude` is not locked again; `altitude_unit` (locked) and `observer_altitude` are shown in Settings → General → Altitude and reticles (`altitudeSection`), with `altitude_source` (shared; setting | gps). nmea `_GGA` puts `gps_alt` (m, MSL); `fill.SOURCES["gps_alt"]` (0 decimals). `Recorder._fill_instruments` adds a virtual Altitude column (fill gps_alt, unit = altitude_unit, `default` = the default observer altitude) when `altitude_source` is gps; grid marks Altitude's i/n like an instrument column. `narwc.source.Survey.gps_alt` (from `<survey>_nmea.csv`, primary input first); `convert` `alt_at(t)` for aerial non-sighting records.
- **0.84:** settings CSS: `.settings-sec .grid2` one column, `.settings-sec label.row` a grid (17em label, box, rest). Settings `altitude_column` and `fill_manual` removed; `unit_guess` on (5/5); display `show_survey_ends` (was `label_survey_start` / `_end`), a map overlay (`layers.surveyLabels`) synced like the track toggles. schema: Effort `Altitude` (copy False). tables: `copyable()`, builtin_info `copy` / `copyable`; a built-in Effort column's `copy` is stored in tables.json only when it differs from schema's, and `builtin_schema` applies it (positions: `copy: false`). rules: `EFFORT_AT` (`@effort`, Sightings), `LinkCounter.effort_at`. Recorder: `heading_at`, `_heading_prefill` (inserted rows' VesHdg). qc: no Other placeholders check; `run_narwc` needs `narwc` in `export_tools`. narwc.convert `_checks`: only format checks (the data checks are template rules); `alt_at(t, fallback)` with the Effort row's Alt.
- **0.85:** `#altitude-unit` moved to renderDataCollection (Settings shows `#altitude-unit-note`). templates: `OFFICIAL_REPO` (hansenjohnson/spyhop-templates), `official_index_url()` (env `SPYHOP_OFFICIAL_TEMPLATES` overrides, for tests), `official_templates()` reads `index.json` ({format, templates: [{name, version, description, min_spyhop, file}]}, written by the repository's `build/build_templates.py`), urls relative to the index; GET `/api/templates/official` (net_check template). app.js `officialTemplates` / `loadOfficial` (plain fetch: no toast offline); `checkTemplate({url})` asks netAsk. saveTemplate bumps the identity version's last number when `info.files` isn't empty. `template_to_zip` keeps `identity`.
- **0.86:** `spyhop/backups.py` (Backups: `backup_to_drive`, `info`, `package`, `connect`/`check_access`/`pull_now`/`disconnect`, `watch` every 15 s; settings `backup_drive`, `backup_pull` in DEFAULT_SETTINGS, cleaned by `clean_drive`/`clean_pull`, private to viewers). `Recorder.save_package(logs, audio, name)`; `_package_files(..., audio, continuous)`. Server: `/api/backups*`, `/api/pick-folder` (`choose_folder_dialog`), `/api/backup/info` and `/api/backup/pull` (also on the viewer port: `sharing.BACKUP_ROUTES`, allowed only for a device with `backup`). sharing: a request's `purpose` ("backup" from another Spyhop, approved with backup), devices' `backup`, `/viewer/access` and the viewer bootstrap's device say it; `browser_name` knows "Spyhop/x.y". web/js/backups_ui.js (the laptop's three sections; a viewer's download and File System Access folder saving, handle in IndexedDB). Setting `entry_tab` (shared, off): `app.entryOn()`. util.js `colorSelect` + `CSS_COLOR_NAMES` (moved from app.js; colorGuide removed). templates: identity name = file stem on save; `keep_copy` uses the identity name. tables preset `photos` (was `imagery`; PhotoNo, PH). Rules pane: `details.rule-card` with `summary.rule-head` (`.switch`, `.rule-desc`), `this.rulesOpen`.
- **0.87:** multi values split on `;` only (recorder.parse_value, rules._multi). grid.js: when the first column is the tab's seq column it replaces the `#` cell (`td.rownum-id`, still an editable cell: renumbering asks and moves the links). Custom tables' number column defaults to `ID`. narwc report: DETAILS without altitude, with `summary` (survey_notes); no Guide line. renderSurvey: `#survey-buttons` before the kv table and the meta form. `td.tpl-actions` is a table cell again (it was display: flex).
- **0.88:** recorder `_fill_refs` (REFS): BrgRef/DistUnit, AnHeadRef, GlareRef blank on a new row, filled from the settings when their value column gets a value (a reticle default unit kept, else the unit guess); schema GlareRef has no default. `schema.VESHDG`: Sightings and Effort, `hidden_by_default` (was `hidden`); custom tables `standard.heading` always False. Own `bool` columns: `yesno` (stored yes/no, default no; built-in Map stays 1/0). qc: "Entries without a code" (`_coded`, any list with a code), the events duplicate check removed, run_narwc skips "No NARWC code"/"Leg code". NARWC `format: auto` (the default): `convert.suggest_format(sv)` → (format, why), `Result.format_reason`, `/api/narwc/info` `suggested`; template_check treats auto as intermediate's fields with POP's requirements. Merged CSV: `MERGED_META_SKIP` (survey notes, station position), Effort's VesHdg left out. tables.clean_builtin: any non-required column can be off. viewer.js: `column_layout` always the laptop's (memory only). util.rowHandle: works in a `.drag-row` (the rules' `details`), its click doesn't toggle a `summary`. Walkthrough ui088.
- **NARWC IDREL (0.80):** `narwc/codes.NON_ANIMAL` (the vessel, gear, debris and human-activity SPECCODEs); `convert.build` writes IDREL 9 for them (stats `idrel_9`, reported).
- **The Log (0.88; the Event log 0.78–0.87, Events before) is shown** by app.js `eventLogShown()`: the local setting `event_log` (auto: two or more event tables; show; hide), Settings → General → Tables; the tab and its grid stay built, the tab button is hidden. The key is still `events`.
- **Animal heading (0.78)** is a float bearing (AnHead) with `AnHeadRef` (list brgref; default the `bearing_reference` setting), the sightings group `anhead`; voice_parse `compass_at` reads compass points as true headings. The `animal_heading` list is gone. **Altitude (0.78):** the setting `altitude_unit` (ft/m, data part) is the unit of Alt and `observer_altitude` (was `observer_altitude_ft`); `Recorder.alt_ft()` converts for the reticles. `all_species` (data part) says the survey watched for every species in the list.
- **Events is derived:** `schema.TABS["events"]` has `derived: True`; `recorder.DerivedEvents` stands in for its `store.Table`, building `rows` on every read from the event tables (RowID `<table>:<RowID>`, EventNo with the prefix, EventType, Table, and hidden SrcTab / SrcRowID), in time order. It has no file and no undo. `new_row("events")` goes to `_events_target()`; `edit` / `delete` on `"events"` go through `_event_source()` to the row's own table (EventType → the event column, EventNo → the number column; a fixed type can't change). `emit_tab` re-emits `events` after a change to an event table. QC reports events issues on the source row (`qc.Report.add`). Export format `events` writes `<prefix>_events.csv`.
- **Links** are plain SightNo values or another table's numbers (`"18; 19"` for several); a link's `target` is `sightings` or a table key in the same `tables.json` (checked in `tables.clean`). `Recorder.link_refs` finds them (with ResightOf); `edit(..., relink=True)` renumbers them in the same undo group. `derive_columns` fills durations at emit time.

## Publishing an update

Spyhop's **Settings → About → Updates** (`spyhop/updater.py`) installs from `github.com/hansenjohnson/spyhop`:

- **The latest release** (preferred). To publish one:
  1. bump `__version__` in `spyhop/__init__.py`
  2. add a CHANGELOG entry
  3. push
  4. on GitHub, *Releases → Draft a new release*, with a tag `vX.Y.Z` that matches the version and the CHANGELOG entry as the notes
- **The main branch,** until the first release exists. It's offered when its `spyhop/__init__.py` has a higher version, with the newer CHANGELOG sections as the notes.

Installing:

- downloads the zip and checks that it contains Spyhop and is newer
- backs up the current program files to `<Spyhop folder>/updates/`
- copies the new files over the program folder, skipping `.venv`, `.git` and caches, and removes package files the new version dropped
- runs `pip install -r requirements.lock`
- On macOS and Linux it can then restart in place (`os.execv`, same Terminal window and port; the window reloads when it sees the new version). On Windows the user restarts Spyhop.

A git checkout is updated with `git pull --ff-only` instead. `SPYHOP_UPDATE_API` points the updater at another API address; the tests use a local stand-in for GitHub.

## Dependencies and Python versions

- **`requirements.txt`** lists what Spyhop needs, each with the range of versions it's meant to work with (an upper limit at the next major version). **`requirements.lock`** pins every package, including the ones those need, to one tested version with checksums, for every platform and Python version. The start files, the updater and the tests install the lock.
- **Updating the lock** (on purpose, after the "Newest libraries" tests pass): `uv pip compile requirements.txt --universal --python-version 3.10 --generate-hashes --no-header -o requirements.lock`, keeping the two comment lines at its top. Then run the tests, and commit both files. A new major version of a library means changing its upper limit in `requirements.txt` (and `pyproject.toml`) first.
- **A new Python version:** when it's released and the tests pass on it, raise the upper limit everywhere it appears: `PYTHON_TESTED` in `spyhop/__init__.py`, `requires-python` in `pyproject.toml`, `PY_OK` and the version lists in the three start files, the README, and the matrix in `.github/workflows/tests.yml`. `test_python_versions_and_pinned_requirements` fails if they disagree.

## Tests on GitHub

`.github/workflows/tests.yml` runs pytest on GitHub's machines, **only when started by hand**: on GitHub, **Actions → Tests → Run workflow**, choose the branch (normally `main`) and press **Run workflow**. It doesn't run on pushes or on a schedule (it did until 0.62.1). The repository is public, so GitHub's standard runners cost nothing. A good time to run it: before publishing a release, after changing `requirements.lock`, and after changes that might behave differently on Windows.

- **Tested versions:** macOS, Windows and Ubuntu × Python 3.10 to 3.15 (pre-releases too, as an early warning), installing `requirements.lock`.
- **Newest libraries:** the newest release of every library, ignoring the upper limits, on the newest Python. It may fail without failing the run: it's the early warning that a library release would break Spyhop.

The Playwright walkthroughs aren't run there.

**Reading the results:** the **Actions** tab lists the runs, with a ✓ or ✗ beside each (about 5 minutes). Open a run and a failed job (red ✗), then its **Run the tests** step; the end of that log names each failing test and why. A failure in only one system or Python version usually means a difference in that system (see *Writing code that works on Windows* below). A failure in a "Newest libraries" job doesn't fail the run: it warns that a newer library would break Spyhop, before anyone installs it.

### Dependabot

`.github/dependabot.yml` asks GitHub's Dependabot to check, once a month, for newer versions of the GitHub Actions the workflow uses (`actions/checkout`, `actions/setup-python`). For each one it opens a pull request that changes only the version in `.github/workflows/tests.yml`, e.g. *Bump actions/setup-python from 5 to 6*. These affect only the tests on GitHub, never Spyhop itself or what users install. Python packages aren't watched: they're updated by hand through `requirements.lock` (above).

What to do with one:

1. **Run the tests on its branch.** The tests don't run by themselves any more: **Actions → Tests → Run workflow**, and under *Use workflow from* choose the pull request's branch (it starts with `dependabot/`).
2. **All green: merge it** (*Merge pull request*). The release notes are listed in the pull request; for these actions there's rarely anything to do.
3. **Red:** if `main` fails the same way, the update isn't the cause: fix `main` first, then comment `@dependabot rebase` on the pull request and run the tests on its branch again. If only the pull request fails, the new version broke something: look at the log, or close the pull request (Dependabot won't offer that version again).
4. **Afterwards, `git pull`** in your own copy, so it has the merged `tests.yml`. When updates are copied in by hand from elsewhere (a zip), don't copy an older `.github/` over a merged one: that would quietly put the old versions back. Only copy `.github/` when an update says it changed it.

### Writing code that works on Windows

The first Windows test runs (0.61.1) found these; keep them in mind for new code and tests:

- **Always give an encoding** when reading or writing text: `read_text(encoding="utf-8")`, `write_text(…, encoding="utf-8")`, `open(…, encoding="utf-8")`. Without it, Windows uses its own code page, and `°`, `→` or accented names come out garbled. A quick check on Linux or macOS: `LC_ALL=C LANG=C PYTHONUTF8=0 python -X utf8=0 -m pytest` (a plain-ASCII locale, stricter than Windows).
- **Time-zone names:** Windows calls zones "Eastern Standard Time", "Coordinated Universal Time"; use `clock.zone_abbr(dt)` for the short form, not `dt.tzname()`.
- **The clock is coarse:** `time.time()` can return the same value for calls about 15 ms apart, so don't let a test rely on two quick events getting different times; set them apart explicitly.
- **Locked files can't be read:** a file locked with `msvcrt.locking` can't be read by other programs, which is why `instance.py` keeps the running Spyhop's details in `spyhop-running.json`, beside `spyhop.lock`.

## Tests

- `tests/test_narwc.py` (0.76; 0.77: the template check, the NARWC template in `tests/data/narwc/narwc.spyhop-template.zip` (0.88: narwc 2.0, was narwc-pop), the NARWC Error check group and combined-value overrides) rebuilds a real NARWC submission (`tests/data/narwc/2022-01-24-NEA-V.csv`, a POP file) as a Spyhop survey and checks the export gives its values under the guide's names. Expected differences: extra fixes in a 30-s block already taken or in an event's second are left out, the file's stuck run of LEGSTAGE 1 comes out as 2, positions have 5 decimals and 360° headings are 0. It also covers sample ship and aircraft surveys in the three formats, consolidation, glare sides, the checks, the routes and the command line.
- `python -m pytest tests` covers parsing, storage and undo, the survey lifecycle, migrations, export, QC, the reports, the clock and the trackline-break fix.
- `bash tests/ui/run_all.sh` runs the browser walkthroughs (Playwright, set up once with `cd tests/ui && npm install && npx playwright install chromium`), each against a fresh Spyhop on port 8765 with its data in `/tmp/wsrdata`. They aren't run on GitHub. See `tests/ui/README.md`.
- A PDF test runs when Chrome/Edge is found (or `SPYHOP_CHROME` points at one).
- `SPYHOP_FAKE_MIC=<file.wav>` (tests only) plays a WAV file as the microphone, in real time and looped, with one device called "Fake microphone (test file)". The voice tests make one (speech-like tone, then near silence).
- **Speech to text (0.66)** is optional: nothing installs it by default. `requirements-voice.txt` names faster-whisper; `requirements-voice.lock` pins it and its packages with hashes (made with `uv pip compile requirements-voice.txt --universal --python-version 3.10 --generate-hashes --no-header -c requirements.lock --override <onnxruntime; sys_platform == "never">`, then the `never` blocks removed: onnxruntime is only for faster-whisper's own voice detection, which Spyhop doesn't use, and has no wheels for some Pythons). Settings → Audio installs it with `pip install --no-deps --only-binary=:all: -r requirements-voice.lock` (so pip doesn't pull onnxruntime back in) and removes it with `pip uninstall` of the packages not in `requirements.lock`. Checked on Linux with Python 3.10, 3.13, 3.14 and 3.15. Recordings are transcribed one at a time in a `ProcessPoolExecutor(1, spawn)` (stt_worker.py, `os.nice(10)` / below-normal priority), queued by Status (`waiting`, rebuilt after a restart); `VoiceService._fill` reads the transcript (voice_parse) into the row with `Recorder.voice_fill` (one undo step; flags in the Voice column), never over a cell typed since the press (the press's row is kept as `draft` in the recording's `.json`). `Recorder.edit` clears the flags of the columns it's given (Enter on an unchanged cell goes to `POST /api/tab/{tab}/validate`).
- `SPYHOP_FAKE_STT=<file.json>` (tests only): the engine counts as installed and the worker returns canned text, `{"<part of the file name>": "text", "*": ""}`. `SPYHOP_HF_BASE=<url>` downloads models from another server (uitest/fake_hf.py). `SPYHOP_TEST_WHISPER_MODEL=<model folder>` and `SPYHOP_TEST_WHISPER_WAV=<clip>` run the one test with the real engine (skipped otherwise).
- Voice recording needs sounddevice (PortAudio) and soundfile (libsndfile, with numpy), in the lock like the rest; on Linux PortAudio is a system package (`libportaudio2`). Without them Spyhop runs, and Settings → Audio says what's missing. Recordings rows are Spyhop's own (`Recorder.system_add`/`system_update`, no undo entries); `Recorder.voice_links()` keeps their Row/Status in step after any change to Sightings, Effort or Events.
- `SPYHOP_FAKE_BATTERY` (tests only) makes Spyhop read the battery from a JSON file, `{"percent": 15, "plugged": false}` or `null` (no battery), every 2 s.
- The interface was tested with Playwright walkthroughs during development. Those scripts aren't in the repository, except `tests/ui_marker_positions.js`.
