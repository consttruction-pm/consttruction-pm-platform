#!/usr/bin/env bash
# The full python suite on the merge-9 tree, in resumable chunks, as its own partition.
#
# Why a fresh run and not a chunk carry: merge 8 was allowed to carry twenty chunks because src and tests hashed
# identically across it and a static scan found four files that could name main's paths. Merge 9 fails both premises
# on measurement, not on intuition (gates/tools005-merge9-checks.txt): the src tree moved bfde02ff04f0 -> e3a38759977e,
# tests moved f3c3c52c4538 -> f711e1a758b3, 113 of the 900 test files import a changed module directly (preview.runtime
# alone reaches 73), and main added two test files that are not in the 898-file partition at all. A carried chunk would
# be a tally from a tree whose python this merge demonstrably replaced.
#
# Why the partition proof runs again: the file list changed, so the chunks are regenerated rather than reused, and the
# script re-proves at node-id level that collecting over the chunk lists and collecting over tests/ name the same set.
# The 40-file chunk width is kept so the totals stay comparable with the merge-8 union line by line.
#
# Why the wait: another line on this host runs python legs too (its cluster answers on 5433), and two heavy pytest
# processes competing for the same RAM manufacture reds that belong to neither line.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
SRC="$BUNDLE/suite"
WORK="$BUNDLE/suite-merge9"
LOG="$WORK/suite.log"
CHUNK=40
PIN=d26ac06d3
cd "$ROOT" || exit 70
mkdir -p "$WORK/logs" "$WORK/markers" "$WORK/lists"
export PYTHONPATH=src
: > "$LOG"
HEADNOW=$(git rev-parse --short=9 HEAD)
SRC_NOW=$(git rev-parse HEAD:src); TESTS_NOW=$(git rev-parse HEAD:tests)
SRC_PIN=$(git rev-parse "$PIN:src"); TESTS_PIN=$(git rev-parse "$PIN:tests")
{
  echo "# merge-9 full python suite (fresh partition on the merged tree)"
  echo "head=$(git rev-parse HEAD)"
  echo "tree=$(git rev-parse HEAD^{tree})"
  echo "pin=$PIN head_now=$HEADNOW"
  echo "pin_basis=src and tests trees, not the commit: this suite measures python, and the legs beside it stamped"
  echo "  src=$SRC_PIN tests=$TESTS_PIN on $PIN. A docs-only commit above the merge keeps both, which is why the"
  echo "  transcript records src_identical=$([ "$SRC_NOW" = "$SRC_PIN" ] && echo yes || echo NO) tests_identical=$([ "$TESTS_NOW" = "$TESTS_PIN" ] && echo yes || echo NO)."
  echo "started=$(date -u +%FT%TZ)"
} >> "$LOG"
if [ "$SRC_NOW" != "$SRC_PIN" ] || [ "$TESTS_NOW" != "$TESTS_PIN" ]; then
  echo "PIN_REFUSED head=$HEADNOW src=$SRC_NOW tests=$TESTS_NOW expected src=$SRC_PIN tests=$TESTS_PIN — the python tree moved since the merge-9 gates were stamped" >> "$LOG"
  echo "PIN_REFUSED"; exit 65
fi
if ! git merge-base --is-ancestor "$PIN" HEAD; then
  echo "PIN_REFUSED $PIN is not an ancestor of $HEADNOW — a suite run must sit on top of the merge it measures" >> "$LOG"
  echo "PIN_REFUSED"; exit 65
fi

