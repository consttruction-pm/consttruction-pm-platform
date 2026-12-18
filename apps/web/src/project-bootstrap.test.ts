import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult } from "./client.js";
import { ProjectBootstrap, type ProjectBootstrapDependencies } from "./project-bootstrap.js";
import type { ProjectSummary, Session, SessionApi } from "./session-api.js";
import type { ProjectContext } from "./client.js";
import type { WorkspaceState } from "./workspace-model.js";
import type { WorkspaceReadClient } from "./workspace-read-api.js";

const session: Session = {
  session_id: "s1",
  user_id: "u1",
  tenant_id: "t1",
  roles: ["member"],
  expires_at: "2099-01-01T00:00:00Z",
};

const projects: ProjectSummary[] = [
  { project_id: "p1", tenant_id: "t1", name: "Project 1", revision: 1 },
  { project_id: "p2", tenant_id: "t1", name: "Project 2", revision: 2 },
];

const workspace = { context: { tenant_id: "t-authoritative", project_id: "p-authoritative", revision: 9 } } as WorkspaceState;

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data };
}

function error(code: string): ApiResult<never> {
  return {
    ok: false,
    error: { code, retryable: false, message_key: `error.${code.toLowerCase()}`, available_actions: [] },
  };
}

function deps(overrides: Partial<SessionApi> = {}): {
  dependencies: ProjectBootstrapDependencies;
  opened: string[];
  runtimeContexts: ProjectContext[];
  loadOptions: Array<{ locale?: string; primaryCalendarId?: string | null } | undefined>;
} {
  const opened: string[] = [];
  const runtimeContexts: ProjectContext[] = [];
  const loadOptions: Array<{ locale?: string; primaryCalendarId?: string | null } | undefined> = [];

  const sessionApi: SessionApi = {
    getSession: async () => ok(session),
    listProjects: async () => ok({ projects: [projects[0]] }),
    openProject: async (projectId) => {
      opened.push(projectId);
      return ok({
        context: {
          tenant_id: "t-authoritative",
          project_id: "p-authoritative",
          revision: 9,
          user_id: "u1",
        },
      });
    },
    createProject: async () => ok({
      context: {
        tenant_id: "t1",
        project_id: "new",
        revision: 0,
        user_id: "u1",
      },
    }),
    ...overrides,
  };

  const syncRuntime = {
    openProject: (tenant_id: string, project_id: string, revision: number) => {
      runtimeContexts.push({ tenant_id, project_id, revision });
      return { tenant_id, project_id, revision };
    },
  } as ProjectBootstrapDependencies["syncRuntime"];

  const workspaceReadClient = {
    load: async (context: ProjectContext, options?: { locale?: string; primaryCalendarId?: string | null }) => {
      loadOptions.push(options);
      return ok({
        context,
      } as WorkspaceState);
    },
  } as unknown as WorkspaceReadClient;

  return {
    dependencies: { sessionApi, syncRuntime, workspaceReadClient },
    opened,
    runtimeContexts,
    loadOptions,
  };
}

