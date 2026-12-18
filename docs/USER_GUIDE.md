# Spyhop user guide

Spyhop records a vessel-based (or aerial, or shore-based) marine mammal survey: sightings, effort and conditions, events, the trackline and instrument readings, all against a live chart. This guide starts with a **Quick start** that walks through a whole survey, then covers every part of Spyhop in detail. It's also in Spyhop itself, under **Settings → Guide**. For installing Spyhop and Python, see the [README](../README.md).

A word used throughout: a **template** is a team's data collection in one file: what is recorded and what the values mean (the drop-down lists, the data tables, the reticles and a few data settings), and the team's protocol (rules, combining resights, what exports need to know, keyboard shortcuts). Everything in the **Template** tab is the template; nothing in **Settings** is, so anyone can change a setting without changing the data or the template. Every computer always has a *current template*, which is what you change when you edit a list in Template → Dropdowns or a table in Template → Tables. See [Templates](#templates).

## Quick start

### a. Find your way around

The window has **three panes** under the status bar:

- **Map** (top left): the vessel, its trackline (in the color of each effort value, thinner off effort), sightings, events and waypoints.
  - The layers button (top right of the map) switches what is drawn: the platform, track, sightings, events, other GPS sources (drones, buoys…) and overlays. The map tiles underneath are chosen in **Settings → Basemap**.
  - The buttons on the left: ⌖ follow the vessel, 📏 measure, ◎ range rings, ⤢ zoom to the whole survey.
  - Right-click the map to add a sighting, event or waypoint there, or to measure from there.
- **Survey, Template, Settings and Tools** (top right):
  - **Survey** holds the survey: **Current** (start, end and export it) and **Saved** (the saved surveys).
  - **Template** holds the template: **Current** (using, saving and sharing templates), **Online** (official templates and templates from the web), **Configuration**, **Shortcuts**, **Dropdowns**, **Tables**, **Rules**, **Resights**, **Reports** and, when the NARWC export is switched on, **NARWC**.
  - **Settings** holds this computer's own choices: General, Basemap, Inputs, Audio, Sharing, Backups, Guide (this guide) and About.
  - **Tools** holds Waypoints, Overlays, Routes, Reminders, Instruments, Resights, Error check and Summary.
  - The **?** beside a heading explains that section: hover to read it, click to keep it open.
- **Data tables** (along the bottom): **Sightings**, **Effort**, the template's own tables (**Events** in the default template), and the **Log** (when shown) and **Audio** (the voice recordings, when audio recording is on), made from the others.
- **Status bar** (top): time, position, speed and course, the reminders (Weather, the conditions check, and your own), the survey name, tracking and the effort in force.
  - If the GPS fix is lost, it says **NO GPS** or **GPS LOST**. If the computer's clock is more than 2 seconds off the GPS time, it says so.
  - Click the version number for Settings → About.

### b. Try it with the simulator

You don't need a GPS to try Spyhop. The simulator is a pretend vessel that steams on a fixed heading and speed, sending positions just as a real GPS would, plus made-up depth, wind, weather and engine readings. Use it to learn Spyhop, to train observers, or to test a setup before a survey.

**Switch it on**

1. Open **Settings → Inputs**. A new Spyhop lists a **GPS simulator**, not in use: tick it (or click **+ Add input**, name it and change its kind to **SIMULATOR**).
2. Its settings are four boxes:
   - **Heading °T** and **Speed kn**: the course and speed it steams (for example 090 and 10).
   - **Start lat** and **Start lon**: where it starts, in decimal degrees (for example 41.9 and −70.33, in Cape Cod Bay; west and south are negative).
3. Set its **Role** to **Primary** (the input that gives the platform's position), and click **Apply** (it reads **Apply — unsaved changes** until you do). The vessel appears on the map and starts moving. The map follows it while the **⌖** button on the map is on (Ctrl/⌘+Shift+C centers on it once).
4. Open **Tools → Instruments** to see the readings it sends.

**Steer it**

- To turn, change **Heading °T** (or **Speed kn**) in Settings → Inputs and click **Apply**. The vessel turns at once, from where it is: it doesn't jump back to the start.
- To follow a planned route, turn at each waypoint as you would at sea (Tools → Routes shows the course of each leg).
- To move it somewhere else, change **Start lat** / **Start lon** and click **Apply**; it starts again from there.

**Practice a survey**

1. In **Survey → Current**, click **Start New Survey…** and call it something like *Practice*.
2. Record effort, sightings and events as described in *Record data* below: the simulator's positions, times and readings fill in the rows like a real GPS.
3. When you're done, **End Survey…**, then try the **Error check**, the **Summary** and **Export Data…** on it.
4. To get rid of it, open it and click **Delete Survey Data…**.

**Switch it off**

Untick or delete the simulator in Settings → Inputs, make your real GPS the **Primary**, and click **Apply** before a real survey. While the simulator is the primary, its pretend positions go into the data like real ones.

### c. Set up your template

The lists, tables, rules and shortcuts Spyhop records with are the **current template**. If your team shares a template, start with that:

- **Template → Current → A template from the web:** paste the address your team gave you and click **Check** (or click **Check** on one of the **Official templates**). Spyhop shows what would change; **Pull it** makes it this computer's current template (a backup of the old one is kept).
- Or, for a template file you've been sent, put it in the templates folder (**Open the templates folder**), click **Refresh**, and click **Select** on it.

To change the template yourself:

- **Template → Dropdowns:** the Species, Events, Behaviors, Cues and Crew lists; count precision, ID reliability and photos; the Effort, Visibility, Sea state, Cloud, Weather and Glare lists; Reticles; and lists of your own (**+ New list**). The coded lists carry standard codes behind readable labels. Edit, add, reorder, hide or remove entries, then click **Save**.
- **Template → Tables:** the data tables. Relabel or switch off Sightings and Effort columns and set Effort's watch positions; add your own tables from presets: **Events** (in the default template, for any event), **Drones**, **Casts** (CTD), **Acoustics** (drifters), **Photos** (photo passes of a sighting), **Follow** (surfacings, blows and dives of a followed whale), **Blow**, **Poop**, **Biopsy**, **Matching** (known individuals in each sighting), or a blank one. Tables whose rows are events (a drone flight, a CTD cast…) make the **Events** tab and the event markers. See [Custom tables](#custom-tables).
- **Template → Shortcuts:** the keyboard shortcuts, including ones that start a sighting of a given species.
- **Template → Rules:** your team's own checks, such as "every CTD cast has an ID" (see [Rules](#rules)).
- **Template → Configuration:** the track point interval, magnetic variation, altitude unit, whether the survey monitored every species shown, and the export tools (the NARWC export).
- **Template → Resights:** links to resights and how a sighting and its resights are combined.
- **Template → Reports:** the team's saved reports.

Settings (Settings → General and the rest), the map display and reminders are this computer's own: they aren't in the template, so changing them never changes it.

The lists can't be changed while a survey is open (only their colors, groups and Shown ticks), so set them up beforehand; most lists have an **Other** entry for anything unexpected. When it's ready, **Template → Current → Save as a new template…** keeps it as one file to share with the team. See [Templates](#templates) for the details.

### d. Plan a route

1. Open **Tools → Routes**. Saved routes are at the top; design a new one under **Create New Route**.
2. Set the **survey speed**, and choose **Manual**, **Systematic — parallel legs**, **Systematic — sawtooth** or **Systematic — area**:
   - **Manual:** set the **start point** (type it, **Pick on the map**, or **Use the vessel position now**), click **Add points on the map** and click each waypoint. Drag them to adjust.
   - **Systematic — parallel legs:** set the start, the direction of the first leg, the number of legs, leg length and spacing. Spyhop draws back-and-forth lines.
   - **Systematic — sawtooth:** set the start, the survey direction (the way the pattern advances), leg length, the angle between legs and the number of legs, one way or with a return back through it. Spyhop draws a zig-zag.
   - **Systematic — area:** draw the survey area on the map, then set the direction and spacing of the lines: Spyhop fills it with parallel lines, joined end to end.
3. The tables show each leg's course, distance and time, the totals and the finish time.
4. Click **Activate route**. The waypoints lock, the route stays on the map from every tab, and clicking a waypoint shows its distance and bearing from the vessel. For times, navigate along it (Tools → Routes → **Navigate along this route**).
5. **Save route** (at the bottom) keeps it in the routes folder. **Export GPX…** downloads a copy for a chart plotter.

### e. Start a survey

1. In **Survey → Current**, click **Start New Survey…**.
2. Enter the survey name in your team's own convention (it becomes the start of the file names), and the survey details: platform name and type, organization and chief scientist. For a **stationary** platform (a shore station or tower), you can type its position instead of using a GPS. (The observers' eye height is **Default observer altitude** in Settings → General.)
3. Spyhop checks the GPS and the computer's clock, offering to set the clock to the GPS time if it's more than 2 s off. It then adds the **Start** row to the Effort table, starts the trackline and opens the Effort tab.

If Spyhop is closed or crashes during a survey, it reopens the survey the next time and asks whether to continue.

### f. Record data

- **Effort:**
  - choose the effort value (ON, TRANSECT, DIRECTED, PHOTO-ID, FOLLOW or OFF by default, from Template → Dropdowns → Effort), or add a row with Ctrl/⌘+Shift+F, which toggles between on effort and OFF and copies the current conditions
  - fill in visibility, sea state, weather, glare and who is at each watch position (Port, Recorder and Starboard unless the template has others)
  - a countdown in the status bar reminds you to update the conditions (**Weather**, every 30 minutes; Tools → Reminders also has your own, such as a watch change)
- **Sightings:**
  - click **Add row**, Ctrl/⌘+Shift+S, or a species shortcut; the time and vessel position fill in
  - type the species, number, bearing and distance; Spyhop works out the animals' position (SigLat/SigLon) and draws it
  - or right-click the map where the animals are
  - another look at the same animals is a **resight**: select the first sighting and click **Add resight** (Ctrl/⌘+Shift+L), so they're counted once
- **Events** (CTD casts, drone flights, tags, moorings…): add a row in the event's own table, such as **Drones** or **Casts**, after Effort in the data pane; anything without a table of its own goes in **Events** (Ctrl/⌘+Shift+V, or right-click the map → **Add event here**). A time column with a **Now** button (a drone's landing, a drifter's recovery) is filled in with a click, or Enter, when it happens. The **Events** tab lists every event of every table in time order; it's read only: click an event's **ID** to go to its row.
- **Samples and photos** linked to a sighting (Photos, Blow, Biopsy…): select the sighting, open the table and click **Add row**: the new row is linked to it.
- **Editing:**
  - Enter or double-click edits a cell, and Tab moves on. Drop-downs filter as you type.
  - Each table has **Undo** and **Redo**.
  - Type `14:05` in a time cell to change only the time of day.
- **Instruments:** **Tools → Instruments** shows depth, wind, water temperature and so on, from every input. Click one to plot it.

### g. Record by voice (optional)

When there's no time to type, press **F9** (a sighting), **F10** (effort), **Shift+F9** (an event) or **Shift+F10** (a note), or **● Record** in a table's toolbar, and speak; press again (or pause) to stop. The row is added at the press, with that moment's time and position, and the recording is kept with it in the **Audio** table: listen with the **▶** in the row.

With **speech to text** set up (once per computer, with internet: Settings → Audio → Speech to text → install the engine, download a model, tick *Transcribe recordings on this computer*), what you said is read into the row on the laptop itself, with no internet: "humpback, three, one calf, bearing two seven zero, two miles, travelling". Cells filled from speech are tinted orange until you check them: **Enter** keeps a value, or type over it. See [Voice recording](#voice-recording).

### h. Take photos (optional)

With **Settings → General → Images** on, select a row and click **📷** in its table's toolbar: take a photo (on a phone or tablet) or choose an image, add a caption, and it's kept in the **Images** table, linked to that row. See [Images](#images).

### i. Enter data from other devices (optional)

A tablet on the back deck or a second laptop can join the survey over the vessel's Wi-Fi: **Settings → Sharing → Let other devices on this network connect**, then scan the QR code on the other device. It watches, view only, until you trust it: on the device tap **View only** in the status bar, name it and **Ask the laptop**; on the laptop **Approve** it with **Events** access (the template's tables: casts, drones, samples) or **Full** (every table, and starting and ending the survey). New rows still take their time and position from the laptop's GPS. On a metered network, set **Internet use** to Low data or No data first (see [Internet use](#internet-use)). See [Sharing with other devices](#sharing-with-other-devices).

### j. End the survey and check for errors

Open **Tools → Error check** and click **Run error check** (or click **Check** at the right of the data tables' tabs). It lists **errors** (must fix: blanks in columns that need a value, values that aren't in the lists, impossible numbers), **warnings** (probably wrong: a sighting beyond the visibility, positions on land, GPS jumps) and **notes** (worth a look). Your team's [rules](#rules) are checked too. **Show** takes you to the row. A GPS jump or gap has a **Fix** button, which marks that stretch with an ERROR row in the Effort table: the trackline is broken there and the stretch counts as off effort.

Then, in **Survey → Current**, click **End Survey…**. This adds the **End** row and stops the trackline. An ended survey can still be corrected, and deleting the End row makes it active again. **Close Survey…** puts a survey away without ending it.

To review it, click **Replay Survey** (see [Replaying a survey](#replaying-a-survey)): the map plays the survey back while you correct the tables.

### k. Summary, reports and export

- **Tools → Summary** (Ctrl/⌘+4): totals, survey details, species, observers, conditions and right whale sightings. **Save as HTML…** (with an interactive map) or **Save as PDF…**.
- **Template → Reports** picks part of a table: choose the table, click the species or event types you want, pick the columns and any conditions, and **Export CSV…**, **HTML…** or **PDF…**. **Save report…** keeps it by name; **Run Reports…** saves all your saved reports at once. Reports work during the survey too.
- **Survey → Current → Export Data…** saves the separate CSV files (one per table), a merged time-ordered CSV with the conditions on every row, GPX, GeoJSON, the summary and your saved reports, in one zip (with folders for the separate CSVs, the NARWC file and reports).
- **Survey → Current → Save Survey Package…** saves the whole survey as one file, to open on another computer with **Open Survey Package…**.

Your data are always on disk as plain CSV files in the survey's own folder (**Survey → Saved → Open Data Folder**), saved as you type, with a copy of the template the survey was started with.

### l. Keep Spyhop up to date

Spyhop doesn't look for updates by itself: check before a field season, or to get a fix, in **Settings → About → Updates → Check for updates**. **Install** it and restart Spyhop when it asks. Your data and settings aren't touched, and the old version is kept as a backup. It's best to update between surveys, with internet.

## What's on screen

### The three panes

The **map** (top left), **Survey, Tools and Settings** (top right), and the **data tables** (Sightings, Effort, the template's tables, the Log and Audio, across the full width at the bottom so their columns have room). A data table and a Survey/Tools/Settings page show at the same time (e.g. Sightings below, Tools → Summary above).

- **Resize:** drag the bar between the map and Survey/Tools/Settings, or the bar above the data tables (or click a bar and use the arrow keys; double-click it for the starting size).
- **Minimize** (▁, the larger buttons at the right of a pane's header): the map or Survey/Tools/Settings shrinks to a thin strip at the side and the other takes the top (click the strip to bring it back); the data tables shrink to their tab bar (click a tab, or ▴, to bring them back; Ctrl/⌘+Shift+M toggles it). With both top panes minimized, the data tables get almost the whole window.
- **Maximize** (□): one pane fills the window; ❐ restores the three panes. Going to a tab in a hidden pane (e.g. with a shortcut) brings it back.
- **Reset the pane sizes** (Settings → General → Tables) goes back to the starting sizes; double-clicking a bar puts just that one back.
- The sizes and which panes are minimized are kept **on this computer** (like column widths), since they depend on the screen.
- **Bottom of the data pane:** a description of the selected column (e.g. what **Ref** means; not on a phone, to leave room for the table). Start, End, Close, Export and Delete are in **Survey** only, so they can't be clicked by accident.

### Status bar

- the time, with its zone (e.g. `14:31:05 EST`; choose the clock in Settings → General), and the position, with a warning if there is **NO GPS**, the **GPS is LOST** (no fix for 10 s), or the position is **NOT MOVING** (the GPS stopped updating while under way). A stationary survey with a station position shows **STATION**.
- speed, course and heading
- While recording, a red **● REC 0:07 · Sighting · JS** (click to stop and save; start recording with the record keys or **● Record** in a data table's toolbar); and **● Backup** while the whole survey is being recorded (see [Voice recording](#voice-recording))
- the **reminders** (Tools → Reminders): the time until each is due, e.g. `Weather 12:30 · Watch change 41:05`. A due one turns red and flashes (`Visual scan DUE 1:20`). Click **Weather** to open the Effort table; click another due one when it's done to start its count again (any other click opens Tools → Reminders). See [Reminders and battery](#reminders-and-battery).
- the survey name, whether the trackline is being recorded (always while a survey is active), and the effort in force
- **Clock N s ahead of / behind the GPS**, only when the computer's clock is more than 2 s off (click it; see [Clock check](#clock-check))
- a red **GPS FALLBACK** banner across the top while a secondary input stands in for the primary (see [GPS and instruments](#gps-and-instruments))
- the Spyhop version (click it for Settings → About)

### Map

- **The vessel** (or aircraft, or station: its icon follows the platform type) with a heading vector (on/off and length in Settings → General → Map display).
  - **Smooth vessel movement** (Settings → General → Map display, on by default, this computer only): the vessel glides between GPS fixes instead of hopping once a second. Only the drawing is smoothed, so the icon can be up to about a second behind the latest fix; the data always use the real fixes. It jumps straight to the new position after a gap of more than 5 s or a jump of more than 300 m.
- **The trackline,** in the color of each Effort value (Template → Dropdowns → Effort), thinner off effort. Set the on- and off-effort width and line style (solid, dashed, dotted, dash-dot), or hide either, in **Settings → General → Map display → Trackline**. The same section shows where the survey **started and ended** (Start and End with their times, off by default; also **Survey start and end** in the map's layers menu), and can show the stretches flagged with GPS errors (see *Trackline breaks* below). Click the trackline for a track point's time, position, speed, course, effort and effort segment.
- **Trackline breaks:** the trackline on the map, in the HTML summary and in the Summary's distances is broken **only where the Effort table has an ERROR row**, so every break is in the data, for anyone to see. Nothing breaks it behind the scenes: a GPS jump or dropout is drawn as recorded until it's marked with the Error check's **Fix**. The flagged stretch is **hidden** unless **Show segments flagged with GPS errors** is ticked (Map display → Trackline); then it's drawn in the ERROR color, and clicking it gives a popup titled **Effort: ERROR** with its segment and notes.
- **Sighting, event and waypoint markers**, each with a label and a popup.
  - Default marker shapes and colors for sightings and events are in Settings → General → Map display; species and event-type colors from your lists take priority. Waypoints have their own shape and color on each row.
  - **Labels:** sightings show the species code plus the FieldID if there is one, e.g. `RIWH Eg-3720` (or the SigNo if there's no species yet); events show their event code and ID, e.g. `CTD C-07` (or the event type and number, *Drone flight 3*, if both are blank).
  - **Popups** show the essentials: for sightings the time, the animals' position, the species and the number (with calves); for events the time, position, event and ID; for all, the current distance and bearing from the vessel (kept up to date while the popup is open) and a link to the row in its table.
  - **Resights** are drawn smaller and as outlines by default (change their look in **Settings → General → Resights**).
- **Lines:** dashed lines from the vessel to each sighting (on by default), optionally a dotted line joining sightings with the same FieldID from oldest to newest, and a dotted line from each sighting through its resights. Each can be shown or hidden, with its own width and line style, in **Settings → General → Map display → Lines and vectors**.
- **Fading** (Map display): the trackline, sightings and events older than a number of **minutes** (30 by default) are dimmed; waypoints never fade.
- **Move the map to a sighting, event or waypoint selected in its table** (Map display, off by default).
- **Distances** on the map (the measuring tool, popups, routes and the Summary) are in the **Map distance unit** (Settings → General → Bearings, distances and time: nm, km, m, mi or yd), separate from the default distance **Unit** of new sightings.
- **Toolbar buttons:**
  - ⌖ follow the vessel
  - 📏 measure: click to add points, double-click or Esc to finish, click again to clear. Each leg shows the true and magnetic bearing and the distance, and the total.
  - ◎ range rings
  - ⤢ zoom to the whole survey. When Spyhop starts with an active survey that follows the vessel, it keeps following; otherwise the map starts zoomed to the whole survey.
- **Layers menu** (top right; click it to open; close it with the ✕ at its top right, a click anywhere else or Esc): **Layers** (the **Platform icon**, **Effort** (the on-effort track), **Track** (the off-effort track), **Survey start and end**, sightings, **resights** (their markers and the lines to and through them; the first sightings stay when it's off), events, waypoints, routes, imported overlays, range rings, a **graticule** (a lat/lon grid that adapts to the zoom), and each **other** GPS source in use) and **Online overlays** (AIS, weather radar, map feeds).
- **Right-click menu:** add a sighting, event or waypoint at that point; measure from here; copy the position.
- **Readout (bottom left):** the cursor position, its bearing and distance from the vessel (in meters within half a nautical mile, when distances are in nm, mi or km), the depth at the cursor on the Seascape map, and a scale. **Layers → Cursor readout** hides all but the scale.
- **Map credits (ⓘ, bottom right):** click or tap it to see who made the map tiles; click it again, or the map, to fold them away.

### Tabs

- **Sightings** and **Effort** in the data pane, then (after a divider) the template's own tables (**Events** in the default template; see [Custom tables](#custom-tables)), then (after another divider) the **Log**, every event of those tables in time order (when shown: Settings → General → Tables), and **Audio**, the voice recordings (when audio recording is on; see [Voice recording](#voice-recording)). Sightings, Effort and the template's tables each have **Add row**, **Insert row…**, **Delete row**, **Undo**, **Redo** and **Columns…**; the Log is read only: its **ID** goes to the event's own row (its table is in the tab's tooltip). When rows are added by any route (Add row, Entry → Follow, a voice recording, another device), a table in view scrolls to show the newest one. With no survey open, Spyhop opens on **Survey → Current**.
- **Survey:** the survey:
  - **Current:** start, end, close and delete the survey; export data; save a survey package; the survey details and notes; the survey's template. With no survey open, the **Survey** tab opens here.
  - **Saved:** the surveys in the data folder, with **Open Data Folder**, **Open Survey Package…** and **Refresh**.
- **Template:** everything a template holds (see [Templates](#templates)). **Current**, **Online**, **Configuration**, **Dropdowns** and **Tables** say what's recorded and what the values mean, so they're locked while a survey is open, active or ended, until it's closed: a 🔒 on their tabs and, in each, the same yellow note, *The template is locked while a survey is open: close the survey (Survey → Close Survey…) to change it*. The rest is the team's protocol and can change at any time:
  - **Current:** the templates on this computer: using, saving, updating and sharing them, and backups.
  - **Online:** the official templates and a template from the web, by its address.
  - **Configuration:** the track point interval (a point every second by default), the magnetic variation, the **altitude unit** (feet or meters, the unit of every Alt and of the default observer altitude), **Monitoring all species** (*Survey monitored for all species shown in the species dropdown*) and **Export tools** (the NARWC export).
  - **Shortcuts:** the keyboard shortcuts.
  - **Dropdowns:** the drop-down lists of the current template.
  - **Tables:** the columns of Sightings, Effort, the Log and Audio, and your own data tables (see [Custom tables](#custom-tables)).
  - **Rules:** your team's own checks, run by the Error check (see [Rules](#rules)).
  - **Checklists:** the team's checklists and when each shows (see [Checklists](#checklists)).
  - **Resights:** **Links to resights** (locked while a survey is open: it changes what a link stores) and **Combining resights** (see [Resights](#resights)).
  - **Reports:** the saved reports (see [Reports](#reports)).
  - **NARWC** (when switched on in Configuration): the NARWC export's format and field mapping.
- **Entry → Audio** (only when **Entry → Audio** is ticked in Settings → General → Entry tab; off by default, and greyed while audio recording is off): big record buttons (Sighting, Effort, Event, Note only), the microphone and the backup (see [Voice recording](#voice-recording)).
- **Entry → Follow** (when the template has the Follow table and **Entry → Follow** is ticked in Settings → General → Entry tab; off by default): big buttons for timing a followed whale's blows and dives (see [Follow](#follow)).
- **Tools:**
  - **Waypoints:** the waypoints table.
  - **Overlays:** offline overlays (imported files and past surveys) and online overlays (AIS, weather radar, map feeds).
  - **Routes:** saved routes and the route being designed or activated.
  - **Reminders:** Weather (the conditions check) and your own reminders, and the battery warning (see [Reminders and battery](#reminders-and-battery)).
  - **Checklists:** the template's checklists, to go through any of them, and each time one was gone through in the open survey (see [Checklists](#checklists)).
  - **Instruments:** instrument readings (click one to plot it) and the raw NMEA log.
  - **Resights:** swim speeds and dive times of animals with resights.
  - **Error check** and **Summary**.
- **Settings** (this computer's own: none of it is in the template, and all of it can be changed at any time, also during a survey):
  - **General:** **Internet use** (see [Internet use](#internet-use)), the clock check, then sleep, bearings, distances and time, altitude and reticles, navigation, text size (the tables, the interface, the status bar, and the pane tabs and buttons: the tab titles along the top of each pane, the Error check and the minimize / maximize buttons, larger for a touch screen), the map display, tables and resights, and **Export tools** (extra exports in Tools for databases that take data in their own format, each with its own help; off until ticked, and kept on this computer). Its **contents** sit beside it, like the Guide's (in a narrow pane, a bar across the top naming the section you're in: click it for the list).
  - **Basemap:** the map tiles, downloading areas for offline use, and the charts folder.
  - **Inputs:** the GPS / NMEA inputs, and how "other" inputs are drawn.
  - **Audio:** the microphone, how recordings start and stop, the record keys, the whole-survey backup and the scripts.
  - **Sharing:** let phones, tablets or other screens on the network watch, and trust some to enter data (see [Sharing with other devices](#sharing-with-other-devices)).
  - **Backups:** copies of the open survey to a drive, and backups pulled by (or from) another computer (see [Backups](#backups)).
  - **Guide:** this guide, with its contents beside it (above it in a narrow pane).
  - **About:** the version, the changelog, links to Spyhop's folders, the diagnostic logs (**Save diagnostics…**), updates, and uninstall or reinstall.
- Clicking **Survey**, **Template**, **Settings** or **Tools** returns to the one of its tabs you used last (**Survey** goes to **Current** when no survey is open).
- **?** buttons beside the headings in Survey, Template, Settings and Tools hold the explanations: hover over one to read it, or click it to keep it open (click again, press Esc or click elsewhere to close it).

## Entering data

### Working in the tables

The tables work like a spreadsheet:

- Click a cell and start typing, or press Enter/F2 to edit. Enter saves, Tab saves and moves right, and Esc cancels. The arrow keys move between cells.
- **Drop-down cells** filter as you type and also match codes (`huwh` finds Humpback whale).
- **Multi-select cells** (Behaviors, and Several choices columns such as Photos's Image code) open a checklist: ↑/↓ move, Space ticks, a letter jumps to it (again for the next one), Enter saves. In the file the choices are separated by a semicolon (`Feed; Breach`), so an entry's name may have a comma in it. The highlighted behavior's definition is shown underneath.
- **Map** checkboxes toggle with a click or the Space bar.
- **Now** buttons (time columns of the template's tables, e.g. a drone's Launch and Land): click it, or press **Enter** or **Space** on the empty cell, for the time now. Enter on a filled cell edits it; erase it and the Now button comes back.
- **Link** cells (a sighting's SigNo in Photos, Blow…; a flight in Biopsy) show chips: click one to go to that row (see [Links between tables](#links-between-tables)).
- **Lat/Lon** are accepted in almost any form: `41 30.5 N`, `41°30'30"N`, `41.508`, `4130.5N`. If you leave off N/S/E/W, Spyhop uses the vessel's hemisphere, so `70 20.5` near Cape Cod means 70°20.5′W. Choose DDM, DD or DMS display in **Settings → General → Lat/lon format**; every table updates at once. Files always store decimal degrees.
- **Times** are shown in the survey clock (Settings → General → Clock), with the zone in each cell (e.g. `15:52:22 EST`). Type `14:05` to change only the time of day. The files always store each time with its UTC offset, so switching the clock never changes data. The clock can be:
  - **From the platform's position:** the time zone at the GPS position, from an offline map, daylight saving included. At sea, the nearest coast's zone within 150 nm (so a survey off Cape Cod keeps Eastern time), and the nautical zone further out. Settings shows which zone was found and how; it's checked again every 5 nm.
  - **This computer's time zone**, **UTC**, or **any fixed UTC offset** (UTC−12:00 … UTC+14:00, including half and quarter hours).
- Every edit is saved to disk immediately. Undo/redo is unlimited per table, and reaches only the changes made on this computer (or, on a phone or tablet, on that device): see *Devices that enter data*.

### Sightings

- New rows get the time, vessel position and the next **SigNo** (the CSV column is SightNo). **FieldID** is free text for your own ID (photo-ID, catalog number…); it becomes the sighting's map label, and the cursor skips it on a new row so you go straight to Species. **Calves** takes a number, or **NA** where calves don't apply (dead birds, fishing gear, vessels…).
- **NA** (not applicable) can be typed in any cell you fill in, in any table, whatever its list: a column with a fixed list (Sea state, Glare…) takes it too, and the Error check doesn't flag it. Row numbers, links, ticks, times and Effort's watch column (ON, OFF…) don't take NA. **Cue** is the sighting cue, what first drew the observer's eye to the animals (Blow, Body (at the surface), Sub (under the water), Splash, Breach or Other unless your template's Cues list says otherwise); the drop-down shows each cue's definition.
- Enter **Bearing** and **Distance**, and the animals' position (**SigLat/SigLon**) is worked out. Bearings can be negative and count back from 360 (−10 is stored as 350), which is handy for relative bearings to port. Without a bearing and distance, SigLat/SigLon are the vessel position. A position picked on the map gets its bearing and distance worked out backwards.
- **Guessing the Unit** (on by default, Settings → General → Bearings, distances and time → **Guess the distance unit from the distance typed**): when you type Dist and haven't picked the Unit, Spyhop picks it from the number: below 5 → nautical miles, above 5 → meters, exactly 5 the default distance unit (the limits and units can be changed, e.g. a gap between them where the default unit is used). The Unit cell shows the guess, so check it and change it if it's wrong. A Unit you picked yourself (km, or a reticle reading) is left alone. It travels with the template.
- Each row stores its own bearing reference (**Ref**: M magnetic, T true, R relative to the bow, **C clock**) and distance **Unit**, so changing the defaults in Settings never changes old rows. Ref and Unit stay blank until a Bearing or Dist is entered; then they're filled with the defaults (Settings → General) if you haven't picked them (the same for AnHRef when AnHead is entered). The vessel heading when the row was added is in **VesHdg** (hidden: show it with Columns…), from the heading sensor (NMEA HDT/HDG) if there is one, else the GPS course; relative and clock bearings are converted with it. Effort has VesHdg too. Magnetic bearings use the World Magnetic Model.
- **Relative bearings without a heading sensor (shipboard):** with no gyro or compass on the NMEA inputs, VesHdg is the GPS course over ground (COG). When the vessel is slow or drifting, its course can be far from the way the bow points, so a bearing relative to the bow (Ref R or C) turns into the wrong true bearing and the wrong SigLat/SigLon. Spyhop warns as you enter such a bearing, and the Error check lists them (**Relative bearings and the GPS course**). Connect a heading sensor, or take true or magnetic bearings (a compass or the bearing ring on the gyro repeater).
- **Clock bearings (Ref C):** the Bearing cell offers 1 to 12 o'clock. Each hour is 30° from the bow: 12 dead ahead, 3 the starboard beam, 6 astern, 9 the port beam. Pick an hour with the arrow keys or the mouse; what you type is saved as typed (nothing is filled in for you), so a degree value such as 120 stays 120 if you then change Ref. Choose C as the **Default bearing reference** in Settings → General to have it on every new sighting.
- **Reticle distances** (Template → Dropdowns → Reticles): each entry of the reticles list is a **Unit**, `reticles-<name>` (e.g. `reticles-binos`), offered in the Unit column and as the default distance unit. With one, Dist is a reading, and Spyhop works out the distance from it and the sighting's **Alt** (filled in from the **Default observer altitude**, Settings → General → Altitude and reticles; edit it if the height was different), allowing for the curvature of the earth (Lerczak & Hobbs 1998). A reading at or above the horizon gives no distance. Each entry has a **name** (letters, digits, `-`, `_` and `.`; no spaces) and a method:
  - **Binocular reticles:** the number of divisions counted down from the horizon to the animals. Choose the **magnification**, which suggests the angle of one division, and correct **Degrees per division** for your binoculars. Many 7× and 10× marine binoculars have a 10-mil scale (0.573°); Fujinon 25×150 big-eyes are 0.0771° (Kinzey & Gerrodette 2001).
  - **Calibrated marks:** evenly spaced marks (e.g. on an aircraft's window or wing strut), counted down from the horizontal (mark 0). **Degrees per division** is the angle from one mark to the next; type the mark number (it can be a fraction, e.g. 2.5) in Dist.
  - **Inclinometer degrees:** the angle below the horizontal, in degrees (90° is straight down).
  - The default list has `binos` (7×, 0.573°), `big-eyes` (25×, 0.0771°) and `incl` (inclinometer). Several can be used in one survey, and each sighting records which.
- **Prec** (count precision, the CSV column is NumConf) says how precise Num is: **Exact**, **±1** to **±1000**, **At least** (Num is a minimum), **Estimated** or **Number unknown**. **IDrel** says how sure the identification is (**Definite**, **Probable**, **Possible**, or **Not recorded** for vessels, gear and debris). **Photos** (the CSV column is Images) is **None**, **Photos**, **Video** or **Photos and video**. All three come from their lists in Template → Dropdowns and take only values from them. **AnHead** (animal heading) is the direction the animals were heading, in degrees, with its reference in **AnHRef**: **M** magnetic, **T** true, **R** relative to the bow, or **C** a clock position (12 = the way the vessel is heading). AnHRef starts at your bearing reference (Settings → General); they're switched on and off together in Template → Tables.
- **Altitude** (Settings → General → Altitude and reticles; this computer's settings):
  - **Altitude unit:** feet or meters, set in **Template → Configuration** and locked during a survey (the Alt values recorded so far are in it); Settings → General shows it. Exports that need altitudes say it (an aircraft's NARWC ALT, for example).
  - **Default observer altitude:** the observers' eye height above the water on a ship or station, or the usual survey altitude for an aircraft. It fills in the Alt of each new sighting (which turns reticle readings into distances) and of each new Effort row (the height the observers searched from, which sets how far out they could see). It can be changed during a survey (a new height from then on); change a row's Alt if the height was different.
  - **New rows' Alt from:** *the default* (the default observer altitude), or *GPS altitude (NMEA)*: the altitude above mean sea level from the GPS on the NMEA inputs (its GGA sentences), at most 60 s old and marked ⚙, else the default (marked *no reading*). Meant for aircraft; on a ship the GPS antenna's height isn't the observers'. GPS altitude is usually within 10–20 m, which matters little at survey altitudes of a few hundred meters. Rows added for a past time take it from the survey's instrument record.
- **The Alt column** is in Sightings and Effort like any other column: hide it with the table's **Columns…** button if your team doesn't use it (it is still kept in the file), or switch it off in Template → Tables.

### Resights

A resight is another sighting of animals already recorded: closing in for photos, a focal follow.

- Select the sighting and click **Add resight** (Ctrl/⌘+Shift+L). The new row gets the time and position as usual, **ResNo** (right after Calves; the CSV column is ResightOf) holds the first sighting's SigNo, and the species, Num, Calves, NumConf, IDrel and FieldID are copied, ready to correct. A resight of a resight is linked to the first sighting. You can also type a SigNo in **ResNo** to link rows afterwards, or clear it to unlink one.
- **One FieldID per group of animals:** a FieldID typed on a sighting or any of its resights is put on all of them (one undo step). A row linked to a group with ResNo takes the group's FieldID (or, if the group has none, gives it its own).
- Resights aren't counted again in the Summary or in reports, and the Error check doesn't list them as off-effort sightings or their observer as off watch.
- **Resights** in the map's layers menu switches the resights on the map on or off, with the lines to them and through them (and the FieldID lines). **Sightings** switches the other sightings and their lines from the vessel.
- **Settings → General → Resights:** list the Sightings table in time order or with each sighting's **resights nested** under it; the resight markers' shape (or hidden), fill, size and labels. **Links to resights** (whether a table's link to a sighting may name a resight; see [Links between tables](#links-between-tables)) is in Template → Resights.
- **Tools → Resights** lists each sighting that has resights: its FieldID, the number of resights, the time span, the distance along the resights, the **average swim speed**, the **net speed** (first sighting to last resight in a straight line), and the **dive times** (from a resight with a dive behavior, e.g. Fluke-up dive, to the next resight with First surfacing; choose the behaviors there). **Resights…** shows each interval and dive; **Save as CSV…** saves them all. Speeds use SigLat/SigLon worked out from bearings and distances, so distance errors show up as speed, most of all over short intervals.
- **Combining resights** (Template → Resights; part of the template, changeable at any time): where a sighting and its resights become one record (the NARWC export, and Export Data → **Merged CSV file, resights combined**), these rules say which row each value comes from, the same for every sighting: **Species and IDrel** (by default the most reliable ID, the latest on a tie), **Num and Prec** (the most precise count, the largest on a tie; or the largest count, the first or the latest), **Calves** (the most, with Num, or the first), **Behaviors** (all of them, or the first sighting's), **Photos** (the highest, or the first) and **Time and position** (with Num, with Species, the first or the latest). "Most reliable", "most precise" and "highest" follow the order of the lists in Template → Dropdowns (ID reliability's first entry is the most reliable, Count precision's first the most precise, Photos' last the highest). Every other column is the first sighting's (or the first resight's that has one), and the notes are combined. Below the rules, each sighting with resights shows what it combines to (hover over a value for the rule; the SigNo it came from is in brackets). The rules are part of the template and can change during a survey.
- In the merged CSV, keep the rows where **ResightOf** is blank for first detections only (e.g. for encounter rates or detection distances).

### Effort

- The Effort column's values come from the **effort list** (Template → Dropdowns → Effort). Each entry has a **label**, a **status** (on or off effort), a **code** (what an export writes for it, typed in like the other lists' codes), a **definition** (shown in the drop-down) and a **color** (the track's color while that value is in force). The default list has **ON** (observers on watch), **TRANSECT** (a systematic line-transect survey), **DIRECTED** (a directed survey or activity), **PHOTO-ID** and **FOLLOW** (a focal follow), all on effort, and **OFF**. The status decides what counts as on effort on the track, in the Summary (which also gives the time in each on-effort value), in reports and in the Error check. **Start**, **End** and **ERROR** are always in the list and always off effort.
- The first row is always **Start** (added when the survey starts; it can't be changed or deleted), and **End** can only be the last row.
- A new row copies everything from the previous row except the notes. Right after the Start row, Effort is left blank for you to choose. The Toggle effort shortcut (Ctrl/⌘+Shift+F) goes OFF, then back on as the last on-effort value you were on.
- **EffNo** numbers the Effort rows (1, 2, 3…), like SigNo for sightings: a row keeps its number when others are added or removed, and the merged CSV carries the EffNo in force onto every sighting and event. A row inserted between others (Insert row…, or the rows Error check → Fix adds) gets the next number, so numbers needn't follow the times; to have them in time order, type new numbers in (each must be unused) or leave them. (It replaces the effort segment, Seg.)
- **Rows: # and the number column.** Every table starts with **#**, the row's place in the table (renumbered when rows are added or removed, so the last # is how many rows there are; click it to select the row), then the table's own number, which stays with the row: **SigNo** (Sightings), **EffNo** (Effort), **RecNo** (Audio), and the number column of each of the template's tables (ID by default).
- **Gstart**, **Gend** and **Gref** say where the glare is: from one bearing clockwise to the other, in the reference given (M, T, R, or C for clock bearings). When **Glare** is **None**, Gstart, Gend and Gref are **NA** (filled in by Spyhop); for any other glare Gstart and Gend must be real bearings, and **Gref** is left for the observer to choose (Spyhop doesn't fill it in).
- **Vis**, **SeaSt**, **Cloud**, **Weather** and **Glare** come from their lists in Template → Dropdowns. **Vis** is the clear visibility averaged across both sides, in nautical miles (each entry carries its value, which the Error check uses); **SeaSt** is the Beaufort sea state, 0 to 7+, in halves; **Cloud** is the cloud cover (Clear, Scattered, Broken, Overcast, Obscured); **Weather** is precipitation, fog or haze (Clear, Haze, Fog, Drizzle, Rain…). Sea state, cloud and glare take only values from their lists.
- **Transect** (off to start with; switch it on in Template → Tables): the survey line's number.
- In the track CSV, points are labeled with the Effort value in force (Start, TRANSECT, OFF, End…).

### Events and waypoints

- **Events** are recorded in the template's tables (see [Custom tables](#custom-tables)). The default template has an **Events** table (numbered 1, 2…): time, position, **Event** (the type), **ID** and Notes, for anything without a table of its own. The default Event types list has CTD casts, drifters, acoustic drifters, drone flights, tags, biopsies, moorings, plankton tows and **Other**. Vessels, marine debris and fishing gear are recorded as Sightings (they're at the end of the default species list). **ID** is free text for an instrument or sample ID (CTD cast number, tag ID…). Each event type has a short code (e.g. `CTD`); type the code to pick the event, and the map label shows code + ID.
- **The Log** (after the template's tables, next to Audio) is made from every table whose rows are events: Events, Drones (each row a Drone flight), Casts… in time order. Its **No** is the event's number in its own table: with **Event**, it says which row it is (*Drone flight 3* is row 3 of Drones). It can't be typed in: **Go to its row** (or a click on its **No**, or starting to type in a cell) goes to the event's own row, where you change or delete it. Adding an event (**Add event here** on the map, the add-event shortcut, a recording for an event) adds an Events row. Event markers on the map can still be dragged.
- **Showing it:** Settings → General → Tables → **Log tab**: Automatic (shown when the template has two or more event tables), Shown or Hidden. Hiding it changes nothing else: the events stay in their own tables, on the map and in the exports. The setting travels with the template.
- **Export Data → All events in one CSV file** (off by default) writes the Log as `<survey>_events.csv`, with the table each event came from; the separate CSVs have each table as its own file, and the merged CSV has each event with its table (EventTable).
- **Waypoints** (Tools → Waypoints): each has its own **Shape** (Circle, Diamond, Square, Triangle, Star) and **Color** (pick from the list or type a `#hex` code). Waypoints belong to no survey and are kept across surveys.

### Insert row, columns and row colors

- **Insert row…** (every data tab): select a row, then choose whether the new row goes **after** or **before** it, and how its time and position are filled in: the **average** of the rows either side, **copied** from the row before or after, or **Use this time and the nearest vessel position** (type a time, e.g. `14:05`: the row goes in time order and its position is the vessel's at that time from the trackline). A sighting also gets the vessel's heading (from the rows it's made from, or the heading or course at its time), so a relative bearing can be turned into a true one. Its Notes say how. You can insert rows into an ended survey to fill a gap; nothing can go before the Start row or after the End row.
- **Columns:** drag a column's header to move it, or use **Columns…**: the columns as chips; click to select one or more (Shift+click for a range) and drag them together to a new place, or move them with ← / →; **Save**, or **Reset** to the standard order. Drag the right edge of a header to change its width (double-click it for the default).
  - **#** (the row's place in the table as shown, 1, 2, 3…; click it to select the row) is in **Columns…** too: hide it, or move it like any other column (it stays at the left edge while it's first).
  - **Hiding columns:** in **Columns…**, select columns and click **Hide** (greyed there; **Show** puts selected ones back) to save screen space. Hidden columns are only left out of the table on screen: they're still recorded, in the files and in every export. While any are hidden, a **Show hidden columns** button next to Columns… brings them all back.
  - **Hidden to start with:** a column ticked **Hidden** in Template → Tables (or VesHdg) starts hidden: **Columns…** shows it on this computer, and Show hidden columns leaves it hidden.
  - The order, widths and hidden columns are kept on this computer only, as changes from the template's: a column the template hides or shows later follows the template unless you've hidden or shown it here. **Settings → General → Tables** resets them all.
- **Sightings row colors** (Settings → General → Tables): **None**, **Alternating**, **Highlight resights** (the default) or **Group resights** (each sighting and its resights in a color of their own).

### Keyboard shortcuts

| Keys (⌘ on a Mac) | Action |
|---|---|
| Ctrl+Enter | Add a row to the data table in view (Sightings, Effort or one of the template's tables), even from Survey, Tools or Settings (also while typing in a cell; that edit is saved first) |
| Ctrl+Shift+S / E / V / K | Add a sighting / conditions row / event (an Events row) / waypoint |
| Ctrl+Shift+F | Add an effort row that switches effort ON↔OFF |
| Ctrl+Shift+R, Ctrl+Shift+H | Add a sighting pre-filled with North Atlantic right whale / Humpback whale |
| Ctrl+Shift+L | Add a resight of the selected sighting |
| Ctrl+Z / Ctrl+Shift+Z | Undo / redo in the table you're in (while typing in a box they undo the typing, as usual) |
| Ctrl+1 … 5 | Sightings, Effort, Log, Tools → Summary, Settings → General |
| Ctrl+PageUp/PageDown, Alt+←/→ | Previous/next tab |
| Ctrl+Shift+C | Center on the vessel |
| Ctrl+Shift+M | Minimize / restore the data tables |
| F9 / F10 / Shift+F9 / Shift+F10 | Record by voice: a sighting / effort / an event / a note only (see [Voice recording](#voice-recording)) |

Template → Shortcuts can also give keys to **Maximize / restore the data tables**, **Minimize / restore the map**, **Maximize / restore the map**, **Minimize / restore Survey · Tools · Settings** and **Maximize / restore Survey · Tools · Settings** (they have no keys unless you give them some), and to **Start or stop measuring on the map**.

**Mod** in Template → Shortcuts is ⌘ (Command) on a Mac and Ctrl on Windows and Linux, so one template works on both. On a Mac the Control key isn't used for shortcuts.

These are the defaults; the shortcuts are part of the template. To change them, see [Editing the shortcuts](#editing-the-shortcuts).

## GPS and instruments

### Setting up inputs

Inputs are set up in **Settings → Inputs** (GPS / NMEA inputs).

- **Name each input** for its device, e.g. *Tablet GPS*, *External GPS*, *Ship's network*. Inputs are this computer's own (not part of the template).
- **In use:** tick the inputs this computer runs. Which are in use, and their roles, are this computer's choice and are kept (by name) when a template is used; an input new to the computer comes in unticked.
- **Role:**
  - **Primary** (one): the platform's position, course, speed and heading for the survey: the track, the position of new rows, the vessel on the map.
  - **Secondary:** another of the platform's own inputs (a backup GPS, the depth sounder, the ship's network). Its readings appear in Tools → Instruments where the primary has none. It can stand in for the primary (below).
  - **Other:** something that isn't the platform at all: a drone, a drifting buoy, a second vessel. (An external GPS device on the platform itself, such as a USB puck, is a primary or secondary, not "other".) It's never used for the platform's position or readings.
- **Kind and connection:** what each input is and how it's reached (serial port and baud, UDP port, host and port, file, simulator settings). Changes take effect when you click **Apply**.
- **Mapping ‘Other’ inputs** (below the inputs): a row for each input in use that isn't the primary. Changes here are saved at once, without Apply:
  - **Show on the map:** a secondary is drawn as a purple point with its name; an other source is on the map unless unticked.
  - For an other source: its **Icon** (circle, square, triangle, diamond, star, a vessel, aircraft or drone that turns with its heading, or a tower), **Color**, **Line**, **Width**, **Trail** (the whole survey, the last 10 min to 3 hours, or none) and **Show name**. Each has its own entry in the map's layers menu, *<name> (other)*, drawn below the survey's own track and markers. **Click its icon** for its name, position, speed, heading, bearing and distance from the platform, and when it was last updated. If its GPS is lost (no position for 15 s), a red ✕ is drawn over its icon.
  - **Record track** (on unless unticked): while a survey is active, every fix is saved in the survey folder as `<survey>_<name>_gps.gpx`. With no survey open, a warning says the track is drawn but not saved.
- **Start New Survey** warns when there's no GPS position (no input in use, or nothing from the primary), with a link here. *Start anyway* starts the survey regardless. A stationary survey with a station position doesn't need a GPS (see [Survey details and platform types](#survey-details-and-platform-types)).
- **Fall back to a secondary** (off unless ticked): if the primary sends no position for 5 s, the position is taken from the first secondary with one (never an other source) until the primary is back, with a red **GPS FALLBACK** banner across the top of the window.

### Input kinds

| Input | Use it for |
|---|---|
| **Serial** | A USB GPS puck or an NMEA 0183 serial adapter. The port box lists the ports it finds. GPS pucks are usually 4800 or 9600 baud. |
| **UDP** (default: port 10110) | NMEA broadcast on the boat network by a multiplexer, plotter or OpenCPN. In OpenCPN, add a *Network → UDP → output* connection to 127.0.0.1:10110. |
| **TCP** | NMEA servers (multiplexers, Signal K's NMEA 0183 TCP stream on port 10110). |
| **GPSD** | Linux gpsd. |
| **File** | Replays an NMEA log in real time (or faster, with *Speed ×*). Spyhop's own raw logs are replayed at the pace they were recorded; plain NMEA files at the pace of their RMC/GGA times. Make it the primary to replay a survey's track. |
| **Simulator** | Practice and testing (see the [Quick start](#b-try-it-with-the-simulator)). |
| **SPOT feed** | Globalstar SPOT trackers (SPOT Gen4, SPOT Trace, SPOT X…) on a buoy, a tag boat or a drifter, through their XML feed. Always an "other" input. Needs an internet connection. |
| **inReach MapShare** | Garmin inReach devices, through their MapShare page. Always an "other" input. Needs an internet connection. |

An AIS receiver or transponder usually shares a connection with the GPS: see [AIS from the NMEA inputs](#ais-from-the-nmea-inputs).

**NMEA 2000 through Signal K.** Spyhop reads NMEA 0183. For an NMEA 2000 network, the simplest way is a gateway that converts NMEA 2000 to NMEA 0183 (most makers offer one): connect it as a Serial, UDP or TCP input. A Raspberry Pi with an NMEA 2000 board (such as a PiCAN-M) works too, with **Signal K Server** (OpenPlotter installs it) reading the network and its **signalk-to-nmea0183** plugin serving NMEA 0183 on TCP port 10110: add a **TCP** input in Spyhop with the Pi's address and port 10110. In the plugin:
- **Choose the sentences**: it sends nothing until you do. At least RMC (or GGA with VTG) for position, course and speed, and HDT or HDG for heading; DPT or DBT, MWV and MTW for depth, wind and water temperature in Instruments.
- **AIS** needs a second plugin, **signalk-n2kais-to-nmea0183**.
- **Keep position at once a second or faster** (the plugin can slow each sentence down), or the trackline is coarser than Spyhop's tracking interval.
- A PiCAN-M's own NMEA 0183 port can feed Signal K too, so one Pi can merge both networks into the stream Spyhop reads. (The PiCAN-M isn't powered from the NMEA 2000 network unless you get the version with a power supply.)

Spyhop reads RMC, GGA, GLL and VTG for position, speed and course, and HDT, THS, HDG and HDM for heading. For the Instruments panel it also reads VHW and VBW (speed through water), DPT, DBT, DBS and DBK (depth), MWV, VWR, VWT and MWD (wind), MTW, MTA, MHU, MMB and MDA (weather), RPM (engines), ROT, RSA, and XDR transducers. The raw NMEA monitor at the bottom of Settings → Inputs shows exactly what is arriving.

### Satellite trackers (SPOT and inReach)

A SPOT or inReach tracker reports its position over satellite every few minutes. Spyhop checks the tracker's web feed in the background and draws each device as an **other** source: its own map layer and trail, its popup, and its track saved as `<survey>_<device>_gps.gpx` while a survey is active (Record track). **The laptop needs an internet connection** (Wi-Fi, a ship's satellite link, a phone hotspot); without one, the status line says so and Spyhop keeps trying, while everything else carries on as normal.

- **SPOT feed:** in your SPOT account (login.findmespot.com), open **XML Feed** (under Settings or Share), choose **Create XML Feed**, tick the devices to include, and save. Copy the **XML Feed ID** (the long code; pasting the whole feed address works too). If you set the feed to private, type its password too. In Spyhop add an input, choose **SPOT feed**, and paste the ID. One feed can hold several devices: each one appears on the map under its own name. SPOT allows a check no more often than every 2.5 minutes per feed (150 s is the shortest Check every), and Spyhop waits 2 s between feeds. Because of that rule, clicking Apply again within 2.5 minutes of a check makes a SPOT feed wait out the rest of that time before its next check. A new feed only has positions from the time it was made.
- **inReach MapShare:** in Garmin Explore (explore.garmin.com), open **Social** (MapShare), switch **MapShare** on, and note the MapShare address, `share.garmin.com/<name>`; set a MapShare password if you want one. Spyhop reads MapShare's **Raw KML** feed (the Feeds button there shows it). In Spyhop add an input, choose **inReach MapShare**, and type the name (or paste the address) and the password. MapShare only shows what its settings allow, so leave the locations visible.
- **Check every:** how often Spyhop asks for new positions (5 minutes by default). After a gap (no internet for a while, Spyhop closed), the next check catches up: it asks for everything since the last position it has.
- **Times:** each position keeps the time the device took it, not when Spyhop heard of it. Only positions from after the survey's Start go in the survey's track file; positions Spyhop already has are skipped.
- **Status:** under the inputs, each feed's line says when it was last checked, the time and age of its newest position, its devices, and any problem: *no internet connection*, *no such feed* (check the ID), or *password protected* (type the password, or it's wrong).
- **On the map** (Mapping 'Other' inputs): a feed's devices share its icon, color, line, trail and Record track. A tracker's marker turns grey when its last position is older than **Grey out a tracker when its last fix is older than** (30 min by default); its popup shows the last fix and how long ago it was, and the battery state for SPOT.
- **Templates** carry tracker feeds (their ID or MapShare name and check interval), never their passwords: each computer types its own.

### AIS from the NMEA inputs

An AIS receiver or transponder on the boat's network sends other vessels' positions as `!AIVDM` sentences, often over the same serial, UDP or TCP connection as the GPS. Spyhop reads them from every input in use, with no internet needed, and draws the vessels as the map layer **AIS targets (NMEA)**, in the same colors and shapes as the online [AIS vessels](#online-overlays): a triangle pointing the way a moving vessel is heading, a dot for one that isn't moving, a diamond for an aid to navigation. Click one for its name, MMSI, call sign, type, size, destination, speed, course, heading, status, when it was last heard, which input it came from, and its distance and bearing from your vessel.

- **Settings → Inputs → AIS from the NMEA inputs:** **Show AIS targets from the NMEA inputs** (on unless unticked, on this computer) and a line saying how many targets have a position, how many AIS messages have arrived and from which inputs. Unticked, Spyhop ignores AIS sentences and the layer leaves the layers menu.
- Your own transponder's position (`!AIVDO`) is ignored: the vessel's position always comes from the primary input.
- Targets are dropped 20 minutes after their last report (30 minutes for aids to navigation and base stations). **Hide AIS vessels that aren't moving** (Tools → Overlays) applies to both AIS layers.
- Other devices (Settings → Sharing) see this layer too.
- AIS misses vessels without a transponder and isn't a substitute for a radar or a proper watch: **not for collision avoidance**.

### Instruments and NMEA logs

**Tools → Instruments** shows what comes in:

- **Instruments:** the latest reading of everything coming in, grouped as Navigation, Depth, Wind, Weather, Engine and Other transducers. Each tile shows the sentence and input it came from and how old it is, and turns gray after 15 seconds without an update.
- **Plots:** click any numeric reading to plot it since the start of the survey, with now/min/max/mean. While a survey is active, Spyhop saves every numeric reading of every input in use every 5 seconds in `<survey>_nmea.csv` (with the input's name and role), so the history survives a restart.
- **Raw NMEA log:** tick **Record raw NMEA to a file** to save every sentence from every input as it arrives, each line starting with the UTC time and the input name (untick that for plain NMEA). Logs go in the survey's `nmea_logs/` folder, and are kept only while a survey is open. A log can be played back as a **File** input.

## Surveys

### Starting a survey

**Start New Survey…** (in Survey → Current) asks for a name and the survey details, then checks the GPS and the [clock](#clock-check), then adds the **Start** row to the Effort tab. The trackline starts recording.

- The name is used exactly as typed (only characters that file systems forbid, such as `/ : * ?`, become `_`), so use your team's own convention, e.g. `NEAQ_CCB_2026-11-04_A`. A name that's already in use is refused rather than changed.
- If another survey is still active, you're asked whether to **End** it or just **Close** it (keeping it active) first.
- If the current template has changed since it was last saved, Spyhop offers to save it first, and the survey records which template and Spyhop version it was started with. A copy of the current template is kept with the survey.

### Survey details and platform types

The details are **platform name** (vessel, aircraft or station), **platform type**, **organization**, **chief scientist** and **chief scientist email**. They're filled in from your last survey and can be changed any time in Survey → Current.

- **Platform type** sets the map marker and how the trackline is kept:
  - **Shipboard:** a ship, turned to the heading.
  - **Aerial:** an aircraft, turned to the heading.
  - **Stationary:** a tower. The platform doesn't move, so only the Start and End positions are recorded, with no trackline in between. The status bar says *Stationary (no trackline)*.
    - **Station latitude / longitude** (shown only for Stationary): the station's position, in any lat/lon format (e.g. `41 54.05 N`, `070 19.80 W`). When both are given, that position is the platform position for the whole survey (every row, the map), the status bar says **STATION**, and no GPS is needed: Start New Survey doesn't ask for a GPS fix or check the clock. Give both or neither; leave them blank to use the GPS. They can be corrected during the survey (new records use the new position).
  - **Other:** a dot. The trackline is recorded.
- The observers' height above the water is **Default observer altitude** in Settings → General → Altitude and reticles (see [Sightings](#sightings)).
- **Survey notes** (below the details): general notes or a summary of the survey, as many lines as you like. They're shown in the Summary and its HTML and PDF files.
- The details are saved with the survey as `<survey>_metadata.csv` and included in exports and the summary (the exported file has the station position only for a Stationary survey).

### Clock check

Every time in Spyhop comes from the computer's clock, so Spyhop compares it with the GPS time (from the RMC sentences, accurate to about a second).

- If they differ by more than **2 s**, the status bar shows **Clock N s ahead of / behind the GPS** (click it), and Start New Survey asks you to **Sync the clock, then start** (or **Start anyway**, or **Cancel**).
- **Sync** sets the computer's clock to the GPS time. It needs administrator rights, so the computer asks for your password (macOS, Linux) or for permission (Windows).
- Syncing is only possible **between surveys**, so times within a survey never jump.
- The check is also in **Settings → General → Clock** (**Check / sync the clock…**).
- Each survey's details record the difference when it started (`clock_offset_at_start`, GPS minus computer, in seconds).

### Ending, closing and opening

- **End Survey…** adds an **End** row and stops the trackline. An ended survey can still be corrected, but no new rows can be added. To carry on, delete its End row in the Effort tab (or Undo).
- **Close Survey…** clears the tabs. Everything is already saved as you go. A closed survey that hasn't ended stays *active*, so you can continue it later.
- **Survey → Saved** lists every survey with its status (Active/Ended), start and end times and number of sightings, with **Open Data Folder**, **Open Survey Package…** and **Refresh** (reads the folder again, e.g. after copying surveys into it). Click **Open** to open one. An active survey records its trackline whenever it's open, so there's nothing to switch on or off.
- **Delete Survey Data…** is the only thing that deletes data. It needs two confirmations, the second by typing the survey name, and closes the survey.

### Replaying a survey

**Replay Survey** (Survey → Current, once a survey has ended) plays the survey back on the map, for reviewing it: watch the trackline, the sightings and the events appear in the order they were recorded, and correct the tables as you go. To replay a saved survey, open it (Survey → Saved → **Open**), then click Replay Survey.

- A bar under the map holds the **playhead**. The map shows only what was recorded up to it: the trackline (in the Effort colors), the sightings, events and audio recordings, and the survey's start and end. The vessel is drawn where it was then. Nothing after the playhead is shown. Waypoints, overlays and other inputs are drawn as usual.
- Replay starts at the beginning, paused. **▶** plays and **❚❚** pauses; **⏮** goes back to the start. The speed is **1×**, **10×**, **60×** (a minute a second) or **300×**. Drag the playhead (or click along the bar) to go to any time; with the bar selected, ← and → move a minute (with Shift, ten minutes), Home and End go to the start and the end, and Space plays or pauses. The colored band along the bar is the Effort, and the times below it span the survey. The **sightings** are marked above the band and the **events** below it (labelled at the left), each in its map shape and color with its number (SigNo, or the event's number in its table); click one to move the playhead to it.
- Only the map changes. The status bar stays live (the clock and the GPS), and the tables are as always: every row is shown and can be edited, and the map follows each change straight away.
- **✕ Close replay** (or **Close Replay** in Survey → Current) shows the whole survey and the live vessel again. Closing the survey, opening another or continuing it (deleting its End row) closes the replay too.

### Checklists

A **checklist** is a list of things to do and tick: safety and equipment checks before a survey, the steps after it, what to do when an entangled whale is seen. Checklists are part of the template (**Template → Checklists**), so every team using it sees the same lists. They're part of its protocol, so they can change during a survey.

**When each one shows** (its trigger, one per checklist):

- **When Spyhop opens** (once each time Spyhop starts).
- **When Start New Survey… is clicked**, before the survey details. Spyhop's own *Before a survey* checklist shows here.
- **The first time Effort goes on** in a survey, and **each time Effort goes off**.
- **On an event**: when a row is added to a table you choose (Drones, Events…).
- **When a column is set to a value**: a table, a column and a value, such as Sightings → Behaviors is *Entangled* for an entanglement protocol, or a darting protocol. A multi-choice column counts when the value is one of its choices.
- **When End Survey is clicked**, once the survey has ended. Spyhop's own *After a survey* checklist shows here.
- **When Export Data… is clicked**, before the export.
- **When Close Survey is clicked**, before closing.
- **Only from Tools → Checklists**, for a checklist you go through when you need it (a drone flight, say).

Any checklist can also be gone through from **Tools → Checklists** at any time: click **Review** beside it. Those shown by rows (Effort, an event, a value) open as soon as the row is saved, on the computer, phone or tablet where it was added, and nowhere else.

**The checklist panel:** an open checklist floats over Spyhop without blocking it, so you can use the map, the tables and the tabs (the Crew list, Settings, Error check…) while you work through it. Drag it by its title and resize it from its lower-right corner: Spyhop keeps its place and size on this computer (it starts in the lower right). **–** folds it into a chip in the status bar, showing how far along it is; click the chip to open it again. Several checklists can be open at once: one in the panel, the others as chips. **✕** (or Finish later) closes it; in Tools → Checklists, **Continue** opens it again. On a phone it's a sheet over the bottom of the screen. A checklist is shown only where it was opened: other computers, phones and tablets don't see it, though everyone's ticks are kept with the survey.

**Going through one:** tick each item as it's done. Items marked **\*** are required. **N/A** is there for items the template allows to skip (no drone today), and some items have a box for a note (who the ground contact is, say). A button beside an item opens the part of Spyhop it's about (the Crew list, Settings → Inputs, Error check, Replay Survey, Export Data…), and the checklist stays open beside it. Each tick records who ticked it (this computer, or a phone's or tablet's name) and when.

**Items Spyhop checks itself** show how things stand while the checklist is open (green when it's so, amber when not), and Spyhop ticks them as soon as they're true, as *Spyhop*:

- **A GPS position is coming in** (how old the last position is).
- **The template in use is saved, unchanged** (its name and version).
- **Internet use** (shown only, as the setting is a choice: tick it yourself).
- **Backups to a drive are on and working** (where, how often, the last one).
- **The Error check finds no errors** (how many errors and warnings).
- **Survey notes are written**, and **The survey has ended**.
- **Export Data… was saved**, and **A survey package was saved** (saved or downloaded from Spyhop).

Once ticked, an item stays ticked: the record says it was so at that time. You can still tick one by hand, or mark it N/A if the template allows. An **Export Data…** button on an item can come with the boxes it ticks in Export Data (the template's choice of files). At the bottom, **Signed off by** takes a name from the Crew list: the person who checked the whole list. **Finish later** closes it unfinished.

**Required items:** a checklist shown before something (Start New Survey…, Export Data…, Close Survey) lets you go on with required items left, or ignore it altogether: *Continue … anyway*. The template can make it strict instead (*Must all be ticked (or N/A) and signed off*): then you can't go on until they are. Once a checklist is finished (or you chose *anyway*), it doesn't ask again: clicking Start New Survey… again (after cancelling the survey details, say) goes straight on. The next survey gets a new one.

**Kept with the survey:** each time a checklist is gone through is saved in the survey's folder as `<survey>_checklists.csv`: one row per item (whether it was done, N/A or not, who, when and the note) and one for the sign-off. It goes into survey packages and into Export Data's CSV files. A checklist gone through before the survey started (*Before a survey*) is saved with it when it starts. The Error check warns about a checklist with required items not ticked.

**Tools → Checklists** lists each time a checklist was gone through in this survey: **View** (a signed-off one) or **Continue** opens it, and **Delete** removes it with its ticks, notes and sign-off, after asking (there's no Undo). Only this computer and phones or tablets with Full access can delete. A checklist keeps the items it started with, so editing the checklist doesn't change one already started: delete the started one, and the next time it comes up (or when you click **Review**) it starts again from the edited version. Deleting one shown by a row doesn't bring it up again for that row: click Review instead.

**Editing them** (Template → Checklists): each checklist has a name, a trigger (with its table, column and value where needed), whether required items must be done, and whether it's signed off. Its items are **sections** (headings), **ticks**, **ticks with a note**, items **Spyhop checks** (choose what it checks) and **reminders** (text to read, with no tick, such as the season's sampling priorities). An Export Data… button has **Formats…**, the boxes it ticks. A tick can be **required**, allow **N/A**, be a sub-item of the one above (⇥) and have a **button** to a part of Spyhop. Drag the handles to reorder. Spyhop's own template has a short *Before a survey* and *After a survey*.

### Keeping the computer awake and crash recovery

- **Keeping the computer awake** (Settings → General → Sleep): a computer that goes to sleep stops recording the trackline and NMEA data, so by default Spyhop stops it sleeping **during a survey**. Choose **Always** to keep it awake whenever Spyhop is open, or **Never** to leave sleep to the computer's own settings. Tick **Keep the screen on too** to stop the screen turning off as well. Closing a laptop's lid still puts most laptops to sleep.
- **Crash recovery:** if Spyhop is closed or crashes while a survey is active, it reopens that survey on the next start and asks whether to continue.

### Reminders and battery

**Tools → Reminders** lists the reminders, each with:

- **On**, and its **name**
- **Every (min):** how often (1–1440 minutes)
- **Clock:** ticked, it falls due at whole intervals from midnight in the survey clock (every 30 min at :00 and :30, every 15 min at :00, :15, :30 and :45, every 60 min on the hour). Unticked, it's counted from the last time.
- **When:** **In a survey** (counted from the survey's start), **On effort** (counted from when effort went on; paused off effort) or **Always** (from when Spyhop opened)
- **Status bar:** show its countdown in the status bar (off by default)
- **Next due**, **Done** (start its count again now) and ✕ (delete)

**Weather** is there to start with: the conditions check, every 30 minutes during a survey. A new Effort row (with the weather and sightability) starts its count again, and the Error check flags long stretches on effort without one. Like the others it can be renamed, changed, switched off or deleted; **+ Add a reminder** brings it back when there's none. It also adds your own, e.g. **Watch change** or **Visual scan** (the name box suggests a few). On the clock, a Done or an Effort row made shortly before a slot counts for that slot: with 30 minutes on the clock, a row at 10:28 makes the next one due at 11:00, not 10:30.

When one falls due, a message says so and a short chime plays (untick **Chime when a reminder is due** for silence). Tick **Status bar** to also show a reminder's countdown at the top of the window (it turns red when due; click it when done). None is shown there by default. Reminders are this computer's own (not part of the template), so each recorder can set them up as they like.

**Battery:** Spyhop reads the battery of the computer it runs on every 30 seconds (on macOS, Windows and Linux; a desktop without one shows nothing). It doesn't show the percentage (the computer already does), but below the warning level (**Warn below**, 20 % by default) on battery a message says so, with a lower chime, and it warns again every 5 % lower. **Warn when the computer is unplugged** says so as soon as it starts running on battery. Viewers (see [Sharing with other devices](#sharing-with-other-devices)) get the warnings too, and Tools → Reminders → Battery shows the laptop's reading.

## Voice recording

An observer presses a key (or a foot pedal, or a button) and speaks. Spyhop adds the row at the press, with the time, position and heading of that moment, so the marker and the number are there at once, and records what's said into an audio file kept with that row. It's made for when there's no time to type, such as a small aircraft where one observer is also the recorder: record in the air, check the rows on the ground while listening to them.

With **speech to text** on (see below), each recording is then transcribed on the laptop, without the internet, and what was said is read into its row: the species, numbers, bearing, distance, behaviors and so on. The cells filled this way are tinted until someone checks them.

**Switching it on and off:** Settings → General → **Audio** → *Audio recording*. On (in the default template), you have Settings → Audio and the Audio table (and Entry → Audio, if it's ticked in Settings → General → Entry tab: it's off by default). Off, nothing is recorded and they're hidden; recordings already made stay in their surveys. The setting travels with the template.

### Recording

- **Keys:** **F9** records a sighting, **F10** effort and conditions, **Shift+F9** an event (an Events row), **Shift+F10** a note only (no row). Change them in Template → Shortcuts (actions `record:sightings`, `record:effort`, `record:events`, `record:note`, and `record:<table key>` for one of the template's tables, e.g. `record:drones`). A USB foot pedal or a presenter clicker that sends one of these keys works as a record button. On a Mac, F9 and F10 may need the fn key (or System Settings → Keyboard → *Use F1, F2, etc. keys as standard function keys*).
- **Buttons:** **● Record** next to **Add row** in Sightings, Effort and each of the template's tables records a new row of that table (it turns into **■ Stop** while it records), and **Entry → Audio** has a big button for each.
- **Stopping:** press the same key again (or Esc, or **Stop and save**). It also stops by itself after a few seconds of quiet and at the longest recording (Settings → Audio). With **Hold the key to talk**, it records while the key (or button) is held down.
- **A new press while recording** saves that recording and starts the next: useful when sightings come quickly.
- **The recorder** (a small window at the bottom right, which you can drag; it never stops you typing in the tables) shows what it's for (change it, and the row moves to that table, keeping the time and position), the time, position, heading and effort taken at the press, the observer (for sightings), the microphone level, and the table's **script**: the numbered prompts of what to say, with examples (tap one to tick it off). **↺ Start over** drops what was said so far and records again for the same row (a slip); **Discard** deletes the recording and, if you like, the row it made.
- A short rising beep starts a recording and a falling one ends it, so your eyes can stay outside (Settings → Audio → Beeps).
- **Record again:** a saved recording with a mistake in it: open it in **Audio** and click **↺ Record again**. It's deleted and a new recording starts for the same row; what it filled in that nobody checked is emptied for the new one to fill, and values you checked or typed stay.
- While speech to text works on a recording, a spinning **Transcribing…** shows in the status bar (and on the recording's Status); click it for the Audio table.
- Recording needs an active survey. Viewers (other devices) can't record.

### The Audio table

Each voice recording is a row of **Audio** (in the data pane; "Audio", so it isn't taken for hydrophone recordings; saved as `<survey>_audio.csv`): its number, the time and position of the press, its **Duration (s)**, the observer, its **Status** (recording; saved: not transcribed; waiting and transcribing; filled: values in its row to check; checked; transcribed: a note, or no row; no-speech; note: no row; no-row: its row was deleted; failed), its **Link**: the row it made (e.g. *Sighting 12*), and its audio file. To link it to another row, or to none, edit its Link cell: pick a row from the list (the latest first), type its name (*Sighting 12*, *biopsy_3*, or just a sighting's number), or clear it. Rows it made carry a **▶** in Sightings, Effort and Events: click it to hear the recording.

A click on a recording selects it, so you can browse and edit the table without a panel in the way. Its **ⓘ** (by its number) opens its panel beside the table, which then follows the row you select: play it, read its transcript and the values read from it (with the words they were heard as), add the words that weren't used to the row's **Notes**, **Transcribe** (again), **Go to** its row, **Make a sighting / effort / event row** from a note (at the recording's own time and position), **Play the backup from 30 s before**, or **Delete recording** (its audio is deleted for good; its row stays). **● Record audio** in the Audio table's toolbar records a note (no row), like 📷 Take photo in Images; click it again (■ Stop) to stop, or choose a table in the recorder to make it a row. Deleting a row keeps its recording; Undo links them again. The map's **Audio** layer shows a microphone at each recording's press.

The audio is in the survey folder's `audio/` folder: `<survey>_rec001_<time>.wav` (or `.flac`), with a `.json` file of its details (and, once transcribed, the transcript with each word's timing and the values read) and a `.txt` file of the transcript, so they can be used without Spyhop.

### Settings → Audio

- **Entry tab:** **Entry → Audio** in Settings → General → Entry tab (off by default, kept on this computer) adds a big record button for each table, handy on a touch screen. It's greyed while audio recording is off.
- **Microphone:** which one (the computer's default unless chosen), **Test: record 5 s and play back**, start and stop (press / hold), stop after quiet, the **pre-roll** (the 1.5 or 3 s before the press are kept, so the first word isn't cut: this needs the microphone on, so tick *Keep the microphone on* in Entry → Audio), the longest recording, the file format (WAV 16 kHz, about 115 MB an hour of speech; FLAC 16 kHz, about 30–60 MB; WAV 48 kHz) and beeps.
- If the chosen microphone is unplugged, Spyhop records with the default and says so; it goes back when it returns.
- **Record the whole survey:** see below.
- **Keys:** the record keys (change them in Template → Shortcuts).
- **Speech to text:** see below.
- **Scripts:** one per table: the prompts, in order, each with the columns it's about and an example. Change, add or remove prompts, drag them into order by their ⠿ handle (or focus the handle and press ↑ / ↓), rebuild them from the table's columns, and Save.
- The microphone and speech-to-text choices (on or off, the model, when to transcribe) are this computer's; the rest (the scripts, unsure values, extra words, cutting low rumble) are this computer's settings too (not part of the template), so each recorder can set them up their own way.

**A good microphone helps a lot:** a headset or a lapel microphone close to the mouth, not the laptop's own, in a plane or on a windy deck.

**Permission to use the microphone** (the first time, or if the test hears nothing):

- **Mac:** System Settings → Privacy & Security → Microphone: switch on **Terminal** (or Spyhop), then restart Spyhop.
- **Windows:** Settings → Privacy & security → Microphone: switch on *Microphone access* and *Let desktop apps access your microphone*.
- **Linux:** Spyhop needs PortAudio: `sudo apt install libportaudio2` (Ubuntu, Debian) or `sudo dnf install portaudio` (Fedora), then restart Spyhop. Check that the microphone isn't muted.

### Speech to text

Spyhop can turn each recording into text and fill in its row, on the laptop itself, with no internet: it uses OpenAI's **Whisper** speech recognition (through the faster-whisper engine). It isn't installed with Spyhop, because it's large and not every team needs it. Set it up once per computer, while it has internet (at the dock), in **Settings → Audio → Speech to text**:

1. **Install the engine** (about 100 MB to download). It's added to Spyhop's own Python and can be removed again (**Remove the engine**).
2. **Download a model.** There are five, from **Tiny** (75 MB, fastest, least accurate) to **Medium** (1.5 GB, most accurate, slow). **Small** (485 MB) is recommended when there's room: it's much more accurate than Base, also in wind and engine noise, and takes a few seconds for a 30-second clip on a recent laptop. **Base** (145 MB) is for slower computers; **Distil small** is in between. **Test speed** shows how long a 10-second clip takes on this computer. Choose the one to use with the button in its row; delete the others to save space.
3. Tick **Transcribe recordings on this computer**.

After each recording stops, it waits its turn and is transcribed in the background, one at a time, at a low priority, so recording and entering data never wait. **Transcribe** can be limited to when the computer is plugged in, or plugged in or above a battery level. Voice recordings made while it was off can be transcribed later with **Transcribe the N recordings not transcribed yet**.

**How the words become values.** Spyhop reads the transcript using the table's **script** and the Dropdowns lists:

- **Lists:** species, behaviors, cues, crew, event types, effort, weather and glare are found by their name, code or short name ("humpback" for *Humpback whale*, "right whale", "travelling" for *Travel*), also when slightly misheard. Nothing outside a list is ever filled in.
- **Keywords:** a value after a column's name goes to that column: its label or key as written in the table ("**numconf** exact", "**IDrel** probable", "**images** none", "**cue** blow"), also after a comma ("calves, zero"), and the usual words: **bearing**, **distance**, **number**, **observer**, **precision**, **heading** (AnHead: "heading two seven zero", or a compass point, "heading north east", which is a true heading), **Beaufort** or **sea state**, **visibility**, **cloud**, **weather**, **glare**, **transect**, **port / recorder / starboard** (the observers in Effort), **field ID**, **ID** (IDrel in Sightings; the ID column in Events). Whisper's spellings "ID rail" and "I.D." are understood. "**None**" fills None where the list has it, else leaves the cell empty. A word that starts a list entry ("cue, body") is a guess at that entry. A number before **animals**, **calf/calves** or a unit (**reticles**, **meters**, **miles**, **nautical miles**, **yards**, **kilometers**, or a reticle's name: "two big eyes reticles") too.
- **Numbers** can be said digit by digit ("two seven zero"), the usual way ("two seventy", "one fifty", "two hundred and seventy") or as fractions ("two and a half", "half a mile"). "**Two o'clock**" is a clock bearing (Ref C). "**At least five**" sets Prec to At least ("**plus or minus five**", "**exactly**" and "**estimated**" work too); "**visibility two miles**" picks the Vis entry whose value is nearest; "**Beaufort three and a half**" is 3.5; "**no calves**" is 0, "**with a calf**" 1; "**single**" is 1, "**pair**" 2. A bearing followed by **relative**, **true** or **magnetic** sets Ref.
- **A number said with no keyword** ("humpback, three") goes to the script's number columns in order: Num first, then Calves, Bearing, Distance.
- **Definite / probable / possible** (or *definitely, probably, possibly*) said without a keyword go to **IDrel** ("probably a humpback", "humpback, definite"). (If your template's count-precision list has those words too, they go by where they're said: next to the number to Prec, next to the species to IDrel.)
- "**About forty**" (or *around, roughly, maybe*) is a **guess**, as are near matches and anything from a clip Whisper wasn't sure of.

**Checking.** Cells filled from speech are tinted in the tables until someone checks them: pale orange for a value from speech, darker orange with **?** for a guess, and pale red reading **not heard** for a value the script asks for that wasn't said (only for required columns). A **•** beside the table's count shows it has values to check. To check a value, **press Enter** on it to keep it as it is, or edit it. Undo brings the mark back. Hover a tinted cell for what it is. When nothing is left to check in a row, its recording says **checked**.

- **Unsure values** (Settings → Audio): *Fill in the best guess* (marked ?) or *Leave the cell empty* (marked not heard; the guess is shown in the recording's panel).
- **Speech never overwrites a value someone typed**: if a cell was changed after the press, it's kept (the panel says so). Transcribe again only changes cells that are empty, still as the press left them, or not checked yet.
- **Words that weren't used** (e.g. "heading north, near the buoy") are shown in the recording's panel; **Add to Notes** puts them in the row's Notes.
- **Extra words:** names Whisper should expect (places, vessels, IDs) besides the lists; the scripts' examples help too.
- **Cut low rumble** filters wind and engine noise out of what Whisper hears (the saved audio isn't changed).

Tips: speak in the script's order, with the keywords ("humpback, three, one calf, bearing two seven zero, two reticles, blow, travelling"), and pause briefly between parts. A headset microphone makes the biggest difference. Whisper can invent words from noise: clips with no speech are marked **no-speech** and fill nothing in.

### Recording the whole survey (backup)

With **Record the whole survey as a backup** (Settings → Audio, off by default), the microphone is recorded from the survey's start to its end, into 10-minute files in `audio/continuous/` (listed in `continuous.csv` with their start and end times). It's the safety net for things said without a press: select any row of Sightings, Effort or Events and click **▶ Backup** to play the backup from 30 s before its time (or use the button in a recording's panel). **● Backup** shows in the status bar while it records.

FLAC 16 kHz mono takes about 30–60 MB an hour, WAV about 115 MB. Spyhop warns when under 2 GB are left on the disk, and stops the backup (not the recordings of presses) under 500 MB. A crash loses at most the last few seconds: the files are written as they go.

## Images

Turn on **Settings → General → Images** (off by default; each computer's own setting). The **Images** table appears after Audio, **Settings → Images** sets how they're kept, and each data table's toolbar gets a **📷** button. Devices with **Events** or **Full** data entry (see [Devices that enter data](#devices-that-enter-data)) can take photos too.

### Adding images

- **📷 in a table's toolbar** (Sightings, Effort, the template's tables): a photo of the selected row. On a phone or tablet it opens the camera; on a laptop it chooses an image file.
- **📷 Take photo** in the Images table: the same, linked to the row selected in the data table in view (or none).
- **Add files…** in the Images table, or **drop image files** on a table: images from a camera's card or a phone, several at once.
- A short box asks for a **caption**, who took it (**Taken by**, from the Crew list; each phone or computer remembers its last choice) and the **row the image shows** (the row selected, or one of each table's latest rows, or none). To skip it, untick *Ask for a caption…* in Settings → Images. A device can only link an image to a row of a table it can edit.

JPEG, PNG and WebP images are read. A HEIC photo (an iPhone's) taken with 📷 arrives as a JPEG; a HEIC file must be exported as JPEG first.

**Time and position.** A photo taken with 📷 gets the time it arrives on the laptop and the vessel's position then. An image file gets the time it was taken (its EXIF capture time, in the camera's time zone if it says, otherwise the survey's clock) and the vessel's position at that time, from the trackline. A file with no capture time gets the file's date (Status: *time from file date*): check it. With no trackline at that time, the image's own GPS position is used if it has one.

**No network?** Images wait on the device until the laptop has them, and are sent with the time they were taken. **📷 N to send** in the status bar shows them; click it to try again or discard one. An image the laptop refused (the survey ended, the disk is full) says why.

### The Images table

One row per image: **No**, the time, a thumbnail (**Image**), **Link** and **Sighting** (the row it shows, and the sighting that row leads to, e.g. a biopsy's sighting), **Caption**, **Taken by**, **Device**, **Camera time** (the camera's own clock, from the image; for a photo taken in Spyhop's page that has none, as phones' browsers often leave it out, the phone's or tablet's own clock when it was taken, so the Error check can say when a device's clock is off), the size, the camera (hidden), **Status**, **Map** and Notes. Caption, Taken by and Notes can be edited (with Undo). To show an image with another row, or with none, edit its **Link** cell as in Audio: pick a row, type its name, or clear it. **Map** is off for a new image: tick it to show the image on the map at the vessel's position when it was taken (the map's **Images** layer comes on).

A click on a row selects it; its **ⓘ** (by its number) opens its panel: the image, **Go to** its row, **Change link…**, **Open full size** (← → move through the images, Esc closes), **Download** and **Delete**. Rows of other tables with images have **📷** by their number: click it to see them.

Deleting an image moves its files to `images/deleted/` in the survey folder (Spyhop never deletes them); **Undo** brings it back. If the row an image shows is deleted, its Status is *no row* until the row comes back (Undo) or you link it to another.

The map's **Images** layer (off to start with, in the layers menu) puts a camera at each image's position; its popup shows the thumbnail.

### Settings → Images

- **Size kept:** **Large** (2560 px on the long edge, the default: plenty for photo-ID), **Medium** (1600 px), or the **Original file** as the camera made it. The JPEG quality is set here too.
- **Disk:** how much space the survey's images take and the free space on the laptop's disk. Below 2 GB free it warns; below 500 MB images can't be saved.

Images are in the survey folder's `images/` folder (with `thumbs/` and a `.json` file of each image's details, including its EXIF), go into survey packages and backups unless you leave them out, and into **Export Data** as *Images (files)*. The Error check lists missing image files (error), images whose row was deleted (note), and images whose time is from the file date, more than 2 minutes from the camera's clock, or outside the survey (warnings). A rule can count a row's images: `@images >= 1`.

## Custom tables

Besides Sightings and Effort, a template has **its own tables**: other events, drone flights, focal follows, CTD casts, blow, fecal or biopsy samples, or anything else a team records. Each is a tab in the data pane (after a divider), with its own CSV file in the survey folder, and works like the built-in tables: Add row, Insert row, Delete row, Undo, Redo, Columns…, the copy-forward of the last row, Notes.

### Setting them up

**Template → Tables**, before the survey starts (the tables are part of the template's data part, so they can't change while a survey is open; the copy of the template each survey keeps includes them, so it always opens with the tables it was recorded with).

- **Add a preset** and change it to suit, or start from **+ Blank table**. The presets are **Events** (in the default template), **Photos** (photo and video passes of a sighting: see below), **Follow** (surfacings, blows and dives of a followed sighting: see below), **Drones** (drone flights), **Acoustics** (acoustic drifter deployments), **Casts** (CTD casts), **Blow**, **Poop** (fecal samples), **Biopsy** (attempts, misses included) and **Matching** (which known individual was in which sighting: see below). Blow, Poop and Biopsy link to Drones: adding one asks whether to add Drones too or leave that column out.
- Each table has a **label** (the tab's name), a **key** (letters, digits and `_`, used in the file name), a **number column** (**No** unless you name it otherwise) and a **prefix**. In the table (and its CSV) a row's No is a plain number, 1, 2, 3… like SigNo; where the row is referred to outside the table (link chips such as *drones_1 · 05:55*, the Log's No, map labels, the GPX and the events and merged CSVs) it's shown with the prefix: the table's key and an underscore unless you set another (any characters but spaces, `;`, `,` and `#`; empty for none), and it follows the key while you haven't changed it. A link can be typed as drones_1 or 1. New rows are numbered on from the highest number; you can type another identifier by hand, e.g. **1B**, **2P**, **3** to mark the kind of flight (letters after the number are yours: Spyhop never adds them, and new rows still count on, 4, 5…). Identifiers must be unique in the table (the Error check says so if one is used twice). A row keeps its number when other rows are deleted or inserted, so links to it stay right; it comes after **#**, the row's place in the table. Hovering its tab says what its rows are and what they link to.
- Every table has a RowID, the time and the platform's position when the row was added (**PlatformLat**, **PlatformLon**: the vessel's or aircraft's, not where a sample or event happened; switch off what you don't need) and Notes. (The vessel heading, VesHdg, is only in Sightings and Effort.) **Columns** have a key, a label and a type, grouped in the Type menu: *Text and numbers* (text, whole number, decimal number with a unit), *Choices* (one choice or several, from options typed in or one of the Dropdowns lists; yes / no, a checkbox stored as yes or no), *Time and place* (a time of day, with an optional **Now** button in the cell: click it, or press **Enter** or **Space** on the empty cell, for the time now; Enter again edits it, and an erased time shows the Now button again; latitude; longitude), *Links* (to a sighting or a row of another table, or to several: see below) *Calculated* (the duration between two time columns, the time since the previous row of the same follow and animal, or the **platform position at the time in** a time column: its latitude or longitude, from the trackline, e.g. where the vessel was at a drone's launch or a drifter's deployment, rather than when the row was typed; blank when the trackline has no point within a minute of it; a value **copied from the list entry in** a choice column of one of your own lists, e.g. a whale's Name from the catalog entry chosen, copied when the entry is chosen and kept even if the list changes later; or a value **from the linked row of** a link column, e.g. the sighting's Field ID, kept up to date) and *From instruments* (an **Instrument reading**: see [Columns filled from instruments](#columns-filled-from-instruments)). A column can refuse blanks (untick **Allow blanks**), be copied forward; a choice column's options are typed in or come from a Dropdowns list (yours too: see [Drop-down lists](#drop-down-lists)). **Rows per parent** (e.g. *Many per sighting*) is picked from the table's links; the table's tab says it when you hover over it. A time column with a **Now** button that's still blank is a warning in the Error check (a drone not yet recovered, a drifter not yet picked up).
- Drag a table or a column by its **⠿** handle to put it in order (or focus the handle and press ↑ / ↓); **✕** removes one; **Save** keeps them. Spyhop lists every problem at once and saves nothing until they're fixed.

### Photos

The **Photos** preset records the photos and video taken of a sighting, one row per photo pass, so a sighting often has several rows (passes, several cameras): the time, the vessel position (recorded, but hidden in the table like every table's: **Columns…** shows it), **SigNo** (the sighting, filled in from the selected one), **Camera** (its choices are the preset's: change them to your team's cameras and devices in the table's settings), **First frame** and **Last frame**, an optional **Image code** (left head, left body, right head, right body, dorsal flukes, ventral flukes, belly…; tick all that the pass shows), the **Photographer** and Notes.

The **Matching** preset records which known individuals were in each sighting, one row per individual (a sighting of three identified whales has three rows): the time, **SigNo** (filled in from the selected sighting: select it in Sightings, then Add row in Matching; a resight links to its first sighting), **Field ID** (the sighting's, kept up to date), **Whale ID** (from the **Whale catalog** list), **Name**, **Sex** and **Sample need** (copied from the catalog when the Whale ID is chosen, and kept as they were then), **Confidence** (Definite, Probable, Possible), **Matched by** and Notes. Adding the preset also adds the Whale catalog list to Template → Dropdowns, **empty**, with the columns Name, Sex (M, F, X) and Sample need (several, e.g. Dart; Photogrammetry), and without Code and Definition (Columns… can switch them on): add your team's catalog to it there: type the entries, or paste them into `whale_catalog.csv` with **Many changes at once?** (see [Drop-down lists](#drop-down-lists)). The Whale ID drop-down shows each whale's name, sex and sample need, and finds a whale by its ID or name as you type. Use **Other** for a whale not in the catalog (and its ID in Notes). The Matching table is exported like any table; the NARWC export doesn't use it.

Saving a template with Photos for the first time offers a rule (Template → Rules): when a sighting's Images isn't None, at least one Photos row must link to it. The Error check then lists sightings with images and no Photos rows.

A table's standard columns (Time, PlatformLat, PlatformLon, Notes) are listed with its columns, each with a **Hidden** tick: hidden columns are recorded but start hidden in the table (Columns… shows them). PlatformLat and PlatformLon are hidden by default.

### Follow

The **Follow** preset times the surfacings, blows and dives of a followed sighting. Where the animals are is left to resights (Position…, below) or another system such as a drone, so the table stays quick to fill in. Its columns:
- **SigNo**, the sighting followed (from the selection, like Blow), and **Field ID**, which animal of it (A, B, a photo-ID…), so animals of one sighting are timed apart; blank for the sighting as a whole. Field ID is copied forward.
- **Event**: **First blow** (starts a surfacing), **Blow**, **Fluke dive** and **Dive (no flukes)** (end it), **Behavior** (with **Behaviors** from the Behaviors list; behaviours can also go on any row) and **End** (stops the follow: any later event starts it again).
- **Obs**, and the time and the vessel's position at each row (hidden by default).
- Worked out from the times, per sighting and Field ID: **Since prev** (on a blow, the blow interval), **Time up** (on a dive: from the surfacing's first blow), **Time down** (on a first blow after a dive: the dive's length) and **Blows** (each blow's number in its surfacing, and the surfacing's total on the dive). A blow after a dive or after End starts a surfacing like a first blow; nothing is worked out across an End. Editing a time works them all out again.

**Entry → Follow** is made for entering a follow as it happens, on the laptop or on a phone or tablet with Events or Full access (see [Sharing](#sharing-with-other-devices)). Switch it on in **Settings → General → Entry tab** (off by default, kept on this computer; greyed until the template has the Follow table); devices sharing the survey get it when the laptop has it on:
- **Following:** the sighting (the one selected in Sightings, or the follow still going, to start with), any follow still going as a button, and the **Field ID** box.
- A timer: **Up** since the first blow (with the blows so far) or **Down** since the dive (with the last and mean dive times), and the last surfacing (blows, time up, blow interval).
- A big button for each entry of the Event list (renamed entries work too: one with "first" and "blow" starts a surfacing, "blow" is a blow, "dive" ends a surfacing, "end", "stop" or "lost" stops). Each click adds a row at the moment of the click. **Behavior…** asks which behaviours first.
- **Position…** saves where the animals are as a **resight** of the sighting in Sightings: bearing and its reference, distance and unit, the animal's heading (the compass buttons give a true heading; or type one) and the count. It's made for a touch screen or a small screen as well as a keyboard: tap an hour on the **clock face** for a clock bearing (12 is the bow; the reference becomes Clock), and **Pick (m)…** lists distances from 0 to 500 m in 50 m steps. The distance is in metres to start with. It's on the map, combined and exported like any resight, and adds no Follow row. A phone or tablet needs Full access for it.
- **Latest** lists the follow's last rows, with **Undo last** (your own last change).

**Tools → Summary** has a **Follows** table: for each sighting (and Field ID) followed, how long, the number of surfacings, blows per surfacing, the blow interval, time up, dive time, the longest dive and how many dives showed flukes. Only complete surfacings (first blow to dive) and dives (dive to the next first blow) count, so ones cut off by the start or end of a follow don't skew the means.

### Columns filled from instruments

A column of the type **Instrument reading** (in the Type menu under *From instruments*, for Sightings, Effort or any of the template's tables) is a decimal number that Spyhop fills in from the NMEA inputs when a row is added: **true wind speed** or **direction**, **apparent wind speed** or **angle**, **water temperature** (SST), **air temperature**, **relative humidity**, **barometric pressure**, **depth** or **speed through water**, in the unit you choose for it (kn, m/s or km/h; °C or °F; hPa or inHg; m or ft).

- **When a row is added,** the cell takes the latest reading if it's at most 60 seconds old (from the primary input, or another of the platform's inputs). A cell filled this way is tinted, with a small mark; hover over it to see where it came from.
- **No recent reading** (no sensor, or it went quiet): the cell is left blank and says *no reading*.
- **Typed in instead:** a reading this vessel has on a display of its own but not on the network (an SST probe, a hand-held anemometer) is best a **Number** column in the template rather than an Instrument reading, so it's typed in with no *no reading* mark.
- **A value you type is never overwritten:** a value typed in when the row is added is kept, and typing over a filled value keeps yours (its mark goes).
- **Rows added for a past time** (Insert row… → at a time, or copied from the rows either side) take the reading nearest that time, within 60 s, from the survey's own record of the instrument readings (`<survey>_nmea.csv`, a value every 5 s while the survey is active). The row's *Inserted:* note says which values came from it. With no reading near that time the cell stays blank.
- The column is otherwise an ordinary number column: Rules, the Error check, reports and exports use it as typed or filled. The default template has none; a template that has one takes it to every computer that uses it, and a computer without that sensor simply leaves the cells blank.

### Sightings and Effort columns

**Sightings** and **Effort** are at the top of the Template → Tables list (*default*, or *modified* once changed). Click one to set its columns for your team (before the survey, like the other tables). Each column has a **Type**:

- **Required:** always recorded (Sightings: SigNo, Time, PlatformLat, PlatformLon, Species, Num, SigLat, SigLon, Notes; Effort: Time, PlatformLat, PlatformLon, Effort, Notes). They can only be relabelled.
- **Default:** the other standard columns (Calves, Prec, IDrel, Behaviors, Cue, Obs, ResNo, AnHead, Photos, FieldID, Alt…; EffNo, Alt, Transect, Vis, SeaSt, Cloud, Weather, Glare…). Transect is off to start with. They can be relabelled or switched **off**: a column that's off isn't in the table, the CSV, the merged CSV or the voice script. Columns in a **group** are switched on and off together: the *Bearing group* (Bearing, Ref, Dist and Unit) and the *Glare group* (Glare, Gstart, Gend and Gref).
- **Watch position** (Effort): who's on watch where, Port, Recorder and Starboard by default. Add (**+ Watch position**), relabel or remove them: the Error check (an observer in two positions, hours on watch, a sighting's observer on watch), the Summary's *Observers on watch* and voice ("bow J S") use the template's positions.
- **Custom** (**+ Custom column**): your team's own columns: text, numbers, choices (their own options or a Dropdowns list), yes / no, a time, a position, an instrument reading. Give each a CSV name and a label.

**Status:** every column's box, ticked when it's on: untick it to switch the column off (a watch position or custom column too). A Required column's box is ticked and greyed out: it's always recorded. **Hidden:** ticked, the column is hidden in the table to start with (still recorded, in the files and exports): for columns most recorders don't need to see. Each computer can show it with Columns… (see [Insert row, columns and row colors](#insert-row-columns-and-row-colors)). The template's own tables have the same **Hidden** tick for their columns. **Allow blanks:** every column (here and in the template's own tables) has one; untick it for a column that must be filled in. The Error check lists a blank cell in such a column (**Blank cells**), and a voice recording marks it **not heard** when it wasn't said. **Copy forward** (Effort): ticked, a new Effort row starts with that column's value from the row before (by default every column Spyhop doesn't fill itself, except Alt and Notes: Area, Vis, the observers…); untick it for a column that should start blank.

A **label** is only what the table shows: the CSV keeps the column's **CSV name** (Species, Count…), so scripts and pipelines that read the CSVs don't change. Drag the rows to set the order of the columns in the CSV. **Restore defaults** undoes all the changes to a table.

### Log and Audio columns

The **Log** and **Audio** are in the list too (after the template's tables, as in the data pane). Their columns can be relabelled (the CSV keeps their names). The Log shows each event's type, time, position and ID; the rest of an event is in its own table. In the **Audio** table, **+ Custom column** adds a column of your team's own (e.g. a quality or review column), kept in the audio CSV and typed in the Audio table.

Their own columns are always there (Spyhop fills them in), so they can't be switched off, and Allow blanks doesn't apply.

### Links between tables

A **link** column holds the number of a sighting (SightNo) or of a row of another of the template's tables (its number column, e.g. Drones' Flight); **links** holds several (`18; 19`). They're plain numbers in the CSV, so the tables join on them in R, Python or a spreadsheet.

- In the table a link shows as a **chip**, e.g. `14 · HW-07` or `D3 · 10:58 · Drone flight`; click it to go to that row. A link to a row that isn't there (deleted, or a typo) is **struck through**, and kept until you fix it.
- Editing a link opens a picker of the rows it can point to, newest first, resights indented under their first sighting. A link column can be limited to some rows with a rule (e.g. `Aircraft is M3T`). **Links** opens a checklist.
- **Links to resights** are off by default (**Links to resights** in Template → Resights; for every table's links, and locked while a survey is open): a link to a resight is saved as a link to its first sighting (Spyhop says so), and the pickers list first sightings only. Switched on, a link to a resight keeps the resight's number and also counts for the first sighting.
- **For the selected sighting:** a table whose link to Sightings is filled from the selection (Blow, Poop, Biopsy, Follow) adds its row (**Add row**) with the selected sighting's number.
- **Renumbering** a sighting or a row that something links to asks whether to change the links as well (**Change it and the links**) or only the number.
- **Rules** can count the linked rows, e.g. a sighting with Images must have an Photos row (see [Rules](#rules)).

### Tables whose rows are events

**Its rows are events** (in the table's settings) makes a table's rows show in the Log and on the map:

- **Yes, all of one type:** every row is that event type (Drones → Drone flight, Acoustics → Acoustic drifter, Casts → CTD cast).
- **Yes, the type is chosen in each row:** a *One choice* column from the Event types list holds it (Events' **Event** column).

Only one table can be the second kind (new events with no table of their own go there), and an event type can belong to one table only.

An event table has two more checkboxes, next to the standard columns:

- **Map column** (ticked to start with) adds a **Map** tick to the table: ticked events are on the map, at the platform position when the row was added (PlatformLat / PlatformLon); unticked ones aren't (they're still in the Log and the exports). Unticked, the table has no Map column and none of its events are on the map. It needs the table's vessel position: a row with no position isn't drawn.
- **Map by default:** whether a new row starts ticked (on the map) or unticked.

All the events are in the one **Events** layer of the map's layers menu. The Log shows each event's **Map** tick (change it in the event's own row). If a preset's event type isn't in Template → Dropdowns → Event types, Spyhop offers to add it. The Error check's event checks (on land, out of order…) point at the row in its own table.

**Each event table is its own CSV** (`<survey>_other_events.csv`, `<survey>_drones.csv`…), with its own columns; the Log, the event markers and the merged CSV bring them together. **Export Data → All events in one CSV file** writes them as one file too.

## Internet use

Spyhop works without the internet. On a metered connection (a ship's satellite Wi-Fi, a phone's data), **Settings → General → Internet use** limits what Spyhop itself downloads. It's this computer's own setting (not part of the template), **Full** unless you change it, and the devices sharing its survey follow it.

| | Full | Low data | No data |
|---|---|---|---|
| Online map tiles (Settings → Basemap) | new areas download as you pan | cached and downloaded areas only | cached and downloaded areas only |
| Weather radar, online AIS map | on | off | off |
| Online overlays (management areas, your own) | refreshed as set | at most hourly | their saved copy |
| SPOT and inReach trackers | on | on | paused |
| Updates, speech-to-text engine and models, map area downloads, templates from a web address | on | ask first | off |

- A feature that the mode stops is **locked** where it's switched on, with a note saying so and a link to the setting; in the map's layers menu radar and AIS show 🔒 (**paused** if they were on). Switching back to Full turns the paused features on again.
- Everything on the vessel's own network keeps working in every mode: the GPS and NMEA inputs, AIS from the NMEA, and sharing with other devices.
- **Before you leave port**, download the survey area's map tiles (Settings → Basemap → Download an area for offline use) and anything else you need (speech-to-text models, updates).

**On a metered network, also tell each device.** Spyhop only controls its own use. Computers, tablets and phones use data for system updates, cloud photo and file sync (a tablet taking photos on deck!) and app updates unless they know the network is metered:
- **Mac, iPhone, iPad:** the Wi-Fi network's settings → **Low Data Mode**.
- **Windows:** the network's properties → **Metered connection**.
- **Android:** the network's settings → **Metered**.

**Sharing on the ship's Wi-Fi costs no data in itself:** the devices talk to the laptop over the local network, which normally isn't counted (only traffic out through the satellite link is), but check with the ship. Some ship networks keep devices from seeing each other (*client isolation*): then sharing can't work there. A small travel router with no internet connection gives your devices a network of their own that can't use data at all.

## Sharing with other devices

Spyhop's own window on the laptop only answers that laptop, and only Spyhop's pages (not other websites open in its browser). Other devices reach Spyhop only through sharing, on its own port and with the access you give them. Sharing uses plain http (not encrypted): use it on a network you trust, such as the boat's own Wi-Fi. Without a PIN, anyone on that network who finds the address can watch the survey; with one, someone on the same network could still read what devices send (the PIN and their keys included). Sharing isn't meant for public Wi-Fi such as a marina's or a conference's.

Phones, tablets or a screen on the bridge or in the galley can follow the survey live, **view only**: the map, the tables, the Summary, Reports, the instruments, resights, the Error check and this guide. Devices you trust can also **enter data** (see *Devices that enter data* below). Otherwise only the laptop running Spyhop enters or changes data and settings.

1. On the laptop, open **Settings → Sharing** and tick **Let other devices on this network connect**.
2. On the other device, join the same network (Wi-Fi or cable) and scan the QR code shown there, or type the address under it (for example `http://192.168.1.20:8766`).

Settings → Sharing lists who is watching. **Disconnect all viewers** closes their connections.

- **A PIN** (optional, 4–12 letters or digits): viewers type it once on each device. Leave it blank to let anyone on the network watch. Changing the PIN, or Disconnect all viewers, asks every viewer for it again. A wrong PIN is refused, and each wrong try makes the next one wait longer; after 10 wrong tries a device is locked out for 15 minutes.
- **What viewers see:** everything but the laptop's folders, its GPS / NMEA inputs and the details remembered from earlier surveys. The survey details shown in the Summary are included. Viewers see the settings tabs, but nothing there can be changed except how Spyhop looks in that browser: text size, the map display, columns, lat/lon format, clock. **Use the laptop's settings again** (in their Settings → General) undoes those. Each viewer also keeps its own tab, map view and Follow vessel choice.
- **Online overlays** (AIS, weather radar, map feeds) aren't offered to viewers, and a viewer's map uses only the map tiles already on the laptop (viewed before, downloaded areas and offline charts), so viewers never make the laptop use the internet.
- **If the laptop goes away** (asleep, Spyhop closed, out of range), viewers show **Lost connection to the laptop running Spyhop — retrying…** at the bottom of the screen and pick up again by themselves when it's back. The banner doesn't block taps: **View only** at the top still works.
- **A tap that does nothing says why** on a phone or tablet: view only (tap **View only** to ask for data entry), not connected to the laptop, or not part of this device's access. These, and any error on the device's page, are written to the laptop's log (with the device's name), so **Save diagnostics…** on the laptop shows what happened on the device.
- **If a phone can't open the page at all** while other devices can: check it's on the same Wi-Fi network as the laptop (not mobile data or a guest network), switch off any VPN, type the whole address as Settings → Sharing shows it (`http://…:8766`), and in Firefox on an iPhone allow Local Network (Settings → Privacy & Security → Local Network).
- **The firewall:** the first time sharing is switched on, the computer may ask whether Python may accept incoming connections. Allow it. On Windows, allow it on **private networks**, and set the vessel's network to Private.
- **Can't connect?** Both devices must be on the same network. Many guest, hotel and some ship Wi-Fi networks keep devices apart ("client isolation"); a small travel router on board avoids that. The laptop's address can change from one trip to the next: scan the code again.
- **Keep the laptop awake** while others are watching: Settings → General → Keep the computer awake (during a survey, by default). A sleeping laptop stops sharing.

### Devices that enter data

A device on the network can be **trusted to enter data**. Two common set-ups on a large vessel:

- The main laptop on the flying bridge; a **view-only** screen on the bridge for the map and routes; a **tablet on the back deck** for CTD casts, drone flights and drifter deployments (*Events* access).
- The main laptop on the bridge, plugged into the vessel's NMEA data; a **second laptop on the flying bridge** for sightings and effort (*Full* access). New rows still take their time and position from the main laptop's GPS.

To set one up:

1. On the device, open Spyhop as a viewer (above), tap **View only** in the status bar (at the top), give the device a name (e.g. *Back deck tablet*) and tap **Ask the laptop**.
2. The laptop shows **A device asks to enter data**: check the name, pick its **Access** and click **Approve**. (A request also waits in Settings → Sharing → *Devices that enter data* if nobody's at the laptop.)
3. The device reloads with its name and access in the status bar.

Access levels:

- **View only:** watches, as any viewer.
- **Events:** adds and edits rows of the template's own tables (Events, Drones, Casts, Acoustics, and sample tables such as Blow, Poop and Biopsy). *Add event* and the map's **Add event here** add an Events row. It can't change Sightings or Effort.
- **Full:** every data table (Sightings, Effort, the template's tables) and waypoints, and running the survey: Start and End survey, the survey details, the effort toggle and the Error check's fixes.

Neither changes settings, templates, inputs, voice recording, sharing, or opens, closes or deletes surveys: those stay on the laptop. A trusted device doesn't need the PIN. In Settings → Sharing the laptop renames a device, changes its access, or **Removes** it (it becomes a viewer again); the device follows at once. Each device is remembered by a random key in its browser and a fingerprint of that key on the laptop: clearing the browser's data, using another browser, or the laptop's address changing means asking again.

Good to know:

- **Undo** works per table and per person: Undo on the tablet undoes the tablet's own last change to that table, never the laptop's or another device's (all the laptop's windows count as the laptop). If someone else has changed that row since, Undo says who and leaves it: change it back by hand if needed. Redo is the same.
- **Voice recording** stays on the laptop running Spyhop, with its microphone: a device that enters data types its rows. (A browser lets a page use the device's own microphone only over a secure https connection, which sharing on the vessel's network doesn't have.)
- The laptop's log (Settings → About → diagnostics) records each change a device makes.

- On a phone, the panes are small: maximize one (□ on its heading) to use it full-screen. The pane's tabs, **Check** and buttons are one row that swipes sideways, as are the table's toolbar and the status bar, so the table keeps the height (the column help line is left out). Tables scroll sideways, the map pans and pinch-zooms, and markers open their popup with a tap.
- **Entering data on a phone or tablet:** double-tap a cell, or **press and hold** it, to change it. The value is edited in a bar at the top of the screen, so the keyboard can't cover it: **Done** saves, **✕** cancels. A drop-down cell shows its list under the bar with no keyboard (tap a choice; **⌨** brings the keyboard to type instead). Press and hold, then slide onto a choice and let go, picks it in one movement. With a mouse, press a drop-down cell and drag down to open its list, then let go on a choice.

## Backups

**Settings → Backups** keeps copies of the open survey somewhere other than the computer recording it. Each backup is the survey as a survey package (`<survey>_<date>-<time>.spyhop-survey.zip`: its tables, track, details, NMEA readings and template copy, with or without its audio recordings and images, never the whole-survey recording), which opens with **Survey → Saved → Open Survey Package…** on any computer (see [Survey packages](#survey-packages)). Backups never change the survey. Each backup holds the survey as it was when the backup started (anything entered while it's being saved goes into the next one) and is checked once it's written; one that fails the check is removed, with a passing message, and the next backup tries again.

- **Backups to a drive:** tick **Back up the open survey to a folder on this computer while it's active**, choose the folder (**Choose…**: an external drive or a USB stick, not the drive Spyhop's data folder is on), how often (every 5 minutes to every 2 hours), how many to keep of each survey, and whether to include the audio recordings and the images. A backup is saved at that interval while the survey is active, only when something has changed, and once more when the survey ends. **Back up now** saves one at once. If the folder can't be written (the drive was unplugged), Spyhop says so here and with a warning, and tries again at the next interval.
- **Backups pulled by other devices:** with sharing on (Settings → Sharing), a trusted device that you allow (tick **May pull backups**, here or in Settings → Sharing) can copy the open survey over the network, so a second computer keeps a copy if this one fails. The table says when each last pulled one.
- **Pull backups from another Spyhop** (on the second computer, e.g. a laptop on the bridge, also running Spyhop): type the main computer's sharing address (its Settings → Sharing shows it, e.g. `http://192.168.1.20:8766`), a name for this computer and its PIN if it has one, and click **Connect**. The main computer shows **A computer asks to pull backups**: click **Approve** there. Then choose the folder to save them in, how often (or **Only when asked**: **Pull a backup now**), how many to keep, and whether to include the audio. Backups are saved in a folder named after the survey, only when the survey has changed. **Disconnect** stops it (remove the computer on the main one too, in Settings → Sharing).
- **In a browser** (a laptop or tablet that opened Spyhop at the main computer's sharing address and was trusted, see [Devices that enter data](#devices-that-enter-data)): once the main computer allows it to pull backups, its **Settings → Backups** has **Download a backup now**, and in Chrome and Edge on a computer **Choose a folder and start** saves one to a folder at the chosen interval while the page is open (after reloading the page, click **Continue saving**). For backups that carry on with no page open, run Spyhop on that computer and pull from the main one.
- The backup settings are each computer's own: they're never in a template.

## Error check

**Tools → Error check:** click **Run error check** before you finish a survey (or any time). It lists problems as **errors** (must fix), **warnings** (probably wrong) and **notes** (worth a look). **Show** takes you to the row and column in the data table (the row flashes). It doesn't change anything, except when you click a **Fix** button. **Save report…** downloads the list as a CSV.

**Check** and the counts of the last check (errors, warnings, notes) show at the right of the data tables' header, next to the data tabs, whenever a survey is open (– – – until it's been checked). Click it to run the check and open the Error check. A dot means the data has changed since. **What is checked** lists every check, with a link to your rules (Template → Rules).

**Check automatically** runs the check quietly every 1, 2, 5, 10, 15 or 30 minutes while a survey is active (off by default). The counts next to the data tabs, the highlights in the tables are kept up to date, and a message pops up when a check finds more errors or warnings than the one before. It's a shared setting, so it travels with the template.

**Highlight in the tables** (next to the Show filter) colors each cell with a problem in the Sightings, Effort, Log and event tables, in the color of its level (red for errors, amber for warnings, blue for notes), for the levels ticked in Show. A problem with a whole row colors the row number; hover over a cell to read its problems. The colors are from the last check: run it again after fixing things. It's remembered on this computer.

It checks:

- **Survey details:** every field filled in (the station position and altitude only when needed), and a valid email.
- **Blank cells:** the columns with Allow blanks unticked in Template → Tables. By default, Sightings: everything except Behaviors, Cue, Bearing, Ref, Dist, Unit, Alt, ResNo, FieldID and Notes; Effort: everything except Alt, Transect, Area, Stratum, Notes and the glare bearings (Start and End rows need only the time and position). Events: the time, the position and the event type. Your own tables: the columns with Allow blanks unticked.
- **Valid values:** choices are in their lists; numbers, positions and times can be read; no time is in the future; nothing is before Start or after End; rows are in time order; no SigNo, EffNo or table number is used twice; the survey starts with Start and has an End.
- **Plausible values:** Num a whole number of at least 1 (flagged over 500); Calves a whole number (or NA), with a warning when every animal is a calf; Bearing 0–360° and Dist not negative, given together and with their Ref and Unit; relative bearings have a heading, and on a shipboard survey, a warning for relative bearings when the heading is the GPS course (no heading sensor); animals within 10 nm of the vessel and no further than the visibility; vessel positions within 0.5 nm of the trackline; positions not on land (by the bundled coastline, ignoring the first 0.5 km); glare bearings given when there's glare.
- **Trackline:** a jump faster than **50 kn** (shipboard, and when the platform type isn't set), **30 kn** (stationary) or **200 kn** (aerial and other), or a gap with no position for over **120 s** (or 3 track intervals, if longer). The limits are fixed, so every check of every survey uses the same ones. Each jump or gap has a **Fix** button that adds an **ERROR** row to the Effort table one second after the last good track point, plus a row at its end that puts the effort and conditions back. The trackline is broken there (see *Trackline breaks* in [Map](#map)), and ERROR counts as off effort.
- **Resights:** each ResNo names an existing earlier sighting of the same species; a **warning** when the animals would have swum faster than **30 kn** from one sighting to the next.
- **Protocol:** a new Effort row at least every 1.5 × the Weather reminder's interval (Tools → Reminders) while on effort; nobody in two watch positions at once; the sighting's observer is on watch; a sighting entered twice (events of the same kind close together aren't flagged: write a rule if your team wants that). Notes list sightings off effort, effort in sea state above 5 or visibility under 0.5 nm, and observers on watch over 2 hours without a break.
- **Rules:** each row that breaks one of your team's [rules](#rules), at the rule's level and with its message. A note says when a rule names a value that's no longer in its list.

### Rules

**Template → Rules** holds your team's own checks of the values in one row of **Sightings**, **Effort**, the **Log** or one of the template's own tables (Photos, Drones, Casts…). Each rule reads as a sentence: *if* every "if" condition is true, *then* every "then" condition must be true too. For example:

| Table | If | Then |
|---|---|---|
| Log | Event is CTD cast | ID isn't blank |
| Effort | Weather is Fog | Glare is not Severe |
| Sightings | Behaviors includes Mom/calf | Calves > 0 |
| Sightings | Species is Unid. large whale | IDrel is Definite |
| Sightings | Calves ≥ 0 | Num ≥ [Calves] |
| Sightings | Images is not None | Photos rows linked to it ≥ 1 |
| Photos | First frame ≥ 0 | Last frame ≥ [First frame] |

The last one is the rule Spyhop starts with: there can't be more calves than animals.

- **The list:** each rule is a numbered line with its **on/off switch**, its level, its table and, in italics, what it checks (its message, or the rule itself in words). Click the line to open the rule and see or change its details; click again to close it. The switch works without opening it. Drag ⠿ to change the order.
- Choose the table beside **New rule for** and click **Add a rule** (the new rule opens), then for each condition choose a column, a test and a value. The tests depend on the column: **is**, **is not**, **is one of**, **contains** and their opposites for text and choices; **includes** and **doesn't include** for Behaviors; **=**, **≠**, **>**, **≥**, **<** and **≤** for numbers; and **is blank** / **isn't blank** for any column. The value box offers the column's list entries.
- **Linked rows:** besides its columns, a rule can count the rows of another table that link to the row (under *Linked rows* in the column list), e.g. *Photos rows linked to it ≥ 1*: a sighting whose Images isn't None must have at least one Photos row linked to it. For Sightings, links to a resight count for its first sighting; with links to resights off, a resight counts the links to its first sighting. A broken count points at the row's number (SigNo).
- **Effort in force** (Sightings): the Effort value in force at the sighting's time (the last Effort row at or before it), e.g. *Effort in force is TRANSECT* → *Bearing isn't blank*: a sighting on a survey line needs its bearing. In rules.csv it is written `@effort`.
- Rules use the tables as the template has them: a relabelled column shows its new label, a column that's switched off can't be used, and a rule on a table the template doesn't have is listed as a problem (and not checked).
- **A value in [brackets] is another column of the same row**, e.g. Num ≥ [Calves]. For **is one of**, separate the values with `|` (`Fog | Rain`).
- **+ and** adds a condition. A rule with no "if" conditions applies to every row.
- **A condition on a blank cell is false**, except **is blank**. So a rule doesn't apply to a row whose "if" cell is blank, and a "then" condition fails on a blank cell. Number tests are false unless both sides are numbers (NA isn't one; use **is NA**).
- **Level:** whether a broken rule is an error, a warning or a note. **Message:** what the Error check says (blank: the rule itself). **The switch:** off keeps a rule without checking it. For Sightings, **Resights** says whether resights are checked too.
- **Test on this survey** lists the rows of the open survey that break the rule as it is on screen, saved or not; click one to go to it. It works during a survey too.
- **Save** keeps the rules; Spyhop says what's wrong and saves nothing until it's fixed. **Revert** discards unsaved changes.
- The rules are in the template (`rules.csv`, in its protocol), so every computer using it checks the same way. They only change what the Error check reports, never the data, so **they can be changed during a survey** too. For many changes at once, edit `rules.csv` like the lists, and click **Reload from the file**.

## Summary

**Tools → Summary** (Ctrl/⌘+4) shows:

- the summary numbers (sightings, number of animals, species, time on effort, on-effort and track distances, events), then the survey's start and end times, duration, details and notes
- the time spent in each on-effort value
- counts by species (sightings, number, calves) and by event type. Resights aren't counted again: each sighting counts once, with the largest number and calves seen on it or any of its resights.
- **North Atlantic right whale sightings:** each one, with time, position, number, calves (0 when none), field ID and notes
- **observers on watch:** the time each observer spent at each watch position (Port, Recorder and Stbd by default) while on effort, and their total
- the range of environmental conditions (visibility, sea state, weather, glare) for the whole survey and on effort only
- While on effort, *Time on effort*, the distances and the watch times count up live (marked ●).

**Save as HTML…** saves the summary as **one HTML file**, with an interactive map of the survey at the top: the track (click a stretch of it for its effort, from and to, and its Effort row), sightings and their lines, and events (off to start with: tick **Events** in the map's layers menu), with popups, on **Esri Ocean** (the offline coastline when there's no internet). It opens in any browser, even offline, so it's easy to email or share. Under its map is the same **replay timeline** as Replay Survey's (the Effort band, sightings above and events below, in their map shapes and colors): it starts on the whole survey; drag the playhead, click a sighting or event, or click **▶** (1×–300×) to see the survey up to that time, with the vessel where it was and the lines through each sighting's resights as far as it has got; **Whole survey** shows it all again. The PDF has no timeline. **Save as PDF…** saves the same summary as a PDF, with a map made for paper: zoomed to the survey, on the **Esri Ocean** basemap when there's internet (the offline coastline otherwise), and a **legend** of the point symbols. PDFs need Google Chrome or Microsoft Edge. Each is saved where you choose.

## Reports

**Template → Reports:** a report is a chosen part of one table: some rows, some columns. It updates as you change it, and can be saved as CSV, HTML or PDF.

Reports can be run, saved and changed at any time, during a survey too: they never change the data. Saved reports are part of the template (its protocol): share them with Template → Current.

- **Table:** Sightings, Log or Effort. Sightings reports leave out resights: each group of animals appears once, as its first sighting.
- **Species** (Sightings) or **Event types** (Log): the codes in this survey, with how many rows each has. Click one or more to keep only those; none picked keeps all. **Add a species…** finds any entry in the list.
- **Columns:** tick the columns to show; drag a ticked one by its **⠿** to set the order. Besides the table's own columns there are **Time**, **Time (formatted)** (`2026-11-07 10:54 EST`), **Date**, **Clock time**, **Position**, **Latitude**, **Longitude** (in the lat/lon format of Settings → General; for sightings the animals' position) and the **Species code** or **Event code**.
- **More conditions:** **On effort only**, a **time range**, and any number of conditions on a column: *is*, *is not*, *contains*, *doesn't contain*, *is blank*, *isn't blank*, *is more than*, *is less than*. All must hold.
- The result is in time order, with a **total** under number columns (Num, Calves). Click a row to show it in its table.
- **Export CSV…**, **HTML…** and **PDF…** save the report where you choose. The HTML and PDF pages have the survey name, dates, platform, organization and chief scientist, then the table and its totals.
- **Saved reports:** **Save report…** keeps the current report by name. A saved report that you change is marked • until you **Save changes** (or **Undo changes**); **Save as new…**, **Rename…** and **Delete…** do what they say. Spyhop starts you off with **Right whales**, **Blue whales**, **Dead birds** and **Gear**.
- **Run Reports…** saves several saved reports at once: tick the reports, the formats and the folder to save them in. Each saved report is also offered in **Export Data…**, as a CSV.

## Planning routes

**Tools → Routes.** **Saved Routes** (top of the tab) lists the routes in the `routes` folder in Spyhop's folder, one GPX file each, with its mode, waypoints, length and when it was saved:

- **Show** puts a route on the map on every tab, in its own color (**Routes** in the map's layers menu switches all routes on or off, the activated route too, also while the Routes tab is open; adding a waypoint switches it back on). Click a waypoint for its position and distance from the vessel. **Show all** / **Hide all**.
- **Open** loads a route into the editor below, to change it or activate it (Spyhop asks first if the route you're editing has unsaved changes). **Close** puts it away. **Zoom to** and **Delete** (after asking).
- **New route** starts an empty one; **Import GPX…** loads a GPX file; **Open the routes folder**; **Refresh** picks up GPX files copied into the folder. A GPX file that wasn't made by Spyhop opens as a manual route.

**Create New Route:** the current route is drawn on the map with numbered waypoints and kept between sessions. While it's a **draft** it shows only while the Routes tab is open; once **activated** it stays on the map from every tab.

- **Survey speed** (kn) sets the times.
- **Start point:** type its latitude and longitude, click **Pick on the map** and click, or click **Use the vessel position now**. Switching between modes keeps it.
- **Manual:** set the start point, then click **Add points on the map** and click where each further waypoint should go. Drag a waypoint to move it; **Undo last point** or ✕ in the waypoint list takes points off.
- **Systematic — parallel legs** ("lawnmower"): the **survey direction** (the bearing of leg 1), the **number of legs**, the **leg length** and **leg spacing** (nm), and which side the next leg goes to. Drag waypoint 1 to move the whole pattern.
- **Systematic — sawtooth** (zig-zag, no crossings): the **survey direction** (the way the whole pattern advances), the **leg length**, the **angle between legs**, whether the first leg goes to starboard or port, the **number of legs**, and **One way** or **Return** (a crossover leg at the far end onto a reciprocal sawtooth that comes back through the outbound one).
- **Systematic — area:** click **Draw the area** and click the area's corners on the map in order around it (at least three; **Done** closes it; drag a corner to move it, **Undo last corner**, **Clear the area**). Set the **line direction**, the **line spacing** (nm) and whether the **first line** is half a spacing in from the edge or on it: Spyhop fills the area with parallel survey lines, joined end to end by crossings, starting at the end nearest corner 1. A line crossing a bay of an area with an inward corner runs straight across it.
- **Snap points to** (any mode): points clicked or dragged on the map (waypoints, the area's corners, the start) go to the nearest 1°, 0.1°, 0.01°, 0.001°, 10′, 5′, 1′ or 0.1′ of latitude and longitude, or a step of your own (**Another step…**, in degrees or minutes), so a roughly drawn trackline comes out square on the chart. **Snap the points placed so far** moves the ones already there.
- **Activate route** locks the waypoints and keeps the route on the map from every tab; **Deactivate** to edit it again. **Close route** empties the editor; **Clear waypoints** removes its waypoints but keeps it open; **Zoom to route**.
- **Tables:** **Legs** (from/to, course, distance, time, running totals and the ETA if you start now), **Totals** and **Waypoints**. Times assume the survey speed and no time for turns.
- **Appearance:** color, line style, line width and waypoint size, saved with the route.
- **Active route waypoints:** click one for its number (and a designed route's own name for it, such as *Turn 3*), its position, and its distance and bearing from the vessel, kept up to date as the vessel moves.
- **Navigate along this route** (and **Navigate** in Saved Routes, or **Navigate from here** in a route waypoint's popup): see [Navigating to a waypoint or along a route](#navigating-to-a-waypoint-or-along-a-route).
- **Save route** keeps it in the routes folder under its name; **Save as new…** saves a copy under another name. **Export GPX…** downloads it for a chart plotter or other navigation software. A GPX saved by Spyhop holds the whole design, so it opens again exactly.

### Navigating to a waypoint or along a route

Spyhop can navigate to a waypoint or along a route to tell you **how long a transit will take**. It isn't for steering: there's no cross-track error.

- **Start:** a waypoint's popup → **Navigate to**; the Waypoints tab → select a waypoint → **Navigate to**; right-click the map → **Navigate here**; Tools → Routes → **Navigate along this route**, **Navigate** in Saved Routes, or **Navigate from here** in a route waypoint's popup. A route starts at the waypoint ahead of the vessel (the end of the leg it's nearest to). Starting something new while navigating asks first.
- **On the map:** the route is highlighted, the leg ahead in yellow, the legs already done faint and dashed, and a dotted line joins the next waypoint to the vessel. Navigating to a single point (a waypoint or a map point), the line from the vessel to it is drawn like the leg ahead on a route. The next waypoint has a dashed arrival circle.
- A route's waypoints are known by their **number** (*Next waypoint 2 of 5*).
- **The navigation box** (top right of the map): the next waypoint, its **distance** and **bearing** (true, and magnetic), **VMG** (how fast the distance to it is shrinking), the **time to go** and **ETA** there, and for a route the distance and time **to the end** and the **ETA at the end**. **Next ▸** and **◂ Previous** move along the route; ✕ stops; click the box's title to fold or unfold it. View-only devices see the box too.
- **Reaching a waypoint:** within the arrival distance. Spyhop says so and goes on to the next one; at the last waypoint, navigation stops.
- Navigation carries on after Spyhop restarts. It doesn't change any survey data.

**Settings → General → Navigation:**

- **Arrival distance (nm):** 0.1 nm unless changed.
- **Average VMG over (s):** 10 s unless changed. Longer gives steadier numbers that are slower to follow a change of speed or course.
- **ETAs from:** the measured VMG and speed (the next waypoint at the VMG, the rest of the route at the average speed over ground), or **a fixed speed** for every leg (useful before leaving, or while stopped). With no headway (VMG under 0.2 kn), times show —.
- **Go on to the next waypoint when one is reached** (otherwise click Next) and **Show the navigation box on the map**.

These are this computer's settings.

## Overlays and maps

### Offline overlays

**Tools → Overlays → Offline overlays:** import GeoJSON, GPX or KML files, **show or hide** each one, zoom to one, or remove it; and add **past surveys** in the data folder as overlays (their trackline, sightings and events; click **Update** after changing one). Click an overlay's **color** to draw it in another color (↺ goes back to its own). *Imported overlays* in the map's layers menu switches them all on or off.

### Online overlays

Live data from the internet, drawn over the map (Tools → Overlays, below the offline ones). Each is also in the map's layers menu, and the ones you leave on are on next time.

- **AIS vessels** from [Open Waters AIS](https://openwaters.io/ais/), a free network of coastal-authority feeds and volunteer receivers. Spyhop asks for the vessels in view every 30 s and when the map moves. Each vessel is colored by type: a triangle pointing the way it's heading when it's moving, a dot when it isn't. Click one for its name, MMSI, type, speed, course, status, when it was last heard, and its distance and bearing from your vessel. **Hide AIS vessels that aren't moving** thins a busy harbor. AIS from the internet can be minutes old and misses vessels out of receiver range: **not for navigation or collision avoidance**.
- **Weather radar, US** (NOAA NEXRAD, from the Iowa Environmental Mesonet, every 5 minutes) and **worldwide** (RainViewer, every 10 minutes, where radars exist). **Radar opacity** applies to both.
- **Map feeds:** areas, lines or points from the web, such as management zones.
  - **Ready-made:** **Right whale Seasonal Management Areas (NOAA)** (drawn solid while in effect and dashed otherwise) and **Right whale Slow Zones / DMAs (NOAA NEFSC)**.
  - **Any feed:** a name and an address: an ArcGIS address ending in `/FeatureServer/<number>`, `/FeatureServer` or `/MapServer/<number>`, or a link to a GeoJSON file.
  - Each feed has **Show**, a color, how often to fetch it again, **Update now**, **Zoom to** and **Remove**. Spyhop keeps the last copy of each feed, so it still shows offline. Always check official notices: these are approximate.
- AIS and radar need the internet and aren't kept for offline use. The map feeds (their addresses) and which online overlays are on are this computer's own.

### Base maps and offline charts

- **Map tiles** (Settings → Basemap): **Online map tiles** and **Offline map tiles** (the files in the charts folder, and the built-in **Coastline (offline)**). The choice is remembered on this computer.
- **Coastline (offline):** the world coastline from Natural Earth (1:10 m), so you have a map even with no internet and nothing downloaded. It is coarse: don't navigate by it.
- **Online layers:** **Seascape depths (feet)**, the default (Open Waters' bathymetry, with depth shading and labeled contours; the readout gives the depth at the cursor; not an official chart and **not for navigation**), Esri Ocean, Esri Imagery, NOAA charts and OpenStreetMap.
- **Browsing cache:** everything an online layer shows is saved on this computer as you view it, so areas you've looked at stay available offline.
- **Download an area for offline use** (Settings → Basemap): move the map to cover the survey area, choose the layer, the zoom range and a name (e.g. *Cape Cod Bay*), and click **Download** while you have internet.
  - The area is saved as one file in the charts folder, `<name>.mbtiles`. Downloading again with the same name adds to it.
  - Spyhop shows roughly how many tiles that is first, and a progress bar while it runs. Each zoom level has four times the tiles of the one before, so keep the highest zoom modest for a big area: 12–13 suits a day's survey area, 14–15 a harbor.
  - Seascape doesn't include land detail; download the area in **Esri Ocean** too if you want it. OpenStreetMap can't be downloaded (its tile policy forbids it).
- **In the charts folder** (Settings → Basemap): every `.mbtiles` file, with what it was made from, its zooms, tiles, size and date. **Select** puts one on the map on its own, as you'll have it at sea; **Delete** removes it. A file works on any computer with Spyhop: copy it into that computer's charts folder and click **Refresh**.
- **MBTiles charts of your own:** put `.mbtiles` files in the charts folder and click **Refresh**. Free, weekly-updated **NOAA nautical charts** for US waters are at <https://distribution.charts.noaa.gov/ncds/>.
- To add an online layer of your own, create `tile_sources.csv` in Spyhop's folder with the columns `name,url,attribution,overlay,max_zoom,kind` (kind `raster` for an XYZ tile server or an ArcGIS `export` URL using `{bbox}`, or `style` for a MapLibre `style.json`).

Offline charts are never part of a template (they're far too big); copy them between computers separately.

## Templates

### What's in a template

A **template** is one small file, `<name>.spyhop-template.zip`, holding a team's data collection: what the **Template** tab shows. It has two parts:

- **The data part**, which says what's recorded and what the values mean, and so is locked while a survey is open:
  - the drop-down lists: species, event types, behaviors, cues, crew, effort, visibility, weather and the rest, and your own lists (Template → Dropdowns)
  - the tables (Template → Tables): Sightings, Effort, the Log and Audio as your team keeps them, and your own tables
  - the reticles
  - the track point interval, the magnetic variation, the altitude unit, whether the survey monitored every species shown and the export tools (Template → Configuration)
  - links to resights (Template → Resights)
- **The protocol**, the team's way of working that doesn't change the data, which can change at any time:
  - the rules (Template → Rules)
  - the checklists (Template → Checklists)
  - the rules for combining resights (Template → Resights)
  - the NARWC export's settings (Template → NARWC)
  - the saved reports (Template → Reports)
  - the keyboard shortcuts (Template → Shortcuts)
- **Optionally** (ticked when saving): waypoints, routes and offline overlays. These are only ever added to a computer, never replacing what it already has.
- **A record of changes** (who changed what, and when) and the oldest Spyhop that can use it.

**Settings are never in a template.** Everything in Settings (units, clock, bearings, the default observer altitude, the Log tab, audio and voice, keep awake, the raw NMEA log, the GPS / NMEA inputs, internet use, sharing, backups), the map display, the reminders, the map feeds and which online overlays are on are this computer's own, kept in `spyhop-local.json`. A recorder can change them at a watch change, to suit the situation or their own way of working, without changing the data or the template. (Spyhop 0.94 and before kept many of them in the template: using an older template leaves them out.)

Each save of the settings files (`spyhop-local.json` and the template's `spyhop-config.json`) keeps the one before as a hidden copy. If a file can't be read when Spyhop starts (a power cut while it was being saved, say), Spyhop uses that copy and says so; the damaged file is kept beside it (hidden, named `.<file>.damaged-<date>`), never overwritten.

Every computer has a **current template**: the one in use, kept unzipped in `templates/current` in Spyhop's folder. Editing anything in the Template tab changes the current template; Template → Current says when it no longer matches the saved template it came from (**modified**).

### Drop-down lists

**Template → Dropdowns** edits the lists of the current template: **Species**, **Events**, **Behaviors**, **Cues**, **Crew** (everyone aboard who may be on watch, make a sighting, fly a drone…), **Count precision**, **ID reliability**, **Photos**, **Effort**, **Visibility**, **Sea state**, **Cloud**, **Weather**, **Glare** and **Reticles**.

- **Label, code and definition.** The label is what observers see in the drop-down and what the tables store. The code is what an export for a database can use instead. The default lists carry standard codes: HUWH for a humpback whale, 54 for feeding, 03 for a count precision of ±5, and so on. A template can bring a database's full lists, or your own codes. The definition is shown in the drop-down (hover over an entry) and in the Behaviors checklist.
  - **Codes may repeat:** several labels can share one code. *Surface feed*, *Subsurface feed* and *Skim feed* are all behavior 54, for example, so your team keeps its finer labels and the export still has the database's code. Labels must be unique.
  - Typing a code in a cell picks its entry (HUWH gives Humpback whale), as long as only one entry has that code.
- **Value:** Visibility entries carry the visibility in nautical miles (*10+ nm* is 10), which the Error check uses to flag sightings beyond the visibility. Sea state entries carry the sea state as a number. The default sea states go in halves (2.5 is between 2 and 3), and a half's code is the next whole number up; *7+* is 7 or more.
- **Groups and Shown, for long lists:** Species and Behaviors have a **Group** (typed in: entries with the same Group are gathered under it as a heading in the drop-down, e.g. *Large whales*, *Feeding*; spell it the same way each time) and a **Shown** tick. Events, Crew and Reticles have a Shown tick too, so a team can keep one set of lists and show only what a survey uses.
  - An entry that isn't shown is left out of the drop-down, but it's still a valid value: type its label or its code in the cell to find it (it's marked *not shown*). In the Behaviors checklist, **Show all** lists them.
  - This keeps the drop-downs short when a template brings a long list (a full species list can have about 300 codes).
  - **Find** (above a long list, or one with Shown) filters the rows by label, code or group. **Show all** / **Hide all** (or **Show these** / **Hide these** while finding) tick or untick Shown for every row in view.
- **Effort entries** have a label, a status (on or off effort), a **code**, a definition and a color.
  - The **code** is what an export writes for the entry: type the code your database uses, as in the other lists (a template made for a database brings its codes). The default list's codes are leg types: *0* off watch, *1* transit, *2* survey line, *4* circling. Start, End and ERROR are always off effort.
- **Colors:** species, events and Effort entries have a color, chosen from a list of color names, each with its swatch (in order of hue; type to find one, e.g. *blue*). *none* leaves the color to the default (Settings → General → Map display). A list file may also give a code such as `#1f6fd1`, which is shown as it is.
- Drag an entry by its **⠿** handle to set the order of the drop-down (or focus the handle and press ↑ / ↓); entries with a group are gathered under its heading. **✕** removes an entry, **Add entry** and **Sort A–Z** do what they say, a click on a column's heading sorts the list by that column (again: the other way; **Shown** puts the shown entries first), and **Save** keeps the changes. Spyhop shows what's wrong and saves nothing until it's fixed.
- Renaming or removing an entry doesn't change rows already recorded; the Error check flags values that are no longer in the list.
- **Start**, **End** and **ERROR** in the effort list can't be renamed or removed, and at least one effort entry must be on effort.
- **Other:** most lists have Other, the placeholder for anything missing from them (the reticles have **reticles-Other**, which keeps the reading but works out no distance). Record such a row as Other, with a note, and after the survey add the right entry and replace Other. To have the Error check list the rows that use it, add a rule (Template → Rules), e.g. *Species is not Other*. Other can't be renamed or removed. The lists of conditions and confidence (count precision, ID reliability, photos, animal heading, visibility, sea state, cloud, weather, glare) are closed lists, with no Other.
- **While a survey is open only the colors, groups and Shown ticks can be changed.** Close the survey to edit the rest.
- **Your own lists:** **+ New list** (after the lists' tabs) makes a drop-down list of your team's own, e.g. cameras, image codes or tag types, with a name, an optional code and a definition for each entry (and Other, last), and a **Shown** tick like Species: an entry not shown is left out of the drop-down but is still valid and found by typing (e.g. whales presumed dead in a catalog). Shown ticks can change during a survey; **Show all** / **Hide all** act on the entries found by the search box. Choose it for a choice column of one of the template's tables (Template → Tables → the column's **From** menu: *Dropdowns: Cameras*). **Rename** and **Delete list** sit beside its name; a list a table uses can't be deleted (it says which). Your own lists are part of the template: their names and columns are kept with its tables (`tables.json`) and their entries in their own CSV files, so they travel with it and are fixed while a survey is open too.
  - **Columns…** switches **Code** and **Definition** on or off (a catalog may need neither: switched off, they aren't in the list or its file; switching off one that has values asks first) and adds columns of the list's own, e.g. a catalog's Name, Sex and Sample need: **Text**, **Number**, **One choice** or **Several choices** (with the choices typed in, or blank for any value; several are separated by `;`). Tick **In the drop-down** to show a column beside the label in the tables' drop-down, where typing finds it too. A table can copy a column into its rows: a *Calculated* column **copied from the list entry in** the choice column (see [Custom tables](#custom-tables)).
  - Type each entry's values in the list's columns as for Label, Code and Definition (a One choice column is a menu of its choices), or fill many at once in the list's CSV file (**Many changes at once?** below the list). Saving lists any problems: a value that isn't one of a column's choices, a number that isn't one, a label used twice.
  - A long list (a catalog of hundreds) shows its first 200 entries: **Find** narrows them, and *show all* shows the rest.
  - A list may hold information your team shares only among itself (a catalog, say): it's kept in this computer's template and in the templates you save from it, so share those only with your team.
- **Many changes at once:** each list is a CSV file in the current template (`species.csv`, `behaviors.csv`, `sea_state.csv` and so on: the list's name in lower case, with _ for spaces, and `event_types.csv` for Events; your own lists too, e.g. `whale_catalog.csv`). **Open** opens it in your spreadsheet program; edit it, keep the header row as it is, save it, and click **Reload from the file**. A list of your own has the columns Label, Code and Definition (unless they're switched off), its own columns (Name, Sex…) and Shown (yes or no; blank, or no Shown column at all, means shown), named as in Template → Dropdowns: to fill a catalog, paste its entries under those headings. A column the list doesn't have is left out (add it with **Columns…** first), and anything wrong in the file (a value that isn't one of a column's choices, say) is listed above the list.

### Editing the shortcuts

In **Template → Shortcuts**, click a shortcut's keys and press the new ones, choose what it does from the list, and click **Save**.

- Shortcuts that add a row can pre-fill columns, e.g. `Species=Fin whale;Obs=OBS1`.
- **Focus:** the column selected in the new row of a shortcut that adds a row (or a resight), ready to type in; for example, Num for a species shortcut, so you can type the number straight away. Blank selects the first empty column, as Add row does.
- Keys need Mod (⌘ Command on a Mac, Ctrl on Windows and Linux) or Alt (Option on a Mac), so they don't get in the way of typing; F1–F12 work alone. On a Mac the Control key can't be used.
- Keys used twice are flagged, and combinations the browser or the computer may take (e.g. Ctrl+W) are marked.
- **Restore the default shortcuts** puts the original set back (click Save to keep it), and **Revert** discards unsaved changes.
- For many changes at once, edit `shortcuts.csv` the same way as the lists, and click **Reload from the file**.

### Using, saving and sharing templates

**Template → Current** lists the templates in the templates folder (`templates/saved`), with each one's description, its latest change, and which one is in use.

- **Select** shows what a template would change, grouped as data, protocol and added items; nothing changes until you click **Use it** there, which replaces this computer's current template with it, with no merging. A backup of the current template is kept first (**Backups → Restore…** undoes it).
- **Save as a new template…** saves the current template as a new file; **Update <name>…** (below the list) replaces the saved template in use with the current template. Only the template in use can be updated: to change another, select it first. Both ask for your name and what changed, and add it to the template's record of changes (a new template's record starts fresh, with that entry first).
- **Template → Current** has the templates on this computer (the saved templates, with Save and Update) and backups; **Template → Online** has the **Official templates** (those published with Spyhop in the [spyhop-templates](https://github.com/hansenjohnson/spyhop-templates) repository on GitHub, such as the NARWC templates: each with its version, what it needs, and what this computer has of it, marked *update available* when the repository has a newer version; **Check** it like any web address) and **A template from the web** (your team's own, by its address). The official list needs the internet; with Settings → General → Internet use at No data it says so.
- **Name and version:** a template's name is its file's name (*ccb-aerial* is `ccb-aerial.spyhop-template.zip`); its **version** (optional) is set when saving, e.g. *1.0*. When the template has changed, saving it offers the next version (1.0 → 1.1, 2 → 3): change it if you like, e.g. to 2.0 for a big change. Template → Current shows the version beside the name and **Name and version** for the current template, and each survey records it. A template got from the web is kept under its own name. A **Description** says what the template is for and who uses it, shown in the list (what changed in each save is kept separately, in its record of changes). Once anything in the current template differs from the saved template it came from, it's marked **modified**: you can still record with it, but it's no longer exactly the published template.
- **A template from the web:** paste the template's web address and click **Check** to see what would change, then **Pull it**. A copy is kept in the templates folder for offline use. A team can keep its template on Google Drive, Dropbox or GitHub, and each computer gets the latest with one button. See [TEMPLATES.md](TEMPLATES.md) for sharing and hosting templates.
- **Open the current template** opens its folder, for editing files by hand.

### What can't change during a survey

While a survey is open (from Start until it's closed, also after its End row), nothing in the template's data part can change: the drop-down lists (except their colors, groups and Shown ticks), the reticles, the custom tables, the track point interval, the magnetic variation, the altitude unit, monitoring all species, the export tools and links to resights (Template → Configuration, Dropdowns, Tables and Resights). Their controls are greyed out, and editing their files by hand is undone when they're read again. Close the survey (Survey → Close Survey…) to change them: an open survey keeps the template it was recorded with, so a change wouldn't show in it anyway. So the copy of the template kept with each survey is exactly what its data were recorded with.

**Template → Current and Online are greyed out while a survey is open:** no template can be used, saved, updated, got from the web or restored from a backup until the survey is closed. You can still download a saved template and open the templates folders. The protocol (rules, combining resights, reports, the NARWC settings, shortcuts) and the lists' colors, groups and Shown ticks can still be changed in their own tabs, and so can every setting.

### A survey recorded with another template

Each survey keeps a copy of the template it was started with (`<survey>_template.zip`), its custom tables included: the survey always opens with the tables it was recorded with. Survey → Current shows each survey's template, and says when its copy differs from the current template (for example, after the lists were edited, or when a survey from another team is opened). The data aren't changed either way, but the drop-downs, colors and the Error check follow the current template. **Close the survey and use its template…** (once the survey has ended) closes the survey and opens its template in Template → Current, where **Use it** makes it the current template (with a backup first).

## Your data

### Folders

Spyhop's own folder holds your templates, settings and surveys:

- Windows: `%APPDATA%\Spyhop`
- Mac: `~/Library/Application Support/Spyhop`
- Linux: `~/.local/share/Spyhop`

Spyhop's folder, the survey data folder, the program folder and the diagnostic logs are listed in **Settings → About**; click one to open it.

```
Spyhop/                                   (Spyhop's own folder)
  templates/
    current/   the current template (unzipped): species.csv, crew.csv, event_types.csv,
               behaviors.csv, cues.csv, effort.csv, visibility.csv, weather.csv, reticles.csv,
               your own lists' files (e.g. whale_catalog.csv), tables.json (the tables, and
               your own lists' names and columns), rules.csv, shortcuts.csv,
               and spyhop-config.json (settings, inputs, map display, map feeds,
               saved reports, record of changes)
    saved/     <name>.spyhop-template.zip   your templates
    backups/   the current template as it was before each other template was used
  spyhop-local.json   this computer's own settings (never in a template)
  charts/    *.mbtiles          overlays/   imported GeoJSON/GPX/KML
  routes/    saved routes, one GPX file each
  waypoints/ waypoints.csv (Tools → Waypoints), kept across surveys
  feeds/     the last copy of each map feed
  logs/      diagnostic logs
  data/                                   (the survey data folder)
    <survey name>/                one folder per survey
      <survey>_sightings.csv  _effort.csv  _track.csv  _metadata.csv  _nmea.csv
      <survey>_other_events.csv   one file for each of the template's tables (_drones.csv…)
      <survey>_audio.csv          the voice recordings (Audio), when there are any
      audio/       the recordings' audio files (and continuous/, the whole-survey backup)
      <survey>_images.csv         the images (Images), when there are any
      images/      the images, their details (.json), thumbs/ and deleted/
      <survey>_<name>_gps.gpx     the track of each "other" input
      <survey>_template.zip       the template the survey was started with
      nmea_logs/   raw NMEA logs
```

The survey data folder is always `data/` inside Spyhop's folder, so every computer keeps its surveys in the same place; **Open Data Folder** in **Survey → Saved** opens it. To move surveys between computers, use survey packages.

The data folder holds the surveys and nothing else: to wipe the surveys off a computer (after exporting or backing them up), delete the folders inside it. Waypoints, templates, routes and overlays are kept elsewhere in Spyhop's folder. Raw NMEA logs go in a survey's own folder, and only while a survey is open. Exports aren't kept in Spyhop's folders at all: each goes where you save it (see [Export](#export)).

### Survey files

- `<survey>_metadata.csv` holds the survey details, plus rows Spyhop writes itself: the Spyhop version, the template the survey was started with, and the clock difference at the start.
- The track CSV's **Effort** column is `Start` from the start, then the Effort value in force, and `End` on the final point. A script can tell the start and end of the track apart from off-effort periods.
- If you edit a survey's files by hand (or in a spreadsheet), Spyhop checks them when it opens the survey: a file whose columns don't match is set aside (renamed, nothing deleted) and a row with more values than columns (a stray comma) loses the extra values, with a copy of the file kept. A message says what happened in each case.
- The working CSVs have a **RowID** column. Spyhop uses it to tell rows apart (for undo/redo and for keeping open windows in step). Leave it alone if you edit a file by hand. Exports leave it out.
- When a new version adds or removes columns, survey files are updated automatically: data is carried over by column name and a copy of the original is kept as `*.csv.bak-<time>`. Nothing is overwritten.
- If a CSV is open in Excel on Windows, saving can fail. Spyhop warns you, keeps the edit in memory and saves it with your next change. It's safer to open exported copies than the live files.

### Survey packages

**Save Survey Package…** (Survey → Current) saves the open survey as one file, `<survey>.spyhop-survey.zip`, where you choose, to move it to another computer, archive it or send it for checking. It holds the survey's files as Spyhop keeps them (so it can be edited again), the copy of its template, optionally its raw NMEA logs, and a description with a checksum of every file. Exports aren't included; for analysis use **Export Data**.

**Open Survey Package…** (Survey → Saved) adds the survey to this data folder and opens it. Nothing is overwritten: if a survey of that name is already here, it asks for another name. A damaged or incomplete package, or one from a newer Spyhop, is refused with the reason. An active survey stays active in the package; end it there if it's finished.

### Export

**Export Data…** (Survey → Current) asks which formats you want (it remembers your choice):

- **Separate CSV files:** sightings, effort, each of the template's tables (Events, Drones, Photos…), the Audio table, track, instrument readings, other inputs' tracks, survey details and checklists, one file each, as Spyhop records them (without RowID), in a `separate_csv/` folder of the zip. The track's Effort values are recalculated from the final Effort table.
- **Merged CSV file** (`<survey>_merged.csv`): sightings, effort, events and the track points in one table, in time order, one row per record. `Record` says which it is (Sighting, Effort, Event or Track; an event's table is in `EventTable`). Every row also has the Spyhop version, the survey details, and the effort and conditions in force at that time (Effort, Segment, Visibility, SeaState, Cloud, Weather, Glare, GlareStart, GlareEnd, GlareRef and the watch positions, Port, Recorder and Starboard by default; columns the template switches off are left out, and its own Effort and Sightings columns are in), so each sighting can be analyzed with its conditions without a join. `PlatformLat`/`PlatformLon` is the vessel's position (an event's is its row's); sightings keep SigLat/SigLon too.
- **Merged CSV file, resights combined** (`<survey>_merged_combined.csv`): the same, with each sighting and its resights as one Sighting record, combined by the rules in Template → Resights → Combining resights; `Resights` lists the SigNos combined into it.
- **GPX file:** the track, sightings and events, for GPS units and mapping apps.
- **GeoJSON file:** the track split by effort, and points with all their columns, for QGIS or ArcGIS.
- **Summary report:** the same page as Tools → Summary, as HTML, PDF or both.
- each saved **report**, as CSV, in a `reports/` folder of the zip.
- **NARWC Sightings and Effort Database file**, for a survey recorded with the NARWC export switched on: the file and its report, in a `narwc_export/` folder of the zip.
- **Waypoints** (off to start with; they belong to no survey): Tools → Waypoints' waypoints, added to the separate CSV files, GPX and GeoJSON chosen, or on their own as a waypoints CSV.
- **Images (files)**, when the survey has images: the images and their details in an `images/` folder of the zip (not the thumbnails or deleted ones).
- **Voice recordings (audio)** and the **Whole-survey audio backup**, when the survey has them: the audio files (and the recordings' details) in an `audio/` folder of the zip, with their size shown. The separate CSVs include the Audio table (`<survey>_audio.csv`) and, when there are voice rows, each table's Voice column.

One format is saved as that file; several come as **one zip**, with the merged CSVs, events CSV, GPX, GeoJSON and summary at its top level. Spyhop asks where to save it (the computer's own **Save** dialog; it remembers the folder). The same goes for survey packages, the Summary and reports. On another device (shared viewing), or if the Save dialog can't be shown, the browser downloads it. **No copy is kept**: everything can be exported again at any time from the survey's data, so if you click Cancel, nothing is saved; export again to save it. (Versions before 0.117 also kept a copy in the survey's `exports` folder; those old folders are left as they are, and you can delete them.)

### Collecting data for NARWC

Teams submitting to the North Atlantic Right Whale Consortium (NARWC) Sightings and Effort database can set Spyhop up with the public **NARWC template** (narwc, in the spyhop-templates repository on GitHub), which covers all three NARWC formats (POP, intermediate and line-transect). That repository's README is the guide: the formats, using and adapting the template, the practice survey, exporting and submitting. In short:

- **Use the template** from Template → Current. It brings the full NARWC lists, Effort entries with their leg codes, the NARWC rules and the export settings, and it switches on Template → Configuration → Export tools → NARWC, which shows **Template → NARWC** and offers the NARWC file in **Survey → Current → Export Data…** for surveys recorded with it. (The switch is part of the template, locked during a survey.)
- **Adapt it if you need to.** Spyhop doesn't check the template itself (nothing when you save Template → Tables or Dropdowns, or start a survey): the export deals with it. Tools → Error check (NARWC group) and the export's report list what the file would miss in the survey's data.
- **Run a practice survey before the season:** the simulator, a few Effort rows and sightings (one with a resight), then Tools → Error check and Survey → Current → **Export Data…** with **NARWC Sightings and Effort Database file** ticked. It tests the template from end to end, as you've adapted it.
- **During the survey,** Error check runs the template's NARWC rules (the data checks), and has a **NARWC** group with the checks of turning the data into the format (the aircraft altitude, headings, a sighting in the same second as a watch change, more than 15 behaviors, resights that differ) for a survey recorded with the NARWC export switched on.
- **Resights** become one record with their sighting, combined by the rules in **Template → Resights → Combining resights**. Behaviors with no NARWC code (your own) are left out of the file and listed in the report, without a warning.
- **What the template sets up:** the Log hidden and audio recording off (switch either on in Settings → General), and Rules that Error check applies: no more calves than the count, and a note when they're equal (only calves were seen); Number unknown with no count; sea state, visibility and cloud on watch; an unidentified species takes ID reliability Definite; calves with adults need Mother and calf, and Mother and calf needs calves; travelling animals should have a heading; and a note when a sighting on a survey line has no bearing or distance (line-transect needs them: its position, and so its angles and right-angle distance, are worked out from them). Transect, Area and Stratum are on in Effort, and may be left blank. The Effort list's codes are NARWC leg codes (0 off watch, 1 transit, 2 survey line, 3 cross-leg, 4 circling). Record any ID reliability for vessels, gear and debris: the export writes NARWC's code 9 for them.
- **The format** is chosen when you export: Template → NARWC → Format shows the one the survey's data suggest, and why: **POP** when no Effort entry is on a survey line (an entry with leg code 2, such as TRANSECT); **line-transect** when every sighting on a survey line has its bearing and distance; otherwise **intermediate**. Choose another if your team has agreed one with the data manager. The report says which format was used and why.
- **Export** with Survey → Current → **Export Data…**, ticking **NARWC Sightings and Effort Database file** (offered when the survey was recorded with a template that had the NARWC export switched on; it uses the current Template → NARWC settings): the zip holds the NARWC CSV file and a report. For an aircraft, set the altitude unit in Template → Configuration and the default observer altitude (or the GPS altitude) in Settings → General, and whether all species were watched for in Template → Configuration. Fill in the Consortium's cover sheet yourselves: the report lists what it asks for that the survey knows, with your summary of the day from **Survey → Current → Survey notes** (write it there before exporting); add the codes the database has given your team and send it with the CSV file. The database currently accepts shipboard POP files: ask its data manager before sending another format.

## Quitting, updates and diagnostics

- **One Spyhop at a time:** only one Spyhop runs on a computer, so every survey is recorded in one place. Opening the icon again just opens a window onto the one that's running.
- **Quitting:** close the Terminal (or console) window that opened with Spyhop, or press Ctrl+C in it. Your data are saved as you go, so quitting never loses anything. Closing only Spyhop's own window leaves it running, still recording the track; open the icon again to get the window back.
- **Updates** (Settings → About → Updates): **Check for updates** looks for a newer version (Spyhop doesn't check by itself). It always asks before installing, keeps a backup of the old version, and restarts.
- **Reinstall a clean copy…** replaces the program with the latest version and restarts, keeping your surveys and (unless you tick reset) your settings. **Uninstall Spyhop…** removes the program and its shortcuts; your settings and survey data are deleted only if you tick them. Neither works during a survey.
- **Diagnostic logs:** Spyhop keeps a log in `logs/` in its folder. It records the version and system at start-up, each action and whether it worked (never the data itself), errors, slow moments and a performance snapshot every 5 minutes. **Settings → About → Save diagnostics…** zips the logs, settings, a listing of Spyhop's folders and system details into one file to send with a bug report. It has no survey data and no team or observer names.
- **If Spyhop feels slow:** the Terminal window prints a line starting `spyhop.slow` whenever something takes too long. Copy those lines when reporting slowness.
