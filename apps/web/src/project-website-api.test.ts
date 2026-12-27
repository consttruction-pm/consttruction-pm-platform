/**
 * The Project Web Site typed client (p6-project-website.v1), asserted against the wire documents
 * the server routes emit in tests/test_project_website_routes.py and
 * tests/test_project_website_production_composition.py.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import {
  PROJECT_WEBSITE_API_VERSION,
  WEBSITE_BLANK_DRAFT,
  WEBSITE_PRIVILEGE,
  graphicsSelection,
  deleteProjectWebsite,
  deleteProjectWebsiteScheme,
  effectiveWebsiteTopics,
  listProjectWebsites,
  publishProjectWebsite,
  reportsSelection,
  saveProjectWebsiteScheme,
  updateProjectWebsite,
  websiteDirectoryProblem,
  websiteFileUrl,
  websiteGraphicsPath,
  websitePublishBody,
  websiteReportsPath,
  websiteRefusalText,
  websiteSchemeBody,
  websitesPath,
  WEBSITE_ELEMENT_FIELDS,
  blankWebsiteElementDraft,
  schemeElementsSelection,
  websiteElementDeclarations,
  websiteElementDraft,
  type WebsiteDraft,
  type WebsiteListing,
  type WebsiteScheme,
  type WebsiteSchemeDraft,
} from "./project-website-api.js";

const context: ProjectContext = { tenant_id: "T1", project_id: "P/W", revision: 3 };
const BASE = websitesPath(context);

const SCHEME: WebsiteScheme = {
  contract_version: PROJECT_WEBSITE_API_VERSION,
  scheme_id: "default",
  name: "Default",
  splash_text: "Project Web Site",
  accent_color: "#1f5f8b",
  background_color: "#ffffff",
  font_family: "sans",
  is_default: true,
  revision: 1,
  created_at: "2026-12-20T09:00:00+00:00",
  updated_at: "2026-12-20T09:00:00+00:00",
};

const SITE = {
  contract_version: PROJECT_WEBSITE_API_VERSION,
  website_id: "ws-1",
  directory: "riverside",
  name: "Riverside Web Site",
  description: "Snapshot",
  scheme_id: "default",
  scheme_name: "Default",
  topics: ["general", "dates"],
  auto_launch_preview: false,
  revision: 1,
  page_count: 8,
  published_by: "u1",
  published_at: "2026-12-20T09:00:00+00:00",
  created_at: "2026-12-20T09:00:00+00:00",
  updated_at: "2026-12-20T09:00:00+00:00",
  entry_path: "index.html",
  file_count: 8,
};

const LISTING = {
  contract_version: PROJECT_WEBSITE_API_VERSION,
  privilege: WEBSITE_PRIVILEGE,
  websites: [SITE],
  schemes: [SCHEME],
  topics: [
    { value: "general", label: "General Activity Information" },
    { value: "status", label: "Status" },
  ],
  fonts: ["sans", "serif", "monospace"],
  limits: { name_max: 120, description_max: 500, scheme_name_max: 60, splash_text_max: 200, directory_max: 64 },
};

function refusal(code: string, details?: Record<string, unknown>): ClientError {
  return {
    code,
    retryable: false,
    message_key: `error.project_website.${code.toLowerCase()}`,
    available_actions: [],
    ...(details ? { details } : {}),
  };
}

type Call = { body: unknown; method: string; path: string };

function fakeTransport(handlers: {
  get?: (path: string) => ApiResult<unknown>;
  post?: (path: string, body: unknown) => ApiResult<unknown>;
  patch?: (path: string, body: unknown) => ApiResult<unknown>;
  delete?: (path: string, body: unknown) => ApiResult<unknown>;
}): { calls: Call[]; transport: ApiTransport } {
  const calls: Call[] = [];
  const transport = {
    get: async (path: string) => {
      calls.push({ body: undefined, method: "GET", path });
      return handlers.get ? handlers.get(path) : { ok: false, error: refusal("WEBSITE_NOT_FOUND") };
    },
    post: async (path: string, body: unknown) => {
      calls.push({ body, method: "POST", path });
      return handlers.post ? handlers.post(path, body) : { ok: false, error: refusal("WEBSITE_BODY_INVALID") };
    },
    patch: async (path: string, body: unknown) => {
      calls.push({ body, method: "PATCH", path });
      return handlers.patch ? handlers.patch(path, body) : { ok: false, error: refusal("WEBSITE_BODY_INVALID") };
    },
    delete: async (path: string, body: unknown) => {
      calls.push({ body, method: "DELETE", path });
      return handlers.delete ? handlers.delete(path, body) : { ok: false, error: refusal("WEBSITE_NOT_FOUND") };
    },
  } as unknown as ApiTransport;
  return { calls, transport };
}

const draft: WebsiteDraft = {
  name: " Riverside Web Site ",
  description: " Snapshot ",
  directory: " riverside ",
  scheme_id: "default",
  topics: ["dates", "general"],
  include_graphics: false,
  activity_layouts: [],
  tracking_layouts: [],
  include_reports: false,
  report_ids: [],
  auto_launch_preview: true,
  overwrite: false,
};

const GRAPHICS_READ = {
  contract_version: PROJECT_WEBSITE_API_VERSION,
  privilege: WEBSITE_PRIVILEGE,
  families: ["activity", "tracking"],
  activity: [
    {
      layout_id: "act:default",
      name: "Activity Table (default)",
      family: "activity",
      columns: [{ field_id: "activity.id", header: "Activity ID" }],
    },
  ],
  tracking: [
    {
      layout_id: "trk:late",
      name: "Late Activities",
      family: "tracking",
      columns: [{ field_id: "activity.name", header: "Activity Name" }],
    },
  ],
};

test("paths encode the project, website and file segments", () => {
  assert.equal(BASE, "/api/projects/P%2FW/p6/project-websites");
  assert.equal(websitesPath(context, "schemes"), `${BASE}/schemes`);
  assert.equal(
    websiteFileUrl(context, "ws-1", "activities/A 100.html"),
    `${BASE}/ws-1/files/activities/A%20100.html`,
  );
  assert.equal(websiteFileUrl(context, "ws-1"), `${BASE}/ws-1/files/index.html`);
});

test("topic and body builders carry Help's auto-General rule and trimmed fields", () => {
  assert.deepEqual(effectiveWebsiteTopics([]), ["general"]);
  assert.deepEqual(effectiveWebsiteTopics(["resources", "dates"]), ["dates", "resources"]);
  const body = websitePublishBody(draft);
  assert.deepEqual(body, {
    name: "Riverside Web Site",
    description: "Snapshot",
    directory: "riverside",
    scheme_id: "default",
    topics: ["general", "dates"],
    include_graphics: false,
    activity_layouts: [],
    tracking_layouts: [],
    include_reports: false,
    report_ids: [],
    auto_launch_preview: true,
    overwrite: false,
  });
  assert.deepEqual(
    websiteSchemeBody({
      name: " Ocean ",
      splash_text: "Hi",
      accent_color: "#004466",
      background_color: "#ffffff",
      font_family: "serif",
      elements: {},
    }),
    {
      name: "Ocean",
      splash_text: "Hi",
      accent_color: "#004466",
      background_color: "#ffffff",
      font_family: "serif",
      // The dialog's element half always rides along; an untouched dialog sends an empty map.
      elements: {},
    },
  );
});

test("directory validation refuses paths and empty names", () => {
  assert.equal(websiteDirectoryProblem("riverside-site"), null);
  assert.match(websiteDirectoryProblem("") ?? "", /Publish Directory/);
  assert.match(websiteDirectoryProblem("../etc") ?? "", /cannot be a path/);
  assert.match(websiteDirectoryProblem("a/b") ?? "", /cannot be a path/);
});

test("listProjectWebsites parses the composed listing and rejects a foreign contract", async () => {
  const { calls, transport } = fakeTransport({ get: () => ({ ok: true, data: LISTING }) });
  const result = await listProjectWebsites(transport, context);
  assert.equal(result.ok, true);
  if (result.ok) {
    const listing: WebsiteListing = result.data;
    assert.equal(listing.privilege, WEBSITE_PRIVILEGE);
    assert.equal(listing.websites[0]?.website_id, "ws-1");
    assert.equal(listing.schemes[0]?.scheme_id, "default");
    assert.deepEqual(listing.topics.map((topic) => topic.value), ["general", "status"]);
  }
  assert.equal(calls[0]?.path, BASE);

  const bad = fakeTransport({ get: () => ({ ok: true, data: { ...LISTING, contract_version: "other" } }) });
  const refused = await listProjectWebsites(bad.transport, context);
  assert.equal(refused.ok, false);
  if (!refused.ok) assert.equal(refused.error.code, "WEBSITE_BODY_INVALID");
});

test("publish posts the draft and reads the server's replaced flag", async () => {
  const { calls, transport } = fakeTransport({
    post: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, replaced: false, website: SITE } }),
  });
  const result = await publishProjectWebsite(transport, context, draft);
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.data.replaced, false);
    assert.equal(result.data.website.website_id, "ws-1");
  }
  assert.equal(calls[0]?.method, "POST");
  assert.equal(calls[0]?.path, BASE);
  assert.deepEqual(calls[0]?.body, websitePublishBody(draft));
});

test("a directory conflict keeps the server's code and details", async () => {
  const { transport } = fakeTransport({
    post: () => ({ ok: false, error: refusal("WEBSITE_DIRECTORY_NOT_EMPTY", { website_id: "ws-1" }) }),
  });
  const result = await publishProjectWebsite(transport, context, draft);
  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.equal(result.error.code, "WEBSITE_DIRECTORY_NOT_EMPTY");
    assert.equal((result.error.details as Record<string, unknown> | undefined)?.website_id, "ws-1");
  }
});

test("update sends the revision and surfaces a stale-revision refusal", async () => {
  const ok = fakeTransport({
    patch: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, website: { ...SITE, revision: 2 } } }),
  });
  const updated = await updateProjectWebsite(ok.transport, context, "ws-1", draft, 1);
  assert.equal(updated.ok, true);
  if (updated.ok) assert.equal(updated.data.website.revision, 2);
  assert.equal(ok.calls[0]?.method, "PATCH");
  assert.equal(ok.calls[0]?.path, `${BASE}/ws-1`);
  assert.equal((ok.calls[0]?.body as Record<string, unknown>).revision, 1);

  const stale = fakeTransport({ patch: () => ({ ok: false, error: refusal("WEBSITE_STALE_REVISION") }) });
  const refused = await updateProjectWebsite(stale.transport, context, "ws-1", draft, 1);
  assert.equal(refused.ok, false);
  if (!refused.ok) assert.equal(refused.error.code, "WEBSITE_STALE_REVISION");
});

test("delete calls carry the website id and scheme routes match the boundary", async () => {
  const site = fakeTransport({
    delete: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, deleted: "ws-1" } }),
  });
  const removed = await deleteProjectWebsite(site.transport, context, "ws-1", 4);
  assert.equal(removed.ok, true);
  assert.equal(site.calls[0]?.path, `${BASE}/ws-1`);
  assert.deepEqual(site.calls[0]?.body, { revision: 4 });

  const scheme = fakeTransport({
    delete: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, deleted: "ocean" } }),
  });
  const dropped = await deleteProjectWebsiteScheme(scheme.transport, context, "ocean");
  assert.equal(dropped.ok, true);
  assert.equal(scheme.calls[0]?.path, `${BASE}/schemes/ocean`);
});

test("saveProjectWebsiteScheme posts to /schemes and reads created vs replaced", async () => {
  const created = fakeTransport({
    post: () => ({
      ok: true,
      data: { contract_version: PROJECT_WEBSITE_API_VERSION, created: true, scheme: { ...SCHEME, scheme_id: "ocean", name: "Ocean" } },
    }),
  });
  const first = await saveProjectWebsiteScheme(created.transport, context, {
    name: "Ocean", splash_text: "Welcome", accent_color: "#004466", background_color: "#ffffff", font_family: "serif",
    elements: {},
  });
  assert.equal(first.ok, true);
  if (first.ok) {
    assert.equal(first.data.created, true);
    assert.equal(first.data.scheme.scheme_id, "ocean");
  }
  assert.equal(created.calls[0]?.path, `${BASE}/schemes`);
});

test("refusal sentences are bilingual and name the conflict", () => {
  const en = websiteRefusalText("en-US", refusal("WEBSITE_DIRECTORY_NOT_EMPTY"));
  assert.match(en, /Overwrite/);
  const fa = websiteRefusalText("fa-IR", refusal("WEBSITE_DIRECTORY_NOT_EMPTY"));
  assert.match(fa, /بازنویسی/);
  assert.match(websiteRefusalText("en", refusal("WEBSITE_STALE_REVISION")), /reload/);
  assert.match(websiteRefusalText("en", refusal("SOMETHING_ELSE")), /SOMETHING_ELSE/);
});


// ------------------------------------------------------------------- Graphics tab (PUB-001b)

const ASSIGNED: WebsiteDraft = {
  ...draft,
  include_graphics: true,
  activity_layouts: ["act:default"],
  tracking_layouts: ["trk:late"],
  include_reports: true,
  report_ids: ["rep-late"],
};

test("graphicsSelection keeps the tick and the ids in step in both directions", () => {
  // Help printed p.85 of 187: the tick is what carries the layouts, so an id implies it and clearing it
  // drops them. The server refuses the combination the dialog could never have produced.
  assert.deepEqual(graphicsSelection(ASSIGNED), {
    include_graphics: true,
    activity_layouts: ["act:default"],
    tracking_layouts: ["trk:late"],
  });
  assert.deepEqual(graphicsSelection({ ...draft, include_graphics: false, activity_layouts: [], tracking_layouts: [] }), {
    include_graphics: false,
    activity_layouts: [],
    tracking_layouts: [],
  });
  assert.deepEqual(graphicsSelection({ ...draft, include_graphics: false, activity_layouts: ["act:default"], tracking_layouts: [] }), {
    include_graphics: true,
    activity_layouts: ["act:default"],
    tracking_layouts: [],
  });
  assert.deepEqual(graphicsSelection({ ...draft, include_graphics: true, activity_layouts: [], tracking_layouts: [] }), {
    include_graphics: true,
    activity_layouts: [],
    tracking_layouts: [],
  });
});

test("the blank draft asks for no graphics and the read lives under the website namespace", () => {
  assert.equal(WEBSITE_BLANK_DRAFT.include_graphics, false);
  assert.deepEqual([...WEBSITE_BLANK_DRAFT.activity_layouts], []);
  assert.deepEqual([...WEBSITE_BLANK_DRAFT.tracking_layouts], []);
  assert.equal(websiteGraphicsPath(context), `${BASE}/graphics`);
});

test("publish and update bodies always name the three Graphics keys", async () => {
  const posted = fakeTransport({
    post: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, replaced: false, website: SITE } }),
  });
  await publishProjectWebsite(posted.transport, context, ASSIGNED);
  const body = posted.calls[0]?.body as Record<string, unknown>;
  assert.equal(body.include_graphics, true);
  assert.deepEqual(body.activity_layouts, ["act:default"]);
  assert.deepEqual(body.tracking_layouts, ["trk:late"]);

  const patched = fakeTransport({
    patch: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, website: { ...SITE, revision: 2 } } }),
  });
  await updateProjectWebsite(
    patched.transport,
    context,
    "ws-1",
    { ...draft, include_graphics: true, activity_layouts: [], tracking_layouts: ["trk:late"] },
    1,
  );
  const patchBody = patched.calls[0]?.body as Record<string, unknown>;
  assert.deepEqual(patchBody.tracking_layouts, ["trk:late"]);
  assert.deepEqual(patchBody.activity_layouts, []);
  assert.equal(patchBody.revision, 1);

  // An untouched draft keeps the plain publish shape: the keys are present and off, never absent.
  const plain = fakeTransport({
    post: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, replaced: false, website: SITE } }),
  });
  await publishProjectWebsite(plain.transport, context, draft);
  assert.deepEqual(plain.calls[0]?.body, {
    name: "Riverside Web Site",
    description: "Snapshot",
    directory: "riverside",
    scheme_id: "default",
    topics: ["general", "dates"],
    include_graphics: false,
    activity_layouts: [],
    tracking_layouts: [],
    include_reports: false,
    report_ids: [],
    auto_launch_preview: true,
    overwrite: false,
  });
});

test("the listing carries the layout read, and its absence is a quiet empty group", async () => {
  const read = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, graphics: GRAPHICS_READ } }),
  });
  const got = await listProjectWebsites(read.transport, context);
  assert.equal(got.ok, true);
  if (got.ok) {
    assert.deepEqual(got.data.graphics?.families, ["activity", "tracking"]);
    assert.deepEqual((got.data.graphics?.activity ?? []).map((layout) => layout.layout_id), ["act:default"]);
    assert.deepEqual((got.data.graphics?.tracking ?? []).map((layout) => layout.columns), [
      [{ field_id: "activity.name", header: "Activity Name" }],
    ]);
  }

  const bare = fakeTransport({ get: () => ({ ok: true, data: LISTING }) });
  const missing = await listProjectWebsites(bare.transport, context);
  assert.equal(missing.ok, true);
  if (missing.ok) assert.equal(missing.data.graphics, undefined);
});

test("the Graphics refusals say what to do, in both locales", () => {
  assert.match(websiteRefusalText("en-US", refusal("WEBSITE_LAYOUT_NOT_FOUND")), /reload the dialog/);
  assert.match(websiteRefusalText("fa-IR", refusal("WEBSITE_LAYOUT_NOT_FOUND")), /بازخوانی/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_INCLUDE_GRAPHICS")), /Tick Include/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_TRACKING_LAYOUTS")), /Graphics tab/);
});


test("a pre-step-71 row parses without the keys and a malformed graphics read is refused", async () => {
  const legacy = fakeTransport({
    get: () => ({
      ok: true,
      data: {
        ...LISTING,
        websites: [{ ...SITE, include_graphics: undefined, activity_layouts: undefined, tracking_layouts: undefined, graphics: undefined }],
      },
    }),
  });
  const read = await listProjectWebsites(legacy.transport, context);
  assert.equal(read.ok, true);
  if (read.ok) {
    const row = read.data.websites[0] as unknown as Record<string, unknown>;
    assert.equal("include_graphics" in row, false);
    assert.equal(row.activity_layouts, undefined);
    assert.equal(read.data.graphics, undefined);
  }

  const broken = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, graphics: { ...GRAPHICS_READ, activity: [{ layout_id: "act:x" }] } } }),
  });
  const refused = await listProjectWebsites(broken.transport, context);
  assert.equal(refused.ok, false);
  if (!refused.ok) assert.equal(refused.error.code, "WEBSITE_BODY_INVALID");

  const brokenRow = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, websites: [{ ...SITE, activity_layouts: "act:x" }] } }),
  });
  const rowRefused = await listProjectWebsites(brokenRow.transport, context);
  assert.equal(rowRefused.ok, false);
  if (!rowRefused.ok) assert.equal(rowRefused.error.code, "WEBSITE_BODY_INVALID");
});


// ------------------------------------------------------------------- Reports tab (PUB-001c)

/** ``GET /p6/project-websites/reports``: the definitions the deployment can offer, with their runs. */
const REPORTS_READ = {
  contract_version: PROJECT_WEBSITE_API_VERSION,
  privilege: WEBSITE_PRIVILEGE,
  subjects: [
    { value: "activities", label: "Activities" },
    { value: "resources", label: "Resources" },
  ],
  reports: [
    {
      report_id: "rep-late",
      name: "Late Activities",
      subject: "activities",
      columns: [
        { field_id: "activity_id", header: "Activity ID" },
        { field_id: "name", header: "Activity Name" },
      ],
      run_id: "run-9",
      generated_at: "2026-12-25T10:00:00+00:00",
      stored_row_count: 4,
    },
    {
      report_id: "rep-resource",
      name: "Resource Register",
      subject: "resources",
      columns: [{ field_id: "resource_id", header: "Resource ID" }],
      run_id: "",
      generated_at: "",
      stored_row_count: 0,
    },
  ],
};

