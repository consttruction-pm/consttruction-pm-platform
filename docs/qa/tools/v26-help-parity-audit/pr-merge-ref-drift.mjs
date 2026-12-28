#!/usr/bin/env node
/**
 * HS-035 - did the tree CI scored have anything to do with the tree that landed?
 *
 * A `pull_request` rollup runs on GitHub's merge ref, `refs/pull/<n>/merge`, which is the head merged onto the base
 * the PR names. A squash-merge lands the head onto whatever `main` is when the button is pressed. Those two bases are
 * the same commit only while nobody else lands first, and this line was twice in one day where they were not: #2884
 * scored over `f8b044d77` and landed on `1b8ba9c892`, and #2888 scored over `371ce8b8d2` and landed on `38e7549242` -
 * measured from the two landing commits and their PRs, with all eight of #2888's legs starting between `06:32:24Z`
 * and `06:33:19Z` and five of them completing before #2886 joined main at `06:38:52Z`. A green rollup is then a
 * statement about a tree that never landed.
 *
 * The comparison cannot be made afterwards either. Measured 2026-12-28: `git ls-remote origin refs/pull/2888/merge`
 * and `refs/pull/2884/merge` both print nothing once the squash is in, while `refs/pull/<n>/head` is still there. So
 * the merge ref has to be read before the button is pressed, which is what this tool is for.
 *
 * It answers one question, from local git objects only - no network, no platform session, nothing written:
 *
 *   --check                          judge a landing (default)
 *   --landed=<sha>                   the commit now on main
 *   --head=<sha>                     the PR head CI scored
 *   --base=<sha>                     the commit the branch was cut from - NOT `pull_request.base.sha`, which is main's
 *                                    tip at the last sync and can sit *ahead* of the head's ancestry (measured on
 *                                    #2890: the cut is `ac69e21497`, the declared base `ef4d11c9b7`, and asking the
 *                                    tool the second one turns 1 owned path into 16 and a SAFE into a REFUSED)
 *   --merge-ref=<sha|ref>            the PR merge ref, read while it still exists (env CUBI_PR_MERGE_REF)
 *   --repo=<dir>                     the clone to ask, for a fixture (default: the working directory)
 *   --json=<path>                    also write the verdict object
 *
 * Five claims, in `PROBLEMS`. A drifted base is not automatically a refusal - it is a refusal when it changes
 * something this branch owns. When it does, the tool rebuilds the combination the way #2880 built it by hand
 * (`git merge-tree --write-tree <main tip> <head>`) and asks whether that tree is the tree that landed, path by
 * path. `EXPLAINED` then means the content is accounted for; it does not mean CI tested it, and the line says so.
 *
 * Line survival is counted whole line by whole line, never by substring. A branch that re-wraps a paragraph leaves the
 * line it deleted as the leading part of a longer one, and `String.includes()` reads that as the line coming back. The
 * first version of this tool refused its own landing, #2892, on exactly that reading: `rather than quietly narrowing
 * coverage.` is gone as a line and present as the leading characters of line 43 of the landed `README.md`.
 *
 * An unreadable or absent merge ref is a refusal, not a pass. `NOT RE-MEASURED` with exit 0 is exactly the shape that
 * lets an unchecked landing through, so here the safe direction is the hard one, even though HS-032 and HS-016 chose
 * a printed `not_re_measured` for their environment gaps: those claims re-runs in a full clone, this one has an
 * expiry date and cannot.
 */

import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const PROBLEMS = {
  "landing-is-squash": "the landed commit has exactly one parent, so the branch was squashed and not merged",
  "merge-ref-parent": "the tree CI scored is the tree that landed for every path this branch owns",
  "owned-path-blob-identity": "every path this branch owns is byte-identical between the head and the landing, or "
    + "the difference is accounted for by an edit main made to that same path",
  "shared-path-line-survival": "for a path both sides edited, every line this branch added is a whole line of the "
    + "landing and no line it dropped is one",
  "base-is-ancestor": "the commit named as the cut point is an ancestor of the head, so the owned path set is this "
    + "branch's own work and not somebody else's landing",
};

