import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";

import type { ApiResult, ApiTransport, DownloadedBinary, ProjectContext } from "./client.js";
import {
  DOCUMENT_API_VERSION,
  DOCUMENT_CONTENT_API_VERSION,
  buildDocumentPayload,
  createDocument,
  documentContentHash,
  documentContextMenuItems,
  downloadDocumentContent,
  downloadFilename,
  formatBytes,
  loadDocumentContentVersions,
  loadDocumentHistory,
  loadDocuments,
  mountWorkspaceDocumentsPage,
  parseDocument,
  parseDocumentContentUpload,
  parseDocumentContentVersion,
  parseDocumentHistory,
  prepareDocumentContent,
  resolveDocumentContentType,
  statusTransitions,
  transitionDocument,
  updateDocument,
  uploadDocumentContent,
  validateDocumentContent,
} from "./workspace-documents.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };
const HASH = "sha256:" + "a".repeat(64);

const DOCUMENT = {
  contract_version: DOCUMENT_API_VERSION,
  document_id: "DOC-100",
  tenant_id: "t1",
  project_id: "project-1",
  resource_type: "drawing",
  title: "Structural plan revision B",
  status: "submitted",
  storage_ref: "object://documents/DOC-100/rev-2",
  content_hash: HASH,
  linked_entity_refs: ["A100", "WBS-1"],
  revision: 2,
};

type Calls = {
  gets: string[];
  posts: { path: string; request: unknown; idempotencyKey?: string }[];
  puts: { path: string; request: unknown }[];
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
  };
}

function emptyCalls(): Calls {
  return { gets: [], posts: [], puts: [] };
}

function input(overrides: Record<string, unknown> = {}) {
  return {
    documentId: "DOC-100",
    resourceType: "drawing",
    title: "Structural plan revision B",
    storageRef: "object://documents/DOC-100/rev-2",
    contentHash: HASH,
    linkedEntityRefs: ["A100", "WBS-1"],
    deliverable: false,
    ...overrides,
  };
}

test("document parsing keeps the stored revision and never invents a hash", () => {
  const parsed = parseDocument(DOCUMENT);
  assert.equal(parsed.documentId, "DOC-100");
  assert.equal(parsed.revision, 2);
  assert.equal(parsed.contentHash, HASH);
  assert.deepEqual(parsed.linkedEntityRefs, ["A100", "WBS-1"]);
});

test("document parsing rejects a different contract, unknown status or missing revision", () => {
  assert.throws(() => parseDocument({ ...DOCUMENT, contract_version: "2.0" }), /INVALID_DOCUMENT_RESPONSE/);
  assert.throws(() => parseDocument({ ...DOCUMENT, status: "unknown" }), /INVALID_DOCUMENT_RECORD/);
  assert.throws(() => parseDocument({ ...DOCUMENT, revision: 0 }), /INVALID_DOCUMENT_RECORD/);
  assert.throws(() => parseDocument({ ...DOCUMENT, content_hash: "" }), /INVALID_DOCUMENT_RECORD/);
});

test("history parsing requires the versioned event envelope", () => {
  const events = parseDocumentHistory({
    contract_version: DOCUMENT_API_VERSION,
    events: [
      {
        document_id: "DOC-100",
        revision: 2,
        event_type: "status_transition",
        actor_id: "u-1",
        occurred_at: "2026-11-12T10:00:00+00:00",
        reason: "accepted",
      },
    ],
  });
  assert.equal(events[0].eventType, "status_transition");
  assert.equal(events[0].reason, "accepted");
  assert.throws(
    () => parseDocumentHistory({ contract_version: "2.0", events: [] }),
    /INVALID_DOCUMENT_HISTORY/,
  );
});

test("only the declared status transitions are offered", () => {
  assert.deepEqual(statusTransitions("draft"), ["submitted"]);
  assert.deepEqual(statusTransitions("submitted"), ["approved", "rejected"]);
  assert.deepEqual(statusTransitions("rejected"), ["submitted"]);
  assert.deepEqual(statusTransitions("approved"), ["superseded"]);
  assert.deepEqual(statusTransitions("superseded"), []);
  assert.deepEqual(statusTransitions("unknown"), []);
});