test("reportsSelection keeps the tick and the ids in step in both directions", () => {
  // Help printed p.129 of 187 puts the tick and the Report Name list in the same tab, and the server
  // refuses names without the tick, so the body says "off" with an empty list rather than a half state.
  assert.deepEqual(reportsSelection(ASSIGNED), { include_reports: true, report_ids: ["rep-late"] });
  assert.deepEqual(
    reportsSelection({ ...draft, include_reports: false, report_ids: [] }),
    { include_reports: false, report_ids: [] },
  );
  assert.deepEqual(
    reportsSelection({ ...draft, include_reports: false, report_ids: ["rep-late"] }),
    { include_reports: true, report_ids: ["rep-late"] },
  );
  assert.deepEqual(
    reportsSelection({ ...draft, include_reports: true, report_ids: [] }),
    { include_reports: true, report_ids: [] },
  );
});

test("the blank draft asks for no reports and the read lives under the website namespace", () => {
  assert.equal(WEBSITE_BLANK_DRAFT.include_reports, false);
  assert.deepEqual([...WEBSITE_BLANK_DRAFT.report_ids], []);
  assert.equal(websiteReportsPath(context), `${BASE}/reports`);
});

test("publish and update bodies name the Reports keys beside the Graphics keys", async () => {
  const posted = fakeTransport({
    post: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, replaced: false, website: SITE } }),
  });
  await publishProjectWebsite(posted.transport, context, ASSIGNED);
  const body = posted.calls[0]?.body as Record<string, unknown>;
  assert.equal(body.include_reports, true);
  assert.deepEqual(body.report_ids, ["rep-late"]);
  // The two tabs are independent: an assignment on one does not silently switch the other on.
  assert.equal(body.include_graphics, true);

  const patched = fakeTransport({
    patch: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, website: { ...SITE, revision: 2 } } }),
  });
  await updateProjectWebsite(
    patched.transport,
    context,
    "ws-1",
    { ...draft, include_reports: true, report_ids: ["rep-resource"] },
    1,
  );
  const patchBody = patched.calls[0]?.body as Record<string, unknown>;
  assert.deepEqual(patchBody.report_ids, ["rep-resource"]);
  assert.equal(patchBody.include_reports, true);
  assert.deepEqual(patchBody.activity_layouts, []);

  const plain = fakeTransport({
    post: () => ({ ok: true, data: { contract_version: PROJECT_WEBSITE_API_VERSION, replaced: false, website: SITE } }),
  });
  await publishProjectWebsite(plain.transport, context, draft);
  assert.equal(plain.calls[0]?.body && Object.hasOwn(plain.calls[0].body as object, "include_reports"), true);
});

