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
  WEBSITE_PRIVILEGE,
  deleteProjectWebsite,
  deleteProjectWebsiteScheme,
  effectiveWebsiteTopics,
  listProjectWebsites,
  publishProjectWebsite,
  saveProjectWebsiteScheme,
  updateProjectWebsite,
  websiteDirectoryProblem,
  websiteFileUrl,
  websitePublishBody,
  websiteRefusalText,
  websiteSchemeBody,
  websitesPath,
  type WebsiteDraft,
  type WebsiteListing,
  type WebsiteScheme,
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
  auto_launch_preview: true,
  overwrite: false,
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
    auto_launch_preview: true,
    overwrite: false,
  });
  assert.deepEqual(websiteSchemeBody({ name: " Ocean ", splash_text: "Hi", accent_color: "#004466", background_color: "#ffffff", font_family: "serif" }), {
    name: "Ocean",
    splash_text: "Hi",
    accent_color: "#004466",
    background_color: "#ffffff",
    font_family: "serif",
  });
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
