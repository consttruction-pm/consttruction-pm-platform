#!/usr/bin/env bash
# Full python suite on the witnessed tree, run in resumable chunks whose results union into the report.
#
# Why chunks: this host SIGKills a single long pytest process near the end of ~8.7k tests, so a one-shot
# run cannot produce a trustworthy total. Why the partition proof: summing chunk tallies is only honest if
# the chunks are an exact partition of the suite, so the script (a) proves the union of the chunk file
# lists is byte-identical to the repository's own file list, and (b) proves at node-id level that
# "collect over the chunk lists" and "collect over tests/" name the same set of tests.
#
# Why the wait: another line on this host runs python legs too, and two heavy pytest processes competing
# for the same RAM manufactures reds that belong to neither line. The runner therefore starts only once no
# foreign pytest process is alive.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
WORK="$BUNDLE/suite"
LOG="$WORK/suite.log"
CHUNK=40
cd "$ROOT" || exit 70
mkdir -p "$WORK/logs" "$WORK/markers" "$WORK/lists"
export PYTHONPATH=src

# --- 1. the repository's own file list, recursive, deduplicated, stable order -------------------------
find tests -type f -name 'test_*.py' | LC_ALL=C sort > "$WORK/lists/all.txt"
TOTAL=$(wc -l < "$WORK/lists/all.txt")
DUPES=$(LC_ALL=C sort "$WORK/lists/all.txt" | uniq -d | wc -l)
: > "$WORK/lists/chunk-index.txt"
rm -f "$WORK"/lists/chunk-* 2>/dev/null
split -l "$CHUNK" -d -a 2 "$WORK/lists/all.txt" "$WORK/lists/chunk-"
NCHUNK=$(find "$WORK/lists" -maxdepth 1 -name 'chunk-*' -type f | wc -l)
CHUNKFILESUM=$(cat "$WORK"/lists/chunk-* | wc -l)
cmp -s <(cat "$WORK"/lists/chunk-*) "$WORK/lists/all.txt" && PART=0 || PART=1

echo "suite_preamble=$(date -u +%FT%TZ) files=$TOTAL chunk=$CHUNK chunks=$NCHUNK chunk_file_sum=$CHUNKFILESUM partition_cmp=$PART dupes=$DUPES head=$(git rev-parse HEAD)" >> "$LOG"
if [ "$PART" -ne 0 ] || [ "$DUPES" -ne 0 ] || [ "$CHUNKFILESUM" -ne "$TOTAL" ]; then
  echo "PARTITION_REFUSED cmp=$PART dupes=$DUPES sum=$CHUNKFILESUM total=$TOTAL" >> "$LOG"
  echo "PARTITION_REFUSED"; exit 65
fi

# waits until no python pytest process other than this script's own children exists on the host; this host
# has 4 threads and under 2 GB free, so two concurrent legs manufacture reds that belong to neither line.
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

# --- 2. node-id equivalence between the chunk lists and a whole-tree collection -----------------------
# Two passes, both heavy, so they wait for a free RAM window too. Pass A collects over the union of the
# chunk file lists, pass B over tests/ as pytest itself discovers it. If they name the same node ids the
# chunks partition the suite at test level, not merely at file level; a stale addopts/testpaths setting that
# pulls in extra modules would show up here as a difference instead of as a silently wrong total.
# The whole-list collect this step first ran could not work and now refuses visibly instead of quietly:
# expanding all.txt into one command line is 39,297 bytes against the 32,767-byte CreateProcess cap on this
# host, so pytest never started, `2>/dev/null` swallowed the error, and the grep produced 0 ids that looked
# like a partition mismatch. Pass A therefore collects one chunk list at a time (~1.9 kB of argv), keeps
# every collect's stderr in logs/collect-chunk-NN.txt, and refuses if any chunk fails to collect or the
# union comes out empty — a 0 is an instrument failure here, never a result.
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
echo "id_partition=$(date -u +%FT%TZ) ids_from_chunks=$IDS_CHUNKS ids_from_tree=$IDS_TREE id_cmp=$IDPART collect_bad_chunks=$COLLECT_BAD tree_collect_exit=$TREE_COLLECT_EXIT argv_bytes_all=$(tr '\n' ' ' < "$WORK/lists/all.txt" | wc -c)" >> "$LOG"
if [ "$IDS_CHUNKS" -eq 0 ] || [ "$COLLECT_BAD" -ne 0 ] || [ "$TREE_COLLECT_EXIT" -ne 0 ]; then
  echo "INSTRUMENT_REFUSED collect_bad_chunks=$COLLECT_BAD ids_from_chunks=$IDS_CHUNKS tree_collect_exit=$TREE_COLLECT_EXIT" >> "$LOG"
  echo "INSTRUMENT_REFUSED"; exit 67
fi
if [ "$IDPART" -ne 0 ]; then
  echo "ID_PARTITION_REFUSED diff_head=$(comm -3 "$WORK/lists/ids-from-chunks.txt" "$WORK/lists/ids-from-tree.txt" | head -3 | tr '\n' ' ')" >> "$LOG"
  echo "ID_PARTITION_REFUSED"; exit 66
fi

# --- 3. the run itself, resumable ---------------------------------------------------------------------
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
  # chain behind any foreign pytest leg rather than sharing the RAM window with it. The name filter matters:
  # the powershell process carries the word "pytest" in its own command line, so without it the probe would
  # match itself and the runner would wait forever.
  wait_free "chunk-$idx"
  n=$(wc -l < "$list")
  elapsed=$(( $(date +%s) - START ))
  pct=$(( i * 100 / NCHUNK ))
  echo "chunk=$idx/$NCHUNK files=$n pct=${pct}% elapsed=${elapsed}s -> $(date -u +%FT%TZ)" >> "$LOG"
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
node "$BUNDLE/tools/tools005-suite-sum.mjs" >> "$LOG" 2>&1
echo "sum_exit=$?" >> "$LOG"
[ "$FAILED" -eq 0 ] && echo done > "$WORK/suite.done"
echo "SUITE_FINISHED failed=$FAILED"