test("document payload validates the hash before any request is sent", () => {
  assert.throws(() => buildDocumentPayload(input({ contentHash: "md5:bad" }), "draft"), /INVALID_DOCUMENT_CONTENT_HASH/);
  assert.throws(() => buildDocumentPayload(input({ resourceType: "unknown" }), "draft"), /INVALID_DOCUMENT_RESOURCE_TYPE/);
  assert.throws(() => buildDocumentPayload(input({ title: " " }), "draft"), /DOCUMENT_FIELDS_REQUIRED/);
  const payload = buildDocumentPayload(input(), "draft");
  assert.equal(payload.status, "draft");
  assert.equal(payload.content_hash, HASH);
  assert.deepEqual(payload.linked_entity_refs, ["A100", "WBS-1"]);
});

test("document list carries active filters into the request path", async () => {
  const calls = emptyCalls();
  const result = await loadDocuments(
    transportWith({ ok: true, data: { contract_version: DOCUMENT_API_VERSION, documents: [DOCUMENT] } }, calls),
    CONTEXT,
    { resourceType: "drawing", status: "submitted", search: "structural", deliverable: "" },
  );
  assert.equal(result.ok, true);
  assert.equal(
    calls.gets[0],
    "/api/projects/project-1/documents?resource_type=drawing&status=submitted&search=structural",
  );
});

test("history loading uses the dedicated document history route", async () => {
  const calls = emptyCalls();
  await loadDocumentHistory(
    transportWith({ ok: true, data: { contract_version: DOCUMENT_API_VERSION, events: [] } }, calls),
    CONTEXT,
    "DOC-100",
  );
  assert.deepEqual(calls.gets, ["/api/projects/project-1/documents/DOC-100/history"]);
});

test("creating a document always starts as a draft and sends an idempotency key", async () => {
  const calls = emptyCalls();
  const result = await createDocument(
    transportWith({ ok: true, data: DOCUMENT }, calls),
    CONTEXT,
    input(),
  );
  assert.equal(result.ok, true);
  assert.equal(calls.posts.length, 1);
  assert.equal(calls.posts[0].path, "/api/projects/project-1/documents");
  assert.equal((calls.posts[0].request as Record<string, unknown>).status, "draft");
  assert.ok(calls.posts[0].idempotencyKey);
});

test("updating metadata preserves the stored status and sends the expected revision", async () => {
  const calls = emptyCalls();
  await updateDocument(
    transportWith({ ok: true, data: DOCUMENT }, calls),
    CONTEXT,
    input(),
    "submitted",
    2,
  );
  assert.equal(calls.puts[0].path, "/api/projects/project-1/documents/DOC-100");
  const request = calls.puts[0].request as Record<string, unknown>;
  assert.equal(request.status, "submitted");
  assert.equal(request.expected_revision, 2);
});

test("status transitions use the dedicated endpoint with a reason and revision", async () => {
  const calls = emptyCalls();
  const result = await transitionDocument(
    transportWith({ ok: true, data: { ...DOCUMENT, status: "approved", revision: 3 } }, calls),
    CONTEXT,
    "DOC-100",
    "approved",
    2,
    "accepted",
  );
  assert.equal(result.ok, true);
  assert.equal(calls.posts[0].path, "/api/projects/project-1/documents/DOC-100/status");
  assert.deepEqual(calls.posts[0].request, {
    status: "approved",
    expected_revision: 2,
    reason: "accepted",
  });
  assert.ok(calls.posts[0].idempotencyKey);
});

const PDF_BYTES = new TextEncoder().encode("%PDF-1.7\npreview evidence\n%%EOF\n");
const PDF_HASH = "sha256:" + createHash("sha256").update(PDF_BYTES).digest("hex");

function selectedPdf() {
  return {
    blob: new Blob([PDF_BYTES], { type: "application/pdf" }),
    name: "evidence.pdf",
    contentType: "application/pdf",
    byteSize: PDF_BYTES.byteLength,
    contentHash: PDF_HASH,
  };
}

