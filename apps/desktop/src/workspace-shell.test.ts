import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  DEFAULT_DESKTOP_WINDOWS,
  DESKTOP_WORKSPACE_WINDOWS,
  DesktopWorkspaceShell,
  type DesktopWorkspaceWindow,
} from "./workspace-shell.ts";
import { DesktopRuntime } from "./runtime.ts";
import { WorkspaceReadCacheAdapter } from "../../client-sync/src/workspace-read-cache-adapter.js";
import type { SyncOutcome } from "../../client-sync/src/mutation-queue.js";
import type { SyncProjectContext } from "../../client-sync/src/api-sync-transport.js";
import type {
  WorkspaceControlRoomReadTransport,
  WorkspaceReadCacheStore,
} from "../../client-sync/src/workspace-read-cache-adapter.js";
import type { WorkspaceControlRoomReadCache } from "../../client-sync/src/workspace-read-cache.js";
import type {
  SchedulingRequest,
  SchedulingResult,
  SharedSchedulingCoreAdapter,
} from "./shared-scheduling-adapter.ts";

const navigationSource = readFileSync(
  new URL("../../web/src/workspace-navigation.ts", import.meta.url),
  "utf8",
);

const schedulingFixture = JSON.parse(
  readFileSync(new URL("../../../shared/contracts/time-scheduling-parity.fixture.json", import.meta.url), "utf8"),
) as { request: SchedulingRequest; result: SchedulingResult };

function shellWithProject(
  revision = 12,
  mode: "offline" | "online" = "offline",
): DesktopWorkspaceShell {
  const shell = new DesktopWorkspaceShell();
  shell.openProject("fixture-tenant", "fixture-project", revision, mode);
  return shell;
}

class DesktopWorkspaceStore implements WorkspaceReadCacheStore {
  cache: WorkspaceControlRoomReadCache | null = null;
  async load() {
    return this.cache;
  }
  async save(cache: WorkspaceControlRoomReadCache) {
    this.cache = cache;
  }
}

class DesktopWorkspaceTransport implements WorkspaceControlRoomReadTransport {
  calls = 0;
  async fetch(context: SyncProjectContext) {
    this.calls += 1;
    return { contract_version: "workspace-control-room-read.v1", context, workspace: {} };
  }
}

function workspaceReadFixture() {
  const transport = new DesktopWorkspaceTransport();
  const adapter = new WorkspaceReadCacheAdapter(transport, new DesktopWorkspaceStore());
  return { adapter, transport };
}

test("Desktop window vocabulary is exactly the Web workspace navigation", () => {
  const webKeys = [...navigationSource.matchAll(/key:\s*"([a-z_]+)"/g)].map((match) => match[1]);
  assert.ok(webKeys.length >= 20, `expected the Web navigation list, parsed ${webKeys.length} keys`);
  const desktopKeys: readonly DesktopWorkspaceWindow[] = DESKTOP_WORKSPACE_WINDOWS;
  assert.deepEqual([...desktopKeys], webKeys);
  assert.deepEqual([...DEFAULT_DESKTOP_WINDOWS], ["schedule", "project"]);
});

test("opening a project starts on the Web default windows", () => {
  const state = shellWithProject().current();
  assert.deepEqual(state.open_windows, ["schedule", "project"]);
  assert.equal(state.active_window, "schedule");
  assert.equal(state.project?.revision, 12);
  assert.equal(state.snapshot, null);
  assert.deepEqual(state.selection, { wbs_id: null, activity_id: null });
});

test("unknown window keys are refused and never invent a surface", () => {
  const shell = shellWithProject();
  assert.throws(() => shell.openWindow("gantt_pro"), /DESKTOP_WINDOW_UNKNOWN/);
  assert.throws(() => shell.activateWindow("gantt_pro"), /DESKTOP_WINDOW_UNKNOWN/);
  assert.throws(() => shell.closeWindow("gantt_pro"), /DESKTOP_WINDOW_UNKNOWN/);
  const restored = shell.restoreWindows(["riskz", "wbs", "wbs", "schedule"]);
  assert.deepEqual(restored.open_windows, ["wbs", "schedule"]);
  assert.equal(restored.active_window, "schedule");
  // The Web rule: stale storage that names nothing valid falls back to defaults.
  assert.deepEqual(shell.restoreWindows([]).open_windows, [...DEFAULT_DESKTOP_WINDOWS]);
});

