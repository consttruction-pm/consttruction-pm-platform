// CB-51 register-row citation gate for `apps/web/e2e/launcher-reference-project.mjs`. The harness is the launcher
// unit's evidence: it asserts, in its header, what the product does and where. This unit exists because a
// 2026-12-10 measurement survived eight days in that prose after the code moved, so a citation that resolves to
// different text is the defect, not a cosmetic slip. Every row therefore names the text that has to sit at that
// address - a line number that merely exists proves nothing.
//
//   node launcher-reference-project-row-cites.mjs                 # gate the checkout this file lives in
//   node launcher-reference-project-row-cites.mjs <ref>           # gate a tree without checking it out
//   CB51_ROW_PROVE=1 node launcher-reference-project-row-cites.mjs [ref]
//       -> six coordinates are repointed to real lines that do not hold the claim, and the run must go red.
//          A PROVE run that prints green means this instrument reads nothing.
// Exit: 0 = every citation resolves, 1 = at least one red, 2 = an input is unreadable or a floor is broken.
import { readFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

// Portable: resolve the checkout this copy lives in, so a CI runner or another worktree measures its own tree.
// CUBI_REPO names a different checkout, for gating a tree without moving a working directory.
const repo = process.env.CUBI_REPO
  ? path.resolve(process.env.CUBI_REPO)
  : path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "..");
const REF = process.argv[2] || null;
if (!REF && !existsSync(repo + "/apps/web/package.json")) {
  console.log("ROW_CITES ABORT: repo root " + repo + " is not the checkout");
  process.exit(2);
}
const HARNESS = "apps/web/e2e/launcher-reference-project.mjs";

