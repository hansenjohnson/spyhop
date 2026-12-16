#!/bin/bash
# Start (or restart) Spyhop for the walkthroughs: http://127.0.0.1:8765, data in $SPYHOP_UI_DATA (/tmp/wsrdata).
#   bash tests/ui/restart.sh fresh     empty data folder, then a survey "Survey" started (unless NOSURVEY=1)
#   bash tests/ui/restart.sh           same data, no new survey
# Environment: SIMFLAG (default --sim; empty for no GPS), NOSURVEY=1, and anything Spyhop reads
# (SPYHOP_AIS_URL, …). The microphone is a fake (fake_mic.py: 2 s of a tone, then 6 s of quiet, looped), and a battery reading is
# read from /tmp/spyhop_bat.json if a script writes one.
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
DATA="${SPYHOP_UI_DATA:-/tmp/wsrdata}"
PORT="${SPYHOP_UI_PORT:-8765}"
SIMFLAG="${SIMFLAG---sim}"
pkill -f "spyhop --data-dir $DATA" 2>/dev/null; sleep 1
if [ "$1" = fresh ]; then rm -rf "$DATA" /tmp/spyhop_bat.json; fi
export SPYHOP_FAKE_BATTERY="${SPYHOP_FAKE_BATTERY:-/tmp/spyhop_bat.json}"
[ -f /tmp/spyhop_fake_mic.wav ] || python3 "$HERE/fake_mic.py" /tmp/spyhop_fake_mic.wav
export SPYHOP_FAKE_MIC="${SPYHOP_FAKE_MIC:-/tmp/spyhop_fake_mic.wav}"
cd "$REPO" && (nohup python3 -m spyhop --data-dir "$DATA" --port "$PORT" --no-browser $SIMFLAG > /tmp/spyhop_ui_server.log 2>&1 &)
for i in $(seq 1 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 0.5; done
# 0.118: no checklists (Spyhop's defaults would show at Start New Survey… and End Survey), unless CHECKLISTS=1
if [ "$1" = fresh ] && [ -z "$CHECKLISTS" ]; then
  curl -s -o /dev/null -X POST -H "X-Spyhop: 1" "http://127.0.0.1:$PORT/api/config/checklists" -d '{"checklists": []}'
fi
if [ "$1" = fresh ] && [ -z "$NOSURVEY" ]; then
  sleep 2       # a GPS fix first, for the Start row's position
  for i in $(seq 1 10); do      # 0.99: tried again until it's started (a slow start made some walkthroughs flaky)
    curl -s -X POST -H "X-Spyhop: 1" "http://127.0.0.1:$PORT/api/survey/start" -d '{"name": "Survey", "meta": {"platform_name": "Test vessel",
      "platform_type": "Shipboard", "organization": "Test org", "chief_scientist": "A. Person",
      "chief_scientist_email": "a.person@example.org"}}' | grep -q '"ok": *true' && break
    sleep 1
  done
fi