test("activate only works for an open window", () => {
  const shell = shellWithProject();
  assert.throws(() => shell.activateWindow("risks"), /DESKTOP_WINDOW_NOT_OPEN/);
  shell.openWindow("risks");
  assert.equal(shell.current().active_window, "risks");
  shell.activateWindow("project");
  assert.equal(shell.current().active_window, "project");
  assert.deepEqual(shell.current().open_windows, ["project", "schedule", "risks"]);
});

test("the workspace always keeps one surface open", () => {
  const shell = shellWithProject();
  const one = shell.closeWindow("schedule");
  assert.deepEqual(one.open_windows, ["project"]);
  assert.equal(one.active_window, "project");
  const still = shell.closeWindow("project");
  assert.deepEqual(still.open_windows, ["project"]);
  assert.equal(still.active_window, "project");
});

test("closing the active window falls to the last remaining window", () => {
  const shell = shellWithProject();
  shell.openWindow("wbs");
  shell.openWindow("risks");
  assert.equal(shell.current().active_window, "risks");
  const state = shell.closeWindow("risks");
  assert.deepEqual(state.open_windows, ["project", "wbs", "schedule"]);
  assert.equal(state.active_window, "schedule");
  assert.equal(shell.navigationHistory().past.at(-1), "risks");
});

test("back and forward navigate the same window stack", () => {
  const shell = shellWithProject();
  shell.openWindow("wbs");
  assert.equal(shell.current().active_window, "wbs");
  assert.equal(shell.goBack().active_window, "schedule");
  assert.equal(shell.goForward().active_window, "wbs");
  shell.activateWindow("project");
  shell.goBack();
  assert.equal(shell.current().active_window, "wbs");
  shell.activateWindow("schedule");
  assert.deepEqual(shell.navigationHistory().future, []);
});

test("navigation refuses an empty history and a closed window", () => {
  const shell = shellWithProject();
  assert.throws(() => shell.goBack(), /DESKTOP_NAVIGATION_HISTORY_EMPTY/);
  assert.throws(() => shell.goForward(), /DESKTOP_NAVIGATION_HISTORY_EMPTY/);
  shell.openWindow("wbs");
  shell.closeWindow("wbs");
  assert.throws(() => shell.goBack(), /DESKTOP_WINDOW_NOT_OPEN/);
});

test("opening a project resets navigation history", () => {
  const shell = shellWithProject();
  shell.openWindow("wbs");
  shell.openProject("fixture-tenant", "fixture-project", 13);
  assert.deepEqual(shell.navigationHistory(), { past: [], future: [] });
  assert.deepEqual(shell.current().open_windows, [...DEFAULT_DESKTOP_WINDOWS]);
});

test("selection is project scoped and rejects blank identifiers", () => {
  const fresh = new DesktopWorkspaceShell();
  assert.throws(() => fresh.selectWbs("W1"), /PROJECT_NOT_OPEN/);
  assert.throws(() => fresh.selectActivity("A1"), /PROJECT_NOT_OPEN/);
  const shell = shellWithProject();
  shell.selectWbs("W1");
  assert.deepEqual(shell.current().selection, { wbs_id: "W1", activity_id: null });
  shell.selectActivity("A1");
  assert.deepEqual(shell.current().selection, { wbs_id: "W1", activity_id: "A1" });
  shell.selectActivity(null);
  assert.deepEqual(shell.current().selection, { wbs_id: "W1", activity_id: null });
  shell.selectActivity("A1", null);
  shell.selectWbs(null);
  assert.deepEqual(shell.current().selection, { wbs_id: null, activity_id: null });
  assert.throws(() => shell.selectWbs("   "), /INVALID_WBS_SELECTION/);
  assert.throws(() => shell.selectActivity("  ", "W1"), /INVALID_ACTIVITY_SELECTION/);
});

test("closing a project clears selection and snapshot but keeps the window layout", async () => {
  const shell = shellWithProject(12, "online");
  const { adapter } = workspaceReadFixture();
  await shell.refreshWorkspace(adapter);
  shell.selectWbs("W1");
  shell.openWindow("wbs");
  const state = shell.closeProject();
  assert.equal(state.project, null);
  assert.equal(state.snapshot, null);
  assert.deepEqual(state.selection, { wbs_id: null, activity_id: null });
  assert.deepEqual(state.open_windows, ["project", "wbs", "schedule"]);
  assert.equal(shell.pendingMutationCount(), 0);
});