test("shared build workspace opens from its separate list and is not added to personal tabs", async () => {
  const shared: ProjectSummary = {
    project_id: "CUBI-DAM-001", tenant_id: "t1", name: "Shared Dam Build", revision: 1,
    primary_calendar_id: "DAM-CAL-5D",
  };
  const sharedOpened: string[] = [];
  const setup = deps({
    listProjects: async () => ok({ projects: [] }),
    listSharedProjects: async () => ok({ projects: [shared] }),
    openProject: async (projectId) => {
      sharedOpened.push(projectId);
      return ok({ context: { tenant_id: "t1", project_id: projectId, revision: 1, user_id: "u1" } });
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const state = await bootstrap.start("CUBI-DAM-001");
  assert.equal(state?.status, "ready");
  if (state?.status === "ready") assert.equal(state.sharedReference, true);
  assert.deepEqual(sharedOpened, ["CUBI-DAM-001"]);
  assert.deepEqual(bootstrap.openableProjects(), []);
  assert.deepEqual(bootstrap.projectTabs(), { open: [], active: "" });
  assert.deepEqual(setup.loadOptions, [{ locale: "en", primaryCalendarId: "DAM-CAL-5D" }]);
});

test("a shared reference project can be switched to without becoming a personal tab", async () => {
  const shared: ProjectSummary = {
    project_id: "CUBI-DAM-001", tenant_id: "t1", name: "Shared Dam Build", revision: 1,
    primary_calendar_id: "DAM-CAL-5D",
  };
  const opened: string[] = [];
  const setup = deps({
    listProjects: async () => ok({ projects: [projects[0]] }),
    listSharedProjects: async () => ok({ projects: [shared] }),
    openProject: async (projectId) => {
      opened.push(projectId);
      return ok({ context: { tenant_id: "t1", project_id: projectId, revision: 1, user_id: "u1" } });
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const first = await bootstrap.start();
  assert.equal(first?.status, "ready");
  assert.deepEqual(bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
  assert.deepEqual(bootstrap.sharedProjects().map((project) => project.project_id), ["CUBI-DAM-001"]);
  assert.deepEqual(bootstrap.openableProjects().map((project) => project.project_id), ["p1"]);

  const next = await bootstrap.selectProject("CUBI-DAM-001");
  assert.equal(next?.status, "ready");
  if (next?.status === "ready") {
    assert.equal(next.context.project_id, "CUBI-DAM-001");
    assert.equal(next.sharedReference, true);
  }
  assert.deepEqual(opened, ["p1", "CUBI-DAM-001"]);
  // The personal tab strip and the personal project list are untouched.
  assert.deepEqual(bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
  assert.deepEqual(bootstrap.openableProjects().map((project) => project.project_id), ["p1"]);
});

test("a tenant with only a shared reference build still has a way into the workspace", async () => {
  const shared: ProjectSummary = {
    project_id: "CUBI-DAM-001", tenant_id: "t1", name: "Shared Dam Build", revision: 1,
  };
  const opened: string[] = [];
  const setup = deps({
    listProjects: async () => ok({ projects: [] }),
    listSharedProjects: async () => ok({ projects: [shared] }),
    openProject: async (projectId) => {
      opened.push(projectId);
      return ok({ context: { tenant_id: "t1", project_id: projectId, revision: 1, user_id: "u1" } });
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const state = await bootstrap.start();
  assert.equal(state?.status, "ready");
  if (state?.status === "ready") {
    assert.equal(state.context.project_id, "CUBI-DAM-001");
    assert.equal(state.sharedReference, true);
  }
  assert.deepEqual(opened, ["CUBI-DAM-001"]);
  assert.deepEqual(bootstrap.projectTabs(), { open: [], active: "" });
});

test("several shared reference builds become a picker instead of a dead end", async () => {
  const shared: ProjectSummary[] = [
    { project_id: "CUBI-DAM-001", tenant_id: "t1", name: "Shared Dam Build", revision: 1 },
    { project_id: "CUBI-REF-009", tenant_id: "t1", name: "Shared Reference 9", revision: 1 },
  ];
  const setup = deps({
    listProjects: async () => ok({ projects: [] }),
    listSharedProjects: async () => ok({ projects: shared }),
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const state = await bootstrap.start();
  assert.equal(state?.status, "selecting");
  if (state?.status === "selecting") {
    assert.deepEqual(state.projects, []);
    assert.deepEqual(state.sharedProjects?.map((project) => project.project_id), [
      "CUBI-DAM-001",
      "CUBI-REF-009",
    ]);
  }
});

test("one project opens and hydrates using authoritative open context", async () => {
  const setup = deps();
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "ready");
  assert.deepEqual(setup.opened, ["p1"]);
  assert.deepEqual(setup.runtimeContexts, [{
    tenant_id: "t-authoritative",
    project_id: "p-authoritative",
    revision: 9,
  }]);
});

test("the chosen language is applied when the project is read", async () => {
  const setup = deps();
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const opened = await bootstrap.start(null, "fa");
  assert.equal(opened?.status, "ready");
  assert.deepEqual(setup.loadOptions, [{ locale: "fa", primaryCalendarId: null }]);

  const created = await bootstrap.createProject("new-project", "پروژه تازه", "fa");
  assert.equal(created?.status, "ready");
  assert.deepEqual(setup.loadOptions[1], { locale: "fa", primaryCalendarId: null });
});

test("the project's primary calendar reference travels with the workspace read", async () => {
  const summary = { ...projects[0], primary_calendar_id: "CAL-1" };
  const setup = deps({
    listProjects: async () => ok({ projects: [summary] }),
    openProject: async () => ok({
      context: { tenant_id: "t1", project_id: "p1", revision: 1, user_id: "u1" },
    }),
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "ready");
  assert.deepEqual(setup.loadOptions, [{ locale: "en", primaryCalendarId: "CAL-1" }]);
});

test("multiple projects stop at selection", async () => {
  const setup = deps({ listProjects: async () => ok({ projects }) });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "selecting");
  assert.deepEqual(setup.opened, []);
});

test("zero projects is a first-run state, not a dead-end error", async () => {
  const setup = deps({ listProjects: async () => ok({ projects: [] }) });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "empty");
  assert.deepEqual(setup.opened, []);
});

test("a remembered project opens directly when the session still owns it", async () => {
  const setup = deps({ listProjects: async () => ok({ projects }) });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start("p2");

  assert.equal(state?.status, "ready");
  assert.deepEqual(setup.opened, ["p2"]);
});

test("a stale remembered project falls back to the selection", async () => {
  const setup = deps({ listProjects: async () => ok({ projects }) });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start("project-from-another-account");

  assert.equal(state?.status, "selecting");
  assert.deepEqual(setup.opened, []);
});

test("the per-user preference is resolved only after the session is known", async () => {
  const setup = deps({ listProjects: async () => ok({ projects }) });
  const resolvedUsers: string[] = [];
  setup.dependencies.preferredProjectIdForUser = (userId) => {
    resolvedUsers.push(userId);
    return userId === "u1" ? "p2" : "p1";
  };
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "ready");
  assert.deepEqual(resolvedUsers, ["u1"]);
  assert.deepEqual(setup.opened, ["p2"]);
  assert.equal(state?.status === "ready" ? state.userId : "", "u1");
});

test("project creation hydrates the authoritative created context without a second open call", async () => {
  const setup = deps({
    createProject: async (projectId, name) => {
      assert.equal(projectId, "new-project");
      assert.equal(name, "New Project");
      return ok({
        context: {
          tenant_id: "t-created",
          project_id: projectId,
          revision: 0,
          user_id: "u1",
        },
      });
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.createProject("new-project", "New Project");

  assert.equal(state?.status, "ready");
  assert.deepEqual(setup.opened, []);
  assert.deepEqual(setup.runtimeContexts, [{
    tenant_id: "t-created",
    project_id: "new-project",
    revision: 0,
  }]);
  assert.deepEqual(state?.status === "ready" ? state.context : null, {
    tenant_id: "t-created",
    project_id: "new-project",
    revision: 0,
  });
});

test("a created project enters the openable list before the workspace renders", async () => {
  let created = false;
  const setup = deps({
    listProjects: async () => ok({
      projects: created
        ? [projects[0], { project_id: "new-project", tenant_id: "t-created", name: "New Project", revision: 0 }]
        : [projects[0]],
    }),
    createProject: async () => {
      created = true;
      return ok({
        context: {
          tenant_id: "t-created",
          project_id: "new-project",
          revision: 0,
          user_id: "u1",
        },
      });
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  await bootstrap.createProject("new-project", "New Project");

  assert.deepEqual(
    bootstrap.openableProjects().map((project) => project.name),
    [projects[0].name, "New Project"],
  );
});

test("project creation failure is surfaced without workspace hydration", async () => {
  const setup = deps({ createProject: async () => error("PROJECT_CREATE_FAILED") });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.createProject("new-project", "New Project");

  assert.equal(state?.status, "error");
  assert.equal(state?.status === "error" ? state.error.code : "", "PROJECT_CREATE_FAILED");
  assert.deepEqual(setup.runtimeContexts, []);
});

test("invalid project selection is rejected without opening", async () => {
  const setup = deps();
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  await bootstrap.start();

  const state = await bootstrap.selectProject("missing");

  assert.equal(state?.status, "error");
  assert.equal(state?.status === "error" ? state.error.code : "", "PROJECT_NOT_AVAILABLE");
  assert.deepEqual(setup.opened, ["p1"]);
});

test("session failure is surfaced without project access", async () => {
  const setup = deps({ getSession: async () => error("SESSION_REQUIRED") });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "error");
  assert.equal(state?.status === "error" ? state.error.code : "", "SESSION_REQUIRED");
  assert.deepEqual(setup.opened, []);
});

test("open failure is surfaced", async () => {
  const setup = deps({
    openProject: async () => error("OPEN_FAILED"),
    listProjects: async () => ok({ projects: [projects[0]] }),
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "error");
  assert.equal(state?.status === "error" ? state.error.code : "", "OPEN_FAILED");
});

test("workspace read failure is surfaced", async () => {
  const setup = deps();
  setup.dependencies.workspaceReadClient = {
    load: async () => error("WORKSPACE_READ_FAILED"),
  } as unknown as WorkspaceReadClient;
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "error");
  assert.equal(state?.status === "error" ? state.error.code : "", "WORKSPACE_READ_FAILED");
});

test("a stale bootstrap result cannot replace a newer selection", async () => {
  let resolveOpen: ((value: ApiResult<{ context: ProjectContext & { user_id: string } }>) => void) | undefined;
  const setup = deps({
    listProjects: async () => ok({ projects: [projects[0], projects[1]] }),
    openProject: async (projectId) => {
      if (projectId === "p1") {
        return await new Promise<ApiResult<{ context: ProjectContext & { user_id: string } }>>((resolve) => {
          resolveOpen = resolve;
        });
      }
      return ok({
        context: {
          tenant_id: "t2",
          project_id: "p2",
          revision: 2,
          user_id: "u1",
        },
      });
    },
  });

  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const selecting = await bootstrap.start();
  assert.equal(selecting?.status, "selecting");

  const stale = bootstrap.selectProject("p1");
  const current = await bootstrap.selectProject("p2");

  assert.equal(current?.status, "ready");
  resolveOpen?.(ok({
    context: {
      tenant_id: "t1",
      project_id: "p1",
      revision: 1,
      user_id: "u1",
    },
  }));

  assert.equal(await stale, null);
});


test("P6 presentation loader runs after authoritative workspace hydration", async () => {
  const setup = deps();
  setup.dependencies.p6PresentationLoader = async (state) => ({
    ...state,
    p6FieldRegistry: {
      registry_version: "p6-field-registry.v1",
      reference_product: "Oracle Primavera P6 Professional",
      reference_version: "26 / 26.4",
      status: "seeded_not_certified",
      fields: [],
    },
    p6Layout: {
      schema_version: "p6-layout.v1",
      scope: "project",
      view_id: "activity",
      revision: 0,
      columns: [],
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  const state = await bootstrap.start();

  assert.equal(state?.status, "ready");
  assert.equal(state?.status === "ready" ? state.workspace.p6FieldRegistry?.registry_version : "", "p6-field-registry.v1");
  assert.equal(state?.status === "ready" ? state.workspace.p6Layout?.view_id : "", "activity");
});


test("P6 presentation loader failure becomes bootstrap error", async () => {
  const setup = deps();
  setup.dependencies.p6PresentationLoader = async () => { throw new Error("INVALID_P6_LAYOUT_SCHEMA"); };
  const state = await new ProjectBootstrap(setup.dependencies).start();
  assert.equal(state?.status, "error");
  assert.equal(state?.status === "error" ? state.error.code : "", "P6_PRESENTATION_LOAD_FAILED");
  assert.equal(state?.status === "error" ? state.error.retryable : true, false);
  assert.deepEqual(state?.status === "error" ? state.error.available_actions : [], ["refresh"]);
});

test("P6 network loader failure remains retryable", async () => {
  const setup = deps();
  setup.dependencies.p6PresentationLoader = async () => { throw new Error("NETWORK_ERROR"); };
  const state = await new ProjectBootstrap(setup.dependencies).start();
  assert.equal(state?.status, "error");
  assert.equal(state?.status === "error" ? state.error.code : "", "NETWORK_ERROR");
  assert.equal(state?.status === "error" ? state.error.retryable : false, true);
  assert.deepEqual(state?.status === "error" ? state.error.available_actions : [], ["retry"]);
});

test("creation passes metadata through to the session API", async () => {
  let received: unknown;
  const setup = deps({
    createProject: async (_projectId, _name, metadata) => {
      received = metadata;
      return ok({
        context: { tenant_id: "t1", project_id: "new", revision: 0, user_id: "u1" },
      });
    },
  });
  await new ProjectBootstrap(setup.dependencies).createProject(
    "new", "New", "fa",
    { description: "Scope", start_date: "2026-11-02", date_system: "jalali" },
  );
  assert.deepEqual(received, {
    description: "Scope", start_date: "2026-11-02", date_system: "jalali",
  });
});

test("metadata load and save delegate to the session API without caching", async () => {
  const saved: Array<{ metadata: unknown; revision: number }> = [];
  const setup = deps({
    getProject: async (projectId) => ok({
      project: {
        project_id: projectId, tenant_id: "t1", name: "P", revision: 3,
        description: "Loaded", start_date: null, date_system: "gregorian",
        primary_calendar_id: null,
      },
    }),
    updateProject: async (_projectId, metadata, revision) => {
      saved.push({ metadata, revision });
      return ok({
        project: {
          project_id: "p1", tenant_id: "t1", name: metadata.name, revision: revision + 1,
          description: metadata.description, start_date: metadata.start_date,
          date_system: metadata.date_system, primary_calendar_id: null,
        },
      });
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const loaded = await bootstrap.loadProjectSummary("p1");
  assert.equal(loaded.ok ? loaded.data.project.description : "", "Loaded");

  const result = await bootstrap.saveProjectMetadata(
    "p1",
    {
      name: "P renamed", description: "New", start_date: "2026-12-01",
      date_system: "jalali",
    },
    3,
  );
  assert.equal(result.ok ? result.data.project.revision : 0, 4);
  assert.deepEqual(saved[0]?.revision, 3);
  assert.equal(saved[0]?.metadata && (saved[0].metadata as { name: string }).name, "P renamed");
});

test("the Projects window can only offer projects the session service returned", async () => {
  const setup = deps({ listProjects: async () => ok({ projects }) });
  const bootstrap = new ProjectBootstrap(setup.dependencies);

  assert.deepEqual(bootstrap.openableProjects(), []);

  const state = await bootstrap.start();

  assert.equal(state?.status, "selecting");
  assert.deepEqual(bootstrap.openableProjects(), projects);
  assert.ok(bootstrap.openableProjects().every((project) => projects.some((listed) => listed.project_id === project.project_id)));
});

function tabSetup(initial: { open: string[]; active: string } | null) {
  const opened: string[] = [];
  const remembered: Array<{ open: readonly string[]; active: string }> = [];
  const setup = deps({
    listProjects: async () => ok({ projects }),
    openProject: async (projectId) => {
      opened.push(projectId);
      return ok({
        context: { tenant_id: "t1", project_id: projectId, revision: 1, user_id: "u1" },
      });
    },
  });
  setup.dependencies.projectTabsForUser = () => initial;
  setup.dependencies.rememberProjectTabsForUser = (_userId, state) => remembered.push(state);
  return { setup, opened, remembered, bootstrap: new ProjectBootstrap(setup.dependencies) };
}

test("stored project tabs restore their order and active project", async () => {
  const setup = tabSetup({ open: ["p2", "p1"], active: "p1" });

  const state = await setup.bootstrap.start();

  assert.equal(state?.status, "ready");
  assert.deepEqual(setup.opened, ["p1"]);
  assert.deepEqual(setup.bootstrap.projectTabs(), { open: ["p2", "p1"], active: "p1" });
  assert.deepEqual(setup.remembered.at(-1), { open: ["p2", "p1"], active: "p1" });
});

test("the default the user set outranks the last active tab", async () => {
  const harness = tabSetup({ open: ["p2", "p1"], active: "p1" });
  harness.setup.dependencies.defaultProjectIdForUser = (userId) => (userId === "u1" ? "p2" : null);

  const state = await harness.bootstrap.start();

  assert.equal(state?.status, "ready");
  assert.deepEqual(harness.opened, ["p2"]);
});

test("a default outside this session's projects never opens or becomes a tab", async () => {
  const harness = tabSetup({ open: ["p2", "p1"], active: "p1" });
  harness.setup.dependencies.defaultProjectIdForUser = () => "p-locked-away";

  const state = await harness.bootstrap.start();

  // The stored id is only a hint; the server's list decides access, so the last
  // active tab opens instead of a project the user can no longer reach.
  assert.equal(state?.status, "ready");
  assert.deepEqual(harness.opened, ["p1"]);
  assert.deepEqual(harness.bootstrap.projectTabs(), { open: ["p2", "p1"], active: "p1" });
});

test("a project named in the link still beats the stored default", async () => {
  const harness = tabSetup({ open: ["p1", "p2"], active: "p1" });
  harness.setup.dependencies.defaultProjectIdForUser = () => "p2";

  const state = await harness.bootstrap.start("p1");

  // Opening a shared URL is the most recent instruction, so ?project= wins.
  assert.equal(state?.status, "ready");
  assert.deepEqual(harness.opened, ["p1"]);
});

test("a stored tab the session no longer lists is dropped", async () => {
  const setup = tabSetup({ open: ["p9", "p2"], active: "p9" });

  // The stale active id cannot be opened, so bootstrap falls back to the normal
  // selection screen instead of guessing which remaining tab the user wanted.
  const state = await setup.bootstrap.start();

  assert.equal(state?.status, "selecting");
  assert.deepEqual(setup.opened, []);
  assert.deepEqual(setup.bootstrap.projectTabs(), { open: ["p2"], active: "p2" });
});

test("opening a project from the register adds and activates its tab", async () => {
  const setup = tabSetup({ open: ["p1"], active: "p1" });
  await setup.bootstrap.start();

  const next = await setup.bootstrap.selectProject("p2");

  assert.equal(next?.status, "ready");
  assert.deepEqual(setup.opened, ["p1", "p2"]);
  assert.deepEqual(setup.bootstrap.projectTabs(), { open: ["p1", "p2"], active: "p2" });
});

test("closing the active project tab authorizes and opens its neighbour", async () => {
  const setup = tabSetup({ open: ["p1", "p2"], active: "p2" });
  await setup.bootstrap.start();

  const next = await setup.bootstrap.closeProject("p2");

  assert.equal(next?.status, "ready");
  assert.deepEqual(setup.opened, ["p2", "p1"]);
  assert.deepEqual(setup.bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
});

test("closing an inactive project tab keeps the open context", async () => {
  const setup = tabSetup({ open: ["p1", "p2"], active: "p1" });
  await setup.bootstrap.start();

  const next = await setup.bootstrap.closeProject("p2");

  assert.equal(next, null);
  assert.deepEqual(setup.opened, ["p1"]);
  assert.deepEqual(setup.bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
});

test("the last project tab cannot be closed", async () => {
  const setup = tabSetup({ open: ["p1"], active: "p1" });
  await setup.bootstrap.start();

  const next = await setup.bootstrap.closeProject("p1");

  assert.equal(next, null);
  assert.deepEqual(setup.opened, ["p1"]);
  assert.deepEqual(setup.bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
});

test("Close All clears every open project tab and returns the authorized register", async () => {
  const setup = tabSetup({ open: ["p1", "p2"], active: "p2" });
  await setup.bootstrap.start();

  const next = await setup.bootstrap.closeAllProjects();

  assert.equal(next.status, "selecting");
  if (next.status === "selecting") {
    assert.deepEqual(next.projects.map((project) => project.project_id), ["p1", "p2"]);
  }
  assert.deepEqual(setup.bootstrap.projectTabs(), { open: [], active: "" });
  assert.deepEqual(setup.remembered.at(-1), { open: [], active: "" });
  assert.deepEqual(setup.opened, ["p2"], "Close All does not write or re-open any project");
});

test("a switch the server refuses never becomes the tab the next boot opens", async () => {
  const harness = tabSetup({ open: ["p1"], active: "p1" });
  harness.setup.dependencies.sessionApi.openProject = async (projectId) => {
    harness.opened.push(projectId);
    return projectId === "p2"
      ? error("PROJECT_OPEN_UNAVAILABLE")
      : ok({ context: { tenant_id: "t1", project_id: projectId, revision: 1, user_id: "u1" } });
  };
  await harness.bootstrap.start();

  const next = await harness.bootstrap.selectProject("p2");

  assert.equal(next?.status, "error");
  // The refused project never entered the register: the remembered tab is still the
  // project that opened, not the one this session could not open.
  assert.deepEqual(harness.bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
  assert.deepEqual(harness.remembered.at(-1), { open: ["p1"], active: "p1" });
});

test("a stored tab whose open fails is dropped and its neighbour is remembered", async () => {
  const harness = tabSetup({ open: ["p2", "p1"], active: "p2" });
  harness.setup.dependencies.sessionApi.openProject = async (projectId) => {
    harness.opened.push(projectId);
    return error("PROJECT_OPEN_UNAVAILABLE");
  };

  const state = await harness.bootstrap.start();

  assert.equal(state?.status, "error");
  assert.deepEqual(harness.bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
  assert.deepEqual(harness.remembered.at(-1), { open: ["p1"], active: "p1" });
});

test("the only tab that fails to open leaves nothing for the next boot to retry", async () => {
  const first = tabSetup({ open: ["p1"], active: "p1" });
  first.setup.dependencies.sessionApi.openProject = async (projectId) => {
    first.opened.push(projectId);
    return error("PROJECT_OPEN_UNAVAILABLE");
  };

  const failed = await first.bootstrap.start();

  assert.equal(failed?.status, "error");
  assert.deepEqual(first.remembered.at(-1), { open: [], active: "" });

  // The second boot reads what the failed one wrote. With no active tab to retry it
  // hands the choice to the user instead of opening the project that just failed,
  // which is the difference between a recoverable error and a poisoned register.
  const remembered = first.remembered.at(-1);
  const second = tabSetup(remembered ? { open: [...remembered.open], active: remembered.active } : null);

  const state = await second.bootstrap.start();

  assert.equal(state?.status, "selecting");
  if (state?.status === "selecting") {
    assert.deepEqual(state.projects.map((project) => project.project_id), ["p1", "p2"]);
  }
  assert.deepEqual(second.opened, [], "the project that failed to open is not opened again");
});

test("a workspace read that fails after a good open context also clears the tab", async () => {
  const harness = tabSetup({ open: ["p1", "p2"], active: "p1" });
  harness.setup.dependencies.sessionApi.openProject = async (projectId) => {
    harness.opened.push(projectId);
    return ok({ context: { tenant_id: "t1", project_id: projectId, revision: 1, user_id: "u1" } });
  };
  harness.setup.dependencies.workspaceReadClient.load = async () => error("WORKSPACE_READ_UNAVAILABLE");

  const state = await harness.bootstrap.start();

  assert.equal(state?.status, "error");
  assert.deepEqual(harness.bootstrap.projectTabs(), { open: ["p2"], active: "p2" });
});

test("a project switch refreshes the session list before opening", async () => {
  let calls = 0;
  const setup = tabSetup({ open: ["p1"], active: "p1" });
  setup.setup.dependencies.sessionApi.listProjects = async () => {
    calls += 1;
    return ok({
      projects: calls === 1
        ? projects
        : [{ ...projects[0], name: "Renamed elsewhere", settings_revision: 4 }, projects[1]],
    });
  };
  await setup.bootstrap.start();

  const next = await setup.bootstrap.selectProject("p2");

  assert.equal(calls, 2);
  assert.equal(next?.status, "ready");
  assert.equal(setup.bootstrap.openableProjects()[0]?.name, "Renamed elsewhere");
});

test("refreshProjects re-reads the session register without touching tabs or context", async () => {
  const reflection: ProjectSummary = {
    project_id: "p1-R", tenant_id: "t1", name: "Project 1 (What-if)", revision: 0, status: "what_if",
  };
  let listCalls = 0;
  const opened: string[] = [];
  const setup = deps({
    // The open context echoes the requested id (the register's own project),
    // so the opened project is authorized and its tab is recorded.
    openProject: async (projectId) => {
      opened.push(projectId);
      return ok({ context: { tenant_id: "t1", project_id: projectId, revision: 1, user_id: "u1" } });
    },
    listProjects: async () => {
      listCalls += 1;
      return ok({ projects: listCalls === 1 ? [projects[0]] : [projects[0], projects[1], reflection] });
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const first = await bootstrap.start();
  assert.equal(first?.status, "ready");
  assert.deepEqual(bootstrap.openableProjects().map((project) => project.project_id), ["p1"]);

  const refreshed = await bootstrap.refreshProjects();
  assert.deepEqual(refreshed.map((project) => project.project_id), ["p1", "p2", "p1-R"]);
  assert.deepEqual(bootstrap.openableProjects().map((project) => project.project_id), ["p1", "p2", "p1-R"]);
  // The register refresh is a re-read, not a navigation: tabs, the open
  // context and the lifecycle calls stay untouched.
  assert.deepEqual(bootstrap.projectTabs(), { open: ["p1"], active: "p1" });
  assert.deepEqual(opened, ["p1"]);
  assert.equal(setup.runtimeContexts.length, 1);
});

test("a failed register refresh keeps the previous list instead of emptying it", async () => {
  let listCalls = 0;
  const setup = deps({
    listProjects: async () => {
      listCalls += 1;
      return listCalls === 1 ? ok({ projects: [projects[0]] }) : error("SESSION_LIST_FAILED");
    },
  });
  const bootstrap = new ProjectBootstrap(setup.dependencies);
  const first = await bootstrap.start();
  assert.equal(first?.status, "ready");

  const refreshed = await bootstrap.refreshProjects();
  assert.equal(listCalls, 2);
  assert.deepEqual(refreshed.map((project) => project.project_id), ["p1"]);
  assert.deepEqual(bootstrap.openableProjects().map((project) => project.project_id), ["p1"]);
});
