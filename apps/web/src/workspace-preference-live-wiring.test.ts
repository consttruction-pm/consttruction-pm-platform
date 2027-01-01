/**
 * ADM-004o found, in CI, that a live rule can be correct and unreachable at the same time.
 *
 * `syncUserPreferencePanels` disables and clears the SMTP server fields under a protocol that names no
 * server, moves the port's placeholder with the Security value, and prints what OK would store. It was
 * right on every one of those at dialog open. It never ran again after that: the only path into it is
 * `syncPreferenceSamples`, and `bindHost`'s change and input listeners reached that path for controls
 * named `formats.*` - the tabs that existed when the repaint was written. The mail and application
 * controls are named `userPrefs.*`, so the panel froze at its opening state the moment the walk typed
 * into it, and `adm004o-user-prefs-email-wizard-startup-v26.mjs:808` timed out waiting for server fields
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
 *
 * The same split has a second instance on the other side of the record. The Calculations tab's Retain
 * lag box is a stored value whose one consumer is the Edit > Dissolve dispatch, three files away from
 * the panel that renders it: the register could own the field, the dialog could render it, the parse
 * could read it, and the command would still send `retain_lag: false` forever. Nothing in a test of the
 * register alone can see that gap, so a rule below follows that one name from the shipped markup to the
 * request the press actually builds.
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

test("the OK repaint publishes the live workspace, not the snapshot the dialog opened with", () => {
  // TB-FUNC-02f, found by the Dissolve witness refusing a row it had just selected. The shell keeps the
  // `onUserPreferences` callback from the render that opened the dialog, so OK re-published that render's
  // `state`: any row selected while the dialog was open, and any click that won the race with this repaint,
  // was painted back to unselected. Measured in the served preview - selecting A190 immediately after OK
  // printed aria-selected="true" and no selection 300 ms later, with nothing failing and no request in
  // between. The background reads already repaint from `currentWorkspaceState` (main.ts's own comment at
  // the layout-revision sites states why); a dialog's OK is the same kind of repaint, so it is held to the
  // same rule here. Selection is not cosmetic in this window: eight toolbar commands answer to
  // `selectedActivityId`, so the stale repaint made a qualifying row look refused.
  const mainSource = read("main.ts");
  const start = mainSource.indexOf("onUserPreferences: (preferences) => {");
  assert(start >= 0, "the User Preferences OK handler is gone from main.ts; this guard is stale, not green");
  const block = mainSource.slice(start, mainSource.indexOf("\n      },", start));
  const live = "renderAppPreservingDrafts(container, currentWorkspaceState ?? state, persistence);";
  const stale = "renderAppPreservingDrafts(container, state, persistence);";
  assert(block.includes(live), `OK repaints something other than the live state: ${block.trim().slice(0, 240)}`);
  assert(!block.includes(stale), "OK repaints the captured snapshot again, so a row selected while the dialog was open is lost");
  // The write still happens, and still only for a signed-in account: the guard this repaint sits under is
  // not something a fix for the selection may quietly widen.
  assert(block.indexOf("if (!activeWorkspaceUserId) return;") < block.indexOf(live), "the repaint stopped sitting behind the account guard");
  assert(block.indexOf("writeUserPreferences(activeWorkspaceUserId, preferences);") < block.indexOf(live),
    "the repaint now runs before the record is stored, so OK paints a register it has not written");

  const mutant = block.replace(live, stale);
  assert.notEqual(mutant, block, "the OK repaint is not the shape this mutant is planted into");
  assert(!mutant.includes(live), "the planted mutant left a second live repaint behind, so the rule above would still pass");
});

test("the layout write's own paint carries the selection made while it was in flight", () => {
  // TB-FUNC-02f's second half, and the one that actually reproduced in the served preview. `commitLayout`
  // awaits `persistence.save` - measured at 1.4 s for `/p6/layouts/project/activity` - and then paints. The
  // state it paints was read before that await, so a row clicked during the round trip was painted back to
  // unselected by the write's own success path. The primitives instrument of the leg-13 rehearsal named it:
  // `renderMainWorkspace` replacing `div.workspace`, called from `commitLayout` under `publishPreference`,
  // while a row still carried the selection. Same split as the OK repaint above: every function on the path
  // is correct and only the state handed to the last paint is wrong.
  const mainSource = read("main.ts");
  const start = mainSource.indexOf("const commitLayout = async (next: WorkspaceState)");
  assert(start >= 0, "commitLayout is not the shape this rule reads; the guard is stale, not green");
  const block = mainSource.slice(start, mainSource.indexOf("\n  const saveCurrentLayout", start));
  const live = "carryActivitySelection(setP6Presentation(next, next.p6FieldRegistry, saved), currentWorkspaceState ?? next),";
  const stale = "renderApp(container, setP6Presentation(next, next.p6FieldRegistry, saved), persistence);";
  const paint = block.indexOf(live);
  assert(paint >= 0, `the success paint does not carry the live selection: ${block.slice(block.indexOf("renderApp"), block.indexOf("renderApp") + 300)}`);
  assert(!block.includes(stale), "the success paint is back to the pre-write snapshot, so a click during the layout POST is lost");
  // The write itself still happens, and still before the paint: carrying a selection is not a licence to
  // repaint a layout that was never stored.
  const save = block.indexOf("const saved = await persistence.save(");
  assert(save >= 0 && save < paint, "the paint no longer follows the stored layout it claims to publish");

  const mutant = block.replace(live, "setP6Presentation(next, next.p6FieldRegistry, saved),");
  assert.notEqual(mutant, block, "the success paint is not the shape this mutant is planted into");
  assert(!mutant.includes(live), "a second live paint is left behind, so the rule above would still pass");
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

test("the Retain lag box is routed from the panel to the request the dissolve press sends", () => {
  // The Calculations tab's only box. A stored preference is a claim until something reads it, and
  // this one's consumer sits behind the Edit > Dissolve dispatch, which hands the whole route to
  // `runShellDissolve` in activity-dissolve-command.ts: the register could own the field, the panel
  // could render it, the parse could read it, and the command would still send
  // `retain_lag: false` forever. So the route is asserted the way the mail route above is - by
  // following one name through every file that has to agree about it.
  const name = renderedNameFor("calculations.retainLag");
  assert.equal(name, "userPrefs.calculations.retainLag", "the box the panel renders is not the field the register owns");

  // The dispatch: it reads the account's choice and hands it to the command, which is the only
  // thing that can turn a stored value into a request.
  const mainSource = read("main.ts");
  const start = mainSource.indexOf('case "edit.dissolve":');
  assert(start >= 0, "the dissolve dispatch is not the shape this rule reads");
  const block = mainSource.slice(start, mainSource.indexOf("return;", start) + "return;".length);
  assert(block.includes("runShellDissolve({"), "the dispatch no longer runs the command this rule follows");
  assert(block.indexOf("retainLag: retainLagForDissolve(currentUserPreferences())") >= 0,
    "the dispatch never reads the account's Calculations choice");
  assert(!/retainLag:\s*false/.test(block), "a hard-coded false is back in the dispatch");

  // The command: the host field, the value the preview is built from, and the request the server
  // reads. A choice that stops at any of the three is a preference the product only displays.
  const commandSource = read("activity-dissolve-command.ts");
  assert(/retainLag\?: boolean;/.test(commandSource), "the host contract dropped the field the dispatch passes");
  assert(commandSource.indexOf("retainLag: host.retainLag === true,") >= 0,
    "runShellDissolve no longer forwards the choice it is handed");
  const normalised = commandSource.indexOf("const retainLag = deps.retainLag === true;");
  assert(normalised >= 0, "the builder no longer reads the choice off the deps it is given");
  const plan = commandSource.indexOf("dissolvePlan(activityId, deps.relationships, { retainLag })");
  const request = commandSource.indexOf("activityDissolveRequest({");
  assert(plan >= 0, "the confirmation no longer states the lag the preference chooses, so the preview can promise a rejoin the write does not perform");
  assert(request >= 0, "the command no longer builds its request where this rule can see it");
  assert(/retainLag,/.test(commandSource.slice(request, request + 400)), "the request is built without the preference");
  assert(normalised < plan && normalised < request, "the choice is read after the values that use it");

  // The mutants this rule exists for. First, the dispatch reads the box and the command never
  // learns about it - the same split ADM-004o found between a live rule and the listener that was
  // supposed to reach it. Second, the preview keeps the choice while the request drops it.
  const dropped = block.replace(", retainLag: retainLagForDissolve(currentUserPreferences())", "");
  assert.notEqual(dropped, block, "the dispatch is not the shape this mutant is planted into");
  assert(!/retainLag/.test(dropped), "the dispatch mutant still passes, so the read rule is vacuous");
  const forgotForward = commandSource.replace("retainLag: host.retainLag === true,", "retainLagIgnored: true,");
  assert.notEqual(forgotForward, commandSource, "the forwarding line is not the shape this mutant is planted into");
  assert(forgotForward.indexOf("retainLag: host.retainLag === true,") < 0,
    "the forwarding mutant still passes, so the forwarding rule is vacuous");
  const requestCall = commandSource.slice(request, request + 400);
  const forgotten = requestCall.replace("    retainLag,\n  });", "  });");
  assert.notEqual(forgotten, requestCall, "the request is not the shape this mutant is planted into");
  assert(!/retainLag,/.test(forgotten), "the planted mutant still passes, so the request rule is vacuous");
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