test("the shell drives an injected DesktopRuntime", () => {
  const runtime = new DesktopRuntime();
  const shell = new DesktopWorkspaceShell(runtime);
  shell.openProject("fixture-tenant", "fixture-project", 9);
  shell.recordLocalEdit("update_activity", { activity_id: "A1" });
  assert.equal(runtime.pendingMutationCount(), 1);
  assert.equal(runtime.current().revision, 9);
  assert.equal(shell.runtimeState().tenant_id, "fixture-tenant");
});

test("a local edit travels on the shared sync-mutation.v1 contract", () => {
  const shell = shellWithProject(12);
  const { mutation } = shell.recordLocalEdit("update_activity", { activity_id: "A1", remaining_dur: "2" });
  assert.equal(mutation.contract_version, "sync-mutation.v1");
  assert.equal(mutation.tenant_id, "fixture-tenant");
  assert.equal(mutation.project_id, "fixture-project");
  assert.equal(mutation.expected_revision, 12);
  assert.equal(mutation.mutation_id, "update_activity:fixture-tenant:fixture-project:12");
  assert.equal(mutation.idempotency_key, mutation.mutation_id);
  assert.equal(shell.pendingMutationCount(), 1);
  assert.throws(() => shell.recordLocalEdit("update_activity", {}, { expectedRevision: 13 }), /REVISION_REGRESSION/);
  assert.throws(() => shell.recordLocalEdit("   ", {}), /INVALID_MUTATION_OPERATION/);
  assert.throws(
    () => shell.recordLocalEdit("update_activity", {}, { expectedRevision: 1.5 }),
    /INVALID_MUTATION_REVISION/,
  );
});

test("a queued desktop edit drains through the shared sync transport", async () => {
  const shell = shellWithProject(12);
  const { mutation } = shell.recordLocalEdit("update_activity", { activity_id: "A1" });
  const posted: { context: SyncProjectContext; idempotencyKey: string; revision: number }[] = [];
  const outcomes = await shell.sync({
    async post<TRequest, TResponse>(
      _path: string,
      request: TRequest,
      context: SyncProjectContext,
      idempotencyKey: string,
    ) {
      posted.push({
        context,
        idempotencyKey,
        revision: (request as { expected_revision: number }).expected_revision,
      });
      return {
        ok: true as const,
        data: {
          contract_version: "sync-outcome.v1" as const,
          mutation_id: mutation.mutation_id,
          disposition: "acknowledged" as const,
        } as SyncOutcome as TResponse,
      };
    },
  });
  assert.equal(outcomes[0]?.disposition, "acknowledged");
  assert.equal(shell.pendingMutationCount(), 0);
  assert.deepEqual(posted, [
    {
      context: { tenant_id: "fixture-tenant", project_id: "fixture-project", revision: 12 },
      idempotencyKey: mutation.idempotency_key,
      revision: 12,
    },
  ]);
});

test("a stale-revision conflict refreshes the shell revision and offers shared actions", async () => {
  const shell = shellWithProject(12);
  const { mutation } = shell.recordLocalEdit("update_activity", { activity_id: "A1" });
  const conflict: SyncOutcome = {
    contract_version: "sync-outcome.v1",
    mutation_id: mutation.mutation_id,
    disposition: "conflict",
    error_code: "STALE_REVISION",
  };
  const presentation = shell.presentConflict(mutation, conflict);
  assert.equal(presentation?.message_key, "sync.error.STALE_REVISION");
  assert.deepEqual(presentation?.available_actions, ["discard", "refresh_and_retry", "defer"]);
  assert.equal(shell.presentConflict(mutation, { ...conflict, disposition: "acknowledged" }), null);

  const retried = await shell.retryStaleRevision(mutation.mutation_id, conflict, {
    async get<TResponse>(_path: string, context: SyncProjectContext) {
      assert.deepEqual(context, { tenant_id: "fixture-tenant", project_id: "fixture-project", revision: 12 });
      return {
        ok: true as const,
        data: {
          contract_version: "sync-project-revision.v1",
          tenant_id: "fixture-tenant",
          project_id: "fixture-project",
          revision: 20,
        } as TResponse,
      };
    },
  });
  assert.equal(retried.expected_revision, 20);
  assert.equal(retried.idempotency_key, `${mutation.idempotency_key}:r20`);
  assert.equal(shell.current().project?.revision, 20);
  assert.equal(shell.pendingMutationCount(), 1, "the retried edit stays queued");
});

