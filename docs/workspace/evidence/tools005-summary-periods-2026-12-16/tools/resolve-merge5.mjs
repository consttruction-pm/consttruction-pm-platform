// Merge 5 resolver: origin/main (de89f2420, PR #2481 "summarize-store-registers") claims migration step 55,
// which this unit held after merge 4, so main keeps 55 and this unit's two steps move to 56 and 57 — the third
// time the same rule was applied (merge 2 gave 53 to TOOLS-003, merge 4 gave 54 to #2493). Nothing is dropped:
// every block either takes both sides or an explicit merged text, and the script refuses when a block's expected
// content is not where the merge-tree prediction put it.
//
// Twelve paths conflict, all of them the registry-tail witnesses: migrations.py plus eleven
// tests/test_migrations_*.py. The acceptance matrix does not conflict this time, so no other line's document is
// opened by this script.
//
// usage: node resolve-merge5.mjs --dir            (validate against e2e-tmp/m5-conflicts, writes m5-resolved)
//        node resolve-merge5.mjs --repo           (resolve the checked-out conflicted files)
//        node resolve-merge5.mjs --sweep          (renumber the files git merged silently)
//        node resolve-merge5.mjs --audit          (census surviving step digits in this unit's scope)
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const MODE = process.argv.includes("--repo")
  ? "repo"
  : process.argv.includes("--sweep")
    ? "sweep"
    : process.argv.includes("--audit")
      ? "audit"
      : "dir";
