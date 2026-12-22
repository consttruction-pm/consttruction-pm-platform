import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  ISSUE_API_VERSION,
  ISSUE_REGISTER_MENUS,
  addIssueComment,
  bindIssueRevealTarget,
  buildIssuePayload,
  deleteIssue,
  issueChoiceOptions,
  issueLinkErrorNotice,
  issueNotifyHistoryLine,
  loadIssueHistory,
  loadIssues,
  notifyIssue,
  parseIssue,
  parseIssueHistory,
  requestIssueReveal,
  saveIssue,
  takeIssueReveal,
  updateIssue,
} from "./workspace-issues.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };

const ISSUE = {
  issue_id: "ISSUE-100",
  title: "Late structural drawings",
  description: "Drawing package issued after the planned start.",
  issue_type: "schedule",
  status: "open",
  priority: "high",
  owner: "u-owner",
  responsible_manager: null,
  date_identified: "2026-11-01",
  due_date: "2026-11-20",
  wbs_id: "WBS-1",
  activity_id: "A100",
  resource_id: "R-CIVIL",
  tracking_layout_id: "TL-WEEKLY",
  document_refs: ["DOC-1"],
  resolution_note: null,
  record_revision: 2,
  created_at: "2026-11-01T08:00:00+00:00",
  updated_at: "2026-11-02T08:00:00+00:00",
};

function envelope(issue: unknown = ISSUE) {
  return {
    contract_version: ISSUE_API_VERSION,
    kind: "p6_issue",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    issue,
  };
}

type Calls = {
  gets: string[];
  posts: { path: string; request: unknown; idempotencyKey?: string }[];
  puts: { path: string; request: unknown }[];
  deletes: { path: string; request: unknown }[];
};

function transportWith(result: ApiResult<unknown>, calls: Calls): ApiTransport {
  return {
    async get(path) {
      calls.gets.push(path);
      return result as ApiResult<never>;
    },
    async post(path, request, _context, idempotencyKey) {
      calls.posts.push({ path, request, idempotencyKey });
      return result as ApiResult<never>;
    },
    async put(path, request) {
      calls.puts.push({ path, request });
      return result as ApiResult<never>;
    },
    async delete(path, request) {
      calls.deletes.push({ path, request });
      return result as ApiResult<never>;
    },
  };
}

function emptyCalls(): Calls {
  return { gets: [], posts: [], puts: [], deletes: [] };
}

function input(overrides: Record<string, unknown> = {}) {
  return {
    issueId: "ISSUE-100",
    title: "Late structural drawings",
    description: "Drawing package issued after the planned start.",
    issueType: "schedule",
    status: "open",
    priority: "high",
    owner: "u-owner",
    responsibleManager: null,
    dateIdentified: "2026-11-01",
    dueDate: "2026-11-20",
    wbsId: "WBS-1",
    activityId: "A100",
    resourceId: "R-CIVIL",
    trackingLayoutId: "TL-WEEKLY",
    documentRefs: ["DOC-1"],
    resolutionNote: null,
    ...overrides,
  };
}

test("issue parsing keeps the stored revision and document links", () => {
  const parsed = parseIssue(envelope());
  assert.equal(parsed.issueId, "ISSUE-100");
  assert.equal(parsed.recordRevision, 2);
  assert.deepEqual(parsed.documentRefs, ["DOC-1"]);
  assert.equal(parsed.dueDate, "2026-11-20");
});

test("issue parsing rejects a different contract or a missing revision", () => {
  assert.throws(() => parseIssue({ ...envelope(), contract_version: "p6-expense-api.v1" }), /INVALID_ISSUE_RESPONSE/);
  assert.throws(() => parseIssue(envelope({ ...ISSUE, record_revision: 0 })), /INVALID_ISSUE_RECORD/);
  assert.throws(() => parseIssue(envelope({ ...ISSUE, issue_id: "  " })), /INVALID_ISSUE_RECORD/);
});

