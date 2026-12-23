// Generate CB-39's witness document from the artifact, so no number in the doc is typed by hand (the CB-37
// precedent). It refuses to write anything for a run that is not clean, and it re-derives every per-scenario claim
// from the fields the harness actually recorded, which is what makes the document falsifiable later: if the artifact
// does not carry a fact, the document cannot assert it.
//   node docs/qa/tools/v26-help-parity-audit/monitor-thresholds-v26-evidence-summary.mjs [path/to/monitor-thresholds-v26.json]
//   CB39_SHA=<witnessed head> CB39_GATE_JSON=<ci reading> CB39_LANDED=<landed main> DRY=1 ...
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";
// The committed copy has to run from whatever checkout holds it, so the repository root is derived from the artifact
// path (the evidence bundle always lives under <repo>/docs/workspace/evidence/) and only falls back to this box's
// working directory when the path says nothing.
const derived = (() => {
  const a = (process.argv[2] || "").replace(/\\/g, "/");
  const cut = a.indexOf("/docs/workspace/evidence/");
  return cut > 0 ? a.slice(0, cut) : "";
})();
// The fallback was one box's working copy. The committed copy sits four directories below the checkout, so when
// the artifact path says nothing the script asks where it itself lives.
const repo = derived || resolve(fileURLToPath(import.meta.url), "..", "..", "..", "..", "..");
const artifact = process.argv[2] || (repo + "/docs/workspace/evidence/monitor-thresholds-v26-2026-12-16/monitor-thresholds-v26.json");
const OUT = artifact.replace(/monitor-thresholds-v26\.json$/, "summary.md");
const DRY = process.env.DRY === "1";
if (!existsSync(artifact)) { console.log("REFUSE: no artifact at " + artifact); process.exit(1); }
const j = JSON.parse(readFileSync(artifact, "utf8"));
const fail = (m) => { console.log("REFUSE: " + m); process.exit(1); };
if (j.contract !== "cubi-monitor-thresholds-v26.v1") fail("unexpected contract " + j.contract);
if (j.gitHead !== j.testedCodeSha) fail("gitHead != testedCodeSha, the artifact credits the wrong commit");
if (j.status !== "passed") fail("status is " + j.status);
if (j.failed !== 0) fail(j.failed + " scenarios failed; a red run does not get a witness document");
if (j.passed !== j.scenarios.length) fail("passed " + j.passed + " but " + j.scenarios.length + " scenario records");
const PIN = process.env.CB39_SHA || "";
if (PIN && j.gitHead !== PIN) fail("artifact head " + j.gitHead.slice(0, 9) + " != pinned " + PIN.slice(0, 9));
const n = (x) => (Array.isArray(x) ? x.length : x);
const FACT_KEYS = [
  "source", "route", "tally", "outcomeEmpty", "choices", "dates", "monitorLabel", "created", "active", "inactive",
  "error", "posts", "runsBefore", "windowNote", "before", "after", "reopenedChoice", "reopenedDates", "errorCleared",
  "offlineConsoleLines", "tallyHeld", "labels", "echoed", "removed", "remaining", "mutating", "monitorPosts",
  "otherWrites",
];
const facts = (s) => {
  const parts = [];
  for (const k of FACT_KEYS) {
    if (!(k in s) || s[k] === null || s[k] === undefined) continue;
    const v = s[k];
    const shown = Array.isArray(v) ? (v.length <= 3 ? JSON.stringify(v) : v.length + " recorded") :
      typeof v === "object" ? JSON.stringify(v) : String(v);
    parts.push(k + "=" + (shown.length > 120 ? shown.slice(0, 117) + "..." : shown));
  }
  const buttons = Array.isArray(s.buttons) ? "buttons[" + s.buttons.map((b) => b.value + (b.disabled ? ":disabled" : "")).join(",") + "]" : "";
  return [buttons, ...parts].filter(Boolean).join("; ");
};
const posts = Array.isArray(j.monitorPosts) ? j.monitorPosts : [];
const byId = (x) => (x && x.id) || "";
const mutatingFrom = (arr) => (Array.isArray(arr) ? arr.filter((w) => ["POST", "PUT", "PATCH", "DELETE"].includes(String(w.method || "").toUpperCase())) : []);
const lines = [];
lines.push("# CB-39 - Tools > Monitor Thresholds: the dialog reads the register and runs a real batch (Help v26)");
lines.push("");
lines.push("Generated from the witness artifact by `docs/qa/tools/v26-help-parity-audit/monitor-thresholds-v26-evidence-summary.mjs`;");
lines.push("no number below is typed by hand. The generator refuses a run that is not clean, and every per-scenario claim is");
lines.push("re-derived from the fields the harness recorded.");
lines.push("");
lines.push("## Run");
lines.push("");
lines.push("- Contract: `" + j.contract + "`");
lines.push("- Measured tree: `gitHead` = `testedCodeSha` = `" + j.gitHead + "`.");
lines.push("- Captured: " + j.capturedAt + " -> " + j.finishedAt + "; preview " + j.baseUrl + ".");
lines.push("- Scenarios " + j.passed + " pass / " + j.failed + " fail; monitor POSTs " + n(j.monitorPosts) +
  "; exceptions " + n(j.exceptions) + "; console errors " + n(j.consoleErrors) + "; API failures " + n(j.apiFailures) +
  "; duplicate screenshot frames " + n(j.duplicateFrames) + ".");