function contentVersion(overrides: Record<string, unknown> = {}) {
  return {
    document_id: "DOC-100",
    version: 1,
    document_revision: 2,
    content_hash: PDF_HASH,
    content_type: "application/pdf",
    byte_size: PDF_BYTES.byteLength,
    original_filename: "evidence.pdf",
    uploaded_at: "2026-11-12T10:00:00+00:00",
    uploaded_by: "user-1",
    ...overrides,
  };
}

test("content version parsing keeps only server-derived facts", () => {
  const parsed = parseDocumentContentVersion(contentVersion());
  assert.equal(parsed.version, 1);
  assert.equal(parsed.contentHash, PDF_HASH);
  assert.equal(parsed.byteSize, PDF_BYTES.byteLength);
  assert.throws(() => parseDocumentContentVersion(contentVersion({ version: 0 })), /INVALID_DOCUMENT_CONTENT_VERSION/);
  assert.throws(() => parseDocumentContentVersion(contentVersion({ content_hash: "md5:1" })), /INVALID_DOCUMENT_CONTENT_VERSION/);
  assert.throws(
    () => parseDocumentContentUpload({
      contract_version: DOCUMENT_CONTENT_API_VERSION,
      document_id: "DOC-OTHER",
      content: contentVersion(),
      storage_ref: "local:v1/x",
      idempotent_replay: false,
    }),
    /INVALID_DOCUMENT_CONTENT_RESPONSE/,
  );
});

test("local file validation mirrors the documented allow-list and size limit", () => {
  assert.equal(validateDocumentContent("a.pdf", "application/pdf", 10), null);
  assert.equal(validateDocumentContent("a.pdf", "application/pdf", 0), "EMPTY_DOCUMENT_CONTENT");
  assert.equal(validateDocumentContent("a.pdf", "application/pdf", 25 * 1024 * 1024 + 1), "DOCUMENT_CONTENT_TOO_LARGE");
  assert.equal(validateDocumentContent("a.html", "text/html", 10), "DOCUMENT_CONTENT_TYPE_REJECTED");
  // Browsers may leave type empty; the extension is then the documented hint.
  assert.equal(resolveDocumentContentType("scan.PNG", ""), "image/png");
  assert.equal(resolveDocumentContentType("notes.unknown", ""), null);
  assert.equal(formatBytes(1536), "1.5 KB");
});

test("preparing a file derives the digest from its bytes, not from an input", async () => {
  const ok = await prepareDocumentContent({
    name: "evidence.pdf",
    type: "application/pdf",
    size: PDF_BYTES.byteLength,
    arrayBuffer: async () => PDF_BYTES.buffer as ArrayBuffer,
  });
  assert.equal(ok.ok, true);
  if (!ok.ok) return;
  assert.equal(ok.data.contentHash, PDF_HASH);
  assert.equal(ok.data.contentType, "application/pdf");
  assert.equal(await documentContentHash(PDF_BYTES.buffer as ArrayBuffer), PDF_HASH);

  const rejected = await prepareDocumentContent({
    name: "page.html",
    type: "text/html",
    size: 4,
    arrayBuffer: async () => new TextEncoder().encode("<p>").buffer as ArrayBuffer,
  });
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "DOCUMENT_CONTENT_TYPE_REJECTED");
});

test("upload sends the revision, content type, filename and idempotency key", async () => {
  let captured: { path: string; body: Blob; contentType: string; headers?: Record<string, string> } | null = null;
  const transport: ApiTransport = {
    async get() { throw new Error("unused"); },
    async post() { throw new Error("unused"); },
    async postBytes(path, body, contentType, _context, headers) {
      captured = { path, body, contentType, headers };
      return {
        ok: true,
        data: {
          contract_version: DOCUMENT_CONTENT_API_VERSION,
          document_id: "DOC-100",
          content: contentVersion(),
          storage_ref: "local:v1/aa/bb/cc/" + "a".repeat(64) + ".pdf",
          idempotent_replay: false,
        },
      } as ApiResult<unknown>;
    },
  } as ApiTransport;
  const result = await uploadDocumentContent(transport, CONTEXT, "DOC-100", selectedPdf(), {
    expectedRevision: 2,
    idempotencyKey: "upload-1",
  });
  assert.equal(result.ok, true);
  assert.ok(captured);
  const call = captured as { path: string; body: Blob; contentType: string; headers?: Record<string, string> };
  assert.equal(call.contentType, "application/pdf");
  assert.equal(call.headers?.["Idempotency-Key"], "upload-1");
  assert.equal(call.headers?.["X-Expected-Revision"], "2");
  const params = new URL(call.path, "http://localhost").searchParams;
  assert.equal(params.get("expected_revision"), "2");
  assert.equal(params.get("filename"), "evidence.pdf");
  assert.equal(params.get("content_type"), "application/pdf");
  assert.equal(params.get("idempotency_key"), "upload-1");
  assert.equal((call.body as Blob).size, PDF_BYTES.byteLength);
});