test("the listing carries the report read, and its absence is a quiet empty tab", async () => {
  const read = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, reports: REPORTS_READ } }),
  });
  const got = await listProjectWebsites(read.transport, context);
  assert.equal(got.ok, true);
  if (got.ok) {
    assert.deepEqual(got.data.reports?.subjects, [
      { value: "activities", label: "Activities" },
      { value: "resources", label: "Resources" },
    ]);
    assert.deepEqual((got.data.reports?.reports ?? []).map((report) => report.report_id), ["rep-late", "rep-resource"]);
    assert.equal(got.data.reports?.reports[1]?.run_id, "");
    assert.deepEqual(got.data.reports?.reports[0]?.columns, [
      { field_id: "activity_id", header: "Activity ID" },
      { field_id: "name", header: "Activity Name" },
    ]);
  }

  const bare = fakeTransport({ get: () => ({ ok: true, data: LISTING }) });
  const missing = await listProjectWebsites(bare.transport, context);
  assert.equal(missing.ok, true);
  if (missing.ok) assert.equal(missing.data.reports, undefined);
});

test("the Reports refusals say what to do, in both locales", () => {
  assert.match(websiteRefusalText("en-US", refusal("WEBSITE_REPORT_NOT_FOUND")), /reload the dialog/);
  assert.match(websiteRefusalText("fa-IR", refusal("WEBSITE_REPORT_NOT_FOUND")), /بازخوانی/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_INCLUDE_REPORTS")), /Tick Include/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_REPORT_IDS")), /Reports tab/);
  assert.match(websiteRefusalText("fa-IR", refusal("INVALID_WEBSITE_REPORT_IDS")), /زبانهٔ Reports/);
});

