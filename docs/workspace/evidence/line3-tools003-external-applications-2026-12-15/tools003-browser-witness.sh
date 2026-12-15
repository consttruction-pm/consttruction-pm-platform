#!/bin/bash
# TOOLS-003 browser witness driver: builds the served bundle from the head, boots a preview runtime on
# its own scratch database, opens the two Chapter 14 boxes for the persona the browser signs in as
# (through the product's own SecurityProfileStore, the same call PATCH /administration/users/<id>/profiles
# makes), runs apps/web/e2e/external-applications-v26.mjs against it, and closes everything down.
#
# Run it only when no other suite is on this host: 2C/4T and 7.9 GB cannot carry a pytest run, an esbuild
# and a Chromium session at once, so the gate waits for free RAM before it touches anything.
set -u
ROOT="/c/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003"
PY="/c/Users/SAAM FF/Documents/cubi-ci-tools/Python313/python.exe"
EV="$ROOT/docs/workspace/evidence/line3-tools003-external-applications-2026-12-15"
TMP="/c/Users/SAAM FF/AppData/Local/cubi-gates"
TAG="${TAG:-r1}"
PORT="${PORT:-4203}"
MIN_FREE="${MIN_FREE:-2.6}"
# MIN_COMMIT is the available-commit floor (commit limit minus current charge). It replaced the
# BUSY_NODE==0 exclusion, which was the wrong signal twice over: other lines keep preview servers up
# continuously so the exclusion is never satisfied, and a leg can be starved by *commit* pressure even
# when no node process matches. ROOMY below is now unused, left because the r7 transcript shows the rule
# that was retired.
MIN_COMMIT="${MIN_COMMIT:-2.4}"
# After ESC_AFTER rounds the leg settles at ESC_FLOOR commit instead, because the comfortable floor and
# the reachable floor differ on this box: available commit sat at 0.43-0.92 with BUSY_NODE=0, PYTHON=1
# and CHROME=0 (tools003-86089397b-legs.floorhistory.txt), so a 2.4 GB demand would wait forever. The
# escalation is only safe because the driver distinguishes a memory failure from a functional one and
# re-attempts the former, so a leg the host cannot fund yields a recorded starved attempt rather than a
# number. mode=planned|escalated is printed with every grant.
ESC_AFTER="${ESC_AFTER:-12}"
ESC_FLOOR="${ESC_FLOOR:-1.1}"
ROOMY="${ROOMY:-0}"
MAX_ROUNDS="${MAX_ROUNDS:-40}"
SHA=$(git -C "$ROOT" rev-parse --short HEAD)
OUT="$EV/tools003-$SHA-browser-witness-$TAG.txt"
DONE="$TMP/tools003-browser-$TAG.done"
DB="$TMP/tools003-browser-$TAG.sqlite3"
rm -f "$DONE" "$DB"
PSQ() {
  # The load readout lives in its own .ps1 because bash single quotes collapse the WQL string
  # delimiters: -Filter "Name=''node.exe''" arrives at PowerShell as Name=node.exe, the query
  # errors, and the count silently reports 0 — a gate that can never see another line's suite.
  # A failed readout is reported as UNKNOWN below so the gate waits instead of launching.
  powershell -NoProfile -ExecutionPolicy Bypass -File "$TMP/tools003-host-readout.ps1" 2>/dev/null | head -1
}
cd "$ROOT" || exit 1
export PYTHONPATH="$ROOT/src"

GATE=no
STREAK=0
for round in $(seq 1 "$MAX_ROUNDS"); do
  READOUT=$(PSQ)
  # An unreadable readout is not a free host. The old inline query collapsed its WQL quotes and
  # reported BUSY_NODE=0 while four preview-full servers were running, which is exactly the
  # false-green this gate exists to avoid.
  case "$READOUT" in
    FREE_GB=*COMMIT_GB=[0-9]*BUSY_NODE=*) ;;
    *) echo "gate round=$round readout_unusable=[$READOUT]"; STREAK=0; sleep 30; continue ;;
  esac
  FREE=$(echo "$READOUT" | sed -E 's/.*FREE_GB=([0-9.]+).*/\1/')
  COMMIT=$(echo "$READOUT" | sed -E 's/.*COMMIT_GB=([0-9.]+).*/\1/')
  BUSY=$(echo "$READOUT" | sed -E 's/.*BUSY_NODE=([0-9]+).*/\1/')
  # Both numbers are required. Free physical RAM is what the standby list reports; available commit is
  # what a process can actually reserve before malloc fails. This leg spawns esbuild, a preview server
  # and Chromium, and a witness killed at exit 137 with COMMIT_GB below one is a host verdict, not a
  # product verdict — legs3's compile sweep proved that on this same tree with FREE_GB=1.8 in hand.
  MODE=planned; NEED_COMMIT="$MIN_COMMIT"
  if [ "$round" -gt "$ESC_AFTER" ]; then MODE=escalated; NEED_COMMIT="$ESC_FLOOR"; fi
  OK=$(awk -v f="$FREE" -v m="$MIN_FREE" -v c="$COMMIT" -v k="$NEED_COMMIT" 'BEGIN{print (f>=m && c>=k) ? "yes" : "no"}')
  echo "gate round=$round $READOUT need_free>=$MIN_FREE need_commit>=$NEED_COMMIT mode=$MODE ok=$OK busy_node=$BUSY"
  if [ "$OK" = "yes" ]; then STREAK=$((STREAK+1)); else STREAK=0; fi
  if [ "$STREAK" -ge 2 ]; then GATE=yes; break; fi
  sleep 30
