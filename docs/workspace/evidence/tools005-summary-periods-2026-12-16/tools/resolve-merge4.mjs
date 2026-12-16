// Merge 4 resolver: origin/main (e4fdeb522, PR #2493 "ai coaching") claims migration step 54, which this
// unit occupies, so main keeps 54 and this unit's two steps move to 55 and 56 — the same resolution merge 2
// applied when main took 53. Nothing is dropped: every block either takes both sides (a pure union) or an
// explicit merged text, and the script refuses if a block's expected content is not where it was predicted.
//
// usage: node resolve-merge4.mjs --dir e2e-tmp/m4-conflicts     (validate against the extracted blobs)
//        node resolve-merge4.mjs --repo                          (resolve the checked-out conflicted files)
//        node resolve-merge4.mjs --sweep                         (renumber the files git merged silently)
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { execSync } from "node:child_process";

const MODE = process.argv.includes("--repo") ? "repo" : process.argv.includes("--sweep") ? "sweep" : process.argv.includes("--audit") ? "audit" : "dir";
const DIR = "e2e-tmp/m4-conflicts";
const flat = (p) => p.replace(/\//g, "_");

// Coaches keep 54; the summarization-periods cell becomes 55 and the summary register 56.
const COACH = "ai-coaching-session-store";
const PERIODS = "project-administration-summarize-periods";
const REGISTER = "project-summary-register";

// --- 1. the conflicted blocks, in file order, each guarded by a string that must appear in it ---------
const BOTH = { union: true };
const BLOCKS = {
  "src/construction_pm/deployment/migrations.py": [
    // One side adds _initialize_summary_register, the other _initialize_coaching_session_store. Keep both.
    { guard: /overwriting any previously calculated summary values/, ...BOTH },
    {
      guard: /project-administration-summarize-periods/,
      text: `        "ai-coaching-session-store",
        1,
        _initialize_coaching_session_store,
    ),
    MigrationStep(
        55,
        "${PERIODS}",
        1,
        _initialize_summarize_periods,
    ),
    MigrationStep(56, "${REGISTER}", 1, _initialize_summary_register),`,
    },
  ],
  "tests/test_migrations_admin_categories.py": [
    {
      guard: /converges on all twenty-four/,
      text: `    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the AI
    # coaching-session register), 55 (the Admin Preferences summarization-periods cell) and 56 (the summary
    # register) are pending too, and the registry runs the steps in version order, so a boot past step 31
    # converges on all twenty-five.`,
    },
    { guard: /^ {8}55,$/m, text: `        55,\n        56,` },
  ],
  "tests/test_migrations_ai_action_idempotency.py": [
    {
      guard: /not that it is the last entry/,
      text: `    # Steps 53 (the external-application dictionary), 54 (the AI coaching-session register), 55 (the
    # summarization-periods cell) and 56 (the summary register) were appended after this one, so the claim
    # here is that this register holds its own slot, not that it is the last entry.`,
    },
    {
      guard: /a boot from the deployed state applies all four/,
      text: `def test_a_database_recorded_through_step_51_applies_the_pending_steps() -> None:
    # This is the deployed ledger: fifty-one recorded steps. Steps 53 (the external-application
    # dictionary), 54 (the AI coaching-session register), 55 (the Admin Preferences
    # summarization-periods cell) and 56 (the summary register) were appended after this one, so a boot
    # from the deployed state applies all five pending steps, in version order.`,
    },
    {
      guard: /\[52, 53, 54, 55\]/,
      text: `    assert [step["version"] for step in report.applied] == [52, 53, 54, 55, 56]
    assert [step["name"] for step in report.applied] == _PENDING_NAMES`,
    },
    {
      guard: /\[52, 53, 54, 55\]/,
      text: `        assert [step["version"] for step in report.applied] == [52, 53, 54, 55, 56]
        assert [step["name"] for step in report.applied] == _PENDING_NAMES`,
    },
  ],
  "tests/test_migrations_baseline_registers.py": [
    {
      guard: /were appended after the/,
      text: `    # external-application dictionary), 54 (the AI coaching-session register), 55 (the Admin
    # Preferences summarization-periods cell) and 56 (the summary register) were appended after the global
    # change registers, and the registry runs in version order.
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
        56,`,
    },
  ],
  "tests/test_migrations_consent_notices.py": [
    {
      guard: /applies all twenty of them/,
      text: `    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the AI
    # coaching-session register), 55 (the Admin Preferences summarization-periods cell) and 56 (the summary
    # register) follow the consent register, so a database recorded through step 35 now applies all
    # twenty-one of them.`,
    },
    { guard: /^ {8}55,$/m, text: `            55,\n            56,` },
  ],
  "tests/test_migrations_financial_periods.py": [
    {
      guard: /converges on\s*$|the whole tail/,
      text: `    # external-application dictionary), step 54 (the AI coaching-session register), step 55 (the Admin
    # Preferences summarization-periods cell) and step 56 (the summary register), so a boot recorded through
    # the currency step converges on the whole tail.`,
    },
    { guard: /^ {8}55,$/m, text: `            55,\n            56,` },
  ],
  "tests/test_migrations_global_change_registers.py": [
    {
      guard: /land on the same boot/,
      text: `    # external-application dictionary), 54 (the AI coaching-session register), 55 (the Admin
    # Preferences summarization-periods cell) and 56 (the summary register) land on the same boot, in
    # version order.
    assert [step["version"] for step in report.applied] == [
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,`,
    },
  ],
  "tests/test_migrations_identity_account_columns.py": [
    {
      guard: /are pending on the same/,
      text: `    # Steps 48 to 56 (the global change, tracking-layout, leveling-log, OAuth
    # authorization server and proposals-idempotency registers, the external-application dictionary, the
    # AI coaching-session register, the summarization-periods cell and the summary register) are pending on
    # the same boot, and the registry runs in version order.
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
        56,`,
    },
    {
      guard: /^ {12}55,$/m,
      text: `            47,
            48,
            49,
            50,
            51,
            52,
            53,
            54,
            55,
            56,`,
    },
    {
      guard: new RegExp(PERIODS),
      text: `                "${COACH}",
                "${PERIODS}",
                "${REGISTER}",`,
    },
  ],
  "tests/test_migrations_oauth_authorization.py": [
    {
      guard: /all follow the global change step/,
      text: `    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the
    # external-application dictionary), 54 (the AI coaching-session register), 55 (the Admin Preferences
    # summarization-periods cell) and 56 (the summary register) all follow the global change step, and the
    # registry runs in version order.
    assert [step["version"] for step in report.applied] == [
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,`,
    },
  ],
  "tests/test_migrations_report_organizations.py": [
    {
      guard: /now close the registry/,
      text: `    # Steps 48 to 56 (the global change, tracking-layout, leveling-log, OAuth
    # authorization server, proposals-idempotency and external-application registers, the AI
    # coaching-session register, the summarization-periods cell and the summary register) now close the
    # registry.
    assert len(PRODUCTION_STEPS) == 56`,
    },
    { guard: /^ {8}55,$/m, text: `            55,\n            56,` },
  ],
  "tests/test_migrations_tracking_registers.py": [
    {
      guard: /all follow the global change step/,
      text: `    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the
    # external-application dictionary), 54 (the AI coaching-session register), 55 (the Admin Preferences
    # summarization-periods cell) and 56 (the summary register) all follow the global change step, and the
    # registry runs in version order.
    assert [step["version"] for step in report.applied] == [
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,`,
    },
    {
      guard: new RegExp(PERIODS),
      text: `            "${COACH}",
            "${PERIODS}",
            "${REGISTER}",`,
    },
  ],
};

// --- 2. the regions git merged without a conflict, where only one side looked stale --------------------
const SWEEP = [
  {
    path: "tests/test_migrations_ai_action_idempotency.py",
    from: `    "external-application-dictionary",\n    "${PERIODS}",`,
    to: `    "external-application-dictionary",\n    "${COACH}",\n    "${PERIODS}",`,
    expect: 1,
  },
];

// Files git merged without a conflict, where every "step 54/55" names THIS unit's steps and therefore moves
// with them. The conflicted files are deliberately absent: their step 54 is main's coaching register, and a
// blanket shift there would rewrite another line's meaning.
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
const STEP_REF = /(\b(?:step|steps|Step|Steps)\s+)(5[45])\b/g;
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
    out.push(spec.union ? [...ours, "", ...theirs].join("\n") : spec.text);
  }
  if (block + 1 !== specs.length) throw new Error(`${name}: found ${block + 1} blocks, mapped ${specs.length}`);
  const text = out.join("\n");
  if (/^(<<<<<<<|=======|>>>>>>>)/m.test(text)) throw new Error(`${name}: a marker survived`);
  return { text, nl };
}

