// Landing proof for PR #2595 (AUTH-001 coordinate repoint), measured by tree equality.
//
//   node land-2595.cjs pre     -> pins the landing parent, the predicted tree and the head blobs
//   node land-2595.cjs post    -> re-fetches main, compares, and prints the ledger prose
//
// A squash-merge makes the gated head a non-ancestor of main, so "was merged" is only observable as
// tree equality: tree(landed commit) must equal the tree merge-tree predicted for head x landing parent.
// The instrument carries a NOT_LANDED_YET sentinel and is self-checked against a planted mismatch before
// it is allowed to report GREEN, so an "all identical" reading cannot be vacuous.
const { execSync } = require("node:child_process");
const fs = require("node:fs");
const WT = "C:/Users/SAAM FF/AppData/Local/cubi-ws011-docs";
const REPO = "consttruction-pm/consttruction-pm-platform";
const HEAD = "459c4877539753db25f97ef1e9e45dd2136331cd";
const PIN = "C:/Users/SAAM FF/AppData/Local/Temp/land-2595-pin.json";
const MODE = process.argv[2];
function sh(cmd) { return execSync(cmd, { cwd: WT, encoding: "utf8", maxBuffer: 128 * 1024 * 1024 }).trim(); }
// Every interpolated path comes from `git diff --name-only`, so it is machine output rather than user text,
// but it still reaches a shell string. Anything outside a plain repository path is refused outright, so a
// metacharacter cannot turn the reader into a command.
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
function prView(pr, fields) {
  return ghJson(`gh pr view ${pr} -R ${REPO} --json ${fields.join(",")}`);
}