test("refreshWorkspace binds the shared read cache snapshot to the shell", async () => {
  const shell = shellWithProject(12, "online");
  const { adapter, transport } = workspaceReadFixture();
  const read = await shell.refreshWorkspace(adapter);
  assert.equal(read.project.revision, 12);
  assert.equal(read.state, "fresh");
  assert.equal(shell.current().snapshot?.state, "fresh");
  assert.equal(shell.current().snapshot?.source_revision, 12);
  assert.match(shell.current().snapshot?.snapshot_id ?? "", /^workspace:fixture-tenant:fixture-project:12$/);

  shell.advanceRevision(13);
  assert.equal(shell.current().snapshot, null, "a new revision invalidates the rendered snapshot");

  shell.setMode("offline");
  const stale = await shell.refreshWorkspace(adapter);
  assert.equal(stale.state, "stale");
  assert.equal(stale.cache?.source_revision, 12);
  assert.equal(shell.current().snapshot?.state, "stale");
  assert.equal(transport.calls, 1, "offline reads never hit the transport");
});

test("workspace reads require an open project", async () => {
  const { adapter } = workspaceReadFixture();
  await assert.rejects(new DesktopWorkspaceShell().refreshWorkspace(adapter), /PROJECT_NOT_OPEN/);
});

test("refreshRevision advances the shell project state", async () => {
  const shell = shellWithProject(12, "online");
  const state = await shell.refreshRevision({
    async get<TResponse>(_path: string, context: SyncProjectContext) {
      assert.deepEqual(context, { tenant_id: "fixture-tenant", project_id: "fixture-project", revision: 12 });
      return {
        ok: true as const,
        data: {
          contract_version: "sync-project-revision.v1",
          tenant_id: "fixture-tenant",
          project_id: "fixture-project",
          revision: 15,
        } as TResponse,
      };
    },
  });
  assert.equal(state.revision, 15);
  assert.equal(shell.current().project?.revision, 15);
  assert.deepEqual(shell.workspaceContext(), {
    tenant_id: "fixture-tenant",
    project_id: "fixture-project",
    revision: 15,
  });
});

test("Desktop scheduling runs Shared Core offline and validates the shared result", async () => {
  const shell = shellWithProject(12);
  let calls = 0;
  const core: SharedSchedulingCoreAdapter = {
    async schedule(input) {
      calls += 1;
      assert.equal(input.project_context.revision, 12);
      return schedulingFixture.result;
    },
  };
  const result = await shell.schedule(core, schedulingFixture.request);
  assert.equal(calls, 1);
  assert.equal(result.project_finish, schedulingFixture.result.project_finish);
  assert.equal(result.project_context.revision, 12);
});

test("Desktop scheduling refuses online mode, a foreign context and a foreign contract", async () => {
  const core: SharedSchedulingCoreAdapter = {
    async schedule(input) {
      return { ...schedulingFixture.result, project_context: input.project_context };
    },
  };
  await assert.rejects(
    shellWithProject(12, "online").schedule(core, schedulingFixture.request),
    /OFFLINE_SCHEDULING_REQUIRES_OFFLINE_MODE/,
  );
  const offline = shellWithProject(12);
  await assert.rejects(
    offline.schedule(core, { ...schedulingFixture.request, contract_version: "9.9" } as unknown as SchedulingRequest),
    /INVALID_SCHEDULING_CONTRACT_VERSION/,
  );
  await assert.rejects(
    offline.schedule(core, {
      ...schedulingFixture.request,
      project_context: { tenant_id: "other-tenant", project_id: "fixture-project", revision: 12 },
    }),
    /PROJECT_CONTEXT_MISMATCH/,
  );
  await assert.rejects(
    new DesktopWorkspaceShell().schedule(core, schedulingFixture.request),
    /PROJECT_NOT_OPEN/,
  );
});

test("shell state objects are immutable snapshots", () => {
  const shell = shellWithProject();
  const before = shell.current();
  shell.openWindow("risks");
  assert.deepEqual(before.open_windows, ["schedule", "project"]);
  assert.equal(before.active_window, "schedule");
  assert.notEqual(shell.current(), before);
  assert.throws(() => (shell.current().open_windows as string[]).push("nope"), TypeError);
});
