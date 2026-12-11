/**
 * The Ch.13 exchange client, driven by the envelopes `project_remote_exchange_routes.py` answers.
 *
 * Every fixture is the shape the composed deployment produces — the same bytes
 * `tests/test_remote_exchange_production_composition.py` walks — so a wire change on the server
 * turns a client test red instead of letting the dialog render a document nobody served. The
 * claims worth a test here are the four the dialog cannot afford to guess: the lease token is
 * echoed and never invented, Finish is the only call that posts a body with consequences, a
 * refusal keeps its own code, and a document the server did not send stops at the parser.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  REMOTE_EXCHANGE_API_VERSION,
  abandonRemoteExchangeSession,
  advanceRemoteExchange,
  applyRemoteExchangeCheckIn,
  applyRemoteExchangeCheckOut,
  editRemoteExchangeSession,
  loadRemoteExchangeCatalogue,
  openRemoteExchangeSession,
  parseRemoteExchangeApplied,
  parseRemoteExchangeCatalogue,
  parseRemoteExchangePreview,
  parseRemoteExchangeSession,
  previewRemoteExchange,
  readRemoteExchangeSession,
  remoteExchangeAbandonedSessionId,
  remoteExchangeDownloadName,
  remoteExchangeLeaseToken,
  remoteExchangePath,
} from "./remote-exchange-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const BASE = "/api/projects/P-1/p6/remote-exchange";
const SID = "rx-0f2c1a4b";

type Call = { method: string; path: string; body?: unknown; context: ProjectContext };

/** A transport with every verb the family needs; `verbs` withholds one to prove the guards. */
function transport(
  handler: (call: Call) => ApiResult<unknown>,
  verbs: ReadonlySet<string> = new Set(["GET", "POST", "PUT", "DELETE"]),
): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const send =
    (method: string) =>
    async (path: string, ...args: unknown[]) => {
      const [first, second] = args as [unknown, ProjectContext | undefined];
      const call: Call =
        method === "GET"
          ? { method, path, context: first as ProjectContext }
          : { method, path, body: first, context: second as ProjectContext };
      calls.push(call);
      return handler(call);
    };
  const partial: Record<string, unknown> = {};
  if (verbs.has("GET")) partial.get = send("GET");
  if (verbs.has("POST")) partial.post = send("POST");
  if (verbs.has("PUT")) partial.put = send("PUT");
  if (verbs.has("DELETE")) partial.delete = send("DELETE");
  return { calls, transport: partial as unknown as ApiTransport };
}

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
const refusal = (code: string, retryable = false, details?: unknown): ApiResult<unknown> => ({
  ok: false,
  error: {
    code,
    retryable,
    message_key: `error.remote_exchange.${code.toLowerCase()}`,
    available_actions: ["retry"],
    details,
  },
});

const CHECK_OUT_WINDOWS = [
  "open-projects",
  "file-check-out",
  "project-selection",
  "baselines-to-export",
  "target",
  "finish",
];
const CHECK_IN_XML_WINDOWS = [
  "open-projects",
  "file-check-in",
  "source-file",
  "import-action",
  "baselines-to-import",
  "update-project-options",
  "currency-type",
  "finish",
];

function catalogueDocument(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    kind: "remote_exchange_catalogue",
    procedures: [
      {
        id: "check-out-xml",
        title: "Check out a project to XML",
        help_page: 1,
        windows: CHECK_OUT_WINDOWS,
        direction: "check-out",
        menu_path: "File > Check Out",
      },
      {
        id: "check-in-xml",
        title: "Check in a project from XML",
        help_page: 3,
        windows: CHECK_IN_XML_WINDOWS,
        direction: "check-in",
        menu_path: "File > Check In",
      },
    ],
    import_actions: ["update-existing", "replace-existing", "ignore"],
    targets: ["xml", "p6-pro-local-database"],
    rules: {
      project_must_be_open: true,
      local_database_suffix: "_Local",
      status_field_exchanges_data: false,
      delete_unreferenced_scope: ["Activity", "WBS", "Relationship", "Resource Assignment", "Document"],
      delete_never_touches: ["Calendar", "Currency", "Resource", "Role", "User"],
      local_database_check_in_actions: ["update-existing"],
      navigation: ["prev", "next"],
    },
    out_of_scope: { pages: [7, 8, 9, 10, 11, 12, 13, 14, 15], reason_key: "help.ch13.eppm_only_connectors" },
    ...overrides,
  };
}

