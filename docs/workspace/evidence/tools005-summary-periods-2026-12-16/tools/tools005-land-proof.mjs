// Landing proof for PR #2486 (TOOLS-005), same contract as resource-explorer-v26-2026-12-13/land-proof.json.
//
// A squash makes the gated head a non-ancestor of main, so "is the branch merged" reads false even when the
// content landed. What actually proves the landing is: the landed file set equals this branch's delta, every
// landed blob equals the blob the gates were run against, and the landed tree equals what `git merge-tree`
// predicts for main-before x branch-tip. The verifier is run against a deliberately wrong ref pair first; a
// proof tool that cannot fail proves nothing.
//
// usage: node tools005-land-proof.mjs <squash-commit> <main-before> <branch-tip> <merge-base>
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const [squash, mainBefore, tip, base] = process.argv.slice(2);
if (!squash || !mainBefore || !tip) {
  throw new Error("need <squash-commit> <main-before> <branch-tip> [merge-base]");
}
const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const git = (args) => execFileSync("git", args, { cwd: ROOT, encoding: "utf8" });
const names = (a, b) =>
  git(["diff", "--name-only", a, b])
    .split(/\r?\n/)
    .filter(Boolean)
    .sort();
const blob = (ref, path) => {
  try {
    return git(["rev-parse", `${ref}:${path}`]).trim();
  } catch {
    return null;
  }
};

function prove({ label, landedRef, before, head }) {
  const branchFiles = names(base, head);
  const landedFiles = names(before, landedRef);
  const set = new Set(branchFiles);
  const missing = landedFiles.filter((f) => !set.has(f));
  const extra = branchFiles.filter((f) => !new Set(landedFiles).has(f));
  let identical = 0;
  const differing = [];
  for (const f of branchFiles) {
    if (landedFiles.includes(f) && blob(landedRef, f) === blob(head, f)) identical += 1;
    else differing.push(f);
  }
  const prediction = git(["merge-tree", "--write-tree", before, head]).split(/\r?\n/)[0].trim();
  const tree = git(["rev-parse", `${landedRef}^{tree}`]).trim();
  return {
    label,
    landed_delta_files: landedFiles.length,
    branch_delta_files: branchFiles.length,
    set_equality: missing.length === 0 && extra.length === 0,
    landed_not_in_branch: missing,
    branch_not_landed: extra,
    blob_identical: identical,
    blob_differing: differing,
    merge_tree_oid: prediction,
    landed_tree_oid: tree,
    tree_equality: prediction === tree,
  };
}

const main = prove({ label: "main-before x branch-tip", landedRef: squash, before: mainBefore, head: tip });

// Negative control: the same verifier pointed at a commit that is not this landing. Any of the three
// booleans flipping to false here is the proof that the real run's `true` values are measured.
const controlHead = git(["rev-parse", `${tip}~1`]).trim();
const control = prove({ label: "control: previous commit on the branch", landedRef: squash, before: mainBefore, head: controlHead });

const stat = git(["diff", "--shortstat", base || mainBefore, tip]).trim();
const num = git(["diff", "--numstat", base || mainBefore, tip])
  .split(/\r?\n/)
  .filter(Boolean)
  .reduce(
    (acc, line) => {
      const [add, del, path] = line.split("\t");
      if (path) {
        const area = path.split("/")[0];
        acc.areas[area] = (acc.areas[area] || 0) + 1;
      }
      if (add !== "-") acc.lines["+"] += Number(add);
      if (del !== "-") acc.lines["-"] += Number(del);
      return acc;
    },
    { areas: {}, lines: { "+": 0, "-": 0 } },
  );

const out = {
  pr: 2486,
  branch: "tools/tools-005-summary-service",
  squash_commit: git(["rev-parse", squash]).trim(),
  main_before: git(["rev-parse", mainBefore]).trim(),
  branch_tip: git(["rev-parse", tip]).trim(),
  merge_base: git(["merge-base", mainBefore, tip]).trim(),
  shortstat: stat,
  ...main,
  negative_control: control,
  control_verdict:
    control.set_equality === false || control.blob_identical !== main.blob_identical
      ? "control_rejected_as_expected"
      : "CONTROL_INCONCLUSIVE_set_matched_too",
  ...num,
};

writeFileSync(
  "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/tools005-summary-periods-2026-12-16/land-proof.json",
  JSON.stringify(out, null, 2),
);
console.log(JSON.stringify(out, null, 2));
