# Templates

A **template** is your team's Spyhop settings in one small file, so every computer can be set up to record the same way. It holds:

- the drop-down lists (species, event types, behaviors, cues, crew, effort, visibility, weather, and lists of your own) and the reticles, and the keyboard shortcuts
- the tables: Sightings', Effort's, Events' and Audio's columns as your team keeps them, and your own tables (Events, Drones, Photos…)
- the rules checked by the Error check
- the map display (marker shapes and colors, track styles, text sizes)
- the saved reports (Tools → Reports)
- the shared settings (clock, units, track point interval, magnetic variation, keep awake, raw NMEA log…) and the named GPS / NMEA inputs (serial, UDP, TCP, gpsd, and SPOT / inReach tracker feeds without their passwords)
- the map feeds and which online overlays are switched on
- and, if you choose, waypoints, routes and overlays

A computer can also switch between templates, for example a vessel crew's and an aerial crew's.

## Two parts: data and preferences

A template has two parts, which follow different rules:

| Part | What's in it | During a survey |
|---|---|---|
| **Data** | The drop-down lists (species, event types, behaviors, cues, crew, effort, visibility, weather, reticles), the tables and your own lists (`tables.json`, 0.65) and the data settings (magnetic variation, track point interval, altitude unit (set in Settings → General) and whether all species were watched for (0.78), and since 0.77 an export tool's settings: `narwc_export`, the format, options and field mapping of Tools → NARWC; a template that has them shows that tool): what recorded values mean and how they are worked out. Edited in Spyhop's **Templates** tab (0.67). | **Fixed** while a survey is open (0.92; before, until its End). Copied into the survey's folder at Start (`<survey>_template.zip`; the survey's tables are read from it), and the only part a survey's copy is compared with. Only the lists' **colors** can change. |
| **Preferences** | Shortcuts, the **rules** (0.56), the **saved reports** (0.67; part of the data before), map display, the other shared settings (lat/lon format, clock, bearing reference, distance unit, the reminders (Tools → Reminders) and battery warning, voice recording (how recordings start and stop, the format, beeps, the whole-survey backup, the scripts, and for speech to text the unsure values, extra words and cutting low rumble; never the microphone, the speech-to-text engine or its models), keep awake, raw NMEA log, the Log tab and audio recording on or off (0.80), automatic error check, navigation), the named GPS / NMEA inputs (serial, UDP, TCP, gpsd; which a computer uses, and its primary, stay its own choice), map feeds and online overlays. | **Can change at any time** in their own tabs. Since 0.57 no template can be used or saved during a survey (Survey → Templates is greyed out until it ends). |
| *Extras* | Waypoints, routes and overlays, if included. | Only ever added. |

Survey → Templates shows what would change under these headings. A list change that waits until the survey ends is marked *waits until the survey ends*.

**Every list has Other.** Because lists can't change during a survey, each one has an entry **Other** (and the reticles a placeholder **reticles-Other**, which keeps the reading but works out no distance). Record anything missing from a list as Other, with a note; after the survey, add the right entry to the list and replace Other in those rows. The Error check lists every row that uses Other. Other can't be renamed or removed, and a template list without it gets it added at the end.

