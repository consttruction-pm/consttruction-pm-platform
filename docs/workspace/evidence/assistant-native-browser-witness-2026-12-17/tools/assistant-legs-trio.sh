#!/usr/bin/env bash
# Re-prove the witness legs on the head that carries the instrument fixes, and prove the plant controls.
#
# The legs must run on a clean, committed tree so the digest instrument's working_head is the head the
# ledgers describe. This script therefore (1) refuses unless every staged path belongs to the instrument or
# its docs, because the whole-backend gate was measured on a tree whose src/tests blobs are identical to
# this one, (2) runs the extracted harness contract first, since an instrument that cannot prove itself
# should not be allowed to spend a browser window, (3) commits them, (4) archives the superseded ledgers by
# name (never deletes), (5) runs enabled, fallback and both planted controls sequentially so no two browser
# legs contend, and (6) reads each plant ledger back to prove both halves of the control: every armed name
# really contradicted a row, and every red row in that leg is attributable either to its plant or to the
# clean leg on the same head. A red that neither explains belongs to the harness, and would otherwise be
# published as a product finding.
set -u
ROOT="$(cd "$(dirname "$0")/../../../../.." && pwd)"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
LOGS="$ROOT/logs"
ROUND="${ROUND:-5}"
cd "$ROOT" || exit 2

# Instrument and its own documentation only: product code would invalidate the carried backend gate.
ALLOWED_RE='^(apps/web/e2e/|apps/web/package\.json$|docs/ai-workbench/TEST_AND_ACCEPTANCE\.md$)'
PLANT_IDS="S2-RACE,S1-UNKNOWN,S0-COMPOSED"
PLANT_FALLBACK_IDS="S5-HEALTH"

HEAD_BEFORE=$(git rev-parse HEAD)
STAGED=$(git diff --cached --name-only | LC_ALL=C sort)
if [ -n "$STAGED" ]; then
  BAD=$(printf '%s\n' "$STAGED" | grep -Ev "$ALLOWED_RE")
  if [ -n "$BAD" ]; then
    echo "LEGS_REFUSED staged_outside_instrument:"
    printf '%s\n' "$BAD" | sed 's/^/  /'
    exit 64
  fi
fi
echo "staged_count=$(printf '%s\n' "$STAGED" | grep -c . ) staged_head=$HEAD_BEFORE at=$(date -u +%FT%TZ)"
DIRTY=$(git status --porcelain -- src tests apps/web/src | grep -vc '^??')
if [ "${DIRTY:-0}" -ne 0 ]; then
  echo "LEGS_REFUSED product_tree_dirty=$DIRTY"
  git status --porcelain -- src tests apps/web/src | sed 's/^/  /'
  exit 64
fi
UNSTAGED=$(git status --porcelain -- apps/web/e2e | grep -v '^A ' | grep -v '^M ' | grep -vc '^??')
if [ "${UNSTAGED:-0}" -ne 0 ]; then
  echo "LEGS_REFUSED e2e_unstaged=$UNSTAGED"
  git status --porcelain -- apps/web/e2e | sed 's/^/  /'
  exit 64
fi
# The bundle lives under docs/, which the staged-path allowlist would otherwise wave through: evidence
# scripts may not smuggle a change into the head the ledgers are supposed to describe.
EVIDENCE=$(git diff --cached --name-only | grep -c '^docs/workspace/evidence/' || true)
if [ "${EVIDENCE:-0}" -ne 0 ]; then
  echo "LEGS_REFUSED staged_evidence_files=$EVIDENCE"
  git diff --cached --name-only | grep '^docs/workspace/evidence/' | sed 's/^/  /'
  exit 64
fi

# The contract that used to live only inside the driver now runs in CI. If this is red, the legs below would
# be proving nothing, so the script stops before touching the browser.
( cd "$ROOT/apps/web" && node --test e2e/witness-control.test.mjs ) > "$LOGS/witness-contract-H$ROUND.log" 2>&1
CONTRACT=$?
echo "leg=witness-contract exit=$CONTRACT $(grep -aoE "(tests|pass|fail) [0-9]+" "$LOGS/witness-contract-H$ROUND.log" | tr '\n' ' ') $(date -u +%FT%TZ)"
[ "$CONTRACT" -ne 0 ] && { echo "LEGS_REFUSED witness_contract_red see logs/witness-contract-H$ROUND.log"; exit 68; }

