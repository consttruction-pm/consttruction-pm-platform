#!/usr/bin/env bash
# Stage 42: re-run of the toolbar Reset-family diagnostic on the fixed instrument.
#
# stage40 produced reset-family.json and stage41 copied it forward unchanged (both files carry the
# same `at`), so the record still contains the defect that was fixed afterwards: verify-restored
# split "clicked:<family>:<command>" at [1] and asked the rail for a button whose command was the
# family name, which reported `still-hidden` in the same step whose rail count had already returned
# to 137. The committed context-menu verdicts do not come from this file (they come from
# stage40/context-menus.json), but the diagnostic is what proves the hide/reset pair belonged to two
# different menus, so it has to be internally consistent before it is cited.
#
# Evidence: repo/apps/web/e2e/artifacts/stage42/, log in logs/stage42-serial.log.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage42-serial.log"
STAGE="stage42"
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
for f in en-cascades.json assign-cascade.json context-menus.json; do
  [ -f "$ART/$f" ] || cp "$REPO/apps/web/e2e/artifacts/stage41/$f" "$ART/$f"
done

JOB_TIMEOUT=900 probe "resetfam:verify-restored-fixed" \
  STAGE_DIR="$STAGE" PHASES=resetfam SKIP_BUILD=1

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
