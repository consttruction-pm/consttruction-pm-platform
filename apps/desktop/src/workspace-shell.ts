import { DesktopRuntime, type DesktopProjectState, type OfflineMode } from "./runtime.js";
import { WORKSPACE_NAVIGATION } from "../../web/src/workspace-navigation.ts";
import {
  DEFAULT_OPEN_WINDOWS,
  closeWorkspaceWindow,
  isWorkspaceWindowKey,
  normalizeOpenWindows,
  openWorkspaceWindow,
} from "../../web/src/workspace-windows.ts";
import type {
  SchedulingRequest,
  SchedulingResult,
  SharedSchedulingCoreAdapter,
} from "./shared-scheduling-adapter.js";
import type { SyncMutation, SyncOutcome } from "../../client-sync/src/mutation-queue.js";
import type { SyncProjectContext } from "../../client-sync/src/api-sync-transport.js";
import type {
  WorkspaceReadCacheAdapter,
  WorkspaceReadResult,
} from "../../client-sync/src/workspace-read-cache-adapter.js";

/**
 * Desktop reuses the Engineering workspace window algebra instead of restating
 * it: the vocabulary comes from `WORKSPACE_NAVIGATION` and open/close/ordering
 * rules come from `workspace-windows.ts`, the same module the Web client uses.
 * `workspace-shell.test.ts` proves the derived list and the shared defaults.
 */
export type DesktopWorkspaceWindow = (typeof WORKSPACE_NAVIGATION)[number]["key"];

export const DESKTOP_WORKSPACE_WINDOWS: readonly DesktopWorkspaceWindow[] =
  WORKSPACE_NAVIGATION.map((item) => item.key);

export const DEFAULT_DESKTOP_WINDOWS: readonly DesktopWorkspaceWindow[] = DEFAULT_OPEN_WINDOWS;

export type DesktopSelection = Readonly<{
  wbs_id: string | null;
  activity_id: string | null;
}>;

export type DesktopWorkspaceSnapshot = Readonly<{
  state: "fresh" | "stale";
  snapshot_id: string;
  source_revision: number;
}>;

export type DesktopWorkspaceState = Readonly<{
  project: DesktopProjectState | null;
  open_windows: readonly DesktopWorkspaceWindow[];
  active_window: DesktopWorkspaceWindow | null;
  selection: DesktopSelection;
  snapshot: DesktopWorkspaceSnapshot | null;
}>;

export type DesktopNavigationHistory = Readonly<{
  past: readonly DesktopWorkspaceWindow[];
  future: readonly DesktopWorkspaceWindow[];
}>;

export type DesktopWorkspaceRead = WorkspaceReadResult & {
  project: DesktopProjectState;
};

function requireText(value: string, code: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(code);
  return value.trim();
}

/**
 * Framework-neutral shell and navigation foundation for the CUBI Desktop
 * client (Stage 33.4.1).
 *
 * It owns presentation state only: which Engineering windows are open, which
 * one is active, what the user selected, and how offline project state and
 * queued edits travel on the shared synchronization contracts. Scheduling,
 * calendar, Progress/EVM and Resource/Cost results stay in Shared Core.
 */
export class DesktopWorkspaceShell {
  private readonly history: {
    past: DesktopWorkspaceWindow[];
    future: DesktopWorkspaceWindow[];
  } = { past: [], future: [] };
  private state: DesktopWorkspaceState = Object.freeze({
    project: null,
    open_windows: Object.freeze([]) as readonly DesktopWorkspaceWindow[],
    active_window: null,
    selection: Object.freeze({ wbs_id: null, activity_id: null }),
    snapshot: null,
  });

  constructor(private readonly runtime: DesktopRuntime = new DesktopRuntime()) {}

  current(): DesktopWorkspaceState {
    return this.state;
  }

  runtimeState(): DesktopProjectState {
    return this.runtime.current();
  }

  pendingMutationCount(): number {
    return this.runtime.pendingMutationCount();
  }

  openProject(
    tenantId: string,
    projectId: string,
    revision: number,
    mode: OfflineMode = "offline",
  ): DesktopWorkspaceState {
    const project = this.runtime.openProject(tenantId, projectId, revision, mode);
    this.history.past = [];
    this.history.future = [];
    this.state = Object.freeze({
      project,
      open_windows: Object.freeze([...DEFAULT_DESKTOP_WINDOWS]),
      active_window: DEFAULT_DESKTOP_WINDOWS[0],
      selection: Object.freeze({ wbs_id: null, activity_id: null }),
      snapshot: null,
    });
    return this.state;
  }