test("a pre-step-72 row parses without the keys and a malformed reports read is refused", async () => {
  const legacy = fakeTransport({
    get: () => ({
      ok: true,
      data: { ...LISTING, websites: [{ ...SITE, include_reports: undefined, report_ids: undefined }], reports: undefined },
    }),
  });
  const read = await listProjectWebsites(legacy.transport, context);
  assert.equal(read.ok, true);
  if (read.ok) {
    const row = read.data.websites[0] as unknown as Record<string, unknown>;
    assert.equal("include_reports" in row, false);
    assert.equal(row.report_ids, undefined);
    assert.equal(read.data.reports, undefined);
  }

  const broken = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, reports: { ...REPORTS_READ, reports: [{ report_id: "rep-x" }] } } }),
  });
  const refused = await listProjectWebsites(broken.transport, context);
  assert.equal(refused.ok, false);
  if (!refused.ok) assert.equal(refused.error.code, "WEBSITE_BODY_INVALID");

  const brokenRow = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, websites: [{ ...SITE, report_ids: "rep-late" }] } }),
  });
  const rowRefused = await listProjectWebsites(brokenRow.transport, context);
  assert.equal(rowRefused.ok, false);
  if (!rowRefused.ok) assert.equal(rowRefused.error.code, "WEBSITE_BODY_INVALID");
});

