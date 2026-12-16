# Templates

A **template** is your team's data collection in one small file, so every computer records the same way: what Spyhop's **Template** tab holds (0.95). It holds:

- the drop-down lists (species, event types, behaviors, cues, crew, effort, visibility, weather, and lists of your own) and the reticles
- the tables: Sightings', Effort's, the Log's and Audio's columns as your team keeps them, and your own tables (Events, Drones, Photos…). Lists of your own carry their columns (in tables.json) and entries (0.103: each list's own CSV file, e.g. whale_catalog.csv): a catalog put into the Whale catalog list (the Matching preset's) travels in the templates you save, so keep those to your team and out of public repositories. The Images table (0.101) is Spyhop's own: whether it's used, and how images are kept, are each computer's settings, not the template's
- the data settings: track point interval, magnetic variation, altitude unit, links to resights
- the team's protocol: the rules checked by the Error check, the rules for combining resights, whether the survey monitored every species shown, the export tools' settings (`narwc_export`), and the keyboard shortcuts
- and, if you choose, waypoints, routes and overlays

**No settings.** Since 0.95 a template carries none of a computer's settings: units, clock, bearings, the default observer altitude, the Log tab, audio and voice, reminders, keep awake, the raw NMEA log, the map display, the GPS / NMEA inputs, map feeds and online overlays are each computer's own (`spyhop-local.json`), so anyone can change them without changing the data or the template. An older template's settings, map display, inputs and map feeds are left out when it's used. (Saved reports were the computer's own in 0.95 only; since 0.96 they're in the template again.)

A computer can also switch between templates, for example a vessel crew's and an aerial crew's.

## Two parts: data and protocol

A template has two parts, which follow different rules:

