#!/usr/bin/env bash
# Stage 34 serial browser work for the Engineering V26 audit.
#
# Hard rule (see run-probe-serial.sh): never two Chrome-driven jobs at once. The
# host has ~3.2 GiB free and concurrent headless Chromes make CDP return
# "DevTools socket closed", which is what aborted the earlier sweeps.
#
# What this run proves, in order:
#  1. the Edit > Assign children (K025-K030) under a precondition the probe can no
#     longer lose - ensureRowSelection now activates the grid's own window first, so
#     a row clicked in a background window cannot masquerade as a selection;
#  2. the bilingual shortcut-search passes after the index widening in
#     workspace-desktop-shell.ts (both locale labels, the command id and the chord);
#  3. the repository's own context-menu specs, which had never been executed
#     (context-menus-v26.mjs) or had not been re-run since the submenu-parent fix
#     (register-context-menus-v26.mjs).
#
# Evidence: repo/apps/web/e2e/artifacts/stage34/ and the spec dirs under
# repo/apps/web/e2e/artifacts/, logs next to this script in logs/.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Was a hardcoded checkout under one Windows user's session-scratch directory, which no other host has. This
# file sits four levels below the checkout root, so the driver resolves its own repo instead; an explicit
# CUBI_REPO still wins.
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
LOGDIR="$HERE/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/stage34-serial.log"
STAGE="stage34"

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

# ---------------------------------------------------------------- probe phases
probe() {
  local label="$1"; shift
  await_idle
  echo "=== $(date +%H:%M:%S) ${label} busy=$(count_busy) ===" >> "$LOG"
  (cd "$REPO" && env "$@" timeout "${JOB_TIMEOUT:-900}" node docs/qa/tools/v26-help-parity-audit/probe-v2.mjs) >> "$LOG" 2>&1
  echo "    ${label} exit=$?" >> "$LOG"
  cleanup
}

# 1 - the six Edit > Assign children, re-measured with the corrected precondition.
#     stage33's cascade file is copied in so the rows that were measured honestly are
#     carried forward instead of re-probed (the probe resumes from the stage file).
mkdir -p "$REPO/apps/web/e2e/artifacts/$STAGE"
[ -f "$REPO/apps/web/e2e/artifacts/$STAGE/en-cascades.json" ] || \
  cp "$REPO/apps/web/e2e/artifacts/stage33/en-cascades.json" "$REPO/apps/web/e2e/artifacts/$STAGE/en-cascades.json"
[ -f "$REPO/apps/web/e2e/artifacts/$STAGE/assign-cascade.json" ] || \
  cp "$REPO/apps/web/e2e/artifacts/stage33/assign-cascade.json" "$REPO/apps/web/e2e/artifacts/$STAGE/assign-cascade.json"

JOB_TIMEOUT=1200 probe "en:redo-K025-K030" \
  STAGE_DIR="$STAGE" PHASES=en SKIP_BUILD=1 \
  REDO_ROWS="K025,K026,K027,K028,K029,K030"

# 2 - bilingual search, all four locale passes. No DONE markers are copied into the
#     new stage, so every query is measured against the current bundle.
for spec in "default 1" "default 2" "en 1" "en 2" "en-reload 1" "en-reload 2" "fa-reload 1" "fa-reload 2"; do
  set -- $spec
  JOB_TIMEOUT=420 probe "search:$1:c$2" STAGE_DIR="$STAGE" PHASES=search PASS="$1" CHUNK="$2" SKIP_BUILD=1
done

# ---------------------------------------------------------- repository e2e specs
run_spec() {
  local name="$1"; local port="$2"
  await_idle
  local db="$HERE/$name-stage34.sqlite3"
  rm -f "$db"
  echo "=== $(date +%H:%M:%S) spec:$name ===" >> "$LOG"
  (cd "$REPO" && py -3 -m construction_pm.preview --web-root apps/web --database "$db" --port "$port" --host 127.0.0.1 --reset) \
    >> "$LOGDIR/stage34-$name.server.log" 2>&1 &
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
  (cd "$REPO/apps/web" && CUBI_PREVIEW_URL="http://127.0.0.1:$port" timeout 420 node "e2e/$name.mjs") \
    >> "$LOGDIR/stage34-$name.log" 2>&1
  echo "    spec:$name exit=$?" >> "$LOG"
  kill "$server_pid" 2>/dev/null
  wait "$server_pid" 2>/dev/null
  cleanup
  rm -f "$db"
}

run_spec context-menus-v26 4711
run_spec register-context-menus-v26 4712

echo "=== $(date +%H:%M:%S) FINISHED ===" >> "$LOG"
ls "$REPO/apps/web/e2e/artifacts/$STAGE" >> "$LOG" 2>&1
cleanup
