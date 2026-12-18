#!/usr/bin/env bash
# Witness run 09 — the same 8 scenarios on the merge-5 tree (0529ba6fc and the evidence commits on top of it).
#
# Run 08 cannot carry, and the reason is a measurement rather than a guess: main's CB-37 (eb71f9b38, PR #2484)
# rewrote dialog-open paths under apps/web/src between the two heads, and this unit's renumbering moved two
# comments in workspace-administration.ts. The merge-5 build leg below hashes the result; the driver refuses to
# start the browser unless the bytes on disk equal the digest that leg recorded, exactly as run 08's did against
# the merge-4 leg. Runs 01-08 stay archived, including run 08's two red attempts.
#
# Ports: 4298 (run 08 attempt A) and 4302 are still held by previews this host refuses to kill without /F, which
# is off limits, so run 09 takes 4299 and proves ownership of its database through the health endpoint.
#
# Attempt A (archived as gates/tools005-run09-serving-attemptA-red.txt) went red in scenario 2 on the Reload click,
# and gates/tools005-run09-attemptA-rootcause.md measures why: the save re-renders the shell, the window re-reads
# 36 requests over 19 paths, and Page.click only settles for 2.5 s. The driver now waits for that re-read before it
# clicks. Attempt A was also launched with a repo-relative RUNMARK while this script has already cd'd into $BUNDLE,
# so its .done write failed with "No such file or directory" at the last line; attempt B passes an absolute RUNMARK.
# Attempt B runs on 4303, not 4299: 4299 is held by the preview attempt A left behind (pid 16720, graceful stop
# refused), and taking a new port keeps attempt B's health check honest about which database it is witnessing.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
DBDIR="$LOCALAPPDATA/Temp/cubi-tools005-witness"
STAMP=$(date +%Y%m%d-%H%M%S)
TAG="${TAG:-}"
DB="$DBDIR/tools005-run9${TAG}-$STAMP.sqlite3"
LOG="$DBDIR/preview-run9${TAG}.log"
PORT="${PORT:-4299}"
HEAD=$(git -C "$ROOT" rev-parse HEAD)

mkdir -p "$DBDIR"
cd "$ROOT" || exit 70

echo "head=$HEAD"
[ -f "$ROOT/apps/web/dist/web/src/main.bundle.js" ] || { echo "NO_BUILT_BUNDLE"; exit 66; }
DISK=$(sha256sum "apps/web/dist/web/src/main.bundle.js" | cut -d' ' -f1)
DISKSIZE=$(stat -c %s "apps/web/dist/web/src/main.bundle.js")
echo "dist_bundle_bytes=$DISKSIZE dist_bundle_sha256=$DISK"

# The merge-5 build leg's own recorded digest, so the witnessed bundle is tied to the gate transcript and not
# merely to whatever happens to sit in dist/.
BUILT=$(grep -oE '[0-9a-f]{64}\s+\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge5-client-legs.txt" 2>/dev/null | tail -1 | cut -c1-64)
echo "merge5_build_leg_sha256=${BUILT:-not_recorded}"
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
# Basename, not path: health answers JSON, which doubles every backslash (run 08 attempt B died on exactly that).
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

cd "$ROOT/apps/web" || exit 70
CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" CUBI_EVIDENCE_DATE=2026-12-16 \
CUBI_TESTED_CODE_SHA="$HEAD" \
  node e2e/tools005-summary-periods-v26.mjs > "$BUNDLE/witness-run09-log.txt" 2>&1
echo "WITNESS_EXIT=$?"

REPORT="apps/web/e2e/artifacts/tools005-summary-periods-v26/witness-report.json"
if [ -f "$ROOT/$REPORT" ] && [ "$ROOT/$REPORT" -nt "$DB" ]; then
  cp "$ROOT/$REPORT" "$BUNDLE/witness-report-run09.json"
  echo "report_archived=yes"
else
  echo "report_archived=no (report is older than this run's database)"
fi

mkdir -p "$BUNDLE/run09"
cd "$BUNDLE" || exit 70
mv S*.png run09/ 2>/dev/null
cd run09 && md5sum *.png > ../run09-png-md5.txt && echo "run09_pngs=$(ls *.png | wc -l)" && cd ..
node -e '
const fs = require("fs");
const read = (f) => new Map(fs.readFileSync(f, "utf8").trim().split(/\r?\n/).map((l) => l.trim().split(/\s+/).reverse()));
const a = read("run08-png-md5.txt"), b = read("run09-png-md5.txt");
const same = [], diff = [];
for (const [name, digest] of b) {
  if (!a.has(name)) { diff.push(name + " (new)"); continue; }
  (a.get(name) === digest ? same : diff).push(name);
}
console.log(`png_run08=${a.size} png_run09=${b.size} identical=${same.length} differing=${diff.length}`);
if (diff.length) console.log("differing_names=" + diff.join(", "));
if (same.length) console.log("identical_names=" + same.join(", "));
' >> "$BUNDLE/run09-png-md5.txt" 2>&1
tail -4 "$BUNDLE/run09-png-md5.txt"

if [ -n "${WINPID:-}" ]; then
  taskkill //PID "$WINPID" > /dev/null 2>&1 && echo "preview_stopped=graceful (pid $WINPID)" \
    || echo "preview_stopped=refused (pid $WINPID left running, no /F escalation)"
fi
echo done > "${RUNMARK:-$GATES/tools005-run09-serving.txt.done}"
echo run9_done
