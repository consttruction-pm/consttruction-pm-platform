/**
 * ENG-KEY-K023 - the shell half of Edit > Dissolve, run without a browser.
 *
 * The server contract is measured in tests/test_dissolve_routes.py and
 * tests/test_dissolve_production_composition.py; what this suite owns is the order the window
 * performs it in: Help's precondition before the dialog, the dialog before any revision is armed,
 * the armed key and revision replayed on a retry, the refresh after a committed write, and the
 * wording of every refusal. `p6_activity_operations.py:885-897` is why the replayed body has to be
 * the armed one - it hashes `expected_revisions` into the key - and the retry leg below fails if the
 * client drifts away from that.
 */
import assert from "node:assert/strict";
import test from "node:test";

import {
  ACTIVITY_DISSOLVE_CONTRACT_VERSION,
  dissolvePlan,
  isDissolveOutcomeUncertain,
  type ActivityDissolveResult,
} from "./activity-dissolve.js";
import {
  ActivityDissolveJournal,
  dissolveConfirmation,
  dissolveErrorNotice,
  dissolveReceiptNotice,
  dissolveRowRefusal,
  runActivityDissolve,
  runShellDissolve,
  type DissolveCommandDeps,
} from "./activity-dissolve-command.js";
import type { ApiResult, ApiTransport, ClientError } from "./client.js";
import {
  createWorkspaceState,
  withActivities,
  withRelationships,
  type WorkspaceRelationshipRow,
  type WorkspaceState,
} from "./workspace-model.js";

function link(
  predecessorId: string,
  successorId: string,
  type: WorkspaceRelationshipRow["type"],
  lagValue = "0",
  lagUnit = "d",
): WorkspaceRelationshipRow {
  return {
    id: `${predecessorId}>${successorId}`,
    predecessorId,
    successorId,
    type,
    lagValue,
    lagUnit,
    recordRevision: 1,
  };
}

/** A -FS-> B -FF(lag 2d)-> C: dissolving B rejoins A to C. */
const CHAIN = [link("A", "B", "FS"), link("B", "C", "FF", "2")];

/** A key factory that names each key it hands out, so a replay is observable. */
function keyed(prefix: string) {
  let taken = 0;
  return {
    next: () => `${prefix}-${++taken}`,
    calls: () => taken,
  };
}

function receipt(overrides: Partial<ActivityDissolveResult> = {}): ActivityDissolveResult {
  return {
    kind: "activity_dissolve",
    activity_id: "B",
    created_relationships: ["REL-DISSOLVE-A>AB>B>REL"],
    removed_relationships: ["A>B", "B>C"],
    created_links: [
      { predecessor_id: "A", successor_id: "C", relationship_type: "FF", lag_value: "0", lag_unit: "d" },
    ],
    retain_lag: false,
    project_revision: 9,
    contract_version: ACTIVITY_DISSOLVE_CONTRACT_VERSION,
    ...overrides,
  };
}

type Sent = { path: string; request: Record<string, unknown>; key: string };

function harness(overrides: Partial<DissolveCommandDeps> = {}, options: { accepts?: boolean } = {}) {
  const accepts = options.accepts !== false;
  const sends: Sent[] = [];
  const notices: { message: string; kind: "ok" | "error" }[] = [];
  const confirmations: string[] = [];
  let refreshes = 0;
  let outcome: ApiResult<ActivityDissolveResult> = { ok: true, data: receipt() };
  const deps: DissolveCommandDeps = {
    projectId: "PRJ RPS/01",
    activityIds: ["B"],
    relationships: CHAIN,
    loadExpectedRevision: async () => 4,
    send: async (path, request, key) => {
      sends.push({ path, request: request as unknown as Record<string, unknown>, key });
      return outcome;
    },
    confirm: (message) => {
      confirmations.push(message);
      return accepts;
    },
    notify: (message, kind) => {
      notices.push({ message, kind });
    },
    translate: (text) => text.en,
    afterDissolve: async () => {
      refreshes += 1;
    },
    ...overrides,
  };
  return {
    deps,
    sends,
    notices,
    confirmations,
    refreshed: () => refreshes,
    refuse: (error: ClientError) => {
      outcome = { ok: false, error };
    },
  };
}

