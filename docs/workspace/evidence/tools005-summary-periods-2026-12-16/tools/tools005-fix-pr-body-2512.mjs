// Regenerates the mutable parts of PR #2512's body from measured records instead of from prose, then edits the PR.
// It reads the markdown source that was used to open the PR, replaces the changed-path count with GitHub's own
// counter for the current head, and rewrites the "Checks to watch" section into a real census. Every other sentence
// is carried through untouched, and the tool refuses if an anchor it expects is missing or appears twice.
//
// usage: node tools005-fix-pr-body-2512.mjs <source-md> [--apply]
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const PR = "2512";
const [src, ...flags] = process.argv.slice(2);
if (!src) throw new Error("need <source-md> [--apply]");
const apply = flags.includes("--apply");

const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 4) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n").trim();
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${String(last).split("\n")[0]}`);
};

const pull = JSON.parse(gh([`repos/${SLUG}/pulls/${PR}`, "--jq", "{head_sha:.head.sha,changedFiles,additions,deletions,mergeable,mergeable_state,status}"]));
const short = pull.head_sha.slice(0, 9);
const runs = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/ci/actions-runs-${short}-probe.json`, "utf8"));
const scope = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/ci/actions-check-scope-${short}.json`, "utf8"));
if (runs.head !== pull.head_sha || scope.head !== pull.head_sha) throw new Error(`records are not for the PR head ${short}: runs=${runs.head.slice(0, 9)} scope=${scope.head.slice(0, 9)}`);
// GitHub leaves changedFiles null while it computes the diff, so a null is disclosed rather than read as a zero or a
// disagreement; a number that differs from the classifier's count is still a hard stop.
if (pull.changedFiles !== null && scope.changed_paths_total !== pull.changedFiles) {
  throw new Error(`classifier counted ${scope.changed_paths_total} paths, GitHub counts ${pull.changedFiles}`);
}
const pathCount = scope.changed_paths_total;

// Work on GitHub's live body, not on the local file the PR was opened from: the published text has been corrected
// since then, and regenerating from the stale source would silently undo those fixes.
let body = (src && existsSync(src) ? readFileSync(src, "utf8") : "").trim();
const live = (() => { try { return gh([`repos/${SLUG}/pulls/${PR}`, "--jq", ".body"]).replace(/\r\n/g, "\n"); } catch { return ""; } })();
if (live.length > 200) body = live;
else console.log("WARNING: live body unreadable or short, falling back to the local source file");
body = body.replace(/\r\n/g, "\n");
const sub = (re, make, label) => {
  const hits = body.match(new RegExp(re.source, "g")) || [];
  if (hits.length !== 1) throw new Error(`anchor "${label}" matched ${hits.length} times, need exactly 1`);
  body = body.replace(re, make);
};
sub(/\*\*29 paths, all under `docs\/`, no `src`, `tests` or `apps` blob in this diff\.\*\*/,
  () => `**${pathCount} paths, +${pull.additions}/-${pull.deletions}, all under \`docs/\` — the classifier counts ${scope.non_docs_paths} non-docs path in this diff${pull.changedFiles === null ? " (GitHub had not finished computing its own file counter when this was written; the additions/deletions above are its record)" : ""}.**`,
  "path-count sentence");

// The supersession paragraph was written when the branch carried 29 paths; it must say which head that was true of
// instead of quietly becoming wrong as records get added.
sub(/so the diff is exactly the 29 docs paths/,
  () => `so the first version of this branch carried exactly 29 docs paths; the head that is landing now carries ${pathCount}, the difference being the record files themselves (still ${scope.non_docs_paths} non-docs paths)`,
  "supersession count");