function arg(name, fallback = null) {
  const exact = process.argv.find((x) => x.startsWith(`--${name}=`));
  if (exact) return exact.slice(name.length + 3);
  return process.argv.includes(`--${name}`) ? true : fallback;
}

function makeGit(dir) {
  function raw(args) {
    try {
      return { status: 0, out: execFileSync("git", ["-C", dir, ...args],
        { encoding: "utf8", maxBuffer: 64 * 1024 * 1024, stdio: ["ignore", "pipe", "pipe"] }) };
    } catch (e) {
      return { status: typeof e.status === "number" ? e.status : 1, out: `${e.stdout || ""}${e.stderr || ""}` };
    }
  }
  function git(args, allowFail = false) {
    const r = raw(args);
    if (r.status === 0) return r.out.trim();
    if (allowFail) return null;
    throw new Error(`git ${args.join(" ")}: ${r.out.trim().split("\n")[0] || "failed"}`);
  }
  git.raw = raw;
  return git;
}

/** `git merge-tree --write-tree` exits 1 on a conflict while still printing the tree, so the status must be seen. */
function mergeTree(git, onto, other) {
  const r = git.raw(["merge-tree", "--write-tree", onto, other]);
  const first = r.out.split("\n").filter(Boolean)[0] || "";
  const tree = /^[0-9a-f]{40}$/.test(first.trim()) ? first.trim() : null;
  const conflicts = (r.out.match(/^CONFLICT .*$/gm) || []).map((x) => x.trim());
  return { ok: r.status === 0 && tree !== null, tree, conflicts };
}

/**
 * Blob id of a path in a commit or a tree. Per path, not per tree: `git ls-tree -r` over this repository prints
 * 11,582 lines and overran the default child-process buffer while this check was being prototyped (the first version,
 * D:/Temp/row105/drift-proto.mjs, died exactly there on 2026-12-28).
 */
function blobOf(git, ref, path) {
  const out = git(["rev-parse", "--verify", "-q", `${ref}:${path}`], true);
  return out && out.trim() ? out.trim() : "absent";
}

function parents(git, sha) {
  const out = git(["rev-list", "--parents", "-n", "1", sha], true);
  if (!out) return null;
  return out.split(/\s+/).filter(Boolean).slice(1);
}

function nameOnly(git, range) {
  return (git(["diff", "--name-only", range], true) || "").split("\n").filter(Boolean);
}

function changedLines(git, base, head, path, sign) {
  const diff = git(["diff", `${base}:${path}`, `${head}:${path}`], true) || "";
  return diff.split("\n")
    .filter((x) => x.startsWith(sign) && !x.startsWith(sign.repeat(3)))
    .map((x) => x.slice(1))
    .filter((x) => x.trim());
}

/**
 * The landed blob as a set of whole lines, blank ones dropped. Split rather than searched: containment would let a
 * re-wrapped paragraph masquerade as a restored line, in both directions - a deleted line whose text now opens a
 * longer one, and an added line that only survives because somebody else's text grew around it.
 */
function landedLines(git, landed, path) {
  const text = git(["show", `${landed}:${path}`], true) || "";
  return { text, set: new Set(text.split("\n").filter((x) => x.trim())) };
}

