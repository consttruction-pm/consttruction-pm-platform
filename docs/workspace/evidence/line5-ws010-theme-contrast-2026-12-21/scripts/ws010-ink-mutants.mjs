/**
 * Negative controls for the three WS-010 contrast contracts (the repairs runs 50782596960,
 * 50786253354 and 50797296728 asked for). T1-T3 attack "the layered titlebar paints its ink with its
 * paper", P1-P4 attack "a layered surface re-inks the workbench text it covers", and C1-C3 attack
 * "the layered tab strip repaints the chrome the served sweep measured" — the pairing the served
 * graphite page caught on its own, with a light chip nobody had re-papered under a re-inked label.
 * Every mutant removes or light-chrome-ifies exactly one pairing, and the gate is that the named test
 * goes RED while every other test stays put. The sheet is restored byte-identically and the script
 * proves it by sha256, so a green run afterwards means something. No browser and no server: the
 * pairings live in the stylesheet, so the stylesheet is the subject.
 *
 * Written after a first version of this instrument reported green for all four P mutants and was
 * wrong: its needle was CRLF-normalised a second time, so no mutant was ever planted and the test
 * it "caught" was the untouched file. That is why every pass below is gated on the file actually
 * having changed (NOT_PLANTED) as well as on the named test being red.
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

// Resolved from this file's own location, so the gate reads the same sheet in the line's main clone
// or in a worktree cut for another unit.
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "..", "..");
const WEB = path.join(repo, "apps", "web");
const sheet = path.join(WEB, "styles.css");
const original = readFileSync(sheet);
const want = createHash("sha256").update(original).digest("hex");
const sha = (buf) => createHash("sha256").update(buf).digest("hex");
// The sheet's own line endings, read from its bytes: this host keeps a CRLF working copy and a Linux
// checkout keeps LF, and a needle that assumes one silently matches nothing on the other. The
// instrument below would then report "green" for a mutant that was never planted, which is the exact
// failure this file exists to prevent, so the EOL is measured rather than typed.
const EOL = original.includes(Buffer.from("\r\n")) ? "\r\n" : "\n";
const NL = (s) => s.split("\n").join(EOL);

const run = () =>
  spawnSync("npx", ["--no-install", "tsx", "--test", "src/workspace-contrast.test.ts"], {
    cwd: WEB,
    encoding: "utf8",
    shell: true,
    timeout: 280000,
  });

const LAYERED = 'html[data-cubi-theme-surface="layered"]';
const INK_TEST = "a layered surface re-inks the workbench text it covers";
const BAR_TEST = "the layered titlebar paints its ink with its paper";
const CHIP_TEST = "the layered tab strip repaints the chrome the served sweep measured";
const mutants = [
  ["C1 the tab chip keeps the classic chrome the run measured", NL(`${LAYERED} .cp-p6 .cp-window-tab {
  border-color: var(--skin-border);
  background: var(--skin-sunken);
  color: var(--skin-muted);
}`), NL(`${LAYERED} .cp-p6 .cp-window-tab {
  border-color: var(--skin-border);
  background: #edf1f6;
  color: var(--skin-muted);
}`), CHIP_TEST],
  ["C2 the tab chip rule is gone and the classic paint wins", NL(`${LAYERED} .cp-p6 .cp-window-tab {
  border-color: var(--skin-border);
  background: var(--skin-sunken);
  color: var(--skin-muted);
}
`), "", CHIP_TEST],
  ["C3 the close glyph repaints its own light patch", NL(`${LAYERED} .cp-p6 .cp-window-tab-item .cp-window-tab-close {
  background: transparent;
}`), NL(`${LAYERED} .cp-p6 .cp-window-tab-item .cp-window-tab-close {
  background: #edf1f6;
}`), CHIP_TEST],
  ["P1 the tab label keeps the workbench ink", NL(`${LAYERED} .cp-p6 .cp-window-tab-label {
  color: var(--skin-text);
}`), "", INK_TEST],
  ["P2 the details head keeps the workbench ink", NL(`${LAYERED} .cp-p6 .cp-details-head h2,
${LAYERED} .cp-p6 .cp-activity-details-heading h2 {
  color: var(--skin-text);
}`), "", INK_TEST],
  ["P3 the pairing is a hard-coded light-chrome ink", NL(`${LAYERED} .cp-p6 .cp-activity-details-heading span,
${LAYERED} .cp-p6 .cp-activity-details-heading small {
  color: var(--skin-muted);
}`), NL(`${LAYERED} .cp-p6 .cp-activity-details-heading span,
${LAYERED} .cp-p6 .cp-activity-details-heading small {
  color: #68798d;
}`), INK_TEST],
  ["P4 the close glyph is paired to an ink too dark for a dark skin", NL(`${LAYERED} .cp-p6 .cp-window-tab-close {
  color: var(--skin-muted);
}`), NL(`${LAYERED} .cp-p6 .cp-window-tab-close {
  color: #5b6878;
}`), INK_TEST],
  ["T1 the layered bar paints paper without ink", NL(`  color: var(--skin-titlebar-text, #fff);
`), "", BAR_TEST],
  ["T2 the bar keeps the workbench ink it replaced", "  color: var(--skin-titlebar-text, #fff);", "  color: #111;", BAR_TEST],
  ["T3 one skin states an ink too dark for its own bar", NL(`  --skin-titlebar: linear-gradient(180deg, #1b4473, #0f2747);
  --skin-titlebar-text: #ffffff;`), NL(`  --skin-titlebar: linear-gradient(180deg, #1b4473, #0f2747);
  --skin-titlebar-text: #3a4a5f;`), BAR_TEST],
];

const tally = (out) => (out.stdout || "").split(/\r?\n/).filter((l) => /# (pass|fail)|ℹ (pass|fail)/.test(l)).join(" | ");
let bad = 0;
console.log(`SHEET sha256 ${want}`);
const control = run();
if (control.status !== 0) bad += 1;
console.log(`CONTROL exit=${control.status} ${tally(control)} (a red here means the pairing test is already failing for another reason)`);
for (const [name, find, repl, expect] of mutants) {
  const text = original.toString("latin1");
  const hits = text.split(find).length - 1;
  if (hits !== 1) {
    console.log(`ANCHOR ${name}: ${hits} matches (mutant not planted)`);
    bad += 1;
    continue;
  }
  const mutated = text.replace(find, repl);
  writeFileSync(sheet, Buffer.from(mutated, "latin1"));
  const planted = readFileSync(sheet, "latin1") === mutated;
  const moved = sha(readFileSync(sheet)) !== want;
  if (!planted || !moved) {
    writeFileSync(sheet, original);
    console.log(`NOT_PLANTED ${name} same_bytes=${!moved} (the needle did not fire; the mutant never existed)`);
    bad += 1;
    continue;
  }
  const out = run();
  writeFileSync(sheet, original);
  const now = sha(readFileSync(sheet));
  const lines = (out.stdout || "").split(/\r?\n/).concat((out.stderr || "").split(/\r?\n/));
  const named = lines.some((l) => l.includes(expect) && !/✔|✓/.test(l));
  const signal = lines.find((l) => l.startsWith("not ok"))
    || lines.find((l) => l.includes("AssertionError"))
    || lines.find((l) => /needs 4\.5:1|is \d+\.\d+:1/.test(l))
    || "none";
  const caught = out.status !== 0 && named && now === want;
  if (!caught) bad += 1;
  console.log(`${caught ? "GREEN" : "DEFECT"} ${name} exit=${out.status} expected_red="${expect}" named=${named ? "yes" : "NO"} restored=${now === want ? "byte-identical" : "MISMATCH"} tally=${tally(out) || "n/a"} signal=${signal.trim().slice(0, 170)}`);
}
const after = run();
if (after.status !== 0 || sha(readFileSync(sheet)) !== want) bad += 1;
console.log(`RESTORED exit=${after.status} sha=${sha(readFileSync(sheet)) === want} ${tally(after)}`);
console.log(bad === 0 ? "PAIRING MUTANTS ALL CAUGHT" : "PAIRING MUTANT GATE NOT CLEAN");
process.exit(bad === 0 ? 0 : 1);
