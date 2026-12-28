#!/usr/bin/env bash
# Stage 47: KB-04's cascade re-stage for the keyboard register.
#
# Why this run exists. KB-03 made the register name the head behind every dump (item 3), and that
# exposed what the artefact had been carrying quietly: 103 of its 114 hot-key rows cite
# stage41/en-cascades.json, whose runtime.json records gitHead 203ea5cfa - a build that predates
# 9fd321013, the commit that shipped the Help/Online-Help menu row KB-03 had to re-earn K136 for.
# Those rows are graded evidence, not stale evidence, only as long as nothing on the menu surface
# moved. This run takes the whole English cascade sweep again against the current head so the
# cascade family rests on the same build the chord family (stage44) already does.
#
# Deliberately unseeded. stage41's dump is NOT copied in and REDO_ROWS is NOT set: runEnPhase()
# keeps `cascades_by_letter` across a re-stage, so a seeded run would leave eleven rows' old
# measurements inside a file the register then cites as fresh. Sweeping from an empty file means
# every row in stage47/en-cascades.json was measured on stage47/runtime.json's gitHead.
#
# One browser-driven job at a time: the harness boots its own isolated preview runtime (fresh
# SQLite, own port) and rebuilds apps/web first, because the page loads dist/web/src/main.bundle.js
# and a stale bundle scores a shipped fix as still missing.
#
# Attempt 3 re-runs with PHASES=en,assign because the probe's cascade grading changed (see
# probe-v2.mjs: a letter needs a row of its own before an execution is credited to it). Attempt 2's
# stage47/en-cascades.json came from the unfixed instrument, so it cannot be the evidence a PR
# ships; and the assign phase is the one that runs with the selection precondition, which is what
# the three-key Alt-E, I, * rows are graded on - leaving it on an older dump would recreate, one
# family down, the staleness KB-04 exists to remove.
#
# Attempt 1 died at the boot gate, and the cause is a timing budget, not the product. The sweep
# reached "starting isolated preview runtime" and then FATAL PREVIEW_DID_NOT_START: fetch failed
# with a 0-byte preview-server.log: startManagedRuntime() polls /preview/health for a fixed 60s
# (waitForHttp in apps/web/e2e/preview-e2e.mjs) while the child had not exited, so python was still
# working. Measured on the same worktree with the same command line and an idle host, that boot
# answers in 37.1s cold-cache, and the cold start compiles src/**/__pycache__ for the first time
# behind the 415s tsc+esbuild spike that precedes it - which is how it crossed 60s. Two consequences
# are recorded rather than hidden: the bundle for 19dfd040b was already built and marker-verified
# (build.json: 415s, 6721684 bytes, edit.assign/tools.monitor-thresholds/project.thresholds), so
# SKIP_BUILD=1 is honoured here to boot on a quiet host instead of racing the same spike again;
# runtime.json still pins the measurement with gitHead plus the bundle's mtime and byte count. The
# fixed 60s budget itself is a harness finding (WB-04 candidate), deliberately not folded into this
# cascade re-stage's PR.
#
# Attempts 4-6 are the scoped re-probe of the four rows the first full sweep graded against a blind
# instrument (K028, K053, K056, K059), with SKIP_BUILD=1 so the bundle stays the one build.json
# pins. Each attempt paid for a harness defect found on the way, and each defect is fixed rather
# than worked around:
#   attempt 4 - REDO_ROWS kept the loaded file's admin persona for the planner item dumps and dropped
#     no items, so the redo re-read nothing; fixed in runEnPhase() by deriving the personas from the
#     redo rows' own menus. It then died on "PHASE_ERROR en: Error: WAIT_TIMEOUT: baseline reset"
#     after K055, which is a blind 20s poll that says nothing about the row about to be measured.
#   attempt 5 - died instantly with FATAL PAGE_EVALUATION_FAILED: the new details-tab selector used
#     \" inside a page.evaluate template, so Node handed the browser an unescaped double quote.
#     Fixed with a single-quoted selector; docs/qa/tools/v26-help-parity-audit is checked for the
#     same class by resolving every evaluate body the way Node does before parsing it.
#   attempt 6 - K028 and K053 came back measured (K028: nested=NESTED_BOUND_DISABLED with
#     activation detail-tab:general->codes, so the row does execute; K053: executes the same
#     view.bottom-details effect as K042, which is the shared-letter finding, not a Hint Help
#     behaviour). It then hit the baseline-reset stall again, this time with the page and window
#     payload in the message: #cp-activity-grid present, schedule tab active, 7 tbody rows, none of
#     them activities. Attempt 7 adds the row-level diagnostic (gridDiag) and a 45s final poll.
# Evidence: repo/apps/web/e2e/artifacts/stage47/, log in logs/stage47-serial.log.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Same resolution as the stage 34-42 runners: four levels below this file is the checkout root, and
# an explicit CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage47-serial.log"
STAGE="stage47"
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

mkdir -p "$ART"
await_idle
echo "=== $(date +%H:%M:%S) ${PHASES:-en,assign}:full-sweep busy=$(count_busy) SKIP_BUILD=${SKIP_BUILD:-0} ===" >> "$LOG"
# The full English sweep costs a fresh build plus 114 hot-key plans, so the timeout is the whole
# window rather than stage41's 900 seconds (that job re-measured one row).
(cd "$REPO" && env STAGE_DIR="$STAGE" PHASES="${PHASES:-en,assign}" SKIP_BUILD="${SKIP_BUILD:-0}" timeout "${JOB_TIMEOUT:-5400}" \
  node docs/qa/tools/v26-help-parity-audit/probe-v2.mjs) >> "$LOG" 2>&1
echo "    ${PHASES:-en,assign}:full-sweep exit=$?" >> "$LOG"
echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
