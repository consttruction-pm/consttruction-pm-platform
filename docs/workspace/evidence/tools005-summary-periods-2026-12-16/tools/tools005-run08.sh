#!/usr/bin/env bash
# Witness run 08 — the same 8 scenarios on the merge-4 tree (b8d1060cd and the commits on top of it). Run 07
# cannot carry: main's coaching PR changed no apps/web path, but this unit's own step-number comments did, and
# the merge-4 build leg measured the rebuilt bundle at 5,633,735 bytes with digest 370134c4… against
# b1322c8b… for the bundle run 07 witnessed. Same length, different bytes, so the browser has to be run
# again. As in run 07 the script proves which bytes the browser served and ran: it hashes dist/, hashes the
# bundle over HTTP, and refuses to start the browser leg unless both equal the digest the merge-4 build leg
# recorded. The preview runs on a fresh disposable SQLite file and its own port; runs 04-07 stay archived.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
DBDIR="$LOCALAPPDATA/Temp/cubi-tools005-witness"
STAMP=$(date +%Y%m%d-%H%M%S)
# Attempt A of this run is archived (gates/tools005-run08-serving-attemptA-red.txt): it went red in scenario 2 and
# left its preview listening on 4298, because the graceful taskkill this host allows is refused without /F and
# /F is off limits. A retry therefore moves port and database, and it has to prove it is talking to its own
# preview — the health endpoint answers with an absolute database path, so the driver refuses any preview whose
# file is not the one this attempt created. Override with PORT= / TAG= instead of editing the script per attempt.
TAG="${TAG:-}"
DB="$DBDIR/tools005-run8${TAG}-$STAMP.sqlite3"
LOG="$DBDIR/preview-run8${TAG}.log"
PORT="${PORT:-4298}"
HEAD=$(git -C "$ROOT" rev-parse HEAD)

mkdir -p "$DBDIR"
cd "$ROOT" || exit 70

echo "head=$HEAD"
[ -f "$ROOT/apps/web/dist/web/src/main.bundle.js" ] || { echo "NO_BUILT_BUNDLE"; exit 66; }
DISK=$(sha256sum "apps/web/dist/web/src/main.bundle.js" | cut -d' ' -f1)
DISKSIZE=$(stat -c %s "apps/web/dist/web/src/main.bundle.js")
echo "dist_bundle_bytes=$DISKSIZE dist_bundle_sha256=$DISK"

# The merge-4 build leg's own recorded digest, so the witnessed bundle is tied to the gate transcript and not
# merely to whatever happens to sit in dist/.
BUILT=$(grep -oE '[0-9a-f]{64}\s+\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge4-client-legs.txt" 2>/dev/null | tail -1 | cut -c1-64)
echo "merge4_build_leg_sha256=${BUILT:-not_recorded}"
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
# The comparison is on the file name, not the path: health answers with JSON, which doubles every backslash, and
# a literal path match would therefore fail on its own escaping — which is exactly what happened to attempt B
# (gates/tools005-run08-serving-attemptB-instrument-refusal.txt), where health named this attempts file and the
# glob still rejected it. The basename is unambiguous either way, and the stamp inside it is unique per attempt.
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
  node e2e/tools005-summary-periods-v26.mjs > "$BUNDLE/witness-run08-log.txt" 2>&1
echo "WITNESS_EXIT=$?"

REPORT="apps/web/e2e/artifacts/tools005-summary-periods-v26/witness-report.json"
if [ -f "$ROOT/$REPORT" ] && [ "$ROOT/$REPORT" -nt "$DB" ]; then
  cp "$ROOT/$REPORT" "$BUNDLE/witness-report-run08.json"
  echo "report_archived=yes"
else
  echo "report_archived=no (report is older than this run's database)"
fi

mkdir -p "$BUNDLE/run08"
cd "$BUNDLE" || exit 70
mv S*.png run08/ 2>/dev/null
cd run08 && md5sum *.png > ../run08-png-md5.txt && echo "run08_pngs=$(ls *.png | wc -l)" && cd ..
node -e '
const fs = require("fs");
const read = (f) => new Map(fs.readFileSync(f, "utf8").trim().split(/\r?\n/).map((l) => l.trim().split(/\s+/).reverse()));
const a = read("run07-png-md5.txt"), b = read("run08-png-md5.txt");
const same = [], diff = [];
for (const [name, digest] of b) {
  if (!a.has(name)) { diff.push(name + " (new)"); continue; }
  (a.get(name) === digest ? same : diff).push(name);
}
console.log(`png_run07=${a.size} png_run08=${b.size} identical=${same.length} differing=${diff.length}`);
if (diff.length) console.log("differing_names=" + diff.join(", "));
if (same.length) console.log("identical_names=" + same.join(", "));
' >> "$BUNDLE/run08-png-md5.txt" 2>&1
tail -4 "$BUNDLE/run08-png-md5.txt"

if [ -n "${WINPID:-}" ]; then
  taskkill //PID "$WINPID" > /dev/null 2>&1 && echo "preview_stopped=graceful (pid $WINPID)" \
    || echo "preview_stopped=refused (pid $WINPID left running, no /F escalation)"
fi
# The bind instrument needs a leg end that nothing touches afterwards; this driver used to have none (see
# the NOTE_AT block in the serving transcript for how attempt C got one).
echo done > "${RUNMARK:-$GATES/tools005-run08-serving.txt.done}"
echo run8_done
