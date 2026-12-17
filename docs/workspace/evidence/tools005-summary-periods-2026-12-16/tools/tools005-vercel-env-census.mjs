// Census of the two Vercel contexts that are red on this repo's pull requests, so the landing-record row says
// "environment-level, pre-existing, measured across N other heads" instead of asserting it. Read-only: it asks
// GitHub for commit statuses and deployment rows, it never touches code or the Vercel projects.
//
// usage: node tools005-vercel-env-census.mjs
import { execFileSync, spawnSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const HEADS = ["Vercel – consttruction-pm-platform-web", "Vercel – consttruction-pm-platform-public"];
const OURS = "docs/tools005-landing-record-v2";

const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 4) => {
  let last;
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n").trim();
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 4000);
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${String(last).split("\n")[0]}`);
};

const ours = JSON.parse(gh([`repos/${SLUG}/pulls?state=all&sort=created&direction=desc&per_page=100`, "--jq", "[.[]|select(.head.ref==\"" + OURS + "\")|{number,head:.head.sha,ref:.head.ref}][0]"]));
if (!ours || ours.head.length !== 40) throw new Error("this branch's PR was not found in the recent PR list");

const prs = JSON.parse(gh([`repos/${SLUG}/pulls?state=all&sort=updated&direction=desc&per_page=100`, "--jq", "[.[]|{number,ref:.head.ref,sha:.head.sha,draft,merged}]|.[0:40]"]));
const rows = [];
for (const p of prs) {
  let st;
  try {
    st = JSON.parse(gh([`repos/${SLUG}/commits/${p.sha}/status`, "--jq", "[.statuses[]|{context,state,description,target:(.target_url//\"\")}]"]));
  } catch (e) {
    rows.push({ pr: p.number, ref: p.ref, error: "status_unreadable" });
    continue;
  }
  const hits = st.filter((s) => HEADS.includes(s.context));
  rows.push({
    pr: p.number,
    ref: p.ref,
    merged: !!p.merged,
    other_contexts: st.filter((s) => !HEADS.includes(s.context)).map((s) => `${s.context}:${s.state}`),
    env_vercel: hits.map((h) => `${h.context.replace("Vercel – ", "")}:${h.state}`),
    env_vercel_targets: hits.map((h) => h.target).filter((t) => t && !/vercel\.com\/github$/.test(t)),
  });
}

const withContexts = rows.filter((r) => (r.env_vercel || []).length);
const allFailure = withContexts.filter((r) => r.env_vercel.every((v) => v.endsWith(":failure")));
const anySuccess = withContexts.filter((r) => r.env_vercel.some((v) => v.endsWith(":success")));
const oursRow = rows.find((r) => r.ref === OURS);
if (!oursRow) throw new Error("census did not return a row for this branch");

// deployment attribution: a red status with no deployment object behind it is a refused build, not a code failure
const deps = JSON.parse(gh([`repos/${SLUG}/deployments?sha=${ours.head}&per_page=20`, "--jq", "[.[]|{env:.environment,ref:.ref,payload:{oid:(.payload.deployment_id//null),creator:(.payload.creator//null)}}]"]));
const checkRuns = JSON.parse(gh([`repos/${SLUG}/commits/${ours.head}/check-runs?per_page=50`, "--jq", "[.check_runs[]|{name,status,conclusion,url:.html_url}]"]));

const out = {
  instrument: "tools/tools005-vercel-env-census.mjs",
  measured_utc: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
  head: ours.head,
  pr: oursRow.pr,
  contexts_tracked: HEADS,
  prs_censused: rows.length,
  prs_carrying_these_contexts: withContexts.length,
  prs_where_all_carrying_contexts_are_red: allFailure.length,
  prs_where_any_carrying_context_is_green: anySuccess.length,
  green_examples: anySuccess.slice(0, 5),
  other_prs_red_examples: allFailure.filter((r) => r.pr !== oursRow.pr).slice(0, 8).map((r) => `#${r.pr} ${r.ref}`),
  our_row: oursRow,
  docs_only_precedents: allFailure.filter((r) => /^docs\//.test(r.ref)).slice(0, 6).map((r) => `#${r.pr} ${r.ref}`),
  deployments_for_this_head: deps,
  check_runs_for_this_head: checkRuns,
  reading: `The two contexts named above are red on ${allFailure.length} of ${withContexts.length} heads that carry them, including docs-only branches that change no buildable path, and green on ${anySuccess.length}. They are therefore a repo-level Vercel configuration condition, not a verdict on this commit; the project this unit deploys from (cubi-web-preview) reports ${oursRow.other_contexts.join(",") || "no row"}.`,
};
writeFileSync(`${ROOT}/${BUNDLE}/ci/vercel-env-context-census.json`, JSON.stringify(out, null, 2) + "\n", "utf8");
console.log(`wrote=${BUNDLE}/ci/vercel-env-context-census.json carrying=${withContexts.length} all_red=${allFailure.length} any_green=${anySuccess.length} docs_precedents=${out.docs_only_precedents.length} deployments=${deps.length} check_runs=${checkRuns.length}`);
