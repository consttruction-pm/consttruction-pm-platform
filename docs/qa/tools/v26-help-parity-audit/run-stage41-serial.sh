#!/usr/bin/env bash
# Stage 41: one measurement - ENG-KEY-K032 (Alt-E, V / Edit > Unlink Activities) on a real
# two-activity selection.
#
# stage40's en job died before it could measure: the re-resolved shift-click helper re-declared
# `const shift` inside the same page.evaluate scope, so the browser reported
# "SyntaxError: Identifier 'shift' has already been declared" and the phase recorded a
# PHASE_ERROR while the driver still logged exit=0. Both are fixed in probe-v2.mjs (single
# declaration; a failed phase now exits non-zero), so this run is the first one that actually
# exercises the multi-row precondition.
#
# Evidence: repo/apps/web/e2e/artifacts/stage41/, log in logs/stage41-serial.log.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage41-serial.log"
STAGE="stage41"
ART="$REPO/apps/web/e2e/artifacts/$STAGE"

export PYTHONPATH="$REPO/src"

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
      (\$_.CommandLine -like '*probe-v2.mjs*' -or \$_.CommandLine -like '*construction_pm.preview*' -or \$_.CommandLine -like '*e2e/*-v26.mjs*')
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
  echo "    WARN: browser-driven processes still present: $(count_busy)" >> "$LOG"
}

probe() {
  local label="$1"; shift
  await_idle
  echo "=== $(date +%H:%M:%S) ${label} busy=$(count_busy) ===" >> "$LOG"
  (cd "$REPO" && env "$@" timeout "${JOB_TIMEOUT:-900}" node docs/qa/tools/v26-help-parity-audit/probe-v2.mjs) >> "$LOG" 2>&1
  echo "    ${label} exit=$?" >> "$LOG"
  cleanup
}

mkdir -p "$ART"
for f in en-cascades.json assign-cascade.json context-menus.json reset-family.json; do
  [ -f "$ART/$f" ] || cp "$REPO/apps/web/e2e/artifacts/stage40/$f" "$ART/$f"
done

JOB_TIMEOUT=900 probe "en:redo-K032-multi" \
  STAGE_DIR="$STAGE" PHASES=en SKIP_BUILD=1 REDO_ROWS="K032" MULTI_COMMANDS="edit.unlink"

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
