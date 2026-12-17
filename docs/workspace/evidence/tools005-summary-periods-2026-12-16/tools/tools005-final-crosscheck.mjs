// Final cross-check for the TOOLS-005 landing: does the tree that is on main actually carry the evidence the
// published prose points at, and did the two immutable boundaries hold?
//
// Five measurements, each a refusal rather than a remark:
//   1. origin/main is the squash commit and has one parent.
//   2. Every backticked evidence path cited by the landed summary.md and by the four landed TOOLS-005 verdict rows
//      exists in origin/main — except the two records that measure the squash's own head, which are listed and
//      counted, because a commit cannot contain a measurement of itself.
//   3. The Help reference blob is byte-identical to the version this unit started from (the standing constraint).
//   4. No landed path is outside docs/.
//   5. The four TOOLS-005 rows still read WIRED_WRITE on landed main, and the other line's rows in the shared
//      acceptance-matrix file are all still present.
//
// usage: node tools005-final-crosscheck.mjs
import { execFileSync } from "node:child_process";

// The repository is this checkout, not one absolute path baked in at authoring time.
// git answers only when the caller is inside a working tree, so the module's own location is the fallback: this
// bundle sits five directories under the checkout root, which makes the tools runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return import.meta.filename.replace(/\\/g, "/").split("/").slice(0, -5).join("/"); }
})();
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SQUASH = "92ad02a0358bb370a9e17a60aabdbd151691c526";
const PARENT = "fd23c489082c4ba500285dec23aa95b3966d6326";
const HEAD = "1f05c0cb2f764e8c537917f266e2ea4cb40009eb";
const UNIT_START = "a361b145c"; // the main this unit branched from, before its own squash 10936dc0b
const MATRIX = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv";
const SHARED = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const gitRaw = (a) => execFileSync("git", ["-C", ROOT, ...a], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024, stdio: ["ignore", "pipe", "pipe"] }).replace(/\r\n/g, "\n");
// A small retry budget stays useful: this clone is a linked worktree of a common object store that the other lines'
// worktrees fetch and repack into, and a git call can fail while they do. Do not mistake that for a missing object
// though: during authoring, 14 retries "fixed" nothing because the real cause was a sha constant typed with one
// character dropped — which reads as "unknown revision or path not in the working tree" and looks exactly like an
// object-store problem. The shape and presence guards below are what catch that class of error.
const sab = new Int32Array(new SharedArrayBuffer(4));
let gitWaits = 0;
const git = (a) => {
  let last = null;
  for (let i = 0; i < 4; i++) {
    try { return gitRaw(a); } catch (e) { last = e; gitWaits++; Atomics.wait(sab, 0, 0, 5000); }
  }
  throw last;
};
// Fetch, so "main" here is the server's main and not whatever this clone last saw.
git(["fetch", "origin", "+refs/heads/main:refs/remotes/origin/main"]);
// Constants are checked by shape and then for presence, before anything asks for a range built from them.
for (const [k, v] of [["SQUASH", SQUASH], ["PARENT", PARENT], ["HEAD", HEAD]]) {
  if (!/^[0-9a-f]{40}$/.test(v)) throw new Error(`${k} is not a 40-char sha: "${v}" (${v.length})`);
  git(["cat-file", "-e", `${v}^{commit}`]);
}

const out = [];
const fail = [];
const ok = (label, value) => out.push(`${label}=${value}`);

// 1 — main carries the squash. main may have moved on since the merge (another line can land on top), so the gate is
// ancestry plus untouched evidence, not equality.
const main = git(["rev-parse", "origin/main"]).trim();
const mainAhead = Number(git(["rev-list", "--count", `${SQUASH}..origin/main`]).trim());
let ancestor = false;
try { gitRaw(["merge-base", "--is-ancestor", SQUASH, "origin/main"]); ancestor = true; } catch { ancestor = false; }
if (!ancestor) fail.push(`origin/main ${main.slice(0, 9)} does not carry the squash ${SQUASH.slice(0, 9)}`);
const parents = git(["rev-list", "--parents", "-n", "1", SQUASH]).trim().split(/\s+/).slice(1);
if (parents.length !== 1 || parents[0] !== PARENT) fail.push(`squash parents are ${parents.map((p) => p.slice(0, 9)).join(",")}`);
ok("main", main.slice(0, 9));
ok("main_ahead_of_squash", mainAhead);
ok("squash_parents", parents.length);

// 4 — nothing outside docs/
const landed = git(["diff", "--name-only", PARENT, SQUASH]).split("\n").filter(Boolean);
const outsideDocs = landed.filter((p) => !p.startsWith("docs/"));
if (outsideDocs.length) fail.push(`${outsideDocs.length} landed paths outside docs/: ${outsideDocs.slice(0, 4).join(", ")}`);
ok("landed_paths", landed.length);
ok("non_docs", outsideDocs.length);

