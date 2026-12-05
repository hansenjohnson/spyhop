#!/bin/bash
# Run the walkthroughs, each against a fresh Spyhop (restart.sh), and print a line per script plus its failures.
#   bash tests/ui/run_all.sh              all of them (ui*.js, in name order)
#   bash tests/ui/run_all.sh ui075 ui081  only these
# Each script's "// Server:" line says how its server is started: the VAR=value words before "bash" are set for
# restart.sh (NOSURVEY=1, SIMFLAG=, SPYHOP_AIS_URL=…). Scripts that need the fixture server get it on port 8799.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"
[ -d node_modules/playwright ] || { echo "First: cd tests/ui && npm install && npx playwright install chromium"; exit 2; }
names=("$@"); [ ${#names[@]} -eq 0 ] && names=($(ls ui*.js | sed 's/\.js$//' | sort -V))
fixtures() { pgrep -f "fixtures_server.py" >/dev/null || (nohup python3 "$HERE/fixtures_server.py" > /tmp/spyhop_ui_fixtures.log 2>&1 &); sleep 0.5; }
pass=0; fail=0; failed=()
for t in "${names[@]}"; do
  line=$(grep -m1 "Server:" "$t.js" | sed 's/.*Server: *//')
  envs=$(echo "$line" | sed 's/bash .*//' | tr ' ' '\n' | grep '=' )
  grep -q "8799" "$t.js" && fixtures
  ( for e in $envs; do export "$e"; done; bash "$HERE/restart.sh" fresh )
  start=$(date +%s)
  out=$(timeout "${UI_TIMEOUT:-420}" node "$t.js" 2>&1)
  secs=$(( $(date +%s) - start ))
  if echo "$out" | grep -qE "^FAIL|PAGEERR|^ERRORS|failed$|Error:|TimeoutError" || ! echo "$out" | grep -q "^ok"; then
    fail=$((fail + 1)); failed+=("$t"); echo "== $t FAILED (${secs}s)"; echo "$out" | grep -E "FAIL|ERR|Error|failed" | head -8
  else
    pass=$((pass + 1)); echo "== $t ok (${secs}s)"
  fi
done
echo "passed $pass, failed $fail${failed:+: ${failed[*]}}"
[ $fail -eq 0 ]
