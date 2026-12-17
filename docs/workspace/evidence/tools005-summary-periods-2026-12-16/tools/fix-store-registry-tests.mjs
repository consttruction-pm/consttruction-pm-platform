// Merge-5 maintenance for #2481's own registry test, in the shape merge 4 set for #2493's.
//
// tests/test_migrations_summarize_store.py was written while summarize-store-registers was the last step in
// PRODUCTION_STEPS. That is still true of the register itself — step 55, its DDL, its checksum and its revision
// are exactly as main landed them — but this unit's two steps now follow it: 56 (the Admin Preferences
// summarization-periods cell) and 57 (the summary register). Every assertion that reads PRODUCTION_STEPS[-1] or
// counts the registry as evidence of "55 is newest" therefore goes red on the merged tree while the thing it
// protects is untouched. The file's own header already states the rule this applies ("that number is a shared
// ledger position, not a private constant, so this file moves with the registry instead of asserting an older
// one"), and tests/test_migrations_ai_action_idempotency.py:161 and tests/test_migrations_coaching_sessions.py:167
// carry the same reworded claim for their slots. Line 3 hit the identical wall first:
// docs/workspace/evidence/line3-tools003-external-applications-2026-12-15/tools003-402cefa11-gates.txt.
//
// Nothing here weakens a claim. Each edit replaces a tail claim with the slot claim it was standing in for, and
// the idle-boot property is measured with the ledger recorded through the actual newest step, which is the state
// the test meant when nothing followed 55.
//
// usage: node fix-store-registry-tests.mjs          (patch the checked-out file)
//        node fix-store-registry-tests.mjs --check  (report anchors only, write nothing)
import { readFileSync, writeFileSync } from "node:fs";

const P = "tests/test_migrations_summarize_store.py";
const check = process.argv.includes("--check");

const EDITS = [
  {
    why: "module docstring: the pinned shape is a slot in a contiguous registry, not the last entry",
    from: `These tests pin the step to the shape that remedy has to keep: it is the newest version
of a contiguous registry, its body is the store's own three statements executed`,
    to: `These tests pin the step to the shape that remedy has to keep: it holds its own version in
a contiguous registry, its body is the store's own three statements executed`,
  },
  {
    why: "test 1 asserted 55 == len(PRODUCTION_STEPS) and 55 == PRODUCTION_STEPS[-1].version",
    from: `def test_the_registry_gains_exactly_one_new_newest_version() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION == len(PRODUCTION_STEPS)
    assert step.version == PRODUCTION_STEPS[-1].version`,
    to: `def test_the_registry_gains_exactly_one_new_version_at_its_own_slot() -> None:
    step = _step_by_name(_STEP_NAME)
    # TOOLS-005's summarization-periods cell (56) and summary register (57) were appended behind
    # this step when #2481 took slot 55, so the claim here is that the register holds its own slot
    # in a contiguous registry, not that the registry stops at it. Renamed from
    # test_the_registry_gains_exactly_one_new_newest_version, which is what this asserted while 55
    # was the tail.
    assert step.version == _STEP_VERSION
    assert step.version < PRODUCTION_STEPS[-1].version
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME`,
  },
  {
    why: "test 2 named the pending set it could see; 56 and 57 are pending on the same boot now",
    from: `def test_a_database_recorded_through_the_previous_step_applies_exactly_55() -> None:
    connection = _LedgerConnection(_recorded(_STEP_VERSION - 1))`,
    to: `def test_a_database_recorded_through_the_previous_step_applies_the_store_registers_first() -> None:
    # This is the deployed ledger: every step through 54 recorded. Steps 56 (the summarization-
    # periods cell) and 57 (the summary register) were appended behind this one, so a boot from
    # that state applies the store registers first and the two steps that follow, in version
    # order. Renamed from ..._applies_exactly_55.
    connection = _LedgerConnection(_recorded(_STEP_VERSION - 1))`,
  },
  {
    why: "the applied list on that boot is [55, 56, 57], and 55 still arrives first and once",
    from: `    assert [step["version"] for step in report.applied] == [_STEP_VERSION]
    assert [step["name"] for step in report.applied] == [_STEP_NAME]
    assert report.failed == ()`,
    to: `    assert [step["version"] for step in report.applied] == [_STEP_VERSION, 56, 57]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
        "project-administration-summarize-periods",
        "project-summary-register",
    ]
    assert report.failed == ()`,
  },
  {
    why: "test 3's idle boot assumed nothing followed 55; record through the real tail instead",
    from: `def test_a_recorded_step_55_is_never_re_run() -> None:
    connection = _LedgerConnection(_recorded(_STEP_VERSION))`,
    to: `def test_a_recorded_step_55_is_never_re_run() -> None:
    # The idle state is a ledger with nothing pending on it. Two steps were appended behind this
    # one, so recording through 55 alone now leaves work on the boot; the ledger is recorded
    # through the newest step, and the claim stays exactly what it was: 55 is never re-run and an
    # idle boot emits no summarize statement.
    connection = _LedgerConnection(_recorded(len(PRODUCTION_STEPS)))`,
  },
  {
    why: "the double now reads the newest recorded version, which is the tail of the ledger fixture",
    from: `    assert _STEP_VERSION in report.already_applied
    assert report.ledger_version == _STEP_VERSION`,
    to: `    assert _STEP_VERSION in report.already_applied
    assert report.ledger_version == len(PRODUCTION_STEPS)`,
  },
];

const raw = readFileSync(P, "utf8");
const nl = raw.includes("\r\n") ? "\r\n" : "\n";
let text = raw.replace(/\r\n/g, "\n");
const misses = [];
for (const [i, e] of EDITS.entries()) {
  const n = text.split(e.from).length - 1;
  if (n !== 1) {
    misses.push(`edit ${i + 1} (${e.why}): anchor found ${n}x, expected 1`);
    continue;
  }
  if (check) {
    console.log(`ok edit ${i + 1}: ${e.why}`);
    continue;
  }
  text = text.replace(e.from, e.to);
  console.log(`patched edit ${i + 1}: ${e.why}`);
}
if (misses.length) {
  for (const m of misses) console.error("REFUSED " + m);
  process.exit(1);
}
if (check) {
  console.log("check_only=1 edits=6 all anchors unique");
  process.exit(0);
}
if (/^(<<<<<<<|=======|>>>>>>>)/m.test(text)) throw new Error("a marker is present in the file");
writeFileSync(P, text.replace(/\n/g, nl));
console.log(`patched ${P}: edits=${EDITS.length} eol=${nl === "\r\n" ? "CRLF" : "LF"}`);
