/**
 * ADM-004o found, in CI, that a live rule can be correct and unreachable at the same time.
 *
 * `syncUserPreferencePanels` disables and clears the SMTP server fields under a protocol that names no
 * server, moves the port's placeholder with the Security value, and prints what OK would store. It was
 * right on every one of those at dialog open. It never ran again after that: the only path into it is
 * `syncPreferenceSamples`, and `bindHost`'s change and input listeners reached that path for controls
 * named `formats.*` - the tabs that existed when the repaint was written. The mail and application
 * controls are named `userPrefs.*`, so the panel froze at its opening state the moment the walk typed
 * into it, and `adm004o-user-prefs-email-wizard-startup-v26.mjs:759` timed out waiting for server fields
 * that the product believed it had opened (CI run 51686401799, `WAIT_TIMEOUT: the server fields opening
 * under an SMTP protocol`). That cite moves whenever the harness grows a leg, so the last test below reads the
 * phrase out of this header and demands to find it at the line this header names - a stale anchor fails the suite
 * instead of quietly becoming a true sentence about the wrong line.
 *
 * Nothing in the unit layer could see that, because every function on the path was individually correct;
 * only the routing between them was missing. These tests therefore assert the route rather than the
 * behaviour: which control names the live panels read (taken from the sync's own source and from the
 * shipped markup, never retyped here) must be answers of `repaintsPreferenceDisplays`, and every call
 * site that repaints the preference dialog must be guarded by that predicate rather than by an inline
 * prefix test that can drift back. The behaviour itself is witnessed in a real browser by the harness.
 *
 * Each rule is exercised by a planted mutant at the bottom of the file: a tripwire that cannot fire has
 * no business claiming to hold.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { repaintsPreferenceDisplays } from "./workspace-desktop-shell.js";

const SRC = fileURLToPath(new URL("./", import.meta.url));
// The checkout is checked out with CRLF endings on Windows, so a rule that reads a two-line shape out of the
// source must ask the question in one newline dialect. Left raw, the search below silently finds nothing and a
// guard that looks like it passes is really a guard that never looked.
const read = (name: string): string => readFileSync(SRC + name, "utf8").replace(/\r\n?/g, "\n");
/** The walk lives beside `src`, and this header quotes a line inside it. */
const readSibling = (rel: string): string =>
  readFileSync(fileURLToPath(new URL(rel, import.meta.url)), "utf8").replace(/\r\n?/g, "\n");
const dialogsSource = read("workspace-dialogs.ts");
const shellSource = read("workspace-desktop-shell.ts");

/**
 * The control names `syncUserPreferencePanels` queries out of the dialog - the values its live displays
 * are computed from. Read from that function's own body so the list cannot quietly disagree with it.
 */