  closeProject(): DesktopWorkspaceState {
    this.requireProject();
    this.history.past = [];
    this.history.future = [];
    this.state = Object.freeze({
      project: null,
      open_windows: this.state.open_windows,
      active_window: this.state.active_window,
      selection: Object.freeze({ wbs_id: null, activity_id: null }),
      snapshot: null,
    });
    return this.state;
  }

  setMode(mode: OfflineMode): DesktopWorkspaceState {
    const project = this.runtime.setMode(mode);
    this.state = Object.freeze({ ...this.state, project });
    return this.state;
  }

  /** Restores a stored preference; unknown or duplicate keys are dropped. */
  restoreWindows(values: readonly string[]): DesktopWorkspaceState {
    const restored = this.normalize(values);
    this.state = Object.freeze({
      ...this.state,
      open_windows: restored,
      active_window: this.resolveActive(this.state.active_window, restored),
    });
    return this.state;
  }

  openWindow(key: string): DesktopWorkspaceState {
    if (!isWorkspaceWindowKey(key)) throw new Error("DESKTOP_WINDOW_UNKNOWN");
    this.recordNavigation(this.state.active_window, key);
    this.state = Object.freeze({
      ...this.state,
      open_windows: this.normalize(openWorkspaceWindow(this.state.open_windows, key)),
      active_window: key,
    });
    return this.state;
  }

  activateWindow(key: string): DesktopWorkspaceState {
    if (!isWorkspaceWindowKey(key)) throw new Error("DESKTOP_WINDOW_UNKNOWN");
    if (!this.state.open_windows.includes(key)) throw new Error("DESKTOP_WINDOW_NOT_OPEN");
    this.recordNavigation(this.state.active_window, key);
    this.state = Object.freeze({ ...this.state, active_window: key });
    return this.state;
  }

  /**
   * The Web rule applies unchanged: the workspace always keeps one surface, so
   * closing the last open window is a no-op, and closing the active one falls to
   * the last remaining window.
   */
  closeWindow(key: string): DesktopWorkspaceState {
    if (!isWorkspaceWindowKey(key)) throw new Error("DESKTOP_WINDOW_UNKNOWN");
    const next = closeWorkspaceWindow(this.state.open_windows, key, this.activeKey());
    const open = this.normalize(next.open);
    this.recordNavigation(this.state.active_window, next.active);
    this.state = Object.freeze({
      ...this.state,
      open_windows: open,
      active_window: this.resolveActive(next.active, open),
    });
    return this.state;
  }

  navigationHistory(): DesktopNavigationHistory {
    return Object.freeze({ past: [...this.history.past], future: [...this.history.future] });
  }

  goBack(): DesktopWorkspaceState {
    const previous = this.history.past[this.history.past.length - 1];
    if (previous === undefined) throw new Error("DESKTOP_NAVIGATION_HISTORY_EMPTY");
    if (!this.state.open_windows.includes(previous)) throw new Error("DESKTOP_WINDOW_NOT_OPEN");
    this.history.past.pop();
    if (this.state.active_window !== null) this.history.future.push(this.state.active_window);
    this.state = Object.freeze({ ...this.state, active_window: previous });
    return this.state;
  }

  goForward(): DesktopWorkspaceState {
    const next = this.history.future[this.history.future.length - 1];
    if (next === undefined) throw new Error("DESKTOP_NAVIGATION_HISTORY_EMPTY");
    if (!this.state.open_windows.includes(next)) throw new Error("DESKTOP_WINDOW_NOT_OPEN");
    this.history.future.pop();
    if (this.state.active_window !== null) this.history.past.push(this.state.active_window);
    this.state = Object.freeze({ ...this.state, active_window: next });
    return this.state;
  }

  selectWbs(wbsId: string | null): DesktopWorkspaceState {
    this.requireProject();
    const resolved = wbsId === null ? null : requireText(wbsId, "INVALID_WBS_SELECTION");
    this.state = Object.freeze({
      ...this.state,
      selection: Object.freeze({ wbs_id: resolved, activity_id: null }),
    });
    return this.state;
  }

  /** An activity selection keeps its owning WBS unless the caller replaces it. */
  selectActivity(activityId: string | null, wbsId?: string | null): DesktopWorkspaceState {
    this.requireProject();
    const resolvedActivity =
      activityId === null ? null : requireText(activityId, "INVALID_ACTIVITY_SELECTION");
    const resolvedWbs =
      wbsId === undefined
        ? this.state.selection.wbs_id
        : wbsId === null
          ? null
          : requireText(wbsId, "INVALID_WBS_SELECTION");
    this.state = Object.freeze({
      ...this.state,
      selection: Object.freeze({ wbs_id: resolvedWbs, activity_id: resolvedActivity }),
    });
    return this.state;
  }

