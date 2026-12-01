#!/usr/bin/env bash
# Stage 1 classification re-run: one FRESH preview runtime per spec.
#
# The first suite pass reused a single long-lived server, so specs that write
# inherited each other's state (revision conflicts, inflated row counts, extra
# saved layouts). This runner removes that variable: every spec gets its own
# temporary SQLite database started with --reset, exactly like the repository's
# own startManagedRuntime(). No product or test file is modified.
set -u

REPO="C:/Users/SAAM FF/Documents/Qoder/2026-12-01/23d99f44/repo"
WORK="C:/Users/SAAM FF/Documents/Qoder/2026-12-01/23d99f44"
RUNDIR="$WORK/e2e-isolated"
SUMMARY="$RUNDIR/summary-isolated.tsv"
mkdir -p "$RUNDIR/logs" "$RUNDIR/db"

export PYTHONPATH="$REPO/src"
export CUBI_EVIDENCE_DATE="audit-2026-12-01-qoder-iso"
export CUBI_TESTED_CODE_SHA="c7d356ee0a2d6d6ff6232a145c11da17a0a71d02"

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
