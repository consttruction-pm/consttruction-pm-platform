#!/usr/bin/env bash
# Stage 38 serial browser work for the Engineering V26 audit.
#
# One browser-driven job at a time (~3.2 GiB free).
#
# Two questions, both left open by stage37:
#  1. PHASES=resetfam - is "Reset Toolbar" in a button menu inert, or does the hidden state live
#     somewhere resetFamily() does not touch? stage37 dirtied administration:prefs.user through the
#     same menu and pressed the paired reset row; the rail did not move. The phase records every
#     step's rail buttons and the persisted toolbar preference, plus a control reset-all.
#  2. ENG-KEY-K032 (Alt-E, V / Unlink Activities) with a genuine two-row selection. stage37 still
#     recorded multi_second_row=null because MULTI_COMMANDS was compared against the Help caption
#     ("Unlink Activities") instead of the CUBI command id (edit.unlink), so the shift-click branch
#     never ran. planWantsMulti() now reads the command off the runtime menu dump.
#
# Evidence: repo/apps/web/e2e/artifacts/stage38/, logs next to this script in logs/.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage38-serial.log"
STAGE="stage38"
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
[ -f "$ART/en-cascades.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage37/en-cascades.json" "$ART/en-cascades.json"
[ -f "$ART/assign-cascade.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage37/assign-cascade.json" "$ART/assign-cascade.json"
[ -f "$ART/context-menus.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage37/context-menus.json" "$ART/context-menus.json"

JOB_TIMEOUT=900 probe "resetfam:toolbar-reset-family" \
  STAGE_DIR="$STAGE" PHASES=resetfam SKIP_BUILD=1

JOB_TIMEOUT=900 probe "en:redo-K032-multi-selection" \
  STAGE_DIR="$STAGE" PHASES=en SKIP_BUILD=1 REDO_ROWS="K032" MULTI_COMMANDS="edit.unlink"

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
