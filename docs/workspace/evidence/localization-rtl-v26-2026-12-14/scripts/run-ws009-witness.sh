#!/bin/bash
# WS-009 witness run 25 - per-window RTL/LTR witness on the WS-009 head.
# Own port 4309 and own fresh SQLite database; the served bundle must be the bytes the client gate
# built on this same head (the witness asserts the bundle identity itself, in scenario L10).
set -u
RUN="${RUN:-26}"
REPO="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
SC="C:/Users/SAAM FF/AppData/Local/cubi-pro004"
EV="$REPO/docs/workspace/evidence/localization-rtl-v26-2026-12-14"
LOG="$SC/ws009-witness-run${RUN}.log"
DB="$SC/ws009-preview${RUN}.sqlite3"
NODE="C:/Program Files/nodejs/node.exe"
PORT=4309
rm -f "$DB"
mkdir -p "$EV"
cd "$REPO" || exit 2
echo "WITNESS$RUN START $(date -u +%H:%M:%S) head=$(git rev-parse HEAD) port=$PORT" > "$LOG"
"$NODE" apps/web/preview-full.mjs --port "$PORT" --database "$DB" >> "$LOG" 2>&1 &
PV=$!
echo "PREVIEW pid=$PV" >> "$LOG"
ready=""
for i in $(seq 1 40); do
  if curl -s -o /dev/null --max-time 3 "http://127.0.0.1:$PORT/preview/health"; then ready=1; break; fi
  sleep 3
done
if [ -z "$ready" ]; then
  echo "PREVIEW-NOT-READY on $PORT after 120s" >> "$LOG"
else
  echo "PREVIEW-READY on $PORT at $(date -u +%H:%M:%S)" >> "$LOG"
  CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" CUBI_TESTED_CODE_SHA="$(git rev-parse HEAD)" \
    "$NODE" apps/web/e2e/localization-rtl-v26.mjs >> "$LOG" 2>&1
  rc=$?
  echo "WITNESS$RUN rc=$rc at $(date -u +%H:%M:%S)" >> "$LOG"
  kill "$PV" 2>> "$LOG"
fi
cp "$REPO/apps/web/e2e/artifacts/localization-rtl-v26/report.json" "$EV/witness-report-run${RUN}.json" 2>> "$LOG"
# The witness writes its PNGs flat into the evidence dir, so a later run overwrites an earlier one.
# Keep each run's own image set beside its report, otherwise the BEFORE run's frames are lost.
mkdir -p "$EV/run${RUN}"
cp "$REPO/apps/web/e2e/artifacts/localization-rtl-v26/"*.png "$EV/run${RUN}/" 2>> "$LOG"
md5sum "$EV/run${RUN}/"*.png > "$EV/run${RUN}-png-md5.txt" 2>> "$LOG"
cp "$LOG" "$EV/witness-run${RUN}-log.txt"
tail -5 "$LOG"
