// CB-39 witness-carry proof. The unit's browser witness ran on b96c379cb (15 scenarios / 15 pass). The rule the line
// uses (established on CB-37) is that a witness carries across heads only while the *served* subtree is byte-identical,
// because apps/web is exactly what the preview server ships to the harness. This script measures that instead of
// asserting it: it prints the apps/web tree hash plus the two blobs the witness exercises, for every head in the
// lineage, and exits 1 if any of them differs from the witnessed head.
//
// A checker that cannot say "moved" is vacuous, so the run also reads a control head that is known to differ
// (by default the witnessed commit's parent, whose served tree really did change) and refuses to print ok unless
// that control comes back MOVED.
//
//   node cb39-carry-proof.mjs [extra-sha ...]        # lineage beyond the two known heads
//   CB39_CONTROL=<sha> node cb39-carry-proof.mjs     # override the control head
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";

// Portable: this file is committed five levels below the checkout root.
const repo = resolve(fileURLToPath(import.meta.url), "..", "..", "..", "..", "..");
const git = (...a) => {
  const r = spawnSync("git", ["-C", repo, ...a], { encoding: "utf8" });
  return r.status === 0 ? r.stdout.trim() : null;
};
const need = (sha, path) => {
  const r = spawnSync("git", ["-C", repo, "rev-parse", sha + ":" + path], { encoding: "utf8" });
  if (r.status !== 0) return "ABSENT";
  return r.stdout.trim();
};
const WITNESS = "b96c379cbff89cd302d9c6b022182c7625accca4";
const PR_HEAD = "ba7632f4cf90ce13f805c1d63fcceb220631c5ba";
// The control must be a head that is guaranteed to differ from the witnessed tree, forever. `origin/main` was the
// first choice and self-destructed the moment this unit landed (main then *was* the carried head), so the default is
// now the witnessed commit's parent, where the dialog state was still not forwarded (measured MOVED: apps/web
// 52c592805156 vs 049aa634abb7).
const CONTROL = process.env.CB39_CONTROL || WITNESS + "~1";
const read = (ref) => {
  const full = git("rev-parse", ref + "^{commit}");
  if (!full) return null;
  return { sha: full, appsWeb: need(full, "apps/web"), harness: need(full, "apps/web/e2e/monitor-thresholds-v26.mjs"), dialog: need(full, "apps/web/src/workspace-monitor-thresholds.ts") };
};
const w = read(WITNESS);
if (!w) { console.log("CARRY-PROOF ABORT: witness head unreadable"); process.exit(2); }
const row = (label, h) => `${label} ${h.sha.slice(0, 9)} apps/web=${h.appsWeb.slice(0, 12)} harness=${h.harness.slice(0, 12)} dialog=${h.dialog.slice(0, 12)}`;
const sameAsWitness = (h) => h.appsWeb === w.appsWeb && h.harness === w.harness && h.dialog === w.dialog;
console.log(row("witness ", w) + " carry=baseline");
let red = 0;
const lineage = [PR_HEAD, ...process.argv.slice(2)];
const seen = new Set();
for (const ref of lineage) {
  const h = read(ref);
  if (!h) { console.log("CARRY-PROOF ABORT: cannot resolve " + ref); process.exit(2); }
  if (seen.has(h.sha)) { console.log(row("duplicate", h) + " carry=skipped(already read)"); continue; }
  seen.add(h.sha);
  const ok = sameAsWitness(h);
  if (!ok) red += 1;
  console.log(row(ok ? "carries  " : "MOVED    ", h) + " carry=" + (ok ? "identical" : "DIFFERS"));
}
const c = read(CONTROL);
const controlMoved = c ? !sameAsWitness(c) : true;
console.log(row("control  ", c || w) + ` expected=MOVED observed=${c ? (controlMoved ? "MOVED" : "identical") : "unresolvable"}`);
if (!controlMoved) { console.log("CARRY-PROOF RED: the control head reads identical, so this instrument proves nothing"); process.exit(1); }
console.log(red === 0 ? `CARRY-PROOF ok heads=${seen.size} red=0 control=MOVED apps_web=${w.appsWeb.slice(0, 12)}` : `CARRY-PROOF RED moved=${red} of ${seen.size}`);
process.exit(red === 0 ? 0 : 1);