# --- 1. the repository's own file list on this tree ------------------------------------------------------
find tests -type f -name 'test_*.py' | LC_ALL=C sort > "$WORK/lists/all.txt"
TOTAL=$(wc -l < "$WORK/lists/all.txt")
OLD=$(wc -l < "$SRC/lists/all.txt")
DUPES=$(LC_ALL=C sort "$WORK/lists/all.txt" | uniq -d | wc -l)
: > "$WORK/lists/chunk-index.txt"
rm -f "$WORK"/lists/chunk-* 2>/dev/null
split -l "$CHUNK" -d -a 2 "$WORK/lists/all.txt" "$WORK/lists/chunk-"
NCHUNK=$(find "$WORK/lists" -maxdepth 1 -name 'chunk-*' -type f | wc -l)
CHUNKFILESUM=$(cat "$WORK"/lists/chunk-* | wc -l)
cat "$WORK"/lists/chunk-* > "$WORK/lists/rebuilt.txt"
cmp -s "$WORK/lists/rebuilt.txt" "$WORK/lists/all.txt" && PART=0 || PART=1
{
  echo "suite_preamble=$(date -u +%FT%TZ) files=$TOTAL chunk=$CHUNK chunks=$NCHUNK chunk_file_sum=$CHUNKFILESUM partition_cmp=$PART dupes=$DUPES"
  echo "partition_growth=from_${OLD}_to_${TOTAL} delta=$((TOTAL - OLD)) (main's two added test files)"
  comm -13 "$SRC/lists/all.txt" "$WORK/lists/all.txt" | sed 's/^/  new_in_partition /'
  comm -23 "$SRC/lists/all.txt" "$WORK/lists/all.txt" | sed 's/^/  gone_from_partition /'
} >> "$LOG"
if [ "$PART" -ne 0 ] || [ "$DUPES" -ne 0 ] || [ "$CHUNKFILESUM" -ne "$TOTAL" ]; then
  echo "PARTITION_REFUSED cmp=$PART dupes=$DUPES sum=$CHUNKFILESUM total=$TOTAL" >> "$LOG"
  echo "PARTITION_REFUSED"; exit 65
fi

wait_free () {
  local label="$1"
  while true; do
    local foreign
    foreign=$(powershell -NoProfile -ExecutionPolicy Bypass -File "$BUNDLE/tools/foreign-pytest-count.ps1" 2>/dev/null | tr -d '[:space:]')
    [ "${foreign:-1}" = "0" ] && break
    echo "wait=$label foreign_pytest=$foreign $(date -u +%FT%TZ)" >> "$LOG"
    sleep 60
  done
}

# --- 2. node-id equivalence between the new chunk lists and a whole-tree collection ----------------------
wait_free "collect-A"
IDS="$WORK/lists/ids-from-chunks.txt"
: > "$IDS"
COLLECT_BAD=0
for list in "$WORK"/lists/chunk-*; do
  cidx=$(basename "$list" | sed 's/^chunk-//')
  py -3 -m pytest -q --collect-only $(tr '\n' ' ' < "$list") \
    > "$WORK/logs/collect-chunk-$cidx.txt" 2>&1
  ccode=$?
  cids=$(LC_ALL=C grep -E '^(tests/|src/)' "$WORK/logs/collect-chunk-$cidx.txt" | LC_ALL=C grep -c '::')
  echo "collect_chunk=$cidx exit=$ccode ids=$cids" >> "$LOG"
  [ "$ccode" -ne 0 ] && COLLECT_BAD=$((COLLECT_BAD + 1))
  [ "$cids" -eq 0 ] && COLLECT_BAD=$((COLLECT_BAD + 1)) && echo "collect_chunk=$cidx EMPTY_OUTPUT_IS_A_REFUSAL" >> "$LOG"
  LC_ALL=C grep -E '^(tests/|src/)' "$WORK/logs/collect-chunk-$cidx.txt" | LC_ALL=C grep '::' >> "$IDS"
done
LC_ALL=C sort -u -o "$IDS" "$IDS"
wait_free "collect-B"
py -3 -m pytest -q --collect-only tests > "$WORK/logs/collect-tree.txt" 2>&1
TREE_COLLECT_EXIT=$?
LC_ALL=C grep -E '^(tests/|src/)' "$WORK/logs/collect-tree.txt" | LC_ALL=C grep '::' | LC_ALL=C sort -u > "$WORK/lists/ids-from-tree.txt"
IDS_CHUNKS=$(wc -l < "$WORK/lists/ids-from-chunks.txt")
IDS_TREE=$(wc -l < "$WORK/lists/ids-from-tree.txt")
cmp -s "$WORK/lists/ids-from-chunks.txt" "$WORK/lists/ids-from-tree.txt" && IDPART=0 || IDPART=1
# the merge-8 census is the comparison that matters: two added files must show as added ids, not as a silent shift.
# The 9674 is read from merge 8's own union line rather than typed, so this line cannot go stale quietly.
M8COL=$(grep -oE 'collected_total=[0-9]+' "$BUNDLE/gates/tools005-merge8-chunks.txt" | head -1 | cut -d= -f2)
if [ -z "$M8COL" ]; then
  echo "INSTRUMENT_REFUSED no merge-8 collected_total to compare against in gates/tools005-merge8-chunks.txt" >> "$LOG"
  echo "INSTRUMENT_REFUSED"; exit 67
