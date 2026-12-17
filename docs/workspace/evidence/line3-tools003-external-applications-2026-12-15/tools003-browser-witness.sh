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
# r8 is why this floor is higher than the first commit-aware value: the gate granted at COMMIT_GB=2.15,
# then this leg's own esbuild (87,839 ms) plus the preview server spent what was left while a sibling
# line's Chrome arrived in the same minute. The grant interpreter died with "MemoryError: Out of memory
# interning an attribute name" inside enum.py before it could import construction_pm, and Chromium
# refused to load chrome.dll with 0x5AA "Insufficient system resources". A leg needs the headroom to
# survive its own build, so it waits for STREAK_NEED quiet rounds at a larger floor rather than taking
# the first spike; host_pre_witness records the true number at launch.
MIN_COMMIT="${MIN_COMMIT:-3.0}"
STREAK_NEED="${STREAK_NEED:-3}"
# After ESC_AFTER rounds the leg settles at ESC_FLOOR commit instead, because the comfortable floor and
# the reachable floor differ on this box: available commit sat at 0.43-0.92 with BUSY_NODE=0, PYTHON=1
# and CHROME=0 (tools003-86089397b-legs.floorhistory.txt). r8's own transcript shows the good windows do
# open — 3.35 at round 9 and 2.15 sustained at rounds 15-16 — so the planned floor stays high and the
# escalation is a long-wait fallback, not a way to squeeze in. It is only safe because the driver
# distinguishes a memory failure from a functional one and re-attempts the former, so a leg the host
# cannot fund yields a recorded starved attempt rather than a number. mode=planned|escalated is printed
# with every grant.
ESC_AFTER="${ESC_AFTER:-30}"
ESC_FLOOR="${ESC_FLOOR:-2.2}"
ROOMY="${ROOMY:-0}"
MAX_ROUNDS="${MAX_ROUNDS:-40}"
# SHA_OVERRIDE exists because the retry wrapper labels its attempt with the head it launched on, while this
# leg used to re-resolve HEAD at its own start: a documentation commit landing between the two moved the label
# mid-flight, the wrapper then could not find the transcript to classify, and a gate refusal was reported as a
# product failure. See tools003-c3c7fee00-walk-block.txt. The override is a *file-name* only — the run's own
# identity, CUBI_TESTED_CODE_SHA, stays the live HEAD, so a label can never rewrite which tree was tested.
SHA=$(git -C "$ROOT" rev-parse --short HEAD)
LABEL="${SHA_OVERRIDE:-$SHA}"
# The transcript stamps the head it claims to have tested, so the reader has to know whether the built
# bundle came from that head or from that head plus whatever was in the working tree. Docs and gate
# scripts are excluded because they are not what esbuild and the preview server compile.
CODE_DIRS=$(git -C "$ROOT" status --porcelain -- src tests apps pyproject.toml 2>/dev/null)
CODE_DIRTY=no; [ -n "$CODE_DIRS" ] && CODE_DIRTY=yes
OUT="$EV/tools003-$LABEL-browser-witness-$TAG.txt"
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
  # Three consecutive rounds, not two: this leg holds the headroom across an 88-second esbuild before
  # Chromium starts, and r8 proved that a single spiked reading is not a grant.
  if [ "$STREAK" -ge "$STREAK_NEED" ]; then GATE=yes; break; fi
  sleep 30
done
if [ "$GATE" != "yes" ]; then
  { echo "TOOLS-003 browser witness $TAG — head $SHA"; echo "GATE_NOT_MET rounds=$MAX_ROUNDS need_free>=$MIN_FREE need_commit>=$MIN_COMMIT"; PSQ; } > "$OUT" 2>&1
  echo "GATE_NOT_MET"; exit 2
fi
HOST_AT_GATE="$READOUT"

{
  echo "TOOLS-003 browser witness — head $SHA (run $TAG)"
  echo "worktree_code_dirty=$CODE_DIRTY ${CODE_DIRS:+dirty_paths=$(echo "$CODE_DIRS" | tr '\n' ' ')}"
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
# r8's grant died on MemoryError, so the reading taken at the gate is not the reading this step ran
# under: the build above already spent some of it. Both ends are recorded to make the difference visible.
echo "host_pre_grant=$(PSQ)" >> "$OUT"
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
# A namespace package has __file__ == None, so the provenance line probes a submodule whose file the
# interpreter must have loaded from this checkout's src (PYTHONPATH above). r9 lost its grant_exit to
# exactly this: Path(None) raised TypeError after the assignment had already committed.
from construction_pm import external_application_api as _api
print("PROFILE_ASSIGNED preview-admin sp-global-admin-superuser module=" + str(Path(_api.__file__).resolve()))
PYGRANT
GRANT_EXIT=$?
echo "grant_exit=$GRANT_EXIT" >> "$OUT"

cd "$ROOT/apps/web" || exit 1
echo "host_pre_witness=$(PSQ)" >> "$OUT"
CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" CUBI_TESTED_CODE_SHA=$SHA CUBI_EVIDENCE_DATE=2026-12-15 \
  CUBI_EVIDENCE_DIR="$EV" TOOLS003_REPO="$ROOT" \
  node e2e/external-applications-v26.mjs >> "$OUT" 2>&1
WIT_EXIT=$?
{
  echo "WITNESS_EXIT=$WIT_EXIT ended_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host_after=$(PSQ)"
} >> "$OUT" 2>&1
cp -f "$EV/tools003-external-applications-v26.json" "$EV/tools003-$LABEL-external-applications-v26-$TAG.json" 2>/dev/null
kill $SRV 2>/dev/null
sleep 2
kill -0 $SRV 2>/dev/null && echo "SERVER_STILL_ALIVE=$SRV" >> "$OUT" || echo "SERVER_CLOSED" >> "$OUT"
# The driver's own exit is the witness's. legs4's r8 chain printed legs_summary browser=0 while this
# transcript said WITNESS_EXIT=1, because the file used to end on an echo; a wrapper may not report green
# for a leg whose browser never started.
STARVED=no
if [ "$WIT_EXIT" != "0" ]; then
  grep -aqE "MemoryError|cannot allocate memory|No space left on device|out of memory|CHROME_EXITED|Insufficient system resources" "$OUT" && STARVED=yes
fi
echo "witness_starved=$STARVED WITNESS_EXIT=$WIT_EXIT grant=$GRANT_EXIT build=$BUILD_EXIT" >> "$OUT"
echo "WITNESS_EXIT=$WIT_EXIT grant=$GRANT_EXIT build=$BUILD_EXIT starved=$STARVED"
grep -aE "Scenarios:|FAIL |Error:" "$OUT" | tail -8
tail -2 "$OUT"
echo "head=$SHA exit=$WIT_EXIT grant=$GRANT_EXIT build=$BUILD_EXIT starved=$STARVED" > "$DONE"
exit "$WIT_EXIT"