test("upload refuses to report success when the server digest differs", async () => {
  const transport: ApiTransport = {
    async get() { throw new Error("unused"); },
    async post() { throw new Error("unused"); },
    async postBytes() {
      return {
        ok: true,
        data: {
          contract_version: DOCUMENT_CONTENT_API_VERSION,
          document_id: "DOC-100",
          content: contentVersion({ content_hash: "sha256:" + "b".repeat(64) }),
          storage_ref: "local:v1/x",
          idempotent_replay: false,
        },
      } as ApiResult<unknown>;
    },
  } as ApiTransport;
  const result = await uploadDocumentContent(transport, CONTEXT, "DOC-100", selectedPdf(), {
    expectedRevision: 1,
    idempotencyKey: "upload-2",
  });
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "DOCUMENT_CONTENT_HASH_MISMATCH");
});

test("version listing parses the versioned envelope for the same document", async () => {
  const paths: string[] = [];
  const transport = {
    async get(path: string) {
      paths.push(path);
      return {
        ok: true,
        data: {
          contract_version: DOCUMENT_CONTENT_API_VERSION,
          document_id: "DOC-100",
          versions: [contentVersion(), contentVersion({ version: 2, document_revision: 4 })],
        },
      } as ApiResult<unknown>;
    },
    async post() { throw new Error("unused"); },
  } as unknown as ApiTransport;
  const result = await loadDocumentContentVersions(transport, CONTEXT, "DOC-100");
  assert.equal(paths[0], "/api/projects/project-1/documents/DOC-100/content/versions");
  assert.equal(result.ok, true);
  if (result.ok) assert.deepEqual(result.data.map((item) => item.version), [1, 2]);
});

test("download verifies the server digest against the received bytes", async () => {
  const binary = (contentSha256: string): DownloadedBinary => ({
    blob: new Blob([PDF_BYTES], { type: "application/pdf" }),
    contentType: "application/pdf",
    contentDisposition: "attachment; filename*=UTF-8''evidence.pdf",
    contentSha256,
    documentVersion: "2",
  });
  const paths: string[] = [];
  const matching: ApiTransport = {
    async get() { throw new Error("unused"); },
    async post() { throw new Error("unused"); },
    async download(path) {
      paths.push(path);
      return { ok: true, data: binary(PDF_HASH) };
    },
  };
  const ok = await downloadDocumentContent(matching, CONTEXT, "DOC-100", 2);
  assert.equal(paths[0], "/api/projects/project-1/documents/DOC-100/content/2");
  assert.equal(ok.ok, true);
  if (ok.ok) {
    assert.equal(ok.data.filename, "evidence.pdf");
    assert.equal(ok.data.contentHash, PDF_HASH);
  }
  assert.equal(downloadFilename("attachment; filename=\"report.pdf\"", "x"), "report.pdf");

  const tampered = await downloadDocumentContent({
    async get() { throw new Error("unused"); },
    async post() { throw new Error("unused"); },
    async download() { return { ok: true, data: binary("sha256:" + "c".repeat(64)) }; },
  }, CONTEXT, "DOC-100", 2);
  assert.equal(tampered.ok, false);
  if (!tampered.ok) assert.equal(tampered.error.code, "DOCUMENT_CONTENT_HASH_MISMATCH");

  const missing = await downloadDocumentContent({
    async get() { throw new Error("unused"); },
    async post() { throw new Error("unused"); },
    async download() { return { ok: true, data: binary("") }; },
  }, CONTEXT, "DOC-100", null);
  assert.equal(missing.ok, false);
  if (!missing.ok) assert.equal(missing.error.code, "DOCUMENT_CONTENT_HASH_MISSING");
});

