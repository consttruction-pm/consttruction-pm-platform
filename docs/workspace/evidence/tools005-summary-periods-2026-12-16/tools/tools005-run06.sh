#!/usr/bin/env bash
# Witness run 06 — the same 8 scenarios on the second merged tree (main 2491fb788 merged at HEAD), on a
# fresh disposable SQLite file and its own port. Run 05's evidence stays where it is; the reason for this
# run is that the served bundle changed, which the script proves rather than assumes: it hashes dist/ and
# the bytes GET from the preview, and only runs the browser leg when the two agree.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
DBDIR="$LOCALAPPDATA/Temp/cubi-tools005-witness"
STAMP=$(date +%Y%m%d-%H%M%S)
DB="$DBDIR/tools005-run6-$STAMP.sqlite3"
LOG="$DBDIR/preview-run6.log"
PORT=4296
HEAD=$(git -C "$ROOT" rev-parse HEAD)

mkdir -p "$DBDIR"
cd "$ROOT" || exit 70

echo "head=$HEAD"
[ -f "$ROOT/apps/web/dist/web/src/main.bundle.js" ] || { echo "NO_BUILT_BUNDLE"; exit 66; }
DISK=$(sha256sum "apps/web/dist/web/src/main.bundle.js" | cut -d' ' -f1)
DISKSIZE=$(stat -c %s "apps/web/dist/web/src/main.bundle.js")
echo "dist_bundle_bytes=$DISKSIZE dist_bundle_sha256=$DISK"

echo "starting preview on $PORT with $DB"
PYTHONPATH=src py -3 -m construction_pm.preview --web-root "apps/web" --host 127.0.0.1 \
  --port "$PORT" --database "$DB" > "$LOG" 2>&1 &
PREVIEW_PID=$!
echo "preview_pid=$PREVIEW_PID"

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

# The served bytes must be the built bytes, otherwise the browser leg would witness the wrong tree.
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
  node e2e/tools005-summary-periods-v26.mjs > "$BUNDLE/witness-run06-log.txt" 2>&1
echo "WITNESS_EXIT=$?"

REPORT="apps/web/e2e/artifacts/tools005-summary-periods-v26/witness-report.json"
if [ -f "$ROOT/$REPORT" ] && [ "$ROOT/$REPORT" -nt "$DB" ]; then
  cp "$ROOT/$REPORT" "$BUNDLE/witness-report-run06.json"
  echo "report_archived=yes"
else
  echo "report_archived=no (report is older than this run's database)"
fi

mkdir -p "$BUNDLE/run06"
cd "$BUNDLE" || exit 70
mv S*.png run06/ 2>/dev/null
cd run06 && md5sum *.png > ../run06-png-md5.txt && echo "run06_pngs=$(ls *.png | wc -l)" && cd ..
# Identical images across two trees are only meaningful when the trees render the same pixels, so the
# overlap with run 05 is counted and named rather than left to be assumed.
node -e '
const fs = require("fs");
const read = (f) => new Map(fs.readFileSync(f, "utf8").trim().split(/\r?\n/).map((l) => l.trim().split(/\s+/).reverse()));
const a = read("run05-png-md5.txt"), b = read("run06-png-md5.txt");
const same = [], diff = [];
for (const [name, digest] of b) {
  if (!a.has(name)) { diff.push(name + " (new)"); continue; }
  (a.get(name) === digest ? same : diff).push(name);
}
console.log(`png_run05=${a.size} png_run06=${b.size} identical=${same.length} differing=${diff.length}`);
if (diff.length) console.log("differing_names=" + diff.join(", "));
if (same.length) console.log("identical_names=" + same.join(", "));
' >> "$BUNDLE/run06-png-md5.txt" 2>&1
tail -4 "$BUNDLE/run06-png-md5.txt"

taskkill //PID "$PREVIEW_PID" > /dev/null 2>&1 && echo "preview_stopped=graceful" \
  || echo "preview_stopped=refused (pid $PREVIEW_PID left running, no /F escalation)"
echo run6_done