// --------------------------------------------------------- Display Properties elements (PUB-001d)

const SCHEME_DRAFT: WebsiteSchemeDraft = {
  name: "Ocean",
  splash_text: "Welcome",
  accent_color: "#004466",
  background_color: "#ffffff",
  font_family: "serif",
  elements: {},
};

/** As migration step 74 stores it: every line answered, the untouched ones as null rather than as "". */
const STORED_STYLE = {
  color: "#123456",
  format_color: null,
  x: 8,
  y: -2,
  font: "serif",
  size: 12,
  bold: true,
  italic: null,
};

/** The server's own catalogue (``src/construction_pm/project_website.py``: WEBSITE_SCHEME_ELEMENTS,
 * ELEMENT_SELECTORS, ELEMENT_FIELDS, MIN/MAX_*), transcribed so the client is tested against what the
 * publisher actually answers rather than against a shape this file invented. */
const ELEMENT_VOCAB = {
  scheme_tabs: [
    { value: "splash", label: "Splash" },
    { value: "main", label: "Main Form" },
  ],
  scheme_elements: ([
    ["site-name", "splash", "Web Site Name", ["header.splash h1"]],
    ["splash-text", "splash", "Splash Text", ["header.splash p.splash-text"]],
    ["description", "splash", "Web Site Description", ["header.splash p.description"]],
    ["navigation", "main", "Navigation", ["nav.panes", "nav.panes a"]],
    ["page-heading", "main", "Page Heading", ["main h2"]],
    ["table-heading", "main", "Table Heading", ["main th"]],
    ["body-text", "main", "Body Text", ["main td"]],
  ] as [string, string, string, string[]][]).map(([value, tab, label, selectors]) => ({
    value,
    tab,
    label,
    fields: [...WEBSITE_ELEMENT_FIELDS],
    selectors,
  })),
  element_limits: { size_min: 6, size_max: 96, x_min: -200, x_max: 1200, y_min: -200, y_max: 800 },
};

