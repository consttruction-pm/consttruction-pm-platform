#!/usr/bin/env bash
# Re-run one repository e2e spec against a fresh --reset preview runtime.
# Usage: bash run-one-spec.sh <spec-name> <port> [stage-label]
set -u
# Was a hardcoded repo path under one Windows user's session-scratch directory, with HERE rebuilt from it. The
# tool directory is this file's own directory, so the pair is resolved from it and CUBI_REPO still wins.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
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
# The cap is parameterised because the longest suites (workspace-shell, projects, project-register,
# activity-baseline run 20+ scenarios each) exceeded a fixed 540s wall and were recorded as
# test-side:runner-timeout with no evidence of whether the spec was slow or hung. A 124 exit here now
# means "the cap was reached", and CUBI_SPEC_TIMEOUT raises it for a single labelled rerun.
SPEC_TIMEOUT="${CUBI_SPEC_TIMEOUT:-540}"
(cd "$REPO/apps/web" && CUBI_PREVIEW_URL="http://127.0.0.1:$PORT" CUBI_SPEC_TIMEOUT="$SPEC_TIMEOUT" timeout "$SPEC_TIMEOUT" node "e2e/$NAME.mjs") > "$LOG" 2>&1
CODE=$?
echo "SPEC_EXIT=$CODE cap=${SPEC_TIMEOUT}s log=$LOG"
# Recorded in a committed table so docs/qa/CUBI_V26_E2E_SUITE_STATUS_* can be rebuilt from
# files that exist in the repository instead of from a runner's console scroll-back.
RECORD="$HERE/logs/spec-reruns.tsv"
[ -f "$RECORD" ] || printf 'when\tspec\tlabel\texit\thead\tdirty_files\tsummary\tlog\n' > "$RECORD"
HEAD_SHA=$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)
DIRTY=$(git -C "$REPO" status --porcelain 2>/dev/null | wc -l | tr -d ' ')
# The specs print their own verdict indented ("  Scenarios: 15 passed, 0 failed") and with colour
# codes, so the old anchored pattern matched nothing and summary stayed empty for every row - the
# trail recorded an exit code without the spec's own statement of what that exit measured.
LOG_PLAIN=$(sed -e 's/\x1b\[[0-9;]*m//g' "$LOG" | tr -d '\r')
SUMMARY_LINE() {
  printf '%s\n' "$LOG_PLAIN" | grep -aiE "^[[:space:]]*($1)" | tail -1 | sed -e 's/^[[:space:]]*//' | cut -c1-160
}
SUMMARY=$(SUMMARY_LINE "Scenarios:|[0-9]+/[0-9]+ scenarios passed|All [0-9]+ .*passed|.*scenarios passed|Checks:|E2E FAILED|FAILED:|ERROR:")
if [ "$CODE" -eq 0 ] && printf '%s' "$SUMMARY" | grep -qiE "FAILED|ERROR:"; then
  # A spec can retry an assertion internally and still exit 0; record the passing verdict in that case.
  PASS=$(SUMMARY_LINE "Scenarios:|[0-9]+/[0-9]+ scenarios passed|All [0-9]+ .*passed|.*scenarios passed|Checks:")
  [ -n "$PASS" ] && SUMMARY="$PASS"
fi
if [ -z "$SUMMARY" ]; then
  # workspace-window-tabs-v26 and activity-export-assign-v26 print per-scenario lines and no aggregate.
  NPASS=$(printf '%s\n' "$LOG_PLAIN" | grep -aicE '^[[:space:]]*PASS [0-9]')
  NFAIL=$(printf '%s\n' "$LOG_PLAIN" | grep -aicE '^[[:space:]]*FAIL [0-9]')
  if [ "$NPASS" -gt 0 ] || [ "$NFAIL" -gt 0 ]; then
    SUMMARY="$NPASS scenario PASS lines, $NFAIL FAIL lines in log (spec prints no aggregate line)"
  else
    SUMMARY="(no verdict line in log)"
  fi
fi
if [ "$CODE" -eq 124 ]; then
  # Exit 124 is the runner's own wall, not the spec's verdict; say so in the trail instead of quoting a partial line.
  SUMMARY="runner cap ${SPEC_TIMEOUT}s reached before the spec exited (see logs/$LABEL-$NAME.log for the last scenario)"
fi
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -Iseconds)" "$NAME" "$LABEL" "$CODE" "$HEAD_SHA" "$DIRTY" "$SUMMARY" "logs/$LABEL-$NAME.log" >> "$RECORD"
kill "$SRV" 2>/dev/null
wait "$SRV" 2>/dev/null
cleanup
rm -f "$DB"
tail -4 "$LOG"
exit $CODE