| Part | What's in it | During a survey |
|---|---|---|
| **Data** | The drop-down lists (species, event types, behaviors, cues, crew, effort, visibility, weather, reticles), the tables and your own lists (`tables.json`, 0.65; 0.103: each own list's entries in `<key>.csv`) and the data settings (`mag_variation`, `tracking_interval`, `altitude_unit`, 0.95 `link_resights`, and 0.96 `all_species` and `export_tools`): what recorded values mean and how they are worked out, and how the survey is to be exported. Edited in Template → Configuration, Dropdowns, Tables and Resights. | **Locked** while a survey is open (0.92; before, until its End). Copied into the survey's folder at Start (`<survey>_template.zip`; the survey's tables are read from it), and the only part a survey's copy is compared with. Only the lists' colors, groups and Shown ticks can change. |
| **Protocol** (`prefs`; "preferences" before 0.95) | The **rules** (`rules.csv`), the **checklists** (`checklists.json`; 0.118), the **shortcuts** (`shortcuts.csv`), and the settings `resight_combine` (Template → Resights → Combining resights: `{"species": "idrel", "count": "precise", "calves": "largest", "behaviors": "all", "photos": "highest", "position": "count"}`; see spyhop/combine.py), `narwc_export` (Template → NARWC: the NARWC export's format, options and field mapping; 0.77–0.94 locked), and the **saved reports** (Template → Reports; 0.95 kept them on the computer). `export_tools` (Template → Configuration, locked) switches the NARWC export on: it shows Template → NARWC, and a survey recorded with it is offered the NARWC file in Export Data. | **Can change at any time** in their own tabs. No template can be used or saved while a survey is open (Template → Current is locked until it's closed). |
| *Extras* | Waypoints, routes and overlays, if included. | Only ever added. |

Template → Current shows what would change under these headings. A list change that waits until the survey ends is marked *waits until the survey ends*.

**Every list has Other.** Because lists can't change during a survey, each one has an entry **Other** (and the reticles a placeholder **reticles-Other**, which keeps the reading but works out no distance). Record anything missing from a list as Other, with a note; after the survey, add the right entry to the list and replace Other in those rows. The Error check lists every row that uses Other. Other can't be renamed or removed, and a template list without it gets it added at the end.

Offline charts are not in templates (they are far too big); copy them between computers separately (see the [user guide](USER_GUIDE.md#base-maps-and-offline-charts)). Survey data, file replays, the simulator and the data folder are never in a template either.

Templates are updated by hand: Spyhop never looks for a newer template, or changes anything, until someone presses **Check** or **Select…**.

## Where templates are kept

Templates live in the **`templates` folder in Spyhop's own folder** (Settings → About shows where that is):

| Folder | What it holds |
|---|---|
| `templates/current/` | **The current template**: the lists (`species.csv`, `event_types.csv`, `crew.csv`, `behaviors.csv`, `cues.csv`, `count_precision.csv`, `id_reliability.csv`, `photos.csv`, `effort.csv`, `visibility.csv`, `sea_state.csv`, `cloud.csv`, `weather.csv`, `glare.csv`, `reticles.csv`), `shortcuts.csv`, `rules.csv` and `spyhop-config.json`. It is a template, unzipped: everything you change in the Template tab is saved here. |
| `templates/saved/` | Your templates, `<name>.spyhop-template.zip`, and copies of the ones you got from the web. |
| `templates/backups/` | The current template as it was before each other template was used. |

This computer's own settings, which never go in a template (which GPS / NMEA inputs are in use and which is the primary, file replays and the simulator, the window layout, the last survey details, which survey is open), are in `spyhop-local.json` next to the `templates` folder.

You can edit the files in `templates/current` by hand (keep a copy first), then press **Reload from the file** (under the Template → Dropdowns or Shortcuts editor) or restart Spyhop.

## Managing templates

Templates are managed in **Template → Current**. Spyhop lists every template in `templates/saved`. For each one it shows the latest change, whether it matches the current template, and which template is in use. From the list you can:

- **Select:** see what would change, then use it (a backup is saved first). **Update <name>…** below the list replaces the saved template in use (only that one) with the current template.
- **Update…:** replace the template with the current template, adding your name and what changed to its record of changes.
- **Save as a new template…** (under the list): give it a name, your name and what changed.

Spyhop names the templates it saves **`<name>.spyhop-template.zip`**. They are ordinary zip files of the same files as `templates/current`, so they open in any zip tool. Spyhop also reads a template saved under another name ending in `.zip`.

**Starting a survey:** if the current template isn't saved as a template (or has changed since it was saved), Start New Survey offers to save it first (**Save as a new template…**, or **Update…** the template it came from), or to start without saving. Each survey's details record, behind the scenes, the Spyhop version and the saved template the current template came from, and whether it still matched that template when the survey started.

A team usually keeps its template on the web too, so each computer can get the latest when it has internet (Template → Current → **A template from the web**). The templates published with Spyhop (the NARWC templates) are listed under **Official templates**, from the [spyhop-templates](https://github.com/hansenjohnson/spyhop-templates) repository's `index.json`. Nothing is downloaded until someone presses **Check**. A template is small (usually well under 100 KB), so checking at sea costs very little. Spyhop keeps a copy of each template it gets from the web in the templates folder, so it can be used again offline.

## What's in a template

A template is a zip file (or, on GitHub, a repository or a folder in one) containing:

| File | What it is |
|---|---|
| `spyhop-config.json` | Everything that isn't a table (see below). |
| `species.csv`, `event_types.csv`, `crew.csv`, `behaviors.csv`, `cues.csv`, `count_precision.csv`, `id_reliability.csv`, `photos.csv`, `effort.csv`, `visibility.csv`, `sea_state.csv`, `cloud.csv`, `weather.csv`, `glare.csv`, `reticles.csv` | The drop-down lists (the data part). Each has `name` (the label the tables store) and, as the list needs, `code` (0.75: the code exports use; codes may repeat), `definition`, `value` (visibility in nm, sea state as a number), `group` and `shown` (yes/no: species and behaviors), `scientific_name` (species), `color`, and for effort `status` (on/off) and `code` (what an export writes for the entry; written in, like the other lists' codes, since 0.81). A list's file holds the list in full; one missing from a template leaves that list as it is. |
| `shortcuts.csv` | Keyboard shortcuts. |
| `tables.json` | The custom tables (Template → Tables; the data part, since 0.65): a list of tables, each with `key`, `label`, `file`, `number` (`{"column": "No", "prefix": "drones_"}`: the row-number column, No by default (0.87–0.93: ID), and the prefix shown before a row's number outside its table, drones_1 (the table's key and `_` when it's left out; `""` for none; any characters but spaces, `;`, `,` and `#`). The table and its CSV keep the plain number, or an identifier typed by hand such as `1B`. 0.93 showed a letters-only prefix in the table too; 0.90–0.92 had none), `event` (rows are events: `{"type": "Drone flight"}`, or `{"column": "EventType"}` for a choice column from `event_types`; 0.68), `map` (0.92, event tables: `{"column": true, "default": "1"}` — a Map tick column (`false`: none of its events are on the map) and whether new rows start on the map ("1") or off it ("0"); the defaults when it's left out; 0.93: always at the platform position, so the table records it (0.92 also had `lat`/`lon`)), the standard-column switches (`time`, `position`, `notes`; 0.88: no `heading`, VesHdg is only in Sightings and Effort) and `columns` (each with `key`, `label`, `type`, and as the type needs `options` or `list`, `target` (`sightings` or another table's key) and `where` for links, `unit`, `derive`, `now_button`, `fill` (0.79: `{"instrument": "water_temp"}` on a `float` column: filled from that NMEA reading, in the column's `unit`; see spyhop/fill.py for the readings and units), `required` (shown as Mandatory), `hidden`, `copy`; 0.93: no `skip`). Easiest made in Template → Tables. 0.69: items with `"key": "sightings"`, `"effort"` (0.70.3: also `"events"`, `"recordings"`; an Events column `{"key": "Station", "pulled": true}` shows that column of the event tables; 0.88: no longer added from Template → Tables) and `"builtin": true` change those tables: their `columns` in CSV order, each a built-in column (`key`, `label`, `required`, `"off": true` to switch it off), a watch position (`"position": true`) or a column of the team's own (with a `type`; 0.88: any but a required column can have `"off": true`; a `bool` column holds `yes` or `no`; 0.89: a `derived` column's `derive` is `{"duration": [a, b]}`, `{"since_prev": [columns]}` or `{"position_at": [time column, "lat" or "lon"]}`, the platform's position at that time from the trackline); left out when they're the default. 0.73: also `lists`, the team's own drop-down lists (Template → Dropdowns → + New list), which a choice column names in `list`: `[{"key", "label", "hide", "columns"}]` (0.105: `hide`, `["code", "definition"]` or either, the base columns switched off; 0.102: `columns`, the list's own columns: `[{"key", "label", "type": "text"|"number"|"choice"|"multi", "options", "picker"}]`; 0.103: the entries are in `<key>.csv`, see below; 0.73–0.102 they were `rows` here). 0.102: a `derived` column's `derive` may also be `{"from_list": [choice column, list column key]}` (copied when the entry is chosen) or `{"from_link": [link column, column of the linked row]}`. |
| `<key>.csv` | 0.103: the entries of one of the team's own lists (e.g. `whale_catalog.csv`), named in tables.json's `lists`; the data part. First row: Label, Code, Definition (those not switched off), then the list's columns by their labels (keys also work). |
| `checklists.json` | 0.118: the checklists (Template → Checklists; protocol, so they can change during a survey): `{"checklists": [{key, title, trigger: {on, table?, column?, value?}, mode: soft\|hard, signoff, items: [{id, kind: section\|tick\|note\|check\|reminder, text, level: 0\|1, required, na, action, check?, formats?}]}]}`. 0.119: `check` (kind check): what Spyhop checks itself (gps, template, internet, backups, errors, notes, ended, exported, package); `formats` (action export): the boxes Export Data… ticks (csv, merged, merged_combined, events, gpx, geojson, html, audio, images, audio_backup, narwc). `on`: open, start, effort_on, effort_off, row, value, end, export, close, manual. `action`: a button to a part of Spyhop (crew, dropdowns, tables, settings, inputs, backups, details, qc, replay, summary, export, package). Items keep their `id`, so a survey's record (`<survey>_checklists.csv`) still matches them after the text changes. |
| `rules.csv` | The rules checked by the Error check (Template → Rules; preferences since 0.56, so they can change during a survey). Columns: `on` (yes/no), `table` (sightings, effort, events, or a key of one of the template's tables, e.g. photos; 0.71), `level` (error, warning or info), `if` and `then` (conditions joined by ` AND `, e.g. `EventType is CTD cast`, `Count >= [Calves]`), `message` and `resights` (include or skip). 0.71: a condition's column `@<table>` is the number of that table's rows linking to the row, e.g. `Images is not None` → `@photos >= 1`. |
| `waypoints.csv` | Waypoints (optional). |
| `routes/*.gpx` | Saved routes (optional). |
| `overlays/*` | Imported overlays: GeoJSON, GPX or KML (optional; past surveys shown as overlays are not included). |

The lists, shortcuts and rules stay as CSV files so they can be edited in a spreadsheet. **`spyhop-config.json`** holds the rest:

| Key | What it is |
|---|---|
| `spyhop_template`, `min_spyhop`, `made_with`, `includes` | The template's format, the **oldest Spyhop that can use it**, the version that made it, and which optional parts it has. |
| `identity` | 0.75: the template's name and version, `{"name": "aerial-survey", "version": "1.0", "description": "…"}` (optional; set when saving; 0.86: the name is always the file's name, without `.spyhop-template.zip`, and a copy of a template from the web is saved under it; 0.78: `description`, what the template is for, shown in the list of templates). Using the template makes it the current template's; once the current template differs from the saved one it came from, it's shown as modified. |
| `history` | The record of changes (see below). |
| `settings` | The template's settings: `mag_variation`, `tracking_interval`, `altitude_unit`, `link_resights` (data), `all_species`, `resight_combine`, `narwc_export` (protocol). 0.95: nothing else (an older template's other settings are left out). |
| `recorded_with` | 0.95, only in a survey's own copy (`<survey>_template.zip`): this computer's settings an export needs to read the survey, as they were at its Start (`observer_altitude`, `altitude_source`). |

0.95: no `nmea_inputs`, `map_feeds`, `online_overlays`, `map_display` or `reports` (each computer's own; left out of an older template).

**Only the parts in the template are changed.** For example, a template with only `species.csv` and `crew.csv` changes only those two lists on each computer.

**Lists, tables, rules, shortcuts and the template's settings are replaced.** The lists in a template are species, event types, crew, behaviors, effort, visibility, weather and the rest, and the reticles (how reticle readings are taken: method, binocular magnification and degrees per division, or calibrated marks). Everything in Settings belongs to the computer and is never in a template.

**Waypoints, routes and overlays are only added.** Each computer gets the ones it doesn't have yet. One it already has is kept as it is: a waypoint with the same name (or, unnamed, the same position), a route or overlay file with the same name. Nothing is ever removed, so waypoints marked at sea and a route someone is working on are safe. To replace one with the template's, delete it on that computer first, then use the template again.


**Minimum Spyhop version:** a template names the oldest Spyhop that can use it (0.28.0 at the lowest). A computer with an older Spyhop shows the template with a problem and won't use it until Spyhop is updated (Settings → About → Updates, again by hand).

Other files in the template, such as a README, are listed and left alone.

## The record of changes

Each template keeps a record of its changes, one entry per change: the date, who changed it, what changed, and notes. Spyhop adds an entry each time you save or update a template, and shows the latest changes when someone checks it. The list shows the latest change of every template, and which one this computer is using.

## Making and changing a template

1. Set up one computer the way the team wants: lists and shortcuts (**Template → Dropdowns** and **Template → Shortcuts**), Settings → General, the GPS / NMEA inputs, named for each device (**Settings → Inputs**) and online overlays (**Tools → Overlays**), and the waypoints, routes and overlays to hand out.
2. In **Template → Current**, press **Save as a new template…**, or **Update…** on the template you are changing.
3. Spyhop asks for **your name** and **what you changed** (and, for a new template, its name). It fills in **Parts changed** itself: for a new template, the parts changed since this computer last used or saved a template ("all" if it doesn't know); for an update, the parts that differ from that template.
   - **Also include:** tick **Waypoints**, **Routes** and **Overlays** to put them in the template (all of this computer's, with how many). Updating a template starts with that template's choice; a new template with the last choice made here. Keep **Which online overlays are switched on** ticked to hand out the overlays showing now.
   - **Needs Spyhop version … or newer:** the minimum version (0.28.0 at the lowest, this computer's version at the highest). Raise it when the team should all have updated before using this template.
4. To share it, press **Open the templates folder** (Template → Current) and publish the file as described below. Upload a new version in place of the old one at the same address. In Google Drive, right-click the file → **File information → Manage versions → Upload new version**, so the link stays the same.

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

**A template with any problem isn't used at all.** Problems are parts Spyhop can't read: a list missing its `name` column, a `spyhop-config.json` that isn't valid, or a setting with a mistake (combining rules, export settings). Spyhop names them, and nothing on the computer changes.

**While a survey is open** no template can be used (0.92; 0.57–0.91 while it was active): close the survey first. This keeps the copy of the template saved with each survey exact. After the survey, rows already recorded are never changed by a template; if it removes a list entry that earlier rows use, those rows keep their values, and the Error check flags them as "not in the list".

## Undoing it

Each backup is itself a template. The latest backups are listed under **Backups**; press **Restore…** on one, then **Restore**. **Open the backups folder** shows them all.

Backups always hold the current template and the computer's waypoints, routes and overlays. Restoring the backup made just before a template was used also **removes the waypoints, routes and overlays that template added** (the list shows them as *Will be removed*), and puts the template's settings back.

## Changes between versions

Until Spyhop 1.0, templates, settings and Spyhop's folders may change between versions without being converted.