test("issue list carries active filters into the request path", async () => {
  const calls = emptyCalls();
  const result = await loadIssues(
    transportWith({ ok: true, data: { contract_version: ISSUE_API_VERSION, issues: [envelope()] } }, calls),
    CONTEXT,
    { status: "open", priority: "high", issueType: "schedule", search: "drawings" },
  );
  assert.ok(result.ok);
  assert.equal(
    calls.gets[0],
    "/api/projects/project-1/p6/issues?status=open&priority=high&issue_type=schedule&search=drawings",
  );
});

test("issue list surfaces an invalid payload instead of inventing records", async () => {
  const calls = emptyCalls();
  const result = await loadIssues(
    transportWith({ ok: true, data: { contract_version: ISSUE_API_VERSION, issues: [{ bad: true }] } }, calls),
    CONTEXT,
  );
  assert.equal(result.ok, false);
  assert.equal((result as { ok: false; error: { code: string } }).error.code, "INVALID_ISSUE_RESPONSE");
});

test("issue payload validates enums, dates and required identity", () => {
  const payload = buildIssuePayload(input() as never);
  assert.equal(payload.contract_version, ISSUE_API_VERSION);
  assert.deepEqual(payload.document_refs, ["DOC-1"]);
  assert.equal(payload.responsible_manager, null);

  assert.throws(() => buildIssuePayload(input({ issueId: " " }) as never), /ISSUE_FIELDS_REQUIRED/);
  assert.throws(() => buildIssuePayload(input({ priority: "urgent" }) as never), /INVALID_ISSUE_PRIORITY/);
  assert.throws(() => buildIssuePayload(input({ status: "done" }) as never), /INVALID_ISSUE_STATUS/);
  assert.throws(() => buildIssuePayload(input({ dateIdentified: "2026/11/01" }) as never), /INVALID_ISSUE_DATE/);
});

test("issue create posts the authoritative payload with an idempotency key", async () => {
  const calls = emptyCalls();
  const result = await saveIssue(
    transportWith({ ok: true, data: envelope() }, calls),
    CONTEXT,
    input() as never,
  );
  assert.ok(result.ok);
  assert.equal(calls.posts[0].path, "/api/projects/project-1/p6/issues");
  assert.ok(calls.posts[0].idempotencyKey);
  assert.equal((calls.posts[0].request as Record<string, unknown>).issue_id, "ISSUE-100");
});

test("issue update sends the expected revision and surfaces a conflict", async () => {
  const calls = emptyCalls();
  const ok = await updateIssue(
    transportWith({ ok: true, data: envelope() }, calls),
    CONTEXT,
    input() as never,
    2,
  );
  assert.ok(ok.ok);
  assert.equal(calls.puts[0].path, "/api/projects/project-1/p6/issues/ISSUE-100");
  assert.equal((calls.puts[0].request as Record<string, unknown>).expected_revision, 2);

  const conflictCalls = emptyCalls();
  const conflict = await updateIssue(
    transportWith(
      { ok: false, error: { code: "ISSUE_REVISION_CONFLICT", retryable: false, message_key: "error.p6.issue.conflict", available_actions: [] } },
      conflictCalls,
    ),
    CONTEXT,
    input() as never,
    1,
  );
  assert.equal(conflict.ok, false);
  assert.equal((conflict as { ok: false; error: { code: string } }).error.code, "ISSUE_REVISION_CONFLICT");
});