# A quoted heredoc: the message carries quotes and code spans, and an unquoted double-quoted string would
# let the shell eat them as words (which is exactly how the first attempt of this script failed).
COMMIT_MESSAGE=$(cat <<'MSG'
fix(assistant-witness): count plant coverage by row, and let the readback name its own refusal

The deferred red fixed the leak, and the leg then refused for a reason inside the readback: it compared the
number of measurements against the number of armed names. That equality described the old semantics, where a
plant threw at its first assertion and so wrote exactly one record per row. A planted body now runs to
completion, so three armed rows legitimately produced sixteen measurements (S0-COMPOSED alone measures seven)
and the wrapper called a leg that contradicted everything it named incomplete. Deferring the red was right; the
instrument reading it was stale.

Coverage is now computed by plantMeasurementCoverage(), which groups measurements by row and reserves its
refusal for an armed name that wrote no measurement at all - the gap that actually matters. The wrapper imports
that function and plantAttribution() from e2e/witness-control.mjs instead of restating them inline, so the rule
CI executes is the rule that decides the stage, and it recomputes the leg's own plant_measurement field and
refuses if the two disagree.

Running the doctored fixtures also showed both refusal lines were unreachable prose: each interpolated a shell
variable inside the node script, so the leg died on a ReferenceError and the log held a stack trace where
PLANT_MEASUREMENT_REFUSED or PLANT_ATTRIBUTION_REFUSED should have been named. The exit code was correct, which
is why nobody noticed; a refusal a reader cannot grep for is not a control. Both now print, and the four
controls in logs/plant-readback-control-H5.log show the readback passing an untouched ledger, refusing a
stripped one, refusing an unexplained red, and accepting that same red once the clean leg reports it.
MSG
)
if [ -n "$STAGED" ]; then
  git commit -q -m "$COMMIT_MESSAGE" || { echo "LEGS_REFUSED commit_failed"; exit 65; }
else
  echo "no_staged_work=1 reusing head=$(git rev-parse HEAD)"
fi
LEGS_HEAD=$(git rev-parse HEAD)
echo "legs_head=$LEGS_HEAD at=$(date -u +%FT%TZ)"

SUPERSEDED="${HEAD_BEFORE:0:11}"
for f in assistant-native-enabled assistant-native-fallback assistant-native-plant \
         assistant-native-plant-fallback verdict-enabled verdict-fallback verdict-plant \
         verdict-plant-fallback; do
  [ -f "$BUNDLE/$f.json" ] && mv "$BUNDLE/$f.json" "$BUNDLE/$f.superseded-$SUPERSEDED.json"
  [ -f "$BUNDLE/$f.md" ] && mv "$BUNDLE/$f.md" "$BUNDLE/$f.superseded-$SUPERSEDED.md"
done
echo "archived_superseded=$SUPERSEDED at=$(date -u +%FT%TZ)"

run_leg() {
  local label="$1"; shift
  echo "=== leg $label start $(date -u +%FT%TZ)"
  ( cd "$ROOT/apps/web" && "$@" ) > "$LOGS/assistant-$label-H$ROUND.log" 2>&1
  local code=$?
  echo "leg=$label exit=$code $(grep -aoE "WITNESS_VERDICT=[A-Z]+" "$LOGS/assistant-$label-H$ROUND.log" | tail -n 1) $(grep -aoE "plant armed=.*" "$LOGS/assistant-$label-H$ROUND.log" | tail -n 1) $(date -u +%FT%TZ)"
  return $code
}

