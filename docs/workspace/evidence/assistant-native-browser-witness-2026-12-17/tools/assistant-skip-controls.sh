#!/usr/bin/env bash
# Negative controls for the skip itemizer, so "SKIP_ITEMIZATION=COMPLETE" is a measurement and not a habit.
#
# Two things have to be provable. First, the reason table is compared arithmetically: withholding one named
# reason group must turn the pass into a refusal, otherwise `itemized == counted` only says the script summed
# its own output. Second, the tally regex that was widened to accept a skipped-only summary line
# ("48 skipped in 15.79s") must be the reason the pass is green: restoring the old pattern on a *copy* has to
# bring back the three phantom per-chunk mismatches (00, 01, 07). The real instrument is never mutated, so
# there is nothing to restore byte-identically and no window in which a running leg reads a changed file.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
WORK="$BUNDLE/suite"
TOOLS="$BUNDLE/tools"
OUT="$BUNDLE/logs/skip-itemize-control-H${ROUND:-6}.log"
cd "$BUNDLE" || exit 70
mkdir -p logs
: > "$OUT"
say() { echo "$@" | tee -a "$OUT"; }

say "skip_controls head=$(git -C "$ROOT" rev-parse HEAD) at=$(date -u +%FT%TZ)"

HEADPIN=$(git -C "$ROOT" rev-parse HEAD) HEADPIN="$HEADPIN" py -3.13 "$TOOLS/skip-itemize.py" "$WORK" > "$WORK/logs/control-clean.txt" 2>&1
clean=$?
say "control=clean exit=$clean verdict=$(grep -ao 'SKIP_ITEMIZATION=[A-Z_]*' "$WORK/logs/control-clean.txt" | tail -1)"
if [ "$clean" != "0" ]; then say "SKIP_CONTROL_REFUSED clean pass is not green"; exit 66; fi

PLANT_DROP="PostgreSQL DSN" py -3.13 "$TOOLS/skip-itemize.py" "$WORK" > "$WORK/logs/control-drop.txt" 2>&1
drop=$?
say "control=plant_drop exit=$drop verdict=$(grep -ao 'SKIP_ITEMIZATION=[A-Z_]*' "$WORK/logs/control-drop.txt" | tail -1) line=$(grep -ao 'itemized=[0-9]* counted=[0-9]*' "$WORK/logs/control-drop.txt" | tail -1)"
if [ "$drop" = "0" ]; then say "SKIP_CONTROL_REFUSED withholding a reason group still passed"; exit 67; fi

MUT="$WORK/logs/skip-itemize.old-tally.py"
py -3.13 -c "
import pathlib, sys
src = pathlib.Path(sys.argv[1]).read_text(encoding='utf8')
new = '(?:passed|failed|error|skipped)'
old = '(?:passed|failed|error)'
if src.count(new) != 2:
    print('ANCHOR_COUNT=%d' % src.count(new)); sys.exit(66)
pathlib.Path(sys.argv[2]).write_text(src.replace(new, old), encoding='utf8', newline='')
print('mutant=old_tally_written replaced=2')
" "$TOOLS/skip-itemize.py" "$MUT" || { say "SKIP_CONTROL_REFUSED could not build the old-tally mutant"; exit 68; }
py -3.13 "$MUT" "$WORK" > "$WORK/logs/control-mutant.txt" 2>&1
mut=$?
say "control=old_tally_mutant exit=$mut verdict=$(grep -ao 'SKIP_ITEMIZATION=[A-Z_]*' "$WORK/logs/control-mutant.txt" | tail -1) mismatch=$(grep -ao 'count_mismatch=[^ ]*' "$WORK/logs/control-mutant.txt" | tail -1)"
if [ "$mut" = "0" ]; then say "SKIP_CONTROL_REFUSED the old tally pattern no longer fails, so the fix is unproven"; exit 69; fi
if ! grep -q "00:gate=48:rs=0" "$WORK/logs/control-mutant.txt"; then
  say "SKIP_CONTROL_REFUSED mutant did not reproduce the phantom chunk-00 mismatch"; exit 70;
fi
rm -f "$MUT"
say "SKIP_CONTROL_VERDICT=PASS drop_refused=$drop mutant_refused=$mut clean_green=1"
exit 0
