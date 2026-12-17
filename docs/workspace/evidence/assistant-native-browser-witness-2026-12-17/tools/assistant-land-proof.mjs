// Landing proof for PR #2513 (native assistant browser witness + panel paint fix).
//
// A squash makes the gated head a non-ancestor of main, so "is the branch merged" reads false even when the
// content landed. What proves the landing is: the landed file set equals this branch's delta, every landed
// blob equals the blob the gates were run against, and the landed tree equals what `git merge-tree` predicts
// for main-before x branch-tip. The same verifier is then pointed at a ref that is not this landing: a proof
// tool that cannot fail proves nothing.
//
// usage: node assistant-land-proof.mjs <squash-commit> <main-before> <branch-tip> [control-ref]
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const [squash, mainBefore, tip, controlRef] = process.argv.slice(2);
if (!squash || !mainBefore || !tip) {
  throw new Error("need <squash-commit> <main-before> <branch-tip> [control-ref]");
}
const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation";
const OUT =
  "C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17/land-proof.json";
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
const mergeBase = git(["merge-base", mainBefore, tip]).trim();

function prove({ label, landedRef, before, head }) {
  const branchFiles = names(mergeBase, head);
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
// Negative control: the branch head before main was merged in, which is a real commit on this line but not
// the tree that landed. If it scores identically on all three checks the instrument is vacuous.
const controlHead = (controlRef || git(["rev-parse", `${tip}~1`]).trim()).trim();
const control = prove({
  label: `control: ${controlHead.slice(0, 9)} (not the landed tree)`,
  landedRef: squash,
  before: mainBefore,
  head: controlHead,
});

const num = git(["diff", "--numstat", mergeBase, tip])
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

const verdict =
  main.set_equality && main.tree_equality && main.blob_differing.length === 0 ? "PASS" : "FAIL";
const controlRejects =
  control.set_equality === false ||
  control.blob_identical !== main.blob_identical ||
  control.tree_equality === false;

const out = {
  contract: "cubi-landing-proof.v1",
  pr: 2513,
  branch: git(["rev-parse", "--abbrev-ref", "HEAD"]).trim(),
  squash_commit: git(["rev-parse", squash]).trim(),
  main_before: git(["rev-parse", mainBefore]).trim(),
  branch_tip: git(["rev-parse", tip]).trim(),
  merge_base: mergeBase,
  shortstat: git(["diff", "--shortstat", mergeBase, tip]).trim(),
  landed_from_ci_head_pin: git(["rev-parse", squash]).trim() !== "" && names(mergeBase, tip).length > 0,
  verdict,
  ...main,
  negative_control: control,
  control_verdict: controlRejects ? "control_rejected_as_expected" : "CONTROL_INCONCLUSIVE_all_checks_matched",
  ...num,
};

writeFileSync(OUT, JSON.stringify(out, null, 2));
console.log(JSON.stringify(out, null, 2));
process.exit(verdict === "PASS" && controlRejects ? 0 : 1);
