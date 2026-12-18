#!/usr/bin/env bash
# Negative controls for the RAM-sensitivity comparison, written after that leg reported a vacuous PASS.
#
# The first version recorded each pass with RAM_SENS_${label}_SUMMARY="$tally". Bash reads a word as an
# assignment only when the variable name is literal, so that line was parsed as a command; every comparison
# variable stayed unset and the pass-to-pass test compared two empty strings and printed PASS. The repair is
# printf -v plus two guards, but "the fixed script printed PASS" does not prove the repair is load-bearing.
# Four things have to be measurable: the old assignment form really does leave the variable unset, the
# extracted block refuses the states each guard owns, the block prints the numbers it was handed, and each
# guard is independently necessary - so each is deleted on its own and condemned by its own mutant.
#
# Fixture values are read out of the finished run's own log, never typed in here, so this control cannot
# quietly certify a pair of numbers the instrument never measured.
#
# Nothing here runs pytest and the real instrument is never edited: the comparison block is copied out of it
# with awk and replayed against tallies grepped from that run's own lines. So there is no window in which a
# running leg reads a changed file, and no assertion or threshold was weakened.
set -u
# ROOT is overridable so the same control can run on a GitHub-hosted runner from a checkout; the default is the
# instrumented Windows host that produced the numbers.
ROOT="${ROOT:-C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation}"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
TOOLS="$BUNDLE/tools"
LOGS="$ROOT/logs"
# OUT is overridable so a CI wrapper can run the control without rewriting the round's committed record.
OUT="${OUT:-$BUNDLE/logs/ram-control-H${ROUND:-6}.log}"
SRC="$TOOLS/assistant-ram-sensitivity.sh"
BLK="$BUNDLE/logs/ram-sens-compare-block.sh"
cd "$BUNDLE" || exit 70
mkdir -p logs
if [ -n "${LOGS:-}" ] && [ "$LOGS" != "$BUNDLE/logs" ]; then mkdir -p "$LOGS"; fi
RSLOG="${RSLOG:-$LOGS/ram-sensitivity.log}"
[ -f "$RSLOG" ] || RSLOG="$BUNDLE/logs/ram-sensitivity.log"
: > "$OUT"
say() { echo "$@" | tee -a "$OUT"; }
fail() { say "RAM_CONTROL_REFUSED $*"; exit 66; }

say "ram_controls head=$(git -C "$ROOT" rev-parse HEAD) at=$(date -u +%FT%TZ) src=tools/assistant-ram-sensitivity.sh fixtures=$RSLOG"
[ -f "$SRC" ] || fail missing_instrument
[ -f "$RSLOG" ] || fail missing_sensitivity_log

# --- control 1: the assignment mechanism itself, old form vs printf -v ---
label=ctl
unset RAM_SENS_ctl_SUMMARY 2>/dev/null
old_err=$( { RAM_SENS_${label}_SUMMARY="7 passed in 1.0s"; } 2>&1 )
old_rc=$?
if [ -n "${RAM_SENS_ctl_SUMMARY:-}" ]; then
  fail "old_expanded_name_form unexpectedly assigned a variable"
fi
printf -v "RAM_SENS_${label}_SUMMARY" '%s' "7 passed in 1.0s"
if [ "${RAM_SENS_ctl_SUMMARY:-}" != "7 passed in 1.0s" ]; then
  fail "printf_v_form did not assign (got ${RAM_SENS_ctl_SUMMARY:-UNSET})"
fi
say "control=assignment_form old_form_rc=$old_rc old_form_var=UNSET old_form_output=$(echo "$old_err" | head -1) printf_v_var=SET"
say "control=assignment_form verdict=CONFIRMED the bug leaves the variable unset and the fix sets it"

# --- the instrument's own comparison block, copied out read-only ---
awk '/^say "--- comparison ---"$/{found=1} found{print}' "$SRC" > "$BLK"
grep -aq "RAM_SENS_REFUSED counts_missing" "$BLK" || fail "extracted block lost the counts guard"
grep -aq "RAM_SENS_REFUSED duration_missing" "$BLK" || fail "extracted block lost the duration guard"
grep -aq "RAM_SENS_VERDICT=PASS" "$BLK" || fail "extracted block lost the PASS line"
say "block_extract lines=$(wc -l < "$BLK") counts_guard=1 duration_guard=1 pass_line=1 out=logs/ram-sens-compare-block.sh"

