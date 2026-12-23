#!/usr/bin/env bash
# Stage 39 serial browser work for the Engineering V26 audit.
#
# One browser-driven job at a time (~3.2 GiB free).
#
# Two questions, both left open by stage38:
#  1. PHASES=resetfam - stage38 recorded a hide row of one family and a reset row of another inside
#     what looked like a single menu. The markup cannot produce that (renderFamily closes each
#     [data-tool-family] block and buttonContent stamps the same family.id on both rows), so the
#     phase now inventories EVERY [data-tool-menu] in the DOM with its rows and the rail button's own
#     data-tool-family-id, and clicks the hide row explicitly so the two rows can be compared as one
#     menu or two.
#  2. ENG-KEY-K032 (Alt-E, V / Unlink Activities) on a real two-row selection. stage37 and stage38
#     both thought they re-measured this row; they did not - REDO_ROWS="K032" was compared against the
#     full id "ENG-KEY-K032", so the resume cache was reused and the multi-selection branch never ran
#     (multi_second_row=null, multi_diag=null in both). redoWants() now accepts either form.
#
# Evidence: repo/apps/web/e2e/artifacts/stage39/, logs next to this script in logs/.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage39-serial.log"
STAGE="stage39"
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
  [ -f "$ART/$f" ] || cp "$REPO/apps/web/e2e/artifacts/stage38/$f" "$ART/$f"
done

JOB_TIMEOUT=900 probe "resetfam:menu-inventory" \
  STAGE_DIR="$STAGE" PHASES=resetfam SKIP_BUILD=1

JOB_TIMEOUT=900 probe "en:redo-K032-forced" \
  STAGE_DIR="$STAGE" PHASES=en SKIP_BUILD=1 REDO_ROWS="ENG-KEY-K032" MULTI_COMMANDS="edit.unlink"

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
