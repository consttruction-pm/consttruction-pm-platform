#!/usr/bin/env node
/**
 * HS-031 - the register's decision numbers get a gate, because three of them were booked twice this week.
 *
 * `docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md` is where every line books its units, one `### D-<n>` heading each.
 * The number is the citation: line 3's `D-731` note says #2850 registers that number and cites it on 38 lines across
 * 18 files, 13 of them under `src/`, `apps/` or `tests/`, so a second row on a taken number breaks shipped
 * citations, not just a heading. Measured 2026-12-27 (read-only census, and the reason this tool exists):
 * `git grep` over `tests/`, `tools/` and `.github/` for the heading shape returns nothing - no instrument in the
 * tree reads the register at all. The only thing standing between two lines and a collision was each line's own
 * manual census, and that census failed three times: main carried 62 headings with 61 distinct at the merge base
 * this line's `D-733` row names, `D-730` being the duplicate that row exists to dissolve.
 *
 * Four modes:
 *   --check               judge the register in this checkout (default)
 *   --base=<ref|path>    additionally compare against the register as that ref holds it (git show) or as that
 *                     file holds it, read-only
 *   --register=<path>     the file to judge, for a fixture copy
 *   --control             plant one falsification per claim and refuse if any claim cannot fail
 *
 * The claims are in `PROBLEMS`. A base ref this checkout cannot read is not a pass: it lands in
 * `not_re_measured` and the tool prints that it could not re-measure, on the rule HS-016's shallow-checkout leg set.
 * Nothing here pins the row count, because the register grows on every landing and a pinned count would make every
 * future unit re-pin a baseline instead of booking a row.
 */

import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const repo = resolve(HERE, "..", "..", "..", "..");
const REGISTER = process.env.CUBI_DECISION_REGISTER
  || "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md";
const HEADING = /^### D-(\d+) /;
// Same shape, multiline: the plants rewrite a heading that is not at byte 0 of the file.
const FIRST_HEADING = /^### D-(\d+) /m;
const LOOKS_LIKE = /^### D/;
const RULES_HEADING = "## Rules this register keeps";

/** Every claim this tool makes. `--control` plants one falsification for each of these five. */
const PROBLEMS = {
  "decision-number-duplicate": "no two rows may book the same `### D-<n>` number",
  "decision-heading-malformed": "a `### D` row heading must read `### D-<digits> ` plus a title",
  "decision-row-lost-from-base": "every row the base ref carries must still be present here",
  "rules-divider-shape": "one `---` divider above the rules heading, with a blank line kept above it",
  "paragraph-lead-in-blank": "a paragraph opened by a bold lead-in is separated from what precedes it by a blank line",
};

/**
 * A paragraph lead-in: a line opening `**Something.**`, with the label up to 100 characters wide.
 *
 * Measured over the register on 2026-12-28 (`D:/Temp/row103/measure-leadins.py`): 91 such lines at that width, 77
 * at 60, and 14 of the 91 have a label longer than 60 characters - the house titles its paragraphs with whole
 * sentences, the widest being 91 characters at line 1385 - so a 60-wide bound would leave most of the file
 * unpoliced. Either width finds the same single exception: the `**Landing.**` paragraph a booking script had just
 * inserted, glued to the previous paragraph's last wrapped line, which renders as its continuation. A booking that
 * checks "no double blank appeared" cannot see a missing blank, so the shape is a claim here.
 */
const LEAD_IN = /^\*\*[^*]{2,100}\.\*\*/;

function arg(name, fallback = null) {
  const exact = process.argv.find((x) => x.startsWith(`--${name}=`));
  if (exact) return exact.slice(name.length + 3);
  return process.argv.includes(`--${name}`) ? true : fallback;
}

function rows(text) {
  const lines = text.split(/\r?\n/);
  const heads = [];
  for (let n = 0; n < lines.length; n += 1) {
    if (!LOOKS_LIKE.test(lines[n])) continue;
    const m = HEADING.exec(lines[n]);
    heads.push({ line: n + 1, number: m ? m[1] : null, text: lines[n], malformed: !m });
  }
  return { lines, heads };
}