function sessionDocument(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    kind: "remote_exchange_session",
    session_id: SID,
    procedure: "check-out-xml",
    direction: "check-out",
    step_index: 0,
    window: "open-projects",
    windows: CHECK_OUT_WINDOWS,
    can_go_back: false,
    can_go_next: true,
    at_finish: false,
    projects: ["P-1"],
    open_projects: ["P-1"],
    checked_out_projects: [],
    expected_revision: 7,
    baselines: [],
    target: "xml",
    import_action: null,
    delete_unreferenced: false,
    delete_data_types: [],
    source_database: "",
    connected_to_eppm: false,
    // p.3 step 7: the server answers these two on every session, and the check-out road offers none.
    currency_types: [],
    currency_type: null,
    status_field_exchanges_data: false,
    expires_at: "2026-12-11T09:30:00+00:00",
    ...overrides,
  };
}

/** `_preview` answers the check-in half only; the check-out numbers are the top-level lists. */
function previewDocument(overrides: Record<string, unknown> = {}) {
  return {
    kind: "remote_exchange_preview",
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    procedure: "check-out-xml",
    direction: "check-out",
    menu_path: "File > Check Out",
    window: "finish",
    windows_completed: CHECK_OUT_WINDOWS,
    at_finish: true,
    would_write: true,
    apply_order: "export-then-lease",
    projects: ["P-1"],
    closed_projects: [],
    baselines: ["Baseline 1 - Original"],
    local_database: [],
    import_action: null,
    delete_unreferenced: { requested: false, data_types: [], global_data_affected: false },
    global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
    check_in: {
      import_action: null,
      delete_unreferenced: false,
      delete_data_types: [],
      baselines: ["Baseline 1 - Original"],
      local_database_login_required: false,
      currency_type: null,
      currency_type_offered: false,
      global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
      exchanges_data: true,
    },
    status_field_exchanges_data: false,
    scope: { tenant_id: "T-1", project_id: "P-1" },
    ...overrides,
  };
}

function checkOutApplied(overrides: Record<string, unknown> = {}) {
  return {
    kind: "remote_exchange_applied",
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    procedure: "check-out-xml",
    direction: "check-out",
    document: { encoding: "utf-8", data: "<APIBusinessObjects><Activity><Id>A130</Id></Activity></APIBusinessObjects>" },
    format: "PRIMAVERA_XML",
    summary: {
      project_ids: ["P-1"],
      closed_project_ids: [],
      baselines: ["Baseline 1 - Original"],
      local_databases: [],
      target: "xml",
      exchanges_data: true,
    },
    status: {
      check_out_status: "Checked Out",
      checked_out_by: "preview-admin",
      date_checked_out: "2026-12-11T09:00:00+00:00",
      exchanges_data: "false",
    },
    consequence: {
      project_modifiable_by_owner: false,
      project_readable_by_others: true,
      project_modifiable_by_others: false,
      local_database_overwritten_each_check_out: true,
      separate_local_database_per_eppm_database: true,
      local_database_export_bypasses_security_profile: true,
    },
    status_field_exchanges_data: false,
    ...overrides,
  };
}

function checkInApplied(overrides: Record<string, unknown> = {}) {
  return {
    kind: "remote_exchange_applied",
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    procedure: "check-in-xml",
    direction: "check-in",
    import_action: "update-existing",
    rows: [
      {
        values: { "activity.id": "A130", "activity.name": "Earthworks" },
        extensions: { "p6.primavera.xml.object": "Activity" },
        warnings: [],
      },
    ],
    summary: {
      import_action: "update-existing",
      delete_unreferenced: false,
      delete_data_types: [],
      baselines: [],
      local_database_login_required: false,
      currency_type: null,
      currency_type_offered: false,
      global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
      exchanges_data: true,
    },
    global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
    status: { check_out_status: "Checked In", checked_out_by: "", date_checked_out: "", exchanges_data: "false" },
    consequence: { local_database_check_in_is_atomic: true },
    released: true,
    ...overrides,
  };
}

// ------------------------------------------------------------- the namespace

