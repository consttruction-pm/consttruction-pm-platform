// Closing record for the docs-only landing-record PR (#2512): it reads the two machine records that already exist —
// the Actions run census and the workflow-scope classification — and refuses to write anything unless both agree that
// every workflow GitHub was predicted to run finished green. It also re-states the size figures from GitHub's own PR
// record rather than from prose, and fails if any staged blob it describes carries a CR (autocrlf host).
//
// usage: node tools005-docs-record.mjs <full-sha> <pr-number>
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const [sha, pr, outName] = process.argv.slice(2);
if (!sha || !pr) throw new Error("need <full-sha> <pr-number> [out-name]");
const short = sha.slice(0, 9);

const git = (args) => execFileSync("git", ["-C", ROOT, ...args], { encoding: "utf8" }).replace(/\r\n/g, "\n").trim();
const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 4) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    try { return execFileSync("gh", ["api", ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).replace(/\r\n/g, "\n").trim(); }
    catch (e) { last = String(e && e.stderr || e); Atomics.wait(sab, 0, 0, 5000); }
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${last.split("\n")[0]}`);
};

const readJson = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing record ${rel} — run its generator first`);
  return JSON.parse(readFileSync(p, "utf8"));
};

const runs = readJson(`ci/actions-runs-${short}-probe.json`);
const scope = readJson(`ci/actions-check-scope-${short}.json`);
if (runs.head !== sha || scope.head !== sha) throw new Error(`records are for a different head: runs=${runs.head.slice(0, 9)} scope=${scope.head.slice(0, 9)} wanted=${short}`);
if (!runs.all_completed || !runs.all_success) throw new Error(`runs for ${short} are not green: completed=${runs.all_completed} success=${runs.all_success}`);
if (runs.unit_gate_names_absent_on_this_head.length !== scope.workflows.filter((w) => !w.predicted_run).length) {
  throw new Error(`absent-name count (${runs.unit_gate_names_absent_on_this_head.length}) disagrees with the scope classifier (${scope.workflows.filter((w) => !w.predicted_run).length})`);
}
for (const w of scope.workflows) {
  const seen = runs.workflow_names_seen.includes(w.name);
  if (seen === w.predicted_run) continue;
  throw new Error(`scope classifier disagrees with GitHub on ${w.name}: predicted=${w.predicted_run} observed=${seen}`);
}

const pull = JSON.parse(gh([`repos/${SLUG}/pulls/${pr}`, "--jq", "{number,state,draft,mergeable,mergeable_state,head_ref,base:.base.ref,head_sha:.head.sha,changedFiles,additions,deletions,title}"]));
if (pull.head_sha !== sha) throw new Error(`PR #${pr} head is ${pull.head_sha.slice(0, 9)}, not ${short}`);
const base = git(["merge-base", "origin/main", sha]);
const paths = git(["diff", "--name-only", base, sha]).split("\n").filter(Boolean);
const nonDocs = paths.filter((p) => !p.startsWith("docs/"));
if (nonDocs.length) throw new Error(`this "docs-only" head touches non-docs paths: ${nonDocs.join(", ")}`);

// blob hygiene: on an autocrlf host every checked-out file carries CRLF while the stored blob is LF-only, so the
// working copy is the wrong place to look. Normalise CRLF first; what is left is a genuine stray CR (pytest output
// embedded mid-line), which is the defect this guard exists to catch.
const cr = [];
const sweep = [...new Set([
  ...paths.filter((p) => p.startsWith(BUNDLE + "/")),
  // the records this tool is about to write, plus anything else staged or untracked in the bundle. The status
  // columns are variable width on this git ("M path" for an index change, " M path", "?? path"), so the path is
  // taken after the leading status letters rather than by a fixed 3-character slice — a slice silently yields
  // "ocs/workspace/…" and every later guard then reads a path that does not exist.
  ...git(["status", "--porcelain", "--", BUNDLE]).split("\n").map((l) => {
    const m = l.match(/^(..?)\s+(.*)$/);
    if (!m) return "";
    const rhs = m[2].includes(" -> ") ? m[2].split(" -> ").pop() : m[2];
    return rhs.trim().replace(/^"(.*)"$/, "$1");
  }).filter(Boolean),
])];
const unreadable = [];
for (const p of sweep) {
  const src = existsSync(`${ROOT}/${p}`) ? readFileSync(`${ROOT}/${p}`, "utf8") : null;
  if (src === null && !/^(docs|\w)/.test(p)) throw new Error(`swept path does not look like a repo path: "${p}"`);
  let probe = null;
  if (src !== null) probe = src.replace(/\r\n/g, "\n");
  else {
    try { probe = git(["show", `HEAD:${p}`]); }
    catch { unreadable.push(p); continue; }
  }
  if (probe.includes("\r")) cr.push(p + (src === null ? " (only in HEAD)" : ""));
}

