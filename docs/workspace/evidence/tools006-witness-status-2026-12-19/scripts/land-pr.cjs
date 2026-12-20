// Landing proof for a line-3 PR, measured by tree equality (generalised from land-2595.cjs).
//
//   node land-pr.cjs <pr> <head-sha> [worktree] pre    -> pins the landing parent, the predicted tree, the blobs
//   node land-pr.cjs <pr> <head-sha> [worktree] post   -> re-fetches main, compares, prints the ledger prose
//
// A squash-merge makes the gated head a non-ancestor of main, so "was merged" is only observable as tree
// equality: tree(landed commit) must equal the tree merge-tree predicted for head x landing parent. The
// instrument carries a NOT_LANDED_YET sentinel and plants two mismatch controls (a real other tree and a
// real pre-change blob) before it is allowed to report GREEN, so an "all identical" reading is not vacuous.
const { execSync } = require("node:child_process");
const fs = require("node:fs");
const REPO = "consttruction-pm/consttruction-pm-platform";
const PR = process.argv[2];
const HEAD = process.argv[3];
const WT = process.argv[4] || "C:/Users/SAAM FF/AppData/Local/cubi-ws011-docs";
const MODE = process.argv[5];
if (!/^\d+$/.test(PR || "")) { console.log("pr must be a number"); process.exit(64); }
if (!/^[0-9a-f]{40}$/.test(HEAD || "")) { console.log("head must be a full sha"); process.exit(64); }
const PIN = `${process.env.TEMP || process.env.TMP || "."}/land-${PR}-pin.json`;
function sh(cmd) { return execSync(cmd, { cwd: WT, encoding: "utf8", maxBuffer: 128 * 1024 * 1024 }).trim(); }
// Every interpolated path comes from `git diff --name-only`, so it is machine output rather than user text,
// but it still reaches a shell string. Anything outside a plain repository path is refused outright.
function safePath(p) {
  if (!/^[\w./@ -]+$/.test(p) || /["`$\\]/.test(p)) throw new Error("refusing unsafe path from git: " + JSON.stringify(p));
  return p;
}
// gh's GraphQL endpoint flakes with connectex on this host, so every read is retried. Object construction
// is avoided because gh's built-in jq rejects `@{...}`; the whole `--json` envelope is parsed instead.
function sleepMs(ms) { Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms); }
function ghJson(argv, tries = 5) {
  let last;
  for (let i = 1; i <= tries; i++) {
    try { return JSON.parse(execSync(argv, { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 }).trim()); }
    catch (e) { last = e; sleepMs(12000); }
  }
  throw new Error(`gh read failed after ${tries} tries: ${String(last && last.stderr || last).slice(0, 200)}`);
}
function prView(fields) {
  return ghJson(`gh pr view ${PR} -R ${REPO} --json ${fields.join(",")}`);
}
function fetchMain() {
  for (let i = 1; i <= 4; i++) {
    try {
      sh("git fetch -q origin +refs/heads/main:refs/remotes/origin/main");
      return sh("git rev-parse origin/main");
    } catch (e) { if (i === 4) throw e; sleepMs(10000); }
  }
}
// cmd.exe is execSync's shell on Windows and treats `^` as an escape, so `rev^{tree}` arrives as
// `rev{tree}`. The tree id is read from the commit header instead, which needs no shell metacharacter.
function treeOf(sha) {
  const first = sh(`git cat-file -p ${sha}`).split("\n")[0];
  const m = /^tree ([0-9a-f]{40})$/.exec(first);
  if (!m) throw new Error(`no tree header for ${sha}: ${first.slice(0, 60)}`);
  return m[1];
}
function diffPaths(base, head) {
  return sh(`git diff --name-only ${base} ${head}`).split("\n").filter(Boolean).sort();
}
// A path the merge deletes exists on only one side, so a failed rev-parse is a measurement, not a crash.
function blobOf(ref, raw) {
  const p = safePath(raw);
  try { return execSync(`git rev-parse "${ref}:${p}"`, { cwd: WT, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim(); }
  catch { return "ABSENT"; }
}
function blobs(ref, paths) {
  const out = {};
  for (const p of paths) out[p] = blobOf(ref, p);
  return out;
}
function predictedTree(base, head) {
  let out = "";
  try { out = execSync(`git merge-tree --write-tree --no-messages ${base} ${head}`, { cwd: WT, encoding: "utf8", maxBuffer: 128e6 }); }
  catch (e) { out = (e.stdout || "") + (e.stderr || ""); }
  const first = out.trim().split("\n")[0] || "";
  if (!/^[0-9a-f]{40}$/.test(first)) throw new Error("merge-tree produced no tree object: " + first.slice(0, 80));
  if (/\n[1-3]\d{3} /.test(out)) throw new Error("merge-tree reports conflicted stages, so there is no clean prediction");
  return first;
}

if (MODE === "pre") {
  const pr = prView(["headRefOid", "state", "isDraft", "mergeable"]);
  const state = { state: pr.state, isDraft: pr.isDraft, mergeable: pr.mergeable };
  const base = fetchMain();
  // Two different path sets matter: the files the PR authors (merge-base..head) versus the files the landing
  // changes against main's current tip (base..prediction). Main moves under an open PR, so a head-vs-tip diff
  // alone lists other lines' files as missing.
  const mergeBase = sh(`git merge-base ${base} ${HEAD}`);
  const prPaths = diffPaths(mergeBase, HEAD);
  const tree = predictedTree(base, HEAD);
  const landingPaths = diffPaths(base, tree);
  const pin = {
    at: new Date().toISOString(),
    pr: Number(PR), pr_head: pr.headRefOid, head: HEAD, base, merge_base: mergeBase, state,
    predicted_tree: tree,
    head_blobs: blobs(HEAD, prPaths),
    base_blobs: blobs(base, prPaths),
    landing_blobs: blobs(tree, landingPaths),
    paths: prPaths,
    landing_paths: landingPaths,
  };
  fs.writeFileSync(PIN, JSON.stringify(pin, null, 2));
  console.log(`pinned pr=${PR} base=${base} merge_base=${mergeBase} predicted_tree=${tree} pr_paths=${prPaths.length} landing_paths=${landingPaths.length} head_matches_pr=${pr.headRefOid === HEAD} state=${JSON.stringify(state)}`);
  for (const p of prPaths) console.log(`  ${p}\n    head ${pin.head_blobs[p]}\n    base ${pin.base_blobs[p]}`);
  process.exit(0);
}

if (MODE === "post") {
  const pin = JSON.parse(fs.readFileSync(PIN, "utf8"));
  fetchMain();
  const now = sh("git rev-parse origin/main");
  const lines = [];
  const checks = [];
  const record = (name, ok, detail) => { checks.push({ name, ok, detail }); lines.push(`${ok ? "OK  " : "FAIL"} ${name}: ${detail}`); };

  record("pr_head_is_gated_commit", pin.pr_head === pin.head, `pr head ${pin.pr_head} gated ${pin.head}`);
  record("landing_parent_pinned", /^[0-9a-f]{40}$/.test(pin.base), `main was ${pin.base} when the prediction was taken`);
  if (now === pin.base) { console.log("NOT_LANDED_YET main is still the pinned parent " + pin.base); process.exit(2); }
  record("main_moved_off_parent", now !== pin.base, `main is now ${now}`);
  const treeNow = treeOf(now);
  record("landed_tree_equals_prediction", treeNow === pin.predicted_tree, `tree(origin/main)=${treeNow} predicted=${pin.predicted_tree}`);

  const extra = diffPaths(pin.base, now).sort().join(",");
  record("changed_paths_are_exactly_the_landing_delta", extra === pin.landing_paths.join(","), `landed=${extra.split(",").filter(Boolean).length} predicted=${pin.landing_paths.length}`);
  for (const p of pin.paths) {
    record("pr_content_in_main " + p, blobOf(now, p) === pin.head_blobs[p], `head ${pin.head_blobs[p]} landed ${blobOf(now, p)}`);
  }
  for (const p of pin.landing_paths) {
    record("predicted_blob_carried " + p, blobOf(now, p) === pin.landing_blobs[p], `predicted ${pin.landing_blobs[p]} landed ${blobOf(now, p)}`);
  }
  const noops = pin.paths.filter((p) => !pin.landing_paths.includes(p));
  record("untouched_authored_paths_were_already_on_main",
    noops.every((p) => pin.base_blobs[p] === pin.head_blobs[p]),
    `${noops.length} authored path(s) unchanged by the landing: ${noops.join(",") || "(none)"}`);
  // Negative controls: an "all identical" reading is only meaningful if the same comparisons can report a
  // mismatch. Both controls plant a genuinely different value — main's tree against the merge base, and a
  // real pre-change blob against a path the PR did change — and both must come out unequal.
  const wrongTree = treeOf(pin.merge_base);
  record("planted_tree_mismatch_is_detected", treeNow !== wrongTree, `landed tree vs merge-base tree ${wrongTree} reports inequality`);
  const moved = pin.paths.filter((p) => pin.base_blobs[p] !== pin.head_blobs[p])[0];
  record("planted_blob_mismatch_is_detected", moved !== undefined && blobOf(now, moved) !== pin.base_blobs[moved],
    moved ? `changed path ${moved}: landed ${blobOf(now, moved)} vs planted pre-change ${pin.base_blobs[moved]}` : "no authored path differs from the pinned base, so nothing could be planted");
  // Same caret hazard as treeOf: `%P` reports parents without needing `rev^`.
  const parents = sh(`git log -1 --format=%P ${now}`).split(/\s+/).filter(Boolean);
  record("landing_is_squash_with_one_parent", parents.length === 1, `parents(origin/main)=${parents.join(",") || "(none)"}`);
  record("landing_parent_is_the_pinned_base", (parents[0] || "") === pin.base, `parent=${parents[0] || "(none)"} pinned=${pin.base}`);
  const ancestor = (() => { try { execSync(`git merge-base --is-ancestor ${pin.head} ${now}`, { cwd: WT, stdio: "ignore" }); return true; } catch { return false; } })();
  record("gated_head_is_non_ancestor", !ancestor, `merge-base --is-ancestor ${pin.head.slice(0, 9)} ${now.slice(0, 9)} -> ${ancestor}`);
  const merged = prView(["state", "mergedAt", "mergeCommit"]);
  record("pr_closed_as_merged", merged.state === "MERGED", `state=${merged.state} mergedAt=${merged.mergedAt} mergeCommit=${(merged.mergeCommit && merged.mergeCommit.oid) || "(squash: no merge commit field)"}`);
  const red = checks.filter((c) => !c.ok);
  console.log(lines.join("\n"));
  console.log(`LEDGER ${red.length === 0 ? "GREEN" : "RED"} pr=${PR} checks=${checks.length} red=${red.length} landed=${now} tree=${treeNow} predicted=${pin.predicted_tree} parent=${pin.base}`);
  process.exit(red.length === 0 ? 0 : 1);
}
console.log("MODE must be pre or post");
process.exit(64);
