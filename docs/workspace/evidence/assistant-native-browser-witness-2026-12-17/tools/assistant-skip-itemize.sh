#!/usr/bin/env bash
# Itemize every skip the ten-chunk gate counted, on a tree whose tests/ blobs equal the gate head's.
#
# The partition runner uses -q, so the chunk transcripts carry a skip count but no reason. A tally that says
# "N skipped" without naming why is not evidence: a skip can hide an unwired store, a missing DSN, or a test
# that never runs. A whole-suite -rs pass would burn another hour-scale window for a number that is already
# green, so this leg runs -rs over the files of each skip-reporting chunk that actually carry skip machinery,
# and the arithmetic is the coverage proof: if any skip lives outside that subset, the -rs count comes back
# below the gate count and the leg falls back to re-running the whole chunk. skip-itemize.py then refuses
# unless itemized == counted.
#
# Writes suite/logs/rs-chunk-NN.txt plus suite/skip-itemization.txt.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
WORK="$BUNDLE/suite"
TOOLS="$BUNDLE/tools"
OUT="$WORK/skip-itemization.txt"
HEADPIN="${HEAD:-$(git -C "$ROOT" rev-parse HEAD)}"
NEED_FREE_GB="${NEED_FREE_GB:-1.5}"
MAX_WAIT_ROUNDS="${MAX_WAIT_ROUNDS:-120}"
cd "$ROOT" || exit 70
export PYTHONPATH="$ROOT/src"
ACTUAL_HEAD=$(git rev-parse HEAD)
if [ "$HEADPIN" != "$ACTUAL_HEAD" ]; then
  echo "HEAD_REFUSED pinned=$HEADPIN actual=$ACTUAL_HEAD"
  exit 64
fi

wait_free() {
  local label="$1" r fp free
  for r in $(seq 1 "$MAX_WAIT_ROUNDS"); do
    fp=$(powershell -NoProfile -ExecutionPolicy Bypass -File "$TOOLS/foreign-pytest-count.ps1" 2>/dev/null | tr -d '\r[:space:]')
    free=$(powershell -NoProfile -ExecutionPolicy Bypass -Command '$os=Get-CimInstance Win32_OperatingSystem; "FREE_GB={0:N2}" -f ($os.FreePhysicalMemory/1MB)' 2>/dev/null | tr -d '\r')
    if [ "${fp:-1}" = "0" ] && awk -v f="${free#FREE_GB=}" -v k="$NEED_FREE_GB" 'BEGIN{print (f+0>=k+0)?"yes":"no"}' | grep -q yes; then
      echo "  grant=$label $free foreign_pytest=0 $(date -u +%FT%TZ)"
      return 0
    fi
    echo "  wait=$label $free foreign_pytest=${fp:-unknown} round=$r $(date -u +%FT%TZ)"
    sleep 30
  done
  return 1
}

skips_in() {
  py -3.13 -c "import re,sys;t=open(sys.argv[1],encoding='utf8',errors='replace').read();m=re.findall(r'(\d+) skipped',t);print(m[-1] if m else 0)" "$1"
}

# Which chunks owe an explanation? Read the counts from the transcripts themselves, not from memory.
CHUNKS_WITH_SKIPS=$(py -3.13 "$TOOLS/skip-chunk-selector.py" "$WORK")
if [ -z "$CHUNKS_WITH_SKIPS" ]; then
  echo "SKIP_LEG_REFUSED could not read skip counts from $WORK/logs/chunk-*.txt"
  exit 66
fi
echo "rs_chunks=$CHUNKS_WITH_SKIPS at=$(date -u +%FT%TZ)"

for idx in $CHUNKS_WITH_SKIPS; do
  [ "$idx" = "none" ] && continue
  list="$WORK/lists/chunk-$idx"
  [ -s "$list" ] || { echo "SKIP_LEG_REFUSED missing $list"; exit 66; }
  gate="$WORK/logs/chunk-$idx.txt"
  want=$(skips_in "$gate")
  sub="$WORK/lists/chunk-$idx.skipcapable"
  py -3.13 -c "
import re,sys,pathlib
pat=re.compile(r'pytest\.skip|importorskip|skipif|mark\.skip|getskipattribute', re.I)
out=[]
for line in pathlib.Path(sys.argv[1]).read_text(encoding='utf8').split():
    p=pathlib.Path(line)
    if p.is_file() and pat.search(p.read_text(encoding='utf8',errors='replace')):
        out.append(line)
pathlib.Path(sys.argv[2]).write_text(chr(10).join(out)+chr(10),encoding='utf8',newline='')
print('skip_capable=%d of %d'%(len(out), len(pathlib.Path(sys.argv[1]).read_text(encoding='utf8').split())))
" "$list" "$sub"
  # newline='' above is the fix, not cosmetics: on this host the default translation turned every "\n" into
  # "\r\n" while writing the candidate list, so each path arrived at the next step with a trailing CR and the
  # leg refused on a file that plainly exists. Consumers strip CRs anyway, because a list written by another
  # tool must not be able to resurrect that failure.
  while IFS= read -r raw; do f="${raw%$'\r'}"; [ -n "$f" ] || continue; [ -f "$f" ] || { echo "SKIP_LEG_REFUSED missing_candidate=$f"; exit 66; }; done < "$sub"
  wait_free "rs-$idx" || { echo "SKIP_LEG_REFUSED wait rs-$idx"; exit 67; }
  py -3.13 -m pytest -q -rs -p no:cacheprovider $(tr '\r\n' '  ' < "$sub") \
    > "$WORK/logs/rs-chunk-$idx.txt" 2>&1
  pcode=$?
  got=$(skips_in "$WORK/logs/rs-chunk-$idx.txt")
  echo "rs_chunk=${idx}_subset_exit=$pcode subset_skips=$got gate_skips=$want files=$(wc -l < "$sub")"
  if [ "$got" != "$want" ]; then
    echo "rs_chunk=${idx} SUBSET_SHORTFALL ($got of $want) -> re-running the whole chunk list"
    wait_free "rs-full-$idx" || { echo "SKIP_LEG_REFUSED wait rs-full-$idx"; exit 67; }
    py -3.13 -m pytest -q -rs -p no:cacheprovider $(tr '\r\n' '  ' < "$list") \
      > "$WORK/logs/rs-chunk-$idx.txt" 2>&1
    fcode=$?
    echo "rs_chunk=${idx}_full_exit=$fcode full_skips=$(skips_in "$WORK/logs/rs-chunk-$idx.txt") gate_skips=$want"
  fi
done

HEADPIN="$HEADPIN" py -3.13 "$TOOLS/skip-itemize.py" "$WORK" > "$OUT" 2>&1
code=$?
echo "ITEMIZE_exit=$code out=suite/skip-itemization.txt"
exit $code
