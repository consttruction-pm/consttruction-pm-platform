#!/usr/bin/env bash
# Stage 1 classification re-run: one FRESH preview runtime per spec.
#
# The first suite pass reused a single long-lived server, so specs that write
# inherited each other's state (revision conflicts, inflated row counts, extra
# saved layouts). This runner removes that variable: every spec gets its own
# temporary SQLite database started with --reset, exactly like the repository's
# own startManagedRuntime(). No product or test file is modified.
set -u

# Was: REPO and WORK named one Windows host's session-scratch checkout and its parent. REPO is four levels up
# from this file; WORK only ever held the run's own outputs, so it lands in the host temp unless CUBI_WORK says
# otherwise.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
WORK="${CUBI_WORK:-/tmp/line3-parity-audit}"
RUNDIR="$WORK/e2e-isolated"
SUMMARY="$RUNDIR/summary-isolated.tsv"
mkdir -p "$RUNDIR/logs" "$RUNDIR/db"

export PYTHONPATH="$REPO/src"
export CUBI_EVIDENCE_DATE="audit-2026-12-01-qoder-iso"
# The SHA has to be the code the run actually executed. The literal that used to sit here
# (c7d356ee..., the pre-audit main) stayed behind after the audit commits, so an isolated run on
# the audit branch recorded evidence against the wrong build. Read it from the worktree; an
# explicit CUBI_TESTED_CODE_SHA in the environment still wins.
export CUBI_TESTED_CODE_SHA="${CUBI_TESTED_CODE_SHA:-$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)}"

cleanup_headless() {
  powershell -NoProfile -Command "
    Get-CimInstance Win32_Process | Where-Object {
      \$_.Name -eq 'chrome.exe' -and \$_.CommandLine -like '*headless=new*'
    } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
  sleep 2
}

LIST="${1:-$RUNDIR/specs.txt}"
PORT_BASE="${PORT_BASE:-4500}"
PER_SPEC_TIMEOUT="${PER_SPEC_TIMEOUT:-240}"

[ -f "$SUMMARY" ] || echo -e "spec\tstatus\texit\tseconds\tdetail" > "$SUMMARY"

index=0
while IFS= read -r name; do
  [ -z "$name" ] && continue
  if grep -q "^$name	" "$SUMMARY"; then
    echo "skip $name (already recorded)"
    continue
  fi
  spec="$REPO/apps/web/e2e/$name.mjs"
  if [ ! -f "$spec" ]; then
    echo -e "$name\tNOT_TESTED\t-\t0\tspec file missing" >> "$SUMMARY"
    continue
  fi
  index=$((index + 1))
  port=$((PORT_BASE + index))
  db="$RUNDIR/db/$name.sqlite3"
  rm -f "$db"
  log="$RUNDIR/logs/$name.log"

  (cd "$REPO" && py -3 -m construction_pm.preview --web-root apps/web --database "$db" --port "$port" --host 127.0.0.1 --reset) > "$RUNDIR/logs/$name.server.log" 2>&1 &
  server_pid=$!

  up=0
  for _ in $(seq 1 60); do
    if curl -s -o /dev/null "http://127.0.0.1:$port/preview/health"; then up=1; break; fi
    sleep 1
  done
  if [ "$up" -ne 1 ]; then
    kill "$server_pid" 2>/dev/null
    echo -e "$name\tBLOCKED\t-\t0\tpreview runtime did not start on port $port" >> "$SUMMARY"
    echo "  $name BLOCKED (runtime)"
    continue
  fi

  start=$(date +%s)
  (cd "$REPO/apps/web" && CUBI_PREVIEW_URL="http://127.0.0.1:$port" timeout "$PER_SPEC_TIMEOUT" node "e2e/$name.mjs") > "$log" 2>&1
  code=$?
  secs=$(( $(date +%s) - start ))
  kill "$server_pid" 2>/dev/null
  wait "$server_pid" 2>/dev/null
  cleanup_headless
  rm -f "$db"

  if [ "$code" -eq 0 ]; then status=PASS
  elif [ "$code" -eq 124 ]; then status=TIMEOUT
  else status=FAIL; fi
  detail=$(grep -Eo "(ASSERTION_FAILED|WAIT_TIMEOUT|E2E FAILED|ERROR)[^\"]*" "$log" | tail -1 | tr -d '\r' | cut -c1-160)
  echo -e "$name\t$status\t$code\t$secs\t$detail" >> "$SUMMARY"
  echo "  $name $status ${secs}s $detail"
done < "$LIST"

echo "ISOLATED RUN COMPLETE"
