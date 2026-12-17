// Attribute the gap between git's own shortstat for the landed squash and the sum of GitHub's per-file additions field.
// usage: node land-gap.mjs
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const SQUASH = "10936dc0b5c985fad59128731798f805bcfe99a4";
const MAIN_BEFORE = "a361b145c7a1519160410c3e3d3433a7d711be0c";

const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).replace(/\r\n/g, "\n");

const sab = new Int32Array(new SharedArrayBuffer(4));
const sleep = (ms) => Atomics.wait(sab, 0, 0, ms);
const ghRetry = (args, tries = 4) => {
  let last;
  for (let i = 0; i < tries; i++) {
    try {
      return execFileSync("gh", args, { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    } catch (e) {
      last = e;
      sleep(4000);
    }
  }
  throw last;
};

const rows = [];
for (let p = 1; p <= 20; p++) {
  const page = JSON.parse(ghRetry(["api", `repos/${SLUG}/pulls/2486/files?per_page=100&page=${p}`, "--jq", "[.[]|{filename,additions,deletions,status}]"]));
  rows.push(...page);
  if (page.length < 100) break;
}

const num = new Map();
for (const line of git(["diff", "--numstat", MAIN_BEFORE, SQUASH]).split("\n").filter(Boolean)) {
  const [a, d, ...rest] = line.split("\t");
  num.set(rest.join("\t"), { add: a === "-" ? -1 : Number(a), del: d === "-" ? -1 : Number(d) });
}

const apiAdd = rows.reduce((s, r) => s + (r.additions || 0), 0);
const apiDel = rows.reduce((s, r) => s + (r.deletions || 0), 0);
const gitAdd = [...num.values()].reduce((s, v) => s + Math.max(v.add, 0), 0);
const gitDel = [...num.values()].reduce((s, v) => s + Math.max(v.del, 0), 0);
const binary = [...num.entries()].filter(([, v]) => v.add === -1).map(([k]) => k);

const gaps = [];
for (const r of rows) {
  const g = num.get(r.filename);
  if (!g) {
    gaps.push({ file: r.filename, reason: "in api rows, missing from git numstat" });
    continue;
  }
  if (g.add !== r.additions || g.del !== r.deletions) {
    gaps.push({ file: r.filename, git_add: g.add, api_add: r.additions, git_del: g.del, api_del: r.deletions });
  }
}
gaps.sort((a, b) => (b.git_add ?? 0) - (a.git_add ?? 0));

const out = {
  instrument: "tools/tools005-land-gap-attrib.mjs",
  measured_utc: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
  squash: SQUASH,
  main_before: MAIN_BEFORE,
  api_rows: rows.length,
  git_numstat_paths: num.size,
  api_additions_sum: apiAdd,
  api_deletions_sum: apiDel,
  git_additions_sum: gitAdd,
  git_deletions_sum: gitDel,
  additions_gap: gitAdd - apiAdd,
  deletions_gap: gitDel - apiDel,
  binary_paths: binary,
  per_file_mismatch_count: gaps.length,
  per_file_mismatches: gaps.slice(0, 15),
  gap_explained_by_top_files: gaps.slice(0, 15).reduce((s, g) => s + ((g.git_add ?? 0) - (g.api_add ?? 0)), 0),
};
writeFileSync(`${ROOT}/${BUNDLE}/gates/tools005-land-gap-attrib.txt`, JSON.stringify(out, null, 2) + "\n", "utf8");
console.log(
  `api=+${apiAdd}/-${apiDel} git=+${gitAdd}/-${gitDel} gap=${out.additions_gap} mismatched_files=${gaps.length} top_gap=${out.gap_explained_by_top_files} binary=${binary.length}`
);
for (const g of out.per_file_mismatches) console.log(`  ${g.file} git +${g.git_add}/-${g.git_del} api +${g.api_add}/-${g.api_del}`);