function mountHost(selectors: Record<string, string> = {}) {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    // A named control only answers when the test declares its value; every other
    // lookup stays null so the unhandled paths keep their previous behaviour.
    querySelector: (selector: string) => (selector in selectors ? { value: selectors[selector] } : null),
    contains: () => true,
  };
  const fire = (
    type: string,
    target: Record<string, unknown>,
    eventInit: Record<string, unknown> = {},
  ): void => {
    const dataset = (target.dataset ?? {}) as Record<string, string>;
    const wrapper = {
      ...target,
      dataset,
      closest: (selector: string) => {
        if (selector === "[data-document-row]" && dataset.documentId) return wrapper;
        if (selector === "[data-document-tab]" && dataset.documentTab) return wrapper;
        if (selector.startsWith("[data-document-action]") && dataset.documentAction) return wrapper;
        if (selector === "[data-document-transition]" && dataset.documentTransition) return wrapper;
        return null;
      },
    };
    listeners.get(type)?.({ target: wrapper, ...eventInit } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    click: (target: Record<string, unknown>) => fire("click", target),
    change: (target: Record<string, unknown>) => fire("change", target),
    // the submit handler prevents the default and only accepts the page's own form,
    // which is what the real DOM guarantees; the stub says both here.
    submit: () => fire(
      "submit",
      { matches: (selector: string) => selector === "[data-document-form]" },
      { preventDefault: () => {} },
    ),
  };
}

const tick = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

test("the mounted register reads versions only when the Content tab is opened", async () => {
  const paths: string[] = [];
  const transport = {
    async get(path: string) {
      paths.push(path);
      if (path.endsWith("/content/versions")) {
        return {
          ok: true,
          data: {
            contract_version: DOCUMENT_CONTENT_API_VERSION,
            document_id: "DOC-100",
            versions: [contentVersion()],
          },
        } as ApiResult<unknown>;
      }
      if (path.endsWith("/history")) {
        return { ok: true, data: { contract_version: DOCUMENT_API_VERSION, events: [] } } as ApiResult<unknown>;
      }
      return { ok: true, data: { contract_version: DOCUMENT_API_VERSION, documents: [DOCUMENT] } } as ApiResult<unknown>;
    },
    async post() { throw new Error("unused"); },
  } as unknown as ApiTransport;
  const { host, click } = mountHost();
  mountWorkspaceDocumentsPage(host, {
    transport,
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: true,
  });
  await tick();
  assert.equal((host as unknown as { dataset: Record<string, string> }).dataset.documentsStatus, "loaded");
  assert.match(host.innerHTML, /data-document-row data-document-id="DOC-100"/);
  assert.equal(paths.filter((path) => path.endsWith("/content/versions")).length, 0);

  click({ dataset: { documentId: "DOC-100" } });
  await tick();
  click({ dataset: { documentTab: "content" } });
  await tick();
  await tick();
  assert.ok(paths.some((path) => path.endsWith("/documents/DOC-100/content/versions")));
  assert.match(host.innerHTML, /data-document-content/);
  assert.match(host.innerHTML, /data-document-version="1"/);
  assert.match(host.innerHTML, /evidence\.pdf/);
  assert.match(host.innerHTML, /Upload as new version/);
});

test("the document shortcut menu mirrors the Help commands the service can run", () => {
  const items = documentContextMenuItems("en", { hasSelection: true, canWrite: true });
  assert.deepEqual(items.map((item) => item.command), ["document.add", "document.launch", "document.details"]);
  assert.deepEqual(items.map((item) => item.label), ["Add", "Launch", "WP & Doc Details"]);
  assert.equal(items[0].icon, "plus");
  assert.equal(items[1].icon, "open");
  assert.equal(items[2].icon, "details");
  assert.equal(items[2].separatorBefore, true);
  for (const item of items) {
    assert.equal(item.disabled, false);
    assert.equal(item.reason, undefined);
  }
  // Delete, cut, copy and paste from Help p.814 have no document delete,
  // duplicate or move route, so they must not appear as inert commands.
  for (const command of ["document.delete", "document.cut", "document.copy", "document.paste"]) {
    assert.equal(items.some((item) => item.command === command), false);
  }
});

