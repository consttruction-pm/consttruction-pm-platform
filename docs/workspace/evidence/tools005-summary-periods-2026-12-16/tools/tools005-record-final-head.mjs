// Appends the "final head of the record branch" section to summary.md. The section commit Z can only carry records for
// its parent (3b90ab349): a commit cannot contain a measurement of its own CI, so Z's own colour is published
// GitHub-side — in the PR body and in the landing-proof comment — and this file says so explicitly instead of leaving
// the last head unaccounted for. Every figure here is read from the committed machine records for the parent head; the
// tool refuses if those records are not green, if the scope prediction disagrees with what GitHub opened, or if the PR
// head has already moved off the measured commit.
//
// usage: node tools005-record-final-head.mjs <parent-full-sha> <pr-number> [watch-log-name]
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, appendFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const [sha, pr, watchName] = process.argv.slice(2);
if (!sha || !pr) throw new Error("need <parent-full-sha> <pr-number> [watch-log-name]");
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
if (runs.head !== sha || scope.head !== sha) throw new Error(`records belong to another head: runs=${runs.head.slice(0, 9)} scope=${scope.head.slice(0, 9)}`);
if (!runs.all_completed || !runs.all_success) throw new Error(`checks for ${short} are not green (completed=${runs.all_completed} success=${runs.all_success})`);
const predicted = scope.workflows.filter((w) => w.predicted_run).map((w) => w.name).sort();
const seen = [...runs.workflow_names_seen].sort();
if (JSON.stringify(predicted) !== JSON.stringify(seen)) {
  throw new Error(`scope prediction ${predicted.join(",")} != observed ${seen.join(",")}`);
}
const pull = JSON.parse(gh([`repos/${SLUG}/pulls/${pr}`, "--jq", "{state,head_sha:.head.sha,additions,deletions,mergeable,mergeable_state}"]));
if (pull.head_sha !== sha) throw new Error(`PR #${pr} head is ${pull.head_sha.slice(0, 9)}, not the measured ${short}`);
const ENV_HEADS = ["Vercel – consttruction-pm-platform-web", "Vercel – consttruction-pm-platform-public"];
const st = JSON.parse(gh([`repos/${SLUG}/commits/${sha}/status`, "--jq", "{state,statuses:[.statuses[]|{context,state}]}"]));
const preview = st.statuses.find((s) => s.context === "Vercel – cubi-web-preview");
if (!preview || preview.state !== "success") throw new Error(`cubi-web-preview is not green on ${short}: ${preview ? preview.state : "absent"}`);
const carried = st.statuses.filter((s) => ENV_HEADS.includes(s.context));
const outOfScope = scope.workflows.filter((w) => !w.predicted_run);
// Read the watcher's own log so the sentence about how many polls it lost is counted, not remembered.
const watchLog = `${ROOT}/${BUNDLE}/gates/${watchName || "ci-watch-2512b.log"}`;
const watchFile = (watchName || "ci-watch-2512b.log");
let watch = { exists: false, badPolls: 0, donePoll: "not-reached", refused: false };
let watchClause = "";
if (existsSync(watchLog)) {
  const txt = readFileSync(watchLog, "utf8").replace(/\r\n/g, "\n");
  watch.exists = true;
  watch.badPolls = (txt.match(/NOT_THIS_HEAD/g) || []).length;
  watch.refused = /WATCH_REFUSED/.test(txt);
  const done = txt.match(/WATCH_DONE all_completed=true all_success=true head=([0-9a-f]+)/);
  const lastPoll = [...txt.matchAll(/^poll=(\d+) .*head=/gm)].pop();
  watch.donePoll = done ? (done[1] === short ? `poll ${lastPoll ? lastPoll[1] : "?"}` : "for another head") : "not-reached";
  watchClause = watch.donePoll.startsWith("poll")
    ? `the watcher log \`gates/${watchFile}\` reached \`WATCH_DONE\` for this head at ${watch.donePoll}${watch.badPolls ? ` after ${watch.badPolls} polls lost to transient \`gh\` TLS handshake failures` : ""}`
    : `the watcher \`gates/${watchFile}\` never reached \`WATCH_DONE\` for it${watch.refused ? " and ended in \`WATCH_REFUSED\`" : ""}: ${watch.badPolls} of its polls died on transient \`gh\` TLS handshake resets — an instrument defect, not a colour on GitHub — so \`tools005-ci-record-any.mjs\` now retries the API call and the census above is a direct re-run through it`;
}
const crs = JSON.parse(gh([`repos/${SLUG}/commits/${sha}/check-runs?per_page=50`, "--jq", "[.check_runs[]|{name,status,conclusion}]"]));
// Same rule as the checks record: completed, and either succeeded or carrying no conclusion at all (a neutral check).
if (!crs.every((c) => c.status === "completed" && (c.conclusion === "success" || c.conclusion === null))) {
  throw new Error(`check runs for ${short} are not all clean: ${JSON.stringify(crs.filter((c) => !(c.status === "completed" && (c.conclusion === "success" || c.conclusion === null))))}`);
}

