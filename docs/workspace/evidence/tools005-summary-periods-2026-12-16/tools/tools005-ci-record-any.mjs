// Machine record for the Actions runs a given head opened, tolerant of workflow *name* scoping.
//
// tools005-ci-record.mjs refuses when one of the four names this unit's own head carries is absent. That is right for
// this branch's head and wrong for a foreign head: workflows are triggered per path and per event, so main's tip can
// legitimately open three runs where a PR head opens four. Silently deleting the names from REQUIRED would make the
// instrument agree with anything, so this variant keeps the census and *reports* the gap as a field instead of
// throwing. The refusal that remains is the one that matters: a head with no run objects at all is an ingestion miss,
// not a green light.
//
// usage: node tools005-ci-record-any.mjs <full-sha> <out-relative-path> [branch]
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const SLUG = "consttruction-pm/consttruction-pm-platform";
const UNIT_GATE_NAMES = ["ConstructionPM CI", "Client Typecheck", "ConstructionPM Web CI", "PostgreSQL Integration"];
const [sha, out, branch] = process.argv.slice(2);
if (!sha || !out) throw new Error("need <full-sha> <out-path> [branch]");

// Retries the API call: on this host `gh` intermittently dies on a TLS handshake reset, and an instrument that
// treats a transport flap as a census failure makes a watcher refuse a head whose checks are actually green
// (observed on b03a3d007: 8 polls lost this way, then one direct run returned all_success=true). The retry is
// bounded and its exhaustion still throws, so a genuine outage is still a refusal rather than a silence.
const sab = new Int32Array(new SharedArrayBuffer(4));
const api = (path, q, tries = 5) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    try {
      return JSON.parse(execFileSync("gh", ["api", `${path}?${q}`, "--jq", "."], { encoding: "utf8", maxBuffer: 32 * 1024 * 1024 }));
    } catch (e) {
      last = String((e && e.stderr) || e);
      if (i < tries - 1) Atomics.wait(sab, 0, 0, 6000);
    }
  }
  throw new Error(`gh api ${path} failed after ${tries} tries: ${last.split("\n")[0]}`);
};
const shape = (r) => ({
  run_id: r.id,
  name: r.name,
  status: r.status,
  conclusion: r.conclusion,
  attempt: r.run_attempt,
  started: r.run_started_at,
  updated: r.updated_at,
  event: r.event,
  path: r.path,
  head_sha: r.head_sha,
  url: r.html_url,
  jobs_url: r.jobs_url,
});

let runs = [];
const queries = [];
if (branch) {
  // Known trap on this repository: ?head_sha= reads empty for main while ?branch= works, so the branch list is
  // filtered by head_sha client-side rather than trusted wholesale.
  const byBranch = api(`repos/${SLUG}/actions/runs`, `branch=${branch}&per_page=50`);
  queries.push(`branch=${branch}&per_page=50 filtered to head_sha`);
  runs = (byBranch.workflow_runs || []).filter((r) => r.head_sha === sha).map(shape);
}
if (!runs.length) {
  const bySha = api(`repos/${SLUG}/actions/runs`, `head_sha=${sha}&per_page=50`);
  queries.push(`head_sha=${sha}&per_page=50`);
  runs = (bySha.workflow_runs || []).map(shape);
}
if (!runs.length) throw new Error(`no run objects for ${sha.slice(0, 9)} via ${queries.join(" | ")} — ingestion miss, not a colour`);

const names = runs.map((r) => r.name);
const absent = UNIT_GATE_NAMES.filter((n) => !names.includes(n));
const record = {
  measured_utc: new Date().toISOString(),
  instrument: "tools/tools005-ci-record-any.mjs over gh api actions/runs",
  queries,
  head: sha,
  run_count: runs.length,
  all_completed: runs.every((r) => r.status === "completed"),
  all_success: runs.every((r) => r.conclusion === "success"),
  workflow_names_seen: names,
  // Disclosed rather than dropped: the four names this unit's row cites are what *this branch's* head opens. A
  // foreign head that opens three runs has a narrower trigger scope, which is a fact about the workflow files, not
  // evidence about this unit.
  unit_gate_names_absent_on_this_head: absent,
  absent_note: absent.length
    ? `workflows not triggered for ${sha.slice(0, 9)}: ${absent.join(", ")} (name scoping measured from the run list; no assumption made about why)`
    : "all four names this unit cites are present",
  runs,
};

const steps = [];
for (const r of runs) {
  const jobsPath = r.jobs_url.replace(/^https:\/\/[^/]+\//, "");
  const jobs = api(jobsPath, "per_page=100").jobs || [];
  for (const j of jobs) {
    steps.push({ run_id: r.run_id, run: r.name, job: j.name, job_status: j.status, conclusion: j.conclusion, steps: (j.steps || []).length });
  }
}
record.jobs = steps;
record.all_jobs_have_steps = steps.every((s) => s.steps > 0);
record.total_job_steps = steps.reduce((a, s) => a + s.steps, 0);

writeFileSync(out, JSON.stringify(record, null, 2) + "\n");
console.log(
  `head=${sha.slice(0, 9)} runs=${runs.length} all_completed=${record.all_completed} all_success=${record.all_success} names=${names.join("/")} absent=${absent.length ? absent.join("/") : "none"} jobs=${steps.length} all_jobs_have_steps=${record.all_jobs_have_steps} total_steps=${record.total_job_steps} -> ${out}`,
);
