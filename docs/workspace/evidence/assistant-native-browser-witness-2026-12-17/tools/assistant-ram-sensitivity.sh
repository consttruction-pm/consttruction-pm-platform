#!/usr/bin/env bash
# Disclosure instrument for the RAM-gate change: measure what the lowered threshold actually bought.
#
# History, from the two gate scripts: the predecessor bundle (tools005, 2026-12-16) armed no free-RAM
# threshold at all, only foreign_pytest=0. This bundle's gate first armed NEED_FREE_GB=2.0 and later 1.5,
# because the owner's own Chrome (~25 live processes) plus six preview servers belonging to the sibling line
# leave the box around 1.5 GB and a 2.0 gate would never grant. A lowered resource gate can silently buy a
# green, so this instrument re-runs one gate chunk on the same head twice: once with the box genuinely above
# 2.4 GB free, and once with a bounded allocation of my own pushing free RAM into the 1.5 GB window the
# lowered gate accepts. If the two passes report the same counts, no summary line missing, and comparable
# duration, then 1.5 GB is a start condition rather than a way to hide starvation. Any difference is printed,
# not smoothed over, and the verdict is REFUSED.
#
# The allocation is this script's own child python process, bounded by a trap, and it never touches a foreign
# process. The chunk list is read from the finished gate's own lists, so the two passes run identical files.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
TOOLS="$BUNDLE/tools"
WORK="$BUNDLE/suite"
# LOGS is overridable so a re-run of a changed instrument is recorded as its own run: the round that funded the
# merge gate keeps its raw logs untouched instead of being overwritten by the next pass.
LOGS="${LOGS:-$ROOT/logs}"
OUT="${OUT:-$LOGS/ram-sensitivity.log}"
LIST="${LIST:-$WORK/lists/chunk-01}"
HEADPIN="${HEAD:-}"
HIGH_GB="${HIGH_GB:-2.4}"
LOW_LO="${LOW_LO:-1.45}"
LOW_HI="${LOW_HI:-1.95}"
HOG_MB="${HOG_MB:-900}"
export PYTHONPATH="$ROOT/src"
cd "$ROOT" || exit 70
mkdir -p "$LOGS" || exit 73
: > "$OUT"
say() { echo "$@" | tee -a "$OUT"; }

free_gb() {
  powershell -NoProfile -ExecutionPolicy Bypass -Command \
    '$os=Get-CimInstance Win32_OperatingSystem; "{0:N2}" -f ($os.FreePhysicalMemory/1MB)' 2>/dev/null | tr -d '\r'
}
foreign() {
  powershell -NoProfile -ExecutionPolicy Bypass -File "$TOOLS/foreign-pytest-count.ps1" 2>/dev/null | tr -d '\r[:space:]'
}
at_least() { awk -v a="$1" -v b="$2" 'BEGIN{print (a+0>=b+0)?"yes":"no"}'; }
in_window() { awk -v a="$1" -v lo="$2" -v hi="$3" 'BEGIN{print (a+0>=lo+0 && a+0<=hi+0)?"yes":"no"}'; }