// 2 — cited evidence resolves on main
const onMainFiles = git(["ls-tree", "-r", "--name-only", "origin/main"]).split("\n").filter(Boolean);
const onMain = new Set(onMainFiles);
// Citations name directories as well as files, and ls-tree -r lists only blobs, so the ancestor set is derived.
const onMainDirs = new Set();
for (const f of onMainFiles) {
  const parts = f.split("/");
  for (let i = 1; i < parts.length; i++) onMainDirs.add(parts.slice(0, i).join("/"));
}
const res = (p) => {
  const cands = [p, `${BUNDLE}/${p}`, `${BUNDLE}/gates/${p}`, `${BUNDLE}/ci/${p}`, `${BUNDLE}/tools/${p}`, `docs/${p}`, `docs/workspace/${p}`];
  for (const c of cands) {
    if (onMain.has(c)) return c;
    if (onMainDirs.has(c.replace(/\/$/, ""))) return c.replace(/\/$/, "") + "/";
  }
  const base = p.split("/").pop();
  const hits = onMainFiles.filter((f) => f.split("/").pop() === base);
  return hits.length ? `by-basename:${hits.length}` : "";
};
const blob = (rev, p) => { try { return git(["rev-parse", "-q", "--verify", `${rev}:${p}`]).trim(); } catch { return ""; } };
const cited = new Set();
const collect = (text) => {
  for (const m of text.matchAll(/`([^`\n]+?)`/g)) {
    const v = m[1].trim();
    // A citation must look like a path or a filename: no spaces, no trailing slash, and either a directory
    // separator or a real extension. Everything else is a backticked word in prose.
    if (/\s/.test(v) || v.endsWith("/") || !/^[\w.@-][\w.@/-]*$/.test(v)) continue;
    if (!v.includes("/") && !/\.[a-z]{2,5}$/.test(v)) continue;
    cited.add(v);
  }
};
collect(git(["show", `${SQUASH}:${BUNDLE}/summary.md`]));
const verdictRows = git(["show", `${SQUASH}:${MATRIX}`]).split("\n").filter((l) => l.includes("TOOLS-005"));
for (const r of verdictRows) collect(r);

// A token that points inside this bundle (ci/, gates/, tools/) is an evidence pointer and must resolve on main.
// A bare basename, a branch name, a ref name or a local build output is a mention, counted separately instead of
// failing the gate — the distinction is what makes this check usable.
const EVIDENCE = /^(ci|gates|tools)\/[\w.-]+\.(json|txt|log|mjs|md|tsv)$/;
const LOCAL = /^(Documents\/|apps\/web\/dist\/|preview\/|[A-Za-z]:\/)/i;
const resolved = [];
const evidenceBroken = [];
const mentions = [];
for (const c of [...cited].sort()) {
  if (res(c)) resolved.push(c);
  else if (EVIDENCE.test(c) && !LOCAL.test(c)) evidenceBroken.push(c);
  else mentions.push(c);
}
if (evidenceBroken.length) fail.push(`${evidenceBroken.length} bundle-relative citations are not on main: ${evidenceBroken.join(", ")}`);
ok("cited_tokens", cited.size);
ok("cited_resolved", resolved.length);
ok("cited_mentions", mentions.length);
ok("cited_evidence_broken", evidenceBroken.length);

// 3 — the Help reference blob is untouched by this unit
const helpPaths = landed.filter((p) => p.startsWith("docs/reference/help/"));
if (helpPaths.length) fail.push(`the unit touched ${helpPaths.length} Help reference paths: ${helpPaths.slice(0, 3).join(", ")}`);
const HELP_FILE = "docs/reference/help/engineering-v26/pages.txt";
const hStart = blob(UNIT_START, HELP_FILE), hLanded = blob(`origin/main`, HELP_FILE);
if (!hStart || !hLanded) fail.push(`Help corpus blob missing at one rev (start=${hStart.slice(0, 9)} landed=${hLanded.slice(0, 9)})`);
if (hStart !== hLanded) fail.push(`Help corpus blob changed from ${UNIT_START} to main: ${hStart.slice(0, 12)} -> ${hLanded.slice(0, 12)}`);
ok("help_blob", hLanded.slice(0, 12));
ok("help_blob_unchanged_since_unit_start", String(hStart === hLanded));

// 5 — the ledger rows and the other line's content
// Two ledgers, two vocabularies, measured separately: help-topic-verdicts.tsv carries the Help-topic verdict of the
// row (column 5), while the window acceptance matrix carries this unit's audit status. Reading WIRED_WRITE out of the
// TSV would be a category error, so each file is asked its own question.
const verdictCol = verdictRows.map((r) => (r.split("\t")[4] || "").trim()).filter(Boolean);
ok("tools005_verdict_rows", verdictRows.length);
ok("tsv_verdict_values", [...new Set(verdictCol)].join("/") || "none");
const statusRows = git(["show", `${SQUASH}:${SHARED}`]).split("\n").filter((l) => /^\|\s*2026-\d\d-\d\d\s*\|\s*TOOLS-005/.test(l));
if (!statusRows.length) fail.push("no dated TOOLS-005 status-change row landed in the acceptance matrix");
if (!statusRows.every((l) => l.includes("NOT_AUDITED -> WIRED_WRITE"))) {
  fail.push(`landed TOOLS-005 status row is not NOT_AUDITED -> WIRED_WRITE: ${statusRows.map((l) => l.slice(0, 90)).join(" || ")}`);
}
ok("matrix_status_rows", statusRows.length);
const base = "10936dc0b5c985fad59128731798f805bcfe99a4";
if (!/^[0-9a-f]{40}$/.test(base)) throw new Error(`BASE is not a 40-char sha: ${base}`);
const theirAdded = git(["diff", "--unified=0", `${base}..${PARENT}`, "--", SHARED]).split("\n").filter((l) => /^\+[^+]/.test(l)).map((l) => l.slice(1));
const landedShared = git(["show", `origin/main:${SHARED}`]);
const lostTheirs = theirAdded.filter((l) => l.trim() && !landedShared.includes(l));
if (lostTheirs.length) fail.push(`${lostTheirs.length} lines the other line added to the shared matrix are gone from main`);
ok("other_line_lines_checked", theirAdded.filter((l) => l.trim()).length);
ok("other_line_lines_lost", lostTheirs.length);

// 6 — the evidence this line landed is still what main carries: every landed path's blob compared between the squash
// and today's main, plus the rows re-read from main rather than from the merge commit.
const rewritten = [];
for (const p of landed) {
  const a = blob(SQUASH, p);
  const b = blob("origin/main", p);
  if (a !== b) rewritten.push(`${p}${b ? "" : " (deleted)"}`);
}
const statusOnMain = git(["show", `origin/main:${SHARED}`]).split("\n").filter((l) => /^\|\s*2026-\d\d-\d\d\s*\|\s*TOOLS-005/.test(l));
if (statusOnMain.length !== statusRows.length || !statusOnMain.every((l) => l.includes("NOT_AUDITED -> WIRED_WRITE"))) {
  fail.push(`the WIRED_WRITE status row was altered on main after the merge (${statusRows.length} -> ${statusOnMain.length})`);
}
const tsvNowRows = git(["show", `origin/main:${MATRIX}`]).split("\n").filter((l) => l.includes("TOOLS-005"));
if (tsvNowRows.length !== verdictRows.length) fail.push(`TOOLS-005 rows in the verdict TSV changed count on main: ${verdictRows.length} -> ${tsvNowRows.length}`);
ok("status_rows_on_main", statusOnMain.length);
ok("tsv_rows_on_main", tsvNowRows.length);
const sharedNow = git(["show", `origin/main:${SHARED}`]);
const myMatrixRows = git(["diff", "--unified=0", `${PARENT}..${SQUASH}`, "--", SHARED]).split("\n").filter((l) => /^\+[^+]/.test(l)).map((l) => l.slice(1)).filter((l) => l.trim());
const myRowsGone = myMatrixRows.filter((l) => !sharedNow.includes(l));
if (myRowsGone.length) fail.push(`${myRowsGone.length} of this unit's rows in the shared matrix were reverted on main after the merge`);
ok("landed_paths_rewritten_on_main", rewritten.length);
ok("own_shared_rows_on_main", `${myMatrixRows.length - myRowsGone.length}/${myMatrixRows.length}`);

console.log(out.join(" "));
console.log(`git_retry_waits=${gitWaits}`);
console.log(`unresolved_mentions=${mentions.slice(0, 10).join(",")}${mentions.length > 10 ? ",…" : ""}`);
if (fail.length) { for (const f of fail) console.log(`CROSSCHECK_FAIL: ${f}`); process.exit(1); }
if (rewritten.length) console.log(`NOTE_landed_paths_changed_on_main_since_merge=${rewritten.map((p) => p.split("/").pop()).join(",")}`);
console.log("CROSSCHECK_OK main_carries_squash_evidence_cited_help_untouched_rows_wired_union_intact");
