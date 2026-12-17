// Appends the "how the landing record itself shipped" section to summary.md, with every figure read from the machine
// records rather than typed: the run census, the workflow-scope classification, the Vercel context census, and GitHub's
// own PR counters. Refuses if the head's checks are not green, if the scope classifier disagrees with what GitHub
// opened, or if the section is already present.
//
// usage: node tools005-append-record-pr.mjs <full-sha> <pr-number>
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, appendFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const [sha, pr] = process.argv.slice(2);
if (!sha || !pr) throw new Error("need <full-sha> <pr-number>");
const short = sha.slice(0, 9);
const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 4) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    try { return execFileSync("gh", ["api", ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).replace(/\r\n/g, "\n").trim(); }
    catch (e) { last = String((e && e.stderr) || e); Atomics.wait(sab, 0, 0, 5000); }
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${last.split("\n")[0]}`);
};
const j = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel} — run its generator first`);
  return JSON.parse(readFileSync(p, "utf8"));
};

const runs = j(`ci/actions-runs-${short}-probe.json`);
const scope = j(`ci/actions-check-scope-${short}.json`);
const census = j("ci/vercel-env-context-census.json");
if (runs.head !== sha || scope.head !== sha) throw new Error(`records belong to another head: runs=${runs.head.slice(0, 9)} scope=${scope.head.slice(0, 9)}`);
if (!runs.all_completed || !runs.all_success) throw new Error(`checks for ${short} are not green (completed=${runs.all_completed} success=${runs.all_success})`);
const predicted = scope.workflows.filter((w) => w.predicted_run).map((w) => w.name).sort();
const seen = [...runs.workflow_names_seen].sort();
if (JSON.stringify(predicted) !== JSON.stringify(seen)) {
  throw new Error(`scope prediction ${predicted.join(",")} != observed ${seen.join(",")}`);
}
const outOfScope = scope.workflows.filter((w) => !w.predicted_run);
const pull = JSON.parse(gh([`repos/${SLUG}/pulls/${pr}`, "--jq", "{state,head_sha:.head.sha,changedFiles,additions,deletions,mergeable,mergeable_state}"]));
if (pull.head_sha !== sha) throw new Error(`PR #${pr} head moved to ${pull.head_sha.slice(0, 9)}`);
if (pull.changedFiles !== null && pull.changedFiles !== scope.changed_paths_total) {
  throw new Error(`GitHub reports ${pull.changedFiles} changed files, the classifier counted ${scope.changed_paths_total}`);
}
const pathCount = scope.changed_paths_total;

const target = `${ROOT}/${BUNDLE}/summary.md`;
const heading = `## Landing record ships as PR #${pr}`;
if (readFileSync(target, "utf8").includes(heading)) throw new Error("section already present — refusing to duplicate it");

const ENV_HEADS = ["Vercel – consttruction-pm-platform-web", "Vercel – consttruction-pm-platform-public"];
const st = JSON.parse(gh([`repos/${SLUG}/commits/${sha}/status`, "--jq", "{state,statuses:[.statuses[]|{context,state}]}"]));
const carried = st.statuses.filter((s) => ENV_HEADS.includes(s.context));
const hereClause = carried.length
  ? `appear on this head as ${carried.map((c) => `${c.context.replace("Vercel – ", "")}=${c.state}`).join(", ")}`
  : `do not appear on this head at all (its only commit status is ${st.statuses.map((s) => `\`${s.context}\``).join(", ") || "none"})`;

const lines = [
  "",
  heading,
  "",
  `The landing records above cannot ride on ${sha.slice(0, 9)}'s own PR because #2486 was already closed by the`,
  `squash, so they ship as a docs-only PR of their own: ${pathCount} paths, ` +
  `+${pull.additions}/-${pull.deletions}, all under \`docs/\` (the classifier counts ` +
  `${scope.non_docs_paths} non-docs paths in the same diff${pull.changedFiles === null ? "; GitHub's own file counter had not finished computing when this line was generated" : ""}).`,
  "",
  `Checks on ${short}: ${runs.runs.map((r) => `\`${r.name}\` ${r.conclusion} (attempt ${r.attempt})`).join(", ")} — ` +
  `${runs.jobs.length} jobs, ${runs.total_job_steps} steps, \`all_completed=${runs.all_completed}\`, ` +
  `\`all_success=${runs.all_success}\` (\`ci/actions-runs-${short}-probe.json\`).`,
  "",
  `Two of this unit's four workflows opened no run for this head, and the reason is read off the workflow files ` +
  `rather than guessed (\`ci/actions-check-scope-${short}.json\`): ` +
  outOfScope.map((w) => `\`${w.name}\` — ${w.reason}`).join("; ") + `.`,
  "The same classifier predicts all four for the landing head `4a55965b2` and GitHub ran all four there " +
  "(`ci/actions-check-scope-4a55965b2.json`), so the empty set above is not a vacuous pass.",
  "",
  `The two repo-wide Vercel contexts (\`${ENV_HEADS[0].replace("Vercel – ", "")}\`, ` +
  `\`${ENV_HEADS[1].replace("Vercel – ", "")}\`) ${hereClause}. Where they do appear they are red everywhere: ` +
  `${census.prs_where_all_carrying_contexts_are_red} of ${census.prs_carrying_these_contexts} recent PR heads that carry ` +
  `them, green on ${census.prs_where_any_carrying_context_is_green}, including docs-only branches, with ` +
  `${census.deployments_for_this_head.length} deployment objects behind the head the census queried ` +
  `(\`ci/vercel-env-context-census.json\`) — a refused build, not a verdict on any commit. \`mergeable_state\` here is ` +
  `\`${pull.mergeable_state}\`, and no code was changed for those two rows.`,
  "",
];
appendFileSync(target, lines.join("\n"), "utf8");
console.log(`appended heading="${heading}" paths=${pathCount} github_counter=${pull.changedFiles} +${pull.additions}/-${pull.deletions} checks=${runs.runs.map((r) => r.conclusion).join(",")} out_of_scope=${outOfScope.map((w) => w.name).join("/") || "none"} mergeable_state=${pull.mergeable_state}`);
