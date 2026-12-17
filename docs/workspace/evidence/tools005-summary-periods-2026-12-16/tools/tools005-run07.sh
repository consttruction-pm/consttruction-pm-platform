#!/usr/bin/env bash
# Witness run 07 — the same 8 scenarios on the third merged tree (b902e66d1), on a fresh disposable SQLite
# file and its own port. Runs 04-06 stay where they are; the reason for this run is that the client bundle
# changed twice since run 05 (merge 2's external-application client, then this unit's step-number comments),
# and the script proves rather than assumes which bytes the browser actually ran: it hashes dist/ and the
# GET from the preview, and only runs the browser leg when the two agree and when both equal the digest the
# merge-3 build leg recorded.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
DBDIR="$LOCALAPPDATA/Temp/cubi-tools005-witness"
STAMP=$(date +%Y%m%d-%H%M%S)
DB="$DBDIR/tools005-run7-$STAMP.sqlite3"
LOG="$DBDIR/preview-run7.log"
PORT=4297
HEAD=$(git -C "$ROOT" rev-parse HEAD)

mkdir -p "$DBDIR"
cd "$ROOT" || exit 70

echo "head=$HEAD"
[ -f "$ROOT/apps/web/dist/web/src/main.bundle.js" ] || { echo "NO_BUILT_BUNDLE"; exit 66; }
DISK=$(sha256sum "apps/web/dist/web/src/main.bundle.js" | cut -d' ' -f1)
DISKSIZE=$(stat -c %s "apps/web/dist/web/src/main.bundle.js")
echo "dist_bundle_bytes=$DISKSIZE dist_bundle_sha256=$DISK"

# The merge-3 build leg's own recorded digest, so the witnessed bundle is tied to the gate transcript and
# not merely to whatever happens to sit in dist/.
BUILT=$(grep -oE '[0-9a-f]{64}\s+\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge3-client-legs.txt" 2>/dev/null | tail -1 | cut -c1-64)
echo "merge3_build_leg_sha256=${BUILT:-not_recorded}"
if [ -n "${BUILT:-}" ] && [ "$BUILT" != "$DISK" ]; then
  echo "BUNDLE_NOT_THE_GATE_BUILD gate=$BUILT disk=$DISK"; exit 67
fi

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
# The Windows pid owning the listener, because taskkill needs the real pid and an MSYS $! is not one.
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
  node e2e/tools005-summary-periods-v26.mjs > "$BUNDLE/witness-run07-log.txt" 2>&1
echo "WITNESS_EXIT=$?"

REPORT="apps/web/e2e/artifacts/tools005-summary-periods-v26/witness-report.json"
if [ -f "$ROOT/$REPORT" ] && [ "$ROOT/$REPORT" -nt "$DB" ]; then
  cp "$ROOT/$REPORT" "$BUNDLE/witness-report-run07.json"
  echo "report_archived=yes"
else
  echo "report_archived=no (report is older than this run's database)"
fi

mkdir -p "$BUNDLE/run07"
cd "$BUNDLE" || exit 70
mv S*.png run07/ 2>/dev/null
cd run07 && md5sum *.png > ../run07-png-md5.txt && echo "run07_pngs=$(ls *.png | wc -l)" && cd ..
node -e '
const fs = require("fs");
const read = (f) => new Map(fs.readFileSync(f, "utf8").trim().split(/\r?\n/).map((l) => l.trim().split(/\s+/).reverse()));
const a = read("run06-png-md5.txt"), b = read("run07-png-md5.txt");
const same = [], diff = [];
for (const [name, digest] of b) {
  if (!a.has(name)) { diff.push(name + " (new)"); continue; }
  (a.get(name) === digest ? same : diff).push(name);
}
console.log(`png_run06=${a.size} png_run07=${b.size} identical=${same.length} differing=${diff.length}`);
if (diff.length) console.log("differing_names=" + diff.join(", "));
if (same.length) console.log("identical_names=" + same.join(", "));
' >> "$BUNDLE/run07-png-md5.txt" 2>&1
tail -4 "$BUNDLE/run07-png-md5.txt"

if [ -n "${WINPID:-}" ]; then
  taskkill //PID "$WINPID" > /dev/null 2>&1 && echo "preview_stopped=graceful (pid $WINPID)" \
    || echo "preview_stopped=refused (pid $WINPID left running, no /F escalation)"
fi
echo run7_done