  async refreshWorkspace(
    adapter: Pick<WorkspaceReadCacheAdapter, "read">,
  ): Promise<DesktopWorkspaceRead> {
    const project = this.requireProject();
    const read = await this.runtime.readWorkspace(adapter);
    this.state = Object.freeze({
      ...this.state,
      snapshot: read.cache
        ? Object.freeze({
            state: read.state === "fresh" ? ("fresh" as const) : ("stale" as const),
            snapshot_id: read.cache.snapshot_id,
            source_revision: read.cache.source_revision,
          })
        : null,
    });
    return Object.freeze({ ...read, project });
  }

  /**
   * Propagates one local edit onto the shared `sync-mutation.v1` boundary. The
   * shell never interprets the payload; it binds tenant, project and the
   * revision the edit was made against.
   */
  recordLocalEdit(
    operation: string,
    payload: Record<string, unknown>,
    options: { expectedRevision?: number } = {},
  ): { mutation: SyncMutation; project: DesktopProjectState } {
    const current = this.requireProject();
    const name = requireText(operation, "INVALID_MUTATION_OPERATION");
    const expectedRevision = options.expectedRevision ?? current.revision;
    if (!Number.isSafeInteger(expectedRevision) || expectedRevision < 0) {
      throw new Error("INVALID_MUTATION_REVISION");
    }
    if (expectedRevision > current.revision) throw new Error("REVISION_REGRESSION");
    const mutationId = `${name}:${current.tenant_id}:${current.project_id}:${expectedRevision}`;
    const mutation: SyncMutation = {
      contract_version: "sync-mutation.v1",
      mutation_id: mutationId,
      tenant_id: current.tenant_id,
      project_id: current.project_id,
      expected_revision: expectedRevision,
      operation: name,
      payload,
      idempotency_key: mutationId,
    };
    this.runtime.queueMutation(mutation);
    return { mutation, project: current };
  }

  advanceRevision(revision: number): DesktopProjectState {
    const project = this.runtime.advanceRevision(revision);
    this.state = Object.freeze({ ...this.state, project, snapshot: null });
    return project;
  }

  sync(api: Parameters<DesktopRuntime["syncOnce"]>[0]): ReturnType<DesktopRuntime["syncOnce"]> {
    return this.runtime.syncOnce(api);
  }

  async refreshRevision(
    api: Parameters<DesktopRuntime["refreshRevision"]>[0],
  ): Promise<DesktopProjectState> {
    return this.advanceRevision((await this.runtime.refreshRevision(api)).revision);
  }

  /**
   * A stale-revision conflict is resolved against the authoritative revision, so
   * the shell must adopt the revision the runtime moved to rather than keep the
   * one the rejected edit was made against.
   */
  async retryStaleRevision(
    mutationId: string,
    outcome: SyncOutcome,
    api: Parameters<DesktopRuntime["retryStaleRevision"]>[2],
  ): Promise<SyncMutation> {
    const retried = await this.runtime.retryStaleRevision(mutationId, outcome, api);
    const project = this.runtime.current();
    this.state = Object.freeze({ ...this.state, project, snapshot: null });
    return retried;
  }

  presentConflict(
    mutation: SyncMutation,
    outcome: SyncOutcome,
  ): ReturnType<DesktopRuntime["presentConflict"]> {
    return this.runtime.presentConflict(mutation, outcome);
  }

  async schedule(
    core: SharedSchedulingCoreAdapter,
    input: SchedulingRequest,
  ): Promise<SchedulingResult> {
    this.requireProject();
    return this.runtime.scheduleOffline(core, input);
  }

  workspaceContext(): SyncProjectContext {
    const current = this.requireProject();
    return {
      tenant_id: current.tenant_id,
      project_id: current.project_id,
      revision: current.revision,
    };
  }

  private normalize(values: readonly string[]): readonly DesktopWorkspaceWindow[] {
    // Canonical order and the never-empty fallback are the Web module's rules.
    return Object.freeze(normalizeOpenWindows(values));
  }

  private activeKey(): DesktopWorkspaceWindow {
    return this.state.active_window ?? this.state.open_windows[0] ?? DEFAULT_DESKTOP_WINDOWS[0];
  }

  private resolveActive(
    preferred: DesktopWorkspaceWindow | null,
    open: readonly DesktopWorkspaceWindow[],
  ): DesktopWorkspaceWindow | null {
    if (preferred !== null && open.includes(preferred)) return preferred;
    return open[0] ?? null;
  }

  private recordNavigation(
    from: DesktopWorkspaceWindow | null,
    to: DesktopWorkspaceWindow | null,
  ): void {
    if (from === null || to === null || from === to) return;
    this.history.past.push(from);
    this.history.future = [];
  }

  private requireProject(): DesktopProjectState {
    if (!this.state.project) throw new Error("PROJECT_NOT_OPEN");
    return this.state.project;
  }
}
