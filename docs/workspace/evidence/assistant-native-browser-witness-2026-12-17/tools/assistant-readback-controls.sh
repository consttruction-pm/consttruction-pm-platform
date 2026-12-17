#!/usr/bin/env bash
# Negative controls for the plant readback in tools/assistant-legs-trio.sh.
#
# The readback is the instrument that decides whether a planted control really contradicted the rows it
# armed, so it needs the same treatment as the driver: it must be shown to refuse. Each control below runs
# the check_plant function extracted verbatim from the trio script against a doctored copy of the leg's own
# verdict JSON; the committed ledgers in the bundle are read, never written.
set -u
ROOT="$1"
BUNDLE="$2"
CTRL="$3"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$BUNDLE/logs/plant-readback-control-$4.log"

mkdir -p "$BUNDLE/logs"
sed -n '/^check_plant() {/,/^}/p' "$BUNDLE/tools/assistant-legs-trio.sh" > "$CTRL/check-plant-extract.sh"
py -3.13 "$SCRIPT_DIR/make-readback-fixtures.py" "$BUNDLE" "$CTRL" || exit 2

{
  echo "# plant readback negative controls (round $4) started=$(date -u +%FT%TZ)"
  echo "# fixtures are copies of the H5 plant verdict; the committed ledgers are never mutated"
  echo "head=$(git -C "$ROOT" rev-parse HEAD) branch=$(git -C "$ROOT" rev-parse --abbrev-ref HEAD)"
} > "$LOG" || exit 2

run_control() {
  local title="$1" dir="$2" clean="$3"
  {
    echo "## $title"
    echo "expect=$clean"
  } >> "$LOG"
  (
    export ROOT BUNDLE
    BUNDLE="$dir"
    # shellcheck disable=SC1091
    source "$CTRL/check-plant-extract.sh"
    check_plant plant "S2-RACE,S1-UNKNOWN,S0-COMPOSED" enabled >> "$LOG" 2>&1
    echo "rc=$?" >> "$LOG"
  )
}

cp "$BUNDLE/verdict-plant.json" "$CTRL/c1-real-ledger-verbatim.json" 2>/dev/null
mkdir -p "$CTRL/c1-real-ledger"
cp "$CTRL/c1-real-ledger-verbatim.json" "$CTRL/c1-real-ledger/verdict-plant.json"
cp "$BUNDLE/verdict-enabled.json" "$CTRL/c1-real-ledger/verdict-enabled.json"

run_control "control 1: the real $4 plant ledger, unmodified -> must pass" "$CTRL/c1-real-ledger" "rc=0"
run_control "control 2: S1-UNKNOWN stripped of every measurement -> PLANT_MEASUREMENT_REFUSED" "$CTRL/c2-measurement-gap" "rc=1"
run_control "control 3: a fourth red no plant armed and the clean leg never had -> PLANT_ATTRIBUTION_REFUSED" "$CTRL/c3-unexplained-red" "rc=1"
run_control "control 4: the same fourth red, already red in the clean leg -> product finding, must pass" "$CTRL/c4-red-in-clean-history" "rc=0"
echo "ended=$(date -u +%FT%TZ)" >> "$LOG"
grep -cE "^rc=" "$LOG"
