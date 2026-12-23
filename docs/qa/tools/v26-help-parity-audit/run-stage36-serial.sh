#!/usr/bin/env bash
# Stage 36 serial browser work for the Engineering V26 audit.
#
# One browser-driven job at a time (~3.2 GiB free; two Chromes make CDP return
# "DevTools socket closed").
#
# What this run proves, in order:
#  1. the four toolbar surfaces re-measured with the caption channel that an icon rail
#     actually renders - workspace-toolbar-view.ts:104 emits the caption span only when
#     family.style !== "icon", so a rename in an icon rail is carried by aria-label and the
#     previous textContent channel could never move. That is why Rename/Apply and Reset
#     read "clicked but no observable effect" in stage35 (2 FAILED + 3 PARTIAL rows).
#  2. ENG-KEY-K032 (Alt-E, V / Unlink Activities) under a real multi-row selection: the
#     row is gated on caps.hasMultiSelection, which the grid only widens on a Shift click
#     (workspace-view.ts:1764), so ensureRowSelection(true) now shift-clicks a second row.
#
# The en artifact copied in below is de-duplicated to one measurement per sequence (the
# newest), so the stage35 file's stale duplicates cannot be read as the verdict.
#
# Evidence: repo/apps/web/e2e/artifacts/stage36/, logs next to this script in logs/.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage36-serial.log"
STAGE="stage36"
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
[ -f "$ART/context-menus.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage35/context-menus.json" "$ART/context-menus.json"
[ -f "$ART/assign-cascade.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage35/assign-cascade.json" "$ART/assign-cascade.json"

# Carried + de-duplicated cascade file: one measurement per sequence, the newest kept.
if [ ! -f "$ART/en-cascades.json" ]; then
  node -e "
    const fs=require('fs');
    const src='$REPO/apps/web/e2e/artifacts/stage35/en-cascades.json';
    const out=JSON.parse(fs.readFileSync(src,'utf8'));
    const keepLast=(list)=>{const m=new Map();for(const c of list){m.set(String(c.sequence??JSON.stringify(c.row))+ '|' + String(c.row??''), c);}return [...m.values()];};
    const bySeq=new Map();
    for(const c of (out.cascades??[])) bySeq.set(String(c.sequence), c);
    out.cascades=[...bySeq.values()];
    out.cascades_by_letter=keepLast(out.cascades_by_letter??[]);
    out.dedup_note='Stage36 carry: stage35 appended each forced re-measurement beside the measurement it replaced; this file keeps one entry per sequence (the newest) so no stale reading can be scored.';
    fs.writeFileSync('$ART/en-cascades.json', JSON.stringify(out,null,2)+'\n');
    console.log('carried en-cascades: cascades='+out.cascades.length+' by_letter='+out.cascades_by_letter.length);
  " >> "$LOG" 2>&1
fi

JOB_TIMEOUT=1900 probe "ctxmenu:redo-toolbar-surfaces-captions" \
  STAGE_DIR="$STAGE" PHASES=ctxmenu SKIP_BUILD=1 \
  REDO_CTX="toolbar-rail,toolbar-rail-multi,toolbar-family,toolbar-dock"

JOB_TIMEOUT=900 probe "en:redo-K032-multi-selection" \
  STAGE_DIR="$STAGE" PHASES=en SKIP_BUILD=1 REDO_ROWS="K032" MULTI_COMMANDS="edit.unlink,edit.link"

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
