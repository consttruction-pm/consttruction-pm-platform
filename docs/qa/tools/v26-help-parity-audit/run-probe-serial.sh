#!/usr/bin/env bash
# Serialized Stage 2 + Stage 3 browser work for the Engineering V26 audit.
# Hard rule: never two Chrome-driven jobs at once. The host only has ~3.6 GiB
# free, and concurrent headless Chrome instances are what killed the DevTools
# socket in the earlier attempts (orphaned children survived an aborted run).
# Was a cd into one Windows user's session-scratch directory, with ART=repo/... and a loose probe-v2.mjs next to
# it. Those three relatives only existed there. The driver now runs from the checkout and calls the committed
# probe by path, so the same sweep is reproducible anywhere.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
cd "$REPO" || exit 1
ART=apps/web/e2e/artifacts/stage23b
LOG="$HERE/logs/probe-serial.log"
mkdir -p "$HERE/logs"

count_busy() {
  powershell -NoProfile -Command "
    \$n = (Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -in @('node.exe','python.exe') -and
      (\$_.CommandLine -like '*probe-v2.mjs*' -or \$_.CommandLine -like '*construction_pm.preview*')
    }).Count
    Write-Output \$n" 2>/dev/null | tr -d '\r'
}

cleanup() {
  powershell -NoProfile -Command "
    Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -in @('node.exe','python.exe') -and
      (\$_.CommandLine -like '*probe-v2.mjs*' -or \$_.CommandLine -like '*construction_pm.preview*')
    } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -eq 'chrome.exe' -and \$_.CommandLine -like '*headless=new*'
    } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
  sleep 3
}

await_idle() {
  for _ in 1 2 3 4 5 6; do
    [ "$(count_busy)" = "0" ] && return 0
    cleanup
  done
  echo "    WARN: probe/server processes still present: $(count_busy)" >> "$LOG"
}

run() {
  local label="$1"; shift
  await_idle
  echo "=== $(date +%H:%M:%S) ${label} busy=$(count_busy) ===" >> "$LOG"
  env "$@" timeout 280 node docs/qa/tools/v26-help-parity-audit/probe-v2.mjs >> "$LOG" 2>&1
  local ec=$?
  echo "    ${label} exit=${ec}" >> "$LOG"
  cleanup
}

# Stage 3 - bilingual shortcut search matrix (7 queries per process).
for spec in "default 1" "default 2" "en 1" "en 2" "en-reload 1" "en-reload 2" "fa-reload 1" "fa-reload 2"; do
  set -- $spec
  [ -f "$ART/search-$1-c$2-DONE.json" ] && { echo "skip search $1 c$2" >> "$LOG"; continue; }
  run "search:$1:c$2" PASS="$1" CHUNK="$2" PHASES=search
done

# Stage 2 - every documented direct (non-Alt) shortcut key.
for i in 1 2 3 4; do
  [ -f "$ART/keys-DONE.json" ] && break
  run "keys:attempt$i" PHASES=keys
done

# Stage 2 - menu model + Alt cascades.
for i in 1 2 3 4; do
  [ -f "$ART/en-DONE.json" ] && break
  run "en:attempt$i" PHASES=en
done

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
echo "artifacts:" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
