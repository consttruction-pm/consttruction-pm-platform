#!/usr/bin/env bash
# Whole-backend suite for the native-assistant witness unit, run as ten resumable chunks whose union is the
# reported result, pinned to one head.
#
# Why chunks: this host (2C/4T, 7.9 GB) SIGKills a single long pytest process before a ~9.1k-test sweep
# finishes, and a killed run has no trustworthy total. Why the partition proof: adding chunk tallies is only
# honest if the chunks are an exact partition, so the script proves (a) the chunk file lists concatenate
# byte-identically to the repository's own list, and (b) at node-id level that collecting over the chunk
# lists names exactly the tests that collecting over the whole tree names.
#
# Why the wait: another line runs python legs on this box, and two heavy pytest processes sharing the RAM
# window manufacture reds that belong to neither line. Each chunk therefore starts only when no foreign
# pytest process is alive and enough memory is free.
#
# Controls, run separately and recorded in suite.log:
#   WITHHELD=<a test file>  makes the partition proof refuse instead of passing (proves it can fail).
#   HEAD=<sha>              refuses to run if the working head moved away from the stamped one.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
TOOLS="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools"
WITHHELD="${WITHHELD:-}"
# The withhold control gets its own work directory: the head-pinned collect cache is keyed by the file list,
# and reusing the real run's cache would make the control read as a pass.
WORK="$BUNDLE/suite${WITHHELD:+-control}"
LOG="$WORK/suite.log"
HEADPIN="${HEAD:-}"
WITHHELD="${WITHHELD:-}"
CHUNK="${CHUNK:-91}"
# 2.0 GB was the threshold earlier in the day; the owner's own Chrome (25 live processes) plus six preview
# servers from another line now leave ~1.5 GB, and waiting for 2.0 would never grant. A chunk that dies of
# starvation is reported as a host event and retried, never counted as a verdict.
NEED_FREE_GB="${NEED_FREE_GB:-1.5}"
MAX_WAIT_ROUNDS="${MAX_WAIT_ROUNDS:-120}"
cd "$ROOT" || exit 70
mkdir -p "$WORK/logs" "$WORK/markers" "$WORK/lists"
export PYTHONPATH="$ROOT/src"
ACTUAL_HEAD=$(git rev-parse HEAD)
if [ -n "$HEADPIN" ] && [ "$HEADPIN" != "$ACTUAL_HEAD" ]; then
  echo "HEAD_REFUSED pinned=$HEADPIN actual=$ACTUAL_HEAD" | tee -a "$LOG"
  exit 64
fi

host_readout() {
  powershell -NoProfile -ExecutionPolicy Bypass -Command \
    '$os=Get-CimInstance Win32_OperatingSystem; "FREE_GB={0:N2}" -f ($os.FreePhysicalMemory/1MB)' 2>/dev/null | tr -d '\r'
}
foreign_pytest() {
  powershell -NoProfile -ExecutionPolicy Bypass -File "$TOOLS/foreign-pytest-count.ps1" 2>/dev/null | tr -d '\r[:space:]'
}
wait_free() {
  local label="$1" r fp free
  for r in $(seq 1 "$MAX_WAIT_ROUNDS"); do
    fp=$(foreign_pytest); free=$(host_readout)
    if [ "${fp:-1}" = "0" ] && awk -v f="${free#FREE_GB=}" -v k="$NEED_FREE_GB" 'BEGIN{print (f+0>=k+0)?"yes":"no"}' | grep -q yes; then
      echo "  grant=$label $free foreign_pytest=0 $(date -u +%FT%TZ)" >> "$LOG"
      return 0
    fi
    echo "  wait=$label $free foreign_pytest=${fp:-unknown} round=$r $(date -u +%FT%TZ)" >> "$LOG"
    sleep 30
  done
  return 1
}

# --- 1. the repository's own file list ------------------------------------------------------------------
find tests -type f -name 'test_*.py' | LC_ALL=C sort > "$WORK/lists/all.txt"
if [ -n "$WITHHELD" ]; then
  grep -v -F -x "$WITHHELD" "$WORK/lists/all.txt" > "$WORK/lists/all.withheld.txt"
  mv "$WORK/lists/all.withheld.txt" "$WORK/lists/all.txt"