prelude() {
  cat <<'EOF'
set -u
say() { echo "  replay: $@"; }
in_window() { awk -v a="$1" -v lo="$2" -v hi="$3" 'BEGIN{print (a+0>=lo+0 && a+0<=hi+0)?"yes":"no"}'; }
HIGHRC=0 LOWRC=0 LOW_LO=1.45 LOW_HI=1.95
EOF
}
vars() { # summary_high summary_low duration_high duration_low free_high free_low
  printf 'RAM_SENS_high_SUMMARY=%q\n' "$1"
  printf 'RAM_SENS_low_SUMMARY=%q\n' "$2"
  printf 'RAM_SENS_high_DURATION=%q\n' "$3"
  printf 'RAM_SENS_low_DURATION=%q\n' "$4"
  printf 'RAM_SENS_high_FREE=%q\n' "$5"
  printf 'RAM_SENS_low_FREE=%q\n' "$6"
}
replay() { # name extra-lines-file -> sets REPLAY_RC / REPLAY_OUT
  local name="$1" body="$2"
  prelude > "$BUNDLE/logs/ram-replay-$name.sh"
  printf '%s\n' "$body" >> "$BUNDLE/logs/ram-replay-$name.sh"
  cat "$BLK" >> "$BUNDLE/logs/ram-replay-$name.sh"
  REPLAY_OUT=$(bash "$BUNDLE/logs/ram-replay-$name.sh" 2>&1); REPLAY_RC=$?
  rm -f "$BUNDLE/logs/ram-replay-$name.sh"
}

# --- fixtures: the numbers the finished run recorded, read back from its own log ---
HL=$(grep -a '^high: ' "$RSLOG" | tail -1)
LL=$(grep -a '^low : ' "$RSLOG" | tail -1)
[ -n "$HL" ] && [ -n "$LL" ] || fail "log has no comparison lines high=[$HL] low=[$LL]"
HT=$(echo "$HL" | sed -E 's/^high: (.*) duration=.*/\1/')
LT=$(echo "$LL" | sed -E 's/^low : (.*) duration=.*/\1/')
HD=$(echo "$HL" | grep -aoE 'duration=[0-9]+' | head -1 | cut -d= -f2)
LD=$(echo "$LL" | grep -aoE 'duration=[0-9]+' | head -1 | cut -d= -f2)
HFR=$(echo "$HL" | grep -aoE 'free_before=[0-9.]+' | head -1 | cut -d= -f2)
LFR=$(echo "$LL" | grep -aoE 'free_before=[0-9.]+' | head -1 | cut -d= -f2)
for v in "$HT" "$LT" "$HD" "$LD" "$HFR" "$LFR"; do [ -n "$v" ] || fail "could not read a fixture field from $RSLOG"; done
say "fixtures high_tally=[$HT] high_duration=${HD}s high_free=$HFR low_tally=[$LT] low_duration=${LD}s low_free=$LFR"

# 2a: the exact state the bug produced - every RAM_SENS_* variable unset.
replay unset ""
say "control=block_unset exit=$REPLAY_RC $(echo "$REPLAY_OUT" | grep -a 'RAM_SENS_' | head -1)"
[ "$REPLAY_RC" = "68" ] || fail "block did not refuse the unset state (exit $REPLAY_RC)"
echo "$REPLAY_OUT" | grep -aq "RAM_SENS_REFUSED counts_missing" || fail "block unset-state refusal is not the counts guard"
say "control=block_unset verdict=REFUSED_AS_EXPECTED (exit 68 counts_missing)"

# 2b: valid tallies, unassigned durations - the state only the second guard can catch.
replay no-duration "$(vars "$HT" "$LT" na "$LD" "$HFR" "$LFR")"
say "control=block_no_duration exit=$REPLAY_RC $(echo "$REPLAY_OUT" | grep -a 'RAM_SENS_' | head -1)"
[ "$REPLAY_RC" = "69" ] || fail "block did not refuse an unassigned duration (exit $REPLAY_RC)"
echo "$REPLAY_OUT" | grep -aq "RAM_SENS_REFUSED duration_missing" || fail "duration refusal is not the duration guard"
echo "$REPLAY_OUT" | grep -aq "counts_missing" && fail "a valid-tally state was refused by the unrelated counts guard"
say "control=block_no_duration verdict=REFUSED_AS_EXPECTED (exit 69 duration_missing)"

# 2c: the same block fed the run's own tallies. A PASS must quote those numbers.
replay set "$(vars "$HT" "$LT" "$HD" "$LD" "$HFR" "$LFR")"
set_pass=$(echo "$REPLAY_OUT" | grep -a "RAM_SENS_VERDICT=PASS" | head -1)
say "control=block_replay exit=$REPLAY_RC pass_line=${set_pass:-ABSENT}"
[ "$REPLAY_RC" = "0" ] || fail "replay of a matching pair did not pass (exit $REPLAY_RC)"
# What a PASS must quote is derived from the fixture it was handed, not typed in here, so the control keeps
# working when a different chunk or a different round produces different counts.
EXP_P=$(echo "$HT" | grep -aoE "[0-9]+ passed" | head -1); EXP_P=${EXP_P%% *}; [ -n "$EXP_P" ] || EXP_P=0
EXP_S=$(echo "$HT" | grep -aoE "[0-9]+ skipped" | head -1); EXP_S=${EXP_S%% *}; [ -n "$EXP_S" ] || EXP_S=0
echo "$set_pass" | grep -aqF "identical counts ($EXP_P passed, $EXP_S skipped, no failures)" || fail "PASS line does not quote the measured counts"
echo "$set_pass" | grep -aqE "durations ${HD}s vs ${LD}s" || fail "PASS line does not quote the measured durations"
say "control=block_replay verdict=NON_VACUOUS the PASS line carries the tallies it was handed"