test("the element map sends a blank line as null, which is the line the scheme keeps", () => {
  // Help printed p.167 of 187 states each line as a spec ("Specify a color for the selected item") and never
  // as a value, so an empty box means "no specification" — the one state that leaves the scheme's own colour
  // in place. Sending "" would be a colour the server refuses, sending 0 a real offset the page paints.
  const opened = blankWebsiteElementDraft();
  const sent = schemeElementsSelection({
    ...SCHEME_DRAFT,
    elements: {
      "page-heading": { ...opened, color: " #ffcc00 ", size: "30", x: "-4", bold: true },
      "site-name": opened,
    },
  });
  assert.deepEqual(sent.elements["page-heading"], {
    color: "#ffcc00",
    format_color: null,
    x: -4,
    y: null,
    font: null,
    size: 30,
    bold: true,
    italic: null,
  });
  assert.deepEqual(sent.elements["site-name"], {
    color: null,
    format_color: null,
    x: null,
    y: null,
    font: null,
    size: null,
    bold: null,
    italic: null,
  });
  assert.deepEqual(Object.keys(sent.elements), ["page-heading", "site-name"]);
});

test("an unparsable Location or Size rides out as typed so the server refuses it by name", () => {
  // Dropping the edit here would be the panel quietly losing keystrokes; the route's range rule
  // (MIN_ELEMENT_SIZE…MAX_ELEMENT_X) is the one that says which line is wrong.
  const sent = schemeElementsSelection({
    ...SCHEME_DRAFT,
    elements: { "body-text": { ...blankWebsiteElementDraft(), size: "9999", x: "12px" } },
  });
  assert.equal(sent.elements["body-text"]?.size, 9999);
  assert.equal(sent.elements["body-text"]?.x, "12px");
  // B and I are ticks: a flag that is not true goes out as false, never as the string the input held.
  const flags = schemeElementsSelection({
    ...SCHEME_DRAFT,
    elements: { "table-heading": { ...blankWebsiteElementDraft(), bold: "yes" as unknown as boolean, italic: false } },
  });
  assert.deepEqual(
    { bold: flags.elements["table-heading"]?.bold, italic: flags.elements["table-heading"]?.italic },
    { bold: false, italic: false },
  );
});