function fieldsTheLivePanelsRead(): string[] {
  const start = dialogsSource.indexOf("export function syncUserPreferencePanels");
  assert(start >= 0, "syncUserPreferencePanels is gone from workspace-dialogs.ts; this guard is stale, not green");
  const end = dialogsSource.indexOf("\nfunction ", start);
  const body = dialogsSource.slice(start, end > start ? end : undefined);
  const read = new Set<string>();
  for (const match of body.matchAll(/field<HTML(?:Select|Input)Element>\("([^"]+)"\)/g)) read.add(match[1]);
  for (const match of body.matchAll(/for \(const name of \[([^\]]+)\]/g)) {
    for (const literal of match[1].split(",")) read.add(literal.trim().replace(/^"|"$/g, ""));
  }
  assert(read.size >= 5, `the live panels read ${read.size} fields; expected the mail panel's five`);
  return [...read].sort();
}

/** The `name` attribute the shipped markup gives a `data-user-pref-field`, straight out of the renderer. */
function renderedNameFor(dataField: string): string | null {
  const pattern = new RegExp(`name="(userPrefs\\.[^"]+)"[^>]*data-user-pref-field="${dataField}"`);
  return pattern.exec(dialogsSource)?.[1] ?? null;
}

test("every control the live preference panels read is routed to the repaint", () => {
  const drivers = fieldsTheLivePanelsRead();
  const unrouted: string[] = [];
  for (const field of drivers) {
    const rendered = renderedNameFor(field);
    assert(rendered, `data-user-pref-field="${field}" is read by the sync but the markup renders no such name`);
    if (!repaintsPreferenceDisplays(rendered)) unrouted.push(`${field} -> ${rendered}`);
  }
  assert.deepEqual(unrouted, [], "a live rule is reachable only at dialog open, which is the ADM-004o defect");
});

test("the route is a name list, not a blanket yes", () => {
  assert.equal(repaintsPreferenceDisplays("formats.durationExample"), true, "the original Time Units repaint must stay routed");
  assert.equal(repaintsPreferenceDisplays("userPrefs.mail.protocol"), true);
  // Controls that paint nothing: a name from another dialog and an unqualified one. If the predicate
  // degenerated to `() => true` this test is the thing that notices.
  assert.equal(repaintsPreferenceDisplays("pageSetup.orientation"), false);
  assert.equal(repaintsPreferenceDisplays("mail.protocol"), false, "the bare data-field name is not the form name");
  assert.equal(repaintsPreferenceDisplays(""), false);
});

test("both preference repaint call sites in the shell are guarded by the shared predicate", () => {
  const lines = shellSource.split("\n");
  const guards: string[] = [];
  lines.forEach((line, index) => {
    if (!line.includes("syncPreferenceSamples(preferenceDialog)")) return;
    // Walk back over the block's first statement to the `if` that admits it.
    let guard = "";
    for (let back = 1; back <= 3; back += 1) {
      const previous = (lines[index - back] ?? "").trim();
      if (previous.startsWith("if (")) {
        guard = previous;
        break;
      }
    }
    assert(guard, `the syncPreferenceSamples call at line ${index + 1} has no guard within three lines above it`);
    guards.push(guard);
  });
  assert.equal(guards.length, 2, `expected the change and input listeners to repaint, found ${guards.length}: ${guards.join(" | ")}`);
  for (const guard of guards) {
    assert(guard.includes("repaintsPreferenceDisplays(target.name)"), `inline prefix test again: ${guard}`);
  }
});

test("the preference route closes the dialog before the render that would reopen it", () => {
  // The second ADM-004o CI finding. `onUserPreferences` writes the register and re-renders the shell, and
  // a render that finds a dialog open re-opens the freshly built node; the submit handler's own close was
  // reaching for a node the render had already replaced. The filter path states this rule at its head, so
  // the preference route is held to it here: close, then store.
  const start = shellSource.indexOf('if (dialogName === "user-preferences") {\n      const read = parseUserPreferencesForm(data);');
  assert(start >= 0, "the user-preferences submit route is not the shape this rule reads");
  const block = shellSource.slice(start, shellSource.indexOf("\n    if (", start + 10));
  const close = block.indexOf("dialog?.close()");
  const store = block.indexOf("onUserPreferences?.(");
  assert(close >= 0 && store >= 0, `the route lost one of its two acts: close ${close} store ${store}`);
  assert(close < store, "the preference route renders before it closes, so OK leaves the dialog standing");
  assert(block.indexOf("return;") < close, "a refusal now closes the dialog it was supposed to leave open");
});

test("the tripwire fires on the regression it exists to catch", () => {
  // The planted mutant is exactly what CI found: the list as it stood before ADM-004o's fix.
  const beforeTheFix = (name: string): boolean => ["formats."].some((prefix) => name.startsWith(prefix));
  const drivers = fieldsTheLivePanelsRead().map((field) => renderedNameFor(field) ?? "");
  assert(drivers.every((name) => name.startsWith("userPrefs.")), drivers.join(", "));
  assert(
    drivers.some((name) => !beforeTheFix(name) && repaintsPreferenceDisplays(name)),
    "the guard would have stayed green on the defect it is guarding",
  );
  // And the mutant of the route itself: a call site reverted to an inline test is detected by the rule above.
  const reverted = shellSource.replace(
    "if (repaintsPreferenceDisplays(target.name)) {",
    'if (target.name.startsWith("formats.")) {',
  );
  assert.notEqual(reverted, shellSource, "the change listener's guard is not the shape this test reads");
  const readGuards = reverted
    .split("\n")
    .map((line, index, all) => (line.includes("syncPreferenceSamples(preferenceDialog)") ? (all.slice(index - 3, index).find((l) => l.trim().startsWith("if (")) ?? "").trim() : ""))
    .filter(Boolean);
  assert(
    readGuards.some((guard) => !guard.includes("repaintsPreferenceDisplays(target.name)")),
    "the inline-prefix mutant slipped past the call-site rule",
  );
});

test("this header's harness anchor still lands on the timeout it quotes", () => {
  // A cite to a line number is the one claim in this file that another unit's edit can falsify: ADM-004o's own
  // `nameDiff` helper pushed the walk down thirteen lines and left this header pointing at a record field, and the
  // The instrument that checks spans cannot see that, because a number the header used to hold still lands on
  // code. So the header is read for its
  // anchor and for the WAIT_TIMEOUT phrase it quotes, and the phrase has to be on the anchored line.
  const header = read("workspace-preference-live-wiring.test.ts");
  const anchor = /adm004o-user-prefs-email-wizard-startup-v26\.mjs:(\d+)/.exec(header);
  assert(anchor, "the header no longer names a harness line, so this rule has nothing to hold it to");
  const quoted = /WAIT_TIMEOUT: ([^`]+)`/.exec(header);
  assert(quoted, "the header no longer quotes the timeout message, so the anchor has nothing to be matched against");
  const harness = readSibling("../e2e/adm004o-user-prefs-email-wizard-startup-v26.mjs").split("\n");
  // The quoted phrase wraps across a docblock line, so it is read back in one line dialect before it is asked
  // of the walk: the block's own ` * ` continuation is typography, not part of the message.
  const phrase = quoted[1].replace(/\n\s*\*\s+/g, " ").replace(/\s+/g, " ").trim();
  const line = harness[Number(anchor[1]) - 1] ?? "";
  assert(line.includes(phrase), `the header anchors line ${anchor[1]}, which reads ${JSON.stringify(line.trim())}`);
  // And it has to be a wait, not a passing mention of the same words.
  const context = harness.slice(Number(anchor[1]) - 4, Number(anchor[1]) - 1).join("\n");
  assert(context.includes("await page.waitFor("), `line ${anchor[1]} is not inside a wait, so the timeout claim is unanchored`);
  // Nothing else in the walk may say the same words: a second copy would let any older number in this header read
  // as live, which is the failure this leg exists to catch. The planted mutant is exactly that drift, and the
  // census has to see it.
  const occurrences = harness.filter((entry) => entry.includes(phrase)).length;
  assert(occurrences === 1, `the quoted phrase is on ${occurrences} harness lines, so a stale anchor could still read as live`);
  const drifted = [...harness];
  drifted.splice(Number(anchor[1]) + 20, 0, `  // and it said: ${phrase}`);
  assert(drifted.filter((entry) => entry.includes(phrase)).length === 2,
    "the planted second copy slipped past the census, so the uniqueness rule is vacuous");
});