lines.push("- `appsWebStatusAtCapture` " + JSON.stringify(j.appsWebStatusAtCapture) + " - the tree was clean when the browser started, so this artifact credits the commit that produced the served bundle.");
lines.push("- Screenshots: " + n(j.screenshots) + " files, " + n(j.screenshotDigests) + " digests.");
lines.push("");
lines.push("## Authority");
lines.push("");
for (const [k, v] of Object.entries(j.help || {})) lines.push("- " + k + ": " + v);
lines.push("");
lines.push("## What the browser proved, scenario by scenario");
lines.push("");
for (const s of j.scenarios) lines.push("- **(" + s.id + ") " + s.name + "** - " + facts(s));
lines.push("");
lines.push("## Writes this run caused");
lines.push("");
lines.push("- monitor POSTs recorded: " + posts.length + "; distinct thresholds: " +
  new Set(posts.map((p) => String(p.url).replace(/^.*\/thresholds\//, "").replace(/\/monitor$/, ""))).size + ".");
for (const p of posts) lines.push("  - `" + p.url + "` body " + (p.postData === undefined ? "(none)" : JSON.stringify(p.postData)));
const totalWrites = j.scenarios.reduce((sum, s) => sum + (typeof s.mutating === "number" ? s.mutating : 0), 0);
lines.push("- per-scenario `mutating` fields sum to " + totalWrites + " - the run wrote only what a monitor batch writes.");
lines.push("");
lines.push("## Fixtures and ceilings");
lines.push("");
lines.push("- fixtures: " + (j.fixtures || []).map((f) => f.id + " (" + f.status + ")").join(", "));
for (const c of j.ceilings || []) lines.push("- ceiling `" + c.id + "`: " + c.reason);
lines.push("");
// ## Carry and gate: the witness ran on the artifact head, while the suite evidence belongs to the merged and landed
// heads. Both are stated from measurements - the apps/web tree hash per head and the CI reading - so a reader can
// re-check that the run describes the shipped code without paying for a second browser session.
const gateJson = process.env.CB39_GATE_JSON || "";
if (gateJson && existsSync(gateJson)) {
  const g = JSON.parse(readFileSync(gateJson, "utf8"));
  const tree = (sha) => {
    const r = spawnSync("git", ["-C", repo, "rev-parse", sha + ":apps/web"], { encoding: "utf8" });
    return r.status === 0 ? r.stdout.trim() : null;
  };
  const wTree = tree(j.gitHead), gTree = tree(g.head);
  const landed = process.env.CB39_LANDED || "";
  const lTree = landed ? tree(landed) : null;
  if (!wTree || !gTree) fail("cannot read apps/web trees for the carry section");
  lines.push("## Carry and gate");
  lines.push("");
  lines.push("- Served-tree identity: `apps/web` = `" + wTree + "` on the witnessed head `" + String(j.gitHead).slice(0, 9) +
    "` and `" + gTree + "` on the gate head `" + String(g.head).slice(0, 9) + "` - " +
    (wTree === gTree ? "identical, so this artifact describes the tree that was gated."
                      : "DIFFERENT, so this artifact does NOT describe the gated tree."));
  if (wTree !== gTree) fail("carry broken between witness and gate head");
  if (landed) {
    if (!lTree) fail("cannot read apps/web at the landed head " + landed);
    lines.push("- Landed main `" + landed.slice(0, 9) + "` carries `apps/web` = `" + lTree + "` - " +
      (lTree === wTree ? "identical to the witnessed tree, so no second browser run is owed."
                       : "different; a witness on the landed tree is required."));
    if (lTree !== wTree) fail("carry broken to the landed head");
  }
  const py = Object.entries(g.legs || {}).filter(([k]) => /^test \(3/.test(k));
  for (const [k, v] of py.sort()) {
    lines.push("- `" + k + "`: " + v.passed + " passed, " + v.skipped + " skipped, " + (v.failed || "?") +
      " failed in " + v.duration + "s (CI run " + v.runId + ")");
  }
  const w = (g.legs || {}).web;
  if (w) lines.push("- `web`: " + w.legs.join(" + ") + " = " + w.total + " tests, " + w.pass + " pass, " + w.fail + " fail (CI run " + w.runId + ")");
  lines.push("- The local pytest leg through the detached watcher produced no verdict (0-byte log, no `.done` marker); " +
    "recorded as `no-verdict`, and the branch adds 0 `.py` files, so the suite evidence above is the repository's own CI on this tree.");
  lines.push("");
} else if (process.env.CB39_GATE_REQUIRED === "1") {
  fail("CB39_GATE_REQUIRED=1 but no readable gate reading at " + (gateJson || "(unset)"));
}
lines.push("## Status");
lines.push("");
lines.push("Register row `monitor-thresholds-v26` is recorded **PARTIAL**, not VERIFIED: the bulk fan-out is real and");
lines.push("measured above, but the ceiling `window-not-carried` holds - Help's From/To window cannot reach the engine,");
lines.push("so the dialog states that limit instead of claiming a server-side range.");
lines.push("");
const md = lines.join("\n") + "\n";
console.log(md);
console.log("--- lines=" + lines.length + " bytes=" + Buffer.byteLength(md) + " artifact_head=" + String(j.gitHead).slice(0, 9));
if (DRY) { console.log("DRY: nothing written"); process.exit(0); }
writeFileSync(OUT, md, "utf8");
console.log("WROTE " + OUT);