function judge({ git, landed, head, base, mergeRef }) {
  const problems = [];
  const refused = new Set();

  const landingParents = parents(git, landed) || [];
  const preTip = landingParents[0] || null;
  if (landingParents.length !== 1) {
    problems.push(`NOT SQUASH the landed commit carries ${landingParents.length} parents, so this was not a `
      + "squash-merge");
    refused.add("landing-is-squash");
  }

  const owned = nameOnly(git, `${base}..${head}`);
  const cutIsAncestor = git.raw(["merge-base", "--is-ancestor", base, head]).status === 0;
  if (!cutIsAncestor) {
    problems.push(`BASE MOVED ${base.slice(0, 10)} is not an ancestor of the head - the named base is main's newer `
      + "tip, so the diff over it belongs to whatever landed in between and not to this branch. Ask git where the "
      + "branch was cut: `git merge-base <head> <landing parent>`");
    refused.add("base-is-ancestor");
  }
  const foreign = preTip ? nameOnly(git, `${base}..${preTip}`) : [];
  const shared = owned.filter((p) => foreign.includes(p));

  let mergeParents = null;
  if (!mergeRef) {
    problems.push("NO MERGE REF no --merge-ref was given, so the tree CI scored has no subject to compare against. "
      + "Fetch refs/pull/<n>/merge before landing - it is gone afterwards.");
    refused.add("merge-ref-parent");
  } else {
    mergeParents = parents(git, mergeRef);
    if (mergeParents === null) {
      problems.push(`NO MERGE REF ${mergeRef} is not readable in this clone, and refs/pull/<n>/merge disappears once `
        + "the PR lands - fetch it before the button");
      refused.add("merge-ref-parent");
    }
  }

  const sameScoredBase = mergeParents ? Boolean(preTip && mergeParents.includes(preTip)) : null;
  const scoredDrift = owned.filter((p) => mergeParents && blobOf(git, mergeRef, p) !== blobOf(git, landed, p));

  // Rebuild the combination locally only when the scored tree and the landing disagree on something this branch owns.
  let trial = null;
  let trialNote = null;
  const trialDrift = [];
  if (mergeParents && sameScoredBase === false && scoredDrift.length) {
    const mt = mergeTree(git, preTip, head);
    if (!mt.ok) {
      problems.push(`TRIAL ${mt.conflicts.length ? `CONFLICTS (${mt.conflicts.join(" | ")})` : "UNBUILDABLE"} - git `
        + `merge-tree ${preTip.slice(0, 10)} ${head.slice(0, 10)} produced no usable tree, so the landing carries a `
        + "resolution that neither CI nor this rebuild scored");
      refused.add("merge-ref-parent");
    } else {
      trial = mt.tree;
      for (const p of owned) {
        if (blobOf(git, trial, p) !== blobOf(git, landed, p)) trialDrift.push(p);
      }
      if (trialDrift.length) {
        problems.push(`TRIAL DIFFERS ${trialDrift.join(", ")} - the locally built combination is not what landed, so `
          + "no tree this line scored or rebuilt is the tree main now carries");
        refused.add("merge-ref-parent");
        trialNote = `rebuilt ${trial.slice(0, 10)}, ${trialDrift.length} owned path(s) still differ`;
      } else {
        trialNote = `rebuilt ${trial.slice(0, 10)}: every owned path matches the landing. Content accounted for - CI `
          + "still scored a different tree, so re-running the legs against this tree is the caller's evidence, not this tool's";
      }
    }
  }

  const drifted = [];
  const explained = [];
  const unjustified = [];
  for (const path of owned) {
    if (blobOf(git, head, path) === blobOf(git, landed, path)) continue;
    drifted.push(path);
    if (!shared.includes(path)) {
      unjustified.push(path);
      continue;
    }
    const added = changedLines(git, base, head, path, "+");
    const dropped = changedLines(git, base, head, path, "-");
    const here = landedLines(git, landed, path);
    const missing = added.filter((x) => !here.set.has(x));
    const back = dropped.filter((x) => here.set.has(x));
    const wrapped = dropped.filter((x) => !here.set.has(x) && here.text.includes(x)).length;
    const insideOnly = missing.filter((x) => here.text.includes(x)).length;
    explained.push({
      path, added: added.length, dropped: dropped.length,
      kept: added.length - missing.length, gone: dropped.length - back.length,
      wrapped, insideOnly,
    });
    if (missing.length || back.length) {
      unjustified.push(path);
      problems.push(`LOST LINES ${path} - ${missing.length} of ${added.length} added lines absent from the landing, `
        + `${back.length} of ${dropped.length} dropped lines still present, counted as whole lines`);
      refused.add("shared-path-line-survival");
    }
  }
  if (unjustified.length) {
    problems.push(`DRIFT ${unjustified.join(", ")} - this branch owns the path and nothing on main explains the `
      + "difference between the head and the landing");
    refused.add("owned-path-blob-identity");
  }
  if (sameScoredBase === false && !scoredDrift.length) {
    trialNote = "the base drifted but no path this branch owns differs between the scored tree and the landing";
  }

  let verdict;
  if (refused.size) verdict = "REFUSED";
  else if (scoredDrift.length || drifted.length || sameScoredBase === false) verdict = "EXPLAINED";
  else verdict = "SAFE";

  return {
    landed,
    landingParents,
    preTip,
    head,
    base,
    mergeRef: mergeRef || null,
    mergeParents,
    sameScoredBase,
    owned,
    ownedCount: owned.length,
    cutIsAncestor,
    foreign,
    foreignCount: foreign.length,
    shared,
    sharedCount: shared.length,
    scoredDrift,
    headDrift: drifted,
    unjustified,
    explained,
    trial,
    trialDrift,
    trialNote,
    claims: Object.keys(PROBLEMS).length,
    refusing: refused.size,
    refused: [...refused],
    problems,
    verdict,
  };
}