const refusal = (code: string, detail: Record<string, unknown> = {}): ClientError => ({
  code,
  retryable: false,
  message_key: `error.dissolve.${code.toLowerCase()}`,
  available_actions: [],
  details: { detail },
});

/** The pending write's identity, without the key and revision the journal also remembers. */
function armed(journal: ActivityDissolveJournal) {
  const peeked = journal.peek();
  return peeked && { projectId: peeked.projectId, activityId: peeked.activityId, retainLag: peeked.retainLag };
}

test("the dissolve flow arms a key, sends the contract body and reads the receipt back", async () => {
  const run = harness();
  const journal = new ActivityDissolveJournal(keyed("K1").next);
  const outcome = await runActivityDissolve(run.deps, journal);
  assert.equal(outcome, "dissolved");
  assert.equal(run.sends.length, 1, "one write per accepted command");
  // The canonical project-scoped path, with both ids escaped.
  assert.equal(run.sends[0].path, "/api/projects/PRJ%20RPS%2F01/p6/activities/B/dissolve");
  assert.deepEqual(run.sends[0].request, {
    contract_version: ACTIVITY_DISSOLVE_CONTRACT_VERSION,
    expected_revision: 4,
    idempotency_key: "K1-1",
    retain_lag: false,
  });
  assert.equal(run.sends[0].key, "K1-1", "the same key goes out as the request's Idempotency-Key");
  assert.equal(run.refreshed(), 1, "the rewired rows have to be re-read for the pair to show");
  assert.deepEqual(run.notices, [{ kind: "ok", message: "Dissolved B; 1 link(s) joined: A→C FF." }]);
  assert.equal(journal.peek(), null, "a settled write releases its key");
});

test("the command asks Help's question before it touches the schedule", async () => {
  const run = harness({}, { accepts: false });
  const keys = keyed("K2");
  const journal = new ActivityDissolveJournal(keys.next);
  assert.equal(await runActivityDissolve(run.deps, journal), "cancelled");
  assert.equal(run.confirmations.length, 1, "the operator sees what will be joined before it happens");
  assert.match(run.confirmations[0], /Dissolve B\? 1 predecessor\(s\) and 1 successor\(s\) rejoin as A → C \(FF\)\./);
  assert.match(run.confirmations[0], /2 links are removed/);
  assert.match(run.confirmations[0], /Lag is dropped, as Help defaults\./);
  assert.equal(run.sends.length, 0, "a cancelled command sends nothing");
  assert.equal(run.notices.length, 0);
  assert.equal(keys.calls(), 0, "a refusal before the dialog never consumes a key");
  assert.equal(journal.peek(), null, "nothing was armed, so nothing is left pending");
});

test("retaining lag states the summed link in the dialog instead of dropping it", async () => {
  const run = harness({ retainLag: true });
  await runActivityDissolve(run.deps, new ActivityDissolveJournal(keyed("K3").next));
  assert.match(
    run.confirmations[0],
    /A → C \(FF, lag 2d\)/,
    "pages.txt:11328-11331 - the predecessor's 0d plus the successor's 2d, in the arrow badge's own unit",
  );
  assert.match(
    run.confirmations[0],
    /Retain lag is marked on the Calculations tab of your User Preferences/,
    "the summed lag is credited to the box that produces it, not left as an unexplained number",
  );
  assert.equal(run.sends[0].request.retain_lag, true);
});

