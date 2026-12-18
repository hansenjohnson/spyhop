# Changelog

Spyhop's version is set in `spyhop/__init__.py` and shown in the status bar, the window title, Survey → About, the Terminal window, the diagnostic logs and exports.

The numbers are MAJOR.MINOR.PATCH. MINOR goes up for new features and PATCH for fixes only. Version 1.0.0 will be the first release used on real surveys. After that, MAJOR goes up only when the data files change in a way older versions can't read.

Earlier builds had no version numbers; the entries for 0.1–0.4 were reconstructed afterwards.

## 0.124.0 — 2026-12-18

- **Export folders:** an Export Data zip puts the separate CSV files in `separate_csv/`, the NARWC file and its report in `narwc_export/`, and saved reports in `reports/`. The merged CSVs, events CSV, GPX, GeoJSON and the summary stay at its top level, and a single file is still saved on its own.
- **Waypoints aren't exported by default:** Export Data has a **Waypoints** box (off to start with). Ticked, they're added to the separate CSVs, GPX and GeoJSON, or saved on their own as a CSV.
- Export Data's NARWC option reads **NARWC Sightings and Effort Database file**.
- **HTML summary:**
  - lines through resights are drawn as the replay reaches them;
  - the map starts on **Esri Ocean** (the offline coastline without internet);
  - the **Events** layer starts off;
  - click the track for the effort of that stretch (from, to, its Effort row);
  - **North Atlantic right whale sightings** shows 0 calves rather than a blank.
- **Replay timeline** (Replay Survey and the HTML summary): sightings and events are marked in their map shapes, not only colors, with **Sightings** and **Events** labels beside them.

## 0.123.0 — 2026-12-18

- **Delete a checklist that was started or finished:** Tools → Checklists has **Delete** beside each one gone through (after asking; no Undo). A checklist keeps the items it started with, which is why editing it during a survey seemed to work only partly: delete the started one, and the next time it comes up it starts from the edited checklist. Only this computer and phones or tablets with Full access can delete.
- **Wording:** **Review** (was *Go through it*) and **Continue** (was *Carry on*) in Tools → Checklists; **Continue saving** (was *Carry on saving*) in Settings → Backups; "click" for buttons throughout (was "press"; keys are still pressed).

## 0.122.0 — 2026-12-17

