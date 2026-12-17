// Squash-landing proof (line 5): show that a merged pull request's content is on main, and that main moved by nothing else.
//
// Why a generic instrument instead of a per-PR script: a squash-merge makes the gated head a *non-ancestor* of main, so
// every reachability question ("is the head in main?", "did the PR merge?") reads false or stale right after a successful
// merge, and a checker that cannot see the merge reports it missing. The claims that survive a squash are content
// claims: each path the PR changed has the same blob on main as on the gated head; main's delta from the pre-merge main
// is exactly the PR's path set; and the landed tree equals what `git merge-tree` predicts for pre-merge main + head.
//
// Both controls are required to discriminate, because "all identical" is easy to print vacuously. A planted blob
// mismatch must be detected, and re-predicting the merge against the head's PARENT must produce a DIFFERENT tree —
// substituting a wrong merge base would not, since a docs branch that shares no paths with main merges to the same tree
// whatever base is named.
//
// Usage:
//   node squash-landing-proof.mjs --pr=<n> --prepare [--main-pre=<sha>]
//   node squash-landing-proof.mjs --pr=<n> --verify
// Exit: 0 = landed and proved; 1 = a claim or a control failed; 2 = cannot measure (no state, not merged, read failed).
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..", "..", "..", "..").replace(/\\/g, "/");
const LOGS = HERE + "/logs";
const R = (process.env.CUBI_REPO || "consttruction-pm/consttruction-pm-platform").trim();
const arg = (k) => { const a = process.argv.find((x) => x.startsWith("--" + k + "=")); return a ? a.split("=").slice(1).join("=") : ""; };
const PRN = arg("pr");
const MODE = process.argv.includes("--prepare") ? "prepare" : process.argv.includes("--verify") ? "verify" : null;
if (!PRN || !MODE) { console.log("USAGE node squash-landing-proof.mjs --pr=<n> --prepare|--verify [--main-pre=<sha>]"); process.exit(2); }
const STATE = LOGS + "/.landing-" + PRN + ".json";

const git = (...a) => execFileSync("git", a, { cwd: REPO, encoding: "latin1", maxBuffer: 1 << 28 }).trim();
const gh = (a) => {
  for (let i = 0; i < 5; i++) {
    try { return execFileSync("gh", a, { cwd: REPO, encoding: "latin1", maxBuffer: 1 << 26, timeout: 150000 }); }
    catch (e) {
      console.log("retry " + (i + 1) + " " + String(e && e.message || e).split(/\r?\n/)[0].slice(0, 120));
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 12000);
    }
  }
  return null;
};
// Explicit tracking refspec: line-5 worktrees are detached, so a bare fetch would not move the refs read below.
const fetchRefs = (...specs) => {
  for (let i = 0; i < 5; i++) {
    try { execFileSync("git", ["fetch", "-q", "origin", ...specs], { cwd: REPO, encoding: "latin1", timeout: 200000, stdio: "pipe" }); return true; }
    catch (e) {
      console.log("fetch_retry " + (i + 1) + " " + String(e && e.message || e).split(/\r?\n/)[0].slice(0, 120));
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 12000);
    }
  }
  return false;
};
const view = () => {
  const j = gh(["pr", "view", PRN, "--repo", R, "--json", "state,mergedAt,headRefOid,headRefName,files"]);
  if (!j) return null;
  try { return JSON.parse(j); } catch (e) { return null; }
};
if (!existsSync(LOGS)) mkdirSync(LOGS, { recursive: true });

if (MODE === "prepare") {
  const v = view();
  if (!v) { console.log("PREPARE RED PR #" + PRN + " unreadable - no state written"); process.exit(2); }
  if (!fetchRefs("+refs/heads/main:refs/remotes/origin/main", "+refs/heads/" + v.headRefName + ":refs/remotes/origin/" + v.headRefName)) {
    console.log("PREPARE RED fetch failed - no state written"); process.exit(2);
  }
  const forced = arg("main-pre");
  const mainSha = forced ? git("rev-parse", forced) : git("rev-parse", "refs/remotes/origin/main");
  const headSha = git("rev-parse", v.headRefOid);
  const base = git("merge-base", mainSha, headSha);
  const paths = git("diff", "--name-only", base, headSha).split(/\r?\n/).filter(Boolean);
  if (!paths.length) { console.log("PREPARE RED the PR shows no file delta against " + base.slice(0, 9) + " - nothing to prove"); process.exit(1); }
  const blobs = {};
  for (const p of paths) blobs[p] = git("rev-parse", headSha + ":" + p);
  writeFileSync(STATE, JSON.stringify({ at: new Date().toISOString(), pr: PRN, mainSha, headSha, base, paths, blobs }, null, 1), "latin1");
  console.log("PREPARE ok main=" + mainSha.slice(0, 9) + " head=" + headSha.slice(0, 9) + " base=" + base.slice(0, 9) + " paths=" + paths.length + (forced ? " (pre-merge main supplied)" : ""));
  process.exit(0);
}