test("the lag rule is spoken from the preference, not inferred from the lag it can see", () => {
  // The defect the served witness caught: deriving the sentence from `created` cannot tell a
  // retained 0d (0d + 0d) from a dropped one, so a marked account dissolved a zero-lag pair and was
  // told the lag had been dropped. Both readings of a zero sum are asserted, from the same rows.
  const rows = [link("A", "B", "SF"), link("B", "C", "FF")];
  const marked = dissolveConfirmation("B", dissolvePlan("B", rows, { retainLag: true }));
  const unmarked = dissolveConfirmation("B", dissolvePlan("B", rows));
  for (const [text, rule] of [[marked.en, true], [unmarked.en, false]] as [string, boolean][]) {
    // SF on the left half + FF on the right half is SF, and both halves carry 0d, so the rejoin is
    // the same pair with the same zero lag whichever way the box is set.
    assert.match(text, /rejoin as A → C \(SF\)\./, "a zero sum carries no lag clause either way");
    assert.equal(/Retain lag is marked on the Calculations tab/.test(text), rule,
      `the confirmation speaks the wrong rule for retainLag=${rule}: ${text}`);
    assert.equal(/Lag is dropped/.test(text), !rule, `both sentences are printed at once: ${text}`);
    assert(!/lag [1-9]/.test(text), `the preview promises a lag the write will not carry: ${text}`);
  }
  assert.match(marked.fa, /«حفظ تأخیر» در زبانهٔ محاسبات/, "the persian line loses the rule with the english one");
  assert.match(unmarked.fa, /فاصله حذف می‌شود/);
});

test("the dialog speaks both languages with their own list separator", () => {
  // A-B SF, B-C FF(2d), B-D FS(1d) under Retain lag: A→C SF 2d and A→D SS 1d.
  const rows = [link("A", "B", "SF"), link("B", "C", "FF", "2"), link("B", "D", "FS", "1")];
  const text = dissolveConfirmation("B", dissolvePlan("B", rows, { retainLag: true }));
  assert.match(text.en, /1 predecessor\(s\) and 2 successor\(s\) rejoin as A → C \(SF, lag 2d\), A → D \(SS, lag 1d\)\./);
  assert.match(text.en, /Retain lag is marked on the Calculations tab of your User Preferences/);
  assert.match(text.fa, /به‌صورت A → C \(SF، تأخیر 2d\)، A → D \(SS، تأخیر 1d\) وصل می‌شوند/);
  assert.match(text.fa, /پس تأخیر رابطهٔ پیشین و پسین با هم جمع و به رابطهٔ تازه منتقل می‌شود/);
  assert.match(text.fa, /3 پیوند حذف می‌شود/);
  const receiptText = dissolveReceiptNotice("B", receipt({
    retain_lag: true,
    created_links: [
      { predecessor_id: "A", successor_id: "C", relationship_type: "SF", lag_value: "2", lag_unit: "d" },
      { predecessor_id: "A", successor_id: "D", relationship_type: "SS", lag_value: "1", lag_unit: "d" },
    ],
  }));
  assert.match(receiptText.fa, /وصل شد: A→C SF 2d، A→D SS 1d\./);
  assert.match(receiptText.en, /joined: A→C SF 2d, A→D SS 1d\./);
});

test("Help's precondition stops the command before the dialog and the transport", async () => {
  // pages.txt:11287-11288: one half of the link is not a dissolve - and the operator is told which
  // half, rather than being shown a dialog about a write that cannot happen.
  const noPredecessor = harness({ activityIds: ["B"], relationships: [link("B", "C", "FS")] });
  assert.equal(await runActivityDissolve(noPredecessor.deps), "row-refused");
  assert.equal(noPredecessor.confirmations.length, 0);
  assert.equal(noPredecessor.sends.length, 0);
  assert.match(noPredecessor.notices[0]?.message ?? "", /needs an activity with a predecessor/);
  assert.equal(noPredecessor.notices[0]?.kind, "error");

  const noSuccessor = harness({ activityIds: ["B"], relationships: [link("A", "B", "FS")] });
  assert.equal(await runActivityDissolve(noSuccessor.deps), "row-refused");
  assert.match(noSuccessor.notices[0]?.message ?? "", /needs an activity with a successor/);
  assert.doesNotMatch(noSuccessor.notices[0]?.message ?? "", /predecessor; this row/);
});