test("a stored element reads back into the same eight lines and sends out unchanged", () => {
  const draft = websiteElementDraft(STORED_STYLE);
  assert.deepEqual(draft, {
    color: "#123456",
    format_color: "",
    x: "8",
    y: "-2",
    font: "serif",
    size: "12",
    bold: true,
    italic: null,
  });
  assert.deepEqual(websiteElementDraft(undefined), blankWebsiteElementDraft());
  // The round trip is what makes an untouched save harmless: load a scheme, change nothing, save it again.
  assert.deepEqual(
    schemeElementsSelection({ ...SCHEME_DRAFT, elements: { "site-name": draft } }).elements["site-name"],
    STORED_STYLE,
  );
});

test("the sample's declarations are the page's own rule text, in the page's order", () => {
  // src/construction_pm/project_website.py:501-518 is what one element contributes to the published style block
  // (_scheme_element_rules, :924-941). The dialog previews through this function, so the same dialog line
  // cannot come to mean two different things in the preview and on the page.
  assert.equal(
    websiteElementDeclarations({
      color: "#ffcc00",
      format_color: "#001122",
      x: 4,
      y: null,
      font: "serif",
      size: 30,
      bold: true,
      italic: null,
    }),
    "background:#ffcc00;color:#001122;position:relative;left:4px;top:0px;font-family:Georgia, 'Times New Roman', serif;font-size:30px;font-weight:700",
  );
  assert.equal(websiteElementDeclarations({ ...blankStoredStyle(), italic: true }), "font-style:italic");
  assert.equal(websiteElementDeclarations(blankStoredStyle()), "");
  // A Font the renderer has no stack for paints nothing here; the route refuses it by name on save.
  assert.equal(websiteElementDeclarations({ ...blankStoredStyle(), font: "comic" }), "");
  // A zero offset is still an offset the published rule carries.
  assert.equal(websiteElementDeclarations({ ...blankStoredStyle(), x: 0 }), "position:relative;left:0px;top:0px");
});

test("the scheme body keeps the element map beside Help's own scheme fields", () => {
  const body = websiteSchemeBody({
    ...SCHEME_DRAFT,
    name: " Ocean ",
    elements: { "site-name": { ...blankWebsiteElementDraft(), color: "#abcdef" } },
  });
  assert.deepEqual(body, {
    name: "Ocean",
    splash_text: "Welcome",
    accent_color: "#004466",
    background_color: "#ffffff",
    font_family: "serif",
    elements: {
      "site-name": {
        color: "#abcdef",
        format_color: null,
        x: null,
        y: null,
        font: null,
        size: null,
        bold: null,
        italic: null,
      },
    },
  });
  // A dialog nobody opened still sends the key, so the route stores an empty map instead of reading a
  // contract from before step 74.
  assert.deepEqual(websiteSchemeBody(SCHEME_DRAFT).elements, {});
});

test("a stored scheme parses its elements and a pre-step-74 scheme parses without the key", async () => {
  const withElements = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, schemes: [{ ...SCHEME, elements: { "site-name": STORED_STYLE } }] } }),
  });
  const read = await listProjectWebsites(withElements.transport, context);
  assert.equal(read.ok, true);
  if (read.ok) assert.deepEqual(read.data.schemes[0]?.elements, { "site-name": STORED_STYLE });

  const legacy = fakeTransport({ get: () => ({ ok: true, data: { ...LISTING, schemes: [SCHEME] } }) });
  const old = await listProjectWebsites(legacy.transport, context);
  assert.equal(old.ok, true);
  if (old.ok) {
    const row = old.data.schemes[0] as unknown as Record<string, unknown>;
    assert.equal("elements" in row, false, "absent is not the same as empty");
  }

  const empty = fakeTransport({ get: () => ({ ok: true, data: { ...LISTING, schemes: [{ ...SCHEME, elements: {} }] } }) });
  const none = await listProjectWebsites(empty.transport, context);
  assert.equal(none.ok, true);
  if (none.ok) assert.deepEqual(none.data.schemes[0]?.elements, {});
});