fi
echo "id_partition=$(date -u +%FT%TZ) ids_from_chunks=$IDS_CHUNKS ids_from_tree=$IDS_TREE id_cmp=$IDPART collect_bad_chunks=$COLLECT_BAD tree_collect_exit=$TREE_COLLECT_EXIT merge8_collected_total=$M8COL id_delta=$((IDS_CHUNKS - M8COL))" >> "$LOG"
if [ "$IDS_CHUNKS" -eq 0 ] || [ "$COLLECT_BAD" -ne 0 ] || [ "$TREE_COLLECT_EXIT" -ne 0 ]; then
  echo "INSTRUMENT_REFUSED collect_bad_chunks=$COLLECT_BAD ids_from_chunks=$IDS_CHUNKS tree_collect_exit=$TREE_COLLECT_EXIT" >> "$LOG"
  echo "INSTRUMENT_REFUSED"; exit 67
fi
if [ "$IDPART" -ne 0 ]; then
  echo "ID_PARTITION_REFUSED diff_head=$(comm -3 "$WORK/lists/ids-from-chunks.txt" "$WORK/lists/ids-from-tree.txt" | head -3 | tr '\n' ' ')" >> "$LOG"
  echo "ID_PARTITION_REFUSED"; exit 66
fi

# --- 3. the run itself, resumable ------------------------------------------------------------------------
START=$(date +%s)
FAILED=0
i=0
for list in "$WORK"/lists/chunk-*; do
  idx=$(basename "$list" | sed 's/^chunk-//')
  i=$((i + 1))
  if [ -f "$WORK/markers/chunk-$idx.done" ]; then
    echo "chunk=$idx SKIPPED_ALREADY" >> "$LOG"
    continue
  fi
  wait_free "chunk-$idx"
  n=$(wc -l < "$list")
  elapsed=$(( $(date +%s) - START ))
  pct=$(( i * 100 / NCHUNK ))
  eta=$(( elapsed * NCHUNK / i - elapsed ))
  echo "chunk=$idx/$NCHUNK files=$n pct=${pct}% elapsed=${elapsed}s eta=${eta}s -> $(date -u +%FT%TZ)" >> "$LOG"
  py -3 -m pytest -q $(tr '\n' ' ' < "$list") > "$WORK/logs/chunk-$idx.txt" 2>&1
  code=$?
  echo "chunk=${idx}_exit=$code" >> "$LOG"
  grep -E "passed|failed|error" "$WORK/logs/chunk-$idx.txt" | tail -2 >> "$LOG"
  if [ "$code" -ne 0 ]; then
    FAILED=1
    echo "SUITE_RED_AT_CHUNK=$idx aborting; the red chunk log is logs/chunk-$idx.txt" >> "$LOG"
    break
  fi
  echo done > "$WORK/markers/chunk-$idx.done"
done

echo "suite_end=$(date -u +%FT%TZ) total_elapsed=$(( $(date +%s) - START ))s failed=$FAILED" >> "$LOG"
node "$BUNDLE/tools/tools005-suite-sum.mjs" "$WORK" > "$WORK/union-merge9.json" 2>&1
echo "sum_exit=$?" >> "$LOG"
tail -2 "$WORK/union-merge9.json" >> "$LOG"
[ "$FAILED" -eq 0 ] && echo done > "$WORK/suite.done"
echo "SUITE_FINISHED failed=$FAILED"