test("the command takes exactly one row and says so when it does not", async () => {
  const none = harness({ activityIds: [] });
  assert.equal(await runActivityDissolve(none.deps), "no-activity");
  assert.match(none.notices[0]?.message ?? "", /needs one activity row/);

  const blank = harness({ activityIds: [""] });
  assert.equal(await runActivityDissolve(blank.deps), "no-activity");

  const many = harness({ activityIds: ["A", "B", "C"] });
  assert.equal(await runActivityDissolve(many.deps), "one-activity");
  assert.match(many.notices[0]?.message ?? "", /3 rows are selected/);
  assert.equal(many.sends.length, 0);
});

test("a row the loaded data no longer carries is never sent", async () => {
  for (const revision of [undefined, 0, -1, Number.NaN]) {
    const run = harness({ loadExpectedRevision: async () => revision });
    const journal = new ActivityDissolveJournal(keyed("K5").next);
    assert.equal(await runActivityDissolve(run.deps, journal), "no-revision", String(revision));
    assert.equal(run.sends.length, 0, `${String(revision)} is not a usable optimistic lock`);
    assert.match(run.notices[0]?.message ?? "", /no longer in the loaded rows/);
    assert.equal(journal.peek(), null);
  }
});

test("a lost send keeps its key and replays the armed revision", async () => {
  const keys = keyed("K6");
  const journal = new ActivityDissolveJournal(keys.next);
  const first = harness();
  first.refuse({ ...refusal("INTERNAL_ERROR"), retryable: true });
  // The door marks a 5xx answer retryable, so whether the write committed is still unknown.
  assert.equal(await runActivityDissolve(first.deps, journal), "refused");
  assert.deepEqual(armed(journal), { projectId: "PRJ RPS/01", activityId: "B", retainLag: false });
  assert.equal(first.sends[0].request.expected_revision, 4);

  // The table has moved on since (revision 7), but the retry is the *same request*: the operation
  // store hashes expected_revisions into the key, so a fresh revision under the old key would come
  // back as a reused key instead of the committed receipt.
  const second = harness({ loadExpectedRevision: async () => 7 });
  assert.equal(await runActivityDissolve(second.deps, journal), "dissolved");
  assert.equal(second.sends[0].key, "K6-1", "the pending key is replayed, not regenerated");
  assert.equal(second.sends[0].request.expected_revision, 4, "the armed revision travels with the armed key");
  assert.equal(keys.calls(), 1, "the retry asked for no new key");
  assert.equal(journal.peek(), null, "the replay settled the write");
});

test("a lost transport keeps the armed write, and a different row abandons it", async () => {
  const keys = keyed("K7");
  const journal = new ActivityDissolveJournal(keys.next);
  const lost = harness();
  lost.refuse({ ...refusal("NETWORK_ERROR"), retryable: false });
  assert.equal(isDissolveOutcomeUncertain(refusal("NETWORK_ERROR")), true, "client.ts names this without reaching the route");
  assert.equal(await runActivityDissolve(lost.deps, journal), "refused");
  assert.deepEqual(armed(journal), { projectId: "PRJ RPS/01", activityId: "B", retainLag: false });
  // Same project, other row: replaying B's key for A would report the wrong activity's receipt.
  const other = harness({ activityIds: ["A"], relationships: [link("Z", "A", "FS"), link("A", "B", "FS")] });
  assert.equal(await runActivityDissolve(other.deps, journal), "dissolved");
  assert.equal(other.sends[0].key, "K7-2");
  assert.equal(keys.calls(), 2);
});