test("the family namespace is the project's own, with the tail the route expects", () => {
  assert.equal(remoteExchangePath(context), `${BASE}`);
  assert.equal(remoteExchangePath(context, "catalogue"), `${BASE}/catalogue`);
  assert.equal(remoteExchangePath(context, `sessions/${SID}/apply`), `${BASE}/sessions/${SID}/apply`);
  // A project id with a slash would otherwise address somebody else's route.
  assert.equal(
    remoteExchangePath({ ...context, project_id: "P 1/x" }),
    "/api/projects/P%201%2Fx/p6/remote-exchange",
  );
});

// --------------------------------------------------------------- the parsers

test("the served catalogue parses, and the rules the UI carries survive it", () => {
  const parsed = parseRemoteExchangeCatalogue(catalogueDocument());
  assert.ok(parsed);
  assert.equal(parsed.contract_version, REMOTE_EXCHANGE_API_VERSION);
  assert.deepEqual(
    parsed.procedures.map((entry) => [entry.id, entry.direction, entry.help_page]),
    [
      ["check-out-xml", "check-out", 1],
      ["check-in-xml", "check-in", 3],
    ],
  );
  // p.3's sentence, read from the wire rather than typed into the client.
  assert.equal(parsed.rules.status_field_exchanges_data, false);
  assert.equal(parsed.rules.local_database_suffix, "_Local");
  assert.deepEqual(parsed.rules.navigation, ["prev", "next"]);
  assert.equal(parsed.out_of_scope.pages.length, 9);
  assert.ok(Object.isFrozen(parsed.procedures));
});

test("a document the routes did not send stops at the parser", () => {
  assert.equal(parseRemoteExchangeCatalogue({ ...catalogueDocument(), contract_version: "p6-remote-exchange.v0" }), null);
  assert.equal(parseRemoteExchangeCatalogue({ ...catalogueDocument(), kind: "remote_exchange_session" }), null);
  assert.equal(parseRemoteExchangeCatalogue({ ...catalogueDocument(), procedures: "check-out-xml" }), null);
  assert.equal(
    parseRemoteExchangeCatalogue({
      ...catalogueDocument(),
      rules: { ...catalogueDocument().rules, navigation: ["prev", "next", "finish"] },
    }),
    null,
    "the client must not assume a jump the contract forbids",
  );
  assert.equal(
    parseRemoteExchangeCatalogue({
      ...catalogueDocument(),
      procedures: [{ id: "check-out-xml", title: "x", help_page: 0, windows: [], direction: "check-out", menu_path: "File" }],
    }),
    null
  );
});

test("the session envelope keeps the server's window position and lease token", () => {
  const parsed = parseRemoteExchangeSession(sessionDocument({ step_index: 4, window: "target", can_go_back: true }));
  assert.ok(parsed);
  assert.equal(parsed.window, "target");
  assert.equal(parsed.at_finish, false);
  assert.equal(parsed.expected_revision, 7);
  assert.deepEqual(parsed.open_projects, ["P-1"]);
  assert.equal(parsed.target, "xml");
  assert.equal(parsed.import_action, null);

  // The draft is echoed with an empty id by every envelope but POST /sessions.
  assert.ok(parseRemoteExchangeSession(sessionDocument({ session_id: "" })));
});

test("a session the contract would refuse never reaches the dialog's state", () => {
  assert.equal(parseRemoteExchangeSession(sessionDocument({ procedure: "check-out-eppm" })), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ target: "sqlite" })), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ import_action: "overwrite" })), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ step_index: -1 })), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ window: "" })), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ expires_at: "" })), null);
  assert.equal(parseRemoteExchangeSession({ ...sessionDocument(), expected_revision: "7" }), null);
  // p.3 step 7: an absent offer list is a server that stopped answering the window, not an empty
  // dictionary — the empty one is `currency_types: []`, which parses. `null` is the answer to "has the
  // user picked yet", so a non-string there is a defect the dialog must not guess around.
  const { currency_types: dropped, ...noOffer } = sessionDocument({ currency_types: ["USD"] });
  assert.equal(dropped.length, 1);
  assert.equal(parseRemoteExchangeSession(noOffer), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ currency_types: "USD" })), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ currency_types: [null] })), null);
  assert.equal(parseRemoteExchangeSession(sessionDocument({ currency_type: 5 })), null);
  const offered = parseRemoteExchangeSession(
    sessionDocument({
      procedure: "check-in-xml",
      direction: "check-in",
      connected_to_eppm: true,
      currency_types: ["IRR", "USD"],
      currency_type: "USD",
    })
  );
  assert.ok(offered);
  assert.deepEqual(offered.currency_types, ["IRR", "USD"]);
  assert.equal(offered.currency_type, "USD");
  assert.equal(parseRemoteExchangeSession(sessionDocument({ currency_type: undefined })), null);
});