# Proves a planted control actually contradicted the rows it armed, and that nothing else in the leg went red
# for a reason the harness owns. The exit code alone cannot show either: a leg can go red for an unrelated
# reason and still leave its plants unfired, or fire every plant while dragging a fourth row down with it.
check_plant() {
  local label="$1" armed="$2" clean="$3"
  node --input-type=module -e '
    import { readFileSync } from "node:fs";
    import { pathToFileURL } from "node:url";
    const { plantAttribution, plantMeasurementCoverage } =
      await import(pathToFileURL(process.argv[3] + "/witness-control.mjs").href);
    const d = JSON.parse(readFileSync(process.argv[1], "utf8"));
    const c = JSON.parse(readFileSync(process.argv[2], "utf8"));
    const armed = process.argv[4].split(",").filter(Boolean);
    const fired = d.planted_fired ?? [];
    const unreached = d.planted_unreached ?? [];
    // Both rules are imported from the module CI executes 16+ times per push, so a readback cannot drift from
    // the contract it is supposed to enforce. Measurements count by row: a planted body now runs every
    // assertion it owns before its forced red lands, so one armed row legitimately writes several records.
    const measured = plantMeasurementCoverage(armed, d.planted_checks ?? []);
    const attribution = plantAttribution({ fired, cleanReds: c.red_rows ?? [], plantReds: d.red_rows ?? [] });
    // Recomputed here rather than trusted from the leg: agreement is only evidence if the two are derived
    // independently from the same records.
    const ledgerSays = d.plant_measurement?.coverage ?? "absent";
    console.log(`plant_proof=${d.label} armed=${armed.join(",")} fired=${fired.join(",")}` +
      ` unreached=${unreached.join(",") || "none"} rows_measured=${measured.rows.length}` +
      ` per_row=[${measured.per_row.join(",")}] measurement=${measured.coverage}` +
      ` ledger_measurement=${ledgerSays}` +
      ` reds=${(d.red_rows ?? []).join(",") || "none"} clean_reds=${(c.red_rows ?? []).join(",") || "none"}` +
      ` attribution=${attribution.attribution}` +
      (attribution.unexplained.length ? ` unexplained=${attribution.unexplained.join(",")}` : ""));
    if (measured.unmeasured.length) console.log(`PLANT_MEASUREMENT_REFUSED ${d.label}: ${measured.unmeasured.join(",")}`);
    if (attribution.unexplained.length) console.log(`PLANT_ATTRIBUTION_REFUSED ${d.label}: ${attribution.unexplained.join(",")}`);
    if (ledgerSays !== measured.coverage) console.log(`PLANT_READBACK_DISAGREEMENT ${d.label}: ledger=${ledgerSays} recomputed=${measured.coverage}`);
    process.exit(unreached.length === 0 && fired.length === armed.length
      && measured.coverage === "COMPLETE" && attribution.attribution === "CLEAN"
      && ledgerSays === measured.coverage ? 0 : 1);
  ' "$BUNDLE/verdict-$label.json" "$BUNDLE/verdict-$clean.json" "$ROOT/apps/web/e2e" "$armed"
  local code=$?
  echo "leg=${label}-coverage exit=$code $(date -u +%FT%TZ)"
  return $code
}

run_leg enabled env CUBI_LABEL=enabled CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs
E=$?
run_leg fallback env CUBI_LABEL=fallback CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs --fallback
F=$?
# Three rows, three different surfaces, one leg: each plant must record the condition it really measured.
run_leg plant env CUBI_LABEL=plant CUBI_PLANT="$PLANT_IDS" CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs
P=$?
check_plant plant "$PLANT_IDS" enabled && PC=0 || PC=1
# The same mechanism, proved against the composition that does not mount the turn surface.
run_leg plant-fallback env CUBI_LABEL=plant-fallback CUBI_PLANT="$PLANT_FALLBACK_IDS" CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs --fallback
PF=$?
check_plant plant-fallback "$PLANT_FALLBACK_IDS" fallback && PFC=0 || PFC=1

echo "TRIO legs_head=$LEGS_HEAD round=H$ROUND contract_exit=$CONTRACT enabled_exit=$E fallback_exit=$F plant_exit=$P plant_coverage_exit=$PC plant_fallback_exit=$PF plant_fallback_coverage_exit=$PFC"
# The selector/command scans in e2e/harness-selectors.test.mjs read the driver's own lines, so a driver edit
# has to re-run the web suite as well; the suite is what proves the edited instrument still matches the bundle.
( cd "$ROOT/apps/web" && npm test ) > "$LOGS/webtest-H$ROUND.log" 2>&1
W=$?
echo "leg=webtest exit=$W $(grep -aoE "ℹ (tests|pass|fail) [0-9]+" "$LOGS/webtest-H$ROUND.log" | tr '\n' ' ') $(date -u +%FT%TZ)"
# Plant legs must be red (that is the point) and their coverage must be complete; the measured legs must be
# green. Anything else means the instrument, not the product, decided the outcome.
if [ "$E" -eq 0 ] && [ "$F" -eq 0 ] && [ "$P" -ne 0 ] && [ "$PC" -eq 0 ] \
   && [ "$PF" -ne 0 ] && [ "$PFC" -eq 0 ] && [ "$W" -eq 0 ]; then
  echo "TRIO_VERDICT=PASS"
  exit 0
fi
echo "TRIO_VERDICT=REFUSED (contract=$CONTRACT enabled=$E fallback=$F plant=$P plant_coverage=$PC plant_fallback=$PF plant_fallback_coverage=$PFC webtest=$W)"
exit 66