test("a definitive refusal settles the key so the next attempt is a new write", async () => {
  const keys = keyed("K8");
  const journal = new ActivityDissolveJournal(keys.next);
  const run = harness();
  run.refuse(refusal("P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"));
  assert.equal(await runActivityDissolve(run.deps, journal), "refused");
  assert.equal(journal.peek(), null, "the data decided this; replaying the key would only replay the refusal");
  const again = harness();
  assert.equal(await runActivityDissolve(again.deps, journal), "dissolved");
  assert.equal(again.sends[0].key, "K8-2", "a settled refusal cannot chain onto the next write");
});

test("only a retryable answer leaves the outcome uncertain", () => {
  // dissolve_routes.py sets retryable exactly when the status is 500 or above, and client.ts names
  // its own transport failures without ever reaching the route.
  assert.equal(isDissolveOutcomeUncertain({ ...refusal("INTERNAL_ERROR"), retryable: true }), true);
  assert.equal(isDissolveOutcomeUncertain(refusal("NETWORK_ERROR")), true);
  assert.equal(isDissolveOutcomeUncertain(refusal("NETWORK_TIMEOUT")), true);
  for (const code of [
    "P6_REVISION_CONFLICT",
    "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS",
    "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH",
    "PRIVILEGE_DENIED",
    "DISSOLVE_NOT_AUTHORIZED",
    "METHOD_NOT_ALLOWED",
  ]) {
    assert.equal(isDissolveOutcomeUncertain(refusal(code)), false, code);
  }
});

test("the receipt notice reads back the links the server says it joined", () => {
  assert.equal(dissolveReceiptNotice("B", receipt()).en, "Dissolved B; 1 link(s) joined: A→C FF.");
  const lagged = dissolveReceiptNotice("B", receipt({
    retain_lag: true,
    created_links: [
      { predecessor_id: "A", successor_id: "C", relationship_type: "FS", lag_value: "5", lag_unit: "d" },
      { predecessor_id: "A", successor_id: "D", relationship_type: "SS", lag_value: "0", lag_unit: "d" },
    ],
  }));
  assert.equal(lagged.en, "Dissolved B; 2 link(s) joined: A→C FS 5d, A→D SS.");
  assert.match(lagged.fa, /^B منحل شد؛ 2 پیوند وصل شد: A→C FS 5d، A→D SS\./);
  // A receipt with no links to show still reports the count rather than an empty sentence.
  assert.match(dissolveReceiptNotice("B", receipt({ created_links: [] })).en, /0 link\(s\) joined/);
});

test("a privilege refusal names the box that spoke, from the server's own detail", () => {
  // The measured envelope: dissolve_routes.py:365 hands denial_detail() to the body as-is, so
  // privilege_label and help_page sit at the top of `details` (privilege_gates.py:210-220).
  const denied = dissolveErrorNotice({
    ...refusal("PRIVILEGE_DENIED"),
    details: {
      privilege: "project.delete_activities",
      privilege_label: "Delete Activities",
      scope: "project",
      route: "DELETE /api/projects/<id>/p6/activities/<activity>",
      help_document: "G57530-01",
      help_page: 72,
      v26_help_document: "G57535-02",
      v26_page: 492,
      reason: "profile-denied",
    },
  });
  assert.equal(
    denied.en,
    'Your role is not granted "Delete Activities" (Help p.72), so CUBI did not run Dissolve.',
  );
  // With no label the sentence still names the act, and never invents a page number.
  assert.match(dissolveErrorNotice(refusal("PRIVILEGE_DENIED")).en, /not granted "the activity relationship edits"/);
  assert.doesNotMatch(dissolveErrorNotice(refusal("PRIVILEGE_DENIED")).en, /Help p\./);
});