Offline charts are not in templates (they are far too big); copy them between computers separately (see the [user guide](USER_GUIDE.md#base-maps-and-offline-charts)). Survey data, file replays, the simulator and the data folder are never in a template either.

Templates are updated by hand: Spyhop never looks for a newer template, or changes anything, until someone presses **Check** or **Select…**.

## Where templates are kept

Templates live in the **`templates` folder in Spyhop's own folder** (Settings → About shows where that is):

| Folder | What it holds |
|---|---|
| `templates/current/` | **The current template**: the lists (`species.csv`, `event_types.csv`, `crew.csv`, `behaviors.csv`, `cues.csv`, `count_precision.csv`, `id_reliability.csv`, `photos.csv`, `effort.csv`, `visibility.csv`, `sea_state.csv`, `cloud.csv`, `weather.csv`, `glare.csv`, `reticles.csv`), `shortcuts.csv`, `rules.csv` and `spyhop-config.json`. It is a template, unzipped: everything you change in Survey → Dropdowns, Shortcuts, Rules, General and Inputs, and in Tools → Reports, is saved here. |
| `templates/saved/` | Your templates, `<name>.spyhop-template.zip`, and copies of the ones you got from the web. |
| `templates/backups/` | The current template as it was before each other template was used. |

This computer's own settings, which never go in a template (which GPS / NMEA inputs are in use and which is the primary, file replays and the simulator, the window layout, the last survey details, which survey is open), are in `spyhop-local.json` next to the `templates` folder.

You can edit the files in `templates/current` by hand (keep a copy first), then press **Reload from the file** (under the Survey → Dropdowns or Shortcuts editor) or restart Spyhop.

## Managing templates

Templates are managed in **Survey → Templates**. Spyhop lists every template in `templates/saved`. For each one it shows the latest change, whether it matches the current template, and which template is in use. From the list you can:

- **Select:** see what would change, then use it (a backup is saved first). **Update <name>…** below the list replaces the saved template in use (only that one) with the current template.
- **Update…:** replace the template with the current template, adding your name and what changed to its record of changes.
- **Save as a new template…** (under the list): give it a name, your name and what changed.

Spyhop names the templates it saves **`<name>.spyhop-template.zip`**. They are ordinary zip files of the same files as `templates/current`, so they open in any zip tool. Spyhop also reads a template saved under another name ending in `.zip`.

**Starting a survey:** if the current template isn't saved as a template (or has changed since it was saved), Start New Survey offers to save it first (**Save as a new template…**, or **Update…** the template it came from), or to start without saving. Each survey's details record, behind the scenes, the Spyhop version and the saved template the current template came from, and whether it still matched that template when the survey started.

A team usually keeps its template on the web too, so each computer can get the latest when it has internet (Survey → Templates → **A template from the web**). The templates published with Spyhop (the NARWC templates) are listed under **Official templates**, from the [spyhop-templates](https://github.com/hansenjohnson/spyhop-templates) repository's `index.json`. Nothing is downloaded until someone presses **Check**. A template is small (usually well under 100 KB), so checking at sea costs very little. Spyhop keeps a copy of each template it gets from the web in the templates folder, so it can be used again offline.

## What's in a template

A template is a zip file (or, on GitHub, a repository or a folder in one) containing:

| File | What it is |
|---|---|
| `spyhop-config.json` | Everything that isn't a table (see below). |
| `species.csv`, `event_types.csv`, `crew.csv`, `behaviors.csv`, `cues.csv`, `count_precision.csv`, `id_reliability.csv`, `photos.csv`, `effort.csv`, `visibility.csv`, `sea_state.csv`, `cloud.csv`, `weather.csv`, `glare.csv`, `reticles.csv` | The drop-down lists (the data part). Each has `name` (the label the tables store) and, as the list needs, `code` (0.75: the code exports use; codes may repeat), `definition`, `value` (visibility in nm, sea state as a number), `group` and `shown` (yes/no: species and behaviors), `scientific_name` (species), `color`, and for effort `status` (on/off) and `code` (what an export writes for the entry; written in, like the other lists' codes, since 0.81). A list's file holds the list in full; one missing from a template leaves that list as it is. |
| `shortcuts.csv` | Keyboard shortcuts. |
| `tables.json` | The custom tables (Survey → Tables; the data part, since 0.65): a list of tables, each with `key`, `label`, `file`, `number` (`{"column": "ID"}`, and optionally `"prefix": "D"`: letters shown before the number, D1, D2…, while the CSV keeps 1, 2…; 0.90–0.92 had no prefix), `event` (rows are events: `{"type": "Drone flight"}`, or `{"column": "EventType"}` for a choice column from `event_types`; 0.68), `map` (0.92, event tables: `{"column": true, "default": "1"}` — a Map tick column (`false`: none of its events are on the map) and whether new rows start on the map ("1") or off it ("0"); the defaults when it's left out; 0.93: always at the platform position, so the table records it (0.92 also had `lat`/`lon`)), the standard-column switches (`time`, `position`, `notes`; 0.88: no `heading`, VesHdg is only in Sightings and Effort) and `columns` (each with `key`, `label`, `type`, and as the type needs `options` or `list`, `target` (`sightings` or another table's key) and `where` for links, `unit`, `derive`, `now_button`, `fill` (0.79: `{"instrument": "water_temp"}` on a `float` column: filled from that NMEA reading, in the column's `unit`; see spyhop/fill.py for the readings and units), `required` (shown as Mandatory), `hidden`, `copy`; 0.93: no `skip`). Easiest made in Survey → Tables. 0.69: items with `"key": "sightings"`, `"effort"` (0.70.3: also `"events"`, `"recordings"`; an Events column `{"key": "Station", "pulled": true}` shows that column of the event tables; 0.88: no longer added from Survey → Tables) and `"builtin": true` change those tables: their `columns` in CSV order, each a built-in column (`key`, `label`, `required`, `"off": true` to switch it off), a watch position (`"position": true`) or a column of the team's own (with a `type`; 0.88: any but a required column can have `"off": true`; a `bool` column holds `yes` or `no`; 0.89: a `derived` column's `derive` is `{"duration": [a, b]}`, `{"since_prev": [columns]}` or `{"position_at": [time column, "lat" or "lon"]}`, the platform's position at that time from the trackline); left out when they're the default. 0.73: also `lists`, the team's own drop-down lists (Survey → Dropdowns → + New list): `[{"key", "label", "rows": [{"name", "code", "definition"}]}]`, which a choice column names in `list`. |
| `rules.csv` | The rules checked by the Error check (Tools → Rules; preferences since 0.56, so they can change during a survey). Columns: `on` (yes/no), `table` (sightings, effort, events, or a key of one of the template's tables, e.g. photos; 0.71), `level` (error, warning or info), `if` and `then` (conditions joined by ` AND `, e.g. `EventType is CTD cast`, `Count >= [Calves]`), `message` and `resights` (include or skip). 0.71: a condition's column `@<table>` is the number of that table's rows linking to the row, e.g. `Images is not None` → `@photos >= 1`. |
| `waypoints.csv` | Waypoints (optional). |
| `routes/*.gpx` | Saved routes (optional). |
| `overlays/*` | Imported overlays: GeoJSON, GPX or KML (optional; past surveys shown as overlays are not included). |

The lists, shortcuts and rules stay as CSV files so they can be edited in a spreadsheet. **`spyhop-config.json`** holds the rest:

| Key | What it is |
|---|---|
| `spyhop_template`, `min_spyhop`, `made_with`, `includes` | The template's format, the **oldest Spyhop that can use it**, the version that made it, and which optional parts it has. |
| `identity` | 0.75: the template's name and version, `{"name": "aerial-survey", "version": "1.0", "description": "…"}` (optional; set when saving; 0.86: the name is always the file's name, without `.spyhop-template.zip`, and a copy of a template from the web is saved under it; 0.78: `description`, what the template is for, shown in the list of templates). Using the template makes it the current template's; once the current template differs from the saved one it came from, it's shown as modified. |
| `history` | The record of changes (see below). |
| `settings` | The shared settings. |
| `nmea_inputs` | The GPS / NMEA inputs (serial, UDP, TCP, gpsd, SPOT feeds, inReach MapShare feeds), each with its name, without which are in use, and without tracker passwords (each computer keeps its own). |
| `map_feeds` | Each map feed's name, address, color and refresh time. The feed's data isn't stored: each computer downloads it. |
| `online_overlays` | Which online overlays to switch on, and the radar opacity and hide-stopped setting. |
| `map_display` | The map display. |
| `reports` | The saved reports, by file name. |

**Only the parts in the template are changed.** For example, a template with only `species.csv` and `crew.csv` changes only those two lists on each computer.

**Lists, shortcuts, map display and settings are replaced.** The shared settings are: lat/lon format, clock (time zone), bearing reference, distance unit, magnetic variation, track point interval, the reminders (Weather and your own, Tools → Reminders) and the battery warning, keep the computer awake and the screen on, the raw NMEA log (on/off and time stamps), the Log tab (`event_log`: auto, show or hide), the resight combining rules (`resight_combine`, Tools → Resights → Combining resights: `{"species": "idrel", "count": "precise", "calves": "largest", "behaviors": "all", "photos": "highest", "position": "count"}`; see spyhop/combine.py) and audio recording (`audio`: true or false; off hides Settings → Audio, the Audio table and Entry → Voice). The lists in a template are species, event types, crew, behaviors, effort, visibility, weather and the reticles (how reticle readings are taken: method, binocular magnification and degrees per division, or calibrated marks), plus the shortcuts. The template's GPS / NMEA inputs (serial, UDP, TCP, gpsd, each named for its device) replace this computer's; **which are in use, the primary and secondaries, and which show on the map stay this computer's choice**, matched by name, and an input new to the computer comes in not in use (unless none would be). An input set as **external** (a drone, a buoy, another vessel) stays external on every computer. File replays and the simulator stay as they are. Everything else in Settings (the data folder, the view and split, follow vessel, the browsing cache…) belongs to the computer and is never in a template.

**Saved reports go as a set.** If the template has saved reports, each computer ends up with exactly those reports: any others of its own are removed. A template with no saved reports leaves each computer's reports alone.

**Map feeds, waypoints, routes and overlays are only added.** Each computer gets the ones it doesn't have yet. One it already has is kept as it is: a map feed with the same address, a waypoint with the same name (or, unnamed, the same position), a route or overlay file with the same name. Nothing is ever removed, so waypoints marked at sea and a route someone is working on are safe. To replace one with the template's, delete it on that computer first, then use the template again.

**Online overlays** are switched on or off once, when the template is used; after that each computer can switch them as it likes.

**Minimum Spyhop version:** a template names the oldest Spyhop that can use it (0.28.0 at the lowest). A computer with an older Spyhop shows the template with a problem and won't use it until Spyhop is updated (Settings → About → Updates, again by hand).

Other files in the template, such as a README, are listed and left alone.

## The record of changes

Each template keeps a record of its changes, one entry per change: the date, who changed it, what changed, and notes. Spyhop adds an entry each time you save or update a template, and shows the latest changes when someone checks it. The list shows the latest change of every template, and which one this computer is using.

## Making and changing a template

1. Set up one computer the way the team wants: lists and shortcuts (**Survey → Dropdowns** and **Settings → Shortcuts**), Settings → General, the GPS / NMEA inputs, named for each device (**Settings → Inputs**) and online overlays (**Tools → Overlays**), and the waypoints, routes and overlays to hand out.
2. In **Survey → Templates**, press **Save as a new template…**, or **Update…** on the template you are changing.
3. Spyhop asks for **your name** and **what you changed** (and, for a new template, its name). It fills in **Parts changed** itself: for a new template, the parts changed since this computer last used or saved a template ("all" if it doesn't know); for an update, the parts that differ from that template.
   - **Also include:** tick **Waypoints**, **Routes** and **Overlays** to put them in the template (all of this computer's, with how many). Updating a template starts with that template's choice; a new template with the last choice made here. Keep **Which online overlays are switched on** ticked to hand out the overlays showing now.
   - **Needs Spyhop version … or newer:** the minimum version (0.28.0 at the lowest, this computer's version at the highest). Raise it when the team should all have updated before using this template.
4. To share it, press **Open the templates folder** (Survey → Templates) and publish the file as described below. Upload a new version in place of the old one at the same address. In Google Drive, right-click the file → **File information → Manage versions → Upload new version**, so the link stays the same.

Updating a template continues that template's own record of changes. A new template starts from this computer's record (the record of the template it last used).

## Where to put it

Use an address that downloads the template **without signing in**, because Spyhop doesn't sign in to anything:

- **GitHub** (recommended): a public repository holding the files. It keeps a history of every change, and anyone in the team can propose changes.
  - Paste the repository's address (`https://github.com/your-team/spyhop-template`), or a folder in it (`https://github.com/your-team/templates/tree/main/aerial`).
  - Spyhop downloads the latest version of the default branch, or of the branch named in the address.
- **A zip on GitHub:** commit the template's zip to a repository and paste the address of its page on GitHub. Spyhop downloads just that file. You can also attach the zip to a GitHub release and paste its download link.
- **Dropbox:** share the zip file (or the template folder) with "Anyone with the link", and paste that link. Spyhop turns it into a direct download.
- **Google Drive:** upload the **zip** (Drive can't download a folder from a link), share it with "Anyone with the link", and paste that link.
- **A website:** any `https://…/something.zip`.

SharePoint and OneDrive links within an organization usually require signing in, so they don't work here. Partners outside your organization also can't open them.

You can also type the **path of a zip or folder on this computer**, such as a template on a USB stick. Simpler still, copy the file into `templates/saved`: it then appears in the list (press **Refresh**).

## Using a template

1. Press **Select** on a template in the list. For the team's template on the web, paste its address once under **A template from the web** (Spyhop remembers it) and press **Check**; for an official template, press **Check** beside it under **Official templates**.
2. Spyhop lists what would happen to each part of the template: new, changed, same, removed, or *already here — this computer's is kept*, with row counts and the settings that would change (e.g. *Clock: local → UTC*). It also shows the minimum Spyhop version, which online overlays it switches on, the template's recent changes and any problems.
3. Leave **Save a backup of the current template first** ticked. Backups go in `templates/backups`.
4. Press **Use it** (or **Pull it** for a template from the web). The template's files replace the ones in `templates/current`, and the new lists, shortcuts, settings and inputs are used straight away, with no need to restart. A template from the web is also saved in `templates/saved`, replacing an older copy with the same name.

**A template with any problem isn't used at all.** Problems are parts Spyhop can't read: a list missing its `name` column, a `spyhop-config.json` that isn't valid, or a saved report with a mistake. Spyhop names them, and nothing on the computer changes.

**During a survey:** a template can be used only if it changes nothing that defines or works out the data: the lists (species, event types, crew, behaviors, visibility, weather, reticles), the track point interval and trackline-break settings, and the magnetic variation. One that would change any of them is refused until the survey ends; shortcuts, map display, reports and display settings can be changed by a template at any time. This keeps the copy of the template saved with each survey exact. After the survey, rows already recorded are never changed by a template; if it removes a list entry that earlier rows use, those rows keep their values, and the Error check flags them as "not in the list".

## Undoing it

Each backup is itself a template. The latest backups are listed under **Backups**; press **Restore…** on one, then **Restore**. **Open the backups folder** shows them all.

Backups always hold the computer's waypoints, routes, overlays, settings and saved reports (even when there are none, so restoring removes reports a template added). Restoring the backup made just before a template was used also **removes the map feeds, waypoints, routes and overlays that template added** (the list shows them as *Will be removed*), and puts the settings back.

## Changes between versions

Until Spyhop 1.0, templates, settings and Spyhop's folders may change between versions without being converted.
