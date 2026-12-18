import { ApiRevisionTransport, type VersionedSyncRevisionApi } from "../../client-sync/src/revision-transport.ts";
import {
  OfflineMutationQueue,
  type SyncMutation,
  type SyncOutcome,
} from "../../client-sync/src/mutation-queue.js";
import { ClientSyncRunner } from "../../client-sync/src/sync-runner.js";
import { ApiSyncTransport, type VersionedSyncApi } from "../../client-sync/src/api-sync-transport.js";
import { LanguagePackClientRuntime } from "../../client-sync/src/language-pack-client-runtime.ts";
import { presentSyncConflict, type SyncConflictPresentation } from "../../client-sync/src/conflict-presentation.js";
import { WorkspaceReadCacheAdapter, type WorkspaceReadResult } from "../../client-sync/src/workspace-read-cache-adapter.js";
import {
  SCHEDULING_CONTRACT_VERSION,
  validateSchedulingRequest,
  validateSchedulingResult,
  type SchedulingRequest,
  type SchedulingResult,
  type SharedSchedulingCoreAdapter,
} from "./shared-scheduling-adapter.js";

export type OfflineMode = "offline" | "online";
export type DesktopProjectState = { tenant_id: string; project_id: string; revision: number; mode: OfflineMode };

export class DesktopRuntime {
  private state: DesktopProjectState | null = null;
  private readonly mutationQueue = new OfflineMutationQueue();
  private readonly languagePackRuntime = new LanguagePackClientRuntime();
  languagePacks(): LanguagePackClientRuntime { return this.languagePackRuntime; }

  openProject(tenant_id: string, project_id: string, revision: number, mode: OfflineMode = "offline"): DesktopProjectState {
    if (!tenant_id || !project_id || revision < 0) throw new Error("INVALID_PROJECT_CONTEXT");
    this.state = Object.freeze({ tenant_id, project_id, revision, mode }); return this.state;
  }
  current(): DesktopProjectState { if (!this.state) throw new Error("PROJECT_NOT_OPEN"); return this.state; }
  setMode(mode: OfflineMode): DesktopProjectState { const current = this.current(); this.state = Object.freeze({ ...current, mode }); return this.state; }
  advanceRevision(revision: number): DesktopProjectState { const current = this.current(); if (revision < current.revision) throw new Error("REVISION_REGRESSION"); this.state = Object.freeze({ ...current, revision }); return this.state; }
  queueMutation(mutation: SyncMutation): void { const current = this.current(); if (mutation.tenant_id !== current.tenant_id || mutation.project_id !== current.project_id) throw new Error("PROJECT_CONTEXT_MISMATCH"); this.mutationQueue.enqueue(mutation); }
  pendingMutationCount(): number { return this.mutationQueue.size(); }
  acknowledgeMutation(mutationId: string): void { this.mutationQueue.acknowledge(mutationId); }
  async syncOnce(api: VersionedSyncApi): Promise<readonly SyncOutcome[]> { return new ClientSyncRunner(this.mutationQueue, new ApiSyncTransport(api)).runOnce(); }
  async readWorkspace(adapter: Pick<WorkspaceReadCacheAdapter, "read">): Promise<WorkspaceReadResult> {
    const current = this.current();
    return adapter.read(
      { tenant_id: current.tenant_id, project_id: current.project_id, revision: current.revision },
      current.mode === "online",
    );
  }
  /** Offline CPM runs through Shared Core only; the Desktop client never reimplements it. */
  async scheduleOffline(
    core: SharedSchedulingCoreAdapter,
    input: SchedulingRequest,
  ): Promise<SchedulingResult> {
    const current = this.current();
    if (current.mode !== "offline") throw new Error("OFFLINE_SCHEDULING_REQUIRES_OFFLINE_MODE");
    if (input.contract_version !== SCHEDULING_CONTRACT_VERSION) {
      throw new Error("INVALID_SCHEDULING_CONTRACT_VERSION");
    }
    if (
      input.project_context.tenant_id !== current.tenant_id ||
      input.project_context.project_id !== current.project_id ||
      input.project_context.revision !== current.revision
    ) {
      throw new Error("PROJECT_CONTEXT_MISMATCH");
    }
    validateSchedulingRequest(input);
    const result = await core.schedule(input);
    return validateSchedulingResult(result, input.project_context);
  }
  presentConflict(mutation: SyncMutation, outcome: SyncOutcome): SyncConflictPresentation | null { return presentSyncConflict(mutation, outcome); }
  async refreshRevision(api: VersionedSyncRevisionApi): Promise<DesktopProjectState> {
    const current = this.current();
    const result = await new ApiRevisionTransport(api).refresh({
      tenant_id: current.tenant_id,
      project_id: current.project_id,
      revision: current.revision,
    });
    return this.advanceRevision(result.revision);
  }

  async retryStaleRevision(mutationId: string, outcome: SyncOutcome, revisionApi: VersionedSyncRevisionApi): Promise<SyncMutation> {
    if (outcome.mutation_id !== mutationId || outcome.disposition !== "conflict" || outcome.error_code !== "STALE_REVISION") {
      throw new Error("INVALID_STALE_REVISION_RETRY");
    }
    const current = this.current();
    const mutation = this.mutationQueue.pending().find((item) => item.mutation_id === mutationId);
    if (!mutation) throw new Error("MUTATION_NOT_PENDING");
    const revision = await new ClientSyncRunner(this.mutationQueue).refreshConflictRevision(
      mutationId,
      new ApiRevisionTransport(revisionApi),
    );
    if (revision.revision < current.revision) throw new Error("REVISION_REGRESSION");
    const retried = this.mutationQueue.retryAtRevision(mutationId, revision.revision);
    this.advanceRevision(revision.revision);
    return retried;
  }
}