const blobCache = new Map();
const blob = (rel) => {
  if (blobCache.has(rel)) return blobCache.get(rel);
  let text = null;
  if (REF) {
    const r = spawnSync("git", ["-C", repo, "show", `${REF}:${rel}`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) text = r.stdout;
  } else {
    try { text = readFileSync(repo + "/" + rel, "utf8"); } catch { text = null; }
  }
  if (text === null) {
    console.log(`ROW_CITES ABORT: ${rel} is unreadable at ${REF || "the checkout"}`);
    process.exit(2);
  }
  const lines = text.replace(/\r\n?/g, "\n").split("\n");   // CRLF checkouts read the same as a blob
  blobCache.set(rel, lines);
  return lines;
};
const lines = (rel, from, to) => blob(rel).slice(from - 1, to).join("\n");

// Each row: one claim the harness makes, its coordinate, and the text that claim rests on. Read off the tree the
// witness ran on (main.ts blob 46b615b31), not written from memory.
const ROWS = [
  ["apps/web/src/main.ts", 8489, 8523, [/const appendOption = \(/, /target\.append\(button\)/], "the launcher builds its project cards"],
  ["apps/web/src/main.ts", 8515, 8521, [/} finally \{/, /item\.disabled = false/], "an open that fails re-enables every card"],
  ["apps/web/src/main.ts", 1125, 1135, [/function rememberOpenedProject/, /history\.replaceState/], "a confirmed open remembers the project and rewrites the url"],
  ["apps/web/src/main.ts", 8753, 8753, [/preferredProjectIdForUser: \(userId\) => readWorkspaceProjectPreference\(userId\)/], "the next boot is handed the remembered project"],
  ["apps/web/src/main.ts", 3363, 3363, [/case "project\.close-all": \{/], "Close All has one handler"],
  ["apps/web/src/main.ts", 3368, 3374, [/workspaceHasPendingEdits\(container\)/, /window\.confirm\(prompt\)/], "Close All confirms before discarding edits"],
  ["apps/web/src/main.ts", 3380, 3380, [/rememberWorkspaceProject\(activeWorkspaceUserId, null\)/], "Close All clears the remembered project"],
  ["apps/web/src/main.ts", 3383, 3383, [/url\.searchParams\.delete\("project"\)/], "Close All drops the project from the url"],
  ["apps/web/src/main.ts", 2339, 2368, [/function repaintWorkspaceAfterBackgroundRead\(/, /if \(!container\.querySelector<HTMLElement>\("\.cp-app-shell"\)\) return;/], "the guarded repaint exists and its guard is the mounted workspace root"],
  ["apps/web/src/main.ts", 2462, 2462, [/container\.innerHTML = '<div class="cp-app-shell/], "renderApp is what creates the root the guard tests"],
  ["apps/web/src/main.ts", 7727, 7727, [/repaintWorkspaceAfterBackgroundRead\(container, current\);/], "a loader repaint goes through the guard"],
  ["apps/web/src/main.ts", 8184, 8184, [/container\.innerHTML = "";/], "renderBootstrapState empties the container, so a bootstrap screen has no .cp-app-shell"],
  ["apps/web/src/workspace-view.ts", 4133, 4133, [/section class="cp-project-selection"/], "a mounted project renders the class the register uses, so the probe is tag-qualified"],
  ["apps/web/src/workspace-desktop-shell.ts", 1276, 1276, [/command: "project\.close-all"/], "Close All is on the File menu"],
  ["apps/web/src/workspace-desktop-shell.ts", 1919, 1919, [/id: "toolbar\.close-window"/, /command: "project\.close-all"/], "Close All is on the Standard toolbar"],
  ["apps/web/src/workspace-desktop-shell.ts", 2208, 2208, [/id: "shortcut\.close-window"/, /keys: "Ctrl\+W"/], "Close All has the Ctrl+W chord"],
  ["apps/web/src/workspace-desktop-shell.ts", 2061, 2061, [/data-desktop-command=/], "the menu row carries the dispatch attribute"],
  ["apps/web/src/workspace-desktop-shell.ts", 2082, 2082, [/data-desktop-command=/], "the toolbar row carries the dispatch attribute"],
  ["apps/web/src/workspace-desktop-shell.ts", 2118, 2118, [/data-desktop-command=/], "the chord row carries the dispatch attribute"],
  ["apps/web/src/workspace-desktop-shell.ts", 3228, 3228, [/\[data-desktop-command\]/, /dataset\.desktopCommand/], "one click handler dispatches whatever carries the attribute"],
  ["apps/web/src/workspace-preferences.ts", 150, 163, [/export function readWorkspaceProjectPreference/, /export function rememberWorkspaceProject/], "the project choice is read and written per user in the browser"],
  ["apps/web/src/workspace-preferences.ts", 12, 12, [/WORKSPACE_PROJECT_STORAGE_KEY = "cubi:workspace-project"/], "the storage key the memory lives under"],
  ["apps/web/src/workspace-command-help.ts", 225, 225, [/"project\.close-all": "Close All clears the browser-local project tabs and returns to the project register/], "the product states the promise the scenario measures"],
  ["src/construction_pm/preview/server.py", 613, 630, [/def _logout\(/, /sessions\.revoke\(session\.session_id\)/, /return 303, headers/], "a logout revokes the session, clears the cookie and answers 303 - and nothing else"],
  ["apps/web/e2e/launcher-open-recovery-v26.mjs", 43, 43, [/const TRANSIENT = \/navigated or closed/], "the transient set this harness copied from its sibling"],
  ["apps/web/e2e/launcher-open-recovery-v26.mjs", 142, 144, [/fetch\("\/preview\/logout", \{ method: "POST", redirect: "manual" \}\)/, /awaitPromise: true/], "the sibling harness already awaits its logout"],
  ["apps/web/e2e/preview-e2e.mjs", 2050, 2050, [/timeout after \$\{timeoutMs\}ms/], "the CDP round trip that a read budget must exceed"],
  ["apps/web/e2e/preview-e2e.mjs", 2173, 2180, [/document\.readyState/, /location\.href\.startsWith/], "the readiness predicate a redirect can never satisfy"],
];

const reds = [];
const note = (ok, msg) => { if (!ok) reds.push(msg); };

// ---- the control: the defect class itself, planted. Each replant points at real lines that do not hold the claim.
if (process.env.CB51_ROW_PROVE) {
  let repointed = 0;
  const replant = (p, from, to, newFrom, newTo) => {
    const i = ROWS.findIndex((row) => row[0] === p && row[1] === from && row[2] === to);
    if (i < 0) return;
    ROWS[i] = [p, newFrom, newTo, ROWS[i][3], ROWS[i][4]];
    repointed += 1;
  };
  replant("apps/web/src/main.ts", 8489, 8523, 8381, 8415);
  replant("apps/web/src/main.ts", 3363, 3363, 3280, 3280);
  replant("apps/web/src/main.ts", 2339, 2368, 2290, 2319);
  replant("apps/web/src/main.ts", 7727, 7727, 7646, 7646);
  replant("apps/web/src/workspace-view.ts", 4133, 4133, 4100, 4100);
  replant("src/construction_pm/preview/server.py", 613, 630, 500, 517);
  if (repointed !== 6) {
    console.log(`PROVE ABORT: only ${repointed} of 6 coordinates were repointed, so this run certifies nothing`);
    process.exit(2);
  }
}

for (const [p, from, to, patterns, claim] of ROWS) {
  let text;
  try { text = lines(p, from, to); } catch (error) {
    note(false, `${p}:${from}-${to} (${claim}) is not readable: ${String(error.message).slice(0, 60)}`);
    continue;
  }
  for (const pattern of patterns) {
    note(pattern.test(text), `${p}:${from}-${to} does not hold "${claim}": ${pattern} is not in that window`);
  }
}

// ---- the harness must actually cite what this table certifies, or the table says nothing about the file.
const cited = blob(HARNESS).join("\n");
const bare = (p) => p.split("/").pop();
const lit = (text) => new RegExp(text.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&") + "(?!\\d)");
let citedRows = 0;
for (const [p, from, to, , claim] of ROWS) {
  const range = to === from ? String(from) : `${from}-${to}`;
  // The prose cites a file by basename the first time and continues with "(:2082 /:2118)" or "at :3228".
  const forms = [lit(`${bare(p)}:${range}`), lit(`${p}:${range}`)];
  if (to === from) forms.push(lit(`(:${range}`), lit(`/:${range}`), lit(` :${range}`));
  const hit = forms.some((pattern) => pattern.test(cited));
  if (hit) citedRows += 1;
  note(hit, `the harness no longer cites ${bare(p)}:${range}, so nothing in this file depends on "${claim}"`);
}
// The claim this unit kills stays killed: the header may describe it as superseded, never assert it.
note(!/gets a 200, and then renders nothing/.test(cited), "the header asserts the 2026-12-10 dead-render claim again");
note(/superseded/.test(cited) && /2026-12-10/.test(cited), "the header drops the record that the old claim was superseded, and by what");

// ---- every number in a path:line citation must be a real line, or the coordinate is decoration.
let coord = 0;
for (const m of cited.matchAll(/([\w./-]+\.(?:ts|py|mjs)):(\d+)(?:-(\d+))?/g)) {
  const rel = m[1].startsWith("apps/") || m[1].startsWith("src/") ? m[1] : ROWS.find((row) => row[0].endsWith(m[1]))?.[0];
  if (!rel) continue;
  coord += 1;
  const from = Number(m[2]);
  const to = Number(m[3] ?? m[2]);
  let all;
  try { all = blob(rel); } catch { note(false, `cited file ${rel} is unreadable`); continue; }
  note(to <= all.length, `${rel}:${from}-${to} is past the end of the file (${all.length} lines)`);
  note(from >= 1, `${rel}:${from} is not a line`);
}
note(citedRows >= ROWS.length - 2, `only ${citedRows} of ${ROWS.length} certified rows are cited, so this gate is scanning an emptied header`);

// ---- the site counts the harness prose asserts. A patch script that rewrote fewer sites than its own message
// claims is the failure mode this unit was built to catch, and a row coordinate can be right while the census is wrong.
const mainText = blob("apps/web/src/main.ts").join("\n");
const guarded = (mainText.match(/repaintWorkspaceAfterBackgroundRead\(container,/g) || []).length;
const direct = (mainText.match(/renderAppPreservingDrafts\(container,/g) || []).length;
note(guarded === 15, `the tree guards ${guarded} background repaints, not the fifteen the harness cites`);
note(direct === 19, `the tree leaves ${direct} direct renderAppPreservingDrafts sites, expected the 18 a gesture asked for plus the helper's own`);
note(/The fifteen\n \* guarded sites are the loaders'/.test(cited), "the harness no longer states the fifteen guarded sites where this gate can read it");
note(/the eighteen renders a user gesture asked for are not/.test(cited), "the harness no longer states which renders are untouched");

if (process.env.CB51_ROW_PROVE) {
  console.log(`PROVE: citations seen ${coord}, reds ${reds.length}`);
  for (const r of reds.slice(0, 6)) console.log("  RED " + r);
  console.log(reds.length ? "PROVE ok: the repointed coordinates are caught" : "PROVE FAIL: the instrument reads nothing");
  process.exit(reds.length ? 0 : 1);
}
console.log(`rows certified: ${ROWS.length}, citations seen in the harness: ${coord}, files read: ${blobCache.size}`);
for (const r of reds) console.log("RED " + r);
console.log(reds.length ? `red=${reds.length}` : "GREEN: every coordinate the harness cites holds on this tree");
process.exit(reds.length ? 1 : 0);