const DIR = "e2e-tmp/m5-conflicts";
const flat = (p) => p.replace(/\//g, "_");

// #2481 keeps 55; the summarization-periods cell becomes 56 and the summary register 57.
const STORE = "summarize-store-registers";
const COACH = "ai-coaching-session-store";
const PERIODS = "project-administration-summarize-periods";
const REGISTER = "project-summary-register";

// --- 1. the conflicted blocks, in file order, each guarded by a string that must appear in it -----------
const BLOCKS = {
  "src/construction_pm/deployment/migrations.py": [
    {
      guard: new RegExp(STORE),
      text: `        "${STORE}",
        1,
        _initialize_summarize_store_registers,
    ),
    MigrationStep(
        56,
        "${PERIODS}",
        1,
        _initialize_summarize_periods,
    ),
    MigrationStep(57, "${REGISTER}", 1, _initialize_summary_register),`,
    },
  ],
  "tests/test_migrations_admin_categories.py": [
    {
      guard: /converges on all twenty-(four|five)/,
      text: `    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the AI
    # coaching-session register), 55 (the summarize store registers), 56 (the Admin Preferences
    # summarization-periods cell) and 57 (the summary register) are pending too, and the registry runs the
    # steps in version order, so a boot past step 31 converges on all twenty-six.`,
    },
    { guard: /^ {8}56,$/m, text: `        56,\n        57,` },
  ],
  "tests/test_migrations_ai_action_idempotency.py": [
    {
      guard: /not that it is the last entry/,
      text: `    # Steps 53 (the external-application dictionary, TOOLS-003), 54 (the AI coaching-session
    # register, #2493), 55 (the summarize store registers, #2481), 56 (the Admin Preferences
    # summarization-periods cell) and 57 (the summary register) were appended after this one, so the claim
    # here is that this register holds its own slot, not that it is the last entry.
    # Rule 2 says a later change arrives as a new version, which is exactly why this step keeps
    # version 52 rather than being renumbered or re-run.
    assert PRODUCTION_STEPS[51].version == step.version`,
    },
    {
      guard: /still pending|applies all five pending steps/,
      text: `def test_a_database_recorded_through_step_51_applies_the_steps_after_it() -> None:
    # This is the deployed ledger: fifty-one recorded steps. Steps 53 (the external-application
    # dictionary), 54 (the AI coaching-session register), 55 (the summarize store registers), 56 (the Admin
    # Preferences summarization-periods cell) and 57 (the summary register) were appended after this one, so
    # a boot from the deployed state applies all six pending steps, in version order.`,
    },
    {
      guard: /\[52, 53, 54, 55\]/,
      text: `    # 53 is the external-application dictionary, 54 the AI coaching-session register, 55 the summarize
    # store registers, 56 the summarization-periods cell and 57 the summary register; all five are pending
    # here for the same reason 52 is.
    assert [step["version"] for step in report.applied] == [52, 53, 54, 55, 56, 57]
    assert [step["name"] for step in report.applied] == _PENDING_NAMES`,
    },
    {
      guard: /\[52, 53, 54, 55\]/,
      text: `        assert [step["version"] for step in report.applied] == [52, 53, 54, 55, 56, 57]
        assert [step["name"] for step in report.applied] == _PENDING_NAMES`,
    },
  ],
  "tests/test_migrations_baseline_registers.py": [
    {
      guard: /were appended after the global change registers/,
      text: `    # external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) and 57 (the summary register) were
    # appended after the global change registers, and the registry runs in version order, so a boot recorded
    # through the gateway step applies all of the steps that followed it.
    assert [step["version"] for step in report.applied] == [
        46,
        47,
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,`,
    },
  ],
  "tests/test_migrations_coaching_sessions.py": [
    {
      guard: /slot in the tail region|were appended behind it/,
      text: `    # Step 53 (the external-application dictionary) precedes this one, and steps 55 (#2481's summarize
    # store registers), 56 (the Admin Preferences summarization-periods cell) and 57 (the summary register)
    # were appended behind it when this register took slot 54, so the claim here is that this register holds
    # its own slot in the tail region, not that the registry stops at some number.`,
    },
    {
      guard: /applies the_coaching_step|nothing else pending/,
      text: `def test_a_database_recorded_through_step_53_applies_the_coaching_step_and_what_follows() -> None:
    # This is the deployed ledger: every step up to the external-application dictionary recorded.
    # Steps 55, 56 and 57 were appended behind this register, so a boot from that state applies the coaching
    # register and the three steps that follow it, in version order.`,
    },
    {
      guard: /\[54, 55\]/,
      text: `    # Steps 55 (#2481's summarize store registers), 56 and 57 (this unit's periods cell and summary
    # register) are pending on the same boot, so the claim here is that the coaching register arrives first
    # and arrives once.
    assert [step["version"] for step in report.applied] == [54, 55, 56, 57]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
        "${STORE}",
        "${PERIODS}",
        "${REGISTER}",`,
    },
  ],
  "tests/test_migrations_consent_notices.py": [
    {
      guard: /applies all twenty of them/,
      text: `    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the AI
    # coaching-session register), 55 (the summarize store registers), 56 (the Admin Preferences
    # summarization-periods cell) and 57 (the summary register) follow the consent register, so a database
    # recorded through step 35 now applies all twenty-two of them.`,
    },
    { guard: /^ {8}55,$/m, text: `        55,\n        56,\n        57,` },
  ],
  "tests/test_migrations_financial_periods.py": [
    {
      guard: /converges on the whole tail|the whole tail/,
      text: `    # external-application dictionary), step 54 (the AI coaching-session register), step 55 (the
    # summarize store registers), step 56 (the Admin Preferences summarization-periods cell) and step 57 (the
    # summary register), so a boot recorded through the currency step converges on the whole tail.`,
    },
    { guard: /^ {8}55,$/m, text: `        55,\n        56,\n        57,` },
  ],
  "tests/test_migrations_global_change_registers.py": [
    {
      guard: /land on the same boot/,
      text: `    # external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) and 57 (the summary register) land on
    # the same boot, in version order.
    assert [step["version"] for step in report.applied] == [
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,`,
    },
  ],
  "tests/test_migrations_identity_account_columns.py": [
    {
      guard: /are pending on the same boot/,
      text: `    # Steps 48 to 57 (the global change, tracking-layout, leveling-log, OAuth
    # authorization server and proposals-idempotency registers, the external-application dictionary, the
    # AI coaching-session register, the summarize store registers, the summarization-periods cell and the
    # summary register) are pending on the same boot, and the registry runs in version order.
    assert [step["version"] for step in report.applied] == [
        47,
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,`,
    },
    {
      guard: /^ {12}47, 48/m,
      text: `            47,
            48,
            49,
            50,
            51,
            52,
            53,
            54,
            55,
            56,
            57,`,
    },
    {
      guard: new RegExp(STORE),
      text: `            "${COACH}",
            "${STORE}",
            "${PERIODS}",
            "${REGISTER}",`,
    },
  ],
  "tests/test_migrations_oauth_authorization.py": [
    {
      guard: /all follow the global change step/,
      text: `    # 51 (the OAuth authorization server), 52 (the proposals idempotency column) and 53
    # (the external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) and 57 (the summary register) all
    # follow the global change step, and the registry runs in version order.
    assert [step["version"] for step in report.applied] == [
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,`,
    },
  ],
  "tests/test_migrations_report_organizations.py": [
    {
      guard: /now close the registry/,
      text: `    # Steps 48 to 57 (the global change, tracking-layout, leveling-log, OAuth
    # authorization server, proposals-idempotency and external-application registers, the AI
    # coaching-session register, the summarize store registers, the summarization-periods cell and the
    # summary register) now close the registry.
    assert len(PRODUCTION_STEPS) == 57`,
    },
    { guard: /^ {8}55,$/m, text: `        55,\n        56,\n        57,` },
  ],
  "tests/test_migrations_tracking_registers.py": [
    {
      guard: /all follow the global change step/,
      text: `    # external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) and 57 (the summary register) all
    # follow the global change step, and the registry runs in version order.
    assert [step["version"] for step in report.applied] == [
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,`,
    },
    {
      guard: new RegExp(STORE),
      text: `        "${COACH}",
        "${STORE}",
        "${PERIODS}",
        "${REGISTER}",`,
    },
  ],
};

// --- 2. regions git merged without a conflict, where main's step 55 has to join the list -----------------
const SWEEP = [
  {
    path: "tests/test_migrations_ai_action_idempotency.py",
    from: `# Steps 53 to 56 were appended after this one, so a boot from the deployed ledger reports\n# all five in version order.`,
    to: `# Steps 53 to 57 were appended after this one, so a boot from the deployed ledger reports\n# all six in version order.`,
    expect: 1,
  },
  {
    path: "tests/test_migrations_ai_action_idempotency.py",
    from: `    "${COACH}",\n    "${PERIODS}",`,
    to: `    "${COACH}",\n    "${STORE}",\n    "${PERIODS}",`,
    expect: 1,
  },
  {
    // #2481 pinned the tail to its own step; after this merge the tail is this unit's register again.
    path: "tests/test_migrations_ai_action_idempotency.py",
    from: `    assert PRODUCTION_STEPS[-1].name == "${STORE}"`,
    to: `    assert PRODUCTION_STEPS[-1].name == "${REGISTER}"`,
    expect: 1,
  },
];

// Files git merged without a conflict, where every "step 55/56" names THIS unit's steps and therefore moves
// with them. The twelve conflicted paths are deliberately absent: their step 55 is main's store register, and a
// blanket shift there would rewrite another line's meaning. tests/test_migrations_summarize_store.py is absent
// for the same reason — it is #2481's own file and its 55 does not move.
const RENUMBER = [
  "src/construction_pm/summarize.py",
  "src/construction_pm/summarize_postgres.py",
  "src/construction_pm/http/production_composition.py",
  "tests/test_migrations_summary_register.py",
  "tests/test_summarize_periods_v26.py",
  "tests/test_summarize_postgres.py",
  "tests/test_admin_general_options_v26.py",
  "tests/test_postgres_administration_store.py",
  "apps/web/src/workspace-administration.ts",
  "apps/web/src/workspace-administration.test.ts",
];
const STEP_REF = /(\b(?:step|steps|Step|Steps)[ -])(5[56])\b/g;
const shiftRefs = (text) => {
  const seen = [];
  const out = text.replace(STEP_REF, (m, pre, num) => {
    seen.push(`${pre}${num} -> ${pre}${Number(num) + 1}`);
    return pre + String(Number(num) + 1);
  });
  return { out, seen };
};

function resolveOne(name, raw) {
  const specs = BLOCKS[name];
  if (!specs) throw new Error(`no block map for ${name}`);
  const nl = raw.includes("\r\n") ? "\r\n" : "\n";
  const lines = raw.replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let i = 0;
  let block = -1;
  while (i < lines.length) {
    if (!lines[i].startsWith("<<<<<<<")) { out.push(lines[i]); i += 1; continue; }
    block += 1;
    const spec = specs[block];
    if (!spec) throw new Error(`${name}: unexpected block ${block + 1} (map has ${specs.length})`);
    const ours = [];
    const theirs = [];
    let side = ours;
    i += 1;
    while (i < lines.length && !lines[i].startsWith(">>>>>>>")) {
      if (lines[i] === "=======") { side = theirs; i += 1; continue; }
      side.push(lines[i]);
      i += 1;
    }
    i += 1; // the >>>>>>> line
    const body = [...ours, ...theirs].join("\n");
    if (!spec.guard.test(body)) {
      throw new Error(`${name} block ${block + 1}: guard ${spec.guard} does not match the block text`);
    }
    if (!ours.length && !theirs.length) {
      throw new Error(`${name} block ${block + 1}: both sides of the block are empty`);
    }
    out.push(spec.text.replace(/\$\{STORE\}/g, STORE).replace(/\$\{COACH\}/g, COACH).replace(/\$\{PERIODS\}/g, PERIODS).replace(/\$\{REGISTER\}/g, REGISTER));
  }
  if (block + 1 !== specs.length) throw new Error(`${name}: found ${block + 1} blocks, mapped ${specs.length}`);
  const text = out.join("\n");
  if (/^(<<<<<<<|=======|>>>>>>>)/m.test(text)) throw new Error(`${name}: a marker survived`);
  return { text, nl };
}

const SUBST = (s) => s.replace(/\$\{STORE\}/g, STORE).replace(/\$\{COACH\}/g, COACH).replace(/\$\{PERIODS\}/g, PERIODS).replace(/\$\{REGISTER\}/g, REGISTER);

let done = 0;
const fail = [];
if (MODE === "dir") {
  for (const name of Object.keys(BLOCKS)) {
    const f = `${DIR}/${flat(name)}`;
    if (!existsSync(f)) { fail.push(`missing ${f}`); continue; }
    const { text } = resolveOne(name, readFileSync(f, "utf8"));
    let emitted = text;
    for (const s of SWEEP.filter((x) => x.path === name)) {
      const n = emitted.split(SUBST(s.from)).length - 1;
      if (n !== s.expect) { fail.push(`${name}: sweep anchor found ${n}x, expected ${s.expect}`); continue; }
      emitted = emitted.replace(SUBST(s.from), SUBST(s.to));
    }
    mkdirSync("e2e-tmp/m5-resolved", { recursive: true });
    writeFileSync(`e2e-tmp/m5-resolved/${flat(name)}`, emitted);
    const versions = [...text.matchAll(/^\s*(\d{2}),$/gm)].map((m) => Number(m[1]));
    const lenAssert = (text.match(/len\(PRODUCTION_STEPS\) == (\d+)/) || [, "?"])[1];
    console.log(`OK ${name} lines=${text.split("\n").length} store=${(text.match(new RegExp(STORE, "g")) || []).length} numbers_max=${versions.length ? Math.max(...versions) : "-"} len_assert=${lenAssert}`);
    done += 1;
  }
} else if (MODE === "repo") {
  for (const name of Object.keys(BLOCKS)) {
    if (!existsSync(name)) { fail.push(`${name} is not present (no merge in progress?)`); continue; }
    const { text, nl } = resolveOne(name, readFileSync(name, "utf8"));
    writeFileSync(name, text.replace(/\n/g, nl));
    console.log(`resolved ${name}`);
    done += 1;
  }
} else if (MODE === "audit") {
  const { execFileSync } = await import("node:child_process");
  const P = "step 5[567]|steps 5[567]|_STEP_VERSION = 5[567]|step-5[567]|step5[567]";
  const SCOPE = ["src", "tests", "apps/web/src", "docs/workspace/evidence/tools005-summary-periods-2026-12-16", "docs/workspace/architecture"];
  const files = execFileSync("git", ["grep", "-l", "-E", P, "--", ...SCOPE], { encoding: "utf8" }).split(/\r?\n/).filter(Boolean);
  console.log(`files_with_step_refs=${files.length}`);
  for (const f of files) {
    const hits = execFileSync("git", ["grep", "-n", "-E", P, "--", f], { encoding: "utf8" })
      .split(/\r?\n/).filter(Boolean).map((l) => `  ${l}`);
    console.log(`${f}${hits.length ? "\n" + hits.join("\n").slice(0, 1400) : " (clean)"}`);
  }
} else {
  for (const f of RENUMBER) {
    if (!existsSync(f)) { fail.push(`renumber: ${f} missing`); continue; }
    const raw = readFileSync(f, "utf8");
    const nl = raw.includes("\r\n") ? "\r\n" : "\n";
    if (/^<<<<<<< /m.test(raw)) { fail.push(`renumber: ${f} still carries conflict markers`); continue; }
    const { out, seen } = shiftRefs(raw.replace(/\r\n/g, "\n"));
    let text = out;
    const versionAnchor = text.match(/^_STEP(_VERSION)? = (5[56])$/m);
    if (versionAnchor) {
      // The anchor matched a whole line, so the replacement has to echo the whole line: an earlier
      // revision rebuilt it from the optional group alone and turned `_STEP_VERSION = 56` into
      // `_VERSION = 57`, which the registry test then hit as a NameError.
      text = text.replace(versionAnchor[0], `_STEP${versionAnchor[1] || ""} = ${Number(versionAnchor[2]) + 1}`);
      seen.push(`_STEP${versionAnchor[1] || ""} ${versionAnchor[2]} -> ${Number(versionAnchor[2]) + 1}`);
    }
    if (/^<<<<<<< /m.test(text)) throw new Error(`${f}: marker appeared during the shift`);
    if (!seen.length) { console.log(`unchanged ${f}`); continue; }
    writeFileSync(f, text.replace(/\n/g, nl));
    console.log(`renumbered ${f}: ${seen.length} refs [${[...new Set(seen)].join("; ")}]`);
    done += 1;
  }
  for (const s of SWEEP) {
    if (!existsSync(s.path)) { fail.push(`sweep: ${s.path} missing`); continue; }
    const raw = readFileSync(s.path, "utf8");
    const nl = raw.includes("\r\n") ? "\r\n" : "\n";
    const text = raw.replace(/\r\n/g, "\n");
    const n = text.split(SUBST(s.from)).length - 1;
    if (n !== s.expect) { fail.push(`sweep ${s.path}: anchor found ${n}x, expected ${s.expect}`); continue; }
    writeFileSync(s.path, text.replace(SUBST(s.from), SUBST(s.to)).replace(/\n/g, nl));
    console.log(`swept ${s.path}`);
    done += 1;
  }
}
console.log(`resolved=${done} fails=${fail.length}${fail.length ? "\n" + fail.join("\n") : ""}`);
process.exit(fail.length ? 1 : 0);