function main() {
  const repo = resolve(String(arg("repo", process.cwd())));
  const git = makeGit(repo);
  const landed = arg("landed");
  const head = arg("head");
  const base = arg("base");
  if (!landed || !head || !base) {
    process.stdout.write("usage: pr-merge-ref-drift.mjs --check --landed=<sha> --head=<sha> --base=<sha> "
      + "[--merge-ref=<sha|ref>] [--repo=<dir>] [--json=<path>]\n");
    process.exit(2);
  }
  const mergeRefArg = arg("merge-ref", process.env.CUBI_PR_MERGE_REF);
  const mergeRef = mergeRefArg ? String(mergeRefArg) : null;
  const v = judge({ git, landed: String(landed), head: String(head), base: String(base), mergeRef });
  if (arg("json")) writeFileSync(String(arg("json")), JSON.stringify(v, null, 2) + "\n");
  process.stdout.write(`landing ${v.landed.slice(0, 10)}: parent ${(v.preTip || "none").slice(0, 10)}, `
    + `${v.landingParents.length} parent${v.landingParents.length === 1 ? "" : "s"}\n`);
  const shown = mergeRef ? (/^[0-9a-f]{40}$/.test(mergeRef) ? mergeRef.slice(0, 10) : mergeRef) : "not given";
  process.stdout.write(`merge ref ${shown}: `
    + (v.mergeParents
      ? `parents ${v.mergeParents.map((x) => x.slice(0, 10)).join(" ")}, scored base == landing parent? `
        + `${v.sameScoredBase ? "yes" : "no"}`
      : "unreadable here") + "\n");
  process.stdout.write(`head ${v.head.slice(0, 10)} cut from ${v.base.slice(0, 10)} `
    + `(ancestor of the head? ${v.cutIsAncestor ? "yes" : "no"}): ${v.ownedCount} owned paths, `
    + `${v.foreignCount} paths main moved underneath, ${v.sharedCount} shared, ${v.scoredDrift.length} owned paths `
    + `scored differently from what landed, ${v.headDrift.length} changed head..landing\n`);
  for (const e of v.explained) {
    process.stdout.write(`  combined ${e.path}: added ${e.kept}/${e.added} present, dropped ${e.gone}/${e.dropped} `
      + "absent"
      + (e.wrapped || e.insideOnly
        ? ` (${e.wrapped} dropped, ${e.insideOnly} added present only inside a longer landed line)` : "") + "\n");
  }
  if (v.trialNote) process.stdout.write(`  ${v.trialNote}\n`);
  for (const p of v.problems) process.stdout.write(`  ${p}\n`);
  if (v.refused.length) process.stdout.write(`  refused: ${v.refused.join(", ")}\n`);
  process.stdout.write(`${v.claims} claims, ${v.refusing} refusing, ${v.verdict}\n`);
  if (v.refusing) process.exit(1);
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url))) {
  main();
}

export { judge, makeGit, blobOf, PROBLEMS };
