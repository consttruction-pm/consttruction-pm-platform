// Writes the machine record for the workflow runs a head opened, with the fields the API actually returns.
//
// The first version of this record took `r.run_id`, which is not a key in the actions/runs payload (the
// field is `id`), so the ids survived only inside the html_url string. This version reads `id`, keeps the
// url, and refuses to write a record whose run list is shorter than the four workflows this PR is gated on.
//
// usage: node tools005-ci-record.mjs <full-sha> <out-relative-path>
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const SLUG = "consttruction-pm/consttruction-pm-platform";
const [sha, out] = process.argv.slice(2);
if (!sha || !out) throw new Error("need <full-sha> <out-path>");

const raw = execFileSync(
  "gh",
  ["api", `repos/${SLUG}/actions/runs?head_sha=${sha}&per_page=20`, "--jq", "."],
  { encoding: "utf8", maxBuffer: 32 * 1024 * 1024 },
);
const payload = JSON.parse(raw);
const runs = (payload.workflow_runs || []).map((r) => ({
  run_id: r.id,
  name: r.name,
  status: r.status,
  conclusion: r.conclusion,
  attempt: r.run_attempt,
  started: r.run_started_at,
  updated: r.updated_at,
  path: r.path,
  url: r.html_url,
  jobs_url: r.jobs_url,
}));

const REQUIRED = ["ConstructionPM CI", "Client Typecheck", "ConstructionPM Web CI", "PostgreSQL Integration"];
const missing = REQUIRED.filter((n) => !runs.some((r) => r.name === n));
if (missing.length) throw new Error(`runs missing for ${missing.join(", ")} on ${sha.slice(0, 9)}`);

const record = {
  measured_utc: new Date().toISOString(),
  instrument: "tools/tools005-ci-record.mjs over gh api actions/runs?head_sha",
  head: sha,
  run_count: runs.length,
  all_completed: runs.every((r) => r.status === "completed"),
  all_success: runs.every((r) => r.conclusion === "success"),
  step_census_source: "jobs API for each run_id below (the zero-step refusal is measured, not remembered)",
  runs,
};

// The refusal this unit's earlier records describe was a per-job symptom, so the record states it per job:
// every job of every run, with the step count the API reports. A green run whose jobs have steps is the
// proof the account-level refusal ended; a green run with zero steps would be a different claim.
const steps = [];
for (const r of runs) {
  const jobs = JSON.parse(
    execFileSync("gh", ["api", r.jobs_url, "--jq", "."], { encoding: "utf8", maxBuffer: 32 * 1024 * 1024 })
  );
  for (const j of jobs.jobs || []) {
    steps.push({ run_id: r.run_id, run: r.name, job: j.name, job_status: j.status, conclusion: j.conclusion, steps: (j.steps || []).length });
  }
}
record.jobs = steps;
record.all_jobs_have_steps = steps.every((s) => s.steps > 0);
record.total_job_steps = steps.reduce((a, s) => a + s.steps, 0);

writeFileSync(out, JSON.stringify(record, null, 2) + "\n");
console.log(
  `head=${sha.slice(0, 9)} runs=${runs.length} all_completed=${record.all_completed} all_success=${record.all_success} jobs=${steps.length} all_jobs_have_steps=${record.all_jobs_have_steps} total_steps=${record.total_job_steps} -> ${out}`,
);
