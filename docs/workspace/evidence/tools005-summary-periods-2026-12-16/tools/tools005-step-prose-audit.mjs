// Registry-aware audit: does any live prose attach a step number to a step that no longer holds it?
//
// Why this instrument exists. Merge 5 moved this unit's two steps to 56 and 57. The renumber pass rewrote the
// forms it was written for — `step 55`, `steps 55/56` — but not a bare digit inside an enumeration whose comment
// wraps across two lines, which is how tests/test_migrations_identity_account_columns.py:346 and
// tests/test_migrations_tracking_registers.py:221 describe the steps that follow them. Both read
// "54 (the summarization-periods cell) and 55 (the summary register)" on a tree where those are 56 and 57.
// A wrong step digit is the defect class this line has already paid for twice, so it is measured, not eyeballed.
//
// Scope is deliberate. The bundle's tools/, gates/, suite/, probes/, scripts/ and ci/ trees are NOT audited: an
// instrument or transcript from merge 2 names the slot that was true while its leg ran, and rewriting it would
// falsify the record rather than correct it. Only the tree that lands is held to the current numbering.
//
// --selftest exists because "stale=0" is worthless if the detector cannot fire: it feeds the scanner a line whose
// truth is known, and refuses the run unless the mutant is caught.
//
// usage: node tools005-step-prose-audit.mjs [--verbose] [--selftest]
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const VERBOSE = process.argv.includes("--verbose");
const SELFTEST = process.argv.includes("--selftest");
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SKIP_DIRS = new Set(["node_modules", ".git", "dist", "__pycache__", "artifacts", ".venv", "run02", "run03", "run04", "run05", "run06", "run07", "run08", "run09"]);
// Historical by construction: these hold the numbering of the moment they measured.
const EXCLUDED = [`${BUNDLE}/tools`, `${BUNDLE}/gates`, `${BUNDLE}/suite`, `${BUNDLE}/probes`, `${BUNDLE}/scripts`, `${BUNDLE}/ci`];
const SUFFIX = [".py", ".md", ".ts", ".mjs", ".sh"];

// --- the registry, read from the source of truth rather than from this file's memory ------------------------
const rawMig = readFileSync(join(ROOT, "src/construction_pm/deployment/migrations.py"), "utf8");
const mig = rawMig.replace(/\r\n/g, "\n");
const registry = new Map();
for (const m of mig.matchAll(/MigrationStep\(\s*(\d+)\s*,\s*"([^"]+)"/g)) registry.set(m[2], Number(m[1]));
if (registry.size < 50) throw new Error(`only ${registry.size} MigrationStep entries parsed — the extractor is wrong, not the tree`);

// Prose labels this line has actually seen, each mapped to the step it describes. Deliberately narrow: a keyword
// flags only when it identifies one step unambiguously, so the audit cannot invent a mismatch out of English.
const LABELS = [
  ["external-application-dictionary", ["external-application dictionary", "external application dictionary"]],
  ["ai-coaching-session-store", ["ai-coaching-session store", "ai coaching-session store", "coaching-session store", "coaching session store"]],
  ["summarize-store-registers", ["summarize-store registers", "summarize store registers", "store registers"]],
  ["project-administration-summarize-periods", ["summarization-periods cell", "summarization periods cell", "summarize-periods cell", "periods cell"]],
  ["project-summary-register", ["summary register"]],
  ["ai-action-idempotency-column", ["ai-action idempotency column", "idempotency column"]],
  ["oauth-authorization-server", ["oauth authorization server"]],
];
const DIGIT = /\b(\d{2})\s*\(\s*(?:the\s+)?([A-Za-z][A-Za-z \-]{3,70})\)/g;

// One line, and that line glued to its successor: the defect this file exists for is a label whose closing paren
// lands on the next comment line, which a single-line scan cannot see at all.
function scanLines(lines, rel, problems) {
  for (let i = 0; i < lines.length; i += 1) {
    for (const [src, offset] of [[lines[i], i], [(lines[i] + " " + (lines[i + 1] || "")).replace(/\s*#+\s*/g, " "), i]]) {
      for (const m of src.matchAll(DIGIT)) {
        const num = Number(m[1]);
        const label = m[2].toLowerCase().trim();
        for (const [name, keys] of LABELS) {
          if (!keys.some((k) => label.includes(k))) continue;
          const truth = registry.get(name);
          if (truth === undefined) throw new Error(`label "${label}" maps to ${name}, which is not in the registry`);
          if (truth !== num) {
            const hit = `${rel}:${offset + 1} says step ${num} for "${label}", the registry has ${name} at ${truth}`;
            if (!problems.includes(hit)) problems.push(hit);
          }
          break;
        }
      }
    }
  }
}

function walk(dir, acc = []) {
  for (const entry of readdirSync(dir)) {
    if (SKIP_DIRS.has(entry)) continue;
    const p = join(dir, entry);
    const rel = relative(ROOT, p).replace(/\\/g, "/");
    if (EXCLUDED.some((x) => rel.startsWith(x))) continue;
    if (statSync(p).isDirectory()) walk(p, acc);
    else if (SUFFIX.some((s) => rel.endsWith(s))) acc.push(rel);
  }
  return acc;
}

// --- the negative control: a mutant with a known answer, so a clean run means something ---------------------
if (SELFTEST) {
  const truth = registry.get("project-summary-register");
  const wrong = truth === 57 ? 55 : truth + 1;
  // Two shapes: the digit next to its label, and the merge-5 defect exactly — a label whose closing paren is on
  // the following comment line.
  const direct = [`        # Steps 53 (the external-application dictionary), ${wrong} (the summarization-periods cell)`];
  const split = [
    `        # Steps 53 (the external-application dictionary), ${wrong} (the Admin Preferences summarization-periods`,
    "        # cell) and " + truth + " (the summary register) also follow.",
  ];
  const caught = [];
  scanLines(direct, "<mutant-direct>", caught);
  const wrapped = [];
  scanLines(split, "<mutant-split>", wrapped);
  console.log(
    `selftest_registry_step_for_summary_register=${truth}\n` +
      `selftest_mutant_digit=${wrong}\n` +
      `selftest_direct_caught=${caught.length ? "yes" : "NO"}\n` +
      `selftest_split_label_caught=${wrapped.length ? "yes" : "NO"} (${wrapped.filter((w) => w.includes("<mutant-split>")).length} hit(s) from the wrapped form)`,
  );
  if (!caught.length || !wrapped.length) {
    console.error("SELFTEST FAILED: the auditor cannot see a digit it was handed — a clean audit would be vacuous");
    process.exit(1);
  }
  console.log("selftest=pass");
  process.exit(0);
}

const targets = [
  ...walk(join(ROOT, "tests")),
  ...walk(join(ROOT, "src")),
  ...walk(join(ROOT, "docs", "qa")),
];
for (const one of ["docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md", `${BUNDLE}/summary.md`]) {
  try {
    readFileSync(join(ROOT, one), "utf8");
    targets.push(one);
  } catch {
    /* not present in this checkout */
  }
}

const problems = [];
let scanned = 0;
for (const rel of new Set(targets)) {
  const text = readFileSync(join(ROOT, rel), "utf8").replace(/\r\n/g, "\n");
  scanned += 1;
  scanLines(text.split("\n"), rel, problems);
}
for (const p of problems) console.log("  " + p);
if (!problems.length && VERBOSE) console.log("  (verbose) no recognised label carries a digit the registry disagrees with");
console.log(`step_prose_audit files=${scanned} labels=${LABELS.length} registry_steps=${registry.size} stale=${problems.length}`);
process.exit(problems.length ? 1 : 0);
