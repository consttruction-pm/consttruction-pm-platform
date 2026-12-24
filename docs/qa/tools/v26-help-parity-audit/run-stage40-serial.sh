#!/usr/bin/env bash
# Stage 40 serial browser work for the Engineering V26 audit.
#
# One browser-driven job at a time (~3.2 GiB free).
#
# Three questions, all opened by stage39:
#  1. PHASES=resetfam - stage39 settled why "Reset Toolbar" looked inert: after the hide removes the
#     anchor button, the surface selector's next match is a DIFFERENT family's copy of the command
#     (administration -> layout for prefs.user), so the menu pressed afterwards belongs to a family
#     nothing dirtied. The phase now follows the path a user has once the button is gone: open the
#     toolbar's Add or Remove Buttons menu and press ITS reset row for the family that was hidden.
#  2. ENG-KEY-K032 (Alt-E, V) - stage39 ran the multi branch for the first time and every candidate
#     reported rows=1, because the anchor click re-renders the grid and the candidate element held
#     from before the click is detached. Each attempt now re-resolves both rows by id and falls back
#     to the grid's own Shift+ArrowDown range extension.
#  3. PHASES=ctxmenu on the two toolbar surfaces with the reset-family dirty step changed from
#     "hide a button" to "change the family's style", which dirties the anchor's own family without
#     removing the anchor, so the row the sweep presses is the row defined to undo it.
#
# Evidence: repo/apps/web/e2e/artifacts/stage40/, logs next to this script in logs/.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage40-serial.log"
STAGE="stage40"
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
  [ -f "$ART/$f" ] || cp "$REPO/apps/web/e2e/artifacts/stage39/$f" "$ART/$f"
done

JOB_TIMEOUT=900 probe "resetfam:family-menu-reset" \
  STAGE_DIR="$STAGE" PHASES=resetfam SKIP_BUILD=1

JOB_TIMEOUT=900 probe "en:redo-K032-repick" \
  STAGE_DIR="$STAGE" PHASES=en SKIP_BUILD=1 REDO_ROWS="K032" MULTI_COMMANDS="edit.unlink"

JOB_TIMEOUT=1200 probe "ctxmenu:toolbar-surfaces-restyled" \
  STAGE_DIR="$STAGE" PHASES=ctxmenu SKIP_BUILD=1 REDO_CTX="toolbar-rail,toolbar-rail-multi"

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