# 2d: a mismatched pair must be REFUSED, so agreement is what the verdict measures.
replay differ "$(vars "$HT" "77 passed, 189 skipped in 54.86s" "$HD" "$LD" "$HFR" "$LFR")"
say "control=block_differ exit=$REPLAY_RC verdict=$(echo "$REPLAY_OUT" | grep -ao 'RAM_SENS_VERDICT=[A-Z]*' | tail -1)"
[ "$REPLAY_RC" = "0" ] && fail "a differing pair still passed"
echo "$REPLAY_OUT" | grep -aq "RAM_SENS_VERDICT=REFUSED" || fail "differing pair did not print REFUSED"
say "control=block_differ verdict=REFUSED_AS_EXPECTED"

# --- control 3: each guard deleted alone must let its own bad state through ---
drop_guard() { # block-file anchor-string
  awk -v pat="$2" 'index($0,pat)>0 {skip=1} skip {if ($0=="fi") skip=0; next} {print}' "$1"
}
MC="$BUNDLE/logs/ram-sens-block-mutant-counts.sh"
MD="$BUNDLE/logs/ram-sens-block-mutant-duration.sh"
drop_guard "$BLK" 'H_HAS:-0}" -eq 0' > "$MC"
drop_guard "$BLK" '-z "$DH"' > "$MD"
grep -aq "counts_missing" "$MC" && fail "counts mutant still carries the counts guard"
grep -aq "duration_missing" "$MD" && fail "duration mutant still carries the duration guard"
grep -aq "duration_missing" "$MC" || fail "counts mutant also lost the duration guard"
grep -aq "counts_missing" "$MD" || fail "duration mutant also lost the counts guard"
say "control=mutants built counts_mutant_lines=$(wc -l < "$MC") duration_mutant_lines=$(wc -l < "$MD") (block $(wc -l < "$BLK") lines)"

replay_from() { # mutant-file fixtures-body
  local mf="$1" body="$2"
  prelude > "$BUNDLE/logs/ram-replay-tmp.sh"
  printf '%s\n' "$body" >> "$BUNDLE/logs/ram-replay-tmp.sh"
  cat "$mf" >> "$BUNDLE/logs/ram-replay-tmp.sh"
  REPLAY_OUT=$(bash "$BUNDLE/logs/ram-replay-tmp.sh" 2>&1); REPLAY_RC=$?
  rm -f "$BUNDLE/logs/ram-replay-tmp.sh"
}
replay_from "$MC" "$(vars none none "$HD" "$LD" "$HFR" "$LFR")"
say "control=mutant_counts exit=$REPLAY_RC line=$(echo "$REPLAY_OUT" | grep -ao 'RAM_SENS_VERDICT=[A-Z_]*.*' | head -1 | cut -c1-120)"
[ "$REPLAY_RC" = "0" ] && echo "$REPLAY_OUT" | grep -aq "RAM_SENS_VERDICT=PASS identical counts (0 passed, 0 skipped" \
  || fail "deleting only the counts guard did NOT restore the vacuous PASS - the guard is not load-bearing"
say "control=mutant_counts verdict=FALSIFIED_WITHOUT_GUARD tally-less state passes with fabricated zeros"

replay_from "$MD" "$(vars "$HT" "$LT" na "$LD" "$HFR" "$LFR")"
say "control=mutant_duration exit=$REPLAY_RC line=$(echo "$REPLAY_OUT" | grep -ao 'RAM_SENS_VERDICT=[A-Z_]*.*' | head -1 | cut -c1-120)"
[ "$REPLAY_RC" = "0" ] && echo "$REPLAY_OUT" | grep -aq "RAM_SENS_VERDICT=PASS" \
  || fail "deleting only the duration guard did NOT restore a PASS - the guard is not load-bearing"
echo "$REPLAY_OUT" | grep -aq "duration_missing" && fail "duration mutant still refused on the duration guard"
say "control=mutant_duration verdict=FALSIFIED_WITHOUT_GUARD unassigned elapsed time passes with the counts guard intact"

rm -f "$MC" "$MD" "$BLK"
say "RAM_CONTROL_VERDICT=PASS unset_refused=68 duration_refused=69 replay_green=0 differ_refused=66 counts_mutant=PASS duration_mutant=PASS"
exit 0