test("the preview's missing check-out half is read from the same envelope's lists", () => {
  const parsed = parseRemoteExchangePreview(previewDocument());
  assert.ok(parsed);
  assert.equal(parsed.would_write, true, "preview is the promise, never the write");
  assert.equal(parsed.apply_order, "export-then-lease");
  assert.deepEqual(parsed.windows_completed, CHECK_OUT_WINDOWS);
  // `_preview` sends `check_in` only, so the export half has to come from projects/baselines above.
  assert.deepEqual(parsed.check_out.project_ids, ["P-1"]);
  assert.deepEqual(parsed.check_out.baselines, ["Baseline 1 - Original"]);
  assert.equal(parsed.check_out.target, null, "the destination lives on the session, not here");
  assert.equal(parsed.check_in.local_database_login_required, false);
  assert.equal(parsed.global_data_effect.existing_global_data_updated, false);
  assert.equal(parsed.delete_unreferenced.global_data_affected, false);
  assert.deepEqual(parsed.scope, { tenant_id: "T-1", project_id: "P-1" });
});

test("a preview without either summary half or without its scope is not a promise", () => {
  const { check_in: _checkIn, ...noCheckIn } = previewDocument();
  assert.equal(parseRemoteExchangePreview(noCheckIn), null);
  assert.equal(parseRemoteExchangePreview(previewDocument({ apply_order: "" })), null);
  assert.equal(parseRemoteExchangePreview({ ...previewDocument(), scope: { tenant_id: "T-1" } }), null);
  // Finish's currency line prints either a code or the absence of one, so the summary has to say which
  // it read: a check_in half that stopped answering the dictionary is a drifted contract.
  const { currency_type_offered: _offered, ...blindHalf } = previewDocument().check_in;
  assert.equal(
    parseRemoteExchangePreview(previewDocument({ check_in: blindHalf })),
    null,
  );
  assert.equal(
    parseRemoteExchangePreview(
      previewDocument({ check_in: { ...previewDocument().check_in, currency_type: 7 } })
    ),
    null,
  );
  const chosen = parseRemoteExchangePreview(
    previewDocument({
      procedure: "check-in-xml",
      direction: "check-in",
      check_in: { ...previewDocument().check_in, import_action: "update-existing", currency_type: "USD", currency_type_offered: true },
    })
  );
  assert.ok(chosen);
  assert.equal(chosen.check_in.currency_type, "USD");
  assert.equal(chosen.check_in.currency_type_offered, true);
});

test("Finish's answer keeps both halves distinguishable", () => {
  const out = parseRemoteExchangeApplied(checkOutApplied());
  assert.ok(out);
  assert.equal(out.document?.data.includes("<Id>A130</Id>"), true);
  assert.equal(out.format, "PRIMAVERA_XML");
  assert.equal(out.status.checked_out_by, "preview-admin");
  assert.equal(out.consequence.project_modifiable_by_others, false);
  assert.equal(out.status_field_exchanges_data, false);
  assert.equal(out.released, null, "a check-out releases nothing");

  const in_ = parseRemoteExchangeApplied(checkInApplied());
  assert.ok(in_);
  assert.equal(in_.rows[0]?.values["activity.id"], "A130");
  assert.equal(in_.import_action, "update-existing");
  assert.equal(in_.released, true);
  assert.equal(in_.document, null);
  assert.equal(in_.status_field_exchanges_data, null, "the check-in half does not restate p.3");
});

test("an applied document that lost its bytes is treated as a failure, not an empty export", () => {
  const { document: _document, ...noDocument } = checkOutApplied();
  assert.equal(parseRemoteExchangeApplied(noDocument), null);
  assert.equal(parseRemoteExchangeApplied(checkOutApplied({ document: { encoding: "utf-8" } })), null);
  assert.equal(parseRemoteExchangeApplied(checkOutApplied({ consequence: { a: 1 } })), null);
  assert.equal(parseRemoteExchangeApplied(checkInApplied({ released: "yes" })), null);
  assert.equal(parseRemoteExchangeApplied(checkInApplied({ rows: [{ values: {} }] })), null);
  // An action the wire does not define is a broken answer, not "no action taken": the applied record
  // types the field as action-or-null, so it has to reject rather than carry undefined onwards.
  assert.equal(parseRemoteExchangeApplied(checkOutApplied({ import_action: "overwrite" })), null);
  assert.equal(parseRemoteExchangeApplied(checkInApplied({ import_action: "overwrite" })), null);
  const { rows: _rows, ...noRows } = checkInApplied();
  assert.equal(
    parseRemoteExchangeApplied(noRows),
    null,
    "the check-in half always states which rows its import touched",
  );
  assert.ok(
    parseRemoteExchangeApplied(checkInApplied({ rows: [] })),
    "an import that touched nothing is still an answer",
  );
});

