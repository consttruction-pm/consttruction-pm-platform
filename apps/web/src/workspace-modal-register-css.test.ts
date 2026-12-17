import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";

/**
 * The shared modal scope (line 3 audit, owner decision ب).
 *
 * Six Tools windows open as a `<dialog>` appended to `document.body`, so they are not
 * descendants of `.cp-p6`, and the register rules that style their markup used to be
 * unreachable for them. The fix is one scope class the frames carry plus aliases on those
 * rules; `docs/workspace/evidence/line3-audit-followup-2026-12-07/modal-register-css-migrate.py`
 * writes them and `modal-register-css-reach.py` measures what still does not reach. These pins
 * keep both halves true: the frame carries the class, the stylesheet names it, and the scope
 * never inherits the geometry that made the bare `.cp-p6` unusable on a dialog.
 */

const sourceCss = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const publicCss = readFileSync(new URL("../public/styles.css", import.meta.url), "utf8");
const SCOPE = "cp-modal-register";
const FRAME_SOURCES = [
  "workspace-global-changes.ts",
  "workspace-comparisons.ts",
  "workspace-apply-actuals.ts",
  // TRK-002 opens the Tracking Layouts register the same way, on `document.body`.
  "workspace-tracking-layouts.ts",
  // ISSUE-002 opens the Issue Navigator the same way, from Tools rather than from a window.
  "workspace-issue-navigator.ts",
  // TOOLS-003 opens the external-application window the same way, from a generated Tools row.
  "workspace-external-application-launch.ts",
];

/** Every selector list in the file, as alternatives, with the declaration body. */
function rules(css: string): Array<{ alternatives: string[]; body: string }> {
  const masked = css.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " "));
  const out: Array<{ alternatives: string[]; body: string }> = [];
  for (const match of masked.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selector = match[1].trim();
    if (selector.startsWith("@")) continue;
    out.push({
      alternatives: selector.split(",").map((part) => part.trim()).filter(Boolean),
      body: match[2],
    });
  }
  return out;
}

test("the two stylesheet copies stay byte-identical across the migration", () => {
  assert.equal(sourceCss, publicCss);
});

test("each register dialog frame carries the shared scope class", () => {
  for (const name of FRAME_SOURCES) {
    const source = readFileSync(new URL(`./${name}`, import.meta.url), "utf8");
    const assignment = new RegExp(`dialog\\.className = "([^"]*)"`).exec(source);
    assert.ok(assignment, `${name} must set the dialog frame class before styling it`);
    assert.ok(
      assignment[1].split(" ").includes(SCOPE),
      `${name} opens outside .cp-p6, so its frame must carry .${SCOPE}: got "${assignment[1]}"`,
    );
    assert.ok(assignment[1].includes("cp-desktop-dialog"), `${name} keeps the shared dialog frame`);
  }
});

test("line 2's scenario merge dialog is not edited for the shared scope", () => {
  const source = readFileSync(new URL("./scenario-merge-dialog.ts", import.meta.url), "utf8");
  // CUBI-003 keeps that file byte-identical to line 2's; it migrates through its own frame
  // class in CSS instead, so the scope class must not appear in it.
  assert.doesNotMatch(source, new RegExp(SCOPE));
  assert.match(source, /dialog\.className = "cp-desktop-dialog cp-scenario-dialog"/);
});

test("the scope restates only the inherited token, never the window geometry", () => {
  const bare = rules(sourceCss).filter((rule) =>
    rule.alternatives.some((alt) => alt === `.${SCOPE}`));
  assert.equal(bare.length, 1, `exactly one rule may define .${SCOPE} itself`);
  assert.match(bare[0].body, /font-size:\s*11px/);
  assert.doesNotMatch(bare[0].body, /height:\s*100vh/);
  assert.doesNotMatch(bare[0].body, /overflow:\s*hidden/);
});