- **Images on the map:** an image's **Map** tick now shows it. Map is off for a new image; tick it, and the image shows on the map (the Images layer comes on).
- **Link, edited in its cell:** Audio's and Images' **Row** column is now **Link**. Edit it like any cell: pick a row from the list, type its name (Sighting 12, biopsy_3, or a sighting's number), or clear it to unlink. A device links only to rows of the tables it may edit.
- **Audio table:** the **Table** column (For) is no longer shown (Link says it). A template saved before 0.114 no longer shows the old **Alt** column. To get the new headings (Duration (s), Link) in a template that saved the old ones, press Template → Tables → Audio (and Images) → **Restore defaults**.
- **Panels open from ⓘ:** a click on an Audio or Images row only selects it. The **ⓘ** by its number opens its panel, which then follows the row you select.
- **No "Entries without a code" warning:** it was wrong for lists whose entries are their own codes (the whale catalog), and an export that needs codes says what it left out.

## 0.121.0 — 2026-12-16

- **Fixed: Survey notes looked empty after clicking away.** They were saved, but the box showed nothing once Survey → Current was drawn again. The same went for every multi-line box Spyhop draws.
- **Error check → Fix numbers its Effort rows:** the ERROR row (and the row after it) get the next EffNo, as Add row and Insert row do, rather than none. EffNo identifies a row (like SigNo); it isn't its place in time, so an inserted row's number can be higher than the rows after it.
- **No Low data / No data pill** in the status bar: Internet use is in Settings → General, and what it stops says so where it matters.

## 0.120.0 — 2026-12-16

- **An open checklist is a floating panel**, not a window that blocks Spyhop: the map, the tables and the tabs stay usable while you work through it, and its buttons (Crew list, Error check, Export Data…) open their part of Spyhop beside it.
  - Drag it by its title and resize it from its corner: its place and size are kept on this computer (lower right at first).
  - **–** folds it into a chip in the status bar (*Before a survey · 9 of 17*); click the chip to open it again. Several can be open: one in the panel, the others as chips. **✕** closes it (finish later).
  - Before Start New Survey…, Export Data… or Close Survey, the survey details (or the export, or closing) follow when you press **Continue** in the panel.
  - A checklist shown by a row (Effort, an event, a value) opens at once, only on the computer, phone or tablet where that row was added. Checklists are never shown on other shared devices.
  - On a phone it's a sheet over the bottom of the screen.

## 0.119.1 — 2026-12-16

- **Fixed: a checklist before Start New Survey… could keep asking.** A finished checklist (required items ticked or N/A, and signed off) now lets Start New Survey… go on, also after closing it with Finish later or cancelling the survey details; it no longer starts a blank one each time. The same goes for checklists before Export Data… and Close Survey.
- **Ignoring a checklist:** *Continue … anyway* (when the template doesn't make the checklist strict) goes on, and isn't asked again for that checklist (before the next survey, a new one is).
- The checklist window no longer jumps back to the top every few seconds while Spyhop checks its items, and its buttons stay put under the pointer.

## 0.119.0 — 2026-12-16

- **Checklists, batch 2: items Spyhop checks itself.** A checklist item can be one Spyhop checks: a GPS position coming in, the template in use saved and unchanged, Internet use (shown), backups to a drive working, no errors in the Error check, survey notes written, the survey ended, Export Data… saved, a survey package saved. While the checklist is open each shows how things stand; Spyhop ticks it (as *Spyhop*) as soon as it's true, and it stays ticked.
- **Export Data… from a checklist** can tick the boxes the template chose (Template → Checklists → an item's Export Data… button → Formats…).
- A checklist's buttons do what the checklist says now, also for one started before it changed.
- Spyhop's own checklists use these (GPS, Error check, notes, exported, package). The NARWC template (3.3) now has Spyhop's own checklists; a team's own go in Template → Checklists.

## 0.118.0 — 2026-12-16

- **Checklists** (Template → Checklists, Tools → Checklists): lists of things to do and tick, part of the template's protocol (so every team using it has the same lists, and they can change during a survey).
  - **When each shows:** when Spyhop opens; when Start New Survey… is pressed (before the survey details); the first time Effort goes on; each time Effort goes off; on an event (a row added to a table); when a column is set to a value (an entanglement or darting protocol, say); when End Survey is pressed (once it has ended); when Export Data… or Close Survey is pressed; or only from Tools → Checklists. Any can be gone through from Tools → Checklists.
  - **Items:** sections, ticks, ticks with a note, and reminders (text to read). A tick can be required, allow N/A, be a sub-item, and have a button to a part of Spyhop (Crew list, Settings → Inputs, Error check, Replay Survey, Export Data…).
  - **Signed off** by a name from the Crew list at the bottom of each checklist.
  - **Required items:** by default you can go on with some left (*… anyway*); the template can make a checklist strict (all ticked or N/A, and signed off).
  - **Phones and tablets** with Events or Full access tick them too (each tick says who and when); checklists shown by rows open on the laptop at once and as a note on phones.
  - **Kept with the survey** as `<survey>_checklists.csv` (in packages and Export Data's CSV files); one done before Start New Survey… is saved with the survey when it starts. The Error check warns about required items not ticked.
  - Spyhop's own template has a short *Before a survey* and *After a survey*. The NARWC template (3.2) has the team's.

## 0.117.1 — 2026-12-16

- **Entry → Audio is switched on in Settings → General → Entry tab**, beside Entry → Follow (it was in Settings → Audio). It's greyed while audio recording is off.

## 0.117.0 — 2026-12-16

- **No copies of exports are kept.** Export Data, survey packages, the Summary (HTML and PDF) and reports are saved where you choose and nowhere else: the survey's `exports` folder is gone. Everything can be exported again from the survey's data at any time. Cancel in the Save dialog saves nothing (export again to save it); on another device, or where no Save dialog can be shown, the browser downloads the file. Files are made in a hidden staging folder and removed once saved, downloaded or cancelled, and anything left there is cleared when Spyhop starts. Run Reports always asks for a folder. Old `exports` folders from earlier versions are left as they are (they were never in survey packages): delete them if you like.
- **New rows show:** when rows are added by any route (Entry → Follow, a voice recording, another device…), not only Add row, a table in view scrolls to show the newest one.
- **Entry → Follow → Position…** is easier on a touch screen or a small screen: a **clock face** (tap an hour: a clock bearing, 12 at the bow), **Pick (m)…** with distances from 0 to 500 m in 50 m steps, larger boxes, and the distance in metres to start with.

## 0.116.0 — 2026-12-16

- **Entry → Follow is in the Entry tab again** when the template's follow table is keyed `follow`: 0.115 drew it in that table's pane instead.
- **Settings → General → Entry tab → Entry → Follow** switches it on or off (off by default, kept on this computer); it's greyed until the template has the Follow table. Phones and tablets sharing the survey get it when the laptop has it on.

## 0.115.0 — 2026-12-16

- **The Follow table** (Template → Tables → Follow, replacing the Follows preset) times a followed whale's surfacings, blows and dives: SigNo, **Field ID** (which animal of the sighting), Event (First blow, Blow, Fluke dive, Dive (no flukes), Behavior, End), Behaviors and Obs, with the time and the vessel's position (hidden). **Time up**, **Time down**, **Blows** and Since prev (the blow interval) are worked out from the times, per sighting and Field ID; End stops a follow. Surveys recorded with the old Follows table keep it.
- **Entry → Follow** (whenever the template has the Follow table, on the laptop and on phones or tablets with Events or Full access): big buttons that add a row at the moment of the press, an up/down timer, the last surfacing, **Position…** (saves where the animals are as a resight in Sightings, with bearing, distance, the animal's heading and count) and the latest rows with Undo last.
- **Tools → Summary** has a **Follows** table: per sighting and Field ID, surfacings, blows per surfacing, blow interval, time up, dive time, longest dive and fluke dives.
- In Template → Tables, a worked-out column can be **Surfacing (blows and dives)**: time up, time down or blows, from an event column, per group.
- The guide explains how to read **NMEA 2000** through a converting gateway or Signal K (e.g. a Raspberry Pi with a PiCAN-M board).

## 0.114.0 — 2026-12-15

- **Audio table:** **● Record audio** in its toolbar (like 📷 Take photo in Images) records a note; choose a table in the recorder to make it a row. The Show: All / Not linked buttons are gone. The columns **Len (s)** and **For** are now headed **Duration (s)** and **Table** (the CSV keeps Len and For), and **Alt** is no longer recorded (a survey's existing Audio file is updated when it's opened, with a copy of the original kept, as for any column change).
- **Replay timeline:** sightings are marked above the Effort band and events below it, in their map colors with their numbers; click one to go to it.
- **The HTML summary has the replay timeline too**, under its map: drag the playhead, click a sighting or event, or play it, and the map shows the survey up to that time with the vessel; it opens on the whole survey (and its print and PDF are unchanged).

## 0.113.0 — 2026-12-15

- **Taken by in the add-an-image box:** who took the photo, from the Crew list. Each phone or computer remembers its last choice.
- **Camera time is filled in for photos taken in Spyhop's page.** Phones' browsers often leave the time out of the photo itself; Camera time is then the phone's or tablet's own clock when it was taken (an image file keeps the time written in it). The Error check says when that clock differs from the laptop's by more than two minutes.
- **Error check: "Its time is outside the survey's rows" no longer appears for an image taken during a survey** after its last row. The survey now runs from its first row to its End (or to now while it's under way), counting every table's rows and the trackline; before, only Sightings and Effort rows counted.
- **Shown for your own lists** (Template → Dropdowns), like Species: an entry not shown is left out of the drop-down but is still valid and found by typing, e.g. whales in a catalog presumed dead. Shown ticks can change during a survey. The list's CSV file gets a Shown column (yes or no); a file without one shows every entry.

## 0.112.0 — 2026-12-15

Speed on long surveys and older computers (from the 0.105.0 code review and measuring a 10-hour survey):
- **Opening Spyhop late in a survey is fast again.** The map drew the trackline a point at a time, re-working the whole line for each point: with 10 hours of track at one point a second, the window (and each phone or tablet that connected) was frozen for over a minute, longer on an older computer. It now takes under a second.
- **Entering data in the tables is about twice as quick.** Each change redraws the table, and half of that time went into formatting the times; with 400 sightings, the pause after each entry on a slower computer goes from about 1 s to under half a second.
- **Inserted rows, images and "position at" columns** look up the vessel's position and heading from a copy of the trackline read once, instead of re-reading the whole trackline each time.

## 0.111.0 — 2026-12-15

Small fixes from the 0.105.0 code review (L1, L5, L6, L9):
- **Undo after renumbering** no longer takes an unrelated earlier edit with it. When changing a SightNo (or another number) moved its links and one of the linked cells needed no change, Undo could also revert the last edit in that cell's table.
- **A trackline file with the wrong columns** is still set aside (renamed, nothing deleted), and now a message says so; the track used to vanish from the map without a word.
- **Rows with more values than columns** (a stray comma, often from editing a survey file in a spreadsheet): a message says how many, and a copy of the file as it was is kept, since the extra values are left out.
- **Background work that fails** (backups, trackers, feeds) is now always written to the log; only a window closing mid-update is left out.

## 0.110.0 — 2026-12-14

From the 0.105.0 code review (H2, H3, H4, H5):
- **Undo is per person.** Undo and Redo on a phone or tablet reach only that device's own changes, and the laptop's reach only the laptop's (all its windows together). If someone else has changed that row since, Undo says who and changes nothing. A change by one person no longer throws away another's Redo, unless it was to the same row.
- **GPS / NMEA inputs read only the sentence types Spyhop knows.** Any other type is counted as "other" (it was one count per type, and a few odd sentences could call Spyhop's own functions or stop an input). A sentence that can't be read never stops its input.
- **Settings survive a power cut while saving.** Each settings file is written to the disk before it replaces the old one, and the previous version is kept. A damaged file is set aside and the previous copy used, with a message (they went back to their defaults without a word).
- **Sharing PIN:** after 10 wrong PINs a device is locked out for 15 minutes; guesses sent at the same time now each wait longer. The PIN stays optional. The guide says plainly that sharing is for a trusted network only and isn't encrypted.

## 0.109.0 — 2026-12-14

Packaging from the 0.105.0 code review (C3):
- The Python package description (`pyproject.toml`) now includes every part of Spyhop (the NARWC export was left out) and all of the web page's files. Spyhop is still run from its own folder, not installed with pip; a test builds the package and checks nothing is missing.
- If the user guide or the changelog file is missing from Spyhop's folder, its page says so and how to get it back (it was blank).

## 0.108.0 — 2026-12-14

Survey packages and backups from the 0.105.0 code review (C2):
- **A package or backup is the survey at one moment.** Its tables are copied when you press Save (or the backup starts) and written from that copy, so a sighting entered while it's being saved can no longer make it fail to open ("doesn't match its checksum"); the entry goes into the next backup. Export Data works the same way.
- **Each package and backup is checked once written** (every file there, the tables matching their checksums). One that fails is removed and Spyhop says so in a passing message; the next backup tries again.
- Two saves of one table at the same moment no longer share a temporary file.

## 0.107.0 — 2026-12-14

Security fixes from the 0.105.0 code review (C1, H1):
- **Spyhop's laptop window takes requests only from its own pages on this computer.** A web page from another site open in a browser on the laptop can no longer change data or settings, start an update or uninstall Spyhop, or (through a site name pointed at this computer) read the survey. Requests that change something carry a header only Spyhop's pages send; refused requests are logged.
- **Updates and reinstalls find their download themselves** (from GitHub), never from what the window sends; if GitHub now offers a different version than the window showed, nothing is installed.
- **Uninstall and Reinstall need a one-time code** the laptop gives the confirmation window (one use, 10 minutes); deleting survey data still needs DELETE typed.
- **`--host` accepts only this computer** (127.0.0.1, localhost, ::1). Other devices connect through Settings → Sharing (or `--viewers`).

## 0.106.0 — 2026-12-14

- Phones and tablets: the **Lost connection** banner is at the bottom of the screen and lets taps through (it covered the status bar, so **View only** couldn't be tapped while the connection was down).
- A tap that does nothing on a phone or tablet **says why**: view only (and how to ask for data entry), not connected to the laptop, or not part of the device's access (or the control's own reason, such as a survey being open).
- A phone's or tablet's **page errors and blocked changes go to the laptop's log**, with the device's name, browser and address (at most 20 reports a minute each), so Save diagnostics… shows what happened on the device.
- User guide: what to check when a phone can't open the page at all.

## 0.105.0 — 2026-12-14

- **Code and Definition can be switched off** for a list of your own (Template → Dropdowns → the list → **Columns…**): unticked, the column isn't in the list or its CSV file. Switching off a column that has values asks first, and removes them. The Whale catalog list (the Matching preset's) starts with both off, so its file is Label, Name, Sex, Sample need. Lists made before keep both.

## 0.104.0 — 2026-12-14

- **The Links button and panel are gone:** the link chips in the tables show the links (click one to go to its row). Rows with images still have **📷** by their number.

## 0.103.0 — 2026-12-14

- **Lists of your own are CSV files too**, like the other drop-down lists: `<list>.csv` in the current template (e.g. `whale_catalog.csv`), so **Many changes at once?** works for them: **Open** the file in a spreadsheet program, edit it, save it and press **Reload from the file**. Its first row names the columns as Template → Dropdowns shows them (Label, Code, Definition, then the list's own columns such as Name, Sex, Sample need); a column's key works too, in any order and any case. A column the list doesn't have is left out (add it with Columns… first), and a value that isn't one of a column's choices is listed above the list. Locked while a survey is open, like the other lists.
- `tables.json` keeps each list's name and columns; templates carry the lists' CSV files (in their data part). A list's file is removed when the list is deleted.
- Lists of your own made before 0.103 had their entries in `tables.json`: those entries aren't read any more, so add them again (in the list, or in its CSV file).

## 0.102.0 — 2026-12-14

- **Matching** preset (Template → Tables): which known individual was in which sighting, one row per individual: **SigNo** (the selected sighting; a resight links to its first sighting), **Field ID** (from the sighting, kept up to date), **Whale ID** (from the new **Whale catalog** list), **Name**, **Sex** and **Sample need** (copied from the catalog when the Whale ID is chosen), **Confidence**, **Matched by** and Notes. Adding it adds the Whale catalog list to Template → Dropdowns, empty: no catalog comes with Spyhop or its templates.
- **Lists of your own can have columns of their own** (Template → Dropdowns → the list → **Columns…**): text, a number, one choice or several choices, each optionally shown beside the label in the tables' drop-down (and found by typing). Their values are typed in the list like its other columns.
- A **Calculated** column can be **copied from the list entry in** a choice column (copied when the entry is chosen, so later changes to the list don't change rows already recorded) or **from the linked row of** a link column (kept up to date).
- Template → Dropdowns shows a long list's first 200 entries (Find narrows them; *show all* shows the rest). The label column of your own lists is headed **Label**.

## 0.101.0 — 2026-12-13

- **Images** (Settings → General → Images, off by default): photos from a camera, or image files, each a row of the new **Images** table (`<survey>_images.csv`) after Audio. **📷 Take photo** uses the device's camera (on a laptop it chooses an image), **Add files…** adds image files (or drop them on the table), and **📷** in a table's toolbar takes a photo of the selected row. A short box asks for a caption and the row the image shows (Settings → Images can skip it).
  - The image is kept in the survey's `images/` folder, as a 2560 or 1600 px JPEG or the original file (Settings → Images), with a thumbnail and a file of its details (its EXIF and where it came from).
  - Its time and position: a photo is taken now, at the vessel's position; an image file takes the time it was taken (its EXIF time, or the file's date, which the Error check flags) and the vessel's position then, from the trackline.
  - The table shows thumbnails; a row's panel has the image, **Go to its row**, **Change link…**, **Open full size** (← → through the images), **Download** and **Delete**. Rows with images have **📷** by their number, and the Links panel lists them. Deleting an image moves its file to `images/deleted/`; Undo brings it back.
  - Phones and tablets with **Events** or **Full** data entry can take photos too (linked only to rows they can edit). Images wait on the device until the laptop has them: **📷 N to send** in the status bar.
  - The map has an **Images** layer (off to start with), the Summary counts them by table, the rules can count a row's images (`@images`), and the Error check looks for missing files, images whose row was deleted, and times far from the camera's or outside the survey.
  - Images go into **Export Data** (Images (files)), **survey packages** and **backups** unless you leave them out. Settings → Images shows how much space they take and warns when the disk is getting full.
- Shortcut action `image`: a photo of the selected row.

## 0.100.0 — 2026-12-13

- **Replay Survey** (Survey → Current, for an ended survey): plays the survey back on the map for reviewing it. A bar under the map has the playhead, play/pause, back to the start, speeds of 1×, 10×, 60× and 300×, the time, and the Effort along the survey; the playhead can be dragged. The map draws only what was recorded up to the playhead (the trackline, sightings, events, audio, the survey start and end), with the vessel where it was then. The tables and the status bar are unchanged, and edits show on the map at once. To replay a saved survey, open it first.

## 0.99.0 — 2026-12-12

Tests only; Spyhop itself is unchanged.

- **Unit tests reviewed.** A check with planted bugs showed they catch mistakes in the calculations and data handling (7 of 9), and missed two: those are now covered (a clock bearing from a point picked on the map; the trackline speed limit), as is Save a copy as…. Tests named after a version are named by topic, and assertions that only checked that something removed was gone, or that a default had its current value, are dropped.
- **Walkthroughs folded into 11 area scripts** (layout, surveys, the tables, Dropdowns, Tables, templates, the map, exports, sharing, voice, settings) instead of 53 named after versions; 35 steps that checked removals, labels or defaults are gone. `tests/ui/lib.js` runs each script's parts against a fresh Spyhop; `PART=` runs one. About 20 minutes in all. `tests/ui/README.md` says what belongs in a walkthrough.
- `tests/ui_marker_positions.js`, a leftover measuring script, removed.

## 0.98.0 — 2026-12-11

- **New defaults:** Seascape depths (feet) is the base map and the Links panel is shown, both now remembered by this computer (Spyhop's settings) instead of the browser, so a new Spyhop starts with them; **Survey start and end** on the map is off; **Move the map to a sighting, event or waypoint selected in its table** is off; Settings → Inputs lists a **GPS simulator** (not in use: tick it to try Spyhop without a GPS).
- **Template → Tables:** a table's standard columns (Time, PlatformLat, PlatformLon, Notes) are listed with its columns, each with the **Hidden** tick; PlatformLat and PlatformLon are hidden by default. The "Position hidden in the table" box is gone.
- **Template → Resights:** no lock message at the top (Links to resights is still greyed out while a survey is open).
- **Saving exports:** after Export Data…, Save Survey Package…, the Summary and a report's export, Spyhop asks where to save a copy with the computer's own Save dialog (it remembers the folder; the file is also kept in the survey's exports folder). The browser's download had put it in Downloads without asking. On another device the browser still downloads it. Windows' file and folder dialogs now open in front of the browser.

## 0.97.0 — 2026-12-11

- **The data folder holds only the surveys** (a folder each), so deleting the folders in it wipes the surveys off a computer. Waypoints moved to `waypoints/waypoints.csv` in Spyhop's folder. Nothing is exported or logged with no survey open: **Export GPX…** in Tools → Routes downloads the file through the browser, the Summary's PDF needs an open survey, and the raw NMEA log records only while a survey is open (in its folder). (Waypoints in an old `data/waypoints.csv` aren't moved: copy the file to `waypoints/` by hand.)
- **Editing a cell no longer resizes the table:** the editor lies over the cell, which keeps its size.
- **Hidden to start with:** Template → Tables has a **Hidden** tick for every column (Sightings, Effort, the Log, Audio and the template's own tables): the column is still recorded but starts hidden in the table. Columns… shows it on a computer; each computer keeps only its own changes from the template's choice, so a change to the template reaches computers that haven't changed that column.

## 0.96.0 — 2026-12-11

- **Template tab, reorganized:** Current · **Online** · **Configuration** · Shortcuts · Dropdowns · Tables · Rules · Resights · **Reports** · **NARWC** (when switched on). **Online** has the official templates and a template from the web (split from Current). **Configuration** (was Data collection) adds **Monitoring all species** and **Export tools** (from Exports and Settings → General). **Reports** moved from Tools. The Exports tab is now **NARWC** (the NARWC export's format and field mapping), shown only when the NARWC export is switched on.
- **Saved reports are in the template again** (its protocol, changeable at any time). 0.95 kept them on the computer.
- **Locked during a survey:** Configuration in full, now including monitoring all species and the export tools switch (both part of the template's data settings).
- **The NARWC file is made with Survey → Current → Export Data…** (**NARWC database file**), offered when the survey was recorded with a template that had the NARWC export switched on; it uses the current Template → NARWC settings and combining rules. Tools → NARWC is gone; Error check's NARWC group follows the same test.
- Section descriptions in Template → Current and Online are behind **?** buttons.
- Templates: narwc 3.1 (the NARWC export switched on in its settings; the starting saved reports).

## 0.95.0 — 2026-12-11

- **A template is the data and the team's protocol, nothing else.** It holds the lists, the tables, the data settings (track point interval, magnetic variation, altitude unit, links to resights), and the protocol: rules, combining resights, monitoring all species, the export tools' settings and the keyboard shortcuts. **Settings are never in a template**: units, clock, bearings, the default observer altitude, the Log tab, audio and voice, reminders, keep awake, the NMEA log, the GPS / NMEA inputs, the map display, saved reports, map feeds and online overlays are each computer's own, so changing them no longer changes (or "modifies") the template. An older template's settings are left out when it's used. (Settings changed on this computer before 0.95 that were in the template start from their defaults.)
- **A Template tab:** Survey · **Template** · Settings · Tools. Template → **Current** (using, saving and sharing templates; was Survey → Templates), **Data collection**, **Dropdowns**, **Tables**, **Rules** (was Tools → Rules), **Resights** (Links to resights, from Settings → General, and Combining resights, from Tools → Resights), **Exports** (Monitoring all species, from Data collection, and the NARWC export's format and field mapping, from Tools → NARWC) and **Shortcuts** (from Settings). Survey has Current and Saved.
- **Locked while a survey is open:** Current, Data collection, Dropdowns, Tables and Links to resights (now locked again: it changes what a link stores), with 🔒 on those tabs only. Rules, Combining resights, Exports (monitoring all species and the NARWC settings, locked before) and Shortcuts can change at any time.
- The NARWC export reads the default observer altitude and the GPS-altitude choice from the survey's own template copy, as they were at its Start.
- Templates: narwc 3.0 (no settings).

## 0.94.0 — 2026-12-11

- **Row identifiers in the template's tables:** the number column is **No** by default, plain in the table (1, 2, 3…, like SigNo and EffNo). Outside the table it's shown with the table's **prefix**: link chips (**drones_1 · 05:55**, without the event type), the Log's No, map labels, the GPX and the events and merged CSVs. The prefix is the table's key and an underscore unless set (any characters but spaces, `;`, `,` and `#`). Identifiers can be typed by hand, e.g. 1B, 2P, 3, 4B; new rows count on from the highest number. The Error check flags one used twice. (0.93: a letters-only prefix shown in the table too.)
- **NA in any cell** a person fills in, whatever its list (Sea state, Glare… too); not in row numbers, links, ticks, times or Effort's watch column. The Error check doesn't flag it.
- **Glare None → Gref NA** (with Gstart and Gend).
- **# in Columns…:** the row's place can be hidden or moved like any other column.
- **One template lock:** the same 🔒 note in Templates, Tables, Dropdowns, Data collection and the NARWC settings, and on the tabs, whether the survey is under way or has ended: *The template is locked while a survey is open: close the survey (Survey → Close Survey…) to change it.* The server refuses with the same words.
- Templates: narwc 2.3 (Events: No, prefix event_).

## 0.93.0 — 2026-12-10

- **Number prefix is back** (Survey → Tables → **Number prefix**): letters shown before a table's numbers (Drones D1, D2…; Acoustics AD, Casts C), in the table, the Log's No, link chips, map labels and the GPX/overlay names. A link can be typed as D1 or 1. The CSV keeps the plain number. (0.90–0.92 had no prefix.)
- **Events on the map, simpler:** an event table's **Map column** and **Map by default** are two checkboxes with the standard columns (no "On the map" heading), and events are always drawn at the platform position: **Map from** is gone. A Map column needs the table's vessel position.
- **No Skip option** for a table's own columns.

## 0.92.0 — 2026-12-10

- **Events on the map, table by table** (Survey → Tables → an event table → **On the map**): a **Map** tick column (included unless unticked; without it the table's events aren't on the map), whether **new rows** start on the map, and **Map from**: the platform position or the table's own latitude and longitude (typed in, or a calculated platform position at a time). A row with no position there isn't drawn (no fallback). The Log shows Map; the map's layers menu keeps one **Events** layer. The GeoJSON, GPX and shared overlays follow the same ticks.
- **The template is locked while a survey is open**, not only while it's active: after End, Data collection, Dropdowns (except colors, groups and Shown), Tables, Templates and an export tool's settings stay locked until the survey is closed, since an open survey keeps the template it was recorded with and the change wouldn't show in it. **Close the survey and use its template…** closes it first.
- **Gref isn't filled in:** it's left for the observer (0.88–0.91 filled in the default bearing reference once Gstart or Gend had a bearing).

## 0.91.0 — 2026-12-08

- **No NARWC template check:** starting a survey no longer lists "NARWC gaps" (e.g. a behavior with no code), and saving Survey → Tables or Dropdowns no longer warns that the template "no longer covers NARWC". The export deals with it: behaviors with no code are left out and listed in the report, and Tools → NARWC → Error check / Export list anything else the file would miss, from the survey's data. The `/api/narwc/template` route and spyhop/narwc/template_check.py are gone.

## 0.90.0 — 2026-12-08

- **# in every table:** the row's place (it renumbers when rows are added or removed, so it counts the rows), followed by the table's own number, which stays with the row: SigNo, **EffNo**, RecNo, or a template table's number column. (0.87–0.89 showed the number column in place of #.)
- **EffNo** numbers the Effort rows and replaces the effort segment (Seg) and its setting.
- **No number prefix** for the template's tables (D1 → 1): the Log shows the Event and its **No**; map labels and overlays say "Drone flight 3".
- **Relative bearings and the GPS course** (shipboard surveys): a warning as a bearing relative to the bow (Ref R or C) is entered when there's no heading sensor (VesHdg is then the GPS course, which can be far from the bow's direction when the vessel is slow or drifting), and an Error check warning for each such sighting.

## 0.89.0 — 2026-12-08

- **Combining resights** (Tools → Resights): one set of rules for making one record of a sighting and its resights, the same for every sighting: Species and IDrel (by default the most reliable ID), Num and Prec (the most precise count), Calves, Behaviors (all), Photos (the highest), and Time and position (with Num). They're used by the NARWC export and the new **Merged CSV file, resights combined**, and are part of the template. The NARWC values chosen sighting by sighting (0.77–0.88) are gone.
- **One FieldID per group of animals:** a FieldID typed on a resight goes to its first sighting and the other resights (and the other way round).
- **PlatformLat / PlatformLon** (were Lat / Lon) in every table, the track and the exports: the platform's position when the row was added, never where a sample or event happened. Waypoints keep Lat / Lon.
- **A calculated platform position** for the template's tables: *Platform position at the time in* a time column (latitude or longitude, from the trackline), e.g. where the ship was at a drone's launch or a drifter's deployment.
- **Tools → Routes:** **Snap points to** a lat/lon grid (1° to 0.001°, 10′ to 0.1′, or a step of your own) for clicked and dragged points, and **Systematic — area**: draw a polygon, set the line direction and spacing, and Spyhop fills it with parallel survey lines.
- **Survey → Dropdowns:** a click on a column's heading sorts the list by it (Shown puts the shown entries first); **Events**, **Crew** and **Reticles** have a Shown tick.
- **Observers is now Crew** (crew.csv), for everyone aboard.
- **No warning for behaviors with no code:** Entries without a code is for one-choice columns only; the NARWC export leaves such behaviors out and lists them in the report.

## 0.88.0 — 2026-12-08

- **One NARWC template:** the format (POP, intermediate or line-transect) is chosen at export. Tools → NARWC → Format suggests one from the survey's data (POP with no Effort entry on a survey line; line-transect when every sighting on a survey line has its bearing and distance; otherwise intermediate) and says why; choose another if you need to. The report gives the format and the reason. The spyhop-templates repository's narwc 2.0 replaces narwc-pop, narwc-intermediate and narwc-line-transect.
- **Entries without a code** (Error check, a warning): a value chosen from a list that has codes, whose entry has none (Other, say), for any list and table. It replaces the NARWC group's "No NARWC code" and "Leg code" checks.
- **No duplicate check for events** (the same event type and ID within 30 s): Photos frames close together were flagged. A sighting entered twice is still found.
- **Survey → Tables:** every column has a Status box (watch positions and custom columns can be switched off too); a Required column's box is ticked and greyed out.
- **The Event log is now the Log** (Survey → Tables, Settings, the data pane); its *+ Column from the event tables* button is gone.
- **Bearing references and units stay blank until a value is entered:** Ref and Unit fill in when Bearing or Dist is typed, AnHRef with AnHead, Gref with Gstart or Gend (from the defaults in Settings, unless you've picked one).
- **VesHdg** (the vessel heading: the heading sensor, else the GPS course) is a column of Sightings and Effort, hidden (show it with Columns…), and no longer in the template's own tables or their CSVs.
- **Yes/no columns** of the template's tables hold **yes** or **no** (no when unticked, not blank).
- **Merged CSV:** no survey notes and no station position (PlatformLat, PlatformLon) on every row; they're in the survey details.
- **Map readout:** the distance from the vessel is in meters within half a nautical mile (when distances are in nm, mi or km).
- **Shared devices** show the columns as the main computer has them (hidden ones too), not their own browser's earlier choice.
- **Fixed: rules couldn't be dragged into order** (since 0.86), and pressing a rule's ⠿ handle opened or closed it.

## 0.87.0 — 2026-12-05

- **Survey → Current:** the buttons (End Survey…, Export Data…, Save Survey Package…) come first, above the survey's times and details.
- **Fixed: a behavior (or other multi-choice entry) with a comma in its name was split in two.** Only a semicolon separates the choices now.
- **The number column takes the place of #** in tables that have one (Sightings' SigNo, the template's own tables): a row keeps its number when others are deleted or inserted, so links to it stay right. Effort and the Event log keep #. A new table's number column is called **ID** (was No).
- **NARWC export report:** the cover sheet details now end with the **Summary** (the survey notes: Survey → Current → Survey notes), and no longer give the altitude units; no Guide line.
- **Survey → Templates:** no Download button for the templates on this computer (Open the templates folder is there for sharing them), and Select lines up in every row.
- **Settings → Backups** recommends an external hard drive for the backup folder.

## 0.86.0 — 2026-12-05

- **Settings → Backups:**
  - **To a drive:** while a survey is active, a copy of it (a survey package) is saved every 5 minutes to 2 hours to a folder you choose, e.g. on an external drive, keeping the latest few, and once more when the survey ends. **Back up now** saves one at once; a missing drive is reported.
  - **Pulled by other devices:** a trusted device (Settings → Sharing) that you allow can copy the open survey over the network.
  - **Pull backups from another Spyhop:** a second computer running Spyhop connects to the main one (which approves it) and pulls backups at an interval you choose, or only when asked, into a folder of its own.
  - **In a browser** on a trusted device: **Download a backup now**, or (Chrome and Edge) save one to a folder at an interval while the page is open.
- **The Entry tab is off by default**; Settings → Audio → *Show the Entry tab* adds it. Its tab is now called **Audio** (was Voice).
- **Color chooser:** one swatch (on the left); a click lists the color names, each with its swatch, in order of hue, with a box to find one by typing. The color picker and the *Color names…* chart are gone.
- **Group** (Species, Behaviors) is typed in, with no list of suggestions.
- **A template has one name, its file's name.** Saving asks for the name once (and the version); a template got from the web is kept under its own name.
- **The Imagery table is now Photos** (Survey → Tables → Add a table from a preset).
- **Rules are a numbered list:** each line has the rule's on/off switch, level, table and, in italics, what it checks; click it to open the details.

## 0.85.0 — 2026-12-05

- **The altitude unit is in Survey → Data collection,** with the other settings that are locked while a survey is under way (it was in Settings → General, 0.82–0.84). Settings → General shows it, with a link.
- **Survey → Templates in three parts:** 1. templates on this computer; 2. **official templates**, listed from the [spyhop-templates](https://github.com/hansenjohnson/spyhop-templates) repository on GitHub (its `index.json`), each with what this computer has of it and *update available* when there's a newer version, and **Check** to see what it would change; 3. a template from the web (your team's own, by address).
- **Saving a changed template offers the next version** (1.0 → 1.1, 2 → 3), which you can change.
- **Fixed: a template got from the web lost its name and version** in the copy kept in the templates folder (since 0.75).

## 0.84.0 — 2026-12-05

- **Settings, one setting a line.** Settings → General (and the other settings panes) now put each setting on a line of its own, its label in one column and its box beside it, instead of a grid that wrapped differently as the pane got wider.
- **Guess the distance unit** is on by default, below 5 → nautical miles and above 5 → meters (exactly 5: the default unit). Its row no longer stays grey after you tick it.
- **Alt in Effort,** filled in from the default observer altitude (or the GPS altitude) for each new row, as in Sightings: the height the observers searched from. The NARWC export takes an aircraft's ALT for Effort and track records from it. Settings → General's *New sightings' Alt from* is now *New rows' Alt from*.
- **The Alt column is an ordinary column** in Sightings and Effort (hide it with Columns…). Settings → General → Altitude column (Automatic shown it only for aerial surveys, so the NARWC templates' Alt seemed to be missing) is gone. During a survey the altitude unit now says why it can't be changed.
- **Survey start and end** is in the map's layers menu, in step with Settings → General → Map display → Trackline (one setting where there were two labels).
- **Survey → Tables → Effort: Copy forward,** per column: whether a new Effort row starts with the row before's value (Area, Vis, the observers… by default; Alt and Notes not).
- **Inserted rows get the vessel heading** (from the rows they're made from, else the heading or course at their time), so relative bearings can be turned into true ones.
- **Effort colors are color names** (green, royalblue…), so the color box's list of names works for them as for Species and Events.
- **Cues:** Blow, Body, Sub, Splash, Breach and Other (the definitions are unchanged).
- **Rules: Effort in force** (`@effort`): a Sightings rule can test the effort at the sighting's time, e.g. *Effort in force is TRANSECT → Bearing isn't blank*.
- **The NARWC data checks are rules.** Tools → NARWC → Error check (and the Error check's NARWC group) now has only the checks of turning the data into the format: labels with no code, leg codes, the aircraft altitude, headings, sightings at a watch change, more than 15 behaviors, resights that differ. The data checks are the NARWC templates' rules. The export's own speed check is gone (the Error check's trackline check finds GPS jumps), and so is its angles warning: a sighting with a bearing and distance has a position, from which the angles can be worked out; narwc-line-transect has a rule for that instead.
- **The NARWC group only shows with Tools → NARWC shown** (Settings → General → Export tools), where Tools → Resights → Combined values is.
- **Removed:** the Error check's *Other placeholders* check (a rule can do it, e.g. *Species is not Other*), and Settings → Inputs → Instrument columns (a reading your team types in is best an ordinary number column in Survey → Tables).
- NARWC templates 1.1 (spyhop-templates): species marker colors (repeating through the long list), the short cue names, the unit guess on, Alt in Effort, color names for Effort, and the line-transect rule.

## 0.83.0 — 2026-12-05

- **Fixed: Error check → Fix didn't hide a GPS glitch with 1 s track points.** The ERROR row it adds goes one second after the last good point, which with 1 s points is the bad point's own second. That point kept its recorded ON, so the trackline was still drawn out to the glitch, and the exported track gave it ON too. An ERROR row now marks a point in its own second.
- **Browser walkthroughs in the repository:** `tests/ui/` (Playwright), with `run_all.sh`, `restart.sh` and a README. Each script's `// Server:` line says how its Spyhop is started. Scripts for parts of Spyhop as they are now (`ui_survey`, `ui_grid`, `ui_templates`, `ui_routes`, `ui_trackline`, `ui_about`) replace the older per-version ones whose screens have since been redesigned.

## 0.82.0 — 2026-12-04

- **Altitude settings back in Settings → General → Altitude and reticles.** The default observer altitude can be changed during a survey again. The **altitude unit** is there now too (from Survey → Data collection). Exports take ALT's unit from it. It's still fixed during a survey, because the Alt values already recorded are in that unit.
- **New sightings' Alt from:** *the default*, or **GPS altitude (NMEA)**. The second uses the GPS's altitude above mean sea level from its GGA sentences, when it's at most 60 s old. It's converted to the altitude unit and the cell is marked ⚙. With no recent reading, the default is used and marked *no reading*. A row added for a past time uses the survey's instrument record. This is meant for aircraft.
- **NMEA:** the GPS altitude is decoded (Tools → Instruments, the survey's instrument record). It can also be used as an Instrument reading column.
- **NARWC export:** with GPS altitude chosen, an aircraft's track and Effort records take ALT from the GPS altitude at their time, else the default. Sightings use their own Alt.

## 0.81.0 — 2026-12-04

- **Effort codes are written in,** like the other lists' codes. The Status is set on its own (Start, End and ERROR are always off effort).
- **Default observer altitude** moved from Settings → General to **Survey → Data collection**. It's now part of the template and fixed during a survey.
- **Species list:** no AphiaID column.
- **Photos list:** Stills is now **Photos**, and Stills + video is now **Photos and video**.
- **Effort:** the optional Block column is now **Area** (the survey area; NARWC exports it as BLOCK).
- **Only calves:** a sighting whose count is all calves is now a note in the Error check, not a warning.
- **Settings panes keep their place:** changing a setting no longer jumps to the top of the page.
- **Export tools:** unticking NARWC in Settings → General now hides Tools → NARWC. Using a NARWC template ticks it.
- **NARWC:**
  - The template check warns when an Effort entry's Status doesn't match its leg code.
  - The export notes a count that's all calves instead of warning.
  - Templates: Num = Calves is a note (a calf on its own); Mother and calf is needed only when there are adults too.

## 0.80.0 — 2026-12-04

- **Audio recording on or off:** Settings → General → **Audio**. Off, nothing is recorded, and Settings → Audio, the Audio table, Entry → Voice and the Record buttons are hidden. It travels with the template. Settings → Voice is now called **Settings → Audio**, like the table.
- **Event log tab:** the setting now travels with the template.
- **Events:** the default template's *Other events* table is now called **Events**, numbered E1, E2…
- **Instrument columns, typed in:** Settings → Inputs → **Instrument columns** lists the template's instrument readings. For each one, choose *From the NMEA inputs* or *Typed in* (for a reading the vessel has on its own display but not on the network). This computer only; it can be changed during a survey.
- **Templates:** the Description column wraps instead of making the list very wide.
- **NARWC export:** IDREL is 9 for vessels, gear, debris and human activities, whatever ID reliability was recorded, and the report says how many were changed.
- **NARWC templates** (spyhop-templates, for Spyhop 0.80):
  - the Event log hidden and audio recording off;
  - the Photos list without Cine, and Stills renamed **Photos** (with **Photos and video**);
  - Rules: an unidentified species needs ID reliability Definite; calves need the behavior Mother and calf, and Mother and calf needs calves (a lone calf, with Num blank, is left alone); travelling animals should have an animal heading (a warning). The rule asking for ID reliability Not recorded on vessels, gear and debris is gone, since the export now handles it.

## 0.79.0 — 2026-12-04

**Columns filled from instruments.**

- **Instrument reading,** a new column type in Survey → Tables (under *From instruments*), for Sightings, Effort and the template's own tables. It's a decimal number that Spyhop fills from the NMEA inputs. Readings: true wind speed and direction, apparent wind speed and angle, water temperature, air temperature, relative humidity, barometric pressure, depth and speed through water. Each column has its own unit (kn, m/s or km/h; °C or °F; hPa or inHg; m or ft).
- **When a row is added,** the cell is filled from the latest reading if it's at most 60 s old. Without one, the cell stays blank and says *no reading*.
- **Rows added for a past time** (Insert row…) are filled from the survey's record of instrument readings near that time, and their *Inserted:* note says so.
- **Typed values are never overwritten.** Filled cells are tinted and marked in the grid, and typing over one removes the mark.
- The default template has no instrument columns.
- **NARWC:** SURFTEMP now comes only from a record's own water-temperature reading (an instrument column on Effort or Sightings). It's never carried forward, and it's no longer in the field mapping. The NARWC templates add a hidden **SST** column on Sightings (they now need Spyhop 0.79).

## 0.78.0 — 2026-12-04

- **Effort list:** its columns are now Label, Status and **Code**. The Code is the leg type (0 off watch, 1 transit, 2 survey line, 3 cross-leg, 4 circling; Leg_ID before) and goes with the Status: off with 0, on with 1–4. Choosing one sets the other.
- **Animal heading is a bearing:** AnHead is now a number of degrees, with its reference in a new **AnHRef** column (M, T, R or C, like Bearing's Ref; it starts at your bearing reference). It can be spoken as a number or a compass point ("heading north east", a true heading). The Animal heading dropdown list is gone. The NARWC export turns the heading into a compass point.
- **Event log:** the Events tab is now called **Event log** (it's made from the event tables). Settings → General → Tables → **Event log tab**: Automatic (shown when the template has two or more event tables), Shown or Hidden.
- **Survey → Data collection:** new **Altitude unit** (feet or meters: the unit of Alt and the default observer altitude, which is now in that unit) and **Survey monitored for all species listed in the species dropdown** (with a ? that explains it). Both are part of the template and fixed during a survey.
- **Effort:** new optional columns **Block** and **Stratum** (off to start with; Survey → Tables).
- **Templates:**
  - The list shows each template's **Description** instead of "Compared with here". The description is a new field in the save dialog, separate from what changed.
  - **Select** replaces "Use this template…". It still shows what would change before anything does.
  - **Update** applies only to the template in use. It's now one button below the list.
- **NARWC export:**
  - It exports only the open survey.
  - The "Aircraft: restricted" option is gone. An aircraft's LEGTYPE is 7 or 9 from the new all-species setting.
  - ALT is in the altitude unit as recorded.
  - BLOCK and STRATUM come from the new Effort columns.
  - ANGLEL, ANGLER and STRIP can be mapped to columns (blank by default).
  - The tool no longer has a Template section (the template check still runs on save and at Start New Survey).
  - The Check button is now **Error check**.
  - **Export** asks where to save the zip (a copy stays in the survey's exports folder).
  - The report no longer has the note about which formats the database accepts.
- **NARWC templates:** now in the **spyhop-templates** repository as `narwc-pop`, `narwc-intermediate` and `narwc-line-transect`, each with a description. Effort entries use leg codes, Transect/Block/Stratum are on for intermediate and line-transect, and there's no animal heading list.

## 0.77.0 — 2026-12-03

**NARWC templates and safeguards.**

- **Survey details:** Platform code, Data source code, ID source code and Contact address are gone (added in 0.75). The database's own codes are given when the data are submitted, outside Spyhop. The NARWC file is now named `<survey>_narwc_<format>.csv`.
- **NARWC templates** (POP, intermediate and line-transect, version 1.0), kept in their own public repository with a README on choosing a format, adapting a template, the practice survey, exporting and submitting. Each has the full NARWC lists, Effort entries with their legs, the NARWC rules (calves fewer than the count, Number unknown with no count, ID reliability Not recorded for vessels and gear, conditions on watch, unidentified species marked Definite) and the export settings.
- **The template check:** can the template still produce a NARWC file? It looks at the columns the field mapping uses (there, switched on, of the right kind), the codes in their dropdowns (present, and in the NARWC guide), each Effort entry's Leg_ID, survey lines for the intermediate and line-transect formats, and the altitude for aircraft. It warns when Survey → Tables or Dropdowns is saved, lists the gaps at Start New Survey before the survey starts, and shows in **Tools → NARWC → Template**. It never blocks.
- **The export settings** (format, options, field mapping) are part of the template's data part: fixed during a survey, like the lists and tables, and kept in the survey's template copy.
- **Error check** has a **NARWC** group with a NARWC template: the export's checks, and sightings whose resights differ.
- **Tools → Resights → Combined values** (with Tools → NARWC): for each sighting whose resights differ, each row's values, the value the export's rules choose, and a choice of another (kept with the survey in `<survey>_consolidated.csv`; the sightings aren't changed). The report says which values were chosen.
- The report notes that the database currently accepts shipboard POP files.
- **Guide:** a short "Collecting data for NARWC" section, pointing to the templates' README.

## 0.76.0 — 2026-12-03

**Tools → NARWC: export a survey for the North Atlantic Right Whale Consortium's Sightings and Effort database.**

- **Hidden until wanted:** Settings → General → **Export tools → NARWC** (this computer only), or a template that carries NARWC export settings, shows **Tools → NARWC**. Nothing else in Spyhop changes.
- **Formats:** POP, intermediate and line-transect, with the guide's variable names in its order, then NOTES (the row's own notes) and no other columns. Column order version 1.
- **What it does:** Effort rows and sightings are all kept; the track is thinned to the first fix in each 30-s block of the clock (settable); labels become the codes in the survey's own dropdowns; LEGTYPE and LEGSTAGE come from the Effort entries' Leg_ID (POP: 0 off watch, separate begin and end records; intermediate and line-transect: survey lines with break off and resume, and LEGSTAGE 6 for a sighting by someone not on watch); Behaviors are split into BEHAV1–15; glare is split by side; headings are true, 360 written as 0; times UTC.
- **Resights** are combined into their first sighting: the most reliable species ID (latest on a tie), the largest count with its precision, the most calves, all the behaviors, the highest photos code; its notes say "[Combined with N resights.]" and add the resights' notes.
- **Field mapping:** where each column comes from, changeable for templates that keep a value under another name. The format, options and mapping are saved with the template.
- **Check** lists missing required values, labels with no code, Effort entries with no Leg_ID, odd speeds, sightings in the same second as a watch change, more than 15 behaviors, calves and counts, combined resights and (line-transect) missing angles, with **Show** to go to the row.
- **Export** saves a zip with the CSV file (named like the database's files, e.g. `2022-01-24-NEA-194.csv`) and a report (HTML and text) in the survey's exports folder. The cover sheet isn't made: the field team writes it, with their own summary of the day; the report lists the survey details it asks for.
- **Command line:** `python -m spyhop.narwc <survey folder> [--format …] [--out …] [--check]` gives the same file.
- **Fix:** the template name and version recorded with a survey were lost when the survey details were saved again.

## 0.75.0 — 2026-12-03

**Coded lists: a label for observers and a code for exports, long lists, and new columns and details.**

- **Every coded list is a drop-down list** in Survey → Dropdowns, with a **label** (what observers see and the tables store), a **code** and a **definition**. New there, instead of being fixed in the code: **Count precision**, **ID reliability**, **Photos**, **Sea state** and **Glare**, plus the new **Cloud** and **Animal heading**.
- **Standard codes** behind readable labels; the defaults are a small set, and a template can bring longer lists.
  - **Species:** today's entries with correct standard codes. Fixes: *Unid. baleen whale* (UNBW is a beaked whale) is now *Unid. rorqual* (UNRO); *Fin/sei whale* is UNFS; *Long-finned pilot whale* is LFPW; *White shark* is WTSH (WHSH is a whale shark); *Vessel sighted* is UNVE; *Marine debris* is DE-U; fishing gear *reported* is FG-U and *recovered* DE-G; *Dead bird* is coded as an unidentified bird (UNBI). Each has a group and a scientific name.
  - **Behaviors:** the same entries with numeric behavior codes (Travel 34, Mill 78, the four feeding behaviors 54…), in groups.
  - **Count precision** (the Prec column, NumConf in the CSV): Exact, ±1 … ±1000, At least, Estimated, Number unknown (was Definite / Probable / Possible / At Least). **ID reliability** adds Not recorded. **Photos** (was Images): None, Stills, Video, Stills + video (no Drone: drone work is in the Drones table).
  - **Visibility:** single values in nautical miles (0.1 to 10+ nm), each with its **value**, which the Error check now uses. **Sea state:** 0 to 7+ in halves, each with its value; a half's code is the next whole number. **Weather** is now precipitation, fog and haze (Clear, Haze, Fog, Drizzle, Rain…), and cloud cover moved to **Cloud**.
  - **Codes may repeat** (several labels, one code); labels must be unique. Typing a code in a cell picks its entry when only one entry has it.
  - The closed lists of conditions and confidence have no Other, and the ones that were fixed (with Cloud and Animal heading) take only their own values.
- **Long lists:** Species and Behaviors have a **Group** (headings in the drop-down) and a **Shown** tick. An entry that isn't shown stays valid and is found by typing its label or code; the Behaviors checklist has **Show all**. Survey → Dropdowns can **find** rows by label, code or group and **show or hide** the ones found. Colors, groups and Shown can change during a survey.
- **Leg_ID** on Effort entries: off watch, transit, survey line, cross-leg or circling, for exports that code the watch and the leg. TRANSECT is a survey line, ON and DIRECTED transit, PHOTO-ID and FOLLOW circling; Start, End and ERROR are always off watch.
- **New columns:** **Cloud** on Effort (on), **Transect** on Effort (the line number; off until switched on in Survey → Tables) and **AnHead** (animal heading) on Sightings (on). Voice understands them ("cloud overcast", "heading north", "transect four", "plus or minus five", "visibility two miles").
- **Survey details:** **Platform code**, **Data source code**, **ID source code** and **Contact address**, for databases that ask for them. They start blank in each new survey and the Error check asks for them.
- **Template name and version:** saving a template can give it a name and version (e.g. *Aerial survey 1.0*), shown in Survey → Templates and recorded with each survey, marked **modified** once the current template differs from the saved one it came from.
- **Reports:** the Dead birds and Gear reports use the new codes.

## 0.74.0 — 2026-12-02

**Internet use: Full, Low data and No data, for metered connections.**

- **Settings → General → Internet use:** this computer's own setting, **Full** by default, with a ? beside each choice.
  - **Low data:** SPOT and inReach trackers and the online overlays (at most hourly) still work; online map tiles show only cached and downloaded areas; weather radar and the online AIS map are off; updates, speech-to-text downloads, map area downloads and templates from a web address ask first.
  - **No data:** Spyhop makes no internet request: online maps cached only, online overlays from their saved copy, radar, AIS, trackers, updates and downloads off.
  - What the mode stops is locked where it's switched on, with a note and a link to the setting; in the map's layers menu radar and AIS show 🔒 (paused if they were on, and back on when the mode allows them). The status bar shows **Low data** or **No data**; click it to change it. The devices sharing the survey follow the laptop.
  - Requests are refused where they would go out, on the laptop, so nothing missed in the window can use data.
- **No update check at start-up:** check in Settings → About → Updates when you want to (before a field season, or for a fix).
- **Guide:** a new *Internet use* section, with how to tell Macs, iPhones and iPads, Windows and Android that a network is metered, and notes on sharing over a ship's Wi-Fi.

## 0.73.2 — 2026-12-01

- **No more yellow rows for links:** selecting a sighting or a row that other rows link to (a drone flight…) no longer tints the linked rows in the other tables and in Events. The link chips in the cells, and the Links panel, show the links; a tinted row looked like an Error check warning and stayed tinted after moving on.

## 0.73.1 — 2026-12-01

**Guide brought up to date, and a code review before the release.**

- **User guide:** the Quick start now walks through the event tables (Other events, Drones, Casts…, the Events tab, Now buttons, linked samples and photos), **voice recording and speech to text**, and **devices that enter data**; Survey → Current / Saved throughout; reports work during a survey (the guide still said they were locked); the folder listing has tables.json, rules.csv and the audio files; record keys in the shortcuts table; the Audio map layer; smaller fixes. README features and steps, and TEMPLATES.md, updated to match.
- **Fixed:** a template that differed from this computer's only in your own drop-down lists was shown as "same" in Survey → Templates (and in the survey's template line); now it's "changed", with the lists named.
- **Fixed (safety):** names and colors from outside Spyhop are no longer read as markup on the map: route and waypoint names (e.g. from an imported GPX), the names of other inputs and tracker devices in their labels, and a marker's color (a waypoint's Color cell, a route's color).
- **Removed** leftover code: the data folder chooser (gone since 0.45), and unused functions, settings and parameters.

## 0.73.0 — 2026-12-01

**Your own drop-down lists, and small fixes.**

- **Your own lists:** Survey → Dropdowns → **+ New list** makes a drop-down list of your team's own (cameras, image codes, tag types…), for the template's tables: choose it in a choice column's **From** menu in Survey → Tables. Each entry has a name, an optional code and a definition; Other is always last. Rename and delete a list beside its name (a list a table uses can't be deleted). They're kept in the template with its tables.
- **Now cells:** Enter or Space on an empty time cell with a Now button gives it the time now; Enter again edits it; an erased time shows the Now button again.
- **Links to resights** moved from Survey → Tables to **Settings → General → Resights**, for every table's links (and no longer fixed during a survey).
- **Tools:** Rules now comes before Error check.
- **Summary map (HTML and PDF):** no OpenStreetMap basemap, and the lines to the sightings go with the Sightings layer (no separate Sighting lines).
- **Exported metadata:** the station position only for a Stationary survey.
- **Audio:** an older survey's `_recordings.csv` is no longer renamed to `_audio.csv` (no compatibility code before 1.0).

## 0.72.0 — 2026-12-01

**Survey holds the template's tabs; Rules in Tools; tidier names.**

- **Survey** now has six tabs: **Current** (the open survey), **Saved** (the saved surveys, with Open Data Folder, Open Survey Package… and Refresh), and the template's **Data collection**, **Dropdowns**, **Tables** and **Templates** (the separate Templates tab is gone; its Saved & shared tab is now Survey → Templates). While a survey is active, the template's tabs carry a 🔒 and the yellow note.
- **Rules** moved from Settings to Tools (after Error check).
- **Dropdowns, Shortcuts, Rules and report columns:** drag a row by its ⠿ handle to move it (or focus the handle and press ↑ / ↓); the ↑ ↓ buttons are gone.
- **Survey → Tables:** a Default column's switch is headed **Status**, and **Allow blanks** (ticked: may be left blank) replaces Mandatory, in every table. The Error check's "Mandatory fields filled" is now **Blank cells**.
- **Imagery:** **Image code** takes several choices (left head, left body, flukes…) in new Imagery tables.
- **Audio:** the voice recordings table is called Audio ("Recordings" could be taken for hydrophone recordings), as is its map layer; its file is `<survey>_audio.csv` (an older survey's `_recordings.csv` is renamed when it opens).
- **Events:** the Table column is gone: click an event's **ID** to go to its row. The table is still in the all-events CSV and the merged CSV. The description above the Events table moved to its tab's tooltip.
- **Shorter names:** the layers menu's **Cursor readout**; **Check** for the Error check's counts in the data tables' header.
- **Fixed:** clicking **Check** right after typing in a settings field sometimes did nothing (the counts were redrawn under the click).

## 0.71.0 — 2026-12-01

**Imagery, and rules on the template's tables.**

- **New Imagery preset** (Templates → Tables), one row per photo pass, many per sighting. Its columns are:
  - time and vessel position (recorded, but hidden in the table until **Columns…** shows them);
  - **SigNo** (filled in from the selected sighting);
  - **Camera** (choices to set to your team's devices), **First frame**, **Last frame**;
  - an optional **Image code** (left head, left body, right head, right body, dorsal and ventral flukes, belly…);
  - **Photographer** and Notes.
- **Position hidden in the table:** a new box in any table's settings keeps the vessel position recorded but hidden.
- **Rules on any table:** Settings → Rules can check the template's own tables too (Imagery, Drones, Casts…). Pick the table beside **New rule for** and press **Add a rule**.
- **Rules can count linked rows:** e.g. if Images is not None, then *Imagery rows linked to it ≥ 1*. A resight and its first sighting share their links, and the Error check points at the sighting's number.
- **Imagery rule offered:** saving a template with Imagery offers to add that rule.
- **Rules follow the template's tables:** they use its relabelled columns and its own tables, and are checked again when the tables change.

## 0.70.3 — 2026-11-30

- **Layers → Cursor readout:** show or hide the map's cursor position, distance and bearing from the vessel, and depth (the scale bar stays).
- **The Links button** is only on tables with link columns (and on Sightings when a table links to sightings), and the Links panel only opens there.
- **Events and Recordings in Templates → Tables:** relabel their columns, and add columns. On Events, a column added shows the column of that name from each event table (e.g. Station, or ID); it's edited in the event's own table and included in the all-events CSV. On Recordings, custom columns are kept in the recordings CSV.

## 0.70.2 — 2026-11-30

- **Transcribing spinner:** while speech to text reads a recording, a spinning *Transcribing 3 · 1 waiting* shows in the status bar (click it for Recordings), and the recording's Status spins.
- **↺ Start over** in the recorder drops what was said so far and keeps recording the same row (a slip). **↺ Record again** on a saved recording (Recordings) deletes it and records its row again: what it filled in that nobody checked is emptied for the new recording; checked or typed values stay.
- **No "Stopped following the vessel" message** when Spyhop opens (or a device connects). An active survey that follows the vessel keeps following it; the ⤢ button still says so when it stops following.
- **Drop-downs:** press and hold a cell to open it (phones and tablets too); slide onto a choice and let go to pick it. With a mouse, press a drop-down cell and drag down.
- **Phones and tablets:** a cell is edited in a bar at the top of the screen, above the keyboard. Drop-down cells show their list under it with no keyboard (⌨ to type instead); **Done** and **✕**.
- **Small screens (a phone upright or on its side):** the pane's tabs, Error check and _ □ share one swipeable row, the toolbar and the status bar are one swipeable row each, and the column help line is left out, so the table keeps its height.
- **Custom tables have no written description** any more (not in the toolbar, not in Templates → Tables); a tab's tooltip says what its rows are and link to.

## 0.70.1 — 2026-11-30

- **Fixed:** a device trusted to enter data couldn't type in cells or open their drop-downs (it said "View only"); only Add row and the Now buttons worked. Cells, drop-downs, link pickers and Yes/no boxes now work in the tables its access covers.
- **Small screens:** the tab bars scroll sideways (swipe, or the mouse wheel), with a faded edge where there are more tabs, and the pane's _ and □ buttons always stay in view. On a phone the tabs get a row of their own under the buttons, and the tab you open is scrolled into view.

## 0.70.0 — 2026-11-30

**Devices that enter data.** Besides watching, a device on the vessel's network can now be trusted to enter data (Settings → Sharing).

- **Asking:** on the device, tap **View only** in the status bar, name it (*Back deck tablet*) and tap **Ask the laptop**.
- **Approving:** the laptop shows a prompt with the device's name; you pick its access and press **Approve**. Requests also wait in Settings → Sharing → *Devices that enter data*.
- **Access levels:**
  - *View only*.
  - *Events:* rows of the template's own tables, such as Other events, Drones, Casts and the sample tables. Good for a tablet on the back deck.
  - *Full:* every data table and waypoints, plus starting and ending the survey, the survey details, the effort toggle and the Error check's fixes. Good for a second laptop on the flying bridge.
- **What stays on the laptop:** settings, templates, inputs, voice recording, sharing, and opening, closing or deleting surveys.
- **Managing devices:** in Settings → Sharing, rename a device, change its access or remove it; the device follows at once. A trusted device doesn't need the PIN. The laptop keeps only a fingerprint of each device's key.
- The device's status bar shows its name and access, and its map menu offers the *Add … here* items its access allows.

## 0.69.1 — 2026-11-30

- **Events tab:** the number column is now called **ID** (O3, D1…), and the separate ID column is gone. Rules can still test the row's own ID (e.g. "CTD casts need an ID"), and the all-events CSV leaves it out.
- **Links to resights are off by default.** A link to a resight is saved as a link to its first sighting, with a message, and the pickers list first sightings only. Switch it on under Templates → Tables: *Links to sightings may point at resights* (part of the template; fixed during a survey).
- **Clearer wording for Sightings and Effort columns.** The **Type** of a column is *Required* (always recorded), *Default* (can be switched off; *Bearing group* and *Glare group* switch together), *Watch position* or *Custom*. The "must be filled in" box is now **Mandatory** everywhere, and the Error check's check is *Mandatory fields filled*. The tables list says *default* or *modified*; *+ Custom column*; *Restore defaults*.
- **Rows per parent** is a menu built from the table's links (One / Many per sighting, per Drones row…).
- **Vessel heading** is no longer a separate option for custom tables: it's kept (hidden) whenever the position is.
- **Error check:** a blank time with a **Now** button (a drone's landing, a drifter's recovery…) is a warning, *Now times filled*.

## 0.69.0 — 2026-11-30

**Sightings and Effort columns can be set for your team** (Templates → Tables, at the top of the list).

- **Always there** columns (Species, Num, Time, the positions, Effort, Notes…) can be renamed; the name is only the label, so the CSVs keep their column names.
- **Built in** columns can be renamed or **switched off**: off, they're left out of the table, the CSV, the merged CSV and the voice script. Bearing, Ref, Dist and Unit go together, and so do Glare, Gstart, Gend and Gref.
- **Watch positions:** Effort's Port, Recorder and Starboard are now a list of the template: add, rename or remove positions. The Error check, the Summary's *Observers on watch*, the merged CSV and voice ("bow J S") follow them.
- **Columns of your own** in Sightings and Effort: text, numbers, choices, yes / no, times and positions.
- **Required** is a box on every column, in Sightings, Effort and your own tables. The Error check lists required cells left blank (now in your own tables too), and voice marks them *not heard*. The defaults are as before.
- Drag the columns to change their order in the CSV; **Back to the built-in columns** undoes the changes to a table.
- A survey keeps the columns it started with (from its copy of the template). Templates without these changes work as before.

## 0.68.0 — 2026-11-29

**Events are made from the tables.** Every event is now a row of one of the template's tables, and the **Events** tab shows them all.

- **New Other events table** (a preset, in the default template): time, position, **Event** (the type, from Event types), **ID** and Notes, numbered O1, O2…, for the events without a table of their own (CTD casts, tags, moorings…). Adding an event (Ctrl/⌘+Shift+V, **Add event here** on the map, Shift+F9) adds an Other events row.
- **Events moves next to Recordings** (after the template's tables, in the same color) and is **read only**. It lists every event of the tables whose rows are events (Other events, Drones, Acoustics, Casts…) in time order, with each table's own numbers (O3, D1, C2) and a **Table** chip. **Go to its row**, the chip or typing in a cell goes to the event's own row, where it is changed or deleted. Event markers can still be dragged on the map, and an event's popup names its row.
- **Tables whose rows are events** (Templates → Tables → *Its rows are events*): *No*, *Yes, all of one type* (Drones → Drone flight) or *Yes, the type is chosen in each row* (a One choice column from Event types, as in Other events). Replaces *Owns an event type*: there are no paired event rows any more, so no "Delete both".
- **Links can point to any of the template's tables**, not only Sightings and Events: Blow, Poop and Biopsy's **Flight** links to a Drones row (chips like `D3 · 10:58 · Drone flight`). Adding one of these presets asks whether to add Drones too or leave the column out.
- **● Record** is in the toolbar of every one of the template's tables, and the recorder's *For* list, the voice scripts and Entry → Voice list them. `record:events` records for Other events; `record:<table key>` records for any table.
- **Export Data → All events in one CSV file** (off by default): the Events tab as `<survey>_events.csv`. The merged CSV gives each event's table (EventTable).
- **Error check:** event problems point at the event's own row.
- Events in a survey are no longer saved in `<survey>_events.csv`; each table has its own file (`<survey>_other_events.csv`, `<survey>_drones.csv`…).
- **Older templates:** add the **Other events** preset (Templates → Tables) to a template made with an earlier version before starting a survey with it. Surveys recorded with earlier versions open without their events.

## 0.67.1 — 2026-11-29

- **Speech into rows:**
  - A value said after a **column's name** now goes to that column: its label or key ("numconf definite", "IDrel probable", "images none"), also with a comma between ("calves, zero", "bearing, ten, relative"). Whisper's "**ID rail**" and "**I.D.**" are read as IDrel.
  - "ID" alone now means IDrel in Sightings, so it no longer puts the next word in FieldID ("field ID HW seven" → FieldID HW7).
  - Definite / probable / possible (and definitely, probably, possibly) go to **NumConf** when said next to the number and to **IDrel** next to the species.
  - "None" after a list column fills None where the list has it.
  - A word that starts a list entry ("cue, body") is taken as a guess.
  - Column names said on their own are no longer offered as unused words.
- **Whisper Small is now the default and recommended model** (Base for slower computers).
- **● Record** next to **Add row** in Sightings, Effort and Events records a new row of that table (**■ Stop** while it records). The status bar no longer has a Record button; it shows the red REC pill only while recording.
- The template's own tables all say **Add row** (what it adds, e.g. the Drone flight event or the selected sighting, is in its tooltip).
- **The recorder now closes after Stop and save.** It stayed open when stopped with its own button.
- **Deleting a recording** also removes its link from the row (and from Undo), so the row no longer shows a ▶.
- **Rebuild from the table's columns** (voice scripts) follows the table's column order on this computer and leaves out columns hidden with Columns….

## 0.67.0 — 2026-11-29

- **New Templates tab** (the utility tabs are now **Survey, Settings, Templates, Tools, Entry**). It holds what changes how data are recorded, and so is fixed during a survey: **Data collection** (the track point interval and magnetic variation, moved from Settings → General), **Dropdowns**, **Tables**, and **Saved & shared** (using, saving and sharing templates, was Settings → Templates). A yellow note over these tabs says when a survey is under way. Everything in Settings can be changed at any time; the clock check stays in Settings → General.
- **Reports can be run, saved and changed during a survey**, and exported with Export Data. They don't change what's recorded, so saved reports are now part of the template's preferences, not its data part.
- **Reminders:** **Weather** (30 min by default) can be renamed, changed, switched off or deleted like any other (**+ Add a reminder** brings it back). A new **Status bar** column chooses which reminders show their countdown at the top of the window: none by default (a due reminder still gives a message and a chime).
- **Custom tables:** the **Flights** preset is now **Drones**. Tables and columns are put in order by dragging their ⠿ handle (no more ↑ ↓). The column types are grouped and renamed in the Type menu (*Calculated* instead of *Worked out*, *Decimal number*, *One choice*, *Several choices*, *Time of day*…).
- **The survey's tables live in its template copy:** a survey no longer keeps a separate `<survey>_tables.json`; its tables are read from `<survey>_template.zip`, the copy of the template it was started with. (Surveys recorded with 0.65–0.66 keep their tables only through that copy too.)
- **Data tabs in colored groups:** Sightings, Effort and Events in blue, the template's own tables in green, Recordings in purple.

## 0.66.0 — 2026-11-29

**Speech to text (offline).** Recordings can now be transcribed on the laptop, without the internet, and what was said is read into the row: species, numbers, bearing, distance, behaviors, conditions, events. Uses OpenAI's Whisper speech recognition (the faster-whisper engine), **not installed by default**.

- **Settings → Voice → Speech to text:** **Install the engine** (about 100 MB, once, with internet) and **download a model**: Tiny, Base, Distil small, Small or Medium (75 MB to 1.5 GB; Base is a good start). **Test speed** times a 10 s clip on this computer. Both can be removed again. Then tick **Transcribe recordings on this computer**.
- Each recording waits its turn and is transcribed in the background (a separate process at low priority, so recording and data entry never wait); optionally only when plugged in or above a battery level. Recordings made before can be transcribed later.
- **Reading values:** lists by name, code or short name (also slightly misheard: "humpback", "right whale", "travelling"); keywords (bearing, distance, Beaufort, visibility, glare, port / recorder / starboard, ID); numbers said many ways ("two seven zero", "two seventy", "half a mile", "two o'clock", "at least five", "no calves"); units and reticles ("two big eyes reticles"); numbers with no keyword go to the script's number columns in order.
- **Checking:** cells from speech are tinted until checked: pale orange (from speech), darker with **?** (a guess, e.g. "about forty"), pale red **not heard** (a required value the script asks for). A **•** on the tab's count. **Enter** on a cell keeps it; editing it checks it too; Undo brings the mark back. Settings → Voice: unsure values as a guess or left empty. Speech never overwrites a value someone typed.
- **The recording's panel:** the transcript, each value read with the words it was heard as, the unused words (**Add to Notes**), **Transcribe** / **Transcribe again**. New statuses: waiting, transcribing, filled, checked, transcribed, no-speech.
- Extra words for the transcriber and **cut low rumble** (wind, engines) are template preferences; the engine, model and when to transcribe are this computer's.
- The transcript is also kept as a `.txt` beside each recording, and in its `.json` with word timings and the values read.

## 0.65.1 — 2026-11-29

- **Voice scripts:** drag a prompt by its ⠿ handle to put it in order (mouse or touch screen; or focus the handle and press ↑ / ↓). The ↑ ↓ buttons are gone.
- **The recording's panel** (beside the Recordings table) now reaches the bottom of the pane; it was cut off below the first rows. The **Links** panel beside a custom table had the same fault, also fixed.
- The recording's panel no longer shows the waveform.

## 0.65.0 — 2026-11-29

**Custom tables (first part).** A template can now have its own data tables besides Sightings, Effort and Events: drone flights, focal follows, CTD casts, samples, anything a team records.

- **New Settings → Tables:** add a table from a preset (**Follows**, **Flights**, **Acoustics**, **Casts**, **Blow**, **Poop**, **Biopsy**) or a blank one, and set its columns: text, numbers, choices (typed in or from a Dropdowns list), yes/no, times (with a **Now** button), lat/lon, links, and worked-out durations. Every problem is listed at once and nothing is saved until it's fixed. Tables can't change during a survey; each survey keeps its own copy.
- Each table is a **tab** after Events (and a divider), with its own CSV, the usual Add / Insert / Delete / Undo / Redo / Columns…, copy-forward and Notes.
- **Links:** link columns hold sighting or event numbers, shown as chips you click to go to the row; a picker lists the rows (resights indented, limited where the table says, e.g. only Drone flight events); a checklist for several. Missing rows are struck through. **Blow for the selected sighting** fills in the sighting. A **Links** panel shows what the row links to and what links to it, and tints the linked rows. Renumbering a sighting or event can update the links.
- **Tables with their own event** (Flights, Acoustics, Casts): a row and its event are added together whichever you add first, are chips to each other (and the event's map popup names the row), and can be deleted together; one Undo restores both.
- **Default event types:** *Drone launched/recovered* is replaced by **Drone flight**, and **Acoustic drifter** is added (a CTD cast was already there).
- Templates carry the tables (`tables.json`, in the data part); comparing templates lists them.

## 0.64.0 — 2026-11-28

**Voice recording (first part: recording).** Press a key, a foot pedal or a button and speak: Spyhop adds the row at the press, with the time, position and heading of that moment, and keeps the audio with it, so the rows can be filled in later while listening. Speech to text comes in a later version.

- **Record keys:** F9 a sighting, F10 effort and conditions, Shift+F9 an event, Shift+F10 a note only (change them in Settings → Shortcuts; a foot pedal sending one of these keys works too). Press again (or Esc) to stop, or hold the key to talk; recordings also stop after a few seconds of quiet. A new press while recording saves it and starts the next. Beeps at the start and the stop.
- **The recorder:** a small window (it never stops you typing) with what it's for (switchable: the row moves), the time, position, heading and effort at the press, the observer, the level, and the table's **script** of what to say. **Discard** removes the recording and its row.
- **New Entry → Voice tab** with big record buttons and the microphone's state; **● Record** in the status bar.
- **New Recordings table** (the data pane's last tab): each recording, its status and the row it made; select one to play it (with its waveform), go to its row, make a row from a note, or delete it. Rows made by a recording have a ▶ to play it. A **Recordings** map layer.
- **New Settings → Voice:** the microphone and a 5-second test, start/stop, pre-roll, longest recording, file format, beeps, the record keys and the scripts.
- **Record the whole survey as a backup** (off by default): 10-minute FLAC files while the survey is active, and **▶ Backup** on any row to hear it from 30 s before.
- **Export** can include the audio (and the backup).
- New packages: sounddevice and soundfile (installed by the start file). **On Linux, also install PortAudio:** `sudo apt install libportaudio2`.

## 0.63.1 — 2026-11-28

- **Map layers:** the lines from the vessel to each sighting now switch on and off with **Sightings** in the layers menu, and the FieldID lines with **Resights** (the lines to and through resights already did).
- **The layers menu has a ✕** at its top right to close it (a click anywhere else or Esc still does).
- **No battery percentage in the status bar** (the computer shows it already). The low-battery and unplugged warnings are unchanged.
- **Larger pane tabs and Error check**, matching the minimize / maximize buttons. Their size is a setting: **Settings → General → Text size → Pane tabs and buttons size** (15 by default).

## 0.63.0 — 2026-11-28

- **Tools → Reminders** (new): the conditions reminder has moved here from Settings → General and is now called **Weather** (every 30 minutes; a new Effort row still starts it again). Add your own reminders, such as **Watch change** or **Visual scan**, each with its interval and when it runs (in a survey, on effort, or always). Tick **Clock** to have one fall due on the clock (on the hour, half hour, quarter hour…) instead of counting from the last time. Due reminders show in the status bar (click one when it's done), with a message and a chime. Reminders travel with the template.
- **Battery warning** (Tools → Reminders → Battery): Spyhop reads the laptop's battery (macOS, Windows, Linux; no extra software) and warns below a level (20 % by default, again every 5 % lower) and when the computer is unplugged. While it runs on battery, the status bar shows **Battery N%**.
- **Settings → General has a table of contents**, like the Guide's: beside the settings in a wide pane, a bar across the top in a narrow one. Its "Reminders and sleep" section is now **Sleep**.
- **The map's layers menu opens only when clicked**, not when the mouse passes over it, so it no longer covers the map by accident. Click elsewhere or press Esc to close it.
- **Turning Routes off in the layers menu hides an activated route** too, and it stays off when the Routes tab is opened or Spyhop restarts (opening the tab used to switch it back on). Adding a waypoint switches it back on.
- **Clock bearings no longer fill themselves in:** typing in the Bearing cell (Ref C) or Gstart/Gend (Gref C) saves what you type, so a degree value isn't turned into an hour. The arrow keys or the mouse still pick an hour.
- **Bigger minimize / maximize buttons** on the panes, outlined, for touch screens and mice.

## 0.62.1 — 2026-11-24

- **The tests on GitHub now run only when started by hand** (Actions → Tests → Run workflow), not on every push and every Monday. They still cover macOS, Windows and Linux with Python 3.10 to 3.15, plus the newest-libraries check. docs/DEVELOPERS.md says when it's worth running them, and how to test a Dependabot pull request's branch.

## 0.62.0 — 2026-11-16

- **Color names guide:** in Settings → Dropdowns, lists with colors (Species, Events, Effort) have a **Color names…** button showing every color name Spyhop understands as a chart of swatches, sorted by hue. Click one to use it for the row whose color box you clicked last (or, with none, to copy its name). The color boxes also suggest the names as you type.
- **Guess the distance unit** (Settings → General → Bearings, distances and time; off unless ticked): when a sighting's Dist is typed without picking its Unit, Spyhop picks the Unit from the number: below 5 → nautical miles, above 10 → meters, in between the default unit. The limits and both units can be changed; a Unit picked on purpose (km, a reticle reading) is left alone. It travels with the template.
- **Notifications appear at the top** of the window, just under the status bar, instead of at the bottom, where they could cover the row being entered.
- **New shortcut actions:** minimize / restore and maximize / restore the **map** and **Survey · Tools · Settings** (Settings → Shortcuts; no keys unless you give them some), like the ones the data tables already had.
- In Settings → Dropdowns, **Revert** is available as soon as anything is changed (it waited for the list to be drawn again).
- README: the screenshot is gone (`docs/screenshot.png` removed), and the text is brought up to date (cues, rules, hidden columns, navigation, templates locked during a survey, internet use).

## 0.61.3 — 2026-11-15

- A test of the Error check's "Positions match the trackline" failed on GitHub's Windows machine, which ran the tests about twice as slowly: its rows were made a second after the only track point (the one at Start), so there was no trackline to check them against. The test now records a track point after its rows. Spyhop itself was fine: it records a track point every second.
- No more warnings about `datetime.utcnow()`, which a future Python will remove (the magnetic variation's date).

## 0.61.2 — 2026-11-15

- **Windows** (found by the first Windows test runs on GitHub):
  - Time zones now show their short name on Windows too (EST, UTC, or the offset such as UTC+01:00) in reports and the clock information, instead of "Eastern Standard Time" or "Coordinated Universal Time".
  - Starting Spyhop again while it's running now opens a window onto the running one on Windows too: the running Spyhop's port is kept in `spyhop-running.json` beside the lock, which Windows wouldn't let a second Spyhop read.
  - A few files Spyhop writes for its icon and charts folder are now always UTF-8, so folder names with accents work on Windows.
  - The tests read and write their files as UTF-8, and no longer assume the computer's clock ticks finer than Windows' (about 15 ms).
- docs/DEVELOPERS.md: how to read the GitHub test results, how to handle Dependabot's pull requests, and writing code that works on Windows.

## 0.61.1 — 2026-11-15

- **The tests on GitHub failed** because the tests' sample satellite-tracker feeds (`tests/data/`) weren't in the repository: `.gitignore` left out every folder called `data`, meant only for a survey data folder at the top. It now only leaves out the top-level `data`, `exports`, `nmea_logs` and `logs` folders.
- No more aiohttp warnings about the server's settings keys (they use typed keys now).

## 0.61.0 — 2026-11-15

A code review. Nothing new to see; some things are safer, and code for older versions is gone.

- **Removed: everything that moved or converted the files of older Spyhop versions** (Spyhop isn't widely used yet, so nobody needs it):
  - the move from the 0.27 folder layout, and templates left in the data folder
  - the move of pre-0.36 surveys into a folder each
  - the rename of `_instruments.csv` (0.36–0.40) to `_nmea.csv`, also when opening an old survey package
  - inputs saved with 0.41's "primary" flag or 0.42–0.43's "external" role
  - a reticles list with 0.37's marks column
  - 0.57's one-time change of the navigation averaging to 10 s
  - Reports' memory of the old Filter tool

  A survey folder, survey package or setting from those versions now needs setting up again by hand. Tables whose columns changed are still converted (with a backup), as before.
- **Background work is kept until it finishes:** Spyhop's messages to its windows and its start-up tasks could, rarely, be dropped by Python before they finished; now they're held until done, and an error in one is logged.
- **The Error check reads a copy of the data:** it runs in the background, and editing a row while it ran could, rarely, make it fail or read a half-changed row.
- **File names in requests are checked more strictly** (downloads, diagnostics, overlays, opening an export): only a plain file name in its own folder.
- An error while sending an update to the windows is now logged instead of ignored.
- Navigation's status after Start, Next or Stop no longer counts the vessel's position twice in the VMG average.
- Unused code removed.

## 0.60.0 — 2026-11-15

- **Tested package versions:** Spyhop now installs the exact versions of its Python packages it was tested with, from a new `requirements.lock` (with checksums), instead of whatever is newest. A new release of a library can no longer break an install or an update by surprise. `requirements.txt` keeps the range of versions Spyhop is meant to work with, each with an upper limit.
- **Python versions:** Spyhop is tested with Python 3.10 to 3.15. The start files now pick the newest released Python in that range on the computer, skip pre-releases and versions that are too new, and say clearly what to install if none is found (Python 3.13 is a good choice). A setup made earlier with an untested Python gets a warning when Spyhop starts.
- **Automatic tests on GitHub** (`.github/workflows/tests.yml`): the tests run on macOS, Windows and Linux with every supported Python, on every push, every Monday and by hand. A second set tries the newest release of every library, as an early warning before updating `requirements.lock`.

## 0.59.0 — 2026-11-15

- **Cue column in Sightings:** the sighting cue, what first drew the observer's eye to the animals. It's a drop-down from a new **Cues** list in Settings → Dropdowns (part of the template's data part, so fixed during a survey like the other lists), with a definition for each cue shown in the drop-down. Defaults: Blow, Body at surface, Body subsurface, Water disturbance, Breach, and Other as the placeholder to fix after the survey. Cue sits after Behaviors and can be left blank; the Error check flags cues not in the list and Other. It's in the merged CSV export and can be used in rules and reports.

## 0.58.0 — 2026-11-15

- Navigation: VMG is now averaged over **10 s** unless changed (it was 60 s, which was slow to follow changes). Settings saved with 0.57's 60 s are changed to 10 s once.
- Navigation: click anywhere on the navigation box's title to fold or unfold it (it was only the small arrow).
- Navigation: a waypoint is reached only within the arrival distance. The "passed abeam" option is gone: it misfired.
- Navigation: SOG is no longer in the navigation box. Its averaging made it differ from the SOG shown elsewhere.
- Navigation: navigating to a single point (a waypoint or a map point), the line from the vessel to it is drawn like the leg ahead on a route.
- A route's waypoints are known by their number: *Next waypoint 2 of 5* in the navigation box, *Reached waypoint 2 of 5*, and *Waypoint 2* (with a designed route's own name for it, such as *Turn 3*) in an active route's popups.
- An active route waypoint's popup no longer shows an ETA along the route (navigating along the route gives the times).

## 0.57.0 — 2026-11-15

- **Navigate to a waypoint or along a route,** to see how long a transit will take (not for steering: no cross-track error). Start from a waypoint's popup or the Waypoints tab (**Navigate to**), the map's right-click menu (**Navigate here**), or Tools → Routes (**Navigate along this route**, **Navigate** in Saved Routes, **Navigate from here** in a route waypoint's popup). A route starts at the waypoint ahead of the vessel.
- The route being navigated is highlighted on the map (the leg ahead in yellow, legs done faint), with the next waypoint's arrival circle and a line to it from the vessel.
- A small **navigation box** on the map shows the distance and bearing to the next waypoint, the VMG and average speed, the time to go and ETA, and for a route the distance, time and ETA to its end, with Next / Previous / stop. VMG is how fast the distance to the waypoint is shrinking over the last minute, worked out from the positions, so it doesn't jump with each fix.
- A waypoint is reached within the arrival distance, or once the vessel passes abeam of it on a route; Spyhop then goes on to the next one, and stops at the last. Navigation carries on after a restart, and view-only devices see it too.
- **Settings → General → Navigation:** arrival distance (0.1 nm), how long to average VMG and speed over (60 s), ETAs from the measured speed or a fixed speed, passing abeam, going on by itself, and showing the box. They travel with the template.
- **Settings → Templates is greyed out during a survey:** templates can't be used, saved, updated, got from the web or restored until it ends (before, using one during a survey took its preferences). Downloading a template and opening the folders still work.

## 0.56.0 — 2026-11-14

- **AIS from the NMEA inputs:** Spyhop now reads AIS (`!AIVDM`) from an AIS receiver or transponder on any input in use, usually the same connection as the GPS, with no internet needed. The vessels appear as the new map layer **AIS targets (NMEA)**, drawn like the online AIS overlay (colored by type, pointing the way they're heading), with a popup: name, MMSI, call sign, type, size, destination, speed, course, heading, status, last heard, which input, and distance and bearing from your vessel. Position reports, static data and aids to navigation are read (message types 1–5, 9, 18, 19, 21 and 24), two-part messages included; your own transponder (`!AIVDO`) is ignored. Targets are dropped 20 minutes after their last report.
- **Settings → Inputs → AIS from the NMEA inputs** switches it on or off (on unless unticked, on this computer) and shows how many targets and messages have arrived, and from which inputs. View-only devices see the layer too.
- **Error check** in the data tables' header now shows whenever a survey is open, with – – – until the first check. Clicking it runs the check and opens Tools → Error check.
- **Rules can be changed during a survey:** they only change what the Error check reports, so they're now among the template's preferences (they were in its data part).
- **New rows** in a long table are no longer partly hidden at the bottom of the table: the table keeps a margin below the selected row.
- Removed the "needs an internet connection" note under SPOT and inReach inputs, which made their row very tall (the guide still says so).
- The Survey tab no longer shows a Sharing row (Settings → Sharing has it).

## 0.55.0 — 2026-11-13

- **Satellite trackers as inputs:** two new kinds in Settings → Inputs, **SPOT feed** (Globalstar SPOT Gen4, SPOT Trace…: the XML Feed ID, an optional feed password, how often to check, at least every 150 s) and **inReach MapShare** (Garmin: the MapShare name, an optional password, how often to check). They're always "other" inputs and need an internet connection. Each device in a feed is its own "other" source, named after the device: its map layer, trail and popup, and its track in `<survey>_<device>_gps.gpx` while a survey is active.
- Positions keep the device's own fix time; ones already recorded are skipped, and a check after a gap catches up on what was missed.
- Each feed's status line shows its last check, its newest fix and devices, or what's wrong (no internet connection, no such feed, password protected). Checks run in the background with a time limit, so no internet never slows Spyhop down.
- A tracker's marker turns grey when its last fix is older than a set time (30 min by default, in Mapping 'Other' inputs); the popup shows the fix's age, and SPOT's battery state.
- Templates carry tracker feeds but never their passwords, which stay on each computer (diagnostics leave them out too).
- The map's "other" layers now come from `/api/externals`, so view-only windows see them too.

## 0.54.0 — 2026-11-13

- **Map credits** fold into a small ⓘ at the bottom right, so they no longer cover the cursor position, distance and depth readout; click or tap it to read them. The Seascape credit no longer names OpenStreetMap (Spyhop leaves out Seascape's OpenStreetMap background).
- **Default observer altitude (ft)** is now in Settings → General → Altitude and reticles (it was **Platform altitude** in the survey details). It fills in new sightings' Alt as before, and travels with the template. Surveys started earlier keep the altitude already in their rows; set the default once in Settings.
- **"Other" GPS inputs' tracks** are saved as GPX files, `<survey>_<name>_gps.gpx`, so they can be shared or opened as overlays (they were CSV files). Each point has its time and, as GPX extensions, speed, course and heading. Tracks recorded as CSV by earlier versions aren't read any more.
- **The Error check counts** moved from the status bar to the right of the data tables' header (next to Sightings, Effort and Events).
- **Error check → What is checked** has a link to Settings → Rules.
- **The status bar** no longer shows "Sharing: N viewers"; Settings → Sharing and the Survey tab do.

## 0.53.0 — 2026-11-13

- **Settings → Sharing:** phones, tablets or a screen on the bridge on the vessel's network can open Spyhop in a browser and follow the survey live, view only. Only the laptop running Spyhop enters or changes data. Sharing is off until it's switched on. Settings → Sharing shows the address to type, with a QR code for each, the devices watching and **Disconnect all viewers**; the status bar shows **Sharing: N viewers**.
- **Optional PIN** for viewers; a wrong PIN is refused, and each wrong try makes the next one wait longer.
- **Viewers** see every tab but can't change anything: no editing, no row buttons, no survey actions, and only the shortcuts that move around. Settings that only change how Spyhop looks (text size, map display, columns, formats) change that browser only. Viewers don't get the laptop's folders, GPS / NMEA inputs or the details remembered from earlier surveys, and never make the laptop use the internet (map tiles come from those already on the laptop; no online overlays).
- **Lost connection banner:** when Spyhop (or, for a viewer, the laptop) can't be reached, a red banner says so, and the window reconnects and reloads by itself.
- Fixed: quitting Spyhop with a window open took up to 30 seconds; it now takes a second or two.

## 0.52.0 — 2026-11-13

- **Settings → Rules:** your team's own checks of one row of Sightings, Effort or Events, written as a sentence: *if* these conditions are true, *then* these must be true too. For example: if Event is CTD cast, then ID isn't blank; if Weather is Fog, then Glare is not Severe; if Behaviors includes Mom/calf, then Calves > 0. A value in [brackets] is another column of the same row (Num ≥ [Calves]). Each rule has a level (error, warning or note), a message, an On switch and, for Sightings, whether resights are checked. **Test on this survey** lists the rows that break a rule before you save it.
- The rules are part of the template's data part (`rules.csv`), so every computer using a template checks the same way, and they can't change during a survey. The Error check lists each row that breaks one (check **Rules**).
- **The Calves ≤ Num check is now a rule** (the one Spyhop starts with), so it can be changed or switched off. Its message has moved from the Plausible numbers check to Rules.
- **Error check → Check automatically:** runs the check quietly every 1–30 minutes while a survey is active (off by default; a shared setting). A message pops up when it finds more errors or warnings than before.
- **Status bar:** a **Check** field shows the counts from the last Error check; click it to open the Error check.
- **Open** on a list's file in Settings → Dropdowns now works for every list (it only worked for species, events, observers and behaviors).

## 0.51.0 — 2026-11-12

- **Columns… can hide columns:** select columns and press **Hide** to save screen space. Hidden columns stay in the data, the files and the exports, and are shown greyed in Columns…. While any are hidden, **Show hidden columns** appears next to Columns… and brings them all back. This applies to this computer only.
- **Resights layer:** the map's layers menu has **Resights**, which switches resights on and off. That covers their markers, the lines to them from the vessel, and the lines through them. The first sightings stay on the map.
- **Shortcuts: a Focus column.** It sets the column selected in the new row of a shortcut that adds a row (or a resight), ready to type in; for example, Num for a species shortcut. Leave it blank for the first empty column, as before.
- **Error check → Highlight in the tables:** colors each cell with a problem in its table, in the color of its level (error, warning or note), following the Show filter. A problem with a whole row colors the row number. Hover over a cell to see the problems.
- **Instruments:** the latitude and longitude tiles are wider, so the position fits in any lat/lon format.
- **Shortcuts on a Mac:** pressing Control now explains that Mac shortcuts use ⌘ (Command), not Control. The help says that Mod is ⌘ on a Mac and Ctrl on Windows and Linux.
- Using a template sets this computer's default distance unit (and its other shared settings) for new sightings, before or during a survey. A test now checks this.

## 0.50.0 — 2026-11-12

- **Settings → Guide:** the contents stay in view while you scroll. In a wide pane they sit beside the guide. In a narrow pane they become a bar across the top that names the section you're in; click it to open the list.
- **The Quick start's parts are lettered** a to i (*a. Find your way around*, *b. Try it with the simulator*, …).
- The user guide no longer has the comparison with the OpenCPN plugin, or the section on starting Spyhop from a terminal (not supported). Quitting, updates and diagnostics now have a section of their own.
- Fixed: in 0.49 the contents never stayed beside the guide in a wide pane.

## 0.49.0 — 2026-11-12

- **One user guide:** the tutorial and the user guide are now one document, `docs/USER_GUIDE.md`, which starts with a **Quick start** (the old tutorial). It's shown in **Settings → Guide**. `docs/TUTORIAL.md` is gone.
- The guide was reviewed against the current Spyhop. It now has a **Templates** section covering what's in a template (the data part and preferences), the drop-down lists, shortcuts, sharing and what's locked during a survey. It says "template" throughout, not "config files".
- **Settings → Guide:** the contents list has two levels. It lists each section, and opens the subsections of the one you're reading. The guide shows tables, code blocks, italics and links: links within the guide jump to their section, and links to other documents open on GitHub.
- README: installation grouped by operating system (Python, then Spyhop), with more help on installing Python.

## 0.48.0 — 2026-11-12

- **Clock check:** Spyhop compares the computer's clock with the GPS time. A difference over 2 s shows in the status bar (click it), and **Start New Survey** asks you to sync first. **Sync** sets the computer's clock to the GPS time (it asks for administrator rights) and works only between surveys. Also in Settings → General → Data collection. Each survey's details record `clock_offset_at_start`.
- **Stationary surveys:** a **station latitude / longitude** in the survey details (shown for Stationary only). When given, it is the platform position for the whole survey, and Start New Survey needs no GPS fix or clock check.
- Start New Survey now asks for the details first, then checks the GPS and clock.
- Clicking a stretch flagged with a GPS error shows a popup titled **Effort: ERROR** (with its segment and notes).
- The Summary no longer shows resight counts.
- **Save as a new template:** the new template's record of changes starts fresh (it used to copy the old template's record).

## 0.47.0 — 2026-11-12

- **ERROR stretches on the map:** no more red points. A stretch marked ERROR is hidden (the trackline is broken there) unless **Settings → General → Map display → Trackline → Show segments flagged with GPS errors** is ticked; then the whole stretch is drawn in the ERROR color. The HTML summary's map follows the same choice.
- **Start and End labels** on the map where the survey started and ended (same section; both on by default).
- **Error check:** the speed limit for shipboard surveys (and when no platform type is set) is 50 kn (was 30).
- **Track points every second** by default (was 10 s). Settings already saved keep their own interval.
- **Data collection** in Settings → General is greyed out during a survey, with the same yellow note as the Dropdowns.
- **Drone** icon for “other” inputs (turns with its heading).
- **Columns…** is now chips: click to select one or more (Shift+click for a range), drag them together to a new place, or move them with ← / →.
- Fixed: an “other” input added or changed in another window (or over the API) appeared on the map only after a reload.

## 0.46.0 — 2026-11-12

- **One Spyhop per computer:** a lock in Spyhop's folder (released by the operating system when Spyhop ends, even after a crash). A second start, from any program folder or on any port, opens a window onto the running one.
- **Fixed: ERROR rows didn't break the trackline** for a GPS gap or a one-way jump (no track point fell inside the ERROR stretch, since Fix puts the ERROR row just after the last good point and the restoring row at the next one). The map, the Summary distances and the HTML summary now break at the ERROR row's time.
- **ERROR on the map:** each ERROR Effort row is a red point (with a popup); track points inside an ERROR stretch are small red points, never joined.
- **Track point popup** shows the effort segment (Seg), and the effort from the Effort table as it is now.
- **Error check:** the GPS gap and speed boxes are gone; the limits are fixed (120 s; 30 kn shipboard/stationary, 200 kn aerial/other) and stated above the check.
- **Columns…** is back on each table's toolbar: ↑ / ↓ per column, Save, or Reset to the standard order (dragging headers still works).

## 0.45.0 — 2026-11-11

- **Trackline breaks only at ERROR rows:** the trackline on the map, in the HTML summary and in the Summary's distances is broken only where the Effort table has an ERROR row; the trackline-break settings are gone. The Error check flags GPS jumps faster than 30 kn (shipboard, stationary) or 200 kn (aerial, other) and gaps over 120 s (or 3 track intervals), on or off effort, each with **Fix**; the limits can be changed in the Error check.
- **Tracking follows the survey:** the trackline is always recorded while a survey is active and never otherwise (no setting, no Resume tracking). Opening an active survey continues it; after a crash it carries on recording and asks whether to continue or close.
- **Mapping ‘Other’ inputs:** its own section in Settings → Inputs, below GPS / NMEA inputs, saved at once (outside Apply / Revert). New **Icon** choice (shapes, vessel or aircraft turning with heading, tower). A **red ✕** over an other source's icon when its GPS is lost; its popup shows **Last updated**.
- **Glare:** with Glare None, Gstart and Gend are NA; otherwise they must be bearings. Gref defaults to M.
- **Settings → General:** a **Data collection** section (track point interval, magnetic variation; locked during a survey); the Folders section and the pointers to Basemap and Inputs are gone.
- **Data folder:** always `data/` in Spyhop's folder (it can't be changed). The Survey tab's **Saved Surveys** has **Open Data Folder**; Settings → About lists every folder as a link.
- **Updates:** checked when Spyhop starts (on by default; quick, silent when offline); a newer version is always offered with Install / Not now, never installed by itself.

## 0.44.0 — 2026-11-11

- **"Other" instead of "external":** the role for a drone, buoy or second vessel is now **Other**, so it isn't confused with an external GPS device; its map layer is **<name> (other)**. Inputs saved as external become other.
- **Settings → Inputs** is two tables: the inputs (in use, name, role, kind, connection), then **On the map** (show on the map for secondaries and others; color, line, width, trail, show name and record track for others).
- **Recorded tracks** of other sources are now `<survey>_<name>_gps.csv` (0.43's `<survey>_ext_<name>.csv` files aren't read).
- **Not recording yet:** a warning under On the map when an other source is set to record but no survey is active.
- **Popup on an other source's point:** name, position, speed, heading, and bearing and distance from the platform.
- Fixed: switching the **Platform icon** layer off and on drew the icon pointing north instead of its heading.

## 0.43.0 — 2026-11-11

- **External tracks:** each external input's card has **On the map** settings: color, line (solid, dashed, dotted, dash-dot), width, **Trail** (whole survey, last 10 min – 3 h, or none), **Show the name**, and **Record its track**. While a survey is active a recorded external's fixes go to `<survey>_ext_<name>.csv` in the survey folder (DateTime, Lat, Lon, SOG, COG, Heading, GPSTime); its trail is drawn live and read back from the file when the survey is opened again. The files are in the separate-CSV export and survey packages. The settings travel in templates with the input.
- **The map's layers menu:** map tiles moved to **Settings → Basemap → Map tiles** (online and offline). The menu's first section is now **Layers**, with **Platform icon**, **Effort** (the on-effort track) and **Track** (the off-effort track; the same switches as Settings → General → Map display) and a layer for each external, **<name> (external)**, drawn below everything of the survey's own.

## 0.42.0 — 2026-11-11

- **Input roles:** each GPS / NMEA input has a role drop-down: **Primary** (one: the platform's position, course, speed and heading), **Secondary** (another of the platform's inputs: logged, fills in readings, can stand in for the primary) or **External** (a drone, drifting buoy or second vessel: logged and shown on the map as an orange point, never used for the platform's position, readings or fallback). External travels with the input in templates.
- **Fallback to a secondary** is still an option (off unless ticked), now with a **red GPS FALLBACK banner** across the top of the window while a secondary stands in, naming both inputs and how long the primary has been silent, plus a message when it starts and when the primary is back. The Inputs status shows the quiet primary in red.
- `<survey>_nmea.csv`: the **Role** column (primary / secondary / external) replaces 0.41's Primary yes/no; 0.41 files are converted when the data folder is opened. Plots never use an external's readings.

## 0.41.0 — 2026-11-11

- **Named GPS / NMEA inputs:** each input in Settings → Inputs has a name (e.g. *Tablet GPS*, *External GPS*). Serial inputs now travel in templates too, with UDP, TCP and gpsd, so a template can list every device a team uses. Which inputs are **in use** is each computer's choice, kept by name when a template is used (an input new to the computer comes in unticked).
- **Primary and secondary inputs:** of the inputs in use, the **primary** gives the vessel's position, course, speed and heading. The others are **secondaries**: their readings fill in Tools → Instruments where the primary has none (each reading names its input), and **Show on the map** draws a secondary as a point with its name. An optional **failover** takes the position from a secondary while the primary has been quiet for 5 s. (Before, the first input in the list was preferred and the next took over automatically.) A `--sim` input is the primary for its session.
- **Start New Survey warns when there's no GPS position** (no input in use, or none from the primary), with a link to Settings → Inputs and a pointer to the SIMULATOR input for trying Spyhop out; *Start anyway* still starts it.
- **`<survey>_nmea.csv`** replaces `<survey>_instruments.csv`: every numeric reading of every input in use, **latitude and longitude included**, with the input's name (Source) and whether it's the primary. Existing `_instruments.csv` files are renamed and converted when the data folder (or a survey package) is opened. The raw NMEA log labels each line with the input's name.

## 0.40.0 — 2026-11-11

- **Templates have two parts.** The **data** part (the drop-down lists, the data settings: magnetic variation, track point interval, trackline breaks, and the saved reports) is fixed during a survey, copied into the survey's folder, and is the only part a survey's template copy is checked against. The **preferences** (shortcuts, map display, the other settings including the bearing reference and distance unit, network inputs, map feeds) can change at any time. Settings → Templates shows what would change under these headings.
- **Using a template during a survey** now takes its preferences (and list colors) and leaves the data part until the survey ends, instead of refusing the whole template.
- **Reports wait until the survey ends:** during a survey Tools → Reports is locked (no running, saving, changing or deleting reports, no Run Reports), and Export Data leaves saved reports out.
- **List colors can be changed during a survey** (Settings → Dropdowns); everything else in the lists stays locked. A color edited by hand in a list file is kept too.
- **Every list has Other**, a placeholder for anything missing from it: species, events, behaviors, observers, effort, visibility, weather, and the reticles (**reticles-Other** keeps the reading but works out no distance). It can't be renamed or removed, and a list without it (yours, or a template's) gets it at the end. The Error check's new **Other placeholders** check lists every row that uses it, to fill in after the survey. Other in a watch position isn't counted as one observer in two places.

## 0.39.0 — 2026-11-11

- **Effort is a list** (Settings → Dropdowns → Effort, `effort.csv` in the template; locked during a survey like the other lists). Each value has a **name**, a **status** (on or off effort: used for the track, the Summary, reports and the Error check), a **definition** (shown in the Effort drop-down) and a **color** (the track's color while it's in force). The defaults are **ON** (observers are on watch), **TRANSECT** (systematic line-transect survey), **DIRECTED** (directed survey/activity), **PHOTO-ID** (photo-ID survey) and **FOLLOW** (focal follow), on effort, and **OFF** (observers off watch). **Start** and **End**, and **ERROR** (added by Error check → Fix), are always there, always off effort, and can't be renamed or removed. LINE and PHOTO from earlier versions are gone: rows that still have them are flagged by the Error check.
- **The trackline colors** come from the effort list; Settings → General → Map display → Trackline keeps show, width and line style for on and off effort.
- **Help behind ? buttons:** the explanations in Survey, Tools and Settings are behind a small **?** beside each heading. Hover to read one; click to keep it open (Esc, a click elsewhere or another click closes it).
- **The Guide has a contents list** beside it (above it in a narrow pane); click a section to jump to it, and the section you're reading is highlighted.
- **Routes:** the page is in two parts, **Saved Routes** at the top and **Create New Route** below, with **Save** at the bottom. Every mode, manual too, has a **Start point** (type it, **Pick on the map**, or **Use the vessel position now**); in a manual route it's the first waypoint, and switching modes keeps it. The "vessel's current position / fixed point" choice (a route that moved with the vessel) and the map's right-click **Start route here** are gone.
- The tab bars (Survey | Tools | Settings and Sightings | Effort | Events) no longer scroll up and down a pixel under the mouse wheel.

## 0.38.0 — 2026-11-10

- **Calibrated marks** (Settings → Dropdowns → Reticles) are evenly spaced: *Degrees per division* is the angle between marks, counted down from the horizontal, so mark *n* is *n* × that angle (magnification isn't used). The reticles list's marks column is gone. A position picked on the map now gives a mark reading too.
- **Gstart, Gend, Gref** are the new, shorter headers of the glare columns (the CSV columns are still GlareStart, GlareEnd, GlareRef).
- **Reports leave out resights:** a Sightings report, and its species counts, list each group of animals once, as its first sighting.
- **Calves takes NA**, for species codes where calves don't apply (dead birds, fishing gear, vessels…).
- **Insert row…:** the typed-time choice reads "Use this time and the nearest vessel position".
- **Undo / redo are Ctrl/Cmd+Z and Ctrl/Cmd+Shift+Z** by default (were Ctrl/Cmd+Shift+U / Y). While you're typing in a box they undo the typing instead. An existing shortcuts list keeps its keys: change them in Settings → Shortcuts.
- **The Unit drop-down says what each unit is** (nm nautical miles, …), and for each reticle its method and angle.

## 0.37.0 — 2026-11-10

- **Reticles are a list** (Settings → Dropdowns → Reticles), replacing General → Reticles. Each entry has a name and says how readings are taken: binocular reticles (magnification and degrees per division), calibrated marks (`mark=degrees; …`) or inclinometer degrees. Each is a Unit in Sightings, `reticles-<name>` (the default list has `reticles-binos`, `reticles-big-eyes` and `reticles-incl`), so several can be used in one survey and every sighting records which. The single `reticle` unit and the `reticle_*` settings are gone.
- **Visibility and Weather are lists** in Settings → Dropdowns.
- The reticles, visibility and weather lists are in the template (`reticles.csv`, `visibility.csv`, `weather.csv`).
- **Effort: Glare start, Glare end and Glare ref** (M, T, R or C; a clock reference offers 1–12), after Glare, in the merged CSV, and checked by the Error check (both ends, a reference, the range).
- **Nothing that affects the data can change during a survey:** besides the lists (now including reticles, visibility and weather), the track point interval, the trackline-break settings and the magnetic variation are locked from Start to End (greyed out in Settings, refused by the server); editing a locked list's file by hand is put back when the files are read again; and a template that would change any of them is refused until the survey ends (one that only changes shortcuts, display or reports can still be used). So the template copy kept with each survey is exact.
- **UNK** (Unknown) is no longer in the default observers list.
- **Tools → Resights** comes after Instruments, before Error check.
- The "Many changes at once?" box in Dropdowns and Shortcuts showed the old place of the list files; it now shows templates/current.

## 0.36.0 — 2026-11-10

- **One folder per survey:** each survey is now a folder in the data folder (`<survey>/`), holding its tables (`<survey>_sightings.csv` …), survey details, instrument readings, raw NMEA logs (`nmea_logs/`) and exports (`exports/`). Waypoints stay at the top. Surveys from older versions are moved into folders automatically the first time a data folder is opened (nothing is overwritten). Survey names that clash with Spyhop's own folders (exports, nmea_logs, templates) are refused. **Delete Survey Data** now removes the survey's whole folder.
- **The survey keeps its template:** Start New Survey saves a copy of the current template in the survey's folder (`<survey>_template.zip`), so the data always travel with the lists they were recorded with. It still offers to save the current template first if it has changed. The Survey tab shows the survey's template and says when it differs from the current one, with **Compare and use the survey's template…**.
- **Survey packages:** **Save Survey Package…** saves the open survey as `<survey>.spyhop-survey.zip` (its files with RowIDs, its template copy, optionally its raw NMEA logs, and a manifest with checksums). **Open Survey Package…** adds it to this data folder and opens it; a name already in use is never overwritten (choose another name), and damaged packages, packages from a newer Spyhop or files that aren't packages are refused.

## 0.35.0 — 2026-11-10

- **Smooth vessel movement:** the vessel icon, its heading vector and the range rings glide from one GPS fix to the next (and turn the short way round) instead of hopping once a second. Only the drawing is smoothed: recorded positions, new rows, popups, measurements and Follow vessel use the real latest fix. The icon is drawn up to about one fix interval behind (about 5 m at 10 kn). It jumps instead after a gap of more than 5 s, a jump of more than 300 m, a lost GPS or while the window is hidden. On by default; switch it off in Settings → General → Map display (kept on this computer only, `smooth_vessel` in `spyhop-local.json`).
- The vessel icon is now rotated in place instead of being rebuilt at every change of heading.

## 0.34.0 — 2026-11-10

- **Markers are colored by species (and event type) again.** Since 0.25 a second `markerColor` in map.js (for overlay colors) had replaced the one for sightings and events, so every marker was the same color.
- **Error check** is the new name of Quality Control (the tab and its text). It has a new check: a **warning** when animals would have swum faster than **30 kn** from one sighting of them to the next resight (from SigLat/SigLon, else the platform's position).
- **Error check → Show** scrolls the table itself, so the row no longer ends up hidden under the table's header (or a frozen column), brings back an optional column's row in a visible column, and flashes the row so it's easy to find.
- **Tools → Resights** says "resights", not "looks", and shows the **FieldID** (blank if none) in the table, the details and the CSV. Its Resights column now counts the resights (not counting the first sighting).
- **Online overlays** (AIS, weather radar, map feeds) moved from Settings → Inputs to **Tools → Overlays**, below the offline overlays.
- **Settings → Guide** (left of About) holds the tutorial; About keeps the version, changelog, diagnostics and updates.
- **Add a row to the table you're in** (Ctrl/Cmd+Enter) adds to the data table in view (Sightings, Effort or Events) even when Survey, Tools or Settings has the focus, and never to Waypoints (Ctrl/Cmd+Shift+K still adds a waypoint).
- Clicking the **conditions check** countdown opens the Effort table (the interval is in Settings → General).
- Column headers **SigNo** (was SightNo) and **ResNo** (was Resight of). The CSV column names are unchanged.
- **Removed:** the Columns… buttons (drag the headers instead), the status bar's **Reset panes** (now Settings → General → Tables → Reset the pane sizes, or double-click a bar) and its **Live** connection status.
- **Default lists:** *Vessel sighted*, *Marine debris*, *Fishing gear - reported* and *Fishing gear - recovered* are now species (Sightings) rather than event types; *Photo-ID session start/end*, *Fishing gear sighted* and *Acoustic recorder deployed/recovered* are gone; *Mooring deployed* and *Mooring recovered* are new event types. The starting Gear report now reads Sightings. Lists already on a computer don't change: edit them in Settings → Dropdowns.

## 0.33.0 — 2026-11-09

- **Three panes** replace the split and overlay views: the **map** and **Survey/Tools/Settings** share the top, and the **data tables** (Sightings, Effort, Events) span the full width below, so a data table and a Tools or Settings page show at the same time. Drag the bars between them (or use the arrow keys on a focused bar) to resize; ▁ minimizes a pane to a strip (the data pane to its tab bar; Ctrl/Cmd+Shift+M), □ fills the window with it and ❐ restores; **Reset panes** in the status bar goes back to the start. The map keeps its own zoom controls.
- The pane sizes and states are kept on this computer (`pane_layout` in `spyhop-local.json`), like column widths. The old `view` and `split_ratio` settings are gone.
- Each pane remembers its own tab. Shortcuts that act on "the current tab" (e.g. add a row) use the pane you last clicked in.

## 0.32.0 — 2026-11-09

- **Map distance unit** (Settings → General): a separate setting for the measuring tool, popups, routes and the Summary (nm, km, m, mi, yd; no reticles). The Sightings default unit is unchanged.
- **Calibrated marks:** choosing it in Settings → General now shows the calibration table at once (Settings didn't redraw while it had the focus).
- **Clock bearings:** Ref **C**: the Bearing cell offers 1–12 o'clock, each hour 30° from the bow, converted with the vessel heading. Also a default bearing reference; QC checks 1–12 and a heading; a map-picked position goes back to the nearest hour.
- **Add resight** keeps the selected column instead of jumping to Behaviors. Resights' SightNo is indented in time order too.
- **Lines:** show/hide, width and line style for the lines from the vessel to each sighting, the FieldID lines and the resight lines (Settings → General → Map display → Lines and vectors), in the app and the HTML/PDF summary.
- **Fade after** is in minutes (default 30); `fade_hours` is replaced by `fade_min`.
- **Insert row… at a time you type:** in time order, at the vessel's position then from the trackline.
- **Survey tab** stands out from the data tabs.
- **Move the map to a selected row** can be switched off (Settings → General → Map display).
- **First surfacing** behavior (SU) in the default behaviors list (an existing behaviors.csv doesn't get it: add it in Settings → Dropdowns).
- **Tools → Resights:** per sighting with resights, the looks, time span, distance, average and net swim speed (kn and km/h) and dive times (a dive behavior to the next First surfacing), with details per look and Save as CSV.

## 0.31.0 — 2026-11-09

- **Columns:** drag a header to move a column, drag its edge to resize it (double-click for the default width), or use the table's new **Columns…** button (↑/↓, Reset). Kept on this computer only (`spyhop-local.json`); Settings → General → Tables resets every table.
- **Sightings row colors** (Settings → General → Tables): None, Alternating, Highlight resights (default), Group resights.
- **Kinds of on effort:** **LINE** (line transect), **FOLLOW** (focal follow), **PHOTO** (photo-ID approach) besides **ON**. All count as on effort (track, Summary, Quality Control, Reports); the Summary adds the time in each; Toggle effort goes back on as the last kind used.
- **Effort segments:** a read-only **Seg** column in Effort, a new number each time the effort status changes from the row before; in the merged CSV too. Show or hide it in Settings → General → Tables.
- **Survey notes:** a multi-line notes box in Survey under the details, saved in the metadata, shown in the Summary and its HTML/PDF. Not carried over to the next survey.
- **Insert row…** on every data tab: before or after the selected row, time and position averaged from the rows either side or copied from the row before or after, with a note saying so. Works in ended surveys (not before Start or after End).

## 0.30.0 — 2026-11-09

- **Resights:** for another look at animals already recorded (closing in for photos, a focal follow). Select a sighting and press **Add resight** (Ctrl/Cmd+Shift+L; greyed out with no sighting selected): the new row's **Resight of** column, right after Calves, holds the first sighting's SightNo, and the species, Num, Calves, NumConf, IDrel and FieldID are copied. A resight of a resight links to the first sighting. Resight of can also be typed (it must name an existing sighting).
  - **Summary:** resights aren't counted as sightings again; each sighting counts once with the largest number and calves seen on any look. The species and right whale tables show how many resights each has.
  - **Settings → General → Resights:** the Sightings table in time order or with resights **nested** under their sighting; resight markers' shape (or hidden), fill (outline, filled, faded), size and labels; a dotted line from each sighting through its resights. The HTML and PDF summaries follow these settings.
  - **Quality Control:** a Resight of that names no sighting, a resight timed before its sighting, or of another species, is flagged. Resights aren't listed as off-effort sightings, nor their observer as off watch.
  - **Merged CSV:** a new **ResightOf** column.
  - New installs get the shortcut. An existing `shortcuts.csv` doesn't: add it in Settings → Shortcuts (action "Add a resight of the selected sighting").

## 0.29.0 — 2026-11-09

- **Platform types:** **Shipboard**, **Aerial**, **Stationary** and **Other** (were Vessel, Plane, Land and Other). The map marks the platform with a ship, an aircraft, a tower or a dot. A **stationary** platform records only its Start and End positions, with no trackline in between, and the status bar says so.
- **Platform altitude (ft)** in the survey details: the observers' eye height on a ship or station, or the survey altitude for an aircraft.
- **Alt (ft) column in Sightings:** filled in from the Platform altitude and editable. **Settings → General → Altitude column** shows it automatically for aerial surveys (hidden for shipboard and stationary ones), or always shows or hides it.
- **Reticle distances:** a new distance unit, **reticle**. Dist is then a reading, turned into a distance with the sighting's altitude, allowing for the curvature of the earth (Lerczak & Hobbs 1998); SigLat/SigLon follow. **Settings → General → Altitude and reticles** chooses how readings are taken:
  - **binocular reticles** counted down from the horizon (a magnification that suggests the angle of one division, which you can correct)
  - **calibrated marks** (a table of mark numbers and angles)
  - **inclinometer** degrees below the horizontal
  
  These settings travel in templates. Quality Control flags reticle sightings that have no altitude.
- **"Template" throughout:** the app no longer talks about the computer's "setup". The one in use is the **current template**, and the zips are **saved templates**.
- **A `templates` folder left in the data folder** (e.g. kept by a `.DS_Store`) is now emptied into `templates/saved` and `templates/backups` and removed. Files Spyhop doesn't know are left, with a note.
- **Uninstall and reinstall** now work on a git checkout when nothing would be lost, i.e. no uncommitted changes and nothing unpushed; otherwise the dialog says why. Reinstalling a git checkout resets it to its branch on GitHub and removes the Python set-up. Reinstall no longer keeps a copy of the old program files.
- **AIS:** the vessel popup no longer shows the source (often a very long string).

## 0.28.0 — 2026-11-09

- **New folder layout.** Everything a team shares now lives in a `templates` folder in Spyhop's folder:
  - `templates/current/` is **the setup in use**: the species, event, observer and behavior lists, `shortcuts.csv` and `spyhop-config.json`. That file holds the shared settings, network GPS inputs, map feeds, online overlays, map display, saved reports and the record of changes. It is a template, unzipped, and everything set in Settings and Tools → Reports is saved there.
  - `templates/saved/` holds your templates. They used to be in the survey data folder.
  - `templates/backups/` holds the backups made before using a template. The option to choose another backup folder is gone.
  - **`spyhop-local.json`** holds this computer's own settings: the data folder, serial ports, window layout, last survey details and the open survey.
  - The old `settings/` and `reports/` folders and the list, shortcut and `display.csv` files at the top of Spyhop's folder are gone. Spyhop moves them into the new layout the first time it starts.
- **Starting a survey:** if the setup in use isn't saved as a template, or has changed since, Start New Survey offers to **save it as a template**, update the template it came from, or start without saving.
- **Survey details** now quietly record the template the setup came from, and whether the setup still matched it when the survey started. They already recorded the Spyhop version.
- **The map zooms to the open survey** when Spyhop starts with one open, active or ended.
- **Coastline (offline)** is now only a base map. It's no longer also an overlay, so the coastline is drawn only when it is the chosen map.
- **Reports:** saved reports are part of the setup in use, so the reports folder and its Refresh link are gone.
- **Clean-up before 1.0:** Spyhop no longer converts files from older versions. This drops:
  - VesLat/VesLon columns, `marks.csv`
  - Start rows added to old surveys
  - list entries and shortcut changes added once
  - extra map layers in `tile_sources.csv`
  - old report templates
  - config packs and templates older than 0.24
  - the `WhaleSurveyRecorder` folder name
  - old route styles and 0.23 sawtooth designs
  - old tab names
  - the `--auto-quit` option
  
  Templates now need Spyhop 0.28.0 or newer. Templates saved by 0.24–0.27 still work.

## 0.27.0 — 2026-11-09

- **Behaviors:** the checklist is now a single list you can work from the keyboard: ↑/↓ move, Space ticks, a letter jumps to the first behavior starting with it (press it again for the next), Enter saves. The filter box is gone. The highlighted behavior's **definition** is shown at the bottom. Definitions come from a new **Definition** column in `behaviors.csv` (Settings → Dropdowns → Behaviors): the built-in behaviors have one, and the column is added to existing lists.
- **Drop-down lists** opened from the keyboard no longer show two highlighted entries when the mouse pointer happens to be over the list; the mouse moves the one highlight when it moves.
- **New route** scrolls to the Design section (and says so), even when the editor was already empty.
- **Settings → Shortcuts:** the pre-fill boxes are wide enough for their text.
- **FILE input:** **Choose…** opens the computer's own file chooser. A path pasted with quotes (Windows' *Copy as path*) or starting with `~` works, and a missing file is reported when you apply. Spyhop's own raw NMEA logs replay at the pace they were recorded, using their time stamps; plain NMEA files are paced by their RMC/GGA/GLL/ZDA times. The status shows the line being replayed, and says when another input higher in the list is supplying the position (inputs higher up are preferred).
- **Uninstall and reinstall** (Settings → About): **Uninstall Spyhop…** removes the program, its Python set-up and its shortcuts; ticking a box also deletes the settings, lists, maps, overlays, routes, feeds and reports. Survey data is deleted only if that is ticked too and DELETE is typed, and a data folder you chose yourself is never deleted. **Reinstall a clean copy…** downloads the latest version from GitHub and replaces the program with it (keeping a zip of the old one), sets up its Python packages again and restarts. Your surveys are always kept, and your settings unless you tick reset. Neither can be used during a survey or on a git checkout.
- **Diagnostics:** the zip now includes `folders.txt`, a listing of Spyhop's folder and the data folder (survey files are only counted). It also includes the template history and list files, though not the observers list. Web addresses in the settings have their `?…` part removed, in case it holds a key.
- **Delete Survey Data…** is the new name of *Clear Survey Data…*.
- **American spelling** throughout (color, behavior, gray, center, meter…). The AIS statuses now read *Restricted maneuverability* and *Constrained by draft*.

## 0.26.0 — 2026-11-08

- **Lat and Lon:** the Sightings and Effort columns VesLat and VesLon are now **Lat** and **Lon**, so they suit any platform (vessel, plane, land station). Survey files from earlier versions are converted when they're opened (a backup of each original is kept), past surveys shown as overlays are read either way, and saved reports that use the old names keep working. The merged export already used Lat and Lon.
- **Seascape depths** no longer draws its OpenStreetMap background, so it looks the same online as offline.
- **Survey tab:** Folders now comes between the current survey and **Surveys in this folder**.
- **Refresh** is the name of every button that reads a folder again: Settings → Basemap and Tools → Routes (were *Look for new files*), and new Refresh buttons for the survey list, Tools → Overlays and Tools → Reports.
- **Tools → Instruments** links to the GPS / NMEA inputs in Settings → Inputs.
- **AIS:** the map's credits line names each AIS network once, without station IDs (the full source is still in each vessel's popup).
- **Tutorial:** a fuller *Try it with the simulator* section (it pointed to the wrong tab): switching it on, steering it, practicing a survey, and switching it off.

## 0.25.0 — 2026-11-07

- **Overlay colors:** in Tools → Overlays, click an overlay's color to draw it in another color on the map (↺ goes back to its own colors). The colors are kept with the map display, so they are remembered and travel in templates.
- **Sawtooth routes:** the return crossover now runs straight across the pattern, at right angles to the survey direction (090° or 270° for a survey heading 000°), onto the reciprocal sawtooth.
- **Quality Control → Fix** puts the ERROR row in the Effort table one second after the last good track point before the break, so in the merged export it comes after that track point rather than tying with it.

## 0.24.0 — 2026-11-07

- **"Config packs" are now called templates everywhere**: in Settings → Templates (**Use this template…**, **Update…**, **Save as a new template…**, **Get a template from the web**), in the docs (docs/CONFIG_PACKS.md is now **docs/TEMPLATES.md**) and in the code.
  - Templates are saved as **`<name>.spyhop-template.zip`** in a **`templates`** folder in the survey data folder; the old `config_packs` folder is renamed the first time 0.24 runs. Older `.spyhop.zip` files are still read.
  - Your settings for templates (web address, backup folder, the template in use…) carry over.
- **One `spyhop-config.json` in each template** holds everything that isn't a table: the format, the minimum Spyhop version and which optional parts it has, the record of changes, the shared settings, the network inputs, the map feeds, which online overlays are on, the map display and the saved reports. The lists and shortcuts stay as CSV files, and waypoints, routes and overlays as their own files. This replaces `spyhop-pack.json`, `spyhop-settings.json`, `spyhop-config.csv`, `display.csv` and the `reports` folder in a template (all still read from older templates).
  - **Map feeds travel as their address, name, color and refresh time only.** The saved copy of each feed's data (sometimes several MB) is no longer put in templates; each computer downloads the feed itself. Templates are now usually well under 100 KB.
  - Templates now need Spyhop 0.24.0 or newer (the lowest minimum version).
  - This computer's record of changes moved from `spyhop-config.csv` in Spyhop's folder to `settings/template_history.json`.
- **Sawtooth routes, reworked:**
  - **Survey direction** is now the way the whole pattern advances (it was the bearing of leg 1), and **Angle between legs** is the angle where one leg meets the next (it was the turn at each waypoint). The first leg goes to starboard or port of the survey direction. Sawtooth routes saved in 0.23 open as the same pattern.
  - **Return:** at the far end a short **crossover** leg, at a right angle to the last leg, leads onto the reciprocal sawtooth, which comes back through the outbound one, crossing each outbound leg at its middle.

## 0.23.0 — 2026-11-07

- **Tools → Routes:**
  - **Close route** (and **Close** on the route being edited in Saved routes) puts the route away: the editor is emptied and it's no longer drawn. It asks first if there are unsaved changes or the route is active. *Clear route* is now **Clear waypoints**.
  - New mode **Systematic — sawtooth (zig-zag)**: leg direction, leg length, turning angle at each waypoint, first turn to starboard or port, number of legs, and **one way** or **return** (a reciprocal sawtooth back from the far end, mirrored so the legs make a chain of diamonds). Saved and reopened like the other modes.
- **Map layers menu:**
  - One **Routes** entry switches the current route and the saved routes on or off together (replacing *Current route* and *Saved routes*); which routes are drawn is chosen in the Routes tab.
  - Overlays are in two sections, **Offline overlays** and **Online overlays**, like the map tiles.
- The **survey data folder** and **Spyhop folder** moved from the Survey tab to **Settings → General → Folders**; the Survey tab shows where surveys are saved, with a link there.

## 0.22.0 — 2026-11-07

- **Config packs hold a team's whole setup** (Settings → Templates), so every computer can be set up the same way from one small file:
  - **Shared settings:** lat/lon format, clock, bearing reference, distance unit, magnetic variation, tracking interval and breaks, effort reminder, keep awake / screen on, raw NMEA log. The pack's **network GPS / NMEA inputs** (UDP, TCP, gpsd) replace this computer's; serial ports, file replays and the simulator are never in a pack, and nor is the data folder.
  - **Map feeds** (with their saved copies) and **which online overlays are switched on** (set once when the pack is used).
  - **Waypoints, routes and overlays**, if you tick them when saving the pack. These are **only added**: any the computer already has (same name, or for feeds the same address) are kept, and nothing is removed.
  - A **minimum Spyhop version** (0.22.0 or newer): a computer with an older Spyhop won't use the pack until it's updated.
  - The check before using a pack lists what's added, replaced and kept, and the settings that change. Restoring the backup made before using a pack also removes what that pack added.
  - Offline charts stay out of packs. Packs and Spyhop are still only updated by hand.

## 0.21.0 — 2026-11-07

- **Online overlays**, in a new section of **Settings → Inputs** and in the map's layers menu:
  - **AIS vessels** from Open Waters AIS (free, no account): the vessels in view, every 30 s, colored by type and pointing the way they're heading; click one for its details and its distance and bearing from you. Option to hide vessels that aren't moving.
  - **Weather radar**: US (NOAA NEXRAD, via the Iowa Environmental Mesonet, every 5 minutes) and worldwide (RainViewer, every 10 minutes), with an opacity setting.
  - **Map feeds**: add any ArcGIS FeatureServer / MapServer layer or service, or a GeoJSON file, with its own color and refresh. Ready-made: NOAA's **right whale Seasonal Management Areas** (shown solid while in effect, dashed otherwise) and **right whale Slow Zones / DMAs** (NEFSC). The last copy of each feed is kept, so it still shows offline.

## 0.20.0 — 2026-11-07

- **Tools → Routes** (was Route) keeps any number of routes, in a new `routes` folder in Spyhop's folder (one GPX file each, so a route can also go straight to a chart plotter).
  - **Saved routes** at the top of the tab lists them, with mode, waypoints, length and date. **Show** puts any of them on the map on every tab (in their own colors; *Saved routes* in the layers menu); **Open** loads one to edit or activate; **Zoom to**; **Delete**.
  - **Save route** / **Save as new…** / **New route** in the editor; the route being edited is marked, with *changed* until it's saved, and Spyhop asks before discarding changes.
  - GPX files copied into the folder are listed after **Look for new files**.
  - **Save as map overlay** is gone: show a saved route instead. (Overlays saved from routes before stay in Tools → Overlays.)
  - In the layers menu, *Route* is now *Current route*.
- **Status bar font size** in Settings → General → Text size.
- The Summary's title no longer says "(ended)".

## 0.19.0 — 2026-11-07

- **Tools → Filter is now Tools → Reports**, and the old Reports tab, its JSON report templates and the code behind them are gone. Tools: Waypoints, Overlays, Route, Instruments, Quality Control, Summary, Reports.
  - Saved filters are now **saved reports**, kept in the `reports` folder in Spyhop's folder (0.18's `filters` folder is moved in). Old report templates there are moved to `reports/old_report_templates` and no longer used.
  - Config packs carry saved reports as `reports/*.json`; 0.18 packs (`filters/`) still work, and old templates in older packs are ignored.
- **Run Reports…** at the top of the tab saves several saved reports at once: choose the reports, the formats (CSV, HTML, PDF) and the folder (the exports folder or one you pick). It remembers your choices.
- New column **Time (formatted)**: `2026-11-07 10:54 EST` (to the minute, with the time zone).
- The tab no longer shows "n of N sightings" or the "Sightings: …" line, and saved HTML/PDF pages no longer have that line.
- Saved pages show one **Date** for a one-day survey (a range only when it runs over several days) and include the **chief scientist's email**.
- Export Data… lists saved reports (as CSV); its PDF/HTML choice is now for the summary only.

## 0.18.0 — 2026-11-07

- **Tools → Summary** is its own tab again (after Quality Control); Ctrl/Cmd+4 opens it. Reports no longer has a Summary tab.
- **Tools → Filter** (new) shows part of a table and exports it:
  - pick **Sightings**, **Events** or **Effort**, then species or event types (chips show the codes in this survey and how many of each), the columns and their order;
  - **more conditions:** on effort only, a time range, and rules on any column (*is*, *contains*, *is blank*, *is more than* and so on);
  - the result updates as you go and as records come in, with totals under number columns; click a row to show it in its table;
  - **Export CSV…**, **HTML…** or **PDF…** (in the exports folder);
  - **saved filters**, by name, in a `filters` folder in Spyhop's folder: Right whales, Blue whales, Dead birds and Gear to start (the same as the reports). They travel in config packs and can be included in Export Data… as CSV.
- Tools → Reports is unchanged for now, so the two can be compared; Filter may replace it.
- Saved report pages of a survey still under way said "still acti" for its end date; they say "still active".

## 0.17.0 — 2026-11-07

- **Settings → Basemap** (new tab after General) holds the downloads for offline use and the charts folder, moved from General.
- The map's layers menu lists base maps under **Online map tiles** and **Offline map tiles** (the files in the charts folder, and the built-in coastline). Downloaded areas no longer need "(offline)" in their names.
- Charts folder: **Select** (was Preview) puts a chart on the map, without the dashed outline; the chart on the map is marked *On the map*. **Delete** removes a file from the folder, after asking.
- **Tools → Overlays** (new tab after Waypoints) holds the map overlays and past surveys, moved from Waypoints. Each overlay can be **shown or hidden** (remembered), zoomed to or removed; Show all / Hide all.
- Route: the start position is chosen in the Manual trackline and Systematic trackline sections (the vessel's position, or the first point clicked / a fixed point), no longer in Design.

## 0.16.0 — 2026-11-07

- **Downloaded map areas are saved in the charts folder**, one `.mbtiles` file per area, named when you download (Settings → General → Map and offline charts). Downloading again with the same name adds to the file. Esri and NOAA downloads are standard MBTiles files; a Seascape download also holds its style and label fonts, so it draws from the file alone. Copy a file to another computer's charts folder to use it there.
- **A list of the charts folder**, with what each file was made from, its zooms, tiles, size and date, and the totals. **Preview** shows one file on its own, zoomed to its area. **Look for new files** picks up files copied in without a restart, and each file is its own "… (offline)" layer in the layers menu.
- Online layers use a downloaded area's tiles before going online.
- A map server that can't be reached is skipped for a few seconds without holding up the others.
- Instrument plots close when you click outside them.
- The summary and reports no longer show "null" where a section has nothing in it (e.g. no right whales sighted).

## 0.15.0 — 2026-11-07

- **New tab layout.** The top row is now Sightings, Effort, Events, **Survey**, **Tools** and **Settings**, in place of one Survey tab holding ten others.
  - **Survey:** start, end, open and export surveys, the survey details, the surveys in the data folder, and the folders (formerly Survey → File).
  - **Tools:** Waypoints, Route, **Instruments** (formerly NMEA: live readings and the raw NMEA log), Quality Control and Reports.
  - **Settings:** **General** (formerly Settings), **Inputs** (the GPS / NMEA inputs, moved from NMEA), Shortcuts, Dropdowns, **Templates** (the config packs, moved from Survey → File) and About.
  - Tools and Settings each reopen the tab you used last. Keyboard shortcuts that open a tab keep working (Ctrl/Cmd+4 Reports, Ctrl/Cmd+5 General).

## 0.14.0 — 2026-11-06

- **Config packs are kept in a folder and listed.** They live in the `config_packs` folder of the survey data folder. Survey → File → Config packs (formerly Group config) lists them, with each one's latest change, whether it matches this computer's config, and which is in use.
- From the list: **Use this pack…** (with the same check, warning and backup as before), **Overwrite…** with this computer's config, and **Download**. **Save this computer's config as a new pack…** replaces "Make a pack from this computer…".
- Packs are saved as `<name>.spyhop.zip`: still ordinary zips, but easy to tell apart. Packs named `.zip` or `.spyhop` are read too.
- A pack pulled from the web is also kept in the folder, so it can be used again offline.
- Backups now go in `config_packs/backups` (unless you chose a folder), are listed, and can be restored with one button. Older backups stay in the `config_backups` folder in Spyhop's folder.

## 0.13.2 — 2026-11-06

- The map readout shows the water depth at the cursor, next to the scale bar, when the Seascape layer is shown. It reads Seascape's depth tiles, so it works offline wherever the map has been viewed or downloaded.
- More contour lines on the Seascape layer get their depth labels.

## 0.13.1 — 2026-11-06

- The Seascape layer no longer shows spot depth soundings; depth shading and contours stay.

## 0.13.0 — 2026-11-06

- **New default map: Seascape depths (feet)**, Open Waters' Seascape bathymetry with depth shading, contours and soundings in feet. It's drawn with MapLibre GL (bundled, BSD license). Its style, tiles and fonts go through Spyhop's tile cache, so they work offline once viewed or downloaded. Not for navigation.
- Removed **NOAA charts (tiled)**, which no longer works, and **OpenSeaMap seamarks**. "NOAA charts (dynamic)" is now called **NOAA charts**.
- **Downloading map areas for offline use was fixed and reworked** (Survey → Settings → Map and offline charts):
  - **What was wrong:** a download kept nothing when "save tiles as you view them" was off. Zoomed in past the default highest zoom, it got no tiles at all. And it gave no reason when tiles failed.
  - **What you can set:** choose the zoom range. Spyhop shows how many tiles that is before you start, and respects each layer's top zoom.
  - **While and after it runs:** a progress bar, then a summary of what was saved, what had no data, and what failed and why. Dropped connections are retried.
  - **Seascape** can be downloaded too.
- **With no internet, the map stays quick.** After repeated failed connections, Spyhop answers from the saved tiles at once for a short while, rather than waiting on each tile.

## 0.12.0 — 2026-11-06

- **Survey → Shortcuts** is now an editor.
  - Click a shortcut's keys and press new ones, choose what it does from a list, and set pre-fills.
  - Add, delete and reorder shortcuts, restore the defaults, and Save.
  - Keys used twice, keys without Mod or Alt, and unknown actions or columns are refused, and keys the browser may take are marked.
- **Survey → Dropdowns** (new, after Shortcuts) edits the Species, Events, Behaviors and Observers lists.
  - Add, remove, reorder and sort entries, and pick colors.
  - Names and codes must be unique.
  - **While a survey is under way the lists are grayed out and can't be changed.**
- The CSV files can still be edited in a spreadsheet for big changes.
- Group config: a GitHub link to a `.zip` file in a repository now downloads that file alone, not a zip of the whole repository.
- **Group config moved to Survey → File.** **Make a pack from this computer…** now asks for your name, what changed and the file name. It fills in which files changed since the last pull or pack, and adds the row to `spyhop-config.csv` itself.
- The **Config files** section is gone from Settings. Survey → Shortcuts and each Dropdowns list have an **Open** button for their file and **Reload from the file**.
- The online map layers are now built into Spyhop, and `tile_sources.csv` is no longer created or shared in group config packs. Extra layers in an existing `tile_sources.csv` are still added.

## 0.11.0 — 2026-11-06

- **Group config** (Survey → Settings): a team keeps its config files on the web, and each computer pulls them.
  - What can be shared: the species, event types, observers and behaviors lists, shortcuts, map display, map sources and report templates.
  - Where the pack can be: a public GitHub repository (or a folder in one), a Dropbox or Google Drive link, a zip on a website, or a zip or folder on this computer.
  - **Check for new config** shows each file that would be added, changed or removed (with row counts), the pack's recent changes from its `spyhop-config.csv`, and any problems. A pack with problems can't be pulled.
  - **Pull and overwrite** replaces this computer's copies of the pack's files, with no merging. A pack's report templates replace all of this computer's templates. It can save a backup zip first, in a folder you choose. A backup can be pulled again to undo.
  - Pulling during a survey is allowed after a warning. Survey data and personal settings are never changed.
  - **Make a pack from this computer** downloads the current config files with a starter `spyhop-config.csv`, a plain CSV of Date, Changed by, Files and Notes.
  - See docs/CONFIG_PACKS.md.
- The Spyhop folder and the survey data folder are now both in **Survey → File → Folders**, no longer linked from Settings → Config files. Config files gained a link to the report templates folder.

## 0.10.1 — 2026-11-06

- **Summary as PDF** (Reports → Summary → Save as PDF…, and in Export Data…): the map is made for paper.
  - It's zoomed to the extent of the survey.
  - It uses the Esri Ocean basemap when there's internet, and the offline coastline otherwise (a note under the map says which).
  - The points have no text labels, and a legend of the point symbols (by species and event type, with counts) sits under the map.
  - The HTML summary is unchanged: interactive, with labels and popups.

## 0.10.0 — 2026-11-06

- **Survey → Settings → Sleep:** Spyhop can stop the computer going to sleep, which would stop the trackline and NMEA recording.
  - **Keep the computer awake:** *During a survey* (the default: from Start until End, or until the survey is closed), *Always* (whenever Spyhop is open) or *Never*.
  - **Keep the screen on too** also stops the screen turning off.
  - The setting shows whether it's holding the computer awake now. Closing a laptop's lid still puts most laptops to sleep. When Spyhop quits or crashes, the computer's own sleep settings apply again.
  - Uses `caffeinate` on macOS, a power request on Windows and `systemd-inhibit` on Linux.

## 0.9.2 — 2026-11-06

- **Survey → About → Updates:** **Check for updates** looks for a newer Spyhop at github.com/hansenjohnson/spyhop (the latest release, or the main branch until there is one) and shows what's new.
  - **Install** downloads it, keeps a backup of the current version (in Spyhop's `updates` folder), installs it without touching your surveys, lists or settings, and installs any new Python packages.
  - **Restart Spyhop now** (Mac and Linux) restarts it in the same window, and the page reloads by itself. On Windows, start Spyhop again from its icon.
  - A copy that is a git checkout is updated with `git pull`.
  - Optional: *Check when Spyhop starts*.

## 0.9.1 — 2026-11-06

- **Route waypoint popups show an ETA:** the time at which the vessel reaches that waypoint following the route from where it is now, at the survey speed, with the time and distance to go. A waypoint already behind the vessel says *passed*.
- **Off-effort tracklines** are now solid by default, and thinner than on effort (1.5 px against 3 px).
- **Line styles:** each of the on- and off-effort tracks can be solid, dashed, dotted or dash-dot, set in Settings → Map display → Trackline, next to its color, width and on/off. The HTML summary uses the same styles.
- **Settings → Map display** now holds everything about the map's look (markers, trackline, lines and vectors, fading). Font sizes moved to their own *Text size* section.
- **Waypoints no longer fade.** Fading applies only to the trackline, sightings and events.
- **The merged CSV includes the track:** one `Track` row per track point, with position, new `SOG` and `COG` columns, its Effort label and the conditions in force at the time, in time order with the other records.

## 0.9.0 — 2026-11-06

- **Reports has its own row of tabs:**
  - **Summary**, then **Gear** (gear reported or recovered), **Dead Birds**, **Right whales** and **Blue whales**
  - Each tab has **Save as HTML…** and **Save as PDF…** (PDFs are printed by Chrome or Edge), and each is offered in **Export Data…**, as HTML, PDF or both.
  - The reports are JSON definitions (`spyhop/report_defs/`), run by `spyhop/reports.py`, which is separate from the rest of Spyhop. A group adds, changes or hides reports in the **reports folder** inside Spyhop's own folder, without touching the code. The Summary can be saved as a PDF too.
- **Species:** **Dead bird** (DEBI) was added, and is added to existing species lists.
- **Observers:** **NA** (None) is a placeholder for an empty watch position. It can fill several positions at once without a QC error, and isn't counted as an observer on watch. It was added to the default observers list.
- **Survey → About** has a **tutorial**: finding your way around, the simulator, config files, routes, starting a survey, recording, ending, error checking, reports and export. It's also in `docs/TUTORIAL.md`.
- **Documentation for sharing on GitHub:**
  - a new README (description, development status, features, system requirements, installation for Mac and Windows, starting a survey)
  - a full user guide (`docs/USER_GUIDE.md`), developer notes (`docs/DEVELOPERS.md`), a `.gitignore` and a new screenshot
- **Code clean-up:**
  - removed unused functions, imports, styles, a duplicate map method and the old `/api/survey/new` alias
  - the browser finding code moved to `spyhop/browser.py`

## 0.8.0 — 2026-11-06

- **Clock:** Settings → Clock can follow the **platform's position**. Spyhop finds the time zone there from an offline map, including daylight saving; at sea it uses the nearest coast's zone, up to 150 nm out, and the nautical zone beyond that. You can also pick **any fixed UTC offset**, from UTC−12:00 to UTC+14:00, including half and quarter hours.
- **Trackline breaks:**
  - New settings: break the trackline above **30 kn** (a GPS jump) or after **120 s** without a position. These breaks are left out of the map and of the summary distances.
  - Quality Control lists each jump or gap, and a GPS that jumps away and comes back counts as one. Its **Fix** button adds an **ERROR** row to the Effort table for that stretch, plus a row that puts the effort back. ERROR stretches count as off effort and aren't drawn.
- **Quality control:**
  - The duplicate check now only flags a sighting entered twice (same time, species, number and position). Two sightings of the same species close together are fine.
  - Removed the "FieldID used for two species" check.
  - New check: a sighting further away than the visibility recorded at the time.
- **Route:**
  - Click a waypoint of an active route for a popup: its name and position, its distance and bearing from the vessel (kept up to date), and **View the route**.
  - The default look is gray and dotted.
  - **Import GPX…** loads a route. One exported by Spyhop comes back exactly as it was designed; any other GPX loads as a manual route.
- The Vis column no longer wraps.
- On start, the launchers install any Python packages a new version needs (this version adds `tzfpy`, the offline time-zone map).

## 0.7.0 — 2026-11-06

- **Planning is now Survey → Route**, with:
  - **Activate route:** locks the waypoints (no dragging or editing) and keeps the route on the map from every tab. Deactivate to edit it again.
  - a **Route** entry in the map's layers menu to show or hide it
  - **Appearance:** color, line style (solid, dashed, dotted, dash-dot), line width and waypoint size, also used in saved overlays
  - **Clear route**
  - right-click the map → **Start route here**, which opens the Route tab with that point as the start
- **Summary moved into Reports.** Ctrl/Cmd+4 now opens Reports, and existing shortcuts are updated.
- The summary has a **North Atlantic right whale sightings** table: time, position, number, calves, field ID and notes for each sighting (also in the HTML summary).
- **Past surveys as overlays:** Survey → Waypoints lists the other surveys in the data folder, each with **Add as overlay** (its trackline, sightings and events).
- **Opening an old survey zooms the map to it.**

## 0.6.0 — 2026-11-06

- **Survey → Planning:** design tracklines.
  - **Manual:** click waypoints on the map; drag them to move them.
  - **Systematic:** parallel legs from a start point, with direction, number of legs, leg length, spacing, and which side the next leg goes to.
  - **Both:** choose the survey speed and whether to start from the vessel or from the first point. A table shows each leg's course, distance and time, with running totals and ETAs.
  - Save a plan as a **map overlay** and/or **export it as GPX** (waypoints plus a route).
- **Survey → About** is a tab of its own (it was in File). The version badge in the status bar opens it.
- The Survey tabs are now in this order: File, Settings, Shortcuts, Waypoints, Planning, NMEA, Summary, Quality Control, Reports, About.
- Removed the 📂 overlay button from the map; overlays are imported in Survey → Waypoints.
- Overlays honor simple style properties (`stroke`, `stroke-width`, `marker-color`, `dash`), so saved plans keep their orange dashed look.

## 0.5.0 — 2026-11-05

- **Version number**, shown in the status bar, the window title and Survey → About. Spyhop says when it has been updated.
- **Diagnostic logs:** `logs/spyhop.log` in Spyhop's folder, rotated at 5 MB. It records:
  - start-up details and errors
  - slow moments
  - errors from the Spyhop window
  - a performance snapshot every 5 minutes
  - hard crashes (to `logs/crash.log`)

  **Save diagnostics…** (now in Survey → About) bundles the logs and settings (no survey data) to send with a bug report.
- **NMEA plots:** click an instrument reading in Survey → NMEA to plot it since the start of the survey. Readings are saved every 5 s to `<survey>_instruments.csv`.
- **Marks are now Waypoints**, in Survey → Waypoints, together with the map overlays. `marks.csv` is renamed `waypoints.csv`.
- **Negative bearings** are accepted: −10 is stored as 350, which is handy for relative bearings to port.
- **Map popups** show only the essentials: time, position, species and number (or event and ID), the current distance and bearing from the vessel, and a link to the row.
- **Merged CSV:** times are read more leniently, and sightings before any effort row are labeled "no effort row yet". The file also gains a SpyhopVersion column.
- Removed **Quit Spyhop**; close the Terminal window instead.
- The survey details file records which Spyhop version started the survey and which last saved it.

## 0.4.0 — 2026-11-05

- A **Spyhop icon** (Applications/Desktop on a Mac; Desktop/Start menu on Windows) that opens Spyhop in Terminal.
- **Export dialog:** separate CSVs, merged CSV, GPX, GeoJSON and the HTML summary, as one file or a zip.
- **Survey → NMEA:** instrument readings, a raw NMEA log and the GPS inputs.
- **Quality control check.**
- Gear Reported and Gear Recovered event types.
- **Survey sub-tabs:** File, Settings, Shortcuts, NMEA, Summary, Quality Control, Reports.
- Much faster map: the coastline is drawn only in view.

## 0.3.0 — 2026-11-05

- **Survey lifecycle:** Start and End effort rows, Start/End/Close/Open, crash recovery.
- Survey details (platform, organization, chief scientist and email).
- A choosable data folder.
- The HTML summary with an offline map.
- The track CSV records Start/ON/OFF/End; exports leave out RowID.
- Tidier Settings layout.

## 0.2.0 — 2026-11-04

- FieldID and event IDs, a local/UTC clock, and live Summary counters with observers and conditions.
- Graticule, heading vector, sighting lines, FieldID lines and fading.
- The GPS simulator with a fixed heading.
- Minimize/maximize instead of map-only and log-only views.
- Renamed to **Spyhop**.

## 0.1.0 — 2026-11-04

First build: a Python rebuild of the OpenCPN spotter plugin. It has the Leaflet map, the data tables, NMEA input, CSV storage with undo/redo, and offline charts.