fi
TOTAL=$(wc -l < "$WORK/lists/all.txt")
DUPES=$(LC_ALL=C sort "$WORK/lists/all.txt" | uniq -d | wc -l)
rm -f "$WORK"/lists/chunk-* "$WORK"/lists/collect-chunk-* 2>/dev/null
: > "$WORK/lists/chunk-index.txt"
split -l "$CHUNK" -d -a 2 "$WORK/lists/all.txt" "$WORK/lists/chunk-"
NCHUNK=$(find "$WORK/lists" -maxdepth 1 -name 'chunk-[0-9][0-9]' -type f | wc -l)
CHUNKFILESUM=$(cat "$WORK"/lists/chunk-[0-9][0-9] | wc -l)
cmp -s <(cat "$WORK"/lists/chunk-[0-9][0-9]) "$WORK/lists/all.txt" && PART=0 || PART=1
{ echo "suite_preamble=$(date -u +%FT%TZ) head=$ACTUAL_HEAD files=$TOTAL chunk=$CHUNK chunks=$NCHUNK"
  echo "chunk_file_sum=$CHUNKFILESUM partition_cmp=$PART dupes=$DUPES withheld=${WITHHELD:-none}"
  echo "PYTHONPATH=$ROOT/src code_dirty=$(git status --porcelain -- src tests apps pyproject.toml | wc -l)"
  echo "host=$(host_readout)"; } >> "$LOG"
if [ "$PART" -ne 0 ] || [ "$DUPES" -ne 0 ] || [ "$CHUNKFILESUM" -ne "$TOTAL" ]; then
  echo "PARTITION_REFUSED cmp=$PART dupes=$DUPES sum=$CHUNKFILESUM total=$TOTAL" | tee -a "$LOG"
  exit 65
fi

# --- 2. node-id equivalence between the chunk lists and the whole tree ----------------------------------
IDS="$WORK/lists/ids-from-chunks.txt"
: > "$IDS"
COLLECT_BAD=0
for list in "$WORK"/lists/chunk-[0-9][0-9]; do
  cidx=$(basename "$list" | sed 's/^chunk-//')
  if [ -f "$WORK/lists/collect-$cidx.ids" ] && [ "$(head -1 "$WORK/lists/collect-$cidx.ids")" = "head=$ACTUAL_HEAD" ]; then
    tail -n +2 "$WORK/lists/collect-$cidx.ids" >> "$IDS"
    echo "collect_chunk=$cidx REUSED_HEAD_PINNED" >> "$LOG"
    continue
  fi
  wait_free "collect-$cidx" || { echo "INSTRUMENT_REFUSED wait collect-$cidx" | tee -a "$LOG"; exit 67; }
  py -3.13 -m pytest -q -p no:cacheprovider --collect-only $(tr '\n' ' ' < "$list") \
    > "$WORK/logs/collect-chunk-$cidx.txt" 2>&1
  ccode=$?
  { echo "head=$ACTUAL_HEAD"; LC_ALL=C grep -E '^(tests|src)/' "$WORK/logs/collect-chunk-$cidx.txt" | LC_ALL=C grep '::'; } \
    > "$WORK/lists/collect-$cidx.ids"
  cids=$(( $(wc -l < "$WORK/lists/collect-$cidx.ids") - 1 ))
  echo "collect_chunk=$cidx exit=$ccode ids=$cids" >> "$LOG"
  [ "$ccode" -ne 0 ] && COLLECT_BAD=$((COLLECT_BAD + 1))
  [ "$cids" -eq 0 ] && COLLECT_BAD=$((COLLECT_BAD + 1)) && echo "collect_chunk=$cidx EMPTY_OUTPUT_IS_A_REFUSAL" >> "$LOG"
  tail -n +2 "$WORK/lists/collect-$cidx.ids" >> "$IDS"
done
LC_ALL=C sort -u -o "$IDS" "$IDS"
wait_free "collect-tree" || { echo "INSTRUMENT_REFUSED wait collect-tree" | tee -a "$LOG"; exit 67; }
py -3.13 -m pytest -q -p no:cacheprovider --collect-only tests > "$WORK/logs/collect-tree.txt" 2>&1
TREE_COLLECT_EXIT=$?
LC_ALL=C grep -E '^(tests|src)/' "$WORK/logs/collect-tree.txt" | LC_ALL=C grep '::' | LC_ALL=C sort -u \
  > "$WORK/lists/ids-from-tree.txt"