function fetchMain() {
  sh("git fetch -q origin +refs/heads/main:refs/remotes/origin/main");
  return sh("git rev-parse origin/main");
}
// cmd.exe is execSync's shell on Windows and treats `^` as an escape, so `rev^{tree}` silently arrives as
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
function blobs(ref, paths) {
  const out = {};
  for (const raw of paths) { const p = safePath(raw); out[p] = blobOf(ref, p); }
  return out;
}
// A path the merge deletes exists on only one side, so a failed rev-parse is a measurement, not a crash.
function blobOf(ref, raw) {
  const p = safePath(raw);
  try { return execSync(`git rev-parse "${ref}:${p}"`, { cwd: WT, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim(); }
  catch { return "ABSENT"; }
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
  const pr = prView(2595, ["headRefOid", "state", "isDraft", "mergeable"]);
  const prHead = pr.headRefOid;
  const state = { state: pr.state, isDraft: pr.isDraft, mergeable: pr.mergeable };
  const base = fetchMain();
  // Two different path sets matter and conflating them produced a false deletion: the files the PR authors
  // (merge-base..head) versus the files the landing changes against main's current tip (base..prediction).
  // Main moved by another line's commit, so a head-vs-tip diff listed that line's files as missing.
  const mergeBase = sh(`git merge-base ${base} ${HEAD}`);
  const prPaths = diffPaths(mergeBase, HEAD);
  const tree = predictedTree(base, HEAD);
  const landingPaths = diffPaths(base, tree);
  const pin = {
    at: new Date().toISOString(),
    pr_head: prHead, head: HEAD, base, merge_base: mergeBase, state,
    predicted_tree: tree,
    head_blobs: blobs(HEAD, prPaths),
    base_blobs: blobs(base, prPaths),
    landing_blobs: blobs(tree, landingPaths),
    paths: prPaths,
    landing_paths: landingPaths,
  };
  fs.writeFileSync(PIN, JSON.stringify(pin, null, 2));
  console.log(`pinned base=${base} merge_base=${mergeBase} predicted_tree=${tree} pr_paths=${prPaths.length} landing_paths=${landingPaths.length} head_matches_pr=${prHead === HEAD} state=${JSON.stringify(state)}`);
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
  const isLanded = now !== pin.base;
  if (!isLanded) { console.log("NOT_LANDED_YET main is still the pinned parent " + pin.base); process.exit(2); }
  record("main_moved_off_parent", isLanded, `main is now ${now}`);
  const treeNow = treeOf(now);
  record("landed_tree_equals_prediction", treeNow === pin.predicted_tree, `tree(origin/main)=${treeNow} predicted=${pin.predicted_tree}`);

  const extra = diffPaths(pin.base, now).sort().join(",");
  const expected = pin.landing_paths.join(",");
  record("changed_paths_are_exactly_the_landing_delta", extra === expected, `landed=${extra.split(",").filter(Boolean).length} predicted=${pin.landing_paths.length}`);
  // Content carry: every file the PR authored has main's copy byte-identical to the gated head, and every
  // file the landing touched has the predicted blob. A path outside both lists is untouched by this merge.
  for (const raw of pin.paths) {
    const p = safePath(raw);
    record("pr_content_in_main " + p, blobOf(now, p) === pin.head_blobs[p], `head ${pin.head_blobs[p]} landed ${blobOf(now, p)}`);
  }
  for (const raw of pin.landing_paths) {
    const p = safePath(raw);
    record("predicted_blob_carried " + p, blobOf(now, p) === pin.landing_blobs[p], `predicted ${pin.landing_blobs[p]} landed ${blobOf(now, p)}`);
  }
  // Files the PR authored that the landing does not touch are only legitimate when main already held the
  // identical blob (a merge commit re-parented rather than a re-apply), so that equality is asserted too.
  const noops = pin.paths.filter((p) => !pin.landing_paths.includes(p));
  record("untouched_authored_paths_were_already_on_main",
    noops.every((p) => pin.base_blobs[p] === pin.head_blobs[p]),
    `${noops.length} authored path(s) unchanged by the landing: ${noops.join(",") || "(none)"}`);
  // Negative controls: an "all identical" reading is only meaningful if the same comparisons can report a
  // mismatch. Both controls plant a genuinely different value — main's tree against the merge base, and a
  // real pre-change blob against a path the PR did change — and both must come out unequal.
  const wrongTree = treeOf(pin.merge_base);
  record("planted_tree_mismatch_is_detected", treeOf(now) !== wrongTree, `landed tree vs merge-base tree ${wrongTree} reports inequality`);
  const moved = pin.paths.filter((p) => pin.base_blobs[p] !== pin.head_blobs[p])[0];
  record("planted_blob_mismatch_is_detected", moved !== undefined && blobOf(now, moved) !== pin.base_blobs[moved],
    moved ? `changed path ${moved}: landed ${blobOf(now, moved)} vs planted pre-change ${pin.base_blobs[moved]}` : "no authored path differs from the pinned base, so nothing could be planted");
  // Same caret hazard as treeOf: `%P` reports parents without needing `rev^`.
  const parents = sh(`git log -1 --format=%P ${now}`).split(/\s+/).filter(Boolean);
  record("landing_is_squash_with_one_parent", parents.length === 1, `parents(origin/main)=${parents.join(",") || "(none)"}`);
  const missingParent = parents[0] || "";
  record("landing_parent_is_the_pinned_base", missingParent === pin.base, `parent=${missingParent} pinned=${pin.base}`);
  const ancestor = (() => { try { execSync(`git merge-base --is-ancestor ${pin.head} ${now}`, { cwd: WT, stdio: "ignore" }); return true; } catch { return false; } })();
  record("gated_head_is_non_ancestor", !ancestor, `merge-base --is-ancestor ${pin.head.slice(0, 9)} ${now.slice(0, 9)} -> ${ancestor}`);
  const merged = prView(2595, ["state", "mergedAt", "mergeCommit"]);
  const summary = { state: merged.state, mergedAt: merged.mergedAt, sha: merged.mergeCommit && merged.mergeCommit.oid };
  record("pr_closed_as_merged", summary.state === "MERGED", `state=${summary.state} mergedAt=${summary.mergedAt} mergeCommit=${summary.sha || "(squash: no merge commit field)"}`);
  const red = checks.filter((c) => !c.ok);
  console.log(lines.join("\n"));
  console.log(`LEDGER ${red.length === 0 ? "GREEN" : "RED"} checks=${checks.length} red=${red.length} landed=${now} tree=${treeNow} predicted=${pin.predicted_tree} parent=${pin.base}`);
  process.exit(red.length === 0 ? 0 : 1);
}
console.log("MODE must be pre or post");
process.exit(64);