function judge(text, baseHeads) {
  const { lines, heads } = rows(text);
  const numbers = heads.map((h) => h.number).filter((x) => x !== null);
  const seen = new Map();
  for (const num of numbers) seen.set(num, (seen.get(num) || 0) + 1);
  const duplicates = [...seen.entries()].filter(([, n]) => n > 1).map(([num]) => `D-${num}`);
  const malformed = heads.filter((h) => h.malformed).map((h) => `line ${h.line}: ${h.text.slice(0, 60)}`);

  const dividers = [];
  for (let n = 0; n < lines.length; n += 1) {
    if (lines[n] === "---" && lines[n + 2] && lines[n + 2].startsWith(RULES_HEADING)) dividers.push(n);
  }
  const dividerProblems = [];
  if (dividers.length !== 1) dividerProblems.push(`${dividers.length} rules dividers`);
  for (const d of dividers) {
    if (lines[d - 1] !== "") dividerProblems.push(`divider line ${d + 1} has no blank line above it`);
    if (lines[d + 1] !== "") dividerProblems.push(`divider line ${d + 1} has no blank line below it`);
  }

  const glued = [];
  for (let n = 1; n < lines.length; n += 1) {
    if (LEAD_IN.test(lines[n]) && lines[n - 1] !== "") glued.push(`line ${n + 1}: ${lines[n].slice(0, 44)}`);
  }

  const problems = [];
  const refused = new Set();
  if (duplicates.length) { problems.push(`DUPLICATE ${duplicates.join(", ")}`); refused.add("decision-number-duplicate"); }
  if (malformed.length) { problems.push(`MALFORMED ${malformed.join(" | ")}`); refused.add("decision-heading-malformed"); }
  if (dividerProblems.length) { problems.push(`DIVIDER ${dividerProblems.join(" | ")}`); refused.add("rules-divider-shape"); }
  if (glued.length) { problems.push(`GLUED ${glued.join(" | ")}`); refused.add("paragraph-lead-in-blank"); }

  const notReMeasured = [];
  let lost = [];
  if (baseHeads === null) {
    notReMeasured.push("decision-row-lost-from-base");
  } else {
    const here = new Map(heads.map((h) => [h.number, h]));
    lost = baseHeads.filter((h) => !here.has(h.number)).map((h) => `D-${h.number} (base line ${h.line})`);
    if (lost.length) { problems.push(`LOST ${lost.join(", ")}`); refused.add("decision-row-lost-from-base"); }
  }

  return {
    headings: heads.length,
    distinct: new Set(numbers).size,
    max: numbers.length ? Math.max(...numbers.map(Number)) : null,
    duplicates,
    malformed,
    lost,
    dividerLines: dividers.map((d) => d + 1),
    leadIns: lines.filter((x) => LEAD_IN.test(x)).length,
    glued: glued.length,
    refused: [...refused],
    problems,
    notReMeasured: notReMeasured,
    unguarded: Object.keys(PROBLEMS).filter((p) => !refused.has(p) && !notReMeasured.includes(p)),
  };
}

function readBase(ref, path) {
  // A path is a base too, so a fixture can be judged offline: CI checkouts are shallow and the blob a row was
  // booked against is often not there. Same judge either way.
  if (existsSync(ref)) {
    try { return rows(readFileSync(ref, "utf8")).heads; } catch { return null; }
  }
  try {
    return rows(execFileSync("git", ["-C", repo, "show", `${ref}:${path}`],
      { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 })).heads;
  } catch {
    return null;
  }
}