// ------------------------------------------------------------- the transport

test("every read carries the workspace context so the tenant headers survive", async () => {
  const stub = transport(() => ok(catalogueDocument()));
  const result = await loadRemoteExchangeCatalogue(stub.transport, context);
  assert.equal(result.ok, true);
  assert.deepEqual(stub.calls, [{ method: "GET", path: `${BASE}/catalogue`, context }]);
});

test("a server refusal keeps its own code, and a conflict says the token is stale", async () => {
  const stub = transport(({ path }) =>
    path.endsWith("/apply") ? refusal("PROJECT_REVISION_CONFLICT", false, { current_revision: 9 }) : ok(sessionDocument()),
  );
  const opened = await openRemoteExchangeSession(stub.transport, context, {
    procedure: "check-out-xml",
    project_ids: ["P-1"],
    target: "xml",
  });
  assert.equal(opened.ok, true);
  const applied = await applyRemoteExchangeCheckOut(stub.transport, context, SID, {
    values: [{ "activity.id": "A130" }],
    expected_revision: 7,
  });
  assert.equal(applied.ok, false);
  if (!applied.ok) {
    assert.equal(applied.error.code, "PROJECT_REVISION_CONFLICT");
    assert.equal(applied.error.retryable, false);
    assert.deepEqual(applied.error.details, { current_revision: 9 });
  }
});

test("an unparsable body is a client failure, never an empty wizard", async () => {
  const stub = transport(() => ok({ contract_version: "p6-remote-exchange.v1", kind: "remote_exchange_session" }));
  const result = await readRemoteExchangeSession(stub.transport, context, SID);
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "INVALID_REMOTE_EXCHANGE_RESPONSE");
});

test("a transport without PUT cannot edit, and without DELETE cannot abandon", async () => {
  const readOnly = transport(() => ok(sessionDocument()), new Set(["GET", "POST"]));
  const edited = await editRemoteExchangeSession(readOnly.transport, context, SID, { baselines: [] });
  assert.equal(edited.ok, false);
  if (!edited.ok) assert.equal(edited.error.code, "REMOTE_EXCHANGE_HTTP_PUT_UNSUPPORTED");
  const abandoned = await abandonRemoteExchangeSession(readOnly.transport, context, SID);
  assert.equal(abandoned.ok, false);
  if (!abandoned.ok) assert.equal(abandoned.error.code, "REMOTE_EXCHANGE_HTTP_DELETE_UNSUPPORTED");
  assert.deepEqual(readOnly.calls, [], "refused locally: nothing went on the wire");
});

