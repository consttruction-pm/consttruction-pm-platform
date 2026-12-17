#!/usr/bin/env bash
# Wait for the ten-chunk gate to finish, then run the two cheap post-gate instruments on the gate head.
#
# It deliberately stops after the partition control: the witness trio commits a change, so it must be
# launched by hand once the tally and the refusal are read. The grant condition is the same one the gate
# uses (no foreign pytest process plus free RAM) so the control never overlaps a running chunk, and the
# wait is bounded: past the deadline this script reports WAIT_EXPIRED instead of starting load anyway.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
TOOLS="$BUNDLE/tools"
WORK="$BUNDLE/suite"
LOGS="$ROOT/logs"
SUITE="$WORK/suite.log"
OUT="$LOGS/postgate-1.log"
MAX_ROUNDS="${MAX_ROUNDS:-160}"   # 160 * 30 s = 80 min
NEED_FREE_GB="${NEED_FREE_GB:-2.2}"
cd "$ROOT" || exit 70

say() { echo "$@" | tee -a "$OUT"; }
: > "$OUT"
say "postgate start $(date -u +%FT%TZ) gate_head=$(git rev-parse HEAD)"

for r in $(seq 1 "$MAX_ROUNDS"); do
  if grep -aqE "SUITE_FINISHED" "$SUITE" 2>/dev/null; then
    say "gate_marker_found round=$r $(grep -aE "SUITE_FINISHED" "$SUITE" | tail -n 1 | tr -d '\r')"
    break
  fi
  if [ "$r" = "1" ] || [ $((r % 10)) = "0" ]; then
    say "  wait_gate $(tail -n 1 "$SUITE" | tr -d '\r' | cut -c1-90) round=$r $(date -u +%FT%TZ)"
  fi
  sleep 30
done
grep -aqE "SUITE_FINISHED" "$SUITE" || { echo "WAIT_EXPIRED no SUITE_FINISHED after $MAX_ROUNDS rounds" >> "$OUT"; exit 67; }

# The gate writes the marker before its own process tears down; require the interpreter to be gone so no
# two heavy python passes share the box.
for r in $(seq 1 40); do
  fp=$(powershell -NoProfile -ExecutionPolicy Bypass -File "$TOOLS/foreign-pytest-count.ps1" 2>/dev/null | tr -d '\r[:space:]')
  free=$(powershell -NoProfile -ExecutionPolicy Bypass -Command '$os=Get-CimInstance Win32_OperatingSystem; "FREE_GB={0:N2}" -f ($os.FreePhysicalMemory/1MB)' 2>/dev/null | tr -d '\r')
  if [ "${fp:-1}" = "0" ] && awk -v f="${free#FREE_GB=}" -v k="$NEED_FREE_GB" 'BEGIN{print (f+0>=k+0)?"yes":"no"}' | grep -q yes; then
    say "grant=postgate $free foreign_pytest=0 $(date -u +%FT%TZ)"
    break
  fi
  say "  wait_resource $free foreign_pytest=${fp:-unknown} round=$r $(date -u +%FT%TZ)"
  sleep 20
done

say "--- tally (recomputed from chunk transcripts, not from the runner's aggregate line) ---"
node "$TOOLS/assistant-suite-sum.mjs" "$WORK" > "$LOGS/suite-sum-H2.log" 2>&1
say "tally_exit=$? log=logs/suite-sum-H2.log"
tail -n 22 "$LOGS/suite-sum-H2.log" | tr -d '\r' | sed 's/^/  /' >> "$OUT"

say "--- withhold control: the partition proof must refuse, not pass ---"
HEAD="$(git rev-parse HEAD)" WITHHELD=tests/test_ai_workbench_http.py \
  bash "$TOOLS/assistant-suite-chunks.sh" > "$LOGS/partition-control-H2.log" 2>&1
say "control_exit=$? log=logs/partition-control-H2.log"
grep -aE "ID_PARTITION_REFUSED|id_partition=|INSTRUMENT_REFUSED|SUITE_FINISHED|chunk_file_sum=" "$LOGS/partition-control-H2.log" \
  | tail -n 8 | tr -d '\r' | sed 's/^/  /' >> "$OUT"
say "postgate done $(date -u +%FT%TZ)"