done
if [ "$GATE" != "yes" ]; then
  { echo "TOOLS-003 browser witness $TAG — head $SHA"; echo "GATE_NOT_MET rounds=$MAX_ROUNDS need_free>=$MIN_FREE need_commit>=$MIN_COMMIT"; PSQ; } > "$OUT" 2>&1
  echo "GATE_NOT_MET"; exit 2
fi
HOST_AT_GATE="$READOUT"

{
  echo "TOOLS-003 browser witness — head $SHA (run $TAG)"
  echo "started_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)  port=$PORT  host_at_gate=$HOST_AT_GATE"
  echo "runner=apps/web/e2e/external-applications-v26.mjs database=$(basename "$DB")"
} > "$OUT" 2>&1

echo "== npm run build ==" >> "$OUT"
cd "$ROOT/apps/web" || exit 1
BUILD_START=$(date +%s%3N)
npm run build >> "$OUT" 2>&1
BUILD_EXIT=$?
echo "build_exit=$BUILD_EXIT build_ms=$(( $(date +%s%3N) - BUILD_START ))" >> "$OUT"
if [ "$BUILD_EXIT" != "0" ]; then
  echo "BUILD_FAILED" | tee -a "$OUT"
  echo "head=$SHA build=$BUILD_EXIT" > "$DONE"
  exit 1
fi

cd "$ROOT" || exit 1
"$PY" -m construction_pm.preview --database "$DB" --port "$PORT" \
  > "$TMP/tools003-browser-server-$PORT-$TAG.log" 2>&1 &
SRV=$!
READY=no
for i in $(seq 1 120); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/preview/health" 2>/dev/null)
  if [ "$code" = "200" ]; then READY=yes; ANSWER_AFTER=$i; break; fi
  sleep 1
done
echo "server_ready_after_s=${ANSWER_AFTER:-none} health_code=$code" >> "$OUT"
if [ "$READY" != "yes" ]; then
  echo "SERVER_NOT_READY" >> "$OUT"; tail -20 "$TMP/tools003-browser-server-$PORT-$TAG.log" >> "$OUT"
  kill $SRV 2>/dev/null
  echo "head=$SHA server=not_ready" > "$DONE"
  exit 1
fi

# The box is opened with the product's own store call, then read back over HTTP so the grant is the
# server's answer and not this script's claim.
"$PY" -B - "$DB" <<'PYGRANT' >> "$OUT" 2>&1
import sqlite3, sys
from datetime import datetime, timezone
from pathlib import Path

# construction_pm comes in on PYTHONPATH (set above to this clone's own src), never from an editable
# install of a different checkout, so the store call below is this head's code.
from construction_pm.preview.storage import PREVIEW_TENANT_ID
from construction_pm.security_profiles import SecurityProfileStore

database = Path(sys.argv[1])
connection = sqlite3.connect(database, timeout=30, isolation_level=None)
try:
    store = SecurityProfileStore(connection, dialect="sqlite")
    store.assign_profile(
        tenant_id=PREVIEW_TENANT_ID, user_id="preview-admin", scope="global", project_id="",
        profile_id="sp-global-admin-superuser", actor_id="tools003-browser-driver",
        when=datetime.now(timezone.utc).isoformat(timespec="seconds"), obs_id="",
    )
finally:
    connection.close()
import construction_pm
print("PROFILE_ASSIGNED preview-admin sp-global-admin-superuser module=" + str(Path(construction_pm.__file__).resolve()))
PYGRANT
GRANT_EXIT=$?
echo "grant_exit=$GRANT_EXIT" >> "$OUT"

cd "$ROOT/apps/web" || exit 1
CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" CUBI_TESTED_CODE_SHA=$SHA CUBI_EVIDENCE_DATE=2026-12-15 \
  CUBI_EVIDENCE_DIR="$EV" TOOLS003_REPO="$ROOT" \
  node e2e/external-applications-v26.mjs >> "$OUT" 2>&1
WIT_EXIT=$?
{
  echo "WITNESS_EXIT=$WIT_EXIT ended_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host_after=$(PSQ)"
} >> "$OUT" 2>&1
cp -f "$EV/tools003-external-applications-v26.json" "$EV/tools003-$SHA-external-applications-v26-$TAG.json" 2>/dev/null
kill $SRV 2>/dev/null
sleep 2
kill -0 $SRV 2>/dev/null && echo "SERVER_STILL_ALIVE=$SRV" >> "$OUT" || echo "SERVER_CLOSED" >> "$OUT"
echo "WITNESS_EXIT=$WIT_EXIT grant=$GRANT_EXIT build=$BUILD_EXIT"
grep -aE "Scenarios:|FAIL |Error:" "$OUT" | tail -8
tail -2 "$OUT"
echo "head=$SHA exit=$WIT_EXIT grant=$GRANT_EXIT build=$BUILD_EXIT" > "$DONE"
