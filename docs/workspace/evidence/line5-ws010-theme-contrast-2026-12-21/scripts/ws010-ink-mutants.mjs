/**
 * Negative controls for the six WS-010 contrast contracts (the repairs runs 50782596960,
 * 50786253354, 50797296728, 50808445839, 50822151805 and 50911258153 asked for). T1-T3 attack "the layered titlebar paints its ink with its
 * paper", P1-P4 attack "a layered surface re-inks the workbench text it covers", C1-C3 attack
 * "the layered tab strip repaints the chrome the served sweep measured" — the pairing the served
 * graphite page caught on its own, with a light chip nobody had re-papered under a re-inked label —
 * R1-R4 attack "the selection ring pairs with the paper the Table Style dialog paints", the ring
 * the same page measured at 1.71:1 once the chip was fixed, W1-W4 attack the warning amber that
 * run 50822151805 reached, and E1-E3 attack the empty-state placeholder that run 50911258153 measured at
 * 2.88:1 on the identity strip. E3 is that family's W4: it breaks no ratio and only the separation.
 * R3 is the one that says the *order* of the fallback chain is the product: it keeps
 * both tokens, so a grep-shaped test would stay green. W4 is the same lesson from the other side: it keeps every
 * AA ratio and breaks only the separation the Bars dialog depends on.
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
const RING_TEST = "the selection ring pairs with the paper the Table Style dialog paints";
const SIGNAL_TEST = "status signals stay visible on light and dark skins alike";
const BAR_TONE_TEST = "the alternate bar tones change the signal without erasing the warning";
const PLACEHOLDER_TEST = "the empty-state placeholder clears AA on both papers it lands on";
// The ring block is lifted out of the shipped bytes rather than retyped here: a needle copied from
// the commit message is one reworded comment away from the exact failure this instrument exists to
// catch, and an anchor that matches nothing reports a mutant that never existed.
const ringBlock = (text) => {
  const head = NL(`${LAYERED} .cp-p6 #cp-activity-grid tbody tr.is-selected {`);
  const start = text.indexOf(head);
  if (start < 0) return "";
  const stop = text.indexOf(NL("}"), start);
  return stop < 0 ? "" : text.slice(start, stop + NL("}").length);
};
const RING_RULE = ringBlock(original.toString("latin1"));
const RING_DECL = "outline-color: var(--cp-p6-text-color, var(--skin-selection-outline, var(--cp-blue)));";
const TABLE_RULE = NL(`${LAYERED} .cp-p6 #cp-activity-grid table {
  background: var(--cp-p6-bg-color, var(--skin-surface, #ffffff));
}`);
const mutants = [
  ["R1 the ring ignores the presentation and paints the accent", RING_RULE,
    RING_RULE.replace(RING_DECL, "outline-color: var(--skin-selection-outline, var(--cp-blue));"), RING_TEST],
  // The block is already in the file's own endings: NL() again here would turn every CRLF into
  // CR-CRLF and the needle would match nothing, which is the trap this file's header describes.
  ["R2 the ring pairing is gone and the workbench ring wins", RING_RULE + EOL, "", RING_TEST],
  ["R3 the ring keeps the accent and only borrows the ink as a fallback", RING_RULE,
    RING_RULE.replace(RING_DECL, "outline-color: var(--skin-selection-outline, var(--cp-p6-text-color, var(--cp-blue)));"), RING_TEST],
  ["R4 the grid paper stops nesting the skin surface", TABLE_RULE,
    TABLE_RULE.replace("var(--cp-p6-bg-color, var(--skin-surface, #ffffff))", "var(--cp-p6-bg-color, #ffffff)"), RING_TEST],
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
  // The fifth repair is a token value, not a rule, so its mutants move values. W1 is the shipped amber the root
  // block claimed was AA while painting text at 4.18:1; W2 and W3 drop one dark skin's lift each, which is the
  // family the previous four runs kept finding. W4 is the one that looks safe on every reading the first three
  // attack: #f0b45c clears 4.5:1 on graphite at 8.21:1, and only fails because the Bars dialog can repaint the
  // critical bar to its own amber (#d99a00 at styles.css:4330), where the two signals are 1.33:1 apart.
  ["W1 the root amber goes back to the value that failed its own comment", "  --cp-warning: #8A5C00;",
    "  --cp-warning: #A87100;", SIGNAL_TEST],
  ["W2 graphite stops lifting the warning amber", " --cp-warning:#f8d69b;", "", SIGNAL_TEST],
  ["W3 midnight stops lifting the warning amber", " --cp-warning:#ffe0ae;", "", SIGNAL_TEST],
  ["W4 a graphite amber that clears AA and collides with the amber bar tone", "--cp-warning:#f8d69b;",
    "--cp-warning:#f0b45c;", BAR_TONE_TEST],
  // The sixth repair is the placeholder ink CI measured at 2.88:1 (run 50911258153). E1 puts the measured grey
  // back, E2 lets one of the two rules keep a copy of it instead of the token, and E3 is the mutant that stays
  // green on every ratio in the file: an ink darkened until it equals a real value clears AA comfortably and
  // stops being a placeholder, which is only visible if something measures the separation.
  ["E1 the placeholder goes back to the grey CI measured", "  --cp-ui-detail-empty: #5f6b7a;",
    "  --cp-ui-detail-empty: #8a95a3;", PLACEHOLDER_TEST],
  ["E2 the p6 empty rule keeps its own copy of the grey", ".cp-p6 .cp-detail-value.is-empty { color: var(--cp-ui-detail-empty); }",
    ".cp-p6 .cp-detail-value.is-empty { color: #8a95a3; }", PLACEHOLDER_TEST],
  ["E3 the placeholder is inked like a value", "  --cp-ui-detail-empty: #5f6b7a;",
    "  --cp-ui-detail-empty: #1f2d3d;", PLACEHOLDER_TEST],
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