test("one wrong element line refuses the whole listing instead of dropping that element", async () => {
  const refused = async (scheme: Record<string, unknown>) => {
    const transport = fakeTransport({ get: () => ({ ok: true, data: { ...LISTING, schemes: [scheme] } }) });
    const result = await listProjectWebsites(transport.transport, context);
    assert.equal(result.ok, false);
    if (!result.ok) assert.equal(result.error.code, "WEBSITE_BODY_INVALID");
  };
  await refused({ ...SCHEME, elements: { "site-name": { ...STORED_STYLE, size: "big" } } });
  await refused({ ...SCHEME, elements: { "site-name": { ...STORED_STYLE, bold: 1 } } });
  await refused({ ...SCHEME, elements: [] });
  await refused({ ...SCHEME, elements: { "": STORED_STYLE } });
  // A line the server leaves out is not a broken document: it is a line nobody specified, which is exactly
  // the state an element of a scheme that predates its own customization holds.
  const partial = fakeTransport({
    get: () => ({ ok: true, data: { ...LISTING, schemes: [{ ...SCHEME, elements: { "site-name": { color: "#123456" } } }] } }),
  });
  const read = await listProjectWebsites(partial.transport, context);
  assert.equal(read.ok, true);
  if (read.ok) assert.deepEqual(read.data.schemes[0]?.elements, { "site-name": { ...blankStoredStyle(), color: "#123456" } });
});

function blankStoredStyle() {
  return { color: null, format_color: null, x: null, y: null, font: null, size: null, bold: null, italic: null };
}

test("the element vocabulary arrives together or the panel is handed no inventory", async () => {
  const full = fakeTransport({ get: () => ({ ok: true, data: { ...LISTING, ...ELEMENT_VOCAB } }) });
  const read = await listProjectWebsites(full.transport, context);
  assert.equal(read.ok, true);
  if (read.ok) {
    assert.deepEqual(
      read.data.scheme_elements?.map((element) => element.value),
      ["site-name", "splash-text", "description", "navigation", "page-heading", "table-heading", "body-text"],
      "the client keeps the publisher's order, which is the dialog's tab order",
    );
    assert.deepEqual(read.data.scheme_elements?.[3]?.selectors, ["nav.panes", "nav.panes a"]);
    assert.deepEqual(read.data.scheme_tabs?.map((tab) => tab.value), ["splash", "main"]);
    assert.deepEqual(read.data.element_limits, ELEMENT_VOCAB.element_limits);
  }

  const broken = async (listing: Record<string, unknown>) => {
    const transport = fakeTransport({ get: () => ({ ok: true, data: { ...LISTING, ...listing } }) });
    const result = await listProjectWebsites(transport.transport, context);
    assert.equal(result.ok, false);
    if (!result.ok) assert.equal(result.error.code, "WEBSITE_BODY_INVALID");
  };
  await broken({ scheme_elements: ELEMENT_VOCAB.scheme_elements });
  await broken({ ...ELEMENT_VOCAB, scheme_elements: [] });
  await broken({
    ...ELEMENT_VOCAB,
    scheme_elements: [{ value: "logo", tab: "splash", label: "Logo", fields: ["glow"], selectors: [".logo"] }],
  });
  await broken({ ...ELEMENT_VOCAB, scheme_elements: [{ value: "logo", tab: "splash", label: "Logo", fields: ["color"], selectors: [] }] });
  await broken({ ...ELEMENT_VOCAB, element_limits: { ...ELEMENT_VOCAB.element_limits, size_min: "6" } });

  // None of the three is the honest reading of a deployment that predates PUB-001d.
  const without = fakeTransport({ get: () => ({ ok: true, data: { ...LISTING } }) });
  const old = await listProjectWebsites(without.transport, context);
  assert.equal(old.ok, true);
  if (old.ok) {
    assert.equal(old.data.scheme_elements, undefined);
    assert.equal(old.data.element_limits, undefined);
  }
});

test("the element refusals say which line to fix, in both locales", () => {
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_SCHEME_ELEMENTS")), /one entry per element/);
  assert.match(websiteRefusalText("fa-IR", refusal("INVALID_WEBSITE_SCHEME_ELEMENTS")), /بخش ویرایش طرح/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_SCHEME_ELEMENT")), /Item field/);
  assert.match(websiteRefusalText("fa-IR", refusal("INVALID_WEBSITE_SCHEME_ELEMENT")), /همان فهرست Item/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_ELEMENT_FIELD")), /eight lines/);
  assert.match(websiteRefusalText("fa-IR", refusal("INVALID_WEBSITE_ELEMENT_FIELD")), /هشت خط/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_ELEMENT_FLAG")), /are ticks/);
  assert.match(websiteRefusalText("fa-IR", refusal("INVALID_WEBSITE_ELEMENT_FLAG")), /تیک هستند/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_LOCATION")), /whole-number offset/);
  assert.match(websiteRefusalText("fa-IR", refusal("INVALID_WEBSITE_LOCATION")), /جابه‌جایی عدد صحیح/);
  assert.match(websiteRefusalText("en-US", refusal("INVALID_WEBSITE_SIZE")), /point size/);
  assert.match(websiteRefusalText("fa-IR", refusal("INVALID_WEBSITE_SIZE")), /عدد صحیح به پوینت/);
});
