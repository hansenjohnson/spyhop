# Browser walkthroughs

Playwright scripts that drive Spyhop in a real browser. `ui0NN.js` covers what version 0.NN added (from 0.33 on;
some versions have none); `ui_<area>.js` covers a part of Spyhop as it is now (surveys, the tables, templates,
routes, trackline breaks, the version shown). They are slower than the pytest suite and aren't run on GitHub; run
them before a release, or the ones for the part of Spyhop you changed.

## Setting up (once)

```
cd tests/ui
npm install
npx playwright install chromium
```

## Running

```
bash tests/ui/run_all.sh                 # all of them (about an hour)
bash tests/ui/run_all.sh ui075 ui081     # some of them
```

Each script is run against a fresh Spyhop started by `restart.sh`: port 8765, data in `/tmp/wsrdata`, the GPS
simulator on and a survey called "Survey" started, unless the script's `// Server:` line asks otherwise
(`NOSURVEY=1`, `SIMFLAG=` for no simulator…; `run_all.sh` reads that line). To run one by hand:

```
bash tests/ui/restart.sh fresh           (with the variables its Server: line names)
node tests/ui/ui081.js
```

A script prints `ok` or `FAIL` per step and ends with `all passed` or the number that failed; screenshots of
failures go to `/tmp`. Scripts that fetch from "the web" use `fixtures_server.py` (port 8799, files in
`fixtures/`), which `run_all.sh` starts for them.

## Writing one

Copy a recent script (ui081.js is a good start): one `step()` per thing checked, the app reached through
`window.wsr` and the same `/api/...` routes the window uses, and checks that throw with what was found. Name it after
the version (`ui084.js` for 0.84), and put the server it needs on its `// Server:` line. When a change makes an
older script's check wrong, update the script with the change (it says what the app should do now).

Don't `await` a `page.evaluate` of something that opens a dialog and waits for an answer (`wsr.exportData()`,
`wsr.nav.alongRoute(...)`): wrap it in braces so it returns at once, then click the dialog's button.
