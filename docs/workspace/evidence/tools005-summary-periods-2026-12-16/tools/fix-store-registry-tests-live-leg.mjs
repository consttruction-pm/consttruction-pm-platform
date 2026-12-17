// Second pass over #2481's tail claims, found by the LIVE python leg and by nothing else.
//
// fix-store-registry-tests.mjs converted three claims in tests/test_migrations_summarize_store.py, and the tree
// then measured green: 78 passed / 45 skipped. That number was a no-DSN measurement. The live leg (leg A, with a
// real Postgres) reached test_the_step_converges_the_out_of_registry_shape_without_moving_it and went red, because
// that test's convergence boot is `apply_migrations(connection)` over the whole registry:
//
//   main:      steps 1..55, the last of them this step -> report.applied == [55]            (true)
//   merge 5:   steps 1..57, this unit added 56 and 57  -> report.applied == [55, 56, 57]    (false)
//
// The file itself is byte-comparable to main's and its `_STEP = _STEP_VERSION = 55` is correct, so this is not a
// bad constant: it is a test whose meaning is "step 55 converges onto hand-applied DDL without re-cutting it",
// stated with an unbounded call because 55 used to be the end of the ledger. Bounding the boot to this step's own
// slot is what keeps main's assertion set ([_STEP_VERSION], schema_hash == hand_hash, table_count == hand_tables,
// ledger row 55) true for the reason the test was written. Relaxing them to accept three steps would have
// destroyed the claim — the fingerprint this test preserves is precisely the one at step 55.
//
// Then the test gains a continuation this unit owes: 56 and 57 now live behind this slot, so the merged tree must
// be shown to leave the two out-of-registry registers alone. Asserted, not assumed, because nothing on the
// pre-merge registry spoke for those two lines.
//
// usage: node fix-store-registry-tests-live-leg.mjs [--check]
import { readFileSync, writeFileSync } from "node:fs";

const P = "tests/test_migrations_summarize_store.py";
const EDITS = [
  {
    from: '        assert hand_tables == pre_tables + 2\n\n        report = apply_migrations(connection)\n        assert [step["version"] for step in report.applied] == [_STEP_VERSION]',
    to: '        assert hand_tables == pre_tables + 2\n\n' +
      '        # Merge 5 put two steps behind this one. An unbounded boot no longer answers with [55], it\n' +
      '        # answers with [55, 56, 57] and re-cuts the fingerprint this test exists to preserve, so the\n' +
      '        # convergence boot is bounded to this step\'s own slot. Bounded, every assertion below is the\n' +
      '        # assertion main wrote, for the reason main wrote it.\n' +
      '        report = apply_migrations(connection, steps=PRODUCTION_STEPS[:_STEP_VERSION])\n' +
      '        assert [step["version"] for step in report.applied] == [_STEP_VERSION]',
  },
  {
    from: '        idle = apply_migrations(connection)\n        assert idle.applied == ()\n        assert idle.drift is None, idle.drift',
    to: '        # "Idle" now has two meanings — nothing left at this slot, nothing left in the ledger — and\n' +
      '        # merge 5 made them different statements. This one is about the slot.\n' +
      '        idle = apply_migrations(connection, steps=PRODUCTION_STEPS[:_STEP_VERSION])\n' +
      '        assert idle.applied == ()\n' +
      '        assert idle.drift is None, idle.drift',
  },
  {
    from: '        assert int(last[0]) == _STEP_VERSION\n    finally:',
    to: '        assert int(last[0]) == _STEP_VERSION\n\n' +
      '        # What this branch\'s own steps do to the shape above, since they now exist behind it: a full\n' +
      '        # boot finds nothing to undo here and leaves both registers standing. Asserted rather than\n' +
      '        # assumed — before merge 5 there was nothing after 55 to test.\n' +
      '        rest = apply_migrations(connection)\n' +
      '        assert [s.version for s in rest.applied] == list(\n' +
      '            range(_STEP_VERSION + 1, len(PRODUCTION_STEPS) + 1)\n' +
      '        ), rest.applied\n' +
      '        assert rest.failed == (), rest.failed\n' +
      '        after = _tables(connection)\n' +
      '        assert {"project_summary_rollup", "project_summarize_state"} <= after, sorted(after)\n' +
      '        kept = connection.execute(\n' +
      '            f"SELECT name FROM cubi_schema_migration WHERE version = {_STEP_VERSION}"\n' +
      '        ).fetchone()\n' +
      '        assert kept[0] == _STEP_NAME, kept\n' +
      '    finally:',
  },
];

const raw = readFileSync(P, "utf8");
const nl = raw.includes("\r\n") ? "\r\n" : "\n";
let text = raw.replace(/\r\n/g, "\n");
if (text.includes("steps=PRODUCTION_STEPS[:_STEP_VERSION])\n        assert [step[\"version\"]")) {
  console.log("already_repaired=yes");
  process.exit(0);
}
for (const e of EDITS) {
  const n = text.split(e.from).length - 1;
  if (n !== 1) {
    console.error(`REFUSED: anchor found ${n}x, expected 1\n  ${e.from.slice(0, 80)}`);
    process.exit(1);
  }
  text = text.replace(e.from, e.to);
}
if (/^(<<<<<<<|=======|>>>>>>>)/m.test(text)) throw new Error("a conflict marker is present in the file");
console.log(`anchors_unique=yes edits=${EDITS.length} bounded_boots=${text.split("apply_migrations(connection, steps=PRODUCTION_STEPS[:_STEP_VERSION])").length - 1}`);
if (process.argv.includes("--check")) process.exit(0);
writeFileSync(P, text.replace(/\n/g, nl));
console.log(`patched ${P} eol=${nl === "\r\n" ? "CRLF" : "LF"}`);