test("every alternative naming the scope is reachable without the app shell", () => {
  const scoped: string[] = [];
  for (const rule of rules(sourceCss)) {
    for (const alt of rule.alternatives) {
      if (!alt.includes(`.${SCOPE}`) && !alt.includes(".cp-scenario-dialog")) continue;
      scoped.push(alt);
      // An alias that still asks for `.cp-p6` in the same item styles nothing as a modal.
      assert.doesNotMatch(alt, /\.cp-p6(?![\w-])/, `alias still pinned to the shell: ${alt}`);
    }
  }
  assert.ok(scoped.length >= 30, `the migration widened ${scoped.length} modal alternatives`);
});

test("the register chrome the four windows emit reaches them as modals", () => {
  // Floors, not ceilings: each of these is a class the shipped dialog markup writes out, and
  // a rule that styles it must now be readable inside a `<dialog>` on `document.body`.
  const needed = [
    new RegExp(`\\.${SCOPE}\\.cp-desktop-dialog[,{}]`),
    new RegExp(`\\.${SCOPE}\\.cp-desktop-dialog::backdrop`),
    new RegExp(`\\.${SCOPE} \\.cp-register-toolbar\\b`),
    new RegExp(`\\.${SCOPE} \\.cp-register-tabs\\b`),
    new RegExp(`\\.${SCOPE} \\.cp-register-notice\\b`),
    new RegExp(`\\.${SCOPE} \\.cp-calendar-notice\\b`),
    new RegExp(`\\.${SCOPE} \\.cp-admin-body \\.cp-register-table\\b`),
    new RegExp(`\\.cp-scenario-dialog\\.cp-desktop-dialog[,{}]`),
    new RegExp(`\\.cp-scenario-dialog \\.cp-dialog-buttons button\\b`),
  ];
  const flat = sourceCss.replace(/\s*,\s*\n\s*/g, ",");
  for (const pattern of needed) {
    assert.match(flat, pattern, `missing modal alias for ${pattern}`);
  }
});

test("the window-nested register rules are reported as the remaining gap, not silently skipped", () => {
  // `.cp-register-filters` is emitted by the register and the comparisons windows, and every
  // rule for it in this file is nested under a shell window class. Aliasing it would mean
  // choosing which window's filter bar the modals should copy, which is the app-wide styling
  // work the owner deferred; the measurement scripts record it so the next unit sees it.
  const filterRules = rules(sourceCss).filter((rule) =>
    rule.alternatives.some((alt) => /\.cp-register-filters(?![\w-])/.test(alt)));
  assert.ok(filterRules.length >= 10, `found ${filterRules.length} filter rules`);
  const reachable = filterRules.filter((rule) =>
    rule.alternatives.some((alt) =>
      alt.includes(`.${SCOPE}`) && !/\.cp-p6(?![\w-])/.test(alt)));
  assert.equal(reachable.length, 0, "if the filter bar is migrated, update this pin and the witness");
});

test("the navigator's armed row is painted differently inside a region that can scroll", () => {
  // Both halves are preconditions the page witness asserts at runtime: the window lists the open
  // issues of every project the session can reach, which is more rows than the frame shows, so the
  // table has to scroll, and the row the user armed has to look armed once it is on screen.
  const bySelector = new Map(rules(sourceCss).flatMap((rule) =>
    rule.alternatives.map((alt) => [alt, rule.body] as const)));
  const table = bySelector.get(`.${SCOPE} .cp-issue-nav-table`);
  assert.ok(table, "the navigator table has no rule under the shared modal scope");
  assert.match(table, /max-height:/, "an unbounded table pushes the window's buttons off the frame");
  assert.match(table, /overflow:\s*auto/, "the navigator list cannot be scrolled to its later rows");
  const armed = bySelector.get(`.${SCOPE} .cp-issue-nav-table tbody tr[data-issue-nav-row].is-selected`);
  assert.ok(armed, "the armed navigator row has no rule under the shared modal scope");
  assert.match(armed, /background:/, "the selection is not painted");
  assert.match(armed, /box-shadow:/, "the selection has no marker beside the row text");
});