test("the document shortcut menu disables selection commands without a record", () => {
  const items = documentContextMenuItems("en", { hasSelection: false, canWrite: true });
  assert.equal(items[0].disabled, false);
  assert.equal(items[1].disabled, true);
  assert.equal(items[2].disabled, true);
  assert.match(items[1].reason ?? "", /not available for the selected record/);
  assert.match(items[2].reason ?? "", /not available for the selected record/);
});

test("the document shortcut menu explains a read-only account and localizes to Persian", () => {
  const readOnly = documentContextMenuItems("en", { hasSelection: true, canWrite: false });
  assert.equal(readOnly[0].disabled, true);
  assert.match(readOnly[0].reason ?? "", /permission to change/);
  assert.equal(readOnly[1].disabled, false);

  const fa = documentContextMenuItems("fa", { hasSelection: false, canWrite: false });
  assert.deepEqual(fa.map((item) => item.label), ["افزودن", "اجرا", "جزئیات WP و سند"]);
  assert.match(fa[0].reason ?? "", /اجازهٔ تغییر/);
  assert.match(fa[1].reason ?? "", /در دسترس نیست/);
});

// DOC-002: Help's Deliverable checkbox is one boolean on the record; the register
// shows it, the filter narrows on it, and the editor writes exactly what is ticked.
test("the deliverable flag parses from the record and an absent key reads as unchecked", () => {
  // The stored fixture predates the flag, which is the migration case: absence is off.
  assert.equal(parseDocument(DOCUMENT).deliverable, false);
  assert.equal(parseDocument({ ...DOCUMENT, deliverable: true }).deliverable, true);
  assert.equal(parseDocument({ ...DOCUMENT, deliverable: false }).deliverable, false);
  assert.throws(() => parseDocument({ ...DOCUMENT, deliverable: "yes" }), /INVALID_DOCUMENT_RECORD/);
  assert.throws(() => parseDocument({ ...DOCUMENT, deliverable: 1 }), /INVALID_DOCUMENT_RECORD/);
});

test("the deliverable flag rides both write payloads and is never inferred from text", () => {
  assert.equal(buildDocumentPayload(input(), "draft").deliverable, false);
  assert.equal(buildDocumentPayload(input({ deliverable: true }), "draft").deliverable, true);
  assert.equal(buildDocumentPayload(input({ deliverable: "yes" }), "draft").deliverable, false);
  assert.equal(buildDocumentPayload(input({ deliverable: undefined }), "draft").deliverable, false);
});

test("the register sends the deliverable filter only when the operator picks one", async () => {
  const path = async (filters: Record<string, string>) => {
    const calls = emptyCalls();
    await loadDocuments(
      transportWith(
        { ok: true, data: { contract_version: DOCUMENT_API_VERSION, documents: [] } },
        calls,
      ),
      CONTEXT,
      { resourceType: "", status: "", search: "", deliverable: "", ...filters },
    );
    return calls.gets[0];
  };
  assert.equal(await path({}), "/api/projects/project-1/documents");
  assert.equal(await path({ deliverable: "true" }), "/api/projects/project-1/documents?deliverable=true");
  assert.equal(await path({ deliverable: "false" }), "/api/projects/project-1/documents?deliverable=false");
  assert.equal(
    await path({ resourceType: "rfi", search: "structural", deliverable: "true" }),
    "/api/projects/project-1/documents?resource_type=rfi&search=structural&deliverable=true",
  );
});