test("issue comment posts the comment and revision, and history parses events", async () => {
  const calls = emptyCalls();
  const commented = await addIssueComment(
    transportWith({ ok: true, data: envelope({ ...ISSUE, record_revision: 3 }) }, calls),
    CONTEXT,
    "ISSUE-100",
    "  Sample reissued  ",
    2,
  );
  assert.ok(commented.ok);
  assert.equal(calls.posts[0].path, "/api/projects/project-1/p6/issues/ISSUE-100/comments");
  assert.deepEqual(calls.posts[0].request, { comment: "Sample reissued", expected_revision: 2 });

  const historyCalls = emptyCalls();
  const history = await loadIssueHistory(
    transportWith({
      ok: true,
      data: {
        contract_version: ISSUE_API_VERSION,
        events: [
          {
            contract_version: ISSUE_API_VERSION,
            kind: "p6_issue_event",
            issue_id: "ISSUE-100",
            event: {
              issue_id: "ISSUE-100",
              event_sequence: 1,
              event_type: "created",
              actor_id: "u1",
              occurred_at: "2026-11-01T08:00:00+00:00",
              detail: { status: "open" },
            },
          },
        ],
      },
    }, historyCalls),
    CONTEXT,
    "ISSUE-100",
  );
  assert.ok(history.ok);
  assert.equal(history.data[0].eventType, "created");
  assert.equal(historyCalls.gets[0], "/api/projects/project-1/p6/issues/ISSUE-100/history");
});

test("issue delete sends the revision and requires a truthful response", async () => {
  const calls = emptyCalls();
  const result = await deleteIssue(
    transportWith({ ok: true, data: { contract_version: ISSUE_API_VERSION, deleted: true } }, calls),
    CONTEXT,
    "ISSUE-100",
    3,
  );
  assert.ok(result.ok);
  assert.deepEqual(calls.deletes[0], {
    path: "/api/projects/project-1/p6/issues/ISSUE-100",
    request: { expected_revision: 3 },
  });

  const bad = await deleteIssue(
    transportWith({ ok: true, data: { contract_version: ISSUE_API_VERSION, deleted: false } }, emptyCalls()),
    CONTEXT,
    "ISSUE-100",
    3,
  );
  assert.equal(bad.ok, false);
  assert.equal((bad as { ok: false; error: { code: string } }).error.code, "INVALID_ISSUE_DELETE_RESPONSE");
});

test("the issue row menu offers the Help p.89 Issue History command", () => {
  const [menu] = ISSUE_REGISTER_MENUS;
  assert.ok(menu);
  assert.equal(menu.kind, "issue");
  assert.equal(menu.rowSelector, "[data-issue-row]");
  assert.equal(menu.rowIdAttribute, "data-issue-id");
  assert.deepEqual(menu.commands.map((command) => command.command), ["issue.history"]);
  const [history] = menu.commands;
  assert.equal(history?.label.en, "Issue History");
  assert.equal(history?.label.fa, "تاریخچهٔ مسئله");
  // The command activates the History tab the details pane already renders.
  assert.equal(history?.control, '[data-issue-tab="history"]');
  assert.equal(history?.scope, "host");
  assert.equal(history?.requiresWrite, undefined);
  // The register's own Notify belongs to Help's Notify Issue dialog box (printed Page 106 of 187),
  // which edits a recipient list; until that dialog exists the register offers no inert command, and
  // the recorded request lives on the Issue Navigator instead.
  assert.equal(menu.commands.some((command) => command.command === "issue.notify"), false);
});

// ---------------------------------------------------------------- ISSUE-002: the navigator's jump

test("a jump for an unmounted project waits for that project's register", () => {
  bindIssueRevealTarget("nav-p1", null);
  try {
    assert.equal(requestIssueReveal("nav-p1", "P1-7"), "queued");
    // Another project's register must not consume a request that is not addressed to it: its own
    // reload would silently land the reader on an empty selection instead of the requested record.
    assert.equal(takeIssueReveal("nav-other"), null);
    assert.equal(takeIssueReveal("nav-p1"), "P1-7");
    assert.equal(takeIssueReveal("nav-p1"), null, "the request is spent once claimed");
  } finally {
    bindIssueRevealTarget("nav-p1", null);
  }
});