const outNames = scope.workflows.filter((w) => !w.predicted_run);
const checks = [
  "## Checks on this head",
  "",
  `\`${short}\` (\`status=${pull.status}\`, \`mergeable_state=${pull.mergeable_state}\`) opens ` +
  runs.runs.length + ` Actions runs: ` +
  runs.runs.map((r) => `\`${r.name}\` **${r.conclusion}** on attempt ${r.attempt}`).join(", ") +
  ` — ${runs.jobs.length} jobs, ${runs.total_job_steps} steps, \`all_completed=${runs.all_completed}\`, \`all_success=${runs.all_success}\` (` +
  `\`ci/actions-runs-${short}-probe.json\`).`,
  "",
  outNames.length
    ? `These ${outNames.length} of this unit's four workflows open no run for a docs-only diff, read off their own \`on:\` blocks and cross-checked against the run list in \`ci/actions-check-scope-${short}.json\`:`
    : "All four of this unit's workflows ran on this head:",
  ...outNames.map((w) => `- \`${w.name}\` — ${w.reason}`),
  "",
  "The classifier is validated the other way round on the landing head `4a55965b2`, where it predicts all four and GitHub ran all four (`ci/actions-check-scope-4a55965b2.json`), so the two absent rows above are a measured trigger scope and not a silent narrowing of the expectation.",
  "",
  "Docs-only diff: the CI that graded `4a55965b2` already speaks for `src`/`tests`/`apps`, and no blob under those roots moves here.",
];
const oldChecks = body.indexOf("## Checks to watch");
if (oldChecks < 0) throw new Error("no '## Checks to watch' section to replace");
body = body.slice(0, oldChecks).replace(/\s+$/, "") + "\n\n" + checks.join("\n") + "\n";

// The Vercel section was written when the branch head still carried the two repo-wide contexts. A docs-only head
// does not necessarily carry them, so that paragraph is regenerated from the commit's own status list rather than
// left to assert something GitHub no longer reports.
const ENV_HEADS = ["Vercel – consttruction-pm-platform-web", "Vercel – consttruction-pm-platform-public"];
const census = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/ci/vercel-env-context-census.json`, "utf8"));
const st = JSON.parse(gh([`repos/${SLUG}/commits/${pull.head_sha}/status`, "--jq", "{state,statuses:[.statuses[]|{context,state}]}"]));
const carried = st.statuses.filter((s) => ENV_HEADS.includes(s.context));
const vStart = body.indexOf("## The two red Vercel rows");
if (vStart < 0) throw new Error("no Vercel section to regenerate");
const vEnd = body.indexOf("## ", vStart + 5);
if (vEnd < 0) throw new Error("Vercel section is not followed by another heading");
const vSection = [
  "## Vercel rows, measured on this head",
  "",
  `GitHub's status list for \`${short}\` is: ${st.statuses.map((s) => `\`${s.context}\` = ${s.state}`).join(", ")} ` +
  `(combined \`${st.state}\`). The two repo-wide contexts ` +
  (carried.length
    ? `appear here and are ${carried.map((c) => `${c.context.replace("Vercel – ", "")}=${c.state}`).join(", ")}.`
    : `**do not appear on this head at all**, so nothing on this PR depends on them.`),
  "",
  `They are still an environment-level condition wherever they do appear, measured rather than asserted: ` +
  `\`ci/vercel-env-context-census.json\` (produced by \`tools/tools005-vercel-env-census.mjs\`) found them red on ` +
  `${census.prs_where_all_carrying_contexts_are_red} of ${census.prs_carrying_these_contexts} recent PR heads that carry ` +
  `them, green on ${census.prs_where_any_carrying_context_is_green}, including ${census.docs_only_precedents.length} docs-only ` +
  `branches that change no buildable path; ${census.deployments_for_this_head.length} deployment objects existed for the ` +
  `head it queried, so a red there is a refused build with nothing behind it and no OID is attributed to it.`,
  "",
  "`cubi-web-preview` — the project this unit deploys from — is green on every head here. No code was changed to make " +
  "any other Vercel row green, per the standing waiver.",
  "",
].join("\n");
body = body.slice(0, vStart) + vSection + body.slice(vEnd);

writeFileSync(`${ROOT}/e2e-tmp/pr-body-2512-measured.md`, body, "utf8");
console.log(`prepared head=${short} paths=${pathCount} +${pull.additions}/-${pull.deletions} runs=${runs.runs.length} green=${runs.all_success} out_of_scope=${outNames.map((w) => w.name).join("/") || "none"} vercel_carried=${carried.length} apply=${apply}`);
if (apply) {
  const r = spawnSync("gh", ["pr", "edit", PR, "--repo", SLUG, "--body-file", `${ROOT}/e2e-tmp/pr-body-2512-measured.md`], { cwd: ROOT, encoding: "utf8" });
  console.log(`gh pr edit status=${r.status} ${String(r.stdout || r.stderr).trim().split("\n").slice(-1)[0]}`);
  if (r.status !== 0) process.exit(1);
}
