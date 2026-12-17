// Merge-4 maintenance for the coaching line's own registry test. PR #2493 wrote tests/test_migrations_coaching_sessions.py
// while ai-coaching-session-store was the last step in the registry, so two of its assertions describe the tail of
// PRODUCTION_STEPS. This unit's steps now follow that register (55 and 56), which makes those two assertions
// false while leaving the register itself untouched: step 54, its DDL, its checksum and its revision are
// exactly as main landed them. The edit mirrors what tests/test_migrations_ai_action_idempotency.py already
// says about its own slot ("the claim here is that this register holds its own slot, not that it is the last
// entry"), which is the standing shape every appended step leaves behind - see line 3's own
// docs/workspace/evidence/line3-tools003-external-applications-2026-12-15/tools003-402cefa11-gates.txt, where
// the same tail assertion failed for the same reason. Anchors are matched exactly and the script refuses on any
// surprise, so it cannot rewrite anything it did not predict.
import { readFileSync, writeFileSync } from "node:fs";

const P = "tests/test_migrations_coaching_sessions.py";
const raw = readFileSync(P, "utf8");
const nl = raw.includes("\r\n") ? "\r\n" : "\n";
let text = raw.replace(/\r\n/g, "\n");

const EDITS = [
  {
    from: `    # Step 53 (the external-application dictionary) precedes this one, so the claim here is that
    # this register holds its own slot at the tail, not that the registry stops at some number.
    assert PRODUCTION_STEPS[-1].version == step.version`,
    to: `    # Step 53 (the external-application dictionary) precedes this one, and steps 55 (the Admin
    # Preferences summarization-periods cell) and 56 (the summary register) were appended behind it when
    # this register took slot 54, so the claim here is that this register holds its own slot, not that the
    # registry stops at some number.
    assert PRODUCTION_STEPS[-1].version > step.version`,
  },
  {
    from: `def test_a_database_recorded_through_step_53_applies_only_the_coaching_step() -> None:
    # This is the deployed ledger: every step up to the external-application dictionary
    # recorded, nothing else pending.`,
    to: `def test_a_database_recorded_through_step_53_applies_the_coaching_step_and_the_steps_after_it() -> None:
    # This is the deployed ledger: every step up to the external-application dictionary recorded.
    # Steps 55 and 56 were appended behind this register, so a boot from that state applies the coaching
    # register and the two steps that follow it, in version order.`,
  },
  {
    from: `    assert [step["version"] for step in report.applied] == [54]
    assert [step["name"] for step in report.applied] == [_STEP_NAME]`,
    to: `    assert [step["version"] for step in report.applied] == [54, 55, 56]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
        "project-administration-summarize-periods",
        "project-summary-register",
    ]`,
  },
];

for (const [i, e] of EDITS.entries()) {
  const n = text.split(e.from).length - 1;
  if (n !== 1) throw new Error(`edit ${i + 1}: anchor found ${n}x, expected 1`);
  text = text.replace(e.from, e.to);
}
if (/^(<<<<<<<|=======|>>>>>>>)/m.test(text)) throw new Error("a marker is present in the file");
writeFileSync(P, text.replace(/\n/g, nl));
console.log(`patched ${P}: edits=${EDITS.length} eol=${nl === "\r\n" ? "CRLF" : "LF"}`);
