// Archive witness run 09 attempt A as the red it was, before attempt B overwrites the canonical names.
//
// The naming follows run 08's attempt A exactly (runNN-attemptA-red/, witness-report-…-attemptA-red.json,
// witness-…-attemptA-red.log, runNN-png-md5-attemptA.txt, gates/…-serving-attemptA-red.txt), and the script
// refuses to move anything unless the transcript really is the failing attempt: it wants the exit marker, the
// S2 assertion text, and the single-PNG count. It also copies the preview server log out of the temp directory
// while it still holds attempt A's requests, because that log is the timing witness for the root cause and
// attempt B writes a file of its own there.
import { copyFileSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = join(ROOT, "docs/workspace/evidence/tools005-summary-periods-2026-12-16");
const TMP = "C:/Users/SAAM FF/AppData/Local/Temp/cubi-tools005-witness";

const moves = [
  [join(BUNDLE, "run09"), join(BUNDLE, "run09-attemptA-red"), "dir"],
  [join(BUNDLE, "run09-png-md5.txt"), join(BUNDLE, "run09-png-md5-attemptA.txt"), "file"],
  [join(BUNDLE, "witness-report-run09.json"), join(BUNDLE, "witness-report-run09-attemptA-red.json"), "file"],
  [join(BUNDLE, "witness-run09-log.txt"), join(BUNDLE, "witness-run09-attemptA-red.log"), "file"],
  [join(BUNDLE, "gates/tools005-run09-serving.txt"), join(BUNDLE, "gates/tools005-run09-serving-attemptA-red.txt"), "file"],
  [join(BUNDLE, "failure.png"), join(BUNDLE, "run09-attemptA-red/failure.png"), "file"],
];

// Re-runnable: after the first pass the canonical names are gone, so each read falls back to the archive name.
const readAny = (...names) => {
  for (const p of names) if (existsSync(p)) return readFileSync(p, "utf8");
  throw new Error(`none of these exist: ${names.join(", ")}`);
};
const serving = readAny(
  join(BUNDLE, "gates/tools005-run09-serving.txt"),
  join(BUNDLE, "gates/tools005-run09-serving-attemptA-red.txt"),
);
const report = JSON.parse(readAny(join(BUNDLE, "witness-report-run09.json"), join(BUNDLE, "witness-report-run09-attemptA-red.json")));
const log = readAny(join(BUNDLE, "witness-run09-log.txt"), join(BUNDLE, "witness-run09-attemptA-red.log"));


const checks = [];
const want = (cond, msg) => checks.push([cond, msg]);
want(serving.includes("WITNESS_EXIT=1"), "serving transcript has no failing WITNESS_EXIT");
want(serving.includes("run09_pngs=1"), "serving transcript does not record the single image");
want(serving.includes("head=4065d35718f5847ae2657a97a2f214dda5da8175"), "serving transcript is not on the pinned head");
want(report.result === "fail", `report result is ${report.result}, not fail`);
want(report.gitHead === report.testedCodeSha, "report gitHead and testedCodeSha disagree");
want(log.includes("click target not found: [data-administration-page] [data-admin-action=\"reload\"]"), "log does not carry the reload click red");
want(log.includes("S2"), "log does not name scenario 2");
const bad = checks.filter(([ok]) => !ok).map(([, msg]) => msg);
if (bad.length) {
  console.error("REFUSING TO ARCHIVE, evidence does not match the expected red:\n  " + bad.join("\n  "));
  process.exit(1);
}

mkdirSync(join(BUNDLE, "run09-attemptA-red"), { recursive: true });
for (const [from, to, kind] of moves) {
  if (existsSync(to)) {
    console.log(`skip ${to.replace(BUNDLE, "")} already exists`);
    continue;
  }
  if (!existsSync(from)) {
    console.log(`skip ${from.replace(BUNDLE, "")} absent (${kind})`);
    continue;
  }
  renameSync(from, to);
  console.log(`moved ${from.replace(BUNDLE + "/", "")} -> ${to.replace(BUNDLE + "/", "")}`);
}

copyFileSync(join(TMP, "preview-run9.log"), join(BUNDLE, "probes/preview-run9-attemptA.log"));
console.log("copied preview-run9.log -> probes/preview-run9-attemptA.log");

// The measurement behind the driver repair, read back out of the copied server log rather than retyped.
const srv = readFileSync(join(BUNDLE, "probes/preview-run9-attemptA.log"), "utf8").split(/\r?\n/);
const isRequest = (l) => /"(GET|PUT|POST) /.test(l);
const putAt = srv.findIndex((l) => l.includes('PUT /api/projects/preview-rps-01/administration/preferences'));
const after = srv.slice(putAt + 1).filter(isRequest);
const paths = new Set(after.map((l) => l.match(/"(GET|PUT|POST) (\S+) /)[2]));
const stamp = (l) => (l.match(/(\d{2}:\d{2}:\d{2})/) || [])[1] || "?";
const lastStamp = stamp(after[after.length - 1]);
const afterAssert = after.filter((l) => stamp(l) > "23:01:19").length;
writeFileSync(
  join(BUNDLE, "gates/tools005-run09-attemptA-rootcause.md"),
  [
    "# run 09 attempt A — the S2 red, measured (written 2026-12-16 before attempt B)",
    "",
    "Attempt A died in scenario 2 at `reloadAdministration`, before it could click the page's own Refresh button:",
    "",
    "```",
    ...log.split(/\r?\n/).filter((l) => /ASSERTION_FAILED|reloadAdministration|at /.test(l)).slice(0, 8),
    "```",
    "",
    "## What the served page was doing at that moment",
    "",
    `The preview's own access log is archived as \`probes/preview-run9-attemptA.log\`. The preferences save answered at`,
    `line ${putAt + 1} (${stamp(srv[putAt])}), and the page then re-read its registers: ${after.length} further requests over`,
    `${paths.size} distinct paths, the last one logged at ${lastStamp}. The driver's assertion fired at`,
    `19:31:19.453Z (23:01:19 local); ${afterAssert} of those requests were answered after that second, so the batch was`,
    "still arriving when the click decided the button was missing.",
    "",
    "The reload button is not a permanent control. `apps/web/src/workspace-administration.ts:6176` renders the loading",
    "state as a toolbar with only the title plus a `Reading project administration…` placeholder, and the button appears",
    "at `:6211` in the branch that renders the tabs and body. `failure.png` shows the placeholder and the `Partial` chip,",
    "which is that branch. `Page.click` in `apps/web/e2e/preview-e2e.mjs:2175` settles for 2.5 s (`settle` at `:2165`,",
    "`timeoutMs = 2500`) and then asserts once (`:2183`), so a click that starts inside a multi-second re-read loses.",
    "",
    "## Why the same line passed run 08 and failed run 09",
    "",
    "`git log --oneline -- apps/web/e2e/tools005-summary-periods-v26.mjs` has exactly one commit (3dcb90a7d): the driver",
    "did not change between the two runs. What changed is the work the page has to do after a save. This unit's steps 56",
    "and 57 put the summarization periods and the summary register behind new endpoints, so the Administration window",
    "mounts more register rows than it did on run 08's tree — run 08's own note about its attempt A counts nine, this",
    "driver's docstring counts thirteen. Run 08 attempt A hit the same click and lost it; run 08 attempt C happened to",
    "win the race. Treating that as a flake was the mistake: the wait was never there, only luck.",
    "",
    "A save re-renders the whole shell by design, and that is this unit's wiring: `apps/web/src/main.ts:7068`",
    "(`onPreferencesSaved`) drops the cached default activity duration and calls `loadActiveActivityDurationDefault`,",
    "which ends in `renderAppPreservingDrafts` at `main.ts:7439`. The remounted window defaults to the preferences tab",
    '(`workspace-administration.ts:4252`, `options.initialTab ?? "preferences"`) and re-reads its registers.',
    "",
    "## The repair",
    "",
    "`reloadAdministration` now calls `settleAdministration` before it clicks — the same condition the first mount uses —",
    "then asserts the button exists and reports the loading state in the message if it does not. `settleAdministration`",
    "waits on `[data-admin-tab]` and `[data-admin-preferences-meta]` appearing together (default 20 s WAIT_TIMEOUT) and",
    "then requires the printed revision to hold across 6 x 1.2 s of quiet, so a window stuck in its loading branch still",
    "goes red, on a named condition, rather than passing silently. No product file changed: `apps/web/dist` was not",
    "rebuilt, and the served bundle digest is unchanged (`adc18fe2…`), so attempt B witnesses the same bytes attempt A did.",
    "",
  ].join("\n"),
  "utf8",
);
console.log("wrote gates/tools005-run09-attemptA-rootcause.md");