let done = 0;
const fail = [];
if (MODE === "dir") {
  for (const name of Object.keys(BLOCKS)) {
    const f = `${DIR}/${flat(name)}`;
    if (!existsSync(f)) { fail.push(`missing ${f}`); continue; }
    const { text } = resolveOne(name, readFileSync(f, "utf8"));
    let emitted = text;
    for (const s of SWEEP.filter((x) => x.path === name)) {
      const n = emitted.split(s.from).length - 1;
      if (n !== s.expect) { fail.push(`${name}: sweep anchor found ${n}x, expected ${s.expect}`); continue; }
      emitted = emitted.replace(s.from, s.to);
    }
    mkdirSync("e2e-tmp/m4-resolved", { recursive: true });
    writeFileSync(`e2e-tmp/m4-resolved/${flat(name)}`, emitted);
    const versions = [...text.matchAll(/^\s*(\d{2}),$/gm)].map((m) => Number(m[1]));
    const step = (text.match(/len\(PRODUCTION_STEPS\) == (\d+)/) || [, "?"])[1];
    console.log(`OK ${name} lines=${text.split("\n").length} coaching=${(text.match(new RegExp(COACH, "g")) || []).length} numbers_seen=${versions.length ? Math.max(...versions) : "-"} len_assert=${step}`);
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
  const P = "step 5[456]|steps 5[456]|_STEP_VERSION = 5[456]|step-5[456]|step5[456]";
  const SCOPE = ["src", "tests", "apps/web/src", "docs/workspace/evidence/tools005-summary-periods-2026-12-16", "docs/workspace/architecture"];
  const files = execFileSync("git", ["grep", "-l", "-E", P, "--", ...SCOPE], { encoding: "utf8" }).split(/\r?\n/).filter(Boolean);
  console.log(`files_with_step_refs=${files.length}`);
  for (const f of files) {
    const hits = execFileSync("git", ["grep", "-n", "-E", P, "--", f], { encoding: "utf8" })
      .split(/\r?\n/).filter(Boolean).map((l) => l.replace(/^/, "  "));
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
    const versionAnchor = text.match(/^_STEP_VERSION = (5[45])$/m);
    if (versionAnchor) {
      text = text.replace(versionAnchor[0], `_STEP_VERSION = ${Number(versionAnchor[1]) + 1}`);
      seen.push(`_STEP_VERSION ${versionAnchor[1]} -> ${Number(versionAnchor[1]) + 1}`);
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
    const n = text.split(s.from).length - 1;
    if (n !== s.expect) { fail.push(`sweep ${s.path}: anchor found ${n}x, expected ${s.expect}`); continue; }
    writeFileSync(s.path, text.replace(s.from, s.to).replace(/\n/g, nl));
    console.log(`swept ${s.path}`);
    done += 1;
  }
}
console.log(`resolved=${done} fails=${fail.length}${fail.length ? "\n" + fail.join("\n") : ""}`);
process.exit(fail.length ? 1 : 0);