test("a register that is already on screen takes the jump and does not queue it twice", () => {
  const seen: string[] = [];
  bindIssueRevealTarget("nav-p2", (issueId) => { seen.push(issueId); });
  try {
    assert.equal(requestIssueReveal("nav-p2", "P2-3"), "revealed");
    assert.deepEqual(seen, ["P2-3"]);
    // Parking it as well would make the register repeat the same jump on its next reload.
    assert.equal(takeIssueReveal("nav-p2"), null);
  } finally {
    bindIssueRevealTarget("nav-p2", null);
  }
});

test("the newest register owns its project, so a reopened tab is not left behind", () => {
  const first: string[] = [];
  const second: string[] = [];
  bindIssueRevealTarget("nav-p3", (issueId) => { first.push(issueId); });
  bindIssueRevealTarget("nav-p3", (issueId) => { second.push(issueId); });
  try {
    requestIssueReveal("nav-p3", "P3-1");
    assert.deepEqual([first, second], [[], ["P3-1"]]);
  } finally {
    bindIssueRevealTarget("nav-p3", null);
    // With no register bound again, the request parks instead of being lost.
    assert.equal(requestIssueReveal("nav-p3", "P3-2"), "queued");
    assert.equal(takeIssueReveal("nav-p3"), "P3-2");
  }
});

// ---------------------------------------------------------------- ISSUE-002: the Related Tasks links

test("the resource and tracking-layout assignments round-trip through the record and the payload", () => {
  const parsed = parseIssue(envelope());
  assert.equal(parsed.resourceId, "R-CIVIL");
  assert.equal(parsed.trackingLayoutId, "TL-WEEKLY");

  const payload = buildIssuePayload(input() as never);
  assert.equal(payload.resource_id, "R-CIVIL");
  assert.equal(payload.tracking_layout_id, "TL-WEEKLY");

  // Help's Project Issues window leaves both open, so an unassigned register row must travel as
  // null rather than as the empty string a cleared select reports.
  assert.equal(buildIssuePayload(input({ resourceId: "  ", trackingLayoutId: "" }) as never).resource_id, null);
  assert.equal(buildIssuePayload(input({ trackingLayoutId: null }) as never).tracking_layout_id, null);
});

test("a link the server would not accept is refused while parsing, not silently dropped", () => {
  assert.throws(() => parseIssue(envelope({ ...ISSUE, resource_id: 7 })), /INVALID_ISSUE_RECORD/);
  assert.throws(() => parseIssue(envelope({ ...ISSUE, tracking_layout_id: {} })), /INVALID_ISSUE_RECORD/);
  // Blank and absent mean the same thing to this window.
  assert.equal(parseIssue(envelope({ ...ISSUE, tracking_layout_id: "   " })).trackingLayoutId, null);
});

test("an issue can be saved with its links and the register keeps showing them", async () => {
  const calls = emptyCalls();
  const result = await saveIssue(transportWith({ ok: true, data: envelope() }, calls), CONTEXT, input() as never);
  assert.ok(result.ok);
  const sent = calls.posts[0].request as Record<string, unknown>;
  assert.equal(sent.resource_id, "R-CIVIL");
  assert.equal(sent.tracking_layout_id, "TL-WEEKLY");
});

test("a select keeps the stored assignment visible while the dictionary is still unknown", () => {
  const choices = [
    { id: "R-CIVIL", label: "Civil crew" },
    { id: "R-ELEC", label: "Electrical crew · unavailable" },
  ];

  // Known id: the placeholder is the clear choice, so the manager can un-assign the issue.
  const known = issueChoiceOptions("R-CIVIL", choices, "No resource assigned");
  assert.match(known, /^<option value="">No resource assigned<\/option>/);
  assert.equal([...known.matchAll(/selected/g)].length, 1, "only the stored resource may read as selected");
  assert.match(known, /<option value="R-CIVIL" selected>Civil crew<\/option>/);

  // Unknown id (dictionary refused, or the resource left the project): the record still wins, and
  // there is no empty option to lose the assignment by accident.
  const unknown = issueChoiceOptions("R-GONE", choices, "No resource assigned");
  assert.match(unknown, /^<option value="R-GONE" selected>R-GONE<\/option>/);

  // Nothing assigned yet: one placeholder plus the choices.
  const none = issueChoiceOptions(null, choices, "No resource assigned");
  assert.match(none, /^<option value="" selected>No resource assigned<\/option>/);

  // Ids and labels come from server text, so they must not be able to close the select early.
  assert.match(
    issueChoiceOptions('x"><script>', [], "p"),
    /^<option value="x&quot;&gt;&lt;script&gt;" selected>x&quot;&gt;&lt;script&gt;<\/option>$/,
  );
});