test("the wizard's own calls post the shape the routes read", async () => {
  const calls: Call[] = [];
  const stub = transport((call) => {
    calls.push(call);
    if (call.path.endsWith("/advance")) return ok(sessionDocument({ step_index: 1, window: "file-check-out", can_go_back: true }));
    if (call.path.endsWith("/preview")) return ok(previewDocument());
    if (call.path.endsWith("/apply")) {
      return call.body && (call.body as { document?: string }).document
        ? ok(checkInApplied())
        : ok(checkOutApplied());
    }
    if (call.method === "PUT") return ok(sessionDocument({ target: "xml" }));
    if (call.method === "DELETE") return ok({ kind: "remote_exchange_abandoned", session_id: SID });
    return ok(sessionDocument());
  });

  assert.equal(
    (await openRemoteExchangeSession(stub.transport, context, { procedure: "check-out-xml", project_ids: ["P-1"] })).ok,
    true,
  );
  assert.equal((await advanceRemoteExchange(stub.transport, context, SID, "next")).ok, true);
  assert.equal((await editRemoteExchangeSession(stub.transport, context, SID, { connected_to_eppm: true })).ok, true);
  assert.equal((await previewRemoteExchange(stub.transport, context, SID)).ok, true);
  const checkOut = await applyRemoteExchangeCheckOut(stub.transport, context, SID, {
    values: [{ "activity.id": "A130", "activity.name": "Earthworks" }],
    extensions: [{ "p6.primavera.xml.object": "Activity" }],
    expected_revision: 7,
  });
  assert.equal(checkOut.ok, true);
  const checkIn = await applyRemoteExchangeCheckIn(stub.transport, context, SID, {
    document: "<APIBusinessObjects/>",
    expected_revision: 7,
  });
  assert.equal(checkIn.ok, true);
  const gone = await abandonRemoteExchangeSession(stub.transport, context, SID);
  assert.equal(gone.ok && gone.data, SID);

  assert.deepEqual(
    calls.map((call) => [call.method, call.path.replace(BASE, "")]),
    [
      ["POST", "/sessions"],
      ["POST", `/sessions/${SID}/advance`],
      ["PUT", `/sessions/${SID}`],
      ["POST", `/sessions/${SID}/preview`],
      ["POST", `/sessions/${SID}/apply`],
      ["POST", `/sessions/${SID}/apply`],
      ["DELETE", `/sessions/${SID}`],
    ],
  );
  const advance = calls[1]?.body as Record<string, unknown>;
  assert.deepEqual(advance, { direction: "next" }, "p.2: navigation is Prev or Next, nothing else");
});

test("a session id is required before any per-session call touches the wire", async () => {
  const stub = transport(() => ok(sessionDocument()));
  const reads = await Promise.all([
    readRemoteExchangeSession(stub.transport, context, ""),
    editRemoteExchangeSession(stub.transport, context, "", {}),
    advanceRemoteExchange(stub.transport, context, "", "next"),
    previewRemoteExchange(stub.transport, context, ""),
    applyRemoteExchangeCheckOut(stub.transport, context, "", { values: [] }),
    applyRemoteExchangeCheckIn(stub.transport, context, "", { document: "<x/>" }),
    abandonRemoteExchangeSession(stub.transport, context, ""),
  ]);
  for (const result of reads) {
    assert.equal(result.ok, false);
    if (!result.ok) assert.equal(result.error.code, "REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  }
  const empty = await openRemoteExchangeSession(stub.transport, context, {
    procedure: "check-out-xml",
    project_ids: [],
  });
  assert.equal(empty.ok, false);
  if (!empty.ok) assert.equal(empty.error.code, "REMOTE_EXCHANGE_NO_PROJECTS_SELECTED");
  assert.deepEqual(stub.calls, [], "p.2 needs a project before the wizard can be opened at all");
});

// ------------------------------------------------------- the two UI promises

test("Finish spends the token the wizard was shown and nothing else", () => {
  assert.equal(remoteExchangeLeaseToken({ expected_revision: 12 }), 12);
  const parsed = parseRemoteExchangeSession(sessionDocument({ expected_revision: 3 }));
  assert.ok(parsed);
  assert.equal(remoteExchangeLeaseToken(parsed), 3, "echo the server's number, never the client's copy");
});

test("the exported document is offered under the destination's own name", () => {
  const applied = parseRemoteExchangeApplied(checkOutApplied());
  assert.ok(applied);
  assert.equal(remoteExchangeDownloadName("P-1", applied), "P-1_check_out.xml");
  const local = parseRemoteExchangeApplied(
    checkOutApplied({ summary: { ...checkOutApplied().summary, target: "p6-pro-local-database" } }),
  );
  assert.ok(local);
  assert.equal(
    remoteExchangeDownloadName("P-1/snap", local),
    "P-1_snap_Local_check_out.xml",
    "p.2 names the local database after its source, and the bytes are still the interchange XML",
  );
  const csv = parseRemoteExchangeApplied(
    checkOutApplied({ format: "CSV", summary: { ...checkOutApplied().summary, target: "xml" } }),
  );
  assert.ok(csv);
  assert.equal(remoteExchangeDownloadName("P-1", csv), "P-1_check_out.csv");
});

test("an abandon answer with no body still means the draft is gone", () => {
  assert.equal(remoteExchangeAbandonedSessionId({ kind: "remote_exchange_abandoned", session_id: SID }), SID);
  assert.equal(remoteExchangeAbandonedSessionId(""), null);
  assert.equal(remoteExchangeAbandonedSessionId({ session_id: 7 }), null);
});
