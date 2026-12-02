#!/usr/bin/env bash
# Re-run one repository e2e spec against a fresh --reset preview runtime.
# Usage: bash run-one-spec.sh <spec-name> <port> [stage-label]
set -u
REPO="C:/Users/SAAM FF/Documents/Qoder/2026-12-01/23d99f44/repo"
HERE="$REPO/docs/qa/tools/v26-help-parity-audit"
NAME="${1:?spec name}"
PORT="${2:-4731}"
LABEL="${3:-manual}"
LOG="$HERE/logs/$LABEL-$NAME.log"
SLOG="$HERE/logs/$LABEL-$NAME.server.log"
DB="$HERE/$NAME-$LABEL.sqlite3"

cleanup() {
  powershell -NoProfile -Command "
    Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -eq 'chrome.exe' -and \$_.CommandLine -like '*headless=new*'
    } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
  sleep 2
}

export PYTHONPATH="$REPO/src"
# Provenance: without this the spec writes into whatever folder its own default date names, so a
# December re-run silently replaced the November evidence file that carries the November date in its
# path. The label lands in the folder name, and logs/spec-reruns.tsv records head + exit per run.
export CUBI_EVIDENCE_DATE="${CUBI_EVIDENCE_DATE:-audit-2026-12-02-qoder-${LABEL}}"
rm -f "$DB"
(cd "$REPO" && py -3 -m construction_pm.preview --web-root apps/web --database "$DB" --port "$PORT" --host 127.0.0.1 --reset) > "$SLOG" 2>&1 &
SRV=$!
up=0
for _ in $(seq 1 60); do
  curl -s -o /dev/null "http://127.0.0.1:$PORT/preview/health" && { up=1; break; }
  sleep 1
done
if [ "$up" -ne 1 ]; then
  kill "$SRV" 2>/dev/null
  echo "BLOCKED: runtime did not start on $PORT"
  exit 2
fi
(cd "$REPO/apps/web" && CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" timeout 540 node "e2e/$NAME.mjs") > "$LOG" 2>&1
CODE=$?
echo "SPEC_EXIT=$CODE log=$LOG"
# Recorded in a committed table so docs/qa/CUBI_V26_E2E_SUITE_STATUS_* can be rebuilt from
# files that exist in the repository instead of from a runner's console scroll-back.
RECORD="$HERE/logs/spec-reruns.tsv"
[ -f "$RECORD" ] || printf 'when\tspec\tlabel\texit\thead\tdirty_files\tsummary\tlog\n' > "$RECORD"
HEAD_SHA=$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)
DIRTY=$(git -C "$REPO" status --porcelain 2>/dev/null | wc -l | tr -d ' ')
SUMMARY=$(grep -aiE "^(PASS|FAIL|E2E FAILED|All [0-9]+ .*passed|Checks:)" "$LOG" | tail -1 | tr -d '\r' | cut -c1-160)
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -Iseconds)" "$NAME" "$LABEL" "$CODE" "$HEAD_SHA" "$DIRTY" "$SUMMARY" "logs/$LABEL-$NAME.log" >> "$RECORD"
kill "$SRV" 2>/dev/null
wait "$SRV" 2>/dev/null
cleanup
rm -f "$DB"
tail -4 "$LOG"
exit $CODE
