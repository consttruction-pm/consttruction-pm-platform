#!/usr/bin/env bash
# Merge-8 python re-run: only the three chunks the carrier scan can reach, then the union with the twenty that carry.
#
# Why three and not twenty-three: tools005-suite-carry-merge8.mjs measures, over main's real delta (merge base
# 70f900421 -> c8e4f76e0, 51 paths, none of them in src/ or tests/), that exactly four python files in the whole 898-file
# partition name a changed path or a directory prefix a fixture walks. Those four live in chunk-04, chunk-05 and
# chunk-13. The other twenty chunks would be re-running byte-identical inputs against a tree they cannot read, which is
# 50 minutes of this host's single writable line bought for no evidence. The instrument's own planted-path control
# (gates/tools005-merge8-suite-carry-control.txt) shows the scan widening to five chunks, so "twenty carry" is a
# measured statement with a demonstrated red side.
#
# Why the copies: the union instrument refuses unless a re-run chunk's list is the same list that carried, so the
# lists are copied rather than regenerated. cmp proves the copy.
#
# Environment is deliberately the suite leg's own: PYTHONPATH=src and no DSN, so the carried half and the re-run half
# share one skip shape. A re-run that adopted a live DSN the original did not have would change the denominator.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
SRC="$BUNDLE/suite"
WORK="$BUNDLE/suite-merge8"
OUT="$BUNDLE/gates/tools005-merge8-chunks.txt"
RERUN="chunk-04 chunk-05 chunk-13"
PIN="c11613fa8"
cd "$ROOT" || exit 70
mkdir -p "$WORK/lists" "$WORK/logs" "$WORK/markers"
export PYTHONPATH=src
: > "$OUT"
{
  echo "# merge-8 chunk re-run (chunk-04, chunk-05, chunk-13) + carry union"
  echo "head=$(git rev-parse HEAD)"
  echo "tree=$(git rev-parse HEAD^{tree})"
  echo "pin=$PIN"
} >> "$OUT" 2>&1
HEADNOW=$(git rev-parse --short=9 HEAD)
# attempt 1 refused here on `git rev-parse --short=9` with no revision, which is a fatal, not an empty sha;
# the refusal and its reproduction are archived in gates/tools005-merge8-chunks.attempt1-pin-refusal.txt.
if [ "$HEADNOW" != "$PIN" ]; then
  echo "PIN_REFUSED head=$HEADNOW expected=$PIN — the tree moved since the carrier scan measured it; re-run tools005-suite-carry-merge8.mjs first" >> "$OUT"
  echo "PIN_REFUSED"; exit 65
fi

# --- 1. copy the carried chunk lists, byte for byte -------------------------------------------------------
for c in $RERUN; do
  cp "$SRC/lists/$c" "$WORK/lists/$c"
  if cmp -s "$SRC/lists/$c" "$WORK/lists/$c"; then
    echo "list_copy=$c cmp=identical files=$(wc -l < "$WORK/lists/$c")" >> "$OUT"
  else
    echo "list_copy=$c cmp=DIFFERS" >> "$OUT"
    echo "LIST_COPY_REFUSED $c"; exit 65
  fi
done
echo "rerun_files=$(cat "$WORK"/lists/chunk-* | wc -l) carried_files=$(cat "$SRC"/lists/chunk-* | wc -l)" >> "$OUT"

# --- 2. the run, chained behind any foreign pytest leg --------------------------------------------------
wait_free () {
  local label="$1"
  while true; do
    local foreign
    foreign=$(powershell -NoProfile -ExecutionPolicy Bypass -File "$BUNDLE/tools/foreign-pytest-count.ps1" 2>/dev/null | tr -d '[:space:]')
    [ "${foreign:-1}" = "0" ] && break
    echo "wait=$label foreign_pytest=$foreign $(date -u +%FT%TZ)" >> "$OUT"
    sleep 60
  done
}

START=$(date +%s)
CHUNKS_FAILED=0
for c in $RERUN; do
  wait_free "$c"
  echo "run=$c files=$(wc -l < "$WORK/lists/$c") elapsed=$(( $(date +%s) - START ))s -> $(date -u +%FT%TZ)" >> "$OUT"
  py -3 -m pytest -q $(tr '\n' ' ' < "$WORK/lists/$c") > "$WORK/logs/$c.txt" 2>&1
  code=$?
  # The marker goes inside the chunk log because that is the file tools005-suite-carry-union.mjs reads for it.
  echo "${c}_exit=$code" >> "$WORK/logs/$c.txt"
  echo "${c}_exit=$code" >> "$OUT"
  grep -E "passed|failed|error" "$WORK/logs/$c.txt" | tail -2 >> "$OUT"
  if [ "$code" -ne 0 ]; then
    CHUNKS_FAILED=1
    echo "CHUNKS_RED_AT=$c; the red log is suite-merge8/logs/$c.txt" >> "$OUT"
    break
  fi
  echo done > "$WORK/markers/$c.done"
done

# --- 3. the union: twenty carried tallies + three measured ones, over one partition ----------------------
node "$BUNDLE/tools/tools005-suite-carry-union.mjs" --work suite-merge8 --rerun chunk-04,chunk-05,chunk-13 >> "$OUT" 2>&1
UNION_EXIT=$?
echo "union_exit=$UNION_EXIT" >> "$OUT"
echo "CHUNKS_EXIT=$CHUNKS_FAILED" >> "$OUT"
echo "chunks_end=$(date -u +%FT%TZ) wallclock=$(( $(date +%s) - START ))s" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge8-chunks.done"
tail -25 "$OUT"
