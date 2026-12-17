#!/usr/bin/env bash
# Witness run 10 — the same 8 scenarios on the merge-8 tree (c11613fa8), which builds different bytes than run 09 served.
#
# Run 09 cannot carry, and the reason is measured rather than assumed: merge 8 took main's monitor-thresholds work,
# 11 paths under apps/ (2,003 added / 21 deleted lines per gates/tools005-merge8-client-legs.txt), and the rebuild leg
# hashed the result to 2d67edba… at 5,656,653 bytes against the adc18fe2… / 5,635,316 that run 09 served. The driver
# therefore refuses to start the browser unless the bytes on disk equal what that leg recorded, exactly as runs 08 and
# 09 tied themselves to their own build legs. Runs 01-09 stay archived, including run 08's two reds and run 09's
# attempt A with its root-cause note.
#
# Ports: 4298, 4299, 4301, 4302 and 4303 are still held by previews this host refuses to kill without /F, which is off
# limits, so run 10 takes 4304 and proves ownership of its database through the health endpoint.
#
# Run it with stdout captured, as the earlier runs were:
#   bash tools/tools005-run10.sh > gates/tools005-run10-serving.txt 2>&1
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
DBDIR="$LOCALAPPDATA/Temp/cubi-tools005-witness"
STAMP=$(date +%Y%m%d-%H%M%S)
TAG="${TAG:-}"
DB="$DBDIR/tools005-run10${TAG}-$STAMP.sqlite3"
LOG="$DBDIR/preview-run10${TAG}.log"
PORT="${PORT:-4304}"
HEAD=$(git -C "$ROOT" rev-parse HEAD)

mkdir -p "$DBDIR"
cd "$ROOT" || exit 70

echo "head=$HEAD"
[ -f "$ROOT/apps/web/dist/web/src/main.bundle.js" ] || { echo "NO_BUILT_BUNDLE"; exit 66; }
DISK=$(sha256sum "apps/web/dist/web/src/main.bundle.js" | cut -d' ' -f1)
DISKSIZE=$(stat -c %s "apps/web/dist/web/src/main.bundle.js")
echo "dist_bundle_bytes=$DISKSIZE dist_bundle_sha256=$DISK"

# The merge-8 build leg's own recorded digest, so the witnessed bundle is tied to the gate transcript and not merely
# to whatever happens to sit in dist/.
BUILT=$(grep -oE 'merge8_build_sha256=[0-9a-f]{64}' "$GATES/tools005-merge8-client-legs.txt" 2>/dev/null | head -1 | cut -d= -f2)
echo "merge8_build_leg_sha256=${BUILT:-not_recorded}"
if [ -z "${BUILT:-}" ]; then echo "NO_GATE_DIGEST refusing to witness an unbuilt tree"; exit 68; fi
if [ "$BUILT" != "$DISK" ]; then echo "BUNDLE_NOT_THE_GATE_BUILD gate=$BUILT disk=$DISK"; exit 67; fi

echo "starting preview on $PORT with $DB"
PYTHONPATH=src py -3 -m construction_pm.preview --web-root "apps/web" --host 127.0.0.1 \
  --port "$PORT" --database "$DB" > "$LOG" 2>&1 &
echo "bash_pid=$!"

BODY=""
for i in $(seq 1 60); do
  BODY=$(curl -s --max-time 3 "http://127.0.0.1:$PORT/preview/health" 2>/dev/null)
  if echo "$BODY" | grep -q '"database"'; then
    echo "health=$BODY"
    break
  fi
  sleep 2
done
echo "$BODY" | grep -q '"database"' || { echo "PREVIEW_NOT_READY"; exit 69; }
DBBASE=$(basename "$DB")
case "$BODY" in
  *"$DBBASE"*) echo "health_db_is_this_attempts_file=yes basename=$DBBASE" ;;
  *)
    echo "HEALTH_DB_IS_NOT_THIS_ATTEMPT refusing to witness another attempts preview"
    echo "  this_attempt_db=$DB"
    echo "  health_says=$(printf %s "$BODY" | tr , "
