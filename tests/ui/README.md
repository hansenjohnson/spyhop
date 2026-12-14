# Browser walkthroughs

Playwright scripts that drive Spyhop in a real browser, one per area of Spyhop (0.99; before, one per version):

| Script | What it covers |
|---|---|
| `ui_layout.js` | panes, adding rows from anywhere, Show, help behind ?, notifications, pane shortcuts |
| `ui_survey.js` | starting, ending, closing, opening and deleting surveys; packages; the data folder |
| `ui_grid.js` | typing in the tables: drop-downs, numbers, checklists, undo, insert, NA, Columns…, links |
| `ui_dropdowns.js` | Template → Dropdowns: coded lists, groups, hidden entries, locks, Other |
| `ui_tables.js` | Template → Tables: built-in and custom tables, events, links, Hidden, map columns |
| `ui_templates.js` | templates: saving, comparing, using, official and web templates, the Template tab |
| `ui_map.js` | the map: smooth vessel, AIS, navigation, routes, track glitches and Fix |
| `ui_exports.js` | Export Data and the NARWC export |
| `ui_sharing.js` | a trusted tablet entering data; backups to a drive and pulled by another device |
| `ui_voice.js` | recording with the microphone; touch drop-downs and phone editing |
| `ui_images.js` | Images: photos of a row, the Images table, its panel and lightbox, the map layer; the upload queue offline; a device with Events access |
| `ui_matching.js` | The Matching preset: the Whale catalog list's columns and entries (typed, and in its CSV file), a whale matched to a sighting with its details copied, the Field ID followed |
| `ui_settings.js` | inputs, reminders and battery, internet use, altitude |

They're slower than the pytest suite (about 20 minutes in all) and aren't run on GitHub: run the ones for the
part of Spyhop you changed, and all of them before a release.

## Setting up (once)

```
cd tests/ui
npm install
npx playwright install chromium
```

## Running

```
bash tests/ui/run_all.sh                       # all of them
bash tests/ui/run_all.sh ui_grid ui_map        # some of them
PART=3 bash tests/ui/run_all.sh ui_grid        # one part (its number, or words from its name)
```

A script is a list of **parts** (`lib.js` runs them). Each part starts a fresh Spyhop with `restart.sh`: port 8765,
data in `/tmp/wsrdata`, the GPS simulator on and a survey called "Survey" started, unless the part's `server` words
say otherwise (`NOSURVEY=1`, `SIMFLAG=` for no simulator…). A part prints `ok` or `FAIL` per step; the script ends
with `all passed` or the number that failed. Screenshots of failures go to `/tmp`. Parts that fetch from "the web"
(`fixtures: true`) get `fixtures_server.py` (port 8799, files in `fixtures/`).

## What belongs in a walkthrough

Check what someone does and sees: typing, picking, saving, what the map and tables show afterwards. Don't check
that something old is gone, the wording of a label or the default of a setting: those change on purpose, and a
check that only fails when they do costs upkeep and finds nothing. Calculations and file contents belong in the
pytest suite, which is faster and more exact.

## Writing one

Add a step to the part it belongs with, or a new part to the area's script: `{ name, server, fn: async ({ b, T }) => { … } }`,
where the part makes its own browser context(s) from `b` and its `step()` counts failures in `T.fails` (copy a
part's first lines). The app is reached through `window.wsr` and the same `/api/...` routes the window uses; checks
throw with what was found. A new feature can get a part of its own while it settles; fold it into the area's
existing parts once it does. When a change makes a check wrong, update the check with the change (it says what the
app should do now).

Steps in a part run in order and share its state: a step that sets something up (opens a tab, starts a survey)
is needed by the ones after it.

Don't `await` a `page.evaluate` of something that opens a dialog and waits for an answer (`wsr.exportData()`,
`wsr.nav.alongRoute(...)`): wrap it in braces so it returns at once, then click the dialog's button.