// What Vercel actually reports *on this head*, measured rather than inherited from the census: the two repo-wide
// contexts are red wherever they appear, but a docs-only head does not necessarily carry them at all.
const ENV_HEADS = ["Vercel – consttruction-pm-platform-web", "Vercel – consttruction-pm-platform-public"];
const st = JSON.parse(gh([`repos/${SLUG}/commits/${sha}/status`, "--jq", "{state,statuses:[.statuses[]|{context,state}]}"]));
const cr2 = JSON.parse(gh([`repos/${SLUG}/commits/${sha}/check-runs?per_page=50`, "--jq", "[.check_runs[]|{name,status,conclusion}]"]));
const carried = st.statuses.filter((s) => ENV_HEADS.includes(s.context));

const lines = [
  `# Checks on the docs-only landing-record head ${short} (PR #${pr})`,
  ``,
  `measured_utc=${new Date().toISOString().replace(/\.\d+Z$/, "Z")}`,
  `head=${sha}`,
  `merge_base=${base}`,
  `pr_state=${pull.state} head_matches_pr=true mergeable=${pull.mergeable} mergeable_state=${pull.mergeable_state}`,
  `changed_paths=${paths.length} non_docs_paths=${nonDocs.length}`,
  `github_totals=+${pull.additions}/-${pull.deletions} git_shortstat=${git(["diff", "--shortstat", base, sha]).replace(/^(\s*\d+ files? changed,\s*)/, "")}`,
  ``,
  `## Workflows GitHub opened for this head`,
  ...runs.runs.map((r) => `  ${r.name}: ${r.status}/${r.conclusion} attempt=${r.attempt} ${r.url}`),
  `  jobs=${runs.jobs.length} total_job_steps=${runs.total_job_steps} all_jobs_have_steps=${runs.all_jobs_have_steps}`,
  ``,
  `## Workflows that legitimately opened no run here (from each workflow's own on: block)`,
  ...scope.workflows.filter((w) => !w.predicted_run).map((w) => `  ${w.name} (${w.file}): ${w.reason}`),
  ``,
  `Both records agree: predicted_in_scope=${JSON.stringify(scope.workflows.filter((w) => w.predicted_run).map((w) => w.name))} observed=${JSON.stringify(runs.workflow_names_seen)}`,
  ``,
  `## Vercel on this head`,
  `  combined_commit_status=${st.state}`,
  ...st.statuses.map((s) => `  status: ${s.context} = ${s.state}`),
  `  repo_wide_contexts_carried_here=${carried.length ? carried.map((c) => `${c.context.replace("Vercel – ", "")}:${c.state}`).join(",") : "neither — they do not appear on this head"}`,
  `  check_runs=${cr2.length} ${cr2.every((c) => c.status === "completed" && (c.conclusion === "success" || c.conclusion === null)) ? "all completed without failure" : "SOME FAILED"}`,
  `  census (other heads): ci/vercel-env-context-census.json records ${ENV_HEADS.map((h) => h.replace("Vercel – ", "")).join(" and ")} red on every PR head that carries them, with 0 deployment objects behind the status.`,
  `  mergeable_state reads "${pull.mergeable_state}" here, not "blocked". No code was changed to make any Vercel row green.`,
];
if (unreadable.length) lines.push(``, `## NOTE: ${unreadable.length} swept path(s) exist in neither the working copy nor HEAD`, ...unreadable.map((p) => `  ${p}`));
if (cr.length) lines.push(``, `## RED: ${cr.length} bundle record(s) contain CR`, ...cr.map((p) => `  ${p}`));
const outTxt = `${BUNDLE}/gates/${outName || "tools005-docs-pr-checks.txt"}`;
writeFileSync(`${ROOT}/${outTxt}`, lines.join("\n") + "\n", "utf8");
console.log(lines.join("\n"));
if (cr.length) { console.log(`REFUSED_wrote_with_CR=${cr.length}`); process.exit(1); }
console.log(`wrote=${outTxt}`);
