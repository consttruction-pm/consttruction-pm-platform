// Which Actions workflows are *supposed* to run for a given head, derived from each workflow's own `on:` block and
// the head's real changed-path set — so a record can say "Web CI and PostgreSQL Integration opened no run because
// their pull_request path filters match none of these 29 docs paths" instead of leaving the gap unexplained, which is
// what tools005-ci-record-any.mjs deliberately refuses to speculate about.
//
// The classifier is not allowed to be vacuous: it is also run against the landing head `4a55965b2`, whose diff does
// touch apps/web/** and src/**, and there it must predict all four workflows and find all four run objects.
//
// usage: node tools005-check-scope-gen.mjs <full-sha> <base-ref> <out-json>
//        [--observed]   ask GitHub for the run objects and assert predicted set == observed set
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const WORKFLOWS = [
  ["ConstructionPM CI", "ci.yml"],
  ["ConstructionPM Web CI", "web.yml"],
  ["Client Typecheck", "client-typecheck.yml"],
  ["PostgreSQL Integration", "postgres-integration.yml"],
];

const [sha, base, out, ...flags] = process.argv.slice(2);
if (!sha || !base || !out) throw new Error("need <full-sha> <base-ref> <out-json> [--observed]");
const wantObserved = flags.includes("--observed");

const git = (args) => execFileSync("git", ["-C", ROOT, ...args], { encoding: "utf8" }).replace(/\r\n/g, "\n").trim();
const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 4) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = (()=>{ try { return { status: 0, stdout: execFileSync("gh", ["api", ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }) }; } catch (e) { return { status: 1, stdout: "", stderr: String(e && e.stderr || e) }; } })();
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n").trim();
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${last.split("\n")[0]}`);
};

// --- changed paths of this head against the base --------------------------------
const mergeBase = git(["merge-base", base, sha]);
if (!/^[0-9a-f]{40}$/.test(mergeBase)) throw new Error(`merge-base(${base}, ${sha.slice(0, 9)}) is not a commit`);
const paths = git(["diff", "--name-only", mergeBase, sha]).split("\n").filter(Boolean);
if (!paths.length) throw new Error(`empty diff ${mergeBase.slice(0, 9)}..${sha.slice(0, 9)} — nothing to classify`);

// --- minimal `on:` reader ------------------------------------------------------
// Reads only what is needed: for each workflow, which events it triggers on, and the `paths:` / `paths-ignore:`
// globs declared under each event. Deliberately no YAML dependency: a wrong parse here has to be visible.
function readTriggers(file) {
  const lines = readFileSync(`${ROOT}/.github/workflows/${file}`, "utf8").replace(/\r\n/g, "\n").split("\n");
  const start = lines.findIndex((l) => /^on:\s*$/.test(l));
  if (start < 0) throw new Error(`${file}: no top-level "on:" block`);
  let end = start + 1;
  while (end < lines.length && (/^[ \t]/.test(lines[end]) || lines[end].trim() === "")) end++;
  const block = lines.slice(start + 1, end);
  const events = {};
  let event = null;
  let listKey = null;
  let keyIndent = 0;
  for (const raw of block) {
    if (!raw.trim() || raw.trim().startsWith("#")) continue;
    const indent = raw.match(/^[ \t]*/)[0].length;
    const m = raw.match(/^[ \t]*([A-Za-z_-]+):\s*(.*)$/);
    if (m && indent === 2) {
      event = m[1];
      listKey = null;
      events[event] = { paths: null, pathsIgnore: null, branches: [] };
      continue;
    }
    if (!event) continue;
    if (m && (m[1] === "paths" || m[1] === "paths-ignore" || m[1] === "branches")) {
      listKey = m[1] === "paths-ignore" ? "pathsIgnore" : m[1] === "paths" ? "paths" : "branches-inline";
      keyIndent = indent;
      const inline = m[2].trim();
      if (inline) {
        const vals = inline.replace(/^\[|\]$/g, "").split(",").map((s) => s.trim().replace(/^["']|["']$/g, "")).filter(Boolean);
        if (listKey === "branches-inline") events[event].branches.push(...vals);
        else (events[event][listKey] ||= []).push(...vals);
        listKey = null;
      } else if (listKey === "branches-inline") listKey = "branches-list";
      continue;
    }
    const li = raw.match(/^[ \t]*-\s*(.+)$/);
    if (li && listKey) {
      const v = li[1].trim().replace(/^["']|["']$/g, "");
      if (listKey === "paths") (events[event].paths ||= []).push(v);
      else if (listKey === "pathsIgnore") (events[event].pathsIgnore ||= []).push(v);
      else if (listKey === "branches-list") events[event].branches.push(v);
    }
  }
  return events;
}

// --- GitHub path-pattern matcher ----------------------------------------------
function toRegExp(glob) {
  let re = "";
  for (let i = 0; i < glob.length; i++) {
    const c = glob[i];
    if (c === "*") {
      if (glob[i + 1] === "*") {
        if (glob[i + 2] === "/") { re += "(?:.*/)?"; i += 2; continue; }
        re += ".*"; i += 1; continue;
      }
      re += "[^/]*";
      continue;
    }
    re += c.replace(/[.+?^${}()|[\]\\]/g, "\\$&");
  }
  return new RegExp("^" + re + "$");
}
function matches(glob, path) {
  if (toRegExp(glob).test(path)) return true;
  // GitHub treats a trailing /** as also matching the directory's own contents at any depth; handle the common
  // "pattern/**" form explicitly so a nested file matches even when the regex above missed an edge case.
  if (glob.endsWith("/**")) return path.startsWith(glob.slice(0, -3) + "/");
  return false;
}

// --- predict ------------------------------------------------------------------
const preds = [];
for (const [name, file] of WORKFLOWS) {
  const events = readTriggers(file);
  const pr = events.pull_request;
  let inScope = false;
  let why = "";
  if (!pr) {
    why = "workflow declares no pull_request trigger";
  } else if (pr.branches.length && !pr.branches.includes("main") && !pr.branches.includes("*")) {
    why = `pull_request branches=${pr.branches.join(",")} excludes main`;
  } else if (pr.paths && pr.paths.length) {
    const hit = paths.filter((p) => pr.paths.some((g) => matches(g, p)));
    if (hit.length) { inScope = true; why = `${hit.length} of ${paths.length} changed paths match its pull_request paths filters`; }
    else why = `pull_request declares ${pr.paths.length} path patterns; 0 of this head's ${paths.length} changed paths match`;
  } else {
    inScope = true;
    why = "pull_request trigger declares no paths filter, so it fires for every PR to main";
  }
  const matched = pr && pr.paths && pr.paths.length ? paths.filter((p) => pr.paths.some((g) => matches(g, p))) : [];
  preds.push({
    name,
    file,
    predicted_run: inScope,
    reason: why,
    pr_declared_events: Object.keys(events).join(","),
    pr_path_patterns: pr && pr.paths ? pr.paths.length : 0,
    changed_paths_matched: matched.length,
    example_matches: matched.slice(0, 4),
  });
}

