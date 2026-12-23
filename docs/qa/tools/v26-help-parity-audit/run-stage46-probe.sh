#!/usr/bin/env bash
# Stage 46: attribution probe for the needs-review specs, against its own fresh preview runtime.
# One browser at a time; run after any other probe/spec job has finished.
# PHASES=locale,trace,network,progress,documents selects what runs.
set -u
# Was a hardcoded repo path under one Windows user's session-scratch directory, with HERE rebuilt from it. The
# tool directory is this file's own directory, so the pair is resolved from it and CUBI_REPO still wins.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
PORT="${PORT:-4762}"
STAGE="${STAGE_DIR:-stage46}"
PHASES="${PHASES:-locale,trace,network,progress,documents}"
LOG="$HERE/logs/${STAGE}-probe.log"
DB="$HERE/needs-review-${STAGE}.sqlite3"

export PYTHONPATH="$REPO/src"
export CUBI_TESTED_CODE_SHA="$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)"
: > "$LOG"

# The preview server builds the database in a temp file and renames it into place, which fails with
# WinError 5 when a previous run's server still holds the destination open. Drop any server from an
# earlier attempt first, then fall back to a run-specific file name if the delete cannot complete.
powershell -NoProfile -Command "
  Get-CimInstance Win32_Process | Where-Object {
    \$_.Name -in @('node.exe','python.exe') -and
    (\$_.CommandLine -like '*construction_pm.preview*' -or \$_.CommandLine -like '*probe-needs-review.mjs*')
  } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
sleep 2
rm -f "$DB" 2>/dev/null
[ -f "$DB" ] && DB="$HERE/needs-review-${STAGE}-$(date +%s).sqlite3"

cd "$REPO" && py -3 -m construction_pm.preview --web-root apps/web --database "$DB" --port "$PORT" --host 127.0.0.1 --reset >> "$LOG" 2>&1 &
SRV=$!

up=0
for _ in $(seq 1 60); do
  curl -s -o /dev/null "http://127.0.0.1:$PORT/preview/health" && { up=1; break; }
  sleep 1
done
if [ "$up" -ne 1 ]; then
  echo "BLOCKED: runtime did not start on $PORT" >> "$LOG"
  kill "$SRV" 2>/dev/null
  exit 2
fi

CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" STAGE_DIR="$STAGE" WHAT="$PHASES" timeout 500 node "$HERE/probe-needs-review.mjs" >> "$LOG" 2>&1
echo "    probe exit=$?" >> "$LOG"
kill "$SRV" 2>/dev/null
powershell -NoProfile -Command "
  Get-CimInstance Win32_Process | Where-Object {
    \$_.Name -eq 'chrome.exe' -and \$_.CommandLine -like '*headless=new*'
  } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
rm -f "$DB"
echo "stage46 done -> $LOG"