IDS_CHUNKS=$(wc -l < "$IDS")
IDS_TREE=$(wc -l < "$WORK/lists/ids-from-tree.txt")
cmp -s "$IDS" "$WORK/lists/ids-from-tree.txt" && IDPART=0 || IDPART=1
echo "id_partition=$(date -u +%FT%TZ) ids_from_chunks=$IDS_CHUNKS ids_from_tree=$IDS_TREE id_cmp=$IDPART collect_bad=$COLLECT_BAD tree_collect_exit=$TREE_COLLECT_EXIT" >> "$LOG"
if [ "$IDS_CHUNKS" -eq 0 ] || [ "$COLLECT_BAD" -ne 0 ] || [ "$TREE_COLLECT_EXIT" -ne 0 ]; then
  echo "INSTRUMENT_REFUSED collect_bad=$COLLECT_BAD ids_from_chunks=$IDS_CHUNKS tree_collect_exit=$TREE_COLLECT_EXIT" | tee -a "$LOG"
  exit 67
fi
if [ "$IDPART" -ne 0 ]; then
  echo "ID_PARTITION_REFUSED only_in_chunks=$(comm -23 "$IDS" "$WORK/lists/ids-from-tree.txt" | wc -l) only_in_tree=$(comm -13 "$IDS" "$WORK/lists/ids-from-tree.txt" | wc -l)" | tee -a "$LOG"
  comm -3 "$IDS" "$WORK/lists/ids-from-tree.txt" | head -5 >> "$LOG"
  echo "ID_PARTITION_REFUSED"
  exit 66
fi

# --- 3. the run itself, resumable -----------------------------------------------------------------------
START=$(date +%s)
FAILED=0
i=0
for list in "$WORK"/lists/chunk-[0-9][0-9]; do
  idx=$(basename "$list" | sed 's/^chunk-//')
  i=$((i + 1))
  if [ -f "$WORK/markers/chunk-$idx.done" ]; then
    echo "chunk=$idx SKIPPED_ALREADY" >> "$LOG"
    continue
  fi
  if [ "$(git rev-parse HEAD)" != "$ACTUAL_HEAD" ]; then
    echo "HEAD_MOVED mid-run: $(git rev-parse HEAD) != $ACTUAL_HEAD, stopping before chunk $idx" | tee -a "$LOG"
    FAILED=2
    break
  fi
  wait_free "chunk-$idx" || { echo "INSTRUMENT_REFUSED wait chunk-$idx" | tee -a "$LOG"; FAILED=2; break; }
  n=$(wc -l < "$list")
  echo "chunk=$idx/$NCHUNK files=$n pct=$(( i * 100 / NCHUNK ))% elapsed=$(( $(date +%s) - START ))s -> $(date -u +%FT%TZ)" >> "$LOG"
  attempt=1
  while [ "$attempt" -le 3 ]; do
    py -3.13 -m pytest -q -p no:cacheprovider $(tr '\n' ' ' < "$list") > "$WORK/logs/chunk-$idx-$attempt.txt" 2>&1
    code=$?
    echo "chunk=${idx}_try${attempt}_exit=$code" >> "$LOG"
    if grep -qE "[0-9]+ (passed|failed|skipped|error)" "$WORK/logs/chunk-$idx-$attempt.txt"; then
      cp "$WORK/logs/chunk-$idx-$attempt.txt" "$WORK/logs/chunk-$idx.txt"
      break
    fi
    # No summary line at all means the process died before reporting, which is a host event and not a
    # verdict; it must never be added to the tally as either green or red.
    echo "chunk=$idx attempt=$attempt NO_SUMMARY_LINE (starvation, not a result) $(tail -1 "$WORK/logs/chunk-$idx-$attempt.txt" | tr -d '\r') $(host_readout)" >> "$LOG"
    attempt=$((attempt + 1))
    sleep 20
  done
  if [ "$code" -ne 0 ]; then
    FAILED=1
    echo "SUITE_RED_AT_CHUNK=$idx exit=$code; the red chunk log is logs/chunk-$idx.txt" >> "$LOG"
    break
  fi
  grep -E "passed|failed|error" "$WORK/logs/chunk-$idx.txt" | tail -2 >> "$LOG"
  echo done > "$WORK/markers/chunk-$idx.done"
done

echo "suite_end=$(date -u +%FT%TZ) total_elapsed=$(( $(date +%s) - START ))s failed=$FAILED" >> "$LOG"
echo "SUITE_FINISHED failed=$FAILED head=$ACTUAL_HEAD" | tee -a "$LOG"
[ "$FAILED" -eq 0 ] && echo done > "$WORK/suite.done"
exit "$FAILED"