test("the mounted register renders the deliverable column, filter and Persian label", async () => {
  const transport = {
    async get() {
      return {
        ok: true,
        data: { contract_version: DOCUMENT_API_VERSION, documents: [DOCUMENT] },
      } as ApiResult<unknown>;
    },
    async post() { throw new Error("unused"); },
  } as unknown as ApiTransport;

  const { host } = mountHost();
  mountWorkspaceDocumentsPage(host, { transport, context: CONTEXT, locale: "en", canWrite: true, canApprove: true });
  await tick();
  assert.match(host.innerHTML, /<th>Deliverable<\/th>/);
  assert.match(host.innerHTML, /class="cp-document-deliverable" data-deliverable="no">No</);
  assert.match(host.innerHTML, /<select name="document-filter-deliverable">/);

  const faHost = mountHost();
  mountWorkspaceDocumentsPage(faHost.host, { transport, context: CONTEXT, locale: "fa", canWrite: true, canApprove: true });
  await tick();
  assert.ok(faHost.host.innerHTML.includes("قابل تحویل"), "Persian deliverable label is rendered");
  assert.match(faHost.host.innerHTML, /data-deliverable="no">خیر</);
});

test("the apply-filters action reads the deliverable select into the next request", async () => {
  const paths: string[] = [];
  const transport = {
    async get(path: string) {
      paths.push(path);
      return {
        ok: true,
        data: { contract_version: DOCUMENT_API_VERSION, documents: [DOCUMENT] },
      } as ApiResult<unknown>;
    },
    async post() { throw new Error("unused"); },
  } as unknown as ApiTransport;
  const { host, click } = mountHost({ "[name=document-filter-deliverable]": "true" });
  mountWorkspaceDocumentsPage(host, { transport, context: CONTEXT, locale: "en", canWrite: true, canApprove: true });
  await tick();
  paths.length = 0;
  click({ dataset: { documentAction: "apply-filters" } });
  await tick();
  assert.ok(paths.some((path) => path.includes("deliverable=true")), paths.join(","));
});

test("the deliverable checkbox drives the saved record and resets from the stored flag", async () => {
  const puts: Record<string, unknown>[] = [];
  // stored is the database: the put writes it, every read comes back from it, so the
  // register and the editor can only show the flag the store actually holds.
  let stored: Record<string, unknown> = { ...DOCUMENT };
  const transport = {
    async get(path: string) {
      if (path.endsWith("/history")) {
        return { ok: true, data: { contract_version: DOCUMENT_API_VERSION, events: [] } } as ApiResult<unknown>;
      }
      return {
        ok: true,
        data: { contract_version: DOCUMENT_API_VERSION, documents: [stored] },
      } as ApiResult<unknown>;
    },
    async post() { throw new Error("unused"); },
    async put(_path: string, request: unknown) {
      const payload = request as Record<string, unknown>;
      stored = { ...stored, deliverable: payload.deliverable, revision: (stored.revision as number) + 1 };
      puts.push(payload);
      return { ok: true, data: stored } as ApiResult<unknown>;
    },
  } as unknown as ApiTransport;
  const { host, click, change, submit } = mountHost();
  mountWorkspaceDocumentsPage(host, { transport, context: CONTEXT, locale: "en", canWrite: true, canApprove: true });
  await tick();

  click({ dataset: { documentId: "DOC-100" } });
  await tick();
  click({ dataset: { documentAction: "edit" } });
  await tick();
  assert.match(host.innerHTML, /<input type="checkbox" name="document-deliverable"/);
  // the stored record has no flag, so the editor opens unchecked rather than guessing
  assert.equal(/name="document-deliverable" checked/.test(host.innerHTML), false);

  change({ name: "document-deliverable", checked: true });
  submit();
  await tick();
  await tick();
  assert.equal(puts.length, 1);
  assert.equal(puts[0].deliverable, true);
  assert.equal(puts[0].expected_revision, 2);
  assert.match(host.innerHTML, /class="cp-document-deliverable" data-deliverable="yes">Yes</);

  // and a fresh edit starts from what the store says, not from the last request
  click({ dataset: { documentAction: "edit" } });
  await tick();
  assert.match(host.innerHTML, /name="document-deliverable" checked/);

  // unticking saves the record back as a non-deliverable rather than leaving it stuck
  change({ name: "document-deliverable", checked: false });
  submit();
  await tick();
  await tick();
  assert.equal(puts.length, 2);
  assert.equal(puts[1].deliverable, false);
  assert.equal(puts[1].expected_revision, 3);
  assert.match(host.innerHTML, /class="cp-document-deliverable" data-deliverable="no">No</);
});