" | grep -m1 '"database"')"
    exit 64
    ;;
esac
WINPID=$(netstat -ano | grep "127.0.0.1:$PORT" | grep LISTENING | head -1 | awk '{print $NF}')
echo "preview_windows_pid=${WINPID:-unknown}"

SERVED=$(curl -s --max-time 60 "http://127.0.0.1:$PORT/dist/main.bundle.js" | sha256sum | cut -d' ' -f1)
SERVEDSIZE=$(curl -s --max-time 60 "http://127.0.0.1:$PORT/dist/main.bundle.js" | wc -c)
echo "served_bytes=$SERVEDSIZE served_sha256=$SERVED"
[ "$SERVED" = "$DISK" ] || { echo "SERVED_BUNDLE_MISMATCH"; exit 65; }
SHEET_DISK=$(sha256sum "apps/web/styles.css" | cut -d' ' -f1)
SHEET_SERVED=$(curl -s --max-time 30 "http://127.0.0.1:$PORT/styles.css" | sha256sum | cut -d' ' -f1)
echo "styles_disk_sha256=$SHEET_DISK styles_served_sha256=$SHEET_SERVED match=$([ "$SHEET_DISK" = "$SHEET_SERVED" ] && echo yes || echo no)"

# The inequality that makes this run necessary, stated as a measurement: if the served bytes were run 09's, the
# witness would already exist and this window would be wasted.
# Anchored so it cannot match styles_served_sha256=, which is the stylesheet digest; an unanchored tail -1 here once
# recorded a CSS digest as run 09's bundle digest in the same trap the preflight and the record both now refuse.
R9SERVED=$(grep -oE '(^|[^[:alnum:]_])served_sha256=[0-9a-f]{64}' "$GATES/tools005-run09-serving.txt" 2>/dev/null | tail -1 | grep -oE '[0-9a-f]{64}')
echo "run09_served_sha256=${R9SERVED:-not_recorded} differs_from_run10=$([ "${R9SERVED:-}" != "$SERVED" ] && echo yes || echo no)"
[ "${R9SERVED:-}" = "$SERVED" ] && { echo "RUN10_UNNECESSARY same bytes as run 09"; exit 66; }

cd "$ROOT/apps/web" || exit 70
CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" CUBI_EVIDENCE_DATE=2026-12-16 \
CUBI_TESTED_CODE_SHA="$HEAD" \
  node e2e/tools005-summary-periods-v26.mjs > "$BUNDLE/witness-run10-log.txt" 2>&1
echo "WITNESS_EXIT=$?"

REPORT="apps/web/e2e/artifacts/tools005-summary-periods-v26/witness-report.json"
if [ -f "$ROOT/$REPORT" ] && [ "$ROOT/$REPORT" -nt "$DB" ]; then
  cp "$ROOT/$REPORT" "$BUNDLE/witness-report-run10.json"
  echo "report_archived=yes"
else
  echo "report_archived=no (report is older than this run's database)"
fi

mkdir -p "$BUNDLE/run10"
cd "$BUNDLE" || exit 70
mv S*.png run10/ 2>/dev/null
cd run10 && md5sum *.png > ../run10-png-md5.txt && echo "run10_pngs=$(ls *.png | wc -l)" && cd ..
node "$BUNDLE/tools/tools005-run10-imagecmp.mjs" >> "$BUNDLE/run10-png-md5.txt" 2>&1
tail -4 "$BUNDLE/run10-png-md5.txt"

if [ -n "${WINPID:-}" ]; then
  taskkill //PID "$WINPID" > /dev/null 2>&1 && echo "preview_stopped=graceful (pid $WINPID)" \
    || echo "preview_stopped=refused (pid $WINPID left running, no /F escalation)"
fi
echo done > "${RUNMARK:-$GATES/tools005-run10-serving.txt.done}"
echo run10_done
