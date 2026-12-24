#!/usr/bin/env bash
# Stage 35 serial browser work for the Engineering V26 audit.
#
# One browser-driven job at a time (~3.2 GiB free; two Chromes make CDP return
# "DevTools socket closed", which aborted the earlier sweeps).
#
# What this run proves, in order:
#  1. the three two-key Edit rows still recorded PARTIAL as STATE_GATED_DISABLED
#     (K018 Cut, K031 Link, K032 Unlink) under the corrected selection precondition -
#     ensureRowSelection now activates the grid's own window before it trusts a row;
#  2. the four toolbar surfaces re-measured with the dirty configuration inside the
#     Reset rows' own window (dirtyToolbarForReset) and with the lock icon and button
#     captions read as deltas (snap().layout.rail.lock_icon / labels);
#  3. three repository specs whose failures were test-side, now fixed and re-run:
#     context-menus-v26 (login without ?next could never reach /app),
#     toolbar-rails-v26 (right-rail list still held the enterprise family removed by
#     8235b8a / #2138) and toolbars-v26 (open CDP socket kept the process alive after
#     a PASS report).
#
# Evidence: repo/apps/web/e2e/artifacts/stage35/ and the spec dirs under it, logs next
# to this script in logs/.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage35-serial.log"
STAGE="stage35"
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
# Carried evidence: the probe resumes per row/surface, so only the rows named below are
# re-measured and everything already proven stays in the same stage file.
[ -f "$ART/en-cascades.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage34/en-cascades.json" "$ART/en-cascades.json"
[ -f "$ART/assign-cascade.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage33/assign-cascade.json" "$ART/assign-cascade.json"
[ -f "$ART/context-menus.json" ] || cp "$REPO/apps/web/e2e/artifacts/stage33/context-menus.json" "$ART/context-menus.json"

JOB_TIMEOUT=1200 probe "en:redo-K018-K031-K032" \
  STAGE_DIR="$STAGE" PHASES=en SKIP_BUILD=1 REDO_ROWS="K018,K031,K032"

JOB_TIMEOUT=1900 probe "ctxmenu:redo-toolbar-surfaces" \
  STAGE_DIR="$STAGE" PHASES=ctxmenu SKIP_BUILD=1 \
  REDO_CTX="toolbar-rail,toolbar-rail-multi,toolbar-family,toolbar-dock"

run_spec() {
  local name="$1"; local port="$2"
  await_idle
  local db="$HERE/$name-stage35.sqlite3"
  rm -f "$db"
  echo "=== $(date +%H:%M:%S) spec:$name ===" >> "$LOG"
  (cd "$REPO" && py -3 -m construction_pm.preview --web-root apps/web --database "$db" --port "$port" --host 127.0.0.1 --reset) \
    >> "$LOGDIR/stage35-$name.server.log" 2>&1 &
  local server_pid=$!
  local up=0
  for _ in $(seq 1 60); do
    curl -s -o /dev/null "http://127.0.0.1:$port/preview/health" && { up=1; break; }
    sleep 1
  done
  if [ "$up" -ne 1 ]; then
    kill "$server_pid" 2>/dev/null
    echo "    spec:$name BLOCKED (runtime did not start on $port)" >> "$LOG"
    cleanup
    return
  fi
  (cd "$REPO/apps/web" && CUBI_PREVIEW_URL="http://127.0.0.1:$port" timeout 600 node "e2e/$name.mjs") \
    >> "$LOGDIR/stage35-$name.log" 2>&1
  echo "    spec:$name exit=$?" >> "$LOG"
  kill "$server_pid" 2>/dev/null
  wait "$server_pid" 2>/dev/null
  cleanup
  rm -f "$db"
}

run_spec context-menus-v26 4721
run_spec toolbar-rails-v26 4722
run_spec toolbars-v26 4723

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$ART" >> "$LOG" 2>&1
cleanup