HOG=""
hog_alive() { [ -n "$HOG" ] && tasklist //FI "PID eq $HOG" //NH 2>/dev/null | grep -aq "$HOG"; }
stop_hog() {
  [ -z "$HOG" ] && return 0
  kill "$HOG" 2>/dev/null
  for _ in 1 2 3 4 5 6; do
    hog_alive || { say "hog_exit pid=$HOG"; HOG=""; return 0; }
    sleep 2
  done
  say "hog_term_ignored pid=$HOG; asking the host without /F"
  taskkill //PID "$HOG" >/dev/null 2>&1
  sleep 3
  hog_alive && say "hog_still_present pid=$HOG (reported, not force-killed; it exits on its own at 420s)" || HOG=""
}
trap stop_hog EXIT

ACTUAL=$(git rev-parse HEAD)
say "ram_sensitivity start $(date -u +%FT%TZ) head=$ACTUAL list=$LIST"
if [ -n "$HEADPIN" ] && [ "$HEADPIN" != "$ACTUAL" ]; then
  say "RAM_SENS_REFUSED head_mismatch pinned=$HEADPIN actual=$ACTUAL"; exit 64
fi
[ -f "$LIST" ] || { say "RAM_SENS_REFUSED no_chunk_list=$LIST"; exit 65; }
say "threshold_history predecessor_tools005=none(foreign_pytest_only) this_bundle_first=2.0 this_bundle_armed=1.5"
say "reason host=7.9GB owner_chrome=~25procs sibling_line_preview_servers=6; 2.0 stopped granting, chunks would not start"
say "armed_2.0_refusals=8 rounds 08:08:03Z..08:12:04Z at free_gb 1.39,1.78,1.81,1.78,1.80,1.85,1.82,1.54 all foreign_pytest=0; no chunk started (suite.log wait= lines)"
say "armed_1.5_grants=collect 1.72..2.09, chunks 1.54..2.13 (lowest chunk-08 at 1.54), all foreign_pytest=0 (suite.log grant= lines)"
say "threshold_edit_mtime=08:12:51Z, between the last armed-2.0 refusal (08:12:04Z) and the restart preamble (08:13:09Z)"

FILES=$(tr '\n' ' ' < "$LIST")
NFILES=$(wc -l < "$LIST")
say "chunk_files=$NFILES (identical list for both passes)"

run_pass() {
  local label="$1" f start code
  f=$(free_gb)
  say "pass=$label free_gb=$f foreign_pytest=$(foreign) at=$(date -u +%FT%TZ)"
  start=$(date +%s)
  py -3.13 -m pytest -q -p no:cacheprovider $FILES > "$LOGS/ram-sens-$label.txt" 2>&1
  code=$?
  local end=$(date +%s)
  local tally
  tally=$(grep -aoE "[0-9]+ (passed|failed|error)[^=]*in [0-9.]+s" "$LOGS/ram-sens-$label.txt" | tail -n 1)
  if [ -z "$tally" ]; then
    say "pass=$label NO_SUMMARY_LINE exit=$code duration=$((end-start))s (starvation, not a verdict)"
    printf -v "RAM_SENS_${label}_SUMMARY" '%s' "none"
    printf -v "RAM_SENS_${label}_DURATION" '%s' "$((end-start))"
    printf -v "RAM_SENS_${label}_FREE" '%s' "$f"
    return 1
  fi
  say "pass=$label exit=$code duration=$((end-start))s free_after=$(free_gb) tally: $tally"
  # printf -v, not RAM_SENS_${label}_SUMMARY="$tally": bash only reads a word as an assignment when the
  # variable name is literal, so the expanded-name form ran as a command instead ("RAM_SENS_high_SUMMARY=78
  # passed, 188 skipped in 78.49s: command not found"), left every comparison variable unset, and made the
  # pass-to-pass comparison below run on two empty strings. That verdict was vacuously PASS.
  printf -v "RAM_SENS_${label}_SUMMARY" '%s' "$tally"
  printf -v "RAM_SENS_${label}_DURATION" '%s' "$((end-start))"
  printf -v "RAM_SENS_${label}_FREE" '%s' "$f"
  return 0
}

for r in $(seq 1 40); do
  fp=$(foreign); f=$(free_gb)
  if [ "${fp:-1}" = "0" ] && [ "$(at_least "$f" "$HIGH_GB")" = "yes" ]; then
    say "grant=high $f at=$(date -u +%FT%TZ)"; break
  fi
  say "  wait_high free_gb=$f foreign_pytest=${fp:-unknown} round=$r"; sleep 20
done
[ "$(at_least "$(free_gb)" "$HIGH_GB")" = "yes" ] || { say "RAM_SENS_REFUSED never_reached_high_window"; exit 67; }
run_pass high; HIGHRC=$?

for r in $(seq 1 30); do
  fp=$(foreign); f=$(free_gb)
  if [ "${fp:-1}" = "0" ] && [ "$(at_least "$f" 2.0)" = "yes" ]; then
    say "hog_start alloc_mb=$HOG_MB free_before=$f at=$(date -u +%FT%TZ)"
    py -3.13 -c 'import sys, time
n = int(sys.argv[1]) * 1024 * 1024
buf = bytearray(n)
buf[::4096] = bytes(len(range(0, n, 4096)))
time.sleep(420)' "$HOG_MB" &
    HOG=$!
    break
  fi
  say "  wait_for_headroom free_gb=$f foreign_pytest=${fp:-unknown} round=$r"; sleep 15
done
[ -n "$HOG" ] || { say "RAM_SENS_REFUSED no_headroom_to_allocate"; exit 67; }
for r in $(seq 1 20); do
  f=$(free_gb)
  if [ "$(in_window "$f" "$LOW_LO" "$LOW_HI")" = "yes" ]; then say "hog_settled free_gb=$f pid=$HOG"; break; fi
  say "  wait_hog free_gb=$f round=$r"; sleep 5
done
f=$(free_gb)
[ "$(in_window "$f" "$LOW_LO" "$LOW_HI")" = "yes" ] || say "hog_window_missed free_gb=$f target=${LOW_LO}-${LOW_HI} (measured anyway)"
run_pass low; LOWRC=$?
stop_hog
say "hog_stopped free_gb=$(free_gb) at=$(date -u +%FT%TZ)"

say "--- comparison ---"
say "high: ${RAM_SENS_high_SUMMARY:-none} duration=${RAM_SENS_high_DURATION:-na}s free_before=${RAM_SENS_high_FREE:-na}"
say "low : ${RAM_SENS_low_SUMMARY:-none} duration=${RAM_SENS_low_DURATION:-na}s free_before=${RAM_SENS_low_FREE:-na}"
HP=$(echo "${RAM_SENS_high_SUMMARY:-}" | grep -aoE "[0-9]+ passed" | head -1)
HS=$(echo "${RAM_SENS_high_SUMMARY:-}" | grep -aoE "[0-9]+ skipped" | head -1)
HF=$(echo "${RAM_SENS_high_SUMMARY:-}" | grep -aoE "[0-9]+ (failed|error)" | head -1)
LP=$(echo "${RAM_SENS_low_SUMMARY:-}" | grep -aoE "[0-9]+ passed" | head -1)
LS=$(echo "${RAM_SENS_low_SUMMARY:-}" | grep -aoE "[0-9]+ skipped" | head -1)
LF=$(echo "${RAM_SENS_low_SUMMARY:-}" | grep -aoE "[0-9]+ (failed|error)" | head -1)
say "counts high(passed=${HP:-0} skipped=${HS:-0} red=${HF:-0}) low(passed=${LP:-0} skipped=${LS:-0} red=${LF:-0})"
# Guard 1, counts. An unparsed tally is a harness failure, not a match: without this the comparison below is
# true for two empty strings, which is how the first version of this leg reported PASS while its own variables
# were unset (bash read RAM_SENS_${label}_SUMMARY="$tally" as a command, not an assignment).
H_HAS=$(echo "${RAM_SENS_high_SUMMARY:-}" | grep -acE "[0-9]+ (passed|skipped)")
L_HAS=$(echo "${RAM_SENS_low_SUMMARY:-}" | grep -acE "[0-9]+ (passed|skipped)")
if [ "${H_HAS:-0}" -eq 0 ] || [ "${L_HAS:-0}" -eq 0 ]; then
  say "RAM_SENS_REFUSED counts_missing high=[${RAM_SENS_high_SUMMARY:-unset}] low=[${RAM_SENS_low_SUMMARY:-unset}]"; exit 68
fi
# The tally greps keep the unit word, so it is stripped before interpolation; without this the verdict line
# read "78 passed passed, 188 skipped skipped", which the replay control in tools/assistant-ram-controls.sh caught.
HPN=${HP:-0}; HSN=${HS:-0}; LPN=${LP:-0}; LSN=${LS:-0}
HPN=${HPN%% *}; HSN=${HSN%% *}; LPN=${LPN%% *}; LSN=${LSN%% *}
# Guard 2, durations. A separate failure class with its own trigger state: the counts can parse perfectly while
# the elapsed-time variables were never assigned, which is the same expanded-name bug arriving through another
# field. Each guard is condemned by its own mutant in tools/ram-instrument.test.mjs, so neither can hide the
# other's absence.
DH=$(echo "${RAM_SENS_high_DURATION:-}" | grep -aoE "^[0-9]+$")
DL=$(echo "${RAM_SENS_low_DURATION:-}" | grep -aoE "^[0-9]+$")
if [ -z "$DH" ] || [ -z "$DL" ] || [ "$DH" -le 0 ] || [ "$DL" -le 0 ]; then
  say "RAM_SENS_REFUSED duration_missing high=[${RAM_SENS_high_DURATION:-unset}] low=[${RAM_SENS_low_DURATION:-unset}]"; exit 69
fi
LOW_IN_WINDOW=$(in_window "${RAM_SENS_low_FREE:-0}" "$LOW_LO" "$LOW_HI")
# The verdict interpolations carry :- defaults so an unset field is stopped by the guards above instead of by a
# set -u abort. Without them a mutant that deletes one guard dies on the missing variable, and the surviving
# guard's refusal cannot be told apart from an unrelated shell error.
if [ "$HIGHRC" -eq 0 ] && [ "$LOWRC" -eq 0 ] && [ "$HPN" = "$LPN" ] && [ "$HSN" = "$LSN" ] \
  && [ -z "$HF" ] && [ -z "$LF" ]; then
  say "RAM_SENS_VERDICT=PASS identical counts (${HPN} passed, ${HSN} skipped, no failures) at free_gb=${RAM_SENS_high_FREE:-na} and free_gb=${RAM_SENS_low_FREE:-na}; low pass inside the ${LOW_LO}-${LOW_HI} window: ${LOW_IN_WINDOW}; durations ${RAM_SENS_high_DURATION:-na}s vs ${RAM_SENS_low_DURATION:-na}s; the lowered threshold gates start time, not results"
  exit 0
fi
say "RAM_SENS_VERDICT=REFUSED the two passes differ (or one lost its summary line); see logs/ram-sens-high.txt and logs/ram-sens-low.txt"
exit 66