test("the mixed-unit refusal names both units the server reported", () => {
  // An engine refusal nests its payload: dissolve_routes.py:409 answers `{"detail": {...}}`, which is
  // what tests/test_dissolve_routes.py:631 measures for exactly this code.
  const mismatch = dissolveErrorNotice({
    ...refusal("P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH"),
    details: { detail: { predecessor_lag_unit: "working-day", successor_lag_unit: "working-hour" } },
  });
  assert.match(mismatch.en, /cannot add working-day to working-hour/);
  assert.match(mismatch.en, /dissolve without retaining lag/);
  assert.match(
    dissolveErrorNotice(refusal("P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH")).en,
    /the predecessor's unit/,
    "a detail-less answer still explains the rule",
  );
});

test("every other code stays traceable instead of paraphrasing the server", () => {
  for (const code of [
    "P6_ACTIVITY_NOT_FOUND",
    "P6_IDEMPOTENCY_KEY_IN_PROGRESS",
    "P6_ACTIVITY_DISSOLVE_DELETE_REFUSED",
    "P6_ACTIVITY_DISSOLVE_BLOCKED_DEPENDENCIES",
    "P6_ACTIVITY_DISSOLVE_CONFIRMATION_REQUIRED",
    "CROSS_SCOPE_ACCESS",
    "SESSION_REQUIRED",
    "MODULE_ACCESS_DENIED",
    "AUTHORIZATION_DENIED",
    "SOMETHING_NEW",
  ]) {
    const notice = dissolveErrorNotice(refusal(code));
    assert.ok(notice.en.length > 20, `${code} english`);
    assert.ok(notice.fa.length > 10, `${code} persian`);
    assert.doesNotMatch(notice.en, /undefined|NaN|\[object/, code);
  }
  // An unlisted code keeps the stable identifier so a screenshot stays traceable.
  assert.equal(dissolveErrorNotice(refusal("SOMETHING_NEW")).en, "Dissolve failed (SOMETHING_NEW).");
  assert.equal(dissolveErrorNotice(refusal("SOMETHING_NEW")).fa, "انحلال ناموفق بود (SOMETHING_NEW).");
  assert.match(dissolveErrorNotice(refusal("P6_ACTIVITY_DISSOLVE_DELETE_REFUSED")).en, /delete was refused/);
  assert.match(dissolveErrorNotice(refusal("P6_REVISION_CONFLICT")).en, /Refresh the table and dissolve again/);
});

test("dissolveRowRefusal words each of Help's three refusals", () => {
  assert.match(dissolveRowRefusal("NO_ACTIVITY").en, /needs one activity row/);
  assert.match(dissolveRowRefusal("NO_PREDECESSOR").en, /with a predecessor/);
  assert.match(dissolveRowRefusal("NO_SUCCESSOR").en, /with a successor/);
});

function shellState(): WorkspaceState {
  let state = createWorkspaceState({ tenant_id: "T-1", project_id: "P-9", revision: 3 }, "en");
  state = withActivities(state, [
    { id: "A", wbsId: "W-1", code: "A", name: "Al", cells: {} },
    { id: "B", wbsId: "W-1", code: "B", name: "Be", cells: {} },
    { id: "C", wbsId: "W-1", code: "C", name: "Ci", cells: {} },
  ]);
  state = withRelationships(state, CHAIN);
  return { ...state, selectedActivityId: "B", selectedWbsId: "W-1" };
}

/** A transport that records what the window actually handed the API layer. */
function recordingTransport(result: ApiResult<ActivityDissolveResult>) {
  const calls: { path: string; context: unknown; key: string | undefined; request: Record<string, unknown> }[] = [];
  const transport = {
    get: async () => ({ ok: true, data: undefined }) as ApiResult<unknown>,
    post: async <TResponse>(
      path: string,
      request: unknown,
      context: unknown,
      idempotencyKey?: string,
    ): Promise<ApiResult<TResponse>> => {
      calls.push({ path, context, key: idempotencyKey, request: request as Record<string, unknown> });
      return result as unknown as ApiResult<TResponse>;
    },
  } as unknown as ApiTransport;
  return { transport, calls };
}

test("the window sends with its own session scope and never with a body-named project", async () => {
  const state = shellState();
  const { transport, calls } = recordingTransport({ ok: true, data: receipt() });
  const notices: { message: string; kind: "ok" | "error" }[] = [];
  const refreshes: (string | null)[] = [];
  const outcome = await runShellDissolve({
    state,
    activityIds: [state.selectedActivityId ?? ""],
    transport,
    loadRevisions: async () => ({ B: 6 }),
    notice: (message, kind) => {
      notices.push({ message, kind });
    },
    message: (en) => en,
    refresh: async (selectedWbsId) => {
      refreshes.push(selectedWbsId);
    },
  });
  assert.equal(outcome, "dissolved");
  assert.equal(calls.length, 1);
  // Scope travels on the session the transport carries; the body has no project or tenant field for
  // a caller to steer, which is what the door's session-sourced scope is built on.
  assert.deepEqual(calls[0].context, state.context);
  assert.equal(calls[0].path, "/api/projects/P-9/p6/activities/B/dissolve");
  assert.deepEqual(Object.keys(calls[0].request).sort(), ["contract_version", "expected_revision", "idempotency_key", "retain_lag"]);
  assert.deepEqual(calls[0].request, {
    contract_version: ACTIVITY_DISSOLVE_CONTRACT_VERSION,
    expected_revision: 6,
    idempotency_key: calls[0].key,
    retain_lag: false,
  });
  assert.ok((calls[0].key ?? "").length > 8, "a real Idempotency-Key, not the row id");
  assert.deepEqual(refreshes, ["W-1"], "the table is re-read at the band that was open");
  assert.deepEqual(notices, [{ kind: "ok", message: "Dissolved B; 1 link(s) joined: A→C FF." }]);
});

test("the shell's Retain lag choice is the flag the server reads", async () => {
  // The Calculations tab of User Preferences is the only place this changes
  // (pages.txt:29500-29503), and main.ts reads it per press. Both directions are asserted
  // because a command that ignored the flag would still dissolve a row and pass everything
  // else: only the lag on the rejoined arrow tells the two states apart.
  const marked = recordingTransport({ ok: true, data: receipt() });
  const cleared = recordingTransport({ ok: true, data: receipt() });
  const host = (transport: ApiTransport, retainLag?: boolean) => ({
    state: shellState(),
    activityIds: ["B"],
    transport,
    loadRevisions: async () => ({ B: 6 }),
    notice: () => {},
    message: (en: string) => en,
    refresh: async () => {},
    retainLag,
  });
  assert.equal(await runShellDissolve(host(marked.transport, true)), "dissolved");
  assert.equal(await runShellDissolve(host(cleared.transport, false)), "dissolved");
  assert.equal(marked.calls[0].request.retain_lag, true);
  assert.equal(cleared.calls[0].request.retain_lag, false);
});

test("a committed dissolve with a failed re-read reports the staleness", async () => {
  const { transport } = recordingTransport({ ok: true, data: receipt() });
  const notices: { message: string; kind: "ok" | "error" }[] = [];
  const outcome = await runShellDissolve({
    state: shellState(),
    activityIds: ["B"],
    transport,
    loadRevisions: async () => ({ B: 6 }),
    notice: (message, kind) => {
      notices.push({ message, kind });
    },
    message: (en) => en,
    refresh: async () => {
      // main.ts's refreshWorkspaceAfterWbsMutation throws when the re-read fails (main.ts:2909).
      throw new Error("workspace re-read refused");
    },
  });
  assert.equal(outcome, "dissolved", "the write committed; a stale table is not a failed write");
  assert.deepEqual(notices.map((entry) => entry.kind), ["error", "ok"]);
  assert.match(notices[0]?.message ?? "", /could not be re-read/);
  assert.match(notices[1]?.message ?? "", /Dissolved B; 1 link\(s\) joined/);
});

test("a refused write refreshes nothing and leaves the row alone", async () => {
  const { transport, calls } = recordingTransport({ ok: false, error: refusal("P6_ACTIVITY_NOT_FOUND") });
  const notices: { message: string; kind: "ok" | "error" }[] = [];
  let refreshed = 0;
  const outcome = await runShellDissolve({
    state: shellState(),
    activityIds: ["B"],
    transport,
    loadRevisions: async () => ({ B: 6 }),
    notice: (message, kind) => {
      notices.push({ message, kind });
    },
    message: (en) => en,
    refresh: async () => {
      refreshed += 1;
    },
  });
  assert.equal(outcome, "refused");
  assert.equal(calls.length, 1);
  assert.equal(refreshed, 0, "a refusal changes no rows, so there is nothing to re-read");
  assert.deepEqual(notices.map((entry) => entry.kind), ["error"]);
  assert.match(notices[0]?.message ?? "", /no longer exists in this project/);
});

test("a row that left the loaded activity list is refused without a send", async () => {
  const { transport, calls } = recordingTransport({ ok: true, data: receipt() });
  const notices: string[] = [];
  const outcome = await runShellDissolve({
    state: shellState(),
    activityIds: ["B"],
    transport,
    // The revision read reports a vanished row by throwing, the way main.ts's read does.
    loadRevisions: async () => {
      throw new Error("activity not in the loaded project");
    },
    notice: (message) => {
      notices.push(message);
    },
    message: (en) => en,
    refresh: async () => undefined,
  });
  assert.equal(outcome, "no-revision");
  assert.equal(calls.length, 0, "nothing is sent for a row the session cannot name a revision for");
  assert.match(notices.join(" "), /no longer in the loaded rows/);
});

test("the confirmation text carries the plan the server is measured against", () => {
  // A-B SF, B-C FF, B-D FS: dissolving B gives A-C SF and A-D SS (pages.txt:11312-11321), which is
  // the same pairing tests/test_activity_dissolve_api.py asserts the engine writes.
  const rows = [link("A", "B", "SF"), link("B", "C", "FF"), link("B", "D", "FS")];
  const text = dissolveConfirmation("B", dissolvePlan("B", rows)).en;
  assert.match(text, /1 predecessor\(s\) and 2 successor\(s\) rejoin as A → C \(SF\), A → D \(SS\)\./);
  assert.match(text, /3 links are removed/);
  assert.match(text, /Lag is dropped, as Help defaults\./);
});

test("the journal holds one pending write and matches it by identity", () => {
  const keys = keyed("J");
  const journal = new ActivityDissolveJournal(keys.next);
  const first = journal.begin({ projectId: "P", activityId: "B", retainLag: false, expectedRevision: 4 });
  assert.equal(first.key, "J-1");
  assert.deepEqual(
    journal.begin({ projectId: "P", activityId: "B", retainLag: false, expectedRevision: 9 }),
    first,
    "the same row and flag replay the armed write, revision included",
  );
  assert.equal(keys.calls(), 1);
  // A different flag is a different write, so it cannot inherit the pending key.
  assert.notEqual(journal.begin({ projectId: "P", activityId: "B", retainLag: true, expectedRevision: 4 }).key, "J-1");
  assert.equal(keys.calls(), 2);
  // Another project's row is another write even under the same id.
  const foreign = journal.begin({ projectId: "Q", activityId: "B", retainLag: true, expectedRevision: 4 });
  assert.notEqual(foreign.key, "J-2");
  assert.equal(journal.peek()?.projectId, "Q");
  journal.settle("NOT-THE-PENDING-KEY");
  assert.equal(journal.peek()?.projectId, "Q", "settling the wrong key leaves the armed write pending");
  journal.settle(foreign.key);
  assert.equal(journal.peek(), null);
});