test("each server refusal of a link explains itself in the register's language", () => {
  assert.match(issueLinkErrorNotice("ISSUE_RESOURCE_NOT_FOUND", "en") ?? "", /resource dictionary/);
  assert.match(issueLinkErrorNotice("ISSUE_RESOURCE_INACTIVE", "en") ?? "", /inactive/);
  assert.match(issueLinkErrorNotice("TRACKING_LAYOUT_NOT_FOUND", "fa-IR") ?? "", /چیدمان رهگیری/);
  assert.match(issueLinkErrorNotice("INVALID_ISSUE_LINK", "fa") ?? "", /متن/);
  // Anything else belongs to the fields around it, so the window keeps its own failure sentence.
  assert.equal(issueLinkErrorNotice("ISSUE_REVISION_CONFLICT", "en"), null);
  assert.equal(issueLinkErrorNotice("UNKNOWN_CODE", "en"), null);
});

// ------------------------------------------------------------------- ISSUE-002: the Notify entry
//
// Help's Issue Navigator lists "Notify: Sends email about the selected issue." (printed Page 92 of
// 187) and the Notify Issue dialog box shows what the request carries: recipient rows under "email
// Address", "Name" and "Responsibility", a Subject that "Displays the selected issue's name" and
// Contents that "Displays the selected issue's details" (printed Page 106 of 187). This product has
// no mail transport, so every assertion below is about the client refusing to imply a send.

function notifyReceipt(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: ISSUE_API_VERSION,
    kind: "p6_issue_notify",
    issue_id: "ISSUE-100",
    subject: "Late structural drawings",
    contents: "Issue: Late structural drawings\nOwner: u-owner",
    recipients: [
      { user_id: "u-owner", name: "D. Patel", email: "d.patel@tower.example", responsibility: "Owner" },
      { user_id: "u-mgr", name: "", email: "", responsibility: "Responsible Manager" },
    ],
    audience_source: "issue-owner-and-responsible-manager",
    unresolved: ["u-mgr"],
    delivered: false,
    reason: "NO_MAIL_TRANSPORT",
    event_sequence: 4,
    record_revision: 2,
    ...overrides,
  };
}

test("notify records the request without a revision and reads the receipt honestly", async () => {
  const calls = emptyCalls();
  const result = await notifyIssue(
    transportWith({ ok: true, data: notifyReceipt() }, calls),
    CONTEXT,
    "ISSUE-100",
  );
  assert.ok(result.ok);
  assert.equal(calls.posts.length, 1);
  assert.equal(calls.posts[0]?.path, "/api/projects/project-1/p6/issues/ISSUE-100/notify");
  // A notification edits nothing on the record, so there is no expected revision to send and no
  // audience to invent: the write boundary derives it from the issue itself.
  assert.deepEqual(calls.posts[0]?.request, {});
  assert.equal(typeof calls.posts[0]?.idempotencyKey, "string");
  assert.equal(result.data.delivered, false);
  assert.equal(result.data.reason, "NO_MAIL_TRANSPORT");
  assert.equal(result.data.subject, "Late structural drawings");
  assert.deepEqual(result.data.unresolved, ["u-mgr"]);
  assert.deepEqual(result.data.recipients, [
    { userId: "u-owner", name: "D. Patel", email: "d.patel@tower.example", responsibility: "Owner" },
    // Help's dialog shows a name per row, so an empty one falls back to the identity it came from.
    { userId: "u-mgr", name: "u-mgr", email: "", responsibility: "Responsible Manager" },
  ]);
  assert.equal(result.data.eventSequence, 4);
  assert.equal(result.data.recordRevision, 2);
});

