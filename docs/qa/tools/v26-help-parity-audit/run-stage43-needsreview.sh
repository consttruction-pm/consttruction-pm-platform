#!/usr/bin/env bash
# Stage 43: re-run the seven specs the suite report leaves as `needs-review`.
#
# Those rows carry a scenario tally and one failure line but no attribution, which is the one class
# section 6 asks to resolve ("شکست‌های ناشی از Harness را از نقص محصول تفکیک کن"). Each spec is run
# against its own fresh --reset preview runtime on its own port, one at a time, because a second
# concurrent headless Chrome makes CDP return "DevTools socket closed" on this host.
#
# Logs: logs/stage43-<spec>.log (+ .server.log); provenance rows append to logs/spec-reruns.tsv.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG="$HERE/logs/stage43-needsreview.log"
LABEL="stage43"

SPECS=(
  activity-network-v26
  activity-trace-logic-v26
  documents-binary-v26
  layout-selector-v26
  progress-history-v26
  workspace-responsive-v26
  workspace-window-tabs-v26
)

count_busy() {
  powershell -NoProfile -Command "
    (Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -in @('node.exe','python.exe') -and
      (\$_.CommandLine -like '*probe-v2.mjs*' -or \$_.CommandLine -like '*construction_pm.preview*' -or \$_.CommandLine -like '*e2e/*-v26.mjs*')
    }).Count | Write-Output" 2>/dev/null | tr -d '\r'
}

cleanup() {
  powershell -NoProfile -Command "
    Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -in @('node.exe','python.exe') -and
      (\$_.CommandLine -like '*construction_pm.preview*' -or \$_.CommandLine -like '*e2e/*-v26.mjs*')
    } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -eq 'chrome.exe' -and \$_.CommandLine -like '*headless=new*'
    } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
  sleep 3
}

echo "=== $(date +%H:%M:%S) stage43 start ===" >> "$LOG"
port=4741
for spec in "${SPECS[@]}"; do
  for _ in 1 2 3 4 5 6; do
    [ "$(count_busy)" = "0" ] && break
    cleanup
  done
  echo "--- $(date +%H:%M:%S) $spec on $port (busy=$(count_busy)) ---" >> "$LOG"
  bash "$HERE/run-one-spec.sh" "$spec" "$port" "$LABEL" >> "$LOG" 2>&1
  echo "    $spec exit=$?" >> "$LOG"
  cleanup
  port=$((port + 1))
done

echo "=== $(date +%H:%M:%S) stage43 done ===" >> "$LOG"
tail -n 3 "$HERE/logs/spec-reruns.tsv" >> "$LOG" 2>&1
cleanup
