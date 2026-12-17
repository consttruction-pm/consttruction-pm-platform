#!/usr/bin/env bash
# Witness run 05 — the same 8 scenarios re-run on the COMBINED tree (main merged at 07d98536c), on a
# fresh disposable SQLite file and its own port, so run 04's evidence stays untouched. The bundle keeps
# every run: images move into run05/ and the report is copied beside the earlier ones.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
DBDIR="$LOCALAPPDATA/Temp/cubi-tools005-witness"
STAMP=$(date +%Y%m%d-%H%M%S)
DB="$DBDIR/tools005-run5-$STAMP.sqlite3"
LOG="$DBDIR/preview-run5.log"
PORT=4295

mkdir -p "$DBDIR"
cd "$ROOT" || exit 70

echo "starting preview on $PORT with $DB"
PYTHONPATH=src py -3 -m construction_pm.preview --web-root "apps/web" --host 127.0.0.1 \
  --port "$PORT" --database "$DB" > "$LOG" 2>&1 &
PREVIEW_PID=$!
echo "preview_pid=$PREVIEW_PID"

# Readiness is the health endpoint, not a fixed sleep: it echoes the database path, so the isolation
# proof and the readiness proof are the same observation.
for i in $(seq 1 60); do
  BODY=$(curl -s --max-time 3 "http://127.0.0.1:$PORT/preview/health" 2>/dev/null)
  if echo "$BODY" | grep -q '"database"'; then
    echo "health=$BODY"
    break
  fi
  sleep 2
done
echo "$BODY" | grep -q '"database"' || { echo "PREVIEW_NOT_READY"; exit 69; }

cd "$ROOT/apps/web" || exit 70
CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" CUBI_EVIDENCE_DATE=2026-12-16 \
CUBI_TESTED_CODE_SHA=$(git -C "$ROOT" rev-parse HEAD) \
  node e2e/tools005-summary-periods-v26.mjs > "$BUNDLE/witness-run05-log.txt" 2>&1
echo "WITNESS_EXIT=$?"

REPORT="apps/web/e2e/artifacts/tools005-summary-periods-v26/witness-report.json"
# The path still holds run 04's report, so only a file written after the preview started is archived.
if [ -f "$ROOT/$REPORT" ] && [ "$ROOT/$REPORT" -nt "$DB" ]; then
  cp "$ROOT/$REPORT" "$BUNDLE/witness-report-run05.json"
  echo "report_archived=yes"
else
  echo "report_archived=no (report is older than this run's database)"
fi

mkdir -p "$BUNDLE/run05"
cd "$BUNDLE" || exit 70
mv S*.png run05/ 2>/dev/null
cd run05 && md5sum *.png > ../run05-png-md5.txt && echo "run05_pngs=$(ls *.png | wc -l)" && cd ..
head -3 run05-png-md5.txt

# Graceful stop only; this host forbids force-killing a process a gate may still be using.
taskkill //PID "$PREVIEW_PID" > /dev/null 2>&1 && echo "preview_stopped=graceful" \
  || echo "preview_stopped=refused (pid $PREVIEW_PID left running, no /F escalation)"
echo run5_done