test("an audience the operator names travels as recipients, and the typed note as addition", async () => {
  const calls = emptyCalls();
  const result = await notifyIssue(
    transportWith({ ok: true, data: notifyReceipt({ audience_source: "operator" }) }, calls),
    CONTEXT,
    "ISSUE-100",
    [" u-a ", "", "u-b "],
    "   please attend the weekly review  ",
  );
  assert.ok(result.ok);
  assert.deepEqual(calls.posts[0]?.request, { recipients: ["u-a", "u-b"], addition: "please attend the weekly review" });
  assert.equal(result.data.audienceSource, "operator");
});

test("a receipt that implies a send, or an audience the dialog cannot show, is refused", async () => {
  const refused = async (data: unknown): Promise<string> => {
    const result = await notifyIssue(transportWith({ ok: true, data }, emptyCalls()), CONTEXT, "ISSUE-100");
    assert.equal(result.ok, false);
    return (result as { ok: false; error: { code: string } }).error.code;
  };
  assert.equal(await refused(notifyReceipt({ delivered: true })), "INVALID_ISSUE_NOTIFY_RESPONSE");
  // Bare names are what an earlier draft accepted; a row without an identity cannot be audited back.
  assert.equal(await refused(notifyReceipt({ recipients: ["u-owner"] })), "INVALID_ISSUE_NOTIFY_RESPONSE");
  assert.equal(await refused(notifyReceipt({ recipients: [{ email: "x@y.example" }] })), "INVALID_ISSUE_NOTIFY_RESPONSE");
  assert.equal(await refused(notifyReceipt({ subject: undefined })), "INVALID_ISSUE_NOTIFY_RESPONSE");
  assert.equal(await refused(notifyReceipt({ unresolved: "u-mgr" })), "INVALID_ISSUE_NOTIFY_RESPONSE");

  // The server's own refusal is forwarded, not rewritten.
  const blocked = await notifyIssue(
    transportWith({
      ok: false,
      error: { code: "PERMISSION_DENIED", retryable: false, message_key: "permission.denied", available_actions: [] },
    }, emptyCalls()),
    CONTEXT,
    "ISSUE-100",
  );
  assert.equal(blocked.ok, false);
  assert.equal((blocked as { ok: false; error: { code: string } }).error.code, "PERMISSION_DENIED");
});

test("the stored Notify reads back in History as a recorded request", () => {
  const events = parseIssueHistory({
    contract_version: ISSUE_API_VERSION,
    events: [{
      event: {
        issue_id: "ISSUE-100",
        event_sequence: 4,
        event_type: "notified",
        actor_id: "u-planner",
        occurred_at: "2026-12-22T08:00:00+00:00",
        detail: {
          recipients: notifyReceipt().recipients,
          unresolved: ["u-mgr"],
          delivered: false,
          subject: "Late structural drawings",
          contents: "Issue: Late structural drawings",
          record_revision: 2,
        },
      },
    }],
  });
  assert.equal(events[0]?.eventType, "notified");
  assert.equal(events[0]?.actorId, "u-planner");
  assert.equal(
    issueNotifyHistoryLine(events[0]?.detail ?? {}),
    "notified D. Patel (Owner), u-mgr (Responsible Manager), no address for u-mgr; "
    + "no mail transport; subject \"Late structural drawings\"",
  );
  // An audience with nothing in it says so, and a stored event that claimed delivery would say that.
  assert.equal(issueNotifyHistoryLine({}), "no recipients recorded; no mail transport");
  assert.match(
    issueNotifyHistoryLine({ recipients: [{ user_id: "u-a", name: "A" }], delivered: true }),
    /^notified A; delivery claimed$/,
  );
});
