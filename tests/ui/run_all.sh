#!/bin/bash
# Run the walkthroughs and print a line per script plus its failures.
#   bash tests/ui/run_all.sh                    all of them (ui_*.js)
#   bash tests/ui/run_all.sh ui_grid ui_map     only these
#   PART=3 bash tests/ui/run_all.sh ui_grid     one part of a script (its number, or words from its name)
# 0.99: each area script is a list of parts, and lib.js starts a fresh Spyhop for each part (its "server" words
# are set for restart.sh: NOSURVEY=1, SIMFLAG=, …). A script whose "// Server:" line isn't "parts" is started here.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"
[ -d node_modules/playwright ] || { echo "First: cd tests/ui && npm install && npx playwright install chromium"; exit 2; }
names=("$@"); [ ${#names[@]} -eq 0 ] && names=($(ls ui_*.js | sed 's/\.js$//' | sort -V))
fixtures() { pgrep -f "fixtures_server.py" >/dev/null || (nohup python3 "$HERE/fixtures_server.py" > /tmp/spyhop_ui_fixtures.log 2>&1 &); sleep 0.5; }
pass=0; fail=0; failed=()
for t in "${names[@]}"; do
  line=$(grep -m1 "Server:" "$t.js" | sed 's/.*Server: *//')
  envs=$(echo "$line" | sed 's/bash .*//' | tr ' ' '\n' | grep '=' )
  grep -q "8799" "$t.js" && fixtures
  echo "$line" | grep -q "^parts" || ( for e in $envs; do export "$e"; done; bash "$HERE/restart.sh" fresh )
  start=$(date +%s)
  out=$(timeout "${UI_TIMEOUT:-1500}" node "$t.js" 2>&1)
  secs=$(( $(date +%s) - start ))
  if echo "$out" | grep -qE "^FAIL|PAGEERR|^ERRORS|failed$|Error:|TimeoutError" || ! echo "$out" | grep -q "^ok"; then
    fail=$((fail + 1)); failed+=("$t"); echo "== $t FAILED (${secs}s)"; echo "$out" | grep -E "^-- |FAIL|ERR|Error|failed" | grep -B1 -E "FAIL|ERR|Error|failed" | head -16
  else
    pass=$((pass + 1)); echo "== $t ok (${secs}s)"
  fi
done
echo "passed $pass, failed $fail${failed:+: ${failed[*]}}"
[ $fail -eq 0 ]
