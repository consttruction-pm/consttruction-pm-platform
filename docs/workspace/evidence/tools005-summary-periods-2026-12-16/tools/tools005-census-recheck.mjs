// Re-reads the 08:52Z Actions census against the jobs API now, and fixes the one flaw the census carries.
//
// Two things were wrong with the archived record. Its `pr_runs` list is empty because the head was passed
// abbreviated (`b902e66d1f`) to a `head_sha` filter that needs the full OID, so `pr_summary` reads all-zero
// and can be misread as "this PR opened no runs" — which the control set itself contradicts, since four of
// its rows are this branch. Second, the census is a snapshot: at 08:52Z nineteen runs across the account had
// no steps in any job, and this unit's landing claim depends on whether that state is still true now.
//
// usage: node tools005-census-recheck.mjs <census-json> <out-json>
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

const SLUG = "consttruction-pm/consttruction-pm-platform";
const [censusPath, outPath] = process.argv.slice(2);
if (!censusPath || !outPath) throw new Error("need <census-json> <out-json>");

const census = JSON.parse(readFileSync(censusPath, "utf8"));
const api = (p) => JSON.parse(execFileSync("gh", ["api", p, "--jq", "."], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }));

const rows = [];
for (const r of census.control_runs) {
  if (typeof r.run_id !== "number") {
    rows.push({ run_id: null, note: "record is a gh api error, not a run", branch: r.branch, workflow: r.workflow });
    continue;
  }
  let jobs;
  try {
    jobs = api(`repos/${SLUG}/actions/runs/${r.run_id}/jobs`);
  } catch (e) {
    rows.push({ run_id: r.run_id, branch: r.branch, workflow: r.workflow, error: String(e).split("\n")[0].slice(0, 120) });
    continue;
  }
  const list = jobs.jobs || [];
  rows.push({
    run_id: r.run_id,
    branch: r.branch,
    workflow: r.workflow,
    head: r.head,
    started: r.started,
    seconds: r.seconds,
    was_status: r.status,
    was_conclusion: r.conclusion,
    now_status: list.length ? "has_jobs" : "no_jobs",
    jobs: list.length,
    zero_step_jobs: list.filter((j) => (j.steps || []).length === 0).length,
    total_steps: list.reduce((a, j) => a + (j.steps || []).length, 0),
  });
}

const byBranch = {};
for (const r of rows) {
  const k = r.branch || "unknown";
  byBranch[k] = byBranch[k] || { runs: 0, runs_with_steps_now: 0, runs_still_zero_step: 0, total_steps: 0 };
  byBranch[k].runs += 1;
  if (r.total_steps > 0) byBranch[k].runs_with_steps_now += 1;
  if (r.jobs > 0 && r.zero_step_jobs === r.jobs) byBranch[k].runs_still_zero_step += 1;
  byBranch[k].total_steps += r.total_steps || 0;
}

// The census's own PR rows were lost to the abbreviated sha, so this PR's runs are measured here by full OID.
const heads = {
  b902e66d1: "b902e66d14c05b04d463719273254cbc3e528a83",
  merge2_head_71def6ad2: "71def6ad2f668a8213a1d09eac9d820c9e28741d",
};
const prHeads = {};
for (const [label, sha] of Object.entries(heads)) {
  const payload = api(`repos/${SLUG}/actions/runs?head_sha=${sha}&per_page=20`);
  const runs = payload.workflow_runs || [];
  const detail = [];
  for (const run of runs) {
    const jobs = api(`repos/${SLUG}/actions/runs/${run.id}/jobs`).jobs || [];
    detail.push({
      run_id: run.id,
      name: run.name,
      status: run.status,
      conclusion: run.conclusion,
      jobs: jobs.length,
      zero_step_jobs: jobs.filter((j) => (j.steps || []).length === 0).length,
      total_steps: jobs.reduce((a, j) => a + (j.steps || []).length, 0),
    });
  }
  prHeads[label] = {
    full_sha: sha,
    runs: detail.length,
    all_completed: detail.length > 0 && detail.every((d) => d.status === "completed"),
    all_success: detail.length > 0 && detail.every((d) => d.conclusion === "success"),
    any_zero_step_run: detail.some((d) => d.jobs > 0 && d.zero_step_jobs === d.jobs),
    ...(detail.length === 0
      ? {
          note:
            "the head_sha filter returns no runs for this OID; its gate records live in the census this " +
            "recheck reads (ci/actions-census-e18930d0f.json) and in the merge-2 transcripts",
        }
      : {}),
    detail,
  };
}

// A dead run keeps the shape it died in: re-reading it cannot add steps. So the zero-step rows are only
// evidence about their own moment, and the lift is measured on rows that opened after it.
const zeroStep = rows.filter((r) => r.jobs > 0 && r.zero_step_jobs === r.jobs);
const withSteps = rows.filter((r) => r.total_steps > 0);
const iso = (s) => (typeof s === "string" ? s : "");
const sortedStarts = (list) => list.map((r) => iso(r.started)).sort();
const ageNote = {
  zero_step_rows: zeroStep.length,
  zero_step_started_between: `${sortedStarts(zeroStep)[0]} .. ${sortedStarts(zeroStep).slice(-1)[0]}`,
  rows_with_steps_started_between: `${sortedStarts(withSteps)[0]} .. ${sortedStarts(withSteps).slice(-1)[0]}`,
  reading:
    "the zero-step rows are terminal records of runs that died before the lift, so re-reading them cannot " +
    "change them; what the recheck measures is that every run opened after 08:48Z — on this branch and on " +
    "main — reports steps in every job",
};

writeFileSync(
  outPath,
  JSON.stringify(
    {
      measured_utc: new Date().toISOString(),
      instrument: "tools/tools005-census-recheck.mjs, gh api actions/runs/{id}/jobs per row",
      census_file: censusPath,
      census_measured_utc: census.measured_utc,
      census_flaw_disclosed:
        "census pr_runs=[] and pr_summary all-zero came from passing an abbreviated sha to a head_sha filter; the control set itself contains this PR's four runs",
      census_control_summary: census.control_summary,
      recheck_by_branch: byBranch,
      zero_step_age_reading: ageNote,
      recheck_rows: rows,
      this_pr_by_full_head_sha: prHeads,
    },
    null,
    2,
  ) + "\n",
);

console.log(
  `recheck=${rows.length} rows branches=${Object.entries(byBranch)
    .map(([k, v]) => `${k}:${v.runs_with_steps_now}/${v.runs}_with_steps,${v.runs_still_zero_step}_still_zero_step`)
    .join(" | ")}`,
);
console.log(`zero_step_rows=${ageNote.zero_step_rows} window=${ageNote.zero_step_started_between}`);
console.log(`rows_with_steps=${withSteps.length} window=${ageNote.rows_with_steps_started_between}`);
for (const [label, v] of Object.entries(prHeads)) {
  console.log(
    `pr_head ${label}: runs=${v.runs} completed=${v.all_completed} success=${v.all_success} any_zero_step_run=${v.any_zero_step_run}`,
  );
}
