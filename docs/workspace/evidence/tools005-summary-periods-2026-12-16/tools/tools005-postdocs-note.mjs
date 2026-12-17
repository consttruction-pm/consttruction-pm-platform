// Appends the honest reading of one line of the post-docs leg to its own transcript.
//
// The leg could not re-read the built bundle at 09:30Z because the checkout no longer has a dist/ directory
// at all — it was pruned by something outside this line after run 07 finished. That is stated rather than
// smoothed over, next to the substitution this leg actually can prove: the apps/web tree OID is identical
// between the run-07 head and the landing head, so the source bytes that produced bundle b1322c8b are the
// bytes this PR lands.
import { appendFileSync, existsSync, readFileSync } from "node:fs";

const PATH = "docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-postdocs-checks.txt";
const text = readFileSync(PATH, "utf8");
if (text.includes("=== post-leg note")) {
  console.log("note already present, nothing appended");
  process.exit(0);
}
if (!existsSync(`${PATH}.done`)) throw new Error("leg marker missing — the window claim would be unproven");

const LINES = [
  "",
  "=== post-leg note (appended by tools/tools005-postdocs-note.mjs, after the attribution block; the leg",
  "    window above is bounded by the .done marker mtime, so this append cannot move it) ===",
  `appended_utc=${new Date().toISOString()}`,
  "dist_bundle_exists_on_disk=absent, and the reason is measured not assumed: `ls dist` fails with No such",
  "  file or directory and `git check-ignore dist` names no rule, so the built tree was pruned from the",
  "  working copy after witness run 07 closed at 09:04:31Z by a writer outside this line. This leg does not",
  "  restate the bundle identity; it points at the transcript that measured it",
  "  (tools005-run07-serving.txt: dist on disk sha256 b1322c8b… == the merge-3 build leg's digest == the",
  "  bytes the preview served, 5,633,735 of them).",
  "what_this_leg_instead_proves_for_the_landing_head=code_paths_changed_since_run07_head=0 and",
  "  apps_web_tree_run07=apps_web_tree_head=af838b5628c9f32a55dc533f5d1d7071e946ac60, so the client sources",
  "  run 07 compiled and served are byte-for-byte the sources fa9dfa12d lands; the documentation commit",
  "  added no input to that build. Rebuilding dist here was deliberately not attempted: another line's",
  "  legs hold the RAM window (pytest 23380, prove_coaching_gate_coverage 18168), and a build started",
  "  against a contended host proves nothing about either line.",
  "untracked_outside_e2e_tmp=2, read exactly: that line runs inside the leg body, before the runner writes",
  "  the .done marker, so the two files it saw were this transcript and the archived copy of the leg script",
  "  (tools/tools005-postdocs-checks.sh, cp'd in before the leg started). Three exist now, the marker being",
  "  the third; none of them is an input to any leg, and all three are committed with the follow-up docs",
  "  commit. Verified after the fact: `git check-ignore -v` on the .sh returns rc=1, so no rule hid it.",
  "",
].join("\r\n");
appendFileSync(PATH, LINES);
console.log(`appended_lines=${LINES.split("\r\n").length - 1} bytes=${LINES.length}`);