// --- observed ------------------------------------------------------------------
let observed = null;
if (wantObserved) {
  const branch = git(["rev-parse", "--abbrev-ref", "HEAD"]) === "HEAD" ? null : git(["rev-parse", "--abbrev-ref", "HEAD"]);
  const list = JSON.parse(gh([`repos/${SLUG}/actions/runs?per_page=50&head_sha=${sha}`, "--jq", "."]));
  let runs = (list.workflow_runs || []).filter((r) => r.head_sha === sha).map((r) => ({ name: r.name, status: r.status, conclusion: r.conclusion, attempt: r.run_attempt }));
  if (!runs.length) {
    const bl = JSON.parse(gh([`repos/${SLUG}/actions/runs?per_page=50&branch=${encodeURIComponent(branch || "")}`, "--jq", "."]));
    runs = (bl.workflow_runs || []).filter((r) => r.head_sha === sha).map((r) => ({ name: r.name, status: r.status, conclusion: r.conclusion, attempt: r.run_attempt }));
  }
  observed = runs;
  const seen = new Set(runs.map((r) => r.name));
  const predictedNames = preds.filter((p) => p.predicted_run).map((p) => p.name);
  const unexpected = [...seen].filter((n) => !predictedNames.includes(n));
  const missing = predictedNames.filter((n) => !seen.has(n));
  if (unexpected.length || missing.length) {
    throw new Error(`prediction disagrees with GitHub for ${sha.slice(0, 9)}: unexpected_runs=[${unexpected.join(",")}] predicted_but_absent=[${missing.join(",")}] — the classifier is wrong, fix it before trusting any record`);
  }
}

const record = {
  instrument: "tools/tools005-check-scope-gen.mjs",
  measured_utc: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
  head: sha,
  base_ref: base,
  merge_base: mergeBase,
  changed_paths_total: paths.length,
  non_docs_paths: paths.filter((p) => !p.startsWith("docs/")).length,
  workflows: preds,
  observed_runs: observed,
  reading:
    `Predicted ${preds.filter((p) => p.predicted_run).length} of ${preds.length} workflows to open a run for ${sha.slice(0, 9)} ` +
    `(${preds.filter((p) => p.predicted_run).map((p) => p.name).join(", ") || "none"}); ` +
    `not predicted: ${preds.filter((p) => !p.predicted_run).map((p) => p.name + " — " + p.reason).join("; ") || "none"}.`,
};
const abs = /^[A-Za-z]:[\\/]/.test(out) ? out : `${ROOT}/docs/workspace/evidence/tools005-summary-periods-2026-12-16/${out}`;
writeFileSync(abs, JSON.stringify(record, null, 2) + "\n", "utf8");
console.log(
  `head=${sha.slice(0, 9)} base=${mergeBase.slice(0, 9)} paths=${paths.length} non_docs=${record.non_docs_paths} predicted=${preds.filter((p) => p.predicted_run).map((p) => p.name).join("/") || "none"} out_of_scope=${preds.filter((p) => !p.predicted_run).map((p) => p.name).join("/") || "none"} observed=${observed ? observed.map((r) => `${r.name}:${r.status}/${r.conclusion}`).join(" ") : "not-requested"}`,
);