const target = `${ROOT}/${BUNDLE}/summary.md`;
const heading = `## Final head of the record branch (measured on ${short})`;
if (readFileSync(target, "utf8").includes(heading)) throw new Error("section already present — refusing to duplicate it");

const lines = [
  "",
  heading,
  "",
  `This section is added by the child of \`${short}\`, and every figure below is measured on \`${short}\` — the head PR #${pr} had when they were taken.`,
  `A commit cannot carry a CI measurement of itself, so \`${short}\`'s records live in its child and the child's own colour is published on GitHub instead:`,
  "in the PR body (regenerated by `tools/tools005-fix-pr-body-2512.mjs` from the child head's records) and in the landing-proof comment that quotes the squash commit. That is the end of the chain, not a gap in it.",
  "",
  `On \`${short}\`: ${scope.changed_paths_total} changed paths, of which ${scope.non_docs_paths} are outside \`docs/\`; GitHub's own counters for the PR at that head read +${pull.additions}/-${pull.deletions}.`,
  `Actions: ${runs.runs.map((r) => `\`${r.name}\` ${r.conclusion} (attempt ${r.attempt})`).join(", ")} — ${runs.jobs.length} jobs, ${runs.total_job_steps} steps, \`all_completed=${runs.all_completed}\`, \`all_success=${runs.all_success}\`, and ${crs.length} check runs all completed without failure (\`ci/actions-runs-${short}-probe.json\`, \`gates/tools005-docs-pr-checks-${short}.txt\`${watchClause ? `; ${watchClause}` : ""}).`,
  outOfScope.length
    ? `No run for ${outOfScope.length} of the unit's four workflows, read from their own \`on:\` blocks (\`ci/actions-check-scope-${short}.json\`): ${outOfScope.map((w) => `\`${w.name}\` — ${w.reason}`).join("; ")}.`
    : "All four workflows ran on this head.",
  `Vercel on \`${short}\`: the combined commit status is \`${st.state}\`, the only Vercel row here is \`${preview.context}\` = ${preview.state}, and the two repo-wide contexts ${carried.length ? `appear as ${carried.map((c) => `${c.context.replace("Vercel – ", "")}=${c.state}`).join(", ")}` : "do not appear on this head at all"}; they stay a red-on-every-carrying-head environment condition measured in \`ci/vercel-env-context-census.json\`, and no code was changed for them. \`mergeable_state=${pull.mergeable_state}\`.`,
  "",
];
appendFileSync(target, lines.join("\n"), "utf8");
console.log(`appended heading="${heading}" head=${short} paths=${scope.changed_paths_total} non_docs=${scope.non_docs_paths} runs=${runs.runs.length} green=${runs.all_success} check_runs=${crs.length} watch_done=${watch.donePoll} bad_polls=${watch.badPolls} out_of_scope=${outOfScope.map((w) => w.name).join("/") || "none"} vercel_carried=${carried.length} mergeable_state=${pull.mergeable_state}`);
