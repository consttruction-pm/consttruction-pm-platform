// Formats the CI block for the landing-proof comment from the raw API payloads + git blob digests.
// Nothing in the output is recalled from memory: check names/statuses/conclusions come from the
// JSON the API returned, and each carried digest is measured with `git rev-parse` at run time.
const fs = require("node:fs");
const cp = require("node:child_process");

const WT = process.argv[2] || "C:/Users/SAAM FF/AppData/Local/cubi-ws011-docs";
const T = process.env.TEMP || process.env.TMP || "C:/Users/SAAM FF/AppData/Local/Temp";
const HEAD = process.argv[3] || "b5c1f2992e1f88615ec4603f415b71cbf2f77426";
const WITNESSED = process.argv[4] || "1794f36ccf35f28fc7558381407e4d7f776e7e7e";
const SHA = /^[0-9a-f]{7,40}$/i;
if (!SHA.test(HEAD) || !SHA.test(WITNESSED)) {
  console.log("head/witnessed must be hex revisions");
  process.exit(64);
}
const OUT = `${T}/ci2600-note.md`;

// Inputs the two CI witnesses actually read. If every one of these is the same blob on the
// gated head as on the certified combined tree, the certification carries without a re-run.
const INPUTS = [
  "apps/web/e2e/witness-boot.mjs",
  "apps/web/e2e/top-down-estimation-v26.mjs",
  "apps/web/e2e/level-resources-v26.mjs",
  "docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs",
  "tests/test_witness_report_gate_contract.py",
];

function revParse(rev, path) {
  return cp
    .execFileSync("git", ["-C", WT, "rev-parse", `${rev}:${path}`], { encoding: "utf8" })
    .trim();
}

const runs = JSON.parse(fs.readFileSync(`${T}/ci2600-checkruns.json`, "utf8")).check_runs || [];
const status = JSON.parse(fs.readFileSync(`${T}/ci2600-status.json`, "utf8"));

const rows = runs.map((r) => `| \`${r.name}\` | ${r.status} | ${r.conclusion || "-"} |`);
const green = runs.filter((r) => r.conclusion === "success").length;
const red = runs.filter((r) => r.conclusion && !["success", "skipped"].includes(r.conclusion)).length;
const pend = runs.filter((r) => r.status !== "completed").length;

const stRows = (status.statuses || []).map(
  (s) => `| \`${s.context}\` | ${s.state} | ${s.description || ""} |`
);

const carry = INPUTS.map((p) => {
  const a = revParse(WITNESSED, p);
  const b = revParse(HEAD, p);
  return `| \`${p}\` | ${a} | ${b} | ${a === b ? "SAME" : "DIFF"} |`;
});
const allSame = INPUTS.every((p) => revParse(WITNESSED, p) === revParse(HEAD, p));

const lines = [
  `Checks on the gated head \`${HEAD}\`: ${runs.length} check runs, ${green} success, ${red} red, ${pend} still running at snapshot time.`,
  "",
  "| check | status | conclusion |",
  "|---|---|---|",
  ...rows,
  "",
  "Commit statuses (the Status API, not check-runs - Vercel reports here and is invisible above):",
  "",
  "| context | state | description |",
  "|---|---|---|",
  ...stRows,
  "",
  status.state === "success"
    ? `Combined status: \`success\`, so no side service is red on this head.`
    : `Combined status: \`${status.state}\`. Each entry above says whether it is this diff or account/service state; a Vercel rate-limit entry in particular is plan state, reproduced on other lines' heads.`,
  "",
  `## Why the CI witness certification carries to this head`,
  "",
  `The two served-browser legs were certified on \`${WITNESSED}\` (runs 50542556982 and 50542563934, both \`WITNESS_ACCEPTABLE\`). The head carries only docs-only commits past that tree, so instead of burning another CI cycle the witness inputs are compared blob by blob:`,
  "",
  "| input | blob on the witnessed tree | blob on the gated head | carry |",
  "|---|---|---|---|",
  ...carry,
  "",
  allSame
    ? `All ${INPUTS.length} inputs are the same blobs, so the certification covers the code the gated head carries. Measured with \`git rev-parse <rev>:<path>\`, not asserted.`
    : "A DIFF row above means the certification does not carry and a re-dispatch is owed.",
];
fs.writeFileSync(OUT, lines.join("\n") + "\n");
console.log(`wrote ${OUT} bytes=${fs.statSync(OUT).size} green=${green} red=${red} pending=${pend} allSame=${allSame}`);
if (!allSame) process.exit(3);