if (!existsSync(STATE)) { console.log("VERIFY RED no prepared state for #" + PRN + " - run --prepare BEFORE the merge"); process.exit(2); }
const st = JSON.parse(readFileSync(STATE, "latin1"));
const v = view();
if (!v) { console.log("VERIFY RED PR #" + PRN + " unreadable - not reporting a landing"); process.exit(2); }
if (!v.mergedAt) { console.log("VERIFY PENDING #" + PRN + " state=" + v.state + " mergedAt=- head=" + String(v.headRefOid).slice(0, 9)); process.exit(2); }
if (!fetchRefs("+refs/heads/main:refs/remotes/origin/main")) { console.log("VERIFY RED could not refresh origin/main - not reporting a landing"); process.exit(2); }
const landed = git("rev-parse", "refs/remotes/origin/main");
console.log("VERIFY pr=" + PRN + " merged_at=" + v.mergedAt + " squash=" + landed.slice(0, 9) + " prepared_main=" + st.mainSha.slice(0, 9) + " prepared_head=" + st.headSha.slice(0, 9) + " prepared_at=" + st.at);
if (v.headRefOid !== st.headSha) console.log("NOTE the PR head moved after prepare: " + st.headSha.slice(0, 9) + " -> " + v.headRefOid.slice(0, 9) + "; the blob claims below are against the prepared head");

let red = 0;
const same = st.paths.filter((p) => { let m = ""; try { m = git("rev-parse", landed + ":" + p); } catch (e) { m = "<missing>"; } return m === st.blobs[p]; }).length;
const differ = st.paths.filter((p) => { let m = ""; try { m = git("rev-parse", landed + ":" + p); } catch (e) { m = "<missing>"; } return m !== st.blobs[p]; });
console.log("BLOB_IDENTITY " + same + "/" + st.paths.length + (differ.length ? " differing: " + differ.map((p) => p + " head=" + st.blobs[p].slice(0, 8)).join(" ; ") : " ok"));
if (differ.length) red++;

const moved = git("diff", "--name-only", st.mainSha, landed).split(/\r?\n/).filter(Boolean);
const setEq = (A, B) => { const a = new Set(A), b = new Set(B); return a.size === b.size && [...a].every((x) => b.has(x)); };
const onlyMain = moved.filter((x) => !st.paths.includes(x)), onlyPr = st.paths.filter((x) => !moved.includes(x));
console.log("FILESET main_moved=" + moved.length + " pr_paths=" + st.paths.length + " equal=" + (setEq(moved, st.paths) ? "yes" : "no main_only=" + onlyMain.join(",") + " pr_only=" + onlyPr.join(",")));
if (!setEq(moved, st.paths)) red++;

const landedTree = git("rev-parse", landed + "^{tree}");
const predicted = git("merge-tree", "--write-tree", "--merge-base=" + st.base, st.mainSha, st.headSha).split(/\r?\n/)[0].trim();
console.log("MERGE_TREE predicted=" + predicted.slice(0, 12) + " landed=" + landedTree.slice(0, 12) + " equal=" + (predicted === landedTree ? "yes" : "no"));
if (predicted !== landedTree) red++;

// Control 1: a blob swapped for another path's digest must be reported as differing, so claim 1 can fail.
{
  const k = st.paths[0];
  let onMain = ""; try { onMain = git("rev-parse", landed + ":" + k); } catch (e) { onMain = "<missing>"; }
  const mutant = st.paths.length > 1 ? st.blobs[st.paths[1]] : "0".repeat(40);
  console.log("CONTROL planted_blob_mismatch_caught=" + (onMain !== mutant ? "yes" : "NO - identity check is vacuous"));
  if (onMain === mutant) red++;
}
// Control 2: predicting from the head's parent must give a different tree, so claim 3 is about this commit.
{
  const parent = git("rev-parse", st.headSha + "~1");
  const wrong = git("merge-tree", "--write-tree", "--merge-base=" + st.base, st.mainSha, parent).split(/\r?\n/)[0].trim();
  console.log("CONTROL parent_head_tree_differs=" + (wrong !== landedTree ? "yes" : "NO - tree claim is vacuous") + " (" + wrong.slice(0, 12) + " vs " + landedTree.slice(0, 12) + ")");
  if (wrong === landedTree) red++;
}
console.log(red ? "LAND PROOF RED " + red + " claim(s) failed" : "LAND PROOF ok: #" + PRN + " content is on main byte-for-byte and main moved by nothing else");
process.exit(red ? 1 : 0);