/** One planted falsification per claim, on a copy - the shipped register is never written. */
function control() {
  const results = {};
  const original = readFileSync(resolve(repo, REGISTER), "utf8");
  const baseHeads = rows(original).heads;
  const first = baseHeads[0];
  const plant = {
    "decision-number-duplicate": (t) => {
      // Inserted above the first real row, not written over it: replacing the heading would move the number,
      // which is the renumber this line did, and that is legal. A collision is two rows on one number.
      const eol = t.includes("\r\n") ? "\r\n" : "\n";
      const at = t.search(FIRST_HEADING);
      return t.slice(0, at) + `### D-${first.number} — planted twin claiming the same number` + eol + eol + t.slice(at);
    },
    "decision-heading-malformed": (t) => t.replace(FIRST_HEADING, "### D7xx — a number that is not digits"),
    "decision-row-lost-from-base": (t) => t.replace(new RegExp(`^### D-${first.number} [^\\n]*\\n`, "m"), ""),
    "rules-divider-shape": (t) => {
      const eol = t.includes("\r\n") ? "\r\n" : "\n";
      const L = t.split(eol);
      const at = L.findIndex((x, n) => x === "---" && L[n + 2] && L[n + 2].startsWith(RULES_HEADING));
      L.splice(at - 1, 1);
      return L.join(eol);
    },
    "paragraph-lead-in-blank": (t) => {
      // The blank above the first real lead-in is deleted, which is the shape the booking script got wrong: the
      // paragraph itself is intact, only its separation is gone.
      const eol = t.includes("\r\n") ? "\r\n" : "\n";
      const L = t.split(eol);
      const glue = L.findIndex((x, n) => n > 0 && LEAD_IN.test(x) && L[n - 1] === "");
      if (glue < 0) return t;
      L.splice(glue - 1, 1);
      return L.join(eol);
    },
  };
  for (const [claim, mutate] of Object.entries(plant)) {
    const mutated = mutate(original);
    if (mutated === original) { results[claim] = "no-op plant"; continue; }
    const verdict = judge(mutated, claim === "decision-row-lost-from-base" ? baseHeads : rows(mutated).heads);
    results[claim] = verdict.refused.includes(claim) ? "bites" : `does not bite (refused: ${verdict.refused.join(",") || "none"})`;
  }
  const clean = judge(original, baseHeads);
  const unfixed = Object.entries(results).filter(([, v]) => v !== "bites").map(([k]) => k);
  for (const [claim, verdict] of Object.entries(results)) {
    process.stdout.write(`  ${claim}: ${verdict} (${PROBLEMS[claim]})\n`);
  }
  process.stdout.write(
    `control ${Object.keys(results).length} plants, ${unfixed.length} not biting; `
    + `the unmutated copy refuses ${clean.problems.length} ways\n`,
  );
  if (unfixed.length || clean.problems.length) process.exit(1);
}

function main() {
  if (arg("control")) return control();
  const registerPath = String(arg("register", REGISTER));
  const text = readFileSync(resolve(repo, registerPath), "utf8");
  const baseRef = arg("base", process.env.CUBI_DECISION_BASE);
  const baseHeads = baseRef ? readBase(String(baseRef), registerPath) : null;
  const verdict = judge(text, baseHeads);
  if (arg("json")) writeFileSync(String(arg("json")), JSON.stringify(verdict, null, 2));
  process.stdout.write(
    `register ${verdict.headings} row headings, ${verdict.distinct} distinct, max D-${verdict.max}, `
    + `${verdict.duplicates.length} duplicated, ${verdict.malformed.length} malformed, `
    + `${verdict.leadIns} lead-in paragraphs, ${verdict.glued} glued, `
    + `dividers at ${verdict.dividerLines.join(",") || "none"}\n`,
  );
  if (baseRef) {
    process.stdout.write(`base ${baseRef}: ${baseHeads ? `${baseHeads.length} headings, ${verdict.lost.length} lost here` : "unreadable in this checkout"}\n`);
  }
  if (verdict.notReMeasured.length) {
    process.stdout.write(
      `NOT RE-MEASURED: ${verdict.notReMeasured.join(", ")}\n`
      + `  reason: no readable --base ref here, so a row a merge ate has no subject to diff against - an `
      + `environment fact, not a verified claim. Re-run with --base=<pre-merge main>, or in a full clone.\n`,
    );
  }
  for (const problem of verdict.problems) process.stdout.write(`  ${problem}\n`);
  process.stdout.write(`${Object.keys(PROBLEMS).length} claims, ${verdict.problems.length} refusing\n`);
  if (verdict.problems.length) process.exit(1);
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url))) {
  main();
}

export { judge, rows };
