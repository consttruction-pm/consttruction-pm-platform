import { FetchApiTransport, type ApiTransport, type ProjectContext } from "./client.js";
import {
  ActivityOperationJournal,
  runActivityOperation,
  createActivityOperationKey,
} from "./activity-operation-idempotency.js";
import {
  activityDissolvePath,
  activityDissolveRequest,
  dissolvePlan,
  dissolveRefusal,
  type ActivityDissolveResult,
} from "./activity-dissolve.js";
import {
  createP6FieldRegistryProvider,
  createP6LayoutPersistence,
  loadP6DefaultLayout,
  loadP6LayoutRevisions,
  loadP6Presentation,
} from "./p6-api.js";
import {
  applyRelationshipLagRegister,
  clearRelationshipLag,
  loadRelationshipLagRegister,
  relationshipLagCopy,
  saveRelationshipLag,
} from "./relationship-lag.js";
import type { LayoutDefinition } from "./p6-field-layout-foundation.js";
import { openP6ColumnsDialog } from "./p6-columns-dialog.js";
import { ProjectBootstrap, type ProjectBootstrapState } from "./project-bootstrap.js";
import { ScenarioClient, type ScenarioMenuState, type ScenarioSourceLink } from "./scenario-api.js";
import {
  mountScenarioMergeDialog,
  postMergeNotice,
  refusalNotice,
  statusWriteDeniedReason,
} from "./scenario-merge-dialog.js";
import {
  ceilingNotice,
  dismissCopyBaselinesDialog,
  mountCopyBaselinesDialog,
  staleSelectionNotice,
} from "./scenario-copy-baselines-dialog.js";
import { FetchSessionApi, type CostAccountOption, type OBSNode, type ProjectDefaultsApplicationEvent, type ProjectScheduleSettings, type ProjectStatus, type ProjectStatusEvent, type ProjectSummary } from "./session-api.js";
import {
  findAccountPasswordPanel,
  loadAccountPasswordRule,
  submitAccountPasswordPanel,
  type AccountPasswordEntry,
} from "./account-password.js";
import { WebSyncRuntime } from "./sync-runtime.js";
import { WorkspaceReadClient } from "./workspace-read-api.js";
import {
  addP6Field,
  addP6Fields,
  applyAuthoritativeScheduleFacts,
  applyBaselineDateFacts,
  removeP6Field,
  reorderP6Fields,
  setActivityFilter,
  setActivityGroupBy,
  setActivityGroupLevels,
  setActivitySort,
  setActivitySortLevels,
  toggleActivitySortDirection,
  updateP6FieldPresentation,
  selectActivity,
  selectActivityRange,
  selectedActivityIdList,
  toggleActivitySelection,
  selectWbs,
  setP6Presentation,
  setLocale,
  setCalendarMode,
  setGanttScale,
  setGanttPanDays,
  setGanttZoom,
  setGanttRelationshipsVisible,
  setProgressSpotlight,
  setProgressSpotlightSpan,
  spotlightWindow,
  type WorkspaceActivityRow,
  type WorkspaceActivityGroupLevel,
  type WorkspaceActivitySortLevel,
  type WorkspaceLocale,
  type WorkspaceMenuKey,
  type WorkspaceState,
} from "./workspace-model.js";
import {
  beginWorkspaceRepaint,
  buildActivityNetworkLayoutMetadata,
  refreshProjectRegister,
  invalidateWorkspaceRender,
  isWorkspaceTopLayoutAvailable,
  isWorkspaceTraceLogicAvailable,
  isWorkspaceUsageAvailable,
  openActivityNetworkOptions,
  readWorkspaceBottomLayout,
  readWorkspaceTopLayout,
  renderMainWorkspace,
  storeWorkspaceBottomLayout,
  storeWorkspaceTopLayout,
  topLayoutForCommand,
  type ScenarioContextCommand,
} from "./workspace-view.js";
import { parseNetworkLayoutObject, type NetworkCopySource } from "./workspace-network-options.js";
import { collapseAllWbsIds, getCollapsedWbsIds, setCollapsedWbsIds, wbsPathIds } from "./workspace-wbs-display.js";
import { wbsClipboardLabels } from "./workspace-wbs-clipboard.js";
import { wbsMovePlan } from "./workspace-wbs-hierarchy.js";
import { filterAndSortActivities } from "./workspace-filter-sort.js";
import { applyAutoReorg, AutoReorgController, isAutoReorgWindow } from "./workspace-auto-reorg.js";
import {
  readCollapsedWbsMetadata,
  readGroupSortMetadata,
  withCollapsedWbsMetadata,
  withGroupSortMetadata,
} from "./workspace-layout-settings.js";
import { applyActivityFilterState, createActivityFilterDateContext } from "./workspace-activity-filters.js";
import { fitGanttScale } from "./workspace-gantt.js";
import { renderWorkspaceStartup } from "./workspace-startup.js";
import {
  buildResourceChoices,
  loadResourceDictionary,
  type ResourceDictionaryEntry,
} from "./resource-dictionary.js";
import {
  getBootstrapLabels,
  getBootstrapErrorCopy,
  isSessionBootstrapError,
} from "./bootstrap-labels.js";
import { formatJalaliDateInput, isValidCanonicalIsoDate, parseJalaliDateInput } from "./workspace-jalali-entry.js";
import {
  readDefaultProject,
  readRequestedProjectId,
  readWorkspaceLocalePreference,
  readWorkspaceMenuPreference,
  readWorkspaceProjectPreference,
  rememberWorkspaceLocale,
  rememberWorkspaceMenu,
  rememberWorkspaceProject,
  writeDefaultProject,
} from "./workspace-preferences.js";
import {
  readShortcutOverrides,
  rememberShortcutOverrides,
} from "./workspace-shortcut-preferences.js";
import {
  applyPageSetup,
  applyPageSetupBands,
  readPageSetup,
  writePageSetup,
  type PageSetup,
  type PageSetupBandValues,
  type PageSetupTab,
} from "./workspace-page-setup.js";
import {
  DEFAULT_USER_PREFERENCES,
  mailReadout,
  readUserPreferences,
  resolveStartupMenu,
  retainLagForDissolve,
  startupDialogsFor,
  wizardEnabledFor,
  withWelcomeSuppressed,
  writeUserPreferences,
  type UserPreferences,
} from "./workspace-user-preferences.js";
import {
  defaultScheduleCheckSettings,
  evaluateScheduleCheck,
  readScheduleCheckSettings,
  renderScheduleCheckCsv,
  scheduleCheckDefaultFileName,
  writeScheduleCheckSettings,
  type ScheduleCheckAction,
  type ScheduleCheckDialogState,
  type ScheduleCheckReport,
  type ScheduleCheckSettings,
  type ScheduleCheckTab,
} from "./workspace-schedule-check.js";
import {
  defaultReportWizardDraft,
  editReportWizardColumns,
  loadReportWizardModel,
  reportWizardDefinitionLines,
  reportWizardDraftFromEntry,
  reportWizardRunParameters,
  runReportWizard,
  setReportWizardSubject,
  storeReportWizard,
  validateReportWizardDraft,
  reportWizardReadResult,
  type ReportWizardAction,
  type ReportWizardDraft,
  type ReportWizardPreview,
  type ReportWizardState,
  type ReportWizardStep,
} from "./workspace-report-wizard.js";
import {
  createReportBatch,
  createReportGroup,
  deleteReportBatch,
  deleteReportGroup,
  defaultReportBatchesState,
  defaultReportGroupsState,
  loadReportBatchModel,
  loadReportGroups,
  runReportBatch,
  planGroupMove,
  updateReportBatch,
  updateReportGroup,
  reportBatchesReadResult,
  reportGroupsReadResult,
  REPORT_ORGANIZATION_DRAFT_FIELDS,
  type ReportBatchesAction,
  type ReportBatchesDialogState,
  type ReportBatchesDraft,
  type ReportGroupsAction,
  type ReportGroupsDialogState,
  type ReportGroupsDraft,
} from "./workspace-report-organizations.js";
import {
  buildSettingsBody,
  defaultLevelResourcesDraft,
  defaultLevelResourcesState,
  levelingDraftIssues,
  loadLevelResourcesCatalogue,
  loadStoredScheduleSettings,
  parseLevelingLogDocument,
  priorityRowAdd,
  priorityRowMove,
  priorityRowRemove,
  levelResourcesReadResult,
  type LevelResourcesAction,
  type LevelResourcesActionPayload,
  type LevelResourcesDialogState,
} from "./workspace-level-resources.js";
import {
  defaultMonitorThresholdsState,
  monitorAllThresholds,
  monitorThresholdsReadResult,
  type MonitorThresholdsAction,
  type MonitorThresholdsActionPayload,
  type MonitorThresholdsDialogState,
} from "./workspace-monitor-thresholds.js";
import {
  ALL_PORTFOLIO_KEY,
  loadPortfolioSelection,
  storePortfolioSelection,
  portfolioReadResult,
  type PortfolioSelectionDialogState,
} from "./workspace-portfolio.js";
import {
  buildSummarizeRemovalBody,
  buildSummarizeRunBody,
  defaultSummarizeDraft,
  defaultSummarizeState,
  loadSummarizeCatalogue,
  removeSummarizeSpreads,
  runSummarize,
  summarizeDraftIssues,
  summarizeScopeOfCommand,
  summarizeReadResult,
  type SummarizeAction,
  type SummarizeActionPayload,
  type SummarizeDialogState,
  type SummarizeScope,
} from "./workspace-summarize.js";
import { getWorkspaceShellLabels } from "./shell-labels.js";
import { moduleMenuFromPath } from "./workspace-module-routes.js";
import {
  activeIndustryLabel,
  clearIndustryTerminologySnapshot,
  industrySnapshotFromPreferences,
  industryStartupMenuWhenUnremembered,
  readIndustryTerminologySnapshot,
  setIndustryTerminologySnapshot,
} from "./workspace-terminology.js";
import { renderLandingPage } from "./landing.js";
import { getAvailableWorkspaceLocales, getWorkspaceLocaleDirection, getWorkspaceLocaleDisplayName, translateWorkspaceUiText } from "./workspace-localization.js";
import { createWorkspaceLanguageSelect } from "./workspace-language-switch.js";
import { mountAIActionPanel } from "./ai-action-panel.js";
import { mountAIAssistantChatPanel } from "./ai-assistant-chat.js";
import { mountScheduleCyclePanels, extractScheduleCheck, runAuthoritativeSchedule } from "./schedule-cycle.js";
import { mountWorkspaceCalendarPage } from "./workspace-calendars.js";
import { loadAssignmentPeriods, updateWorkspaceAssignmentsPage, type AssignmentPeriod } from "./workspace-assignments.js";
import { updateWorkspaceResourcesPage } from "./workspace-resources.js";
import {
  LAYOUT_SELECTION_STORAGE_PREFIX,
  layoutDisplayName,
  layoutHasUnsavedChanges,
  layoutScopeLabel,
  loadLayoutCatalog,
  mountWorkspaceLayoutSelector,
  parseLayoutDocument,
  parseLayoutSelections,
  readLayoutSelection,
  serializeLayoutDocument,
  writeLayoutSelection,
  type LayoutSelection,
  type StoredLayoutScope,
} from "./workspace-layout-selector.js";
import {
  layoutAvailabilityLabel,
} from "./workspace-tracking-layouts.js";
import {
  TRACKING_LAYOUT_LIST_LIMIT_MAX,
  listTrackingLayouts,
  openTrackingLayout,
} from "./tracking-layout-api.js";
import {
  activityPublishRows,
  defaultPublishLayoutsDraft,
  nextPublishLayoutSort,
  offerPublishDownload,
  publishFileName,
  publishSnapshotByteSize,
  publishSnapshotDocument,
  trackingPublishRows,
  trackingLayoutSections,
  publishLayoutsReadResult,
  type PublishLayoutColumn,
  type PublishLayoutKind,
  type PublishLayoutRow,
  type PublishLayoutWritten,
  type PublishLayoutsAction,
  type PublishLayoutsDialogState,
} from "./workspace-publish-layouts.js";
import {
  CODE_DICTIONARY_DIALOGS,
  CODE_DICTIONARY_SCOPE_KIND,
  defaultCodeDictionaryState,
  defaultNewCodeDraft,
  dictionaryReadResult,
  isCodeDictionaryDialog,
  validateNewCode,
  type CodeDictionaryDialogName,
  type CodeDictionaryDialogState,
  type NewCodeDraft,
} from "./workspace-code-dictionary.js";
import {
  codeCeilingValue,
  createCodeDefinition,
  loadCodeDictionary,
} from "./workspace-codes.js";
import { mountWorkspaceExpensesPage } from "./workspace-expenses.js";
import { mountWorkspaceRisksPage } from "./workspace-risks.js";
import { mountWorkspaceReportsPage } from "./workspace-reports.js";
import { mountWorkspaceTrackingPage } from "./workspace-tracking.js";
import {
  loadPreferences,
  loadUsers,
  mountWorkspaceAdministrationPage,
  ONLINE_HELP_DEFAULT_URL,
  type AdminTab,
} from "./workspace-administration.js";
import { mountWorkspaceExchangePage } from "./workspace-exchange.js";
import { downloadActivityWorkbook, saveWorkbookDownload } from "./workspace-activity-export.js";
import { mountWorkspaceBackupPage } from "./workspace-backup.js";
import { mountWorkspaceComparisonsDialog } from "./workspace-comparisons.js";
import { mountProjectDeleteDialog } from "./project-delete-dialog.js";
import { mountWorkspaceApplyActualsDialog } from "./workspace-apply-actuals.js";
import { mountWorkspaceProjectCheckerDialog } from "./workspace-project-checker.js";
import { mountWorkspaceUpdateProgressDialog } from "./workspace-update-progress.js";
import { mountWorkspaceTopDownEstimationDialog } from "./workspace-top-down-estimation.js";
import { mountWorkspaceStatusUpdateDialog } from "./workspace-status-update.js";
import { mountWorkspaceJobServicesDialog } from "./workspace-job-services.js";
import { mountWorkspaceProjectWebsiteDialog } from "./workspace-project-website.js";
import { mountWorkspaceIssueNavigatorDialog } from "./workspace-issue-navigator.js";
// TOOLS-003: Tools > Launching External Applications (Help v26 Ch.11, matrix row 113). The menu rows
// are the administrator's dictionary read from /menu, and the window is the /resolve payload.
import {
  loadExternalApplicationMenu,
  type ExternalApplicationMenuRow,
} from "./workspace-external-applications.js";
import {
  externalApplicationLaunchSelection,
  mountWorkspaceExternalApplicationLaunchDialog,
} from "./workspace-external-application-launch.js";
// ADM-005: the Launch and Copy gestures over a website shown from a record (ch. 12 printed p. 4).
import { bindWebsiteGestures } from "./workspace-website-launch.js";
import { mountWorkspaceGlobalChangesDialog } from "./workspace-global-changes.js";
import { mountWorkspaceTrackingLayoutsDialog, requestTrackingLayoutReveal } from "./workspace-tracking-layouts.js";
// UTIL-002c: File > Check Out / File > Check In (Help v26 pages.txt:2832 and :2849) open the Ch.13
// wizard, which drives the served p6-remote-exchange.v1 contract.
import { mountWorkspaceRemoteExchangeDialog } from "./workspace-remote-exchange.js";
import type { RemoteExchangeProcedure } from "./remote-exchange-api.js";
import { mountWorkspaceReplaceDialog } from "./workspace-replace.js";
import {
  activityFindHits,
  clearWorkspaceFindSession,
  elementFindHits,
  findWindowRows,
  mountWorkspaceFindDialog,
  repeatWorkspaceFind,
  wbsFindHits,
  type FindCriteria,
  type FindHit,
} from "./workspace-find.js";
import { loadThresholds, mountWorkspaceThresholdsPage } from "./workspace-thresholds.js";
import { mountWorkspaceIssuesPage, requestIssueReveal } from "./workspace-issues.js";
import { mountWorkspaceDocumentsPage } from "./workspace-documents.js";
import { loadBaselineActivityDates, loadBaselines, loadScheduleDataDate, mountWorkspaceCostPage, type BaselineRecord } from "./workspace-cost.js";
import { readProfileOptions } from "./workspace-profile-options.js";
import {
  DISABLED_EVM_PERIOD_SERIES,
  loadEarnedValuePeriodSeries,
  type EarnedValuePeriodSeriesSource,
} from "./workspace-evm-period-series.js";
import { mountWorkspaceProgressPage } from "./workspace-progress.js";
import { mountWorkspaceRolesPage } from "./workspace-roles.js";
import { mountFormulaEditorPanel } from "./p6-formula-panel.js";
import { mountInterchangePanel } from "./p6-interchange-panel.js";
import { mountCapacityPanel } from "./p6-capacity-panel.js";
import { openDesktopDialog, renderDesktopShell, WINDOW_TITLES, type DesktopCommand } from "./workspace-desktop-shell.js";
import {
  canAdministerProject,
  canWriteProject,
  isPlatformOwner,
  isProjectAdmin,
} from "./workspace-permissions.js";
import { renderStatusBar, type ChromeLayoutState } from "./workspace-chrome.js";
import { enhanceActivityDetails, invalidateActivityDetailsCache } from "./workspace-activity-details.js";
import { enhanceWorkspaceComments, openWorkspaceComments } from "./workspace-comments.js";
import { mountWorkspaceMobile } from "./workspace-mobile.js";
import { openFormBuilder, type FormBuilderHandle } from "./workspace-forms.js";
import type { DesktopLayoutPatch } from "./workspace-dialogs.js";
import {
  DEFAULT_PRESENTATION,
  normalizePresentation,
  presentationDataAvailability,
  presentationFontFamily,
  type WorkspacePresentation,
} from "./workspace-presentation.js";
import {
  DEFAULT_OPEN_WINDOWS,
  closeWorkspaceWindow,
  openWorkspaceWindow,
  readProjectWorkspaceWindows,
  readWorkspaceWindows,
  rememberProjectWorkspaceWindows,
  rememberWorkspaceWindowOrder,
  rememberWorkspaceWindows,
} from "./workspace-windows.js";
import {
  activateTabGroupWindow,
  mergeAllTabGroups,
  moveTabGroupWindow,
  readTabGroupArrangement,
  rememberTabGroupArrangement,
  resizeTabGroupSplit,
  syncTabGroupArrangement,
  tileHorizontally,
  tileVertically,
  type TabGroupArrangement,
  type TabGroupSplitRef,
} from "./workspace-tab-groups.js";
import {
  readProjectTabs,
  readRecentProjects,
  rememberProjectTabs,
  rememberRecentProject,
} from "./workspace-project-tabs.js";
import {
  isWorkspaceToolbarGroup,
  readHiddenToolbarGroups,
  rememberHiddenToolbarGroups,
  toggleToolbarGroup,
} from "./workspace-toolbars.js";
import {
  setToolbarsLocked,
  defaultToolbarConfig,
  findToolbarFamily,
  readToolbarConfig,
  resetAllToolbars,
  setFamilyVisible,
  toolbarFamilyRows,
  toolbarWorkspaceKey,
  writeToolbarConfig,
  type ToolbarWorkspaceConfig,
} from "./workspace-toolbar-config.js";
// CB-64: View > Toolbars > Customize opens the dialog the rail module owns.
import { openToolbarCustomizeFromMenu } from "./workspace-toolbar-view.js";
import {
  rememberWorkspaceDetailsVisible,
  resolveWorkspaceDetailsVisible,
} from "./workspace-details-preference.js";
import {
  applyWorkspaceTheme,
  isWorkspaceTheme,
  WORKSPACE_THEME_IDS,
  readWorkspaceTheme,
  rememberWorkspaceTheme,
  workspaceThemeLabels,
  type WorkspaceTheme,
} from "./workspace-theme.js";
import { liveWorkspaceProjectHref, resolveWorkspaceLoginPath, workspaceLoginNextPath } from "./workspace-visual-demo-route.js";

type LayoutHistoryNotice = "undone" | "redone" | "restored" | "empty" | "failed" | "conflict";

type LayoutHistoryState = {
  undo: LayoutDefinition[];
  redo: LayoutDefinition[];
  noticeKey: LayoutHistoryNotice | null;
  revisions: LayoutDefinition[] | null;
  revisionRequest: Promise<LayoutDefinition[]> | null;
  revisionEpoch: number;
  revisionLoadFailed: boolean;
};

const layoutHistoryStore = new Map<string, LayoutHistoryState>();
/** One transport for activity-scoped detail reads; never rebuilt per render. */
/**
 * Stamp which relationships carry a lag-calendar override (Help Schedule Options,
 * engineering pages.txt:32043-32048, applied per relationship).
 *
 * The register read is advisory: a deployment without the editor answers with no
 * rows, and the panel then shows the project-wide answer for every row — which is
 * exactly what the register means by "no override".
 */
async function hydrateRelationshipLagRegister(
  nextState: WorkspaceState,
  transport: ApiTransport,
): Promise<WorkspaceState> {
  if (!nextState.relationships.length) return nextState;
  const register = await loadRelationshipLagRegister(transport, nextState.context.project_id, nextState.context);
  if (!register.size) return nextState;
  return { ...nextState, relationships: applyRelationshipLagRegister(nextState.relationships, register) };
}

let detailsTransport: FetchApiTransport | null = null;
function getDetailsTransport(): FetchApiTransport {
  detailsTransport ??= new FetchApiTransport(window.location.origin);
  return detailsTransport;
}
let currentWorkspaceState: WorkspaceState | null = null;
let currentBootstrap: ProjectBootstrap | null = null;
/**
 * Tools > Disable Auto-Reorganization (Help v26 Ch.11 printed page 26 of 31). Deliberately memory-only:
 * Help switches the feature back on when the project closes or the user logs out, and a layout or
 * localStorage copy of the switch would survive exactly those two events.
 */
const autoReorg = new AutoReorgController();
/**
 * The Projects register's scenario menu answers (Help v26 pp.24-25, SC-12).
 *
 * A context menu is built synchronously, so the answer cannot be awaited at the click;
 * main.ts reads it when the register loads and again on every right-click, and the view
 * renders only what is cached here. A row with no answer yet keeps the shape it always
 * had, which is the one direction a stale read is allowed to be wrong in: the cache can
 * take an entry away, and can never grant one the service would refuse (DEC-014).
 */
const scenarioMenuStates = new Map<string, ScenarioMenuState>();
const scenarioMenuPending = new Set<string>();
let scenarioMenuClient: ScenarioClient | null = null;

async function prefetchScenarioMenuStates(only?: string): Promise<void> {
  const bootstrap = currentBootstrap;
  if (!bootstrap) return;
  scenarioMenuClient ??= new ScenarioClient(new FetchApiTransport(window.location.origin));
  const client = scenarioMenuClient;
  const rows = bootstrap.openableProjects().filter((project) => !only || project.project_id === only);
  await Promise.all(rows.slice(0, 24).map(async (project) => {
    if (scenarioMenuPending.has(project.project_id)) return;
    scenarioMenuPending.add(project.project_id);
    try {
      const result = await client.getMenuState(
        { tenant_id: project.tenant_id, project_id: project.project_id, revision: project.revision },
        project.project_id,
      );
      if (result.ok) scenarioMenuStates.set(project.project_id, result.data);
    } finally {
      scenarioMenuPending.delete(project.project_id);
    }
  }));
}
/**
 * The Projects register's Source Project column (Help v26 p.24, SC-13).
 *
 * One batch read answers every row the session's list contains, because p.24 makes the
 * link a field of the row rather than a dialog lookup. Like the menu cache above, it is
 * only ever cleared and refilled from the service's own answer: a row whose link the
 * server did not name shows an empty field, so a stale read can remove the value but can
 * never invent one (DEC-014).
 */
const scenarioSourceLinks = new Map<string, ScenarioSourceLink>();
let scenarioSourceLinksClient: ScenarioClient | null = null;
let scenarioSourceLinksInflight: Promise<void> | null = null;
/** Registers that asked for the column while a read was already in flight. */
const scenarioSourceLinksWaiting = new Set<HTMLElement>();
/** Set when a caller arrived mid-flight: the rows that appeared after that read was
 * composed are not in its answer, so one more pass is needed before anyone is painted. */
let scenarioSourceLinksFollowUp = false;

function repaintWaitingRegisters(): void {
  for (const host of scenarioSourceLinksWaiting) refreshProjectRegister(host);
  scenarioSourceLinksWaiting.clear();
}

function prefetchScenarioSourceLinks(host?: HTMLElement | null): Promise<void> {
  if (host) scenarioSourceLinksWaiting.add(host);
  if (scenarioSourceLinksInflight) {
    // The answer on its way was asked for the row list as it stood when it left, so it cannot
    // name a reflection created since. Dropping this caller's host with it would leave the new
    // row's Source Project field empty until the page reloads, which the column's own promise
    // does not allow: the field belongs to the row the session list already shows (DEC-015).
    scenarioSourceLinksFollowUp = true;
    return scenarioSourceLinksInflight;
  }
  const run = (async () => {
    const bootstrap = currentBootstrap;
    if (!bootstrap) {
      scenarioSourceLinksWaiting.clear();
      scenarioSourceLinksFollowUp = false;
      return;
    }
    const rows = bootstrap.openableProjects();
    if (!rows.length) {
      scenarioSourceLinks.clear();
      scenarioSourceLinksFollowUp = false;
      repaintWaitingRegisters();
      return;
    }
    scenarioSourceLinksClient ??= new ScenarioClient(new FetchApiTransport(window.location.origin));
    const first = rows[0];
    const result = await scenarioSourceLinksClient.getSourceLinks(
      { tenant_id: first.tenant_id, project_id: first.project_id, revision: first.revision },
      rows.map((row) => row.project_id),
    );
    // A refusal leaves the cells that are already shown rather than guessing, and it is no
    // reason to start a second read behind the caller's back.
    if (!result.ok) {
      scenarioSourceLinksWaiting.clear();
      scenarioSourceLinksFollowUp = false;
      return;
    }
    scenarioSourceLinks.clear();
    for (const [projectId, link] of Object.entries(result.data.links)) {
      scenarioSourceLinks.set(projectId, link);
    }
    // The register was painted before this answer existed, so every register that asked for the
    // column is repainted here — including the one that asked while this read was already in
    // flight, which is painted by the follow-up pass instead.
    if (scenarioSourceLinksFollowUp) return;
    repaintWaitingRegisters();
  })();
  scenarioSourceLinksInflight = run;
  run.finally(() => {
    if (scenarioSourceLinksInflight === run) scenarioSourceLinksInflight = null;
    if (scenarioSourceLinksFollowUp) {
      scenarioSourceLinksFollowUp = false;
      // The hosts still queued are painted by this pass, not by the answer they had to wait for.
      void prefetchScenarioSourceLinks();
    }
  });
  return run;
}

/** Authoritative metadata of the open project, read from the session service. */
let activeProjectSummary: ProjectSummary | null = null;
let activeProjectSummaryProjectId: string | null = null;
/** Real cost-account hierarchy of the open project, read once per project. */
let activeCostAccounts: CostAccountOption[] = [];
let activeCostAccountsProjectId: string | null = null;
const activeCostAccountsInflight = new Set<string>();
/**
 * RES-006: the project's resource master, read once per project from the same
 * register the assignment panel uses. Ch. 5 printed p. 25 offers "Choose a
 * resource, then click Select.", so the activity editor presents stored
 * resources rather than free text, and a failed read leaves the stored id
 * visible instead of inventing alternatives.
 */
let activeResourceDictionary: readonly ResourceDictionaryEntry[] = [];
let activeResourceDictionaryProjectId: string | null = null;
let activeResourceDictionaryError: string | null = null;
const activeResourceDictionaryInflight = new Set<string>();
/**
 * TOOLS-003: the Tools rows of the administrator's external-application dictionary, read from the
 * served /menu endpoint rather than assembled here. Help's two display rules — VisibleInMenu hides a
 * row (23092-23093) and an entry whose tags need an open project is disabled when none is (23048-23049,
 * 23089-23091) — are the server's answer, carried in each row's enabled pair. The key includes the
 * open tab set, because that set is one of the inputs those rules read.
 */
let activeExternalApplications: readonly ExternalApplicationMenuRow[] = [];
let activeExternalApplicationsKey: string | null = null;
let activeExternalApplicationsError: string | null = null;
const activeExternalApplicationsInflight = new Set<string>();
/** Data Date published by the open project's schedule settings, never guessed. */
let activeProjectDataDate: string | null = null;
let activeProjectDataDateProjectId: string | null = null;
const activeProjectDataDateInflight = new Set<string>();
/** Admin Preferences General tab default activity duration, read per project. */
let activeActivityDurationDefault = "";
let activeActivityDurationDefaultProjectId: string | null = null;
const activeActivityDurationDefaultInflight = new Set<string>();
/**
 * Baseline windows of the open project, read from the selected stored baseline
 * through the comparison endpoint. The browser projects these dates into the
 * existing baseline cells; it never calculates a baseline window itself.
 */
type ActiveBaselineFacts = {
  scopeKey: string;
  baselineId: string;
  name: string;
  activities: Record<string, { start: string; finish: string }>;
};
let activeBaselineFacts: ActiveBaselineFacts | null = null;
const activeBaselineInflight = new Set<string>();
/** Stored assignment periods projected by the Activity Usage views, never derived. */
let activeAssignmentPeriods: readonly AssignmentPeriod[] = [];
let activeAssignmentPeriodsProjectId: string | null = null;
let activeAssignmentPeriodsStatus: "loading" | "loaded" | "error" = "loaded";
let activeAssignmentPeriodsError: string | null = null;
const activeAssignmentPeriodsInflight = new Set<string>();
/** Financial-period EVM series shown when the Activity Usage option is on. */
let activeEarnedValuePeriodSeries: EarnedValuePeriodSeriesSource = DISABLED_EVM_PERIOD_SERIES;
let activeEarnedValuePeriodSeriesKey: string | null = null;
let activeEarnedValuePeriodSeriesProjectId: string | null = null;
const activeEarnedValuePeriodSeriesInflight = new Set<string>();
/** Open windows and deferred focus are browser-local shell state, not project data. */
let openWindowKeys: WorkspaceMenuKey[] | null = null;
/** Project whose per-project window set the shell currently reads. */
let activeWorkspaceProjectId: string | null = null;
/** Signed-in user for browser-local preferences that must not leak between profiles. */
let activeWorkspaceUserId = "";
/** Roles from the authenticated session; administration menus are gated by these. */
let activeWorkspaceRoles: readonly string[] = [];
/** Active presentation skin; token-only, never part of project state. */
let activeWorkspaceTheme: WorkspaceTheme = readWorkspaceTheme();
/**
 * Help p.66 Page Setup: the printed page is a per-user, per-project browser
 * preference. Reading it also writes the @page rules, because the browser's print
 * pass is the only page contract a web app controls.
 */
function currentPageSetup(projectId: string) {
  const setup = readPageSetup(activeWorkspaceUserId, projectId);
  applyPageSetup(setup);
  return setup;
}
function storePageSetup(projectId: string, setup: ReturnType<typeof currentPageSetup>) {
  writePageSetup(activeWorkspaceUserId, projectId, setup);
  applyPageSetup(setup);
  printedBandSetup = setup;
}
/**
 * ADM-004o: the account's own User Preferences register - Help ch.3's Email, Assistance and Startup
 * fields - read per render like the printed page above, so a second tab that saved a choice is
 * honoured without a reload. An unsigned shell reads the shipped defaults rather than somebody else's
 * row: the register is keyed by the user id, and an empty id addresses nothing.
 */
function currentUserPreferences(): UserPreferences {
  return readUserPreferences(activeWorkspaceUserId ?? "");
}
/**
 * ADM-004o row 116: Help's two at-startup dialogs (pages.txt:2336-2343). The flag is module-level and
 * one-shot because renderApp runs again after nearly every command — a preference applied per render
 * would raise the Issue Navigator or the Welcome dialog again the moment the user had shut it. Once
 * per page load is what "each time you open the module" says.
 */
let startupDialogsApplied = false;

function applyStartupDialogs(host: HTMLElement, runCommand: (command: DesktopCommand) => void): void {
  if (startupDialogsApplied) return;
  startupDialogsApplied = true;
  const dialogs = startupDialogsFor(currentUserPreferences());
  if (!dialogs.issueNavigator && !dialogs.welcome) return;
  // Issue Navigator first so the Welcome dialog, which decides which project this session works in,
  // is the one on top; both are the shipped dialogs rather than a copy of one.
  if (dialogs.issueNavigator) runCommand("tools.issue-navigation");
  if (dialogs.welcome) openDesktopDialog(host, "welcome");
}
/**
 * CB-30: the values Help's Header/Footer bands print ("Define Header: Select the subject area for
 * each header section", pages.txt:32473). They are resolved by the render pass, which is the only
 * place that holds the project label, the layout name and the data date together, and an unresolved
 * subject prints as an empty section rather than as a guess.
 */
let printedBandSetup: PageSetup | null = null;
let printedBandValues: PageSetupBandValues = {};
let printedBandFingerprint = "";

function printedDateValue(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/**
 * Writes the two bands into the document body. They live outside the shell host on purpose:
 * renderDesktopShell replaces host.innerHTML, which is the CB-29 defect class, and a band inside that
 * host would disappear from the sheet mid-repaint. Re-applying is keyed on the contract and the
 * resolved values, so a render that changes neither touches no node.
 */
function applyPrintedBands(setup: PageSetup, values: PageSetupBandValues): void {
  printedBandSetup = setup;
  printedBandValues = { ...printedBandValues, ...values };
  const fingerprint = JSON.stringify([setup.header ?? null, setup.footer ?? null, printedBandValues]);
  if (fingerprint === printedBandFingerprint) return;
  printedBandFingerprint = fingerprint;
  applyPageSetupBands(setup, typeof document === "undefined" ? null : document, printedBandValues);
}

/** File > Print refreshes only the print date: a session kept open past midnight prints the day the sheet came out. */
function refreshPrintedBandDate(): void {
  if (!printedBandSetup) return;
  if (printedBandValues["printed-date"] === printedDateValue()) return;
  applyPrintedBands(printedBandSetup, { "printed-date": printedDateValue() });
}
/**
 * Which Page Setup tab is showing (Help p.111 gives the dialog a tab strip). Session-only like the
 * Check Schedule tab: the paper is stored, but where the user was standing in the dialog is not a
 * print contract.
 */
let pageSetupTab: PageSetupTab = "page";
/**
 * Tools > Check Schedule (Help p.34): the parameter sheet persists like Page
 * Setup, but the produced report is a session artefact - it belongs to one
 * calculation snapshot, so it is never stored or restored from browser storage.
 */
const scheduleCheckReports = new Map<string, ScheduleCheckReport>();
const scheduleCheckFileNames = new Map<string, string>();
/** File names this session already downloaded, so Help's "Overwrite existing" is honest. */
const scheduleCheckSavedNames = new Map<string, Set<string>>();
let scheduleCheckTab: ScheduleCheckTab = "relationships";
let scheduleCheckRunning = false;
let scheduleCheckError: string | null = null;
function scheduleCheckKey(userId: string, projectId: string): string {
  return `${userId || "anon"}:${projectId || "none"}`;
}
/**
 * Tools > Report Wizard (Help p.16 Alt-T, W): the wizard is stateless on disk -
 * every draft value lives in `p6-report-api.v1` once Finish runs, and the
 * catalogue is read from the server rather than remembered here. The session
 * keeps only the draft being edited, keyed by user and project so switching
 * either cannot carry a half-built definition across the boundary the server
 * authorises.
 */
let reportWizardState: ReportWizardState | null = null;
let reportWizardKey = "";
let reportWizardLoading = false;
function currentReportWizardState(): ReportWizardState {
  return reportWizardState ?? {
    step: "subject",
    draft: defaultReportWizardDraft(),
    catalogue: null,
    reports: [],
    preview: null,
    busy: false,
    error: null,
  };
}
/**
 * Report Groups and Batch Reports (Help p.16 Tools > Reports flyout). Both
 * dialogs render the stored organization contract; like the wizard, the session
 * keeps only the draft being edited, keyed by user and project so switching
 * either cannot carry a half-built row across the boundary the server authorises.
 */
let reportGroupsState: ReportGroupsDialogState | null = null;
let reportGroupsKey = "";
let reportGroupsLoading = false;
let reportBatchesState: ReportBatchesDialogState | null = null;
let reportBatchesKey = "";
let reportBatchesLoading = false;
let levelResourcesState: LevelResourcesDialogState | null = null;
let levelResourcesKey = "";
let levelResourcesLoading = false;
// CB-39 layer 1: Tools > Monitor Thresholds (Help v26 printed p.103 of 187). Host state, not DOM
// state: the dialog reports the register read and the batch result it was given, so a repaint cannot
// leave it showing a window or a count the store does not hold.
let monitorThresholdsState: MonitorThresholdsDialogState | null = null;
let monitorThresholdsLoading = false;
// File > Select Project Portfolio (Help v26 Alt-F, L): the session's portfolio contract, the
// radio the user is on, and whether a read is already in flight. Host-owned like every other
// dialog state, because the shell never fetches.
let portfolioState: PortfolioSelectionDialogState | null = null;
let portfolioLoading = false;
let summarizeState: SummarizeDialogState | null = null;
let summarizeKey = "";
let summarizeLoading = false;
/**
 * Tools > Publish > Activity Layouts / Tracking Layouts (Help v26 printed pp.147 and 161 of
 * 187): one register state per dialog, host-owned like every other dialog's, plus the scope
 * key they were read for and a per-kind in-flight flag. The registers are read-only here:
 * publishing writes a file, never a layout.
 */
let publishActivityLayoutsState: PublishLayoutsDialogState | null = null;
let publishTrackingLayoutsState: PublishLayoutsDialogState | null = null;
let publishLayoutsKey = "";
const publishLayoutsLoading: Record<PublishLayoutKind, boolean> = { activity: false, tracking: false };
function currentReportGroupsState(): ReportGroupsDialogState {
  return reportGroupsState ?? defaultReportGroupsState();
}
function currentReportBatchesState(): ReportBatchesDialogState {
  return reportBatchesState ?? defaultReportBatchesState();
}
/**
 * Enterprise > Resource Codes / Project Codes / Activity Codes (Help v26 Dictionaries toolbar,
 * engineering-v26 pages.txt:3535-3543 and :3564-3575; G57535-02 pp.145-148 for the third).
 * Three windows, one stored dictionary: each keeps its own draft and its own "read" flag, and
 * all are dropped when the user or project changes because the read runs on the opened
 * project's context even for the tenant catalogue, whose rows are merged into it
 * (p6_code_api.py:193-218). Host-owned like every other dialog state - the shell never fetches.
 */
const codeDictionaryStates: Partial<Record<CodeDictionaryDialogName, CodeDictionaryDialogState>> = {};
let codeDictionaryKey = "";
// One entry per window, derived from the family itself: a fourth dictionary would otherwise
// need this literal updated in step, and the submit guards below read the same record.
const codeDictionaryLoading = Object.fromEntries(
  CODE_DICTIONARY_DIALOGS.map((name) => [name, false]),
) as Record<CodeDictionaryDialogName, boolean>;
function currentCodeDictionaryState(name: CodeDictionaryDialogName): CodeDictionaryDialogState {
  return codeDictionaryStates[name] ?? defaultCodeDictionaryState(name);
}
/** Help's "Save Report To" as a browser download; nothing but the report leaves the page. */
function downloadScheduleCheckReport(fileName: string, report: ScheduleCheckReport): void {
  const url = URL.createObjectURL(new Blob([renderScheduleCheckCsv(report)], { type: "text/csv" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = fileName;
  anchor.rel = "noopener";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
let pendingDesktopFocusSelector: string | null = null;
let pendingDesktopAction: (() => void) | null = null;
/** The tab keys `mountWorkspaceAdministrationPage` paints, used to carry one across a render. */
const ADMIN_TAB_KEYS = new Set<string>([
  "preferences",
  // ADM-004n: the organization's row of the same dialog (ch. 12 printed p. 3 of 49). It rides here for the
  // same reason as the three tabs below - saving that row re-reads the project's, which runs
  // `onPreferencesSaved` and rebuilds the window - and a key outside this set would land the administrator
  // back on Preferences with the confirmation line they just read gone.
  "application-preferences",
  "industry",
  // The three tabs ch. 12 printed pp. 6-7 documents. They ride here because the preferences write
  // invalidates the cached default-duration read, which rebuilds the window: a key outside this set
  // would drop the administrator back to Preferences mid-edit.
  "data-limits",
  "id-lengths",
  "time-periods",
  "exception-sites",
  "categories",
  "dictionaries",
  "currencies",
  "udfs",
  "users",
  "security",
  "matrix",
  "calendars",
  "periods",
  "consent",
  "consent-status",
  "audit",
]);
/**
 * Administration window tab the next mount must open: the one an Organization command
 * asked for, or the one the administrator is standing on when a workspace re-render
 * rebuilds the window (ch. 12 printed p. 9 leaves the dialog open on its own tab after
 * Save). Typed as the dialog's own tab union so a new tab cannot be silently dropped.
 */
let pendingAdminTab: AdminTab | null = null;
/** The tab the open Administration window last painted, or null once it is closed. */
let rememberedAdminTab: AdminTab | null = null;
/**
 * The administration tab a mounted window is standing on, or null.
 *
 * Two paths lose the window to a re-render: the preferences write, which invalidates the cached default-duration
 * read, and any background read whose answer changes what the shell paints. Both have to answer the same question,
 * so it is asked here once - read the painted body's own `adminActiveTab`, and refuse a key the dialog does not
 * know, so a stale node cannot invent a tab.
 */
function openAdminTabOf(container: HTMLElement): AdminTab | null {
  const tab = container.querySelector<HTMLElement>("[data-administration-page] [data-admin-body]")
    ?.dataset?.adminActiveTab;
  return tab && ADMIN_TAB_KEYS.has(tab) ? (tab as AdminTab) : null;
}

/**
 * Carry the open Administration window's tab across a re-render.
 *
 * Asked at the one place every re-render passes through, next to the draft capture that exists for the same
 * reason. Two shapes have to be survived: the body is painted, so it answers for itself, and the window was just
 * remounted and is still reading, so nothing is painted and the remembered tab stands in. Closing the window ends
 * the claim - ch. 12 printed p. 9 opens the dialog on its own terms, not on wherever the last session left it.
 */
function preserveAdminTabAcrossRender(container: HTMLElement): void {
  if (!getOpenWindows().includes("administration")) {
    rememberedAdminTab = null;
    return;
  }
  const painted = openAdminTabOf(container);
  if (painted) rememberedAdminTab = painted;
  if (pendingAdminTab === null) pendingAdminTab = rememberedAdminTab;
}
/**
 * Activity clipboard. It holds ids only, never project rows: Paste re-reads and
 * copies the authoritative records on the server under PROJECT_WRITE. It lives
 * in memory so a reload cannot paste stale data from browser storage.
 */
type ActivityClipboard = { mode: "copy" | "cut"; projectId: string; activityIds: readonly string[] };
let activityClipboard: ActivityClipboard | null = null;
/**
 * One reading of "the clipboard has rows for this project". The shell's
 * `caps.hasClipboard` and the activity right-click's Paste row both call this, so the
 * Edit menu, the toolbar, Ctrl+V and the context menu cannot disagree about whether
 * Paste is serviceable.
 */
const hasActivityClipboard = (projectId: string): boolean => Boolean(
  activityClipboard
  && activityClipboard.projectId === projectId
  && activityClipboard.activityIds.length > 0,
);
/**
 * The key of a paste/delete whose server outcome may still be unknown. A retry
 * of the same clipboard operation reuses it so a lost response cannot create a
 * second set of activities.
 */
const activityOperationJournal = new ActivityOperationJournal();
/** Progress edits re-render the workspace; keep the edited activity selected. */
let progressSelection: string | null = null;

/**
 * Visual preferences are browser-local and deliberately outside project state:
 * they never travel to the server and never alter schedule numbers.
 */
type VisualPreferences = {
  density: ChromeLayoutState["density"];
  presentation: WorkspacePresentation;
  /** Wall-clock time of the last local edit; layout metadata carries the same stamp. */
  updatedAt: number;
};

const VISUAL_PREFERENCES_KEY = "cubi:workspace-visual-preferences";
const DEFAULT_VISUAL_PREFERENCES: VisualPreferences = { density: "compact", presentation: DEFAULT_PRESENTATION, updatedAt: 0 };

function readVisualPreferences(): VisualPreferences {
  try {
    const raw = window.localStorage.getItem(VISUAL_PREFERENCES_KEY);
    if (!raw) return DEFAULT_VISUAL_PREFERENCES;
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    // Migrate the earlier flat preference shape (rowHeight/fontSize) into the
    // presentation model without discarding the stored values.
    const legacy = parsed.presentation && typeof parsed.presentation === "object"
      ? parsed
      : {
        presentation: {
          ...DEFAULT_PRESENTATION,
          table: {
            ...DEFAULT_PRESENTATION.table,
            rowHeight: parsed.rowHeight,
            fontSize: parsed.fontSize,
          },
        },
      };
    const updatedAt = typeof parsed.updatedAt === "number" && Number.isFinite(parsed.updatedAt) ? parsed.updatedAt : 0;
    return {
      density: parsed.density === "comfortable" ? "comfortable" : "compact",
      presentation: normalizePresentation((legacy as Record<string, unknown>).presentation),
      updatedAt,
    };
  } catch {
    return DEFAULT_VISUAL_PREFERENCES;
  }
}

let visualPreferences = readVisualPreferences();

function rememberVisualPreferences(next: Omit<VisualPreferences, "updatedAt"> & { updatedAt?: number }): void {
  visualPreferences = {
    density: next.density,
    presentation: next.presentation,
    updatedAt: next.updatedAt ?? Date.now(),
  };
  try {
    window.localStorage.setItem(VISUAL_PREFERENCES_KEY, JSON.stringify(visualPreferences));
  } catch {
    // Preferences are optional; the current session keeps the value in memory.
  }
}

/**
 * The saved project layout is authoritative for presentation when it carries
 * presentation metadata. Adopting it once per layout revision keeps a reload
 * and another machine consistent without overwriting a newer local edit.
 */
let hydratedPresentationKey: string | null = null;
function hydratePresentationFromLayout(state: WorkspaceState): void {
  const layout = state.p6Layout;
  const raw = layout?.metadata?.presentation;
  if (!layout || !raw) return;
  const key = `${state.context.tenant_id}:${state.context.project_id}:${layout.revision}`;
  if (key === hydratedPresentationKey) return;
  const savedAt = typeof layout.metadata?.presentationUpdatedAt === "number"
    ? layout.metadata.presentationUpdatedAt
    : 0;
  // An older saved layout must not roll back a newer browser-local edit. A
  // layout saved before presentation stamps existed is only adopted when this
  // browser has no presentation edit of its own.
  if (savedAt < visualPreferences.updatedAt || (savedAt === 0 && visualPreferences.updatedAt > 0)) {
    hydratedPresentationKey = key;
    return;
  }
  hydratedPresentationKey = key;
  rememberVisualPreferences({
    density: visualPreferences.density,
    presentation: normalizePresentation(raw),
    updatedAt: savedAt || visualPreferences.updatedAt,
  });
}

function presentationMetadata(layout: LayoutDefinition): LayoutDefinition {
  return {
    ...layout,
    metadata: {
      ...(layout.metadata ?? {}),
      presentation: visualPreferences.presentation,
      presentationUpdatedAt: visualPreferences.updatedAt,
    },
  };
}

/**
 * Group mode and sort plan are part of the saved Activities layout. The saved
 * metadata wins once per layout revision, so a reload or a layout switch
 * returns the table the user saved. A newer in-session edit is never rewritten
 * because the revision key does not change while the user is editing.
 *
 * A revision that predates group/sort persistence carries no plan. Undo,
 * redo, restore and Open Layout must still return that revision's table, so
 * an absent plan resolves to the canonical default instead of leaving the
 * previous revision's bands on screen under the older revision number.
 */
const DEFAULT_GROUP_SORT_LEVELS: readonly WorkspaceActivityGroupLevel[] = Object.freeze([
  Object.freeze({ fieldId: "wbs" as const, direction: "asc" as const }),
]);
const DEFAULT_GROUP_SORT_SORT_LEVELS: readonly WorkspaceActivitySortLevel[] = Object.freeze([
  Object.freeze({ columnId: "wbs", direction: "asc" as const }),
]);
let hydratedGroupSortKey: string | null = null;
function hydrateGroupSortFromLayout(state: WorkspaceState): WorkspaceState {
  const layout = state.p6Layout;
  if (!layout) return state;
  const key = `${state.context.tenant_id}:${state.context.project_id}:${layout.scope}:${layout.revision}`;
  if (key === hydratedGroupSortKey) return state;
  hydratedGroupSortKey = key;
  const saved = readGroupSortMetadata(layout.metadata);
  let next = state;
  next = setActivityGroupLevels(next, saved ? saved.groupLevels : DEFAULT_GROUP_SORT_LEVELS);
  next = setActivitySortLevels(next, saved ? saved.sortLevels : DEFAULT_GROUP_SORT_SORT_LEVELS);
  return next;
}

/**
 * A data refresh is not a view change.
 *
 * `WorkspaceReadClient` returns a state built from the server payload, so its group plan, sort plan and
 * filter are whatever the freshly loaded layout carries rather than what the operator has on screen.
 * Carrying the live criteria over the re-read is what makes Help's Disable Auto-Reorganization meaningful:
 * the switch holds the order against "the group and sort criteria specified for the window" (engineering
 * pages.txt:24287-24291), and the window must still be showing those criteria after an activity write
 * re-reads the project. The layout's own plan still wins once per layout revision through
 * `hydrateGroupSortFromLayout`, so Save Layout, Open Layout, Undo and Redo keep restoring the saved table.
 */
function carryActivityViewCriteria(next: WorkspaceState, current: WorkspaceState): WorkspaceState {
  return {
    ...next,
    activityFilter: current.activityFilter,
    activityGroupBy: current.activityGroupBy,
    activityGroupLevels: current.activityGroupLevels,
    activitySort: current.activitySort,
    activitySortLevels: current.activitySortLevels,
  };
}

/**
 * A data refresh is not a deselection.
 *
 * TB-FUNC-02c found this while trying to witness Edit > Dissolve on a qualifying row. Every activity
 * write - editing or deleting a relationship, Paste, a WBS mutation, a Global Change apply, and the
 * dissolve itself - reloads the project through `refreshWorkspaceAfterWbsMutation`, and that reload
 * carried the window, the group/sort/filter and the selected WBS node while quietly dropping the
 * selected activity. The row un-selected itself a beat after the write landed, and with the selection
 * went every command whose precondition is that selection: Dissolve, Link, Unlink, Edit Activity,
 * Predecessors, Successors, Trace Logic and Assign Resources all answered "select an activity in the
 * grid first" about a row nobody had released. The rail was stating its session correctly
 * (`workspace-toolbar-view.ts::refreshToolbarRailCommands` repaints it from the same projection a full
 * render builds); the state underneath it had gone out from under the operator.
 *
 * The rule is the one the WBS selection already gets in that same refresh: keep the selection while its
 * rows are still in the re-read, and drop only the ids that are not - a dissolved or deleted activity,
 * or one the re-read no longer returns - rather than pointing the commands at a row the grid cannot
 * paint. A selection that has lost every row is left as the empty selection the re-read built, so no
 * command is offered against a missing id.
 */
function carryActivitySelection(next: WorkspaceState, current: WorkspaceState): WorkspaceState {
  const reloaded = new Set(next.activities.map((activity) => activity.id));
  const present = selectedActivityIdList(current).filter((id) => reloaded.has(id));
  if (!present.length) return next;
  // The primary row has to survive as the primary, because every single-row command reads
  // `selectedActivityId` while the grid paints membership of `selectedActivityIds`; keeping the two
  // disagreeing is how a selected row ends up refusing its own commands.
  const primary = current.selectedActivityId && present.includes(current.selectedActivityId)
    ? current.selectedActivityId
    : present[present.length - 1] ?? null;
  return {
    ...next,
    selectedActivityId: primary,
    selectedActivityIds: present,
    selectionAnchorId: current.selectionAnchorId && present.includes(current.selectionAnchorId)
      ? current.selectionAnchorId
      : primary,
  };
}

/**
 * Collapsed WBS branches travel with the saved layout as a view preference.
 * Adopting them once per layout revision restores the tree the author saved
 * without touching an activity, relationship or date. A layout that never
 * stored the key leaves the browser-local collapse state alone.
 */
let hydratedCollapseKey: string | null = null;
function hydrateCollapseFromLayout(state: WorkspaceState): void {
  const layout = state.p6Layout;
  if (!layout) return;
  const saved = readCollapsedWbsMetadata(layout.metadata);
  if (saved === null) return;
  const key = `${state.context.tenant_id}:${state.context.project_id}:${layout.scope}:${layout.revision}`;
  if (key === hydratedCollapseKey) return;
  hydratedCollapseKey = key;
  setCollapsedWbsIds(state.context.project_id, saved);
}

/**
 * Activities layout selection.
 *
 * The window shows one stored layout at a time. Choosing another one previews
 * it in place; nothing is written until Save, and Cancel puts the previous
 * stored definition back. The selection itself is a per-user preference keyed
 * by project, which is how a reload returns to the layout the user last used.
 */
let layoutPreviewBase: LayoutDefinition | null = null;
let layoutPreviewScope: StoredLayoutScope | null = null;
let layoutPreviewContextKey: string | null = null;

function layoutSelectionStorageKey(): string | null {
  return activeWorkspaceUserId ? `${LAYOUT_SELECTION_STORAGE_PREFIX}:${activeWorkspaceUserId}` : null;
}

function readStoredLayoutSelection(context: ProjectContext): LayoutSelection | null {
  const key = layoutSelectionStorageKey();
  if (!key) return null;
  try {
    return readLayoutSelection(parseLayoutSelections(window.localStorage.getItem(key)), context.tenant_id, context.project_id);
  } catch {
    return null;
  }
}

function rememberStoredLayoutSelection(context: ProjectContext, layout: LayoutDefinition): void {
  const key = layoutSelectionStorageKey();
  if (!key) return;
  try {
    const store = parseLayoutSelections(window.localStorage.getItem(key));
    window.localStorage.setItem(
      key,
      writeLayoutSelection(store, context.tenant_id, context.project_id, {
        scope: layout.scope === "user" ? "user" : "project",
        viewId: layout.view_id,
        revision: layout.revision,
      }),
    );
  } catch {
    // A browser that refuses storage simply keeps the layout for this render.
  }
}

/**
 * WS-011 — the tab-group arrangement for the project on screen. Tiling is a browser-local presentation
 * preference, so it is cached per project the same way the open-window set is (workspace-windows.ts) and
 * never travels to the server. The cache is re-synced against the windows the host actually has open on
 * every read, which is what keeps a tab opened or closed since the last write out of the arrangement
 * without a second bookkeeping path.
 */
let tabGroupCache: { projectId: string; arrangement: TabGroupArrangement } | null = null;

function getTabGroupArrangement(
  projectId: string,
  openWindows: readonly WorkspaceMenuKey[],
  active: WorkspaceMenuKey | null,
): TabGroupArrangement {
  if (!tabGroupCache || tabGroupCache.projectId !== projectId) {
    tabGroupCache = { projectId, arrangement: readTabGroupArrangement(projectId, openWindows, active) };
  } else {
    tabGroupCache.arrangement = syncTabGroupArrangement(tabGroupCache.arrangement, openWindows, active);
  }
  return tabGroupCache.arrangement;
}

/** Writes the arrangement back to the cache and to storage; untiled writes remove the stored row. */
function rememberTabGroupArrangementFor(
  projectId: string,
  arrangement: TabGroupArrangement,
  openWindows: readonly WorkspaceMenuKey[],
  active: WorkspaceMenuKey | null,
): void {
  tabGroupCache = { projectId, arrangement };
  rememberTabGroupArrangement(projectId, arrangement, openWindows, active);
}

function getOpenWindows(): WorkspaceMenuKey[] {
  if (!openWindowKeys) openWindowKeys = readWorkspaceWindows();
  return openWindowKeys;
}

function rememberOpenWindows(next: readonly WorkspaceMenuKey[]): void {
  openWindowKeys = [...next];
  rememberWorkspaceWindows(openWindowKeys);
  if (activeWorkspaceProjectId) {
    rememberProjectWorkspaceWindows(activeWorkspaceProjectId, openWindowKeys);
  }
}

/**
 * Each project tab owns its desktop windows. Saving the outgoing set before
 * loading the incoming one keeps project A's layout intact when the user
 * switches to B and back, instead of one shared tab set for every project.
 */
function switchProjectWindows(projectId: string): void {
  if (!projectId) return;
  if (!activeWorkspaceProjectId) {
    activeWorkspaceProjectId = projectId;
    openWindowKeys = readProjectWorkspaceWindows(projectId);
    return;
  }
  if (activeWorkspaceProjectId === projectId) return;
  rememberProjectWorkspaceWindows(activeWorkspaceProjectId, getOpenWindows());
  // WS-011 — each write already landed in storage, so the outgoing project needs no save here; dropping
  // the cache is what stops project B reading A's arrangement.
  tabGroupCache = null;
  activeWorkspaceProjectId = projectId;
  // Find's remembered criteria belong to the project they were typed in: the next project starts
  // with no Find to repeat, exactly as it starts with its own window set.
  clearWorkspaceFindSession();
  // A project that has never been open starts from the default window set,
  // not from whatever the previous project happened to leave open.
  openWindowKeys = readProjectWorkspaceWindows(projectId, undefined, DEFAULT_OPEN_WINDOWS);
}

/**
 * A selection re-renders the grid, so restore focus to the primary activity
 * row on the next frame. Without this the first arrow-key move would leave
 * focus on <body> and the next key would fall back to the shell bindings.
 */
function focusActivityRow(container: HTMLElement, activityId: string): void {
  if (typeof requestAnimationFrame !== "function") return;
  requestAnimationFrame(() => {
    const rows = container.querySelectorAll<HTMLElement>("#cp-activity-grid tbody tr[data-activity-id]");
    for (const row of rows) {
      if (row.dataset.activityId === activityId) {
        row.focus({ preventScroll: false });
        return;
      }
    }
  });
}

/**
 * Panels mount asynchronously (schedule options, formula editor, the Progress register
 * once its reads return), so a command that targets a control inside them can run before it
 * exists; the budget has to outlast a server round trip, not a frame, or the park is lost.
 */
function focusWhenReady(selector: string, attempts = 120): void {
  window.setTimeout(() => {
    const element = document.querySelector<HTMLElement>(selector);
    if (!element) {
      if (attempts > 1) focusWhenReady(selector, attempts - 1);
      return;
    }
    element.scrollIntoView({ block: "center", inline: "nearest" });
    element.focus({ preventScroll: true });
  }, 25);
}

function openWorkspaceDrawer(container: HTMLElement, selector: string): void {
  container.querySelectorAll<HTMLElement>("[data-tools-drawer],[data-wbs-drawer],[data-nav-flyout]").forEach((drawer) => {
    drawer.hidden = drawer.matches(selector) ? false : true;
  });
}

function applyDocumentLocale(locale: WorkspaceLocale, title?: string): void {
  document.documentElement.lang = locale;
  document.documentElement.dir = getWorkspaceLocaleDirection(locale);
  document.title = title ?? getBootstrapLabels(locale).workspaceTitle;
}

/**
 * A project choice becomes part of the address only after the server has
 * confirmed it. The address then reopens the same workspace without asking the
 * visitor to choose again, while a stale link still falls back to the project
 * selection instead of opening data the user cannot access.
 */
function rememberOpenedProject(userId: string, projectId: string): void {
  rememberWorkspaceProject(userId, projectId);
  // File > Recent Projects (Help v26 Alt+F, J) lists the last four projects the
  // user opened. This is the one place the server has confirmed an open, so the
  // register is written here rather than from a menu click that may still fail.
  rememberRecentProject(userId, projectId);
  try {
    const href = liveWorkspaceProjectHref(window.location.href, projectId);
    const next = new URL(href);
    if (next.href !== window.location.href) {
      window.history.replaceState(null, "", next.href);
    }
  } catch {
    // History may be unavailable in a sandboxed frame; storage still keeps the choice.
  }
}

/**
 * The window this session opened with while nothing was remembered, or null once that
 * chance is spent.
 *
 * ch. 12 printed p. 9 gives each industry a "Default startup window in P6 Professional",
 * but the industry arrives on an asynchronous read that lands after this choice is made, so
 * the shell remembers what it fell back to and lets the read replace it - once, and only
 * while the reader is still on that window (D-615).
 */
let industryStartupSessionMenu: WorkspaceMenuKey | null = null;

function applyRememberedMenu(workspace: WorkspaceState): WorkspaceState {
  // Three sources, in this order. A module address such as /app/wbs/ wins over everything, so a
  // bookmarked or refreshed module link opens that module. Next comes the account's own Startup
  // Window: Help's Application tab makes it "the window displayed each time you open the module"
  // (engineering pages.txt:28667-28669), which is a stated choice about every boot and therefore
  // outranks what this browser happened to use last. The remembered menu is the fallback it has
  // always been, and the industry default - applied once below - is the fallback after that.
  const menu = resolveStartupMenu({
    preferences: currentUserPreferences(),
    pathMenu: moduleMenuFromPath(window.location.pathname),
    rememberedMenu: readWorkspaceMenuPreference(),
  });
  if (menu) {
    // The reader already owns a window choice, so the industry names nothing for this session.
    industryStartupSessionMenu = null;
    return { ...workspace, activeMenu: menu };
  }
  industryStartupSessionMenu = workspace.activeMenu;
  return workspace;
}

function createLanguageSwitch(
  locale: WorkspaceLocale,
  onSelect: (locale: WorkspaceLocale) => void,
): HTMLSelectElement {
  const t = getBootstrapLabels(locale);
  const select = document.createElement("select");
  select.className = "cp-bootstrap-language";
  select.dataset.bootstrapLanguage = locale;
  select.setAttribute("aria-label", t.languageLabel);
  select.title = t.languageLabel;
  for (const available of getAvailableWorkspaceLocales()) {
    const option = document.createElement("option");
    option.value = available;
    option.lang = available;
    option.dir = getWorkspaceLocaleDirection(available);
    option.textContent = getWorkspaceLocaleDisplayName(available);
    if (available === locale) option.selected = true;
    select.append(option);
  }
  select.addEventListener("change", () => onSelect(select.value as WorkspaceLocale));
  return select;
}

function layoutHistoryKey(context: ProjectContext, layout: LayoutDefinition): string {
  return [
    context.tenant_id,
    context.project_id,
    String(context.revision),
    layout.scope,
    layout.view_id,
  ].join("::");
}

function getLayoutHistory(context: ProjectContext, layout: LayoutDefinition): LayoutHistoryState {
  const key = layoutHistoryKey(context, layout);
  const existing = layoutHistoryStore.get(key);
  if (existing) return existing;
  const created: LayoutHistoryState = {
    undo: [],
    redo: [],
    noticeKey: null,
    revisions: null,
    revisionRequest: null,
    revisionEpoch: 0,
    revisionLoadFailed: false,
  };
  layoutHistoryStore.set(key, created);
  return created;
}

let formBuilderHandle: FormBuilderHandle | null = null;

/**
 * The Form Builder is mounted inside the existing application shell as a
 * modal surface, so the P6 workspace underneath keeps its state. Every
 * template, version, submission and approval it shows comes from the server.
 */
function openFormsSurface(container: HTMLElement, state: WorkspaceState): void {
  if (formBuilderHandle?.isOpen()) {
    formBuilderHandle.close();
    return;
  }
  const host = container.querySelector<HTMLElement>(".cp-app-shell") ?? container;
  formBuilderHandle = openFormBuilder({
    host,
    context: state.context,
    locale: state.locale,
    calendarMode: state.calendarMode,
    onClose: () => {
      formBuilderHandle = null;
    },
  });
}

function openProjectSettings(
  container: HTMLElement,
  state: WorkspaceState,
  persistence: ReturnType<typeof createP6LayoutPersistence> | undefined,
): void {
  const bootstrap = currentBootstrap;
  if (!bootstrap) return;
  const labels = getBootstrapLabels(state.locale);
  container.querySelector<HTMLElement>("[data-project-settings-panel]")?.remove();

  const panel = document.createElement("section");
  panel.className = "cp-project-settings-panel";
  panel.dataset.projectSettingsPanel = "true";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-modal", "true");
  panel.setAttribute("aria-label", labels.settingsTitle);

  const heading = document.createElement("h2");
  heading.textContent = labels.settingsTitle;
  const close = document.createElement("button");
  close.type = "button";
  close.className = "cp-project-settings-close";
  close.dataset.projectSettingsClose = "true";
  close.textContent = labels.settingsClose;
  close.addEventListener("click", () => {
    panel.remove();
    // The panel is an unsaved overlay on the active window; dismissing it
    // clears the dirty marker it contributed to.
    syncWindowDirtyIndicator(container);
  });

  const revision = document.createElement("p");
  revision.className = "cp-project-settings-revision";
  revision.dataset.projectSettingsRevision = "true";

  const status = document.createElement("p");
  status.className = "cp-project-settings-status";
  status.dataset.projectSettingsStatus = "true";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");

  const setStatus = (text: string, kind: "info" | "success" | "error" | "conflict"): void => {
    status.textContent = text;
    status.dataset.state = kind;
  };

  const form = document.createElement("form");
  form.dataset.projectSettingsForm = "true";
  form.noValidate = true;

  const labelled = (
    text: string,
    control: HTMLElement,
    hint?: string,
  ): HTMLElement => {
    const label = document.createElement("label");
    label.textContent = text;
    label.append(control);
    const wrapper = document.createElement("div");
    wrapper.className = "cp-project-settings-field";
    wrapper.append(label);
    if (hint) {
      const small = document.createElement("small");
      small.className = "cp-form-hint";
      small.textContent = hint;
      wrapper.append(small);
    }
    return wrapper;
  };

  const nameInput = document.createElement("input");
  nameInput.name = "name";
  nameInput.required = true;
  nameInput.minLength = 2;
  nameInput.maxLength = 120;
  nameInput.autocomplete = "organization";

  const descriptionInput = document.createElement("textarea");
  descriptionInput.name = "description";
  descriptionInput.rows = 3;
  descriptionInput.maxLength = 2000;
  descriptionInput.placeholder = labels.projectDescriptionPlaceholder;

  const startDateInput = document.createElement("input");
  startDateInput.name = "start_date";
  startDateInput.type = "date";

  const dateSystemSelect = document.createElement("select");
  dateSystemSelect.name = "date_system";
  for (const [value, text] of [
    ["gregorian", labels.dateSystemGregorian],
    ["jalali", labels.dateSystemJalali],
  ] as const) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = text;
    dateSystemSelect.append(option);
  }

  const businessDomainSelect = document.createElement("select");
  businessDomainSelect.name = "business_domain";
  businessDomainSelect.dataset.projectBusinessDomain = "true";
  for (const [value, text] of [
    ["", labels.businessDomainNotClassified],
    ["construction", labels.businessDomainConstruction],
    ["oil_gas", labels.businessDomainOilGas],
    ["infrastructure", labels.businessDomainInfrastructure],
    ["industrial", labels.businessDomainIndustrial],
    ["energy", labels.businessDomainEnergy],
    ["other", labels.businessDomainOther],
  ] as const) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = text;
    businessDomainSelect.append(option);
  }

  const calendarInput = document.createElement("input");
  calendarInput.name = "primary_calendar_id";
  calendarInput.maxLength = 200;
  calendarInput.autocomplete = "off";

  const obsManagerInput = document.createElement("input");
  obsManagerInput.name = "obs_responsible_manager";
  obsManagerInput.maxLength = 160;
  obsManagerInput.autocomplete = "off";
  obsManagerInput.dataset.projectObsResponsibleManager = "true";

  // The Responsibility Structure is one enterprise hierarchy: the select is
  // filled from the tenant-wide nodes and stores only the node reference.
  const obsNodeSelect = document.createElement("select");
  obsNodeSelect.name = "obs_id";
  obsNodeSelect.dataset.projectObsNode = "true";
  const renderObsNodeOptions = (
    selectedValue: string,
    nodes: readonly OBSNode[],
  ): void => {
    obsNodeSelect.replaceChildren();
    const none = document.createElement("option");
    none.value = "";
    none.textContent = labels.projectObsNodeNone;
    obsNodeSelect.append(none);
    for (const node of nodes) {
      const option = document.createElement("option");
      option.value = node.obs_id;
      option.textContent = node.code
        ? `${node.code} — ${node.name}`
        : node.name || node.obs_id;
      obsNodeSelect.append(option);
    }
    // A stored reference that is no longer listed stays visible instead of
    // being silently replaced by the empty value.
    if (selectedValue && !nodes.some((node) => node.obs_id === selectedValue)) {
      const stored = document.createElement("option");
      stored.value = selectedValue;
      stored.textContent = selectedValue;
      obsNodeSelect.append(stored);
    }
    obsNodeSelect.value = selectedValue;
  };

  const websiteInput = document.createElement("input");
  websiteInput.name = "website_url";
  websiteInput.type = "url";
  websiteInput.maxLength = 2048;
  websiteInput.inputMode = "url";
  websiteInput.autocomplete = "on";
  websiteInput.placeholder = "https://";
  websiteInput.dataset.projectWebsite = "true";
  // Help v26 ch. 12 printed p. 4 lists "projects websites" among the three record surfaces a website
  // is reached from (corpus 24735-24737), and puts Launch and Copy on the right-click of a text field
  // in edit mode (24738-24739). The marker is what bindWebsiteGestures resolves; the verdict on
  // whether this address is launchable stays on the server, in the Exception Site List rule.
  websiteInput.dataset.websiteField = "true";

  const projectStatusSelect = document.createElement("select");
  projectStatusSelect.name = "project_status";
  projectStatusSelect.dataset.projectStatusSelect = "true";
  for (const [value, text] of [
    ["active", labels.settingsStatusActive],
    ["inactive", labels.settingsStatusInactive],
    ["planned", labels.settingsStatusPlanned],
    ["what_if", labels.settingsStatusWhatIf],
  ] as const) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = text;
    projectStatusSelect.append(option);
  }
  const statusSave = document.createElement("button");
  statusSave.type = "button";
  statusSave.dataset.projectStatusSave = "true";
  statusSave.textContent = labels.settingsStatusSave;

  const checkoutSection = document.createElement("section");
  checkoutSection.className = "cp-project-settings-section";
  checkoutSection.dataset.projectCheckout = "true";
  const checkoutHeading = document.createElement("h3");
  checkoutHeading.textContent = labels.projectCheckout;
  const checkoutState = document.createElement("p");
  checkoutState.dataset.projectCheckoutState = "true";
  const checkoutDetail = document.createElement("p");
  checkoutDetail.className = "cp-form-hint";
  checkoutDetail.dataset.projectCheckoutOwner = "true";
  const checkoutButton = document.createElement("button");
  checkoutButton.type = "button";
  checkoutButton.dataset.projectCheckoutToggle = "true";
  checkoutSection.append(checkoutHeading, checkoutState, checkoutDetail, checkoutButton);

  const levelingSection = document.createElement("section");
  levelingSection.className = "cp-project-settings-section";
  levelingSection.dataset.projectLevelingPriority = "true";
  const levelingHeading = document.createElement("h3");
  levelingHeading.textContent = labels.projectLevelingPriority;
  const levelingHint = document.createElement("p");
  levelingHint.className = "cp-form-hint";
  levelingHint.textContent = labels.projectLevelingPriorityHint;
  const levelingRow = document.createElement("div");
  levelingRow.className = "cp-project-settings-inline";
  const levelingInput = document.createElement("input");
  levelingInput.type = "number";
  levelingInput.min = "1";
  levelingInput.max = "100";
  levelingInput.step = "1";
  levelingInput.name = "project_leveling_priority";
  levelingInput.dataset.projectLevelingInput = "true";
  const levelingSave = document.createElement("button");
  levelingSave.type = "button";
  levelingSave.dataset.projectLevelingSave = "true";
  levelingSave.textContent = labels.projectLevelingPrioritySave;
  const levelingStatus = document.createElement("span");
  levelingStatus.setAttribute("role", "status");
  levelingStatus.setAttribute("aria-live", "polite");
  levelingStatus.dataset.projectLevelingStatus = "true";
  levelingRow.append(levelingInput, levelingSave, levelingStatus);
  levelingSection.append(levelingHeading, levelingHint, levelingRow);

  const activityTypeLabel = (value: string): string => {
    if (value === "Resource Dependent") return labels.activityTypeResourceDependent;
    if (value === "Level of Effort") return labels.activityTypeLevelOfEffort;
    if (value === "Start Milestone") return labels.activityTypeStartMilestone;
    if (value === "Finish Milestone") return labels.activityTypeFinishMilestone;
    if (value === "WBS Summary") return labels.activityTypeWbsSummary;
    return labels.activityTypeTaskDependent;
  };
  const percentTypeLabel = (value: string): string => {
    if (value === "UNITS") return labels.percentTypeUnits;
    if (value === "PHYSICAL") return labels.percentTypePhysical;
    if (value === "SCOPE") return labels.percentTypeScope;
    return labels.percentTypeDuration;
  };
  const durationTypeLabel = (value: string): string => {
    if (value === "Fixed Units/Time") return labels.durationTypeFixedUnitsTime;
    if (value === "Fixed Duration & Units/Time") return labels.durationTypeFixedDurationUnitsTime;
    if (value === "Fixed Units") return labels.durationTypeFixedUnits;
    return labels.durationTypeFixedDurationUnits;
  };

  const defaultsSection = document.createElement("section");
  defaultsSection.className = "cp-project-settings-section";
  defaultsSection.dataset.projectDefaults = "true";
  const defaultsHeading = document.createElement("h3");
  defaultsHeading.textContent = labels.projectDefaults;
  const defaultsHint = document.createElement("p");
  defaultsHint.className = "cp-form-hint";
  defaultsHint.textContent = labels.projectDefaultsHint;

  const defaultActivityTypeSelect = document.createElement("select");
  defaultActivityTypeSelect.name = "default_activity_type";
  defaultActivityTypeSelect.dataset.projectDefaultActivityType = "true";
  for (const value of [
    "Task Dependent",
    "Resource Dependent",
    "Level of Effort",
    "Start Milestone",
    "Finish Milestone",
    "WBS Summary",
  ]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = activityTypeLabel(value);
    defaultActivityTypeSelect.append(option);
  }

  const defaultPercentCompleteSelect = document.createElement("select");
  defaultPercentCompleteSelect.name = "default_percent_complete_type";
  defaultPercentCompleteSelect.dataset.projectDefaultPercentComplete = "true";
  for (const value of ["DURATION", "UNITS", "PHYSICAL", "SCOPE"]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = percentTypeLabel(value);
    defaultPercentCompleteSelect.append(option);
  }

  const defaultDurationTypeSelect = document.createElement("select");
  defaultDurationTypeSelect.name = "default_duration_type";
  defaultDurationTypeSelect.dataset.projectDefaultDurationType = "true";
  for (const value of [
    "Fixed Units/Time",
    "Fixed Duration & Units/Time",
    "Fixed Units",
    "Fixed Duration & Units",
  ]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = durationTypeLabel(value);
    defaultDurationTypeSelect.append(option);
  }

  const defaultCostAccountSelect = document.createElement("select");
  defaultCostAccountSelect.name = "default_cost_account_id";
  defaultCostAccountSelect.dataset.projectDefaultCostAccount = "true";
  const renderCostAccountOptions = (selectedValue: string): void => {
    defaultCostAccountSelect.replaceChildren();
    const none = document.createElement("option");
    none.value = "";
    none.textContent = labels.projectDefaultCostAccountNone;
    defaultCostAccountSelect.append(none);
    const accounts = activeCostAccountsProjectId === state.context.project_id
      ? activeCostAccounts
      : [];
    for (const account of accounts) {
      const option = document.createElement("option");
      option.value = account.account_id;
      option.textContent = account.name
        ? `${account.account_id} — ${account.name}`
        : account.account_id;
      defaultCostAccountSelect.append(option);
    }
    // A stored reference that is no longer listed is kept visible rather than
    // silently replaced by the empty value when the editor opens.
    if (selectedValue && !accounts.some((account) => account.account_id === selectedValue)) {
      const stored = document.createElement("option");
      stored.value = selectedValue;
      stored.textContent = selectedValue;
      defaultCostAccountSelect.append(stored);
    }
    defaultCostAccountSelect.value = selectedValue;
  };

  const activityIdPrefixInput = document.createElement("input");
  activityIdPrefixInput.name = "activity_id_prefix";
  activityIdPrefixInput.maxLength = 20;
  activityIdPrefixInput.autocomplete = "off";
  activityIdPrefixInput.dataset.projectActivityIdPrefix = "true";

  const activityIdSuffixInput = document.createElement("input");
  activityIdSuffixInput.name = "activity_id_suffix";
  activityIdSuffixInput.maxLength = 20;
  activityIdSuffixInput.autocomplete = "off";
  activityIdSuffixInput.dataset.projectActivityIdSuffix = "true";

  const activityIdIncrementInput = document.createElement("input");
  activityIdIncrementInput.type = "number";
  activityIdIncrementInput.min = "1";
  activityIdIncrementInput.max = "10000";
  activityIdIncrementInput.step = "1";
  activityIdIncrementInput.name = "activity_id_increment";
  activityIdIncrementInput.dataset.projectActivityIdIncrement = "true";

  const incrementActivityIdInput = document.createElement("input");
  incrementActivityIdInput.type = "checkbox";
  incrementActivityIdInput.name = "increment_activity_id";
  incrementActivityIdInput.dataset.projectIncrementActivityId = "true";

  const defaultsInline = document.createElement("div");
  defaultsInline.className = "cp-project-settings-inline";
  defaultsInline.append(
    labelled(labels.projectActivityIdPrefix, activityIdPrefixInput),
    labelled(labels.projectActivityIdSuffix, activityIdSuffixInput),
  );
  const incrementRow = document.createElement("div");
  incrementRow.className = "cp-project-settings-inline";
  incrementRow.append(
    labelled(labels.projectActivityIdIncrement, activityIdIncrementInput),
    labelled(labels.projectIncrementActivityId, incrementActivityIdInput),
  );
  const defaultsHistoryHeading = document.createElement("h3");
  defaultsHistoryHeading.textContent = labels.projectDefaultsHistory;
  const defaultsHistoryEmpty = document.createElement("p");
  defaultsHistoryEmpty.className = "cp-project-settings-history-empty";
  defaultsHistoryEmpty.dataset.projectDefaultsHistoryEmpty = "true";
  defaultsHistoryEmpty.textContent = labels.projectDefaultsHistoryEmpty;
  const defaultsHistoryList = document.createElement("ul");
  defaultsHistoryList.className = "cp-project-settings-history";
  defaultsHistoryList.dataset.projectDefaultsHistory = "true";
  defaultsSection.append(
    defaultsHeading,
    defaultsHint,
    labelled(labels.projectDefaultActivityType, defaultActivityTypeSelect),
    labelled(labels.projectDefaultPercentCompleteType, defaultPercentCompleteSelect),
    labelled(labels.projectDefaultDurationType, defaultDurationTypeSelect),
    labelled(labels.projectDefaultCostAccount, defaultCostAccountSelect),
    defaultsInline,
    incrementRow,
    defaultsHistoryHeading,
    defaultsHistoryEmpty,
    defaultsHistoryList,
  );

  const historyPanel = document.createElement("div");
  historyPanel.className = "cp-project-settings-history";
  historyPanel.dataset.projectStatusHistory = "true";
  const historyHeading = document.createElement("h3");
  historyHeading.textContent = labels.settingsStatusHistory;
  const historyEmpty = document.createElement("p");
  historyEmpty.className = "cp-project-settings-history-empty";
  historyEmpty.dataset.projectStatusHistoryEmpty = "true";
  historyEmpty.textContent = labels.settingsStatusHistoryEmpty;
  const historyList = document.createElement("ol");
  historyList.className = "cp-project-settings-history-list";
  historyList.dataset.projectStatusHistoryList = "true";
  historyPanel.append(historyHeading, historyEmpty, historyList);

  const save = document.createElement("button");
  save.type = "submit";
  save.dataset.projectSettingsSave = "true";
  save.textContent = labels.settingsSave;

  const retry = document.createElement("button");
  retry.type = "button";
  retry.dataset.projectSettingsRetry = "true";
  retry.textContent = labels.settingsRetry;
  retry.hidden = true;

  const reloadLatest = document.createElement("button");
  reloadLatest.type = "button";
  reloadLatest.dataset.projectSettingsReload = "true";
  reloadLatest.textContent = labels.settingsReloadLatest;
  reloadLatest.hidden = true;

  const statusField = labelled(
    labels.settingsProjectStatus,
    projectStatusSelect,
    labels.settingsProjectStatusHint,
  );
  statusField.append(statusSave);

  form.append(
    labelled(labels.projectName, nameInput),
    labelled(labels.projectDescription, descriptionInput, labels.projectDescriptionPlaceholder),
    labelled(labels.projectStartDate, startDateInput),
    labelled(labels.projectDateSystem, dateSystemSelect),
    labelled(labels.projectBusinessDomain, businessDomainSelect),
    labelled(
      labels.projectObsResponsibleManager,
      obsManagerInput,
      labels.projectObsResponsibleManagerHint,
    ),
    labelled(labels.projectObsNode, obsNodeSelect, labels.projectObsNodeHint),
    labelled(labels.projectWebsite, websiteInput, labels.projectWebsiteHint),
    labelled(labels.settingsPrimaryCalendar, calendarInput, labels.settingsPrimaryCalendarHint),
    statusField,
  );
  const actions = document.createElement("div");
  actions.className = "cp-project-settings-actions";
  actions.append(save, retry, reloadLatest, close);

  panel.append(
    heading,
    revision,
    status,
    form,
    checkoutSection,
    defaultsSection,
    levelingSection,
    historyPanel,
    actions,
  );
  const shell = container.querySelector<HTMLElement>(".cp-app-shell");
  (shell ?? container).append(panel);
  // The panel is rendered outside the workspace pass, so the active tab's
  // dirty marker has to be refreshed here rather than by a re-render.
  syncWindowDirtyIndicator(container);

  let loadedRevision = state.context.revision;
  let loadedOBSNodes: OBSNode[] = [];
  let loadedStatus: ProjectStatus = "active";
  let loadedCheckoutState: "checked_in" | "checked_out" = "checked_in";
  let loadedCheckoutOwner = "";
  let loadedCheckoutAt: string | null = null;
  let loadedScheduleSettings: ProjectScheduleSettings | null = null;
  let saving = false;

  const applyLoaded = (project: ProjectSummary): void => {
    // Metadata edits use their own optimistic token; ``project.revision`` is
    // the workspace data revision that persisted rows are stamped with.
    loadedRevision = project.settings_revision ?? 0;
    activeProjectSummary = project;
    activeProjectSummaryProjectId = project.project_id;
    nameInput.value = project.name ?? "";
    descriptionInput.value = project.description ?? "";
    startDateInput.value = project.start_date ?? "";
    dateSystemSelect.value = project.date_system === "jalali" ? "jalali" : "gregorian";
    businessDomainSelect.value = project.business_domain ?? "";
    obsManagerInput.value = project.obs_responsible_manager ?? "";
    renderObsNodeOptions(project.obs_id ?? "", loadedOBSNodes);
    websiteInput.value = project.website_url ?? "";
    defaultActivityTypeSelect.value = project.default_activity_type ?? "Task Dependent";
    defaultPercentCompleteSelect.value = (project.default_percent_complete_type ?? "DURATION").toUpperCase();
    defaultDurationTypeSelect.value = project.default_duration_type ?? "Fixed Duration & Units";
    renderCostAccountOptions(project.default_cost_account_id ?? "");
    activityIdPrefixInput.value = project.activity_id_prefix ?? "";
    activityIdSuffixInput.value = project.activity_id_suffix ?? "";
    activityIdIncrementInput.value = String(project.activity_id_increment ?? 10);
    incrementActivityIdInput.checked = project.increment_activity_id === true;
    calendarInput.value = project.primary_calendar_id ?? "";
    loadedStatus = (project.status ?? "active") as ProjectStatus;
    projectStatusSelect.value = loadedStatus;
    loadedCheckoutState = project.checkout_state === "checked_out" ? "checked_out" : "checked_in";
    loadedCheckoutOwner = project.checked_out_by ?? "";
    loadedCheckoutAt = project.checked_out_at ?? null;
    revision.textContent = `${labels.settingsRevision} R${loadedRevision}`;
    renderCheckout();
  };

  const statusLabel = (value: string): string => {
    if (value === "inactive") return labels.settingsStatusInactive;
    if (value === "planned") return labels.settingsStatusPlanned;
    if (value === "what_if") return labels.settingsStatusWhatIf;
    return labels.settingsStatusActive;
  };

  const renderHistory = (events: readonly ProjectStatusEvent[]): void => {
    historyList.replaceChildren();
    historyEmpty.hidden = events.length > 0;
    for (const event of events) {
      const item = document.createElement("li");
      item.dataset.projectStatusHistoryRow = "true";
      item.textContent = `${statusLabel(event.from_status)} → ${statusLabel(event.to_status)} · ${event.actor_user_id} · R${event.settings_revision} · ${event.recorded_at.slice(0, 10)}`;
      historyList.append(item);
    }
  };

  const renderDefaultsHistory = (
    events: readonly ProjectDefaultsApplicationEvent[],
  ): void => {
    defaultsHistoryList.replaceChildren();
    defaultsHistoryEmpty.hidden = events.length > 0;
    for (const event of events) {
      const applied = [
        event.applied_activity_type,
        event.applied_percent_complete_type,
        event.applied_duration_type,
        event.applied_cost_account_id,
      ].filter((value) => value.length > 0);
      const item = document.createElement("li");
      item.dataset.projectDefaultsHistoryRow = "true";
      item.textContent = [
        event.activity_id,
        ...applied,
        event.actor_user_id,
        event.recorded_at.slice(0, 10),
      ].join(" · ");
      defaultsHistoryList.append(item);
    }
  };

  const loadDefaultsHistory = async (): Promise<void> => {
    const result = await bootstrap.loadProjectDefaultsHistory(
      state.context.project_id,
    );
    if (!result.ok) {
      defaultsHistoryEmpty.hidden = false;
      defaultsHistoryEmpty.textContent = `${labels.settingsFailed} (${result.error.code})`;
      return;
    }
    defaultsHistoryEmpty.textContent = labels.projectDefaultsHistoryEmpty;
    renderDefaultsHistory(result.data.events ?? []);
  };

  const loadHistory = async (): Promise<void> => {
    const result = await bootstrap.loadProjectStatusHistory(state.context.project_id);
    if (!result.ok) {
      historyEmpty.hidden = false;
      historyEmpty.textContent = `${labels.settingsFailed} (${result.error.code})`;
      return;
    }
    historyEmpty.textContent = labels.settingsStatusHistoryEmpty;
    renderHistory(result.data.events ?? []);
  };

  function renderCheckout(): void {
    const checkedOut = loadedCheckoutState === "checked_out";
    checkoutSection.dataset.checkoutState = loadedCheckoutState;
    checkoutState.textContent = checkedOut
      ? labels.projectCheckoutCheckedOut
      : labels.projectCheckoutCheckedIn;
    checkoutDetail.textContent = checkedOut && loadedCheckoutOwner
      ? labels.projectCheckoutOwner
          .replace("{user}", loadedCheckoutOwner)
          .replace("{time}", (loadedCheckoutAt ?? "").slice(0, 16).replace("T", " "))
      : "";
    checkoutButton.textContent = checkedOut
      ? labels.projectCheckoutCheckIn
      : labels.projectCheckoutCheckOut;
    checkoutButton.disabled = saving;
  }

  const toggleCheckout = async (): Promise<void> => {
    if (saving) return;
    checkoutButton.disabled = true;
    setStatus(labels.settingsSaving, "info");
    const result = await bootstrap.setProjectCheckout(
      state.context.project_id,
      loadedCheckoutState !== "checked_out",
      loadedRevision,
    );
    checkoutButton.disabled = false;
    if (result.ok) {
      applyLoaded(result.data.project);
      setStatus(
        `${loadedCheckoutState === "checked_out"
          ? labels.projectCheckoutCheckedOut
          : labels.projectCheckoutCheckedIn} R${loadedRevision}.`,
        "success",
      );
      return;
    }
    if (result.error.code === "PROJECT_REVISION_CONFLICT") {
      setStatus(labels.settingsConflict, "conflict");
      reloadLatest.hidden = false;
      return;
    }
    if (isForbidden(result.error.code)) {
      setStatus(labels.settingsForbidden, "error");
      return;
    }
    if (
      result.error.code === "PROJECT_CHECKOUT_CONFLICT" ||
      result.error.code === "PROJECT_CHECKED_OUT_BY_OTHER"
    ) {
      setStatus(labels.projectCheckoutConflict, "conflict");
      void load();
      return;
    }
    setStatus(`${labels.settingsFailed} (${result.error.code})`, "error");
  };
  checkoutButton.addEventListener("click", () => { void toggleCheckout(); });

  const renderLeveling = (): void => {
    const available = loadedScheduleSettings !== null;
    levelingInput.disabled = !available;
    levelingSave.disabled = !available;
  };

  const loadLeveling = async (): Promise<void> => {
    const result = await bootstrap.loadProjectScheduleSettings(state.context.project_id);
    if (!result.ok) {
      loadedScheduleSettings = null;
      renderLeveling();
      const forbidden = isForbidden(result.error.code);
      levelingStatus.textContent = forbidden
        ? labels.settingsForbidden
        : labels.projectLevelingPriorityUnavailable;
      levelingStatus.dataset.state = forbidden ? "error" : "info";
      return;
    }
    loadedScheduleSettings = result.data;
    levelingInput.value = String(result.data.project_leveling_priority ?? 10);
    levelingStatus.textContent = "";
    levelingStatus.dataset.state = "";
    renderLeveling();
  };

  const saveLeveling = async (): Promise<void> => {
    if (!loadedScheduleSettings) return;
    const raw = Number(levelingInput.value);
    if (!Number.isInteger(raw) || raw < 1 || raw > 100) {
      levelingStatus.textContent = labels.projectLevelingPriorityHint;
      levelingStatus.dataset.state = "error";
      levelingInput.focus();
      return;
    }
    const settings = loadedScheduleSettings;
    levelingSave.disabled = true;
    levelingStatus.textContent = labels.settingsSaving;
    levelingStatus.dataset.state = "info";
    // Only the priority is sent. The rest of the record is echoed because the
    // input type needs it, and the link option is deliberately left out: it is
    // Project Details > Calculations' own field (Help v26 Ch.16, engineering-v26
    // pages.txt:39727-39736), and the route keeps a stored value when the key is
    // absent, so this window cannot uncheck a project fact it never displays.
    const result = await bootstrap.saveProjectScheduleSettings(
      state.context.project_id,
      {
        contract_version: "p6-project-schedule-settings-api.v1",
        expected_record_revision: settings.record_revision,
        mode: settings.mode,
        project_calendar_id: settings.project_calendar.calendar_id,
        project_calendar_version: settings.project_calendar.calendar_version,
        project_calendar_system: settings.project_calendar.system,
        project_start: settings.project_start,
        project_finish: settings.project_finish,
        schedule_options: settings.schedule_options,
        project_leveling_priority: raw,
      },
    );
    levelingSave.disabled = false;
    if (result.ok) {
      loadedScheduleSettings = result.data;
      levelingInput.value = String(result.data.project_leveling_priority);
      levelingStatus.textContent = `${labels.projectLevelingPrioritySaved} R${result.data.record_revision}.`;
      levelingStatus.dataset.state = "success";
      return;
    }
    if (result.error.code === "REVISION_CONFLICT") {
      levelingStatus.textContent = labels.settingsConflict;
      levelingStatus.dataset.state = "conflict";
      await loadLeveling();
      return;
    }
    if (result.error.code === "PROJECT_CHECKED_OUT_BY_OTHER") {
      levelingStatus.textContent = labels.projectCheckoutConflict;
      levelingStatus.dataset.state = "conflict";
      await loadLeveling();
      return;
    }
    if (isForbidden(result.error.code)) {
      levelingStatus.textContent = labels.settingsForbidden;
      levelingStatus.dataset.state = "error";
      return;
    }
    levelingStatus.textContent = `${labels.settingsFailed} (${result.error.code})`;
    levelingStatus.dataset.state = "error";
  };
  levelingSave.addEventListener("click", () => { void saveLeveling(); });

  const load = async (): Promise<void> => {
    setStatus(labels.loading, "info");
    const result = await bootstrap.loadProjectSummary(state.context.project_id);
    if (!result.ok) {
      setStatus(`${labels.settingsFailed} (${result.error.code})`, "error");
      retry.hidden = false;
      return;
    }
    // Re-read the hierarchy whenever the editor opens: accounts can be created
    // in another window after the workspace booted, and a stale cached list
    // would hide a valid default from the select.
    const accounts = await bootstrap.loadProjectCostAccounts(state.context.project_id);
    if (accounts.ok) {
      activeCostAccounts = accounts.data.cost_accounts
        .map((entry) => entry.cost_account)
        .filter((entry) => entry && typeof entry.account_id === "string" && entry.account_id.trim());
      activeCostAccountsProjectId = state.context.project_id;
    }
    const obsNodes = await bootstrap.loadOBSNodes(state.context.project_id);
    if (obsNodes.ok) {
      loadedOBSNodes = obsNodes.data.obs_nodes.filter(
        (node) => node && typeof node.obs_id === "string" && node.obs_id.trim(),
      );
    }
    applyLoaded(result.data.project);
    setStatus("", "info");
    retry.hidden = true;
    void loadHistory();
    void loadDefaultsHistory();
    void loadLeveling();
  };

  const isForbidden = (code: string): boolean => {
    // Server authorization codes are upper-case (AUTHORIZATION_PERMISSION_DENIED);
    // matching them case-sensitively fell through to the generic save failure and
    // hid the actual permission message from the user.
    const normalized = code.toLowerCase();
    return normalized.includes("project.admin") ||
      normalized.includes("authorization") ||
      normalized.includes("permission_denied");
  };

  const submit = async (): Promise<void> => {
    if (saving) return;
    const name = nameInput.value.trim();
    if (name.length < 2 || name.length > 120) {
      setStatus(labels.validationNameLength, "error");
      nameInput.focus();
      return;
    }
    if (descriptionInput.value.length > 2000) {
      setStatus(labels.settingsFailed, "error");
      descriptionInput.focus();
      return;
    }
    const startDate = startDateInput.value.trim();
    if (startDate && !/^\d{4}-\d{2}-\d{2}$/.test(startDate)) {
      setStatus(labels.settingsFailed, "error");
      startDateInput.focus();
      return;
    }
    const activityIdPrefix = activityIdPrefixInput.value.trim();
    const activityIdSuffix = activityIdSuffixInput.value.trim();
    if (activityIdPrefix.length > 20 || /\s/.test(activityIdPrefix) ||
        activityIdSuffix.length > 20 || /\s/.test(activityIdSuffix)) {
      setStatus(labels.projectDefaultsHint, "error");
      (activityIdPrefix.length > 20 || /\s/.test(activityIdPrefix)
        ? activityIdPrefixInput
        : activityIdSuffixInput).focus();
      return;
    }
    const activityIdIncrement = Number(activityIdIncrementInput.value);
    if (!Number.isInteger(activityIdIncrement) || activityIdIncrement < 1 || activityIdIncrement > 10000) {
      setStatus(labels.projectActivityIdIncrementHint, "error");
      activityIdIncrementInput.focus();
      return;
    }
    const website = websiteInput.value.trim();
    if (website) {
      let validWebsite = false;
      try {
        const parsed = new URL(website);
        validWebsite = (parsed.protocol === "http:" || parsed.protocol === "https:") &&
          Boolean(parsed.hostname) && !parsed.username && !parsed.password;
      } catch {
        validWebsite = false;
      }
      if (!validWebsite) {
        setStatus(labels.projectWebsiteHint, "error");
        websiteInput.focus();
        return;
      }
    }
    saving = true;
    save.disabled = true;
    retry.hidden = true;
    reloadLatest.hidden = true;
    save.textContent = labels.settingsSaving;
    setStatus(labels.settingsSaving, "info");
    const result = await bootstrap.saveProjectMetadata(
      state.context.project_id,
      {
        name,
        description: descriptionInput.value.trim(),
        start_date: startDate || null,
        date_system: dateSystemSelect.value === "jalali" ? "jalali" : "gregorian",
        primary_calendar_id: calendarInput.value.trim() || null,
        business_domain: businessDomainSelect.value as
          | "construction"
          | "oil_gas"
          | "infrastructure"
          | "industrial"
          | "energy"
          | "other"
          | "",
        obs_responsible_manager: obsManagerInput.value.trim(),
        obs_id: obsNodeSelect.value,
        website_url: website,
        default_activity_type: defaultActivityTypeSelect.value,
        default_percent_complete_type: defaultPercentCompleteSelect.value,
        default_duration_type: defaultDurationTypeSelect.value,
        default_cost_account_id: defaultCostAccountSelect.value,
        activity_id_prefix: activityIdPrefix,
        activity_id_suffix: activityIdSuffix,
        activity_id_increment: activityIdIncrement,
        increment_activity_id: incrementActivityIdInput.checked,
      },
      loadedRevision,
    );
    saving = false;
    save.disabled = false;
    save.textContent = labels.settingsSave;
    if (result.ok) {
      applyLoaded(result.data.project);
      setStatus(
        `${labels.settingsSaved} R${result.data.project.settings_revision ?? 0}.`,
        "success",
      );
      const latest = currentWorkspaceState;
      if (latest) {
        const next = {
          ...latest,
          context: { ...latest.context, revision: result.data.project.revision },
        };
        renderApp(container, next, persistence);
      }
      return;
    }
    if (result.error.code === "PROJECT_REVISION_CONFLICT") {
      setStatus(labels.settingsConflict, "conflict");
      reloadLatest.hidden = false;
      return;
    }
    if (isForbidden(result.error.code)) {
      setStatus(labels.settingsForbidden, "error");
      return;
    }
    if (
      result.error.code === "PROJECT_CHECKED_OUT_BY_OTHER" ||
      result.error.code === "PROJECT_CHECKOUT_CONFLICT"
    ) {
      setStatus(labels.projectCheckoutConflict, "conflict");
      return;
    }
    if (
      result.error.code === "PROJECT_START_DATE_INVALID" ||
      result.error.code === "PROJECT_DESCRIPTION_TOO_LONG" ||
      result.error.code === "PROJECT_WEBSITE_URL_INVALID" ||
      result.error.code === "PROJECT_OBS_RESPONSIBLE_MANAGER_TOO_LONG"
    ) {
      setStatus(labels.settingsFailed, "error");
      return;
    }
    setStatus(`${labels.settingsFailed} (${result.error.code})`, "error");
    retry.hidden = false;
  };

  const saveStatus = async (): Promise<void> => {
    const next = projectStatusSelect.value as ProjectStatus;
    if (next === loadedStatus) {
      setStatus(labels.settingsStatusSaved, "success");
      return;
    }
    statusSave.disabled = true;
    setStatus(labels.settingsSaving, "info");
    const result = await bootstrap.saveProjectStatus(
      state.context.project_id,
      next,
      loadedRevision,
    );
    statusSave.disabled = false;
    if (result.ok) {
      applyLoaded(result.data.project);
      setStatus(labels.settingsStatusSaved, "success");
      void loadHistory();
      return;
    }
    projectStatusSelect.value = loadedStatus;
    if (result.error.code === "PROJECT_REVISION_CONFLICT") {
      setStatus(labels.settingsConflict, "conflict");
      reloadLatest.hidden = false;
      return;
    }
    if (isForbidden(result.error.code)) {
      setStatus(labels.settingsForbidden, "error");
      return;
    }
    setStatus(`${labels.settingsFailed} (${result.error.code})`, "error");
  };
  statusSave.addEventListener("click", () => { void saveStatus(); });

  retry.addEventListener("click", () => { void submit(); });
  reloadLatest.addEventListener("click", () => { void load(); });
  // The action bar sits outside <form> (it also holds the close/retry
  // controls), so the submit button needs an explicit requestSubmit. Without
  // it, clicking "Save changes" did nothing and the new Project Details values
  // were never sent.
  save.addEventListener("click", (event) => {
    event.preventDefault();
    form.requestSubmit();
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void submit();
  });

  void load();
}

type WorkspaceDraft = { key: string; value: string; checked?: boolean };

/** Stable identity for an entered value across a full locale re-render. */
function workspaceDraftKey(field: HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement): string {
  const form = field.closest("form");
  const formKey = form
    ? Array.from(form.attributes)
        .filter(({ name }) => name.startsWith("data-") && name !== "data-workspace-menu")
        .map(({ name, value }) => `${name}=${value}`)
        .join("&") || `form.${form.className}`
    : "formless";
  const base = field.name || field.id || (field.getAttribute("data-activity-filter") !== null ? "activity-filter" : "");
  const choice = field instanceof HTMLInputElement && ["checkbox", "radio"].includes(field.type) ? `=${field.value}` : "";
  return `${formKey}::${base}${choice}`;
}

/**
 * Language switching re-renders every panel. Unsaved values in filters, editors
 * and dialogs belong to the user, not to the locale, so they are captured and
 * restored instead of being silently discarded.
 */
function captureWorkspaceDrafts(container: HTMLElement): WorkspaceDraft[] {
  const drafts: WorkspaceDraft[] = [];
  container.querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(
    "input, select, textarea",
  ).forEach((field) => {
    // Presentation controls mirror the saved layout presentation, not a draft.
    // Capturing a value from an earlier render would restore it over the
    // authoritative presentation on the next render.
    if (field.matches("[data-workspace-language], [data-bootstrap-language], [data-layout-links], [data-layout-baseline], [data-layout-progress-line], [data-layout-data-date-line], [data-layout-timescale], [data-top-layout], [data-bottom-layout]")) return;
    // Page Setup and Check Schedule mirror their own per-user, per-project
    // registers, exactly like the controls above: restoring a captured draft
    // over the register would reopen the dialog with stale values after Apply,
    // Save or Default. The Report Wizard mirrors the report contract instead -
    // subject select, field lists and parameter inputs come from the declared
    // catalogue plus the current draft - so a captured value from an earlier
    // render would revive a subject the user has already switched away from.
    const owningDialog = field.closest<HTMLDialogElement>("dialog[data-desktop-dialog]")?.dataset.desktopDialog;
    if (owningDialog === "page-setup" || owningDialog === "check-schedule" || owningDialog === "report-wizard") return;
    // Summarize's scope pair mirrors the dialog's own draft, not a typed value: the fly-out command
    // and Help's third letter (Alt-T, Z, O / A) move it, and a render that follows such a command
    // would otherwise restore the choice the DOM still held over the one the key just made.
    if (field.matches('dialog[data-desktop-dialog="summarize"] input[name="summarizeScope"]')) return;
    // Enterprise > Resource Codes / Project Codes mirror the host-owned create
    // draft: after a stored code the host clears it, and reviving the typed row from
    // the previous render would leave the form holding a code the dictionary now
    // refuses as a duplicate.
    if (isCodeDictionaryDialog(owningDialog)) return;
    // Monitor Thresholds owns its three controls through the stored draft instead: every submit
    // folds the whole form into it (`readMonitorThresholdsForm`) and the register read replaces the
    // records, so the DOM is never the authority for these names. Reviving the captured value is what
    // let a stale pair survive a choice change - the CB-37 witness class, measured not theorised.
    if (owningDialog === "monitor-thresholds") return;
    // The two report outlines own these controls through their draft instead: every action folds the whole
    // form back into it (`readReportGroupsForm` / `readReportBatchesForm`), and each family's read-result
    // rule replaces that draft, so the DOM is never the authority for these names. Capturing them revives
    // the rename a read just ended - Help p.127 words it as a double-click on a row of the register
    // (`pages.txt:34621`) and p.27 the batch rename the same way (`:29452`) - which is exactly what witness
    // run 4 measured: the reopened Report Groups window still held the half-typed name.
    if ((owningDialog === "report-groups" || owningDialog === "report-batches") &&
      REPORT_ORGANIZATION_DRAFT_FIELDS.includes(field.name)) return;
    if (field instanceof HTMLInputElement && ["hidden", "file", "submit", "button", "reset"].includes(field.type)) return;
    const key = workspaceDraftKey(field);
    if (!key.split("::")[1]) return;
    drafts.push({
      key,
      value: field.value,
      checked: field instanceof HTMLInputElement && ["checkbox", "radio"].includes(field.type) ? field.checked : undefined,
    });
  });
  return drafts;
}

function restoreWorkspaceDrafts(container: HTMLElement, drafts: readonly WorkspaceDraft[]): void {
  const remaining = new Map(drafts.map((draft) => [draft.key, draft]));
  container.querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(
    "input, select, textarea",
  ).forEach((field) => {
    if (field.matches("[data-workspace-language], [data-bootstrap-language], [data-layout-links], [data-layout-baseline], [data-layout-progress-line], [data-layout-data-date-line], [data-layout-timescale], [data-top-layout], [data-bottom-layout]")) return;
    const owningDialog = field.closest<HTMLDialogElement>("dialog[data-desktop-dialog]")?.dataset.desktopDialog;
    if (owningDialog === "page-setup" || owningDialog === "check-schedule" || owningDialog === "report-wizard") return;
    if (field.matches('dialog[data-desktop-dialog="summarize"] input[name="summarizeScope"]')) return;
    // See the capture above: the code-dictionary forms are host state, not DOM.
    if (isCodeDictionaryDialog(owningDialog)) return;
    // Monitor Thresholds owns its three controls through the stored draft instead: every submit
    // folds the whole form into it (`readMonitorThresholdsForm`) and the register read replaces the
    // records, so the DOM is never the authority for these names. Reviving the captured value is what
    // let a stale pair survive a choice change - the CB-37 witness class, measured not theorised.
    if (owningDialog === "monitor-thresholds") return;
    // And the same reason for the two report outlines: a read that ends the inline rename must reach the
    // element, instead of being overdrawn by the value the previous render still held.
    if ((owningDialog === "report-groups" || owningDialog === "report-batches") &&
      REPORT_ORGANIZATION_DRAFT_FIELDS.includes(field.name)) return;
    const draft = remaining.get(workspaceDraftKey(field));
    if (!draft) return;
    field.value = draft.value;
    if (draft.checked !== undefined && field instanceof HTMLInputElement) field.checked = draft.checked;
    // The reference search narrows already rendered entries in place, so it
    // needs its handler to run again. The activity filter is part of the
    // workspace state and is already applied by the render itself.
    if (field.matches("[data-reference-search-input]")) {
      field.dispatchEvent(new Event("input", { bubbles: true }));
    }
  });
}

/**
 * Unsaved in-progress edits in the rendered workspace: an open settings panel,
 * an inline activity editor, or typed-but-unsubmitted create/edit values.
 */
function workspaceHasPendingEdits(container: HTMLElement): boolean {
  if (container.querySelector("[data-project-settings-panel]")) return true;
  if (container.querySelector("[data-activity-update-form]")) return true;
  const entered = container.querySelectorAll<HTMLInputElement>(
    "[data-activity-create-form] input, [data-wbs-create-form] input, [data-wbs-edit-form] input",
  );
  // The rendered editors ship with defaults (duration "1", sequence "0", the
  // selected WBS code and name). Only a value the user changed is pending;
  // comparing with the element's own default keeps an untouched form clean
  // while still counting values restored from the draft capture.
  return Array.from(entered).some(
    (input) => input.value.trim().length > 0 && input.value !== input.defaultValue,
  );
}

/**
 * The dirty marker belongs to the active tab only: other windows keep their
 * saved state, and switching away does not pretend they hold unsaved edits.
 */
function syncWindowDirtyIndicator(container: HTMLElement): void {
  const dirty = workspaceHasPendingEdits(container);
  for (const tab of container.querySelectorAll<HTMLElement>("[data-window-tab]")) {
    const value = dirty && tab.classList.contains("is-active");
    tab.classList.toggle("is-dirty", value);
    if (value) tab.setAttribute("data-window-dirty", "true");
    else tab.removeAttribute("data-window-dirty");
  }
}

function bindWindowDirtyIndicators(container: HTMLElement): void {
  if (container.dataset.dirtyIndicators === "bound") return;
  container.dataset.dirtyIndicators = "bound";
  const sync = (): void => syncWindowDirtyIndicator(container);
  container.addEventListener("input", sync);
  container.addEventListener("change", sync);
}

/**
 * Renders that are not initiated by the field owner (locale switch, async
 * layout history, authoritative schedule projection) must not discard values
 * the user has already entered but not submitted.
 */
function renderAppPreservingDrafts(
  container: HTMLElement,
  state: WorkspaceState,
  persistence?: ReturnType<typeof createP6LayoutPersistence>,
  preserveLayoutNotice = false,
): void {
  const drafts = captureWorkspaceDrafts(container);
  // HS-009: the drafts below survive this render because they are read out of the DOM before it is
  // rebuilt. The open Administration tab is the same kind of state and was only preserved for the write
  // path, so a background read that repaints the shell landed the dialog back on Preferences.
  //
  // ADM-004n measured that same shape from the other side of it, on the organization's row: saving the
  // application-wide tab runs `onPreferencesSaved`, which nulls two caches and queues two independent
  // background reads (:8248, :8262), and each one repaints the workspace through this function - so a carrier
  // that hands the tab over once still drops the administrator to Preferences on the second repaint with their
  // own confirmation line gone with it. Run 18 of apps/web/e2e/adm004n-application-wide-prefs-v26.mjs recorded
  // the bodies after one Save as ["application-preferences", "preferences"]. This unit first repaired it here
  // with its own read of the window node's `data-admin-tab`; #2748 then landed the carrier below on main, and
  // because it re-answers the question on every repaint instead of once, the duplicate read was dropped in
  // favour of it. Two things still belong to ADM-004n: `ADMIN_TAB_KEYS` (:875) learning
  // `application-preferences` is what lets this carrier answer for the organization's tab at all, and the
  // window node's mirror (workspace-administration.ts:7471) stays because a served sampler can read a DOM fact
  // and cannot read this module's memory - which is how the walk knows the tab survived.
  preserveAdminTabAcrossRender(container);
  renderApp(container, state, persistence, preserveLayoutNotice);
  restoreWorkspaceDrafts(container, drafts);
}

/**
 * The repaint a background read is allowed to perform.
 *
 * Each loadActive* helper below answers on its own schedule, after the open that queued it, and its guard
 * compares the state object it captured - which is still the project's. That guard is not enough for
 * File > Close All. Its handler (main.ts:3290) clears the remembered project (:3299), drops the project from
 * the url (:3302) and paints the project register from the bootstrap list (:3310-:3312) while the reads that
 * project open queued are still in flight. Every one of those answers later, still finds its project in
 * `currentWorkspaceState`, and repaints the workspace over the register - so the command the product
 * documents as returning to the register ("Close All clears the browser-local project tabs and returns to the
 * project register", workspace-command-help.ts:225) leaves no register on screen. Round 50476568398 measured
 * exactly that: on the heavy reference build CUBI-REF-001 the click landed, the url dropped the project, and
 * 90s of polling saw 0 cards, while the light build preview-rps-01 - whose reads had all finished before the
 * click - answered with 5 cards in 33ms.
 *
 * So a repaint that the user did not ask for is allowed only while a workspace is actually mounted. renderApp
 * builds its shell under `.cp-app-shell` (:2456) and renderBootstrapState empties the container before
 * painting any bootstrap screen (:8103), which makes the absence of that root the test for "the screen the
 * user is looking at is not the workspace". Renders a user gesture triggered keep calling
 * renderAppPreservingDrafts directly; nothing about a repaint this page was asked to do changes here.
 */
function repaintWorkspaceAfterBackgroundRead(
  container: HTMLElement,
  state: WorkspaceState,
  persistence?: ReturnType<typeof createP6LayoutPersistence>,
  preserveLayoutNotice = false,
): void {
  if (!container.querySelector<HTMLElement>(".cp-app-shell")) return;
  renderAppPreservingDrafts(container, state, persistence, preserveLayoutNotice);
}

// The repaint a layout revision refetch queues. It is tracked outside renderApp
// because that render is re-entrant: a layout write has to wait for a repaint its
// own nested render queued, and both live in different invocations.
let pendingLayoutRevisionRepaint: Promise<unknown> | null = null;

// Layout writes this page issues are serial, and each one reads its base revision only when it runs.
// Without the queue, a second Apply clicked while the first write is still in flight bumps the same
// base: the server refuses it with IMMUTABLE_LAYOUT_REVISION, the shell reloads the head and the
// user's second edit is gone - a refused save for an edit this very page made moments earlier.
// A genuinely external conflict is untouched: this queue only orders this page's own writes, so a
// head moved by another session still arrives as a stale revision and still fails closed.
let pendingLayoutPublish: Promise<unknown> = Promise.resolve();

/** Runs a layout publish after every layout publish already queued, keeping its result and failure. */
function queueLayoutPublish<T>(publish: () => Promise<T>): Promise<T> {
  const settled = () => undefined;
  const result = pendingLayoutPublish.then(publish, publish);
  pendingLayoutPublish = result.then(settled, settled);
  return result;
}

/** The Password panel of the open User Preferences dialog, or null when it is not on screen. */
function accountPasswordPanelOf(host: HTMLElement) {
  const dialog = host.querySelector<HTMLElement>('dialog[data-desktop-dialog="user-preferences"]');
  return dialog ? findAccountPasswordPanel(dialog) : null;
}

/**
 * The two Password-tab flows - Help ch.2 printed page 84 (read the rule the server
 * will enforce) and printed page 83 steps 4-7 (post the pair, answer on the live
 * panel) - live in account-password.ts, because the Personal Workbench offers the
 * same panel and has to answer with the same sentence. This host contributes only
 * the locator above: which dialog on screen holds the panel right now.
 */

function renderApp(
  container: HTMLElement,
  state: WorkspaceState,
  p6Persistence?: ReturnType<typeof createP6LayoutPersistence>,
  preserveLayoutNotice = false,
): void {
  // The bottom Details pane keeps its own per-user, per-window visibility
  // preference. Applying it before the first paint keeps the layout from
  // flashing a pane the user previously hid (and the reverse on restore).
  // A window that was never toggled uses the documented default instead of the
  // value carried over from the window that was open before it.
  if (activeWorkspaceUserId) {
    const storedDetailsVisible = resolveWorkspaceDetailsVisible(state, activeWorkspaceUserId);
    if (storedDetailsVisible !== state.visiblePanels.details) {
      state = { ...state, visiblePanels: { ...state.visiblePanels, details: storedDetailsVisible } };
    }
  }
  state = hydrateGroupSortFromLayout(state);
  // The layout may also restore which WBS branches were collapsed when it was
  // saved; apply it before the grid and Gantt read the display rows.
  hydrateCollapseFromLayout(state);
  // The stored baseline windows belong to one project revision. Applying them
  // before the first paint keeps the Gantt, grid and details consistent after
  // any later render that starts from the canonical workspace state.
  state = applyBaselineDateFacts(state, activeBaselineFactsFor(state.context));
  currentWorkspaceState = state;
  bindWindowDirtyIndicators(container);
  // ADM-005 (ch. 12 printed p. 4, corpus 24735-24739): a website shown from a record answers a
  // double-click with Launch, and a website inside a field in edit mode answers a right-click with
  // Launch or Copy. One delegated bind over the app root covers every marked surface — the UDF value
  // cells and notebook notes in the Details pane, the browser-local notes rail, and this project's
  // website field — because the gesture must reach the record the user is pointing at, not the panel
  // that happens to have been rendered last. The bind refuses to repeat itself on a re-render.
  bindWebsiteGestures(container, {
    transport: getDetailsTransport(),
    context: () => currentWorkspaceState?.context ?? null,
    locale: () => currentWorkspaceState?.locale ?? "en",
  });
  // The skin is a token set on the document root; applying it before paint
  // avoids a flash of the other theme and keeps both themes on one DOM.
  applyWorkspaceTheme(activeWorkspaceTheme);
  // Apply saved layout presentation before the chrome and grid read it.
  hydratePresentationFromLayout(state);
  // The workspace language belongs to the document, not only to the panels:
  // assistive technology, the floating assistant and every CSS logical direction
  // read it from the root element.
  applyDocumentLocale(state.locale);
  const shellLabels = getWorkspaceShellLabels(state.locale);
  const persistence = p6Persistence ?? createP6LayoutPersistence(new FetchApiTransport(window.location.origin), state.context);

  let appShell = container.querySelector<HTMLElement>(".cp-app-shell");
  let status = container.querySelector<HTMLElement>(".cp-app-status");
  let desktopHost = container.querySelector<HTMLElement>("[data-desktop-host]");
  let desktopStatus = container.querySelector<HTMLElement>("[data-desktop-status]");
  let workspace = container.querySelector<HTMLElement>("#workspace");

  if (!appShell || !status || !workspace || !desktopHost || !desktopStatus) {
    container.innerHTML = '<div class="cp-app-shell cp-p6"><div class="cp-app-status"></div><div class="cp-desktop-host" data-desktop-host></div><div id="workspace"></div><div class="cp-desktop-status" data-desktop-status></div></div>';
    appShell = container.querySelector<HTMLElement>(".cp-app-shell");
    status = container.querySelector<HTMLElement>(".cp-app-status");
    desktopHost = container.querySelector<HTMLElement>("[data-desktop-host]");
    desktopStatus = container.querySelector<HTMLElement>("[data-desktop-status]");
    workspace = container.querySelector<HTMLElement>("#workspace");
  }

  if (!appShell || !status || !workspace || !desktopHost || !desktopStatus) throw new Error("WORKSPACE_ROOT_NOT_FOUND");
  appShell.classList.add("cp-p6");
  mountWorkspaceMobile(container, state.locale);
  // The inline activity editor is created on demand. A background render (layout
  // history, authoritative schedule facts) must not close it under the user's
  // hands, so the same live form node is reattached after the workspace render.
  const activityEditor = container.querySelector<HTMLFormElement>("form[data-activity-update-form]");
  const activityEditorId = activityEditor?.dataset.activityUpdateForm ?? null;

  const availableLocales = getAvailableWorkspaceLocales();
  const changeLocale = (nextLocale: WorkspaceLocale): void => {
    if (!availableLocales.includes(nextLocale) || nextLocale === state.locale) return;
    rememberWorkspaceLocale(nextLocale, availableLocales);
    renderAppPreservingDrafts(container, setLocale(state, nextLocale), persistence);
  };

  const setDetailsVisible = (visible: boolean): void => {
    if (visible && state.activeMenu === "schedule" && readWorkspaceBottomLayout(state) === "none") {
      // Showing the pane again restores the Activity Details surface instead of
      // leaving the "Show on Bottom: None" preference in force.
      storeWorkspaceBottomLayout(state, "details");
    }
    if (activeWorkspaceUserId) rememberWorkspaceDetailsVisible(state, activeWorkspaceUserId, visible);
    renderApp(
      container,
      { ...state, visiblePanels: { ...state.visiblePanels, details: visible } },
      persistence,
    );
  };

  // Switching skins only changes the central token set. It does not re-render
  // the project, so the active window, selection, columns, filters, Gantt
  // viewport and Details state stay exactly as they were.
  const setTheme = (theme: WorkspaceTheme): void => {
    activeWorkspaceTheme = theme;
    rememberWorkspaceTheme(theme);
    applyWorkspaceTheme(theme);
    container.querySelectorAll<HTMLElement>("[data-desktop-item^='view.theme-']").forEach((item) => {
      item.setAttribute("aria-checked", String(item.dataset.desktopItem === `view.theme-${theme}`));
    });
  };

  const nextCalendarMode = state.calendarMode === "jalali" ? "gregorian" : "jalali";
  const calendarButton = document.createElement("button");
  calendarButton.type = "button";
  calendarButton.dataset.calendarMode = nextCalendarMode;
  calendarButton.textContent = state.calendarMode === "jalali"
    ? translateWorkspaceUiText(state.locale, "Gregorian", "میلادی")
    : translateWorkspaceUiText(state.locale, "Jalali", "شمسی");
  const calendarLabel = nextCalendarMode === "jalali" ? shellLabels.switchToJalali : shellLabels.switchToGregorian;
  calendarButton.setAttribute("aria-label", calendarLabel);
  calendarButton.setAttribute("title", calendarLabel);
  const toggleCalendar = (): void => {
    renderApp(container, setCalendarMode(state, nextCalendarMode), persistence);
  };
  calendarButton.onclick = toggleCalendar;
  // The bottom bar owns the global Details switch. It shares the exact state
  // and command as View > Show/Hide Details, so both entry points agree and
  // the toggle survives navigation through the per-user window preference.
  const detailsVisible = state.visiblePanels.details;
  const detailsButton = document.createElement("button");
  detailsButton.type = "button";
  detailsButton.className = `cp-details-toggle${detailsVisible ? " is-active" : ""}`;
  detailsButton.dataset.detailsToggle = "true";
  detailsButton.dataset.detailsVisible = String(detailsVisible);
  detailsButton.setAttribute("aria-pressed", String(detailsVisible));
  const detailsLabel = translateWorkspaceUiText(
    state.locale,
    detailsVisible ? "Hide Details" : "Show Details",
    detailsVisible ? "پنهان کردن جزئیات" : "نمایش جزئیات",
  );
  detailsButton.setAttribute("aria-label", detailsLabel);
  detailsButton.setAttribute("title", detailsLabel);
  detailsButton.innerHTML = '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" focusable="false"><rect x="1.5" y="1.5" width="13" height="13" rx="1" fill="none" stroke="currentColor"/><rect x="3" y="10.25" width="10" height="2.75" fill="currentColor"/></svg>';
  detailsButton.onclick = () => setDetailsVisible(!detailsVisible);
  const themeLabels = workspaceThemeLabels(state.locale);
  const themeSelect = document.createElement("select");
  themeSelect.className = "cp-workspace-theme";
  themeSelect.dataset.workspaceTheme = "true";
  const themeLabel = translateWorkspaceUiText(state.locale, "Workspace theme", "پوستهٔ محیط کار");
  themeSelect.setAttribute("aria-label", themeLabel);
  themeSelect.setAttribute("title", themeLabel);
  for (const theme of WORKSPACE_THEME_IDS) {
    const option = document.createElement("option");
    option.value = theme;
    option.textContent = themeLabels[theme];
    option.selected = activeWorkspaceTheme === theme;
    themeSelect.append(option);
  }
  themeSelect.value = activeWorkspaceTheme;
  themeSelect.onchange = () => {
    if (isWorkspaceTheme(themeSelect.value)) setTheme(themeSelect.value);
  };
  const languageSelect = createWorkspaceLanguageSelect(state.locale, changeLocale);
  status.replaceChildren(document.createTextNode(shellLabels.status), languageSelect, calendarButton, detailsButton, themeSelect);
  const aiTransport = new FetchApiTransport(window.location.origin);
  const reportActivityExportNotice = (message: string, kind: "ok" | "error"): void => {
    // The notice sits above the activity table so a failed or verified export is
    // visible in the window the command belongs to.
    const host = container.querySelector<HTMLElement>("#cp-activity-grid")?.parentElement ?? container;
    let notice = container.querySelector<HTMLElement>("[data-activity-export-notice]");
    if (!notice) {
      notice = document.createElement("p");
      notice.dataset.activityExportNotice = "true";
    }
    notice.dataset.state = kind;
    notice.setAttribute("role", kind === "error" ? "alert" : "status");
    notice.textContent = message;
    if (!notice.isConnected) host.prepend(notice);
  };
  const reportWbsMutationError = (error: unknown): void => {
    console.error("WBS mutation failed", error);
    const message = error instanceof Error ? error.message : "WBS_MUTATION_FAILED";
    const currentStatus = container.querySelector<HTMLElement>(".cp-app-status");
    const panel = container.querySelector<HTMLElement>("#cp-project-wbs");
    if (panel) {
      let notice = panel.querySelector<HTMLElement>("[data-wbs-error]");
      if (!notice) { notice = document.createElement("p"); notice.dataset.wbsError = "true"; notice.setAttribute("role", "alert"); panel.append(notice); }
      notice.textContent = message;
    }
    if (currentStatus) currentStatus.dataset.wbsError = message;
  };
  const reportRelationshipError = (error: unknown): void => {
    console.error("Relationship mutation failed", error);
    const message = error instanceof Error ? error.message : "RELATIONSHIP_MUTATION_FAILED";
    const panel = container.querySelector<HTMLElement>("#cp-logic");
    if (panel) {
      let notice = panel.querySelector<HTMLElement>("[data-relationship-error]");
      if (!notice) { notice = document.createElement("p"); notice.dataset.relationshipError = "true"; notice.setAttribute("role", "alert"); panel.prepend(notice); }
      notice.textContent = message;
    }
    const currentStatus = container.querySelector<HTMLElement>(".cp-app-status");
    if (currentStatus) currentStatus.dataset.relationshipError = message;
  };
  /**
   * The lag editor's own line in the Logic panel. Server refusals keep their code in
   * `data-relationship-lag` so a test can tell a stale revision from a deleted
   * relationship instead of reading one generic failure paragraph.
   */
  const reportRelationshipLag = (
    result: { ok: boolean; code?: string },
    success: { en: string; fa: string } = { en: "", fa: "" },
  ): void => {
    const copy = result.ok ? success : relationshipLagCopy(result.code ?? "RELATIONSHIP_LAG_FAILED");
    const message = translateWorkspaceUiText(state.locale, copy.en, copy.fa);
    const panel = container.querySelector<HTMLElement>("#cp-logic");
    if (panel) {
      let notice = panel.querySelector<HTMLElement>("[data-relationship-notice]");
      if (!notice) {
        notice = document.createElement("p");
        notice.dataset.relationshipNotice = "true";
        panel.prepend(notice);
      }
      notice.setAttribute("role", result.ok ? "status" : "alert");
      notice.textContent = message;
    }
    const currentStatus = container.querySelector<HTMLElement>(".cp-app-status");
    if (currentStatus) currentStatus.dataset.relationshipLag = result.ok ? "saved" : (result.code ?? "failed");
  };
  const refreshWorkspaceAfterWbsMutation = async (selectedWbsId: string | null): Promise<void> => {
    const refreshed = await new WorkspaceReadClient(aiTransport).load(state.context, {
      locale: state.locale,
      calendarMode: state.calendarMode,
      primaryCalendarId: activeProjectSummary?.project_id === state.context.project_id ? activeProjectSummary.primary_calendar_id ?? null : null,
    });
    if (!refreshed.ok) throw new Error(refreshed.error.code);
    let nextState = await hydrateRelationshipLagRegister(
      await loadP6Presentation(refreshed.data, aiTransport, state.context),
      aiTransport,
    );
    // The re-read is a data refresh, not a navigation: keep the window the
    // user is working in open instead of falling back to the default menu, and
    // keep the group, sort and filter the operator chose for it.
    const current = currentWorkspaceState ?? state;
    nextState = carryActivityViewCriteria({ ...nextState, activeMenu: current.activeMenu, locale: current.locale }, current);
    if (selectedWbsId && nextState.wbsNodes.some((node) => node.id === selectedWbsId)) {
      nextState = selectWbs(nextState, selectedWbsId);
    }
    // TB-FUNC-02c: the same "still in the re-read, so still selected" rule has to cover the activity
    // rows, or every write listed in `carryActivitySelection` steals the selection out from under the
    // commands that need it - which is what made the Dissolve witness refuse a qualifying row.
    nextState = carryActivitySelection(nextState, current);
    renderApp(container, nextState, persistence);
  };
  const activityOperationNotice = (message: string, kind: "ok" | "error"): void => {
    // The notice sits above the activity table so the result of Cut, Copy,
    // Paste or Delete is visible in the window the command belongs to.
    const host = container.querySelector<HTMLElement>("#cp-activity-grid")?.parentElement ?? container;
    let notice = container.querySelector<HTMLElement>("[data-activity-operation-notice]");
    if (!notice) {
      notice = document.createElement("p");
      notice.dataset.activityOperationNotice = "true";
    }
    notice.dataset.state = kind;
    notice.setAttribute("role", kind === "error" ? "alert" : "status");
    notice.textContent = message;
    if (!notice.isConnected) host.prepend(notice);
  };
  const activityOperationMessage = (en: string, fa: string): string =>
    translateWorkspaceUiText(state.locale, en, fa);
  /**
   * Help v26 p.19-24: the Projects register's scenario journey, mounted from
   * the row's context menu. Create Reflection copies the source through the
   * server's 201 route and refreshes the register so the new what-if row
   * appears; Preview Changes opens the merge dialog over the server's preview
   * grid. The server stays the sole authority; every refusal is surfaced as
   * its stable error code with an honest bilingual line.
   */
  let lastScenarioOperationNotice: { message: string; kind: "ok" | "error" } | null = null;
  const mountScenarioOperationNotice = (): void => {
    // Paints the remembered line into whichever Projects register is currently mounted. `renderApp` rebuilds
    // the whole shell (main.ts:2159), so a notice painted before a refresh exists only until that refresh
    // repaints; this function is what makes it survive the repaint it caused.
    const held = lastScenarioOperationNotice;
    if (!held) return;
    const register = container.querySelector<HTMLElement>("[data-project-register]");
    // The operator has left the register the command belonged to; a stale line in another window would be a
    // worse answer than no line, so the notice is simply not re-mounted there.
    if (!register) return;
    let notice = container.querySelector<HTMLElement>("[data-scenario-operation-notice]");
    if (!notice) {
      notice = document.createElement("p");
      notice.dataset.scenarioOperationNotice = "true";
    }
    notice.dataset.state = held.kind;
    notice.setAttribute("role", held.kind === "error" ? "alert" : "status");
    notice.textContent = held.message;
    if (!notice.isConnected) register.prepend(notice);
  };
  const scenarioOperationNotice = (message: string, kind: "ok" | "error"): void => {
    // The notice sits inside the Projects register, the window the command
    // belongs to, mirroring the activity table's operation notice.
    lastScenarioOperationNotice = { message, kind };
    mountScenarioOperationNotice();
  };
  const runScenarioContextCommand = async (
    command: ScenarioContextCommand,
    projectId: string,
  ): Promise<void> => {
    if (!projectId) return;
    // The row's own identity drives the context: a reflection and its source
    // are different projects, and the request headers must name the row the
    // user acted on, never the project that happens to be open.
    const summary = (currentBootstrap?.openableProjects() ?? [])
      .find((project) => project.project_id === projectId)
      ?? (currentBootstrap?.sharedProjects() ?? [])
        .find((project) => project.project_id === projectId);
    const scenarioContext: ProjectContext = summary
      ? { tenant_id: summary.tenant_id, project_id: summary.project_id, revision: summary.revision }
      : state.context;
    const client = new ScenarioClient(new FetchApiTransport(window.location.origin));
    if (command === "scenario.compare-with-source") {
      // CUBI-003: the window reads the same difference run the merge dialog is guarded
      // against; the only thing it hands onward is that run id, never a recomputed grid.
      mountWorkspaceComparisonsDialog({
        transport: new FetchApiTransport(window.location.origin),
        context: scenarioContext,
        locale: state.locale,
        canRecord: canWriteProject(activeWorkspaceRoles),
        onPreviewChanges: () => {
          void runScenarioContextCommand("scenario.preview-changes", projectId);
        },
      });
      return;
    }
    if (command === "scenario.create-reflection") {
      /**
       * The create, carrying whatever the Copy Baselines dialog collected.
       *
       * `selection === null` is the documented no-dialog case: the source holds no baselines,
       * so the command's answer is the reflection itself and no `options` field is sent.
       */
      const performCreate = async (selection: readonly string[] | null): Promise<void> => {
        const created = await client.createReflection(
          scenarioContext,
          projectId,
          selection === null ? {} : { options: { copy_baselines: selection } },
        );
        if (!created.ok) {
          if (created.error.code === "SCENARIO_SHARED_REFERENCE_READ_ONLY") {
            // The register already disables this row's menu item; a caller that reaches
            // the service directly gets the sentence the menu shows, because the
            // refusal is about the data's nature and not a missing grant (DEC-013).
            scenarioOperationNotice(translateWorkspaceUiText(state.locale,
              "Shared reference projects are read-only and cannot be reflected.",
              "پروژه‌های مرجع مشترک فقط‌خواندنی‌اند و بازتاب نمی‌پذیرند."), "error");
            return;
          }
          if (created.error.code === "BASELINE_COPY_COUNT_LIMIT_REACHED") {
            // The Admin Preferences ceiling (corpus 30103-30107) refused the marked set. The
            // dialog bounds the same markings locally, so reaching here means the tab changed
            // between the read and the OK: the number in the refusal's own detail is printed,
            // never the number the screen was holding.
            const limit = (created.error.details as { limit?: unknown } | undefined)?.limit;
            scenarioOperationNotice(
              typeof limit === "number"
                ? ceilingNotice(state.locale, limit)
                : translateWorkspaceUiText(state.locale,
                  `Create Reflection failed (${created.error.code}); the source project is unchanged.`,
                  `ساختن بازتاب ناموفق بود (${created.error.code})؛ پروژهٔ مبدأ تغییری نکرده است.`),
              "error",
            );
            return;
          }
          if (created.error.code === "SCENARIO_BASELINE_NOT_FOUND") {
            // A baseline the source no longer has: another session deleted or renamed it after
            // this dialog was painted. Say which list went stale rather than blame the operator.
            scenarioOperationNotice(staleSelectionNotice(state.locale), "error");
            return;
          }
          if (created.error.code === "SCENARIO_STATUS_WRITE_DENIED") {
            // p.88's Note (G57535-02 printed p.88 of 93, corpus 6541-6542) refused the what-if
            // mark, so this is a grant problem and not a broken write. The generic line
            // below can only name the code, and it stays silent about the reflection
            // project that *was* created and left unlinked; the refusal's own sentence
            // says both, in the interface language, from the same table the dialog uses.
            scenarioOperationNotice(translateWorkspaceUiText(state.locale,
              `Create Reflection failed: ${statusWriteDeniedReason("en")}`,
              `ساختن بازتاب ناموفق بود: ${statusWriteDeniedReason("fa")}`), "error");
            return;
          }
          scenarioOperationNotice(translateWorkspaceUiText(state.locale,
            `Create Reflection failed (${created.error.code}); the source project is unchanged.`,
            `ساختن بازتاب ناموفق بود (${created.error.code})؛ پروژهٔ مبدأ تغییری نکرده است.`), "error");
          return;
        }
        // The register renders the session's own list: re-read it so the new
        // what-if row is visible, then repaint without disturbing open dialogs.
        await currentBootstrap?.refreshProjects();
        // The new row has no menu answer yet, and its source's link did not change; ask for
        // both so the first right-click on either row is the service's own answer (pp.24-25).
        void prefetchScenarioMenuStates();
        // The new row is a reflection the moment it exists, so its Source Project cell has to
        // be re-read with the list rather than waiting for a page reload (p.24).
        void prefetchScenarioSourceLinks(container);
        const current = currentWorkspaceState;
        if (current) renderAppPreservingDrafts(container, current, persistence);
        scenarioOperationNotice(translateWorkspaceUiText(state.locale,
          `Reflection created: ${created.data.reflection.name} (${created.data.reflection.project_id}).`,
          `بازتاب ساخته شد: ${created.data.reflection.name} (${created.data.reflection.project_id}).`), "ok");
        return;
      };
      // p.20 of 61 (corpus 15420-15424) makes the source's baselines the fork in this command:
      // "If the project does not contain any baselines, the system responds by creating a
      // reflection. Otherwise, the system responds by displaying the Copy Baselines dialog
      // box." The read is what tells the two apart, and it is the same read the server validates
      // an answer against, so the rows offered and the ids accepted cannot drift apart.
      const offered = await client.copyBaselines(scenarioContext, projectId);
      if (!offered.ok) {
        if (offered.error.code === "ROUTE_NOT_FOUND") {
          // A deployment without this read has no answer about the source's baselines. The
          // command still has a documented behaviour to fall back to — create the reflection —
          // and the ceiling and id checks are enforced by the create itself, so the fallback
          // loses the dialog's choice, never a rule.
          await performCreate(null);
          return;
        }
        // Anything else (an expired session, a project this session may no longer read) is a
        // refusal this command cannot answer with a copy. Nothing was created, and saying less
        // would leave the operator guessing which project now exists.
        scenarioOperationNotice(translateWorkspaceUiText(state.locale,
          `Create Reflection stopped: the source's baselines could not be read (${offered.error.code}). No reflection was created.`,
          `ساختن بازتاب متوقف شد: مبناهای پروژهٔ مبدأ خوانده نشد (${offered.error.code}). هیچ بازتابی ساخته نشد.`), "error");
        return;
      }
      if (offered.data.baselines.length === 0) {
        await performCreate(null);
        return;
      }
      mountCopyBaselinesDialog({
        answer: offered.data,
        locale: state.locale,
        onCreate: (selection) => {
          dismissCopyBaselinesDialog();
          void performCreate(selection);
        },
        onCancel: () => {
          // Cancel is Help's other half of the dialog: the reflection is created by OK, so
          // closing here writes nothing and the register keeps the rows it already had.
          dismissCopyBaselinesDialog();
        },
      });
      return;
    }
    const previewed = await client.previewMerge(scenarioContext, projectId, {});
    if (!previewed.ok) {
      scenarioOperationNotice(translateWorkspaceUiText(state.locale,
        `Preview Changes failed: ${refusalNotice(state.locale, previewed.error)} Nothing was written.`,
        `پیش‌نمایش تغییرات ناموفق بود: ${refusalNotice(state.locale, previewed.error)} چیزی نوشته نشد.`), "error");
      return;
    }
    mountScenarioMergeDialog({
      response: previewed.data,
      locale: state.locale,
      canWrite: canWriteProject(activeWorkspaceRoles),
      client,
      context: scenarioContext,
      onMerged: (merged) => {
        // p.23 of 61: "We suggest opening and scheduling the source project after
        // merging changes into it." The dialog closes on success, so this notice is the
        // only place that instruction reaches the operator — and it is the applied
        // answer's own lines, localized from the ids the service sent (DEC-014).
        scenarioOperationNotice(postMergeNotice(state.locale, merged), "ok");
        // The source project's records changed. Re-read it only when it is the
        // open project; a background source must not hijack the workspace.
        const after = currentWorkspaceState;
        if (after && after.context.project_id === previewed.data.source.project_id) {
          // That re-read ends in `renderApp`, which rebuilds the shell (main.ts:2159) and unmounts the notice
          // painted a line above. The witness of 05:48:20.890Z caught exactly this: the apply was real — source
          // duration 8, an `applied` entry in the merge history — and p.23's instruction was gone from the
          // register within the refresh, so no operator could read it. Re-mount it once the repaint lands.
          void refreshWorkspaceAfterWbsMutation(null).then(mountScenarioOperationNotice, () => {
            // The refresh reports its own refusal through the status line; the notice stays where it was.
          });
        }
        // DEC-008: this reflection merges once, so its own row's merge entry has to go
        // disabled on the register without the user reloading the page (p.25).
        void prefetchScenarioMenuStates();
        // The merge stamps the link rather than removing it, and the column shows the
        // source either way; re-reading it keeps the cell the service's answer (p.24).
        void prefetchScenarioSourceLinks(container);
      },
    });
  };
  /**
   * SC-41: the register's own Delete, confirmed inside the page rather than in browser chrome.
   *
   * Help v26 spends one sentence on this command's consequence - p.24: "The link is deleted from
   * the source project field in the reflection" - and Ch.12 puts the authority in its own "Delete
   * Projects" box, so the client's whole job is to name the row, keep the ask witnessable, and
   * report what the service says it removed. The register's rows, the Source Project cells and
   * each row's menu shape are re-read afterwards rather than edited here (DEC-014): a client that
   * recomputed the cascade would be a second copy of a rule the service already owns.
   */
  const performProjectDelete = async (projectId: string): Promise<void> => {
    const api = new FetchSessionApi(window.location.origin);
    const attempt = await api.deleteProject?.(projectId);
    if (!attempt) {
      scenarioOperationNotice(translateWorkspaceUiText(state.locale,
        "Delete Project is not available on this deployment; the project is unchanged.",
        "حذف پروژه در این استقرار در دسترس نیست؛ پروژه تغییری نکرده است."), "error");
      return;
    }
    if (!attempt.ok) {
      if (attempt.error.code === "PROJECT_SHARED_REFERENCE_READ_ONLY") {
        // The register already disables the row; a caller that reaches the service directly
        // gets the same sentence, because the refusal is about the data's nature and not a
        // missing grant - the pattern p.24's shared-reference rule already sets above.
        scenarioOperationNotice(translateWorkspaceUiText(state.locale,
          "A shared reference project is read-only and is never deleted.",
          "پروژهٔ مرجع مشترک فقط‌خواندنی است و هرگز حذف نمی‌شود."), "error");
        return;
      }
      scenarioOperationNotice(translateWorkspaceUiText(state.locale,
        `Delete Project failed: ${refusalNotice(state.locale, attempt.error)} The project is unchanged.`,
        `حذف پروژه ناموفق بود: ${refusalNotice(state.locale, attempt.error)} پروژه تغییری نکرده است.`), "error");
      return;
    }
    const removed = attempt.data.result.removed ?? {};
    const removedTotal = Object.values(removed).reduce((total, count) => total + (Number(count) || 0), 0);
    const wasOpen = (currentWorkspaceState ?? state).context.project_id === projectId;
    await currentBootstrap?.refreshProjects();
    // Every row the cascade touched has to be re-read: the reflection lost its source, and the
    // deleted row's own menu answer is stale. Both caches answer on their own, asynchronously,
    // exactly as the create path leaves them (pp.24-25).
    void prefetchScenarioMenuStates();
    void prefetchScenarioSourceLinks(container);
    const current = currentWorkspaceState;
    if (current) renderAppPreservingDrafts(container, current, persistence);
    scenarioOperationNotice(translateWorkspaceUiText(state.locale,
      `Deleted ${projectId} (${removedTotal} row${removedTotal === 1 ? "" : "s"} removed). Its reflections stay as what-if projects with an empty Source Project field.`,
      `پروژهٔ ${projectId} حذف شد (${removedTotal} رکورد حذف شد). بازتاب‌های آن به‌عنوان پروژهٔ what-if می‌مانند و فیلد پروژهٔ مبدأشان خالی خوانده می‌شود.`), "ok");
    if (wasOpen) {
      // The workspace cannot keep showing a project the register no longer has, and it goes back to a
      // tab the operator already had open rather than to whatever row the register lists first. A cold
      // project open re-reads every collection and repaints every window it holds; measured on the
      // served preview, switching to the heavy reference build after a delete blocked the page for
      // ~25 s, while the tab the operator came from re-hydrates in about a second. Only when the
      // deleted project was the sole tab does the register's own order decide, and with no row left
      // there is nothing to open and the notice above is the whole answer.
      const survivors = (currentBootstrap?.projectTabs()?.open ?? []).filter(
        (id) => id && id !== projectId,
      );
      const openable = currentBootstrap?.openableProjects() ?? [];
      const returning = survivors
        .map((id) => openable.find((project) => project.project_id === id))
        .find((project) => project !== undefined);
      const next = returning ?? openable.find((project) => project.project_id !== projectId);
      if (next) switchProjectTab(next.project_id);
    }
  };
  const runProjectDeleteCommand = (projectId: string): void => {
    if (!projectId) return;
    const summary = (currentBootstrap?.openableProjects() ?? [])
      .find((project) => project.project_id === projectId)
      ?? (currentBootstrap?.sharedProjects() ?? [])
        .find((project) => project.project_id === projectId);
    mountProjectDeleteDialog({
      locale: state.locale,
      projectId,
      projectName: summary?.name ?? projectId,
      // The window closes before the write (project-delete-dialog.ts), so a double click cannot
      // race a second DELETE, and the register's own notice answers afterwards.
      onConfirm: () => { void performProjectDelete(projectId); },
    });
  };
  /**
   * Read the current record revision of each selected activity from the
   * authoritative Activity Master before a write. The grid is a projection and
   * does not carry revisions, so the operation sends them explicitly and the
   * server rejects a stale edit instead of overwriting a newer one.
   */
  const loadActivityRevisions = async (activityIds: readonly string[]): Promise<Record<string, number>> => {
    const response = await aiTransport.get<{
      activities: Array<{ activity: { activity_id: string; record_revision: number } }>;
    }>(`/api/projects/${encodeURIComponent(state.context.project_id)}/p6/activities`, state.context);
    if (!response.ok) throw new Error(response.error.code);
    const wanted = new Set(activityIds);
    const revisions: Record<string, number> = {};
    for (const item of response.data.activities ?? []) {
      const id = item?.activity?.activity_id;
      const revision = item?.activity?.record_revision;
      if (typeof id === "string" && wanted.has(id) && Number.isSafeInteger(revision) && revision >= 1) {
        revisions[id] = revision;
      }
    }
    const missing = activityIds.filter((id) => revisions[id] === undefined);
    if (missing.length) throw new Error(`P6_ACTIVITY_NOT_FOUND:${missing.join(",")}`);
    return revisions;
  };
  type ActivityOperationResult = {
    operation: string;
    replayed?: boolean;
    created?: Array<{ source_activity_id: string; activity_id: string }>;
    moved?: string[];
    deleted?: string[];
    relationships_created?: string[];
    relationships_skipped?: Array<{ relationship_id: string; reason: string }>;
    assignments_created?: number;
    period_values_created?: number;
  };
  const postActivityOperation = async (
    operation: "copy" | "move" | "delete",
    activityIds: readonly string[],
    options: { targetWbsId?: string | null; confirmDependencies?: boolean } = {},
  ) => {
    // The journal owns the Idempotency-Key and the revisions armed with it. A
    // retry after a lost response replays the committed result instead of
    // copying the same activities a second time.
    const run = await runActivityOperation<ActivityOperationResult>({
      journal: activityOperationJournal,
      input: {
        projectId: state.context.project_id,
        operation,
        activityIds,
        targetWbsId: options.targetWbsId ?? null,
        confirmDependencies: options.confirmDependencies === true,
      },
      loadExpectedRevisions: (ids) => loadActivityRevisions(ids),
      send: (pending, request) => aiTransport.post<
        Record<string, unknown>,
        ActivityOperationResult
      >(
        `/api/projects/${encodeURIComponent(state.context.project_id)}/p6/activity-operations`,
        request,
        state.context,
        pending.key,
      ),
    });
    return run.response;
  };
  const reportActivityOperationError = (error: { code: string; details?: unknown }): void => {
    const details = (error.details ?? {}) as Record<string, unknown>;
    const count = (key: string): number => {
      const value = details[key];
      return typeof value === "number" && Number.isFinite(value) ? value : 0;
    };
    let en = `The activity operation failed (${error.code}).`;
    let fa = `عملیات فعالیت ناموفق بود (${error.code}).`;
    if (error.code === "REVISION_CONFLICT") {
      en = "An activity changed on the server after it was loaded. Refresh and try again.";
      fa = "یکی از فعالیت‌ها پس از بارگذاری در سرور تغییر کرده است. به‌روزرسانی کنید و دوباره تلاش کنید.";
    } else if (error.code === "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES") {
      const parts = [
        ["baseline", "خط مبنا"], ["issue", "مسئله"], ["expense", "هزینه"],
      ] as const;
      const found = parts
        .map(([key, label]) => [count(`blocking_${key}`), label] as const)
        .filter(([value]) => value > 0)
        .map(([value, label]) => `${value} ${label}`);
      en = `Delete is blocked: ${found.join(", ") || "dependent records"} still reference these activities. Remove those references first.`;
      fa = `حذف مسدود است: ${found.join("، ") || "رکوردهای وابسته"} همچنان به این فعالیت‌ها ارجاع می‌دهند. ابتدا آن ارجاع‌ها را بردارید.`;
    } else if (error.code.startsWith("AUTHORIZATION")) {
      en = "Your session is not allowed to change this project.";
      fa = "نشست شما مجاز به تغییر این پروژه نیست.";
    } else if (error.code.startsWith("IDEMPOTENCY")) {
      en = "This operation was already submitted. Refresh before trying again.";
      fa = "این عملیات پیش‌تر ارسال شده است. پیش از تلاش دوباره به‌روزرسانی کنید.";
    } else if (error.code === "P6_ACTIVITY_TARGET_WBS_REQUIRED" || error.code === "P6_ACTIVITY_TARGET_WBS_NOT_FOUND") {
      en = "Select a valid WBS element before pasting a cut activity.";
      fa = "پیش از چسباندن فعالیت برش‌خورده، یک عنصر WBS معتبر انتخاب کنید.";
    } else if (error.code.startsWith("P6_ACTIVITY_COPY_PROGRESS_DEMAND_UNSUPPORTED")) {
      en = "This copied activity carries progressed resource demand that cannot be re-spread without re-planning it. Copy is refused so the new activity is not left unschedulable.";
      fa = "فعالیت کپی‌شده تقاضای منبع دارای پیشرفت دارد که بدون بازبرنامه‌ریزی قابل بازتوزیع نیست. برای اینکه فعالیت جدید غیرقابل‌زمان‌بندی نماند، کپی رد شد.";
    }
    activityOperationNotice(activityOperationMessage(en, fa), "error");
  };
  const projectWbsPath = (wbsId?: string): string =>
    `/api/projects/${encodeURIComponent(state.context.project_id)}/p6/wbs${wbsId ? `/${encodeURIComponent(wbsId)}` : ""}`;
  let refreshAIProposals: (() => Promise<void>) | undefined;
  mountAIAssistantChatPanel(
    appShell,
    aiTransport,
    state.context,
    state.locale,
    () => { if (refreshAIProposals) void refreshAIProposals(); },
  );
  refreshAIProposals = mountAIActionPanel(
    appShell, aiTransport, state.context, state.locale,
    {
      // Execution writes through the authoritative API; the grid and Gantt must
      // show that persisted result instead of leaving the pre-execution view.
      onExecuted: async () => { await refreshWorkspaceAfterWbsMutation(null); },
    },
  );

  const layoutHistory = state.p6Layout ? getLayoutHistory(state.context, state.p6Layout) : null;
  const historyView = state.p6Layout && layoutHistory
    ? {
        canUndo: layoutHistory.undo.length > 0 || state.p6Layout.revision > 0,
        canRedo: layoutHistory.redo.length > 0,
        noticeKey: layoutHistory.noticeKey,
        revisions: layoutHistory.revisions?.map((revision) => ({
          revision: revision.revision,
          columnCount: revision.columns.length,
        })),
      }
    : undefined;

  const activateWindow = (menu: WorkspaceMenuKey): void => {
    rememberWorkspaceMenu(menu);
    rememberOpenWindows(openWorkspaceWindow(getOpenWindows(), menu));
    // Switching windows keeps typed-but-unsubmitted values in this window.
    renderAppPreservingDrafts(
      container,
      menu === state.activeMenu ? state : { ...state, activeMenu: menu },
      persistence,
    );
  };

  /**
   * A project switch discards the whole rendered project context, so typed but
   * unsubmitted values are protected by an explicit confirmation. The server
   * still authorizes the transition: a denial surfaces as the bootstrap error.
   */
  const confirmProjectDiscard = (english: string, persian: string): boolean => {
    if (!workspaceHasPendingEdits(container)) return true;
    const prompt = translateWorkspaceUiText(state.locale, english, persian);
    return typeof window.confirm === "function" ? window.confirm(prompt) : true;
  };

  const switchProjectTab = (projectId: string, openMenu?: WorkspaceMenuKey): void => {
    const bootstrap = currentBootstrap;
    if (!bootstrap || projectId === state.context.project_id) return;
    if (!confirmProjectDiscard(
      "This project has unsaved changes. Discard them and switch projects?",
      "این پروژه تغییرات ذخیره‌نشده دارد. آن‌ها را دور بریزیم و پروژه عوض شود؟",
    )) return;
    if (openMenu) {
      // Version 26 opens a project on its Activities window. The target
      // project owns the window set, so add the destination there rather than
      // to the outgoing project's preference.
      const targetWindows = openWorkspaceWindow(
        readProjectWorkspaceWindows(projectId, undefined, DEFAULT_OPEN_WINDOWS),
        openMenu,
      );
      rememberProjectWorkspaceWindows(projectId, targetWindows);
      rememberWorkspaceMenu(openMenu);
    }
    void bootstrap.selectProject(projectId, state.locale).then((next) => {
      if (next && currentBootstrap === bootstrap) {
        renderBootstrapState(container, next, bootstrap, state.locale);
      }
    });
  };

  const closeProjectTab = (projectId: string): void => {
    const bootstrap = currentBootstrap;
    if (!bootstrap) return;
    const tabs = bootstrap.projectTabs();
    // The last project tab cannot close: the workspace always has one context.
    if (tabs.open.length <= 1) return;
    if (projectId === state.context.project_id && !confirmProjectDiscard(
      "This project has unsaved changes. Discard them and close the project tab?",
      "این پروژه تغییرات ذخیره‌نشده دارد. آن‌ها را دور بریزیم و زبانه بسته شود؟",
    )) return;
    void bootstrap.closeProject(projectId, state.locale).then((next) => {
      if (currentBootstrap !== bootstrap) return;
      if (next) {
        // The project being worked on closed, so Auto-Reorganization is switched back on. Closing an
        // inactive tab below leaves the switch alone, because the working project is still open.
        autoReorg.resetAll();
        renderBootstrapState(container, next, bootstrap, state.locale);
        // Help's disable rules read the projects that are open (23048, 23089-23091), so a closed tab
        // changes the served Tools rows even when the open project stays the same.
        void loadActiveExternalApplications(container, state.context);
        return;
      }
      // Closing an inactive tab only changes the strip; the open context stays.
      renderApp(container, state, persistence);
      void loadActiveExternalApplications(container, state.context);
    });
  };

  const projectTabsForShell = (): { id: string; name: string; active: boolean }[] => {
    const bootstrap = currentBootstrap;
    const tabs = bootstrap?.projectTabs();
    if (!bootstrap || !tabs?.open.length) return [];
    const projects = bootstrap.openableProjects();
    return tabs.open.map((id) => ({
      id,
      name: projects.find((project) => project.project_id === id)?.name || activeProjectLabel(id),
      active: id === state.context.project_id,
    }));
  };

  /**
   * File > Recent Projects (Help v26 Alt+F, J). The register is a browser-local
   * preference written when the server confirms an open; the names come from the
   * live project list and the ids are re-checked against it, so a project the user
   * can no longer open never appears. Choosing a row calls onProjectTabOpen, the
   * same canonical switch the project tab strip performs.
   */
  const recentProjectsForShell = (): { id: string; name: string }[] => {
    const bootstrap = currentBootstrap;
    const userId = activeWorkspaceUserId;
    if (!bootstrap || !userId) return [];
    const projects = bootstrap.openableProjects();
    return readRecentProjects(userId, projects.map((project) => project.project_id))
      .map((id) => ({
        id,
        name: projects.find((project) => project.project_id === id)?.name || activeProjectLabel(id),
      }));
  };

  /**
   * The Welcome dialog's "Open Existing" list. Help narrows it to the selected portfolio
   * (engineering:37571-37573), and the portfolio contract carries the project ids the server counted,
   * so the rows are the register's own ids intersected with the projects this session can actually
   * open — no name or id is typed here, and a portfolio that was never read lists every openable
   * project rather than none, because All is the contract's own default.
   */
  const welcomeProjectsForShell = (): { id: string; name: string }[] => {
    const bootstrap = currentBootstrap;
    if (!bootstrap) return [];
    const selection = portfolioState?.selection ?? null;
    const scoped = selection
      ? selection.portfolios.find((option) => option.key === selection.current)?.projectIds ?? null
      : null;
    return bootstrap
      .openableProjects()
      .filter((project) => (scoped === null ? true : scoped.includes(project.project_id)))
      .map((project) => ({ id: project.project_id, name: project.name }));
  };

  /** Tabs keep the user's order in memory and in the per-browser preference. */
  const reorderDesktopWindows = (open: readonly WorkspaceMenuKey[]): void => {
    const next = [...open];
    // rememberOpenWindows is the single write path for the window set: it keeps the
    // shared preference and the per-project snapshot together, so the arrangement a
    // drag or Ctrl+Shift+Arrow produced is the one the next load restores.
    rememberOpenWindows(next);
    rememberWorkspaceWindowOrder(next);
    renderAppPreservingDrafts(container, state, persistence);
  };

  const closeDesktopWindow = (menu: WorkspaceMenuKey): void => {
    // Closing the window that holds unsaved work asks before discarding it.
    // There is no generic save path for half-typed forms, so the prompt never
    // offers a Save action it could not actually perform.
    if (menu === state.activeMenu && workspaceHasPendingEdits(container)) {
      const prompt = translateWorkspaceUiText(
        state.locale,
        "This window has unsaved changes. Discard them and close it?",
        "این پنجره تغییرات ذخیره‌نشده دارد. آن‌ها را دور بریزیم و پنجره بسته شود؟",
      );
      if (!window.confirm(prompt)) return;
    }
    const result = closeWorkspaceWindow(getOpenWindows(), menu, state.activeMenu);
    rememberOpenWindows(result.open);
    if (result.active !== state.activeMenu) rememberWorkspaceMenu(result.active);
    renderApp(
      container,
      result.active === state.activeMenu ? state : { ...state, activeMenu: result.active },
      persistence,
    );
    // Closing the window that owned an unsaved overlay must discard the
    // overlay too; otherwise it would keep marking the next active tab dirty.
    if (menu === state.activeMenu) {
      container.querySelector<HTMLElement>("[data-project-settings-panel]")?.remove();
      syncWindowDirtyIndicator(container);
    }
  };

  /**
   * The activity ids in the order the table shows them, with the Activity
   * Filter, quick search, sort and grouping applied. Select All and Find Next are
   * scoped to this list rather than to the painted rows, so a collapsed branch
   * never changes what a command considers reachable.
   */
  const visibleActivityIds = (): string[] => {
    const filterApplication = applyActivityFilterState(
      state.activities,
      visualPreferences.presentation.filters,
      state.wbsNodes,
      createActivityFilterDateContext(state.activities, projectDataDate),
    );
    return applyAutoReorg(
      autoReorg,
      "schedule",
      filterAndSortActivities(
        filterApplication.activities,
        state.activityFilter,
        state.activitySort,
        state.activityGroupBy,
        state.wbsNodes,
        state.activitySortLevels,
        state.activityGroupLevels,
      ),
      (activity) => activity.id,
    ).map((activity) => activity.id);
  };

  /**
   * The body of one window. `data-workspace-menu` carries every window a pane belongs to, so the
   * pane that names a single key is the window itself while a multi-key pane (the Details rail, the
   * WBS drawer) is shared chrome. Tie-breaks fall to document order, which is the outer section.
   */
  const findPaneForWindow = (menu: WorkspaceMenuKey): Element | null => {
    // WS-011 — a tiled pane rewrites the root's window switch to its own group attribute, because inside
    // a group the pane IS the window and the root's active menu belongs to a different one. Find and the
    // reveal paths still have to reach that body, so both spellings are searched.
    const panes = [...container.querySelectorAll(
      `[data-workspace-menu~="${menu}"],[data-tabgroup-menu~="${menu}"]`,
    )];
    const keys = (pane: Element): number => (pane.getAttribute("data-workspace-menu") ?? pane.getAttribute("data-tabgroup-menu") ?? "")
      .split(/\s+/).filter(Boolean).length;
    return panes.sort((left, right) => keys(left) - keys(right))[0] ?? null;
  };

  /**
   * Help v26 pages.txt:3011-3015: Find searches "a value you specify in the active window", and the
   * Toolbars table gives that row the window column `All` — so the hit set is built from the window
   * the user is standing in, not from a fixed table. Two row sources, measured on the local preview
   * 2026-12-11 (`probe-find-dom.mjs`): the Activities grid paints 14 of the 560 demo rows, so a DOM
   * scan there would silently miss rows and schedule/WBS hits come from the model the grid renders;
   * a register window stamps its own rows with a marker, so there the search reads the text shown.
   * Schedule hits follow the same filter/sort/group order the grid lays out, because Find searches
   * what the window displays.
   */
  const collectFindHits = (menu: WorkspaceMenuKey, criteria: FindCriteria): FindHit[] => {
    if (menu === "schedule") {
      const order = new Map(visibleActivityIds().map((id, index) => [id, index]));
      const rows = state.activities
        .filter((activity) => order.has(activity.id))
        .sort((left, right) => (order.get(left.id) ?? 0) - (order.get(right.id) ?? 0));
      return activityFindHits(rows, state.columns, criteria, state.locale);
    }
    if (menu === "wbs") return wbsFindHits(state.wbsNodes, criteria);
    const pane = findPaneForWindow(menu);
    return pane ? elementFindHits(findWindowRows(pane, menu), criteria) : [];
  };

  /**
   * The activity table paints only the rows whose WBS band is expanded — `workspace-view.ts:3410`
   * reads the same collapse store the band toggles write — so a hit that lives in a collapsed branch
   * would be selected and stay invisible. Help's Find Next walks *occurrences the user can step to*,
   * so revealing one first opens the band it sits in and every band above it.
   */
  const expandBandsForActivity = (activityId: string): void => {
    const collapsed = [...getCollapsedWbsIds(state.context.project_id)];
    if (!collapsed.length) return;
    const activity = state.activities.find((entry) => entry.id === activityId);
    if (!activity) return;
    // The node plus every ancestor, from the same helper "Collapse To…" uses, so the reveal cannot
    // drift from the way the register itself decides a branch is open.
    const chain = wbsPathIds(activity.wbsId, state.wbsNodes);
    if (collapsed.every((id) => !chain.has(id))) return;
    setCollapsedWbsIds(state.context.project_id, collapsed.filter((id) => !chain.has(id)));
  };

  /**
   * Selects the row a hit names, through the same paths a click would take: the activity table is
   * re-rendered with the row selected and refocused, the WBS register runs `selectWbs`, and a
   * register row is re-resolved in the live DOM (rows can shift as data reloads) and clicked so the
   * window's own selection handler runs.
   */
  const revealFindHit = (menu: WorkspaceMenuKey, hit: FindHit): void => {
    // Each paint installs its own closures over the state it rendered, so the `state` this function
    // captured is the state as of *that* paint. A jump from the Issue Navigator renders once to
    // activate the destination window and then calls here; rebuilding from the captured state would
    // paint the selection onto the previous window and undo the switch it just made. The last
    // rendered state is the one that carries the active window, and the row ids a hit names come
    // from the same model, so it is also the right source for the membership check below.
    const base = currentWorkspaceState ?? state;
    if (hit.key.startsWith("activity:")) {
      const activityId = hit.key.slice("activity:".length);
      // selectActivity throws on an id the model no longer has; a hit gathered moments ago can still be
      // stale if the schedule reloaded, and a stale Find must do nothing rather than break the shell.
      if (!base.activities.some((activity) => activity.id === activityId)) return;
      pendingDesktopFocusSelector = `#cp-activity-grid tbody tr[data-activity-id="${activityId}"]`;
      expandBandsForActivity(activityId);
      renderApp(container, selectActivity(base, activityId), persistence);
      focusActivityRow(container, activityId);
      return;
    }
    if (hit.key.startsWith("wbs:")) {
      const wbsId = hit.key.slice("wbs:".length);
      pendingDesktopFocusSelector = `[data-wbs-id="${wbsId}"]`;
      renderApp(container, selectWbs(base, wbsId), persistence);
      return;
    }
    if (!hit.key.startsWith("row:")) return;
    const index = Number(hit.key.slice("row:".length));
    const pane = findPaneForWindow(menu);
    const row = pane ? findWindowRows(pane, menu)[index] : undefined;
    if (!(row instanceof HTMLElement)) return;
    row.scrollIntoView({ block: "nearest", inline: "nearest" });
    row.click();
    row.focus?.({ preventScroll: true });
  };

  /** Help's Find dialog box, opened for whichever window is active (pages.txt:5056 Edit > Find). */
  const openFindDialog = (): void => {
    const menu = state.activeMenu;
    mountWorkspaceFindDialog({
      window: menu,
      windowTitle: translateWorkspaceUiText(state.locale, WINDOW_TITLES[menu].en, WINDOW_TITLES[menu].fa),
      locale: state.locale,
      // The activity table already holds a search string; Help's Replace starts from the text the
      // Find box has, so Find starts from the text the window has.
      seedValue: menu === "schedule" ? state.activityFilter : "",
      collectHits: (criteria) => collectFindHits(menu, criteria),
      revealHit: (hit) => revealFindHit(menu, hit),
    });
  };

  const runDesktopCommand = (command: DesktopCommand): void => {
    // Toolbar family visibility: hiding a family never disables its commands,
    // so the same entries remain reachable from the menus and the shortcuts.
    if (command.startsWith("view.toolbar-")) {
      const group = command.slice("view.toolbar-".length);
      if (activeWorkspaceUserId && isWorkspaceToolbarGroup(group)) {
        const hidden = readHiddenToolbarGroups(activeWorkspaceUserId);
        rememberHiddenToolbarGroups(activeWorkspaceUserId, toggleToolbarGroup(hidden, group));
        renderAppPreservingDrafts(container, state, persistence);
      }
      return;
    }
    // CB-64: View > Toolbars lists Help's toolbars, and Help's toolbars are the rails. The row therefore writes the
    // same `visible` flag the rail markup and the Customize dialog read (workspace-toolbar-config.ts:314), the one
    // document the rail menu's own family toggle already uses (workspace-toolbar-view.ts:621). Hiding a toolbar
    // never removes its commands: they stay on the menus, in the command palette and on the other rail.
    if (command.startsWith("view.rail-toolbar-")) {
      const familyId = command.slice("view.rail-toolbar-".length);
      if (activeWorkspaceUserId && familyId) {
        const key = toolbarWorkspaceKey(state.context.project_id);
        const cfg = readToolbarConfig(activeWorkspaceUserId, key);
        const family = findToolbarFamily(cfg, familyId);
        if (!family) return;
        writeToolbarConfig(activeWorkspaceUserId, key, setFamilyVisible(cfg, familyId, !family.visible));
        renderAppPreservingDrafts(container, state, persistence);
      }
      return;
    }
    // "To show or hide multiple toolbars: Choose View, Toolbars, Customize" (pages.txt:2347-2348).
    if (command === "view.toolbars-customize") {
      openToolbarCustomizeFromMenu();
      return;
    }
    // "To reset all toolbars and menus, choose View, Reset All Toolbars" (pages.txt:2296). Same document, same
    // function as the rail menu's entry, so CB-62a's rule about what a reset may touch holds on either path.
    if (command === "view.reset-all-toolbars") {
      if (activeWorkspaceUserId) {
        const key = toolbarWorkspaceKey(state.context.project_id);
        writeToolbarConfig(activeWorkspaceUserId, key, resetAllToolbars(readToolbarConfig(activeWorkspaceUserId, key)));
        renderAppPreservingDrafts(container, state, persistence);
      }
      return;
    }
    // CB-61: View > Lock All Toolbars toggles the same flag the rail menu's Lock/Unlock entry writes
    // (`workspace-toolbar-view.ts:363`); the rails themselves refuse every drag while it is set
    // (`workspace-toolbar-view.ts:949`, :1141, :1243, :1249). Help pages.txt:2452 makes the second
    // invocation the unlock, so this is a toggle rather than a pair of commands.
    if (command === "view.lock-all-toolbars") {
      if (activeWorkspaceUserId) {
        const key = toolbarWorkspaceKey(state.context.project_id);
        const cfg = readToolbarConfig(activeWorkspaceUserId, key);
        writeToolbarConfig(activeWorkspaceUserId, key, setToolbarsLocked(cfg, !cfg.locked));
        renderAppPreservingDrafts(container, state, persistence);
      }
      return;
    }

    // Tools > Summarize's fly-out commands (Alt-T, Z, O and Alt-T, Z, A) name the project
    // set the roll-up addresses, so they open that same dialog with the scope already
    // chosen. The generic router below cannot see them: it would read the whole dotted
    // command as a dialog name and open nothing.
    const summarizeScope = summarizeScopeOfCommand(command);
    if (summarizeScope) {
      const shown = desktopHost.querySelector<HTMLElement>(
        'dialog[data-desktop-dialog="summarize"][open]',
      );
      if (shown) {
        // Alt-T, Z, O / A arrives while the dialog is already showing the register, and the
        // letter changes only which projects the run addresses. Re-running openSummarize here
        // would re-read the catalogue and, on the way, let the dialog's own dismissal handler
        // write the values the closing DOM still held back over the choice the key just made -
        // the scope stayed where it was. Move the live draft instead, through the same action
        // the scope control fires, so the key path and the pointer path cannot drift.
        void applySummarize("scope", { draft: { ...currentSummarizeState().draft, scope: summarizeScope } });
        return;
      }
      void openSummarize(summarizeScope);
      return;
    }
    // The right tool rail lives outside the desktop host, so its dialog
    // commands never pass through the shell's own click router. Open the same
    // dialog the menu-bar entry opens instead of dropping the command.
    if (command.startsWith("dialog.")) {
      openDesktopDialog(desktopHost, command.slice("dialog.".length) as Parameters<typeof openDesktopDialog>[1]);
      return;
    }
    switch (command) {
      case "workspace.refresh":
        // Re-read the authoritative project from the server instead of
        // re-rendering whatever is already in memory.
        // Help's second Note: refreshing reorganizes the data whether or not
        // Disable Auto-Reorganization is on (engineering pages.txt:24299-24301).
        autoReorg.reorganize();
        void (async () => {
          if (!currentBootstrap) return;
          const next = await currentBootstrap.start(state.context.project_id, state.locale);
          if (next) renderBootstrapState(container, next, currentBootstrap, state.locale);
        })();
        return;
      case "forms.open":
        openFormsSurface(container, state);
        return;
      case "workbench.open": {
        // The AI Workbench is the same project scope in a dedicated shell;
        // the command never leaves the authenticated Engineering document.
        const target = new URL("/ai-workbench", window.location.origin);
        target.searchParams.set("project", state.context.project_id);
        target.searchParams.set("lang", state.locale);
        window.location.assign(target.pathname + target.search);
        return;
      }
      case "project.settings":
        openProjectSettings(container, state, persistence);
        return;
      case "project.set-default": {
        // Help p.68 Project > Set Default Project. P6 keeps this in the user's own
        // profile; the platform has no server field for a session default, so the
        // choice is written to the browser-local, per-user register and bootstrap
        // still re-validates it against the projects this session may open. Setting
        // a project as default touches no project record and no other user's data.
        if (!activeWorkspaceUserId) return;
        writeDefaultProject(activeWorkspaceUserId, state.context.project_id);
        renderAppPreservingDrafts(container, state, persistence);
        return;
      }
      case "project.close":
        // "If you close the project you are working on … Auto-Reorganization will automatically be
        // switched on again" (engineering pages.txt:24292-24293).
        autoReorg.resetAll();
        closeDesktopWindow(state.activeMenu);
        return;
      case "project.close-all": {
        // Help v26 File > Close All closes every open project and the windows
        // that display project data. Confirm the pending edits once, then clear
        // the browser-local tab register and return to the session-authorized
        // project list; no project record or server session is changed.
        if (workspaceHasPendingEdits(container)) {
          const prompt = translateWorkspaceUiText(
            state.locale,
            "This workspace has unsaved changes. Close all projects and discard them?",
            "این محیط کار تغییرات ذخیره‌نشده دارد. همهٔ پروژه‌ها بسته و تغییرات دور ریخته شوند؟",
          );
          if (!window.confirm(prompt)) return;
        }
        // Close All closes the project being worked on, so the switch returns to Help's default.
        autoReorg.resetAll();
        const bootstrap = currentBootstrap;
        if (!bootstrap) return;
        if (activeWorkspaceUserId) rememberWorkspaceProject(activeWorkspaceUserId, null);
        try {
          const url = new URL(window.location.href);
          url.searchParams.delete("project");
          const nextHref = url.pathname + url.search + url.hash;
          const currentHref = window.location.pathname + window.location.search + window.location.hash;
          if (nextHref !== currentHref) window.history.replaceState(null, "", nextHref);
        } catch {
          // History may be unavailable in a sandboxed frame; the picker state
          // below still replaces the workspace.
        }
        void bootstrap.closeAllProjects().then((next) => {
          if (currentBootstrap !== bootstrap) return;
          renderBootstrapState(container, next, bootstrap, state.locale);
        });
        return;
      }
      case "file.exit":
        // Help v26 (p.43, Using Hot Keys) binds Alt+F, X to File > Exit. A browser
        // module cannot close the application, so Exit runs the one exit path this
        // shell already has: goWorkspaceHome, which asks about unsaved edits, drops
        // fullscreen and returns to the product home. Session and project data stay
        // untouched, exactly like the Home control.
        goWorkspaceHome();
        return;
      case "project.interchange":
        pendingDesktopFocusSelector = "#cp-interchange";
        activateWindow("project");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      case "file.check-out":
      case "file.check-in": {
        // Help v26 File > Check Out "Starts the Check Out wizard. Use the Check Out wizard to check
        // out any open project" (pages.txt:2849-2852) and File > Check In "…check in open projects
        // you currently have checked out" (pages.txt:2832-2837). Both open the Ch.13 wizard on the
        // procedure the menu row names, and the wizard reads its windows, its selectable projects and
        // its Finish gate from the served p6-remote-exchange.v1 session rather than from this shell.
        // The two inputs Finish needs come from the workspace's own state: the activities are the
        // rows the interchange API exports (Ch.13's XML target is that same document), and the
        // baseline names are the project's stored baselines, read before the dialog mounts because
        // p.3 offers them as a selection rather than a free-text guess. A Finish writes the register's
        // lease through ProjectLifecycleAPI, so the workspace is re-read on apply and on close, the
        // same way the other write dialogs do it.
        const procedure: RemoteExchangeProcedure =
          command === "file.check-out" ? "check-out-xml" : "check-in-xml";
        const transport = new FetchApiTransport(window.location.origin);
        void (async () => {
          const listed = await loadBaselines(transport, state.context);
          mountWorkspaceRemoteExchangeDialog({
            transport,
            context: state.context,
            locale: state.locale,
            canRecord: canWriteProject(activeWorkspaceRoles),
            projects: currentBootstrap?.openableProjects() ?? [],
            activities: state.activities.map((activity) => ({ id: activity.id, name: activity.name })),
            baselines: listed.ok ? listed.data.map((baseline) => baseline.name) : [],
            initialProcedure: procedure,
            onApplied: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
            onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
          });
        })();
        return;
      }
      case "file.print":
        // Help's Print Preview prints what the Page Setup dialog authored, including the bands, so
        // the print-dated subject is resolved at the moment the sheet comes out.
        refreshPrintedBandDate();
        window.print();
        return;
      case "help.documentation":
        // Help v26 documents Help > Local Help. This build serves the product's own
        // documentation for every interface language, so the row opens that page in
        // a tab instead of unloading the workspace the user is working in.
        window.open(documentationHref(state.locale), "_blank", "noopener,noreferrer");
        return;
      case "edit.undo":
        void undoLayout();
        return;
      case "edit.redo":
        void redoLayout();
        return;
      case "edit.find-next": {
        // Help v26 pages.txt:3026-3029 and 5070-5073: Find Next "Finds the next occurrence of the
        // search criteria you previously entered in the Find dialog box", bound to F3 and Alt+E, N.
        // The remembered criteria wrap through workspace-find.ts, so the step works with the dialog
        // closed. When this window has no remembered Find — or its rows no longer match — Help's
        // Find dialog box is the honest answer, and that is what the command opens.
        if (repeatWorkspaceFind(state.activeMenu)) return;
        openFindDialog();
        return;
      }
      case "edit.find":
        // Help's window column for Find is `All` and the sentence says "the active window", so the
        // dialog searches whichever window the user is standing in. The command no longer moves the
        // operator to the Activities table to search there.
        openFindDialog();
        return;
      case "edit.replace": {
        // Help v26 pages.txt:3030-3032: Replace takes the text found in the search results and
        // writes new text. The search box's current text is the starting point, and the writes go
        // through the global-change engine's preview/apply pair so a replace is previewed,
        // revision-checked and audited exactly like a statement the register drives.
        mountWorkspaceReplaceDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          findText: state.activityFilter,
          canWrite: canWriteProject(activeWorkspaceRoles),
          onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
        });
        return;
      }
      case "tools.activity-codes": {
        // Help's right-rail "Activity Codes" dictionary. CUBI reads the code
        // dictionary through the project code service and shows it in the
        // Details pane, so the command selects that tab and moves focus into it
        // instead of standing on a placeholder target.
        const tab = container.querySelector<HTMLElement>('[data-detail-tab="codes"]');
        if (!tab) return;
        tab.click();
        tab.focus();
        tab.scrollIntoView({ block: "nearest" });
        return;
      }
      case "admin.dictionaries":
        // Organization opens the project's dictionary tab directly instead of
        // dropping the user on an unrelated administration page.
        pendingAdminTab = "dictionaries";
        activateWindow("administration");
        return;
      case "admin.udfs":
        // Help's Enterprise > User Defined Fields surface. The Administration
        // window owns the definition editor, so the command selects that tab.
        pendingAdminTab = "udfs";
        activateWindow("administration");
        return;
      case "admin.users":
        // Help's Admin > Users window (G57530-01 pp. 73-76) is the account dialog,
        // which CUBI ships as a tab of the Administration window.
        pendingAdminTab = "users";
        activateWindow("administration");
        return;
      case "admin.security":
        // Help's Admin > Security Profiles window (G57530-01 pp. 76-78) is the
        // profile dialog, which CUBI ships as a tab of the Administration window.
        pendingAdminTab = "security";
        activateWindow("administration");
        return;
      case "admin.preferences":
      case "admin.permissions":
      case "admin.categories":
      case "admin.currencies":
      case "admin.periods":
      case "admin.audit": {
        // Help's Admin menu names several surfaces. CUBI keeps one
        // Administration page with one tab per surface, so each command selects
        // its tab instead of opening the page on whatever tab the user left
        // behind. The menu row, the toolbar icon and the hot key all dispatch
        // this one command.
        const tab = command === "admin.permissions"
          ? "matrix"
          : command === "admin.categories"
            ? "dictionaries"
            : command === "admin.currencies"
              ? "currencies"
              : command === "admin.periods"
                ? "periods"
                : command === "admin.audit"
                  ? "audit"
                  : "preferences";
        pendingAdminTab = tab;
        activateWindow("administration");
        return;
      }
      case "edit.export-excel": {
        // The workbook is rendered by the authoritative exchange service from
        // persisted activity facts and verified against the response digest
        // before the browser offers it. No grid value is assembled locally.
        void (async () => {
          const result = await downloadActivityWorkbook(aiTransport, state.context);
          if (!result.ok) {
            reportActivityExportNotice(
              translateWorkspaceUiText(state.locale, `Excel export failed (${result.error.code}).`, `خروجی اکسل ناموفق بود (${result.error.code}).`),
              "error",
            );
            return;
          }
          saveWorkbookDownload(result.data);
          const verified = result.data.sha256
            ? translateWorkspaceUiText(state.locale, "digest verified", "هش تأیید شد")
            : translateWorkspaceUiText(state.locale, "digest header missing", "سرآیند هش موجود نیست");
          reportActivityExportNotice(
            translateWorkspaceUiText(
              state.locale,
              `${result.data.filename} · ${result.data.byteSize} bytes · ${verified}`,
              `${result.data.filename} · ${result.data.byteSize} بایت · ${verified}`,
            ),
            "ok",
          );
        })();
        return;
      }
      case "edit.group-wbs":
        if (state.activityGroupBy !== "wbs") {
          renderApp(container, setActivityGroupBy(state, "wbs"), persistence);
        }
        return;
      case "edit.sort-toggle":
        renderApp(container, toggleActivitySortDirection(state), persistence);
        return;
      case "edit.select-all": {
        // Select All is a scope contract, not a DOM query. It selects every
        // activity in the current Activity Filter + quick-search scope, which
        // is the whole allowed project when neither is active. Collapsed and
        // grouped rows are part of that scope even though they are not painted,
        // so collapsing a branch never silently narrows a selection.
        const visible = visibleActivityIds();
        if (!visible.length) return;
        const currentPrimary = state.selectedActivityId;
        const primary = currentPrimary && visible.includes(currentPrimary) ? currentPrimary : visible[0] ?? null;
        pendingDesktopFocusSelector = "#cp-activity-grid tbody tr[data-activity-id]";
        renderApp(container, {
          ...state,
          selectedActivityId: primary,
          selectedActivityIds: visible,
          selectionAnchorId: visible[0] ?? null,
        }, persistence);
        return;
      }
      case "edit.cut":
      case "edit.copy": {
        // The clipboard stores activity ids, not rows. Cutting marks the ids
        // for a server-side move; copying marks them for a server-side copy
        // that re-reads the authoritative records under PROJECT_WRITE.
        const ids = selectedActivityIdList(state);
        if (!ids.length) return;
        const mode = command === "edit.cut" ? "cut" : "copy";
        // A new clipboard operation explicitly abandons any earlier paste whose
        // outcome was still uncertain; the old key must not be reused for a
        // different selection.
        activityOperationJournal.cancel();
        activityClipboard = { mode, projectId: state.context.project_id, activityIds: [...ids] };
        // Help's second Note: cutting and copying reorganize the window even while
        // Disable Auto-Reorganization is on (engineering pages.txt:24299-24301).
        autoReorg.reorganize(state.activeMenu);
        renderApp(container, state, persistence);
        const count = ids.length;
        activityOperationNotice(
          activityOperationMessage(
            mode === "cut"
              ? `${count} activit${count === 1 ? "y" : "ies"} cut. Select a WBS element, then Paste to move them.`
              : `${count} activit${count === 1 ? "y" : "ies"} copied. Select a WBS element, then Paste to create copies there.`,
            mode === "cut"
              ? `${count} فعالیت برش خورد. یک عنصر WBS انتخاب کنید و سپس بچسبانید تا منتقل شوند.`
              : `${count} فعالیت کپی شد. یک عنصر WBS انتخاب کنید و سپس بچسبانید تا کپی‌ها آنجا ساخته شوند.`,
          ),
          "ok",
        );
        return;
      }
      case "edit.paste": {
        const clip = activityClipboard;
        if (!clip || clip.projectId !== state.context.project_id || !clip.activityIds.length) return;
        const targetWbsId = state.selectedWbsId;
        if (clip.mode === "cut" && !targetWbsId) {
          activityOperationNotice(
            activityOperationMessage(
              "Select a WBS element before pasting cut activities; the move needs a target breakdown element.",
              "پیش از چسباندن فعالیت‌های برش‌خورده یک عنصر WBS انتخاب کنید؛ انتقال به عنصر مقصد نیاز دارد.",
            ),
            "error",
          );
          return;
        }
        void (async () => {
          try {
            const response = await postActivityOperation(
              clip.mode === "copy" ? "copy" : "move",
              clip.activityIds,
              { targetWbsId },
            );
            if (!response.ok) {
              reportActivityOperationError(response.error);
              return;
            }
            const result = response.data;
            if (clip.mode === "cut") activityClipboard = null;
            // Help's second Note: pasting reorganizes the window even while Disable
            // Auto-Reorganization is on (engineering pages.txt:24299-24301). Only a paste that the server accepted
            // gets that far, so the release sits after the response check.
            autoReorg.reorganize(state.activeMenu);
            await refreshWorkspaceAfterWbsMutation(targetWbsId ?? null);
            const affected = clip.mode === "copy"
              ? (result.created ?? []).map((item) => item.activity_id)
              : (result.moved ?? []);
            if (affected.length && currentWorkspaceState) {
              // Re-select the rows the server actually created or moved so the
              // grid shows the persisted result instead of the old selection.
              const fresh = currentWorkspaceState;
              const present = affected.filter((id) => fresh.activities.some((activity) => activity.id === id));
              if (present.length) {
                renderApp(container, {
                  ...fresh,
                  selectedActivityId: present[0],
                  selectedActivityIds: present,
                  selectionAnchorId: present[0],
                }, persistence);
              }
            }
            const skipped = result.relationships_skipped?.length ?? 0;
            if (clip.mode === "copy") {
              const created = result.created?.length ?? 0;
              activityOperationNotice(
                activityOperationMessage(
                  `${created} activit${created === 1 ? "y" : "ies"} copied${skipped ? `; ${skipped} cross-selection relationship${skipped === 1 ? "" : "s"} skipped` : ""}${result.assignments_created ? `; ${result.assignments_created} assignment${result.assignments_created === 1 ? "" : "s"} copied` : ""}.`,
                  `${created} فعالیت کپی شد${skipped ? `؛ ${skipped} رابطهٔ بیرون از انتخاب نادیده گرفته شد` : ""}${result.assignments_created ? `؛ ${result.assignments_created} تخصیص کپی شد` : ""}.`,
                ),
                "ok",
              );
            } else {
              const moved = result.moved?.length ?? 0;
              const target = state.wbsNodes.find((node) => node.id === targetWbsId);
              const label = target ? `${target.localCode} ${target.name}` : String(targetWbsId ?? "");
              activityOperationNotice(
                activityOperationMessage(
                  `${moved} activit${moved === 1 ? "y" : "ies"} moved to ${label}.`,
                  `${moved} فعالیت به ${label} منتقل شد.`,
                ),
                "ok",
              );
            }
          } catch (error) {
            reportActivityOperationError({
              code: error instanceof Error ? error.message : "ACTIVITY_OPERATION_FAILED",
            });
          }
        })();
        return;
      }
      case "edit.delete": {
        const ids = selectedActivityIdList(state);
        if (!ids.length) return;
        const count = ids.length;
        const firstMessage = activityOperationMessage(
          `Delete ${count} activit${count === 1 ? "y" : "ies"}? Their relationships, assignments and steps are removed with them.`,
          `${count} فعالیت حذف شود؟ روابط، تخصیص‌ها و گام‌های آن‌ها نیز حذف می‌شوند.`,
        );
        if (typeof window.confirm === "function" && !window.confirm(firstMessage)) return;
        void (async () => {
          try {
            const response = await postActivityOperation("delete", ids);
            if (!response.ok) {
              if (response.error.code === "P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED") {
                // The server lists what cascades; the second confirmation is
                // explicit and the retry carries confirm_dependencies.
                const details = (response.error.details ?? {}) as Record<string, unknown>;
                const named = (key: string): number => {
                  const value = details[key];
                  return typeof value === "number" && Number.isFinite(value) ? value : 0;
                };
                const parts = [
                  [named("relationships"), "relationship", "رابطه"],
                  [named("assignments"), "assignment", "تخصیص"],
                  [named("steps"), "step", "گام"],
                  [named("constraints"), "constraint", "محدودیت"],
                  [named("calendar_assignments"), "calendar assignment", "تخصیص تقویم"],
                  [named("period_actuals"), "period actual", "مقدار دوره"],
                  [named("progress_events"), "progress event", "رویداد پیشرفت"],
                ].filter(([value]) => Number(value) > 0);
                const summary = parts
                  .map(([value, en]) => `${value} ${en}`)
                  .join(", ");
                const summaryFa = parts
                  .map(([value, , fa]) => `${value} ${fa}`)
                  .join("، ");
                const cascadeMessage = activityOperationMessage(
                  `These activities still own ${summary || "dependent records"}. Delete the activities and those records?`,
                  `این فعالیت‌ها همچنان ${summaryFa || "رکوردهای وابسته"} دارند. فعالیت‌ها و آن رکوردها حذف شوند؟`,
                );
                if (typeof window.confirm === "function" && !window.confirm(cascadeMessage)) {
                  activityOperationNotice(
                    activityOperationMessage("Deletion cancelled; nothing was changed.", "حذف لغو شد؛ چیزی تغییر نکرد."),
                    "ok",
                  );
                  return;
                }
                const confirmed = await postActivityOperation("delete", ids, { confirmDependencies: true });
                if (!confirmed.ok) {
                  reportActivityOperationError(confirmed.error);
                  return;
                }
                await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
                const deleted = confirmed.data.deleted?.length ?? count;
                activityOperationNotice(
                  activityOperationMessage(
                    `${deleted} activit${deleted === 1 ? "y" : "ies"} deleted with their dependent records.`,
                    `${deleted} فعالیت همراه با رکوردهای وابسته حذف شد.`,
                  ),
                  "ok",
                );
                return;
              }
              reportActivityOperationError(response.error);
              return;
            }
            await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
            const deleted = response.data.deleted?.length ?? count;
            activityOperationNotice(
              activityOperationMessage(
                `${deleted} activit${deleted === 1 ? "y" : "ies"} deleted.`,
                `${deleted} فعالیت حذف شد.`,
              ),
              "ok",
            );
          } catch (error) {
            reportActivityOperationError({
              code: error instanceof Error ? error.message : "ACTIVITY_OPERATION_FAILED",
            });
          }
        })();
        return;
      }
      case "edit.link": {
        const ids = selectedActivityIdList(state);
        if (!ids.length) return;
        // The relationship editor is the authoritative link surface. Pre-select
        // the pair the user already selected; the remaining fields and the
        // revision-checked write stay in that form.
        pendingDesktopAction = () => {
          const form = container.querySelector<HTMLFormElement>("[data-relationship-create-form]");
          if (!form) return;
          const predecessor = form.querySelector<HTMLSelectElement>('select[name="predecessor_id"]');
          const successor = form.querySelector<HTMLSelectElement>('select[name="successor_id"]');
          const fallback = state.activities.find((activity) => activity.id !== ids[0])?.id;
          if (predecessor) predecessor.value = ids[0] ?? "";
          if (successor) successor.value = ids[1] ?? fallback ?? ids[0] ?? "";
          form.querySelector<HTMLElement>('select[name="relationship_type"]')?.focus();
        };
        activateWindow("schedule");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      }
      case "edit.unlink": {
        const ids = new Set(selectedActivityIdList(state));
        if (ids.size < 2) return;
        const links = state.relationships.filter((relationship) =>
          ids.has(relationship.predecessorId) && ids.has(relationship.successorId),
        );
        if (!links.length) {
          // Nothing to delete: say so in the logic panel instead of leaving the
          // command silent.
          pendingDesktopAction = () => {
            const panel = container.querySelector<HTMLElement>("#cp-logic");
            if (!panel) return;
            let notice = panel.querySelector<HTMLElement>("[data-relationship-notice]");
            if (!notice) {
              notice = document.createElement("p");
              notice.dataset.relationshipNotice = "true";
              notice.setAttribute("role", "status");
              panel.prepend(notice);
            }
            notice.textContent = translateWorkspaceUiText(
              state.locale,
              "No relationship connects the selected activities.",
              "هیچ رابطه‌ای فعالیت‌های انتخاب‌شده را به هم متصل نمی‌کند.",
            );
          };
          activateWindow("schedule");
          openWorkspaceDrawer(container, "[data-tools-drawer]");
          return;
        }
        const message = translateWorkspaceUiText(
          state.locale,
          `Unlink ${links.length} relationship${links.length === 1 ? "" : "s"} between the selected activities?`,
          `${links.length} رابطه میان فعالیت‌های انتخاب‌شده قطع شود؟`,
        );
        if (typeof window.confirm === "function" && !window.confirm(message)) return;
        void (async () => {
          try {
            if (!aiTransport.delete) throw new Error("DELETE_TRANSPORT_UNAVAILABLE");
            for (const relationship of links) {
              const response = await aiTransport.delete<{ expected_revision: number }, unknown>(
                `/api/projects/${encodeURIComponent(state.context.project_id)}/p6/relationships/${encodeURIComponent(relationship.id)}`,
                { expected_revision: relationship.recordRevision },
                state.context,
              );
              if (!response.ok) throw new Error(response.error.code);
            }
            await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
          } catch (error) {
            reportRelationshipError(error);
          }
        })();
        return;
      }
      case "edit.dissolve": {
        // Help v26: Edit > Dissolve "Deletes the selected activity and joins its predecessor
        // and successor activities with a finish to start relationship"
        // (docs/reference/help/engineering-v26/pages.txt:2920-2926, chord Alt-E, O at :2077),
        // and it may only run on a row that has both halves (:11287-11288). The rule, the
        // rejoin it will perform and the request envelope live in
        // apps/web/src/activity-dissolve.ts; the server applies the same rules again
        // (src/construction_pm/activity_dissolve_api.py behind
        // src/construction_pm/http/dissolve_routes.py), so this handler states the plan and
        // never computes authority or a scope of its own.
        const activityId = state.selectedActivityId;
        const refusal = dissolveRefusal(activityId, state.relationships);
        if (!activityId || refusal) {
          activityOperationNotice(
            activityOperationMessage(
              refusal === "NO_PREDECESSOR"
                ? "Dissolve needs a predecessor and a successor; the selected activity has no predecessor."
                : refusal === "NO_SUCCESSOR"
                  ? "Dissolve needs a predecessor and a successor; the selected activity has no successor."
                  : "Select an activity that has both a predecessor and a successor first.",
              refusal === "NO_PREDECESSOR"
                ? "انحلال به پیشین و پسین نیاز دارد؛ فعالیت انتخاب‌شده پیشین ندارد."
                : refusal === "NO_SUCCESSOR"
                  ? "انحلال به پیشین و پسین نیاز دارد؛ فعالیت انتخاب‌شده پسین ندارد."
                  : "ابتدا فعالیتی را انتخاب کنید که هم پیشین و هم پسین دارد.",
            ),
            "error",
          );
          return;
        }
        // The account's Calculations choice decides the lag the rejoin carries
        // (pages.txt:29500-29503), read per press like the wizard boxes and the startup window. It
        // reaches both halves of the command - the plan the confirmation states and the request the
        // server acts on - so the preview can never promise a rejoin the write does not perform, and
        // unmarked it is exactly the zero-lag rejoin Help gives as the default (:11328-11331).
        const retainLag = retainLagForDissolve(currentUserPreferences());
        const plan = dissolvePlan(activityId, state.relationships, { retainLag });
        const rejoined = plan.created
          .map((link) => {
            if (link.lagValue === "0" || link.lagValue === "") return `${link.predecessorId} → ${link.successorId} (${link.type})`;
            // The arrow's own badge shortens the unit (apps/web/src/workspace-network.ts:159), and this
            // is the same claim printed somewhere else: the confirmation says `lag 3d`, not `3working-day`.
            const unit = link.lagUnit === "working-hour" ? "h" : "d";
            return `${link.predecessorId} → ${link.successorId} (${link.type}, lag ${link.lagValue}${unit})`;
          })
          .join(", ");
        const confirmMessage = activityOperationMessage(
          `Dissolve ${activityId}? The activity is deleted, its ${plan.removed.length} relationship${plan.removed.length === 1 ? "" : "s"} are removed, and ${rejoined || "no link"} is created in their place.${
            retainLag
              ? " Retain lag is marked on the Calculations tab of your User Preferences, so the lag of the predecessor and successor relationships is added together and carried onto the new relationship."
              : ""
          }`,
          `فعالیت ${activityId} منحل شود؟ این فعالیت حذف می‌شود، ${plan.removed.length} رابطهٔ آن برداشته می‌شود و در جای آن ${rejoined || "هیچ پیوندی"} ساخته می‌شود.${
            retainLag
              ? " «حفظ تأخیر» در زبانهٔ محاسباتِ ترجیحات کاربری علامت خورده است، پس تأخیر رابطهٔ پیشین و پسین با هم جمع و به رابطهٔ تازه منتقل می‌شود."
              : ""
          }`,
        );
        if (typeof window.confirm === "function" && !window.confirm(confirmMessage)) return;
        void (async () => {
          try {
            const revisions = await loadActivityRevisions([activityId]);
            const expectedRevision = revisions[activityId];
            if (typeof expectedRevision !== "number") throw new Error("ACTIVITY_REVISION_UNAVAILABLE");
            // The same value the confirmation stated: the field the server reads as `retain_lag`
            // (src/construction_pm/activity_dissolve_api.py:91), false being its own default too.
            const response = await aiTransport.post<
              Record<string, unknown>,
              ActivityDissolveResult
            >(
              activityDissolvePath(state.context.project_id, activityId),
              activityDissolveRequest({
                expectedRevision,
                idempotencyKey: createActivityOperationKey(),
                retainLag,
              }) as unknown as Record<string, unknown>,
              state.context,
            );
            if (!response.ok) {
              const code = response.error.code;
              activityOperationNotice(
                activityOperationMessage(
                  code === "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"
                    ? "The server refused the dissolve: the activity no longer has both a predecessor and a successor. Refresh and try again."
                    : code === "P6_REVISION_CONFLICT"
                      ? "The activity changed on the server after it was loaded. Refresh and try again."
                      : code === "P6_WRITE_FORBIDDEN"
                        ? "Your session is not allowed to change this project."
                        : `Dissolve failed (${code}).`,
                  code === "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"
                    ? "سرور انحلال را رد کرد: این فعالیت دیگر هم پیشین و هم پسین ندارد. به‌روزرسانی کنید و دوباره تلاش کنید."
                    : code === "P6_REVISION_CONFLICT"
                      ? "این فعالیت پس از بارگذاری در سرور تغییر کرده است. به‌روزرسانی کنید و دوباره تلاش کنید."
                      : code === "P6_WRITE_FORBIDDEN"
                        ? "نشست شما مجاز به تغییر این پروژه نیست."
                        : `انحلال ناموفق بود (${code}).`,
                ),
                "error",
              );
              return;
            }
            await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
            activityOperationNotice(
              activityOperationMessage(
                `${activityId} dissolved: ${response.data.created_relationships.length} relationship${response.data.created_relationships.length === 1 ? "" : "s"} rejoined and ${response.data.removed_relationships.length} removed.`,
                `${activityId} منحل شد: ${response.data.created_relationships.length} رابطه بازوصل شد و ${response.data.removed_relationships.length} رابطه حذف شد.`,
              ),
              "ok",
            );
          } catch (error) {
            activityOperationNotice(
              activityOperationMessage(
                `Dissolve failed (${error instanceof Error ? error.message : "ACTIVITY_DISSOLVE_FAILED"}).`,
                `انحلال ناموفق بود (${error instanceof Error ? error.message : "ACTIVITY_DISSOLVE_FAILED"}).`,
              ),
              "error",
            );
          }
        })();
        return;
      }
      case "view.collapse-to": {
        if (state.activityGroupBy !== "wbs" || !state.wbsNodes.length) return;
        pendingDesktopAction = () => {
          const dialog = container.querySelector<HTMLDialogElement>("[data-collapse-to-dialog]");
          const select = dialog?.querySelector<HTMLSelectElement>("[data-collapse-to-select]");
          if (select && state.selectedWbsId && state.wbsNodes.some((node) => node.id === state.selectedWbsId)) {
            select.value = state.selectedWbsId;
          }
          if (dialog && typeof dialog.showModal === "function") dialog.showModal();
          else dialog?.setAttribute("open", "");
        };
        activateWindow("schedule");
        return;
      }
      case "project.add-wbs":
        pendingDesktopFocusSelector = "[data-wbs-create-form] input[name='code']";
        activateWindow("project");
        openWorkspaceDrawer(container, "[data-wbs-drawer]");
        return;
      case "project.add-activity":
        pendingDesktopFocusSelector = "[data-activity-create-form] input[name='activity_id']";
        activateWindow("schedule");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      // Module create commands open the owning window and activate the same
      // "new" control a user would click. No second create flow is introduced.
      case "resource.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-resource-action="new"]')?.click();
        activateWindow("resources");
        return;
      case "assignment.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-assignment-action="new"]')?.click();
        activateWindow("assignments");
        return;
      case "role.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-role-action="new"]')?.click();
        activateWindow("roles");
        return;
      case "calendar.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-calendar-action="new"]')?.click();
        activateWindow("calendars");
        return;
      case "document.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-document-action="new"]')?.click();
        activateWindow("documents");
        return;
      case "risk.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-risk-action="new"]')?.click();
        activateWindow("risks");
        return;
      case "issue.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-issue-action="new"]')?.click();
        activateWindow("issues");
        return;
      case "expense.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-expense-action="new"]')?.click();
        activateWindow("expenses");
        return;
      case "threshold.create":
        pendingDesktopAction = () => container.querySelector<HTMLButtonElement>('[data-threshold-action="new"]')?.click();
        activateWindow("thresholds");
        return;
      case "project.edit-activity": {
        const activityId = state.selectedActivityId;
        if (!activityId) return;
        pendingDesktopAction = () => {
          for (const button of document.querySelectorAll<HTMLButtonElement>("[data-activity-edit]")) {
            if (button.dataset.activityEdit === activityId) {
              button.click();
              return;
            }
          }
        };
        activateWindow("schedule");
        return;
      }
      case "project.schedule-options":
        pendingDesktopFocusSelector = "#cp-schedule-options input, #cp-schedule-options select, #cp-schedule-options button";
        activateWindow("schedule");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      case "activity.assign-resources": {
        // Assignment write is a real revision-checked service. The command opens
        // that window's own create form with the selected activity pre-filled and
        // never invents a browser-side assignment.
        const activityId = state.selectedActivityId;
        if (!activityId) return;
        pendingDesktopAction = () => {
          container.querySelector<HTMLButtonElement>('[data-assignment-action="new"]')?.click();
          const select = container.querySelector<HTMLSelectElement>('[data-assignment-form] select[name="activity-id"]');
          if (select) {
            select.value = activityId;
            select.dispatchEvent(new Event("change", { bubbles: true }));
          }
        };
        activateWindow("assignments");
        return;
      }
      case "activity.predecessors":
      case "activity.successors":
        pendingDesktopFocusSelector = "#cp-logic select[name='predecessor_id'], #cp-logic select[name='successor_id'], #cp-logic button";
        activateWindow("schedule");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      case "view.fields":
        activateWindow("schedule");
        openColumnsDialog();
        return;
      case "tools.auto-reorg": {
        // Help's Tools row and its <Shift>+<F12> chord act on the active window only
        // (engineering pages.txt:24302-24303, :24338-24339). Windows whose rows CUBI does not organize have
        // no switch to flip; the menu row says so instead of pretending to hold an order.
        const window = state.activeMenu;
        if (!isAutoReorgWindow(window)) return;
        autoReorg.toggle(window);
        renderApp(container, state, persistence);
        return;
      }
      case "view.line-numbers": {
        const table = visualPreferences.presentation.table;
        rememberVisualPreferences({
          density: visualPreferences.density,
          presentation: normalizePresentation({
            ...visualPreferences.presentation,
            table: { ...table, lineNumbers: !table.lineNumbers },
          }),
        });
        renderApp(container, state, persistence);
        void saveCurrentLayout();
        return;
      }
      case "view.title-bar":
      case "view.menu-bar":
      case "view.status-bar":
      case "view.tool-rails": {
        const key = command.replace("view.", "") as "title-bar" | "menu-bar" | "status-bar" | "tool-rails";
        const field = { "title-bar": "titleBar", "menu-bar": "menuBar", "status-bar": "statusBar", "tool-rails": "toolRails" } as const;
        const chrome = { ...visualPreferences.presentation.chrome, [field[key]]: !visualPreferences.presentation.chrome[field[key]] };
        rememberVisualPreferences({
          density: visualPreferences.density,
          presentation: normalizePresentation({ ...visualPreferences.presentation, chrome }),
        });
        renderApp(container, state, persistence);
        void saveCurrentLayout();
        return;
      }
      case "layout.open":
        activateWindow("schedule");
        // "Open Layout" opens the stored-layout chooser, not the Columns
        // dialog: the chooser previews, applies, saves and cancels revisions.
        window.setTimeout(() => {
          container.querySelector<HTMLElement>("[data-layout-trigger]")?.click();
        }, 0);
        return;
      case "layout.save":
        void saveCurrentLayout();
        return;
      case "layout.save-as": {
        const name = window.prompt(
          translateWorkspaceUiText(state.locale, "Name for the saved layout", "نام چیدمان ذخیره‌شده"),
          state.p6Layout?.metadata?.layoutName ? String(state.p6Layout.metadata.layoutName) : "",
        );
        if (name && name.trim()) void saveLayoutAs(name.trim());
        return;
      }
      case "view.tracking-layouts": {
        // Help v26 Ch.8, printed "Page 2 of 31": "Choose Enterprise, Tracking, then choose View,
        // Layout, Open" (docs/reference/help/engineering-v26/pages.txt). This is the server's
        // tracking-layout register — the documents under
        // /p6/tracking-layouts — not the CUBI activity-layout chooser above, which saves a
        // presentation snapshot in the layout document. The window's own /catalogue read decides
        // which kinds and availability rows it offers, `canRecord` only disables writes the
        // project's own privilege gate would refuse, and the "Another User" directory is passed as
        // a loader because /administration/users is an admin route: a tracker reads the register
        // without reading the directory, and the window then shares by id. Closing needs no
        // workspace re-read: the register stores layout documents and touches no activity row.
        mountWorkspaceTrackingLayoutsDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          canRecord: canWriteProject(activeWorkspaceRoles),
          // Help p.3 words the availability choice as "All Users, the Current User, or Another
          // User"; the register stores the id, so the frame is told which account that is.
          currentUserId: activeWorkspaceUserId,
          fields: state.p6FieldRegistry?.fields ?? [],
          users: async () => {
            const view = await loadUsers(
              new FetchApiTransport(window.location.origin),
              state.context,
            );
            return view.ok ? view.data.users : [];
          },
        });
        return;
      }
      case "view.zoom-in":
      case "view.zoom-out": {
        const order: WorkspaceState["ganttScale"][] = ["year", "quarter", "month", "week", "day"];
        const index = order.indexOf(state.ganttScale);
        const nextIndex = Math.min(order.length - 1, Math.max(0, index + (command === "view.zoom-in" ? 1 : -1)));
        renderApp(container, setGanttScale(state, order[nextIndex]), persistence);
        return;
      }
      case "view.fit": {
        // Fit reads the pane it is about to fill; the Gantt may currently be
        // hidden or replaced by the Activity Network, in which case the scale
        // helper keeps the documented month default.
        const ganttPane = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
        renderApp(container, setGanttScale(state, fitGanttScale(ganttPane?.clientWidth ?? 0)), persistence);
        return;
      }
      case "view.expand-all":
        setCollapsedWbsIds(state.context.project_id, []);
        invalidateWorkspaceRender(container);
        renderApp(container, state, persistence);
        return;
      case "view.collapse-all":
        setCollapsedWbsIds(state.context.project_id, collapseAllWbsIds(state.activities, state.wbsNodes));
        invalidateWorkspaceRender(container);
        renderApp(container, state, persistence);
        return;
      case "view.toggle-wbs":
        openWorkspaceDrawer(container, "[data-wbs-drawer]");
        return;
      case "view.toggle-gantt":
        renderApp(container, { ...state, visiblePanels: { ...state.visiblePanels, gantt: !state.visiblePanels.gantt } }, persistence);
        return;
      case "view.toggle-details":
        setDetailsVisible(!state.visiblePanels.details);
        return;
      case "view.top-table":
      case "view.top-table-gantt":
      case "view.top-network":
      case "view.top-usage-spreadsheet": {
        const layout = topLayoutForCommand(command);
        if (!layout) return;
        if (state.activeMenu !== "schedule" || !isWorkspaceTopLayoutAvailable(layout, state, activeActivityUsageSource(state.context.project_id))) return;
        storeWorkspaceTopLayout(state, layout);
        // Help's second Note: changing views reorganizes the data even while Disable Auto-Reorganization
        // is on (engineering pages.txt:24299-24301), so the held order is released before the repaint.
        autoReorg.reorganize(state.activeMenu);
        renderApp(container, state, persistence);
        return;
      }
      case "view.toggle-relationship-lines": {
        // WS-003 — Help Ch.2 "Top Layout Toolbar", printed p.79 of 93 (engineering pages.txt:6040-6042).
        // Help prints "None" for this icon's menu command, so the rail is the only surface that offers it as a
        // command; it flips the same `showGanttRelationships` field as the Gantt header control
        // (onGanttRelationshipsChange, :7364), so the checked state and the painted Gantt share one owner.
        if (state.activeMenu !== "schedule") return;
        renderApp(container, setGanttRelationshipsVisible(state, !state.showGanttRelationships), persistence);
        return;
      }
      case "view.toggle-progress-spotlight": {
        // CB-69 — Help Ch.6 "Progress Spotlight", printed p.13 of 61 (engineering pages.txt:15039-15042:
        // "choose View, Progress Spotlight, or click [the icon] on the Tools toolbar"), and the View-menu row
        // at :5751-5765. Both surfaces route through this one case and read `state.progressSpotlight`, so the
        // menu checkmark, the rail's pressed state and the painted band cannot disagree. The command is
        // two-way ("Enables or disables the Progress Spotlight feature", :3156), so the press that opened the
        // band closes it and drops any widened span back to the one-increment default of :15107.
        if (state.activeMenu !== "schedule") return;
        renderApp(container, setProgressSpotlight(state, !state.progressSpotlight), persistence);
        return;
      }
      case "view.network-options": {
        // Help Ch.7 printed p.22 of 48: View ▸ Activity Network ▸ Activity Network Options.
        if (state.activeMenu !== "schedule") return;
        // The render record is keyed by the workspace host (`renderMainWorkspace(workspace, ...)`),
        // which sits inside the app container; handing over the container found no record and the
        // menu row silently did nothing in the served app.
        openActivityNetworkOptions(workspace);
        return;
      }
      // WS-011 — View, Tab Groups, New Horizontal / New Vertical / Merge all (engineering pages.txt:1738-
      // 1740, :1753-1755, :1762-1763). The active tab is the one that moves. A refusal means the menu was
      // stale - tiling needs a second window, which is the reason the shell already greys these rows out -
      // so the command does nothing rather than inventing a dialog Help does not print.
      case "view.tab-group-horizontal":
      case "view.tab-group-vertical": {
        const open = getOpenWindows();
        const projectId = state.context.project_id;
        const current = getTabGroupArrangement(projectId, open, state.activeMenu);
        const moved = command === "view.tab-group-horizontal"
          ? tileHorizontally(current, state.activeMenu, open)
          : tileVertically(current, state.activeMenu, open);
        if (!moved.ok) return;
        rememberTabGroupArrangementFor(projectId, moved.arrangement, open, state.activeMenu);
        renderApp(container, state, persistence);
        return;
      }
      case "view.tab-group-merge": {
        const open = getOpenWindows();
        const projectId = state.context.project_id;
        const merged = mergeAllTabGroups(
          getTabGroupArrangement(projectId, open, state.activeMenu),
          state.activeMenu,
        );
        rememberTabGroupArrangementFor(projectId, merged, open, state.activeMenu);
        renderApp(container, state, persistence);
        return;
      }
      case "view.bottom-details":
      case "view.bottom-trace":
      case "view.bottom-usage-spreadsheet":
      case "view.bottom-usage-profile":
      case "view.bottom-none": {
        const layout = command === "view.bottom-details"
          ? "details"
          : command === "view.bottom-trace"
            ? "trace-logic"
            : command === "view.bottom-usage-spreadsheet"
              ? "usage-spreadsheet"
              : command === "view.bottom-usage-profile"
                ? "usage-profile"
                : "none";
        if (state.activeMenu !== "schedule") return;
        if (layout === "trace-logic" && !isWorkspaceTraceLogicAvailable(state)) return;
        if (!isWorkspaceUsageAvailable(layout, activeActivityUsageSource(state.context.project_id))) return;
        storeWorkspaceBottomLayout(state, layout);
        const reveal = layout !== "none" && !state.visiblePanels.details;
        if (reveal && activeWorkspaceUserId) rememberWorkspaceDetailsVisible(state, activeWorkspaceUserId, true);
        renderApp(container, reveal ? { ...state, visiblePanels: { ...state.visiblePanels, details: true } } : state, persistence);
        return;
      }
      case "view.theme-classic":
        setTheme("classic");
        return;
      case "view.theme-modern":
        setTheme("modern");
        return;
      case "view.theme-midnight":
        setTheme("midnight");
        return;
      case "view.theme-copper":
        setTheme("copper");
        return;
      case "view.theme-arctic":
        setTheme("arctic");
        return;
      case "view.theme-graphite":
        setTheme("graphite");
        return;
      case "tools.run-schedule":
        pendingDesktopFocusSelector = "#cp-schedule-run input, #cp-schedule-run select, #cp-schedule-run button";
        activateWindow("schedule");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      case "tools.formula":
        pendingDesktopFocusSelector = "#cp-formula-editor input, #cp-formula-editor select, #cp-formula-editor button";
        activateWindow("schedule");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      case "tools.reference":
        pendingDesktopFocusSelector = "#cp-schedule-reference input, #cp-schedule-reference button";
        activateWindow("schedule");
        openWorkspaceDrawer(container, "[data-tools-drawer]");
        return;
      case "tools.period-performance": {
        // Help v26 (p.45) gives Tools > Store Period Performance its own key
        // (Alt+T, O). CUBI already implements that operation as the Stored Period
        // Performance section of the Progress window (workspace-progress.ts over the
        // existing p6-activity-period-actual-api.v1), so the command opens that
        // canonical window and parks the caret in the period form instead of standing
        // up a second period dialog.
        pendingDesktopFocusSelector = "[data-progress-period-actuals] select, [data-progress-period-actuals] input, [data-progress-period-actuals] button";
        activateWindow("progress");
        return;
      }
      case "tools.apply-actuals": {
        // Help v26 Ch.6 (printed "Page 16 of 61"): Tools > Apply Actuals is a dialog box that
        // lists the session's projects with each one's current data date and planned start,
        // then applies the periods between that date and the new one. So the window takes the
        // session's own list rather than only the open project, and it reads the dates from
        // /p6/apply-actuals instead of guessing them here. `canRecord` mirrors the Admin >
        // Project "Apply Actuals" box (G57530-01, chunk 489) that gates both POSTs; the server
        // stays the authority. A run rewrites activity rows and moves the data date, so the
        // workspace is re-read as each project answers and again when the dialog closes.
        mountWorkspaceApplyActualsDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          projects: currentBootstrap?.openableProjects() ?? [],
          locale: state.locale,
          canRecord: canWriteProject(activeWorkspaceRoles),
          onApplied: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
          onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
        });
        return;
      }
      case "tools.project-checker": {
        // Help v26 Ch.11 step 1: "Choose Tools, Project Checker." The dialog's fields are Ch.14's
        // printed "Page 116 of 187" — Available Projects / Add to list / Selected Projects, the three
        // Options checkboxes and the Report checkboxes — and the window posts cubi-project-checker.v1
        // for them rather than guessing: the projects come from GET /p6/project-checker, the option
        // vocabulary from /catalogue, and the run's numbers from the register the same request writes.
        // Nothing here recomputes a check: the report the window shows is the document the server
        // stored, and the link opens that same document rendered server-side
        // (tests/test_project_checker_routes.py pins both halves).
        mountWorkspaceProjectCheckerDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
        });
        return;
      }
      case "tools.update-progress": {
        // Help v26 Ch.14 (printed "Page 181 of 187"): Update Progress is a dialog of its own on
        // the open project — a New Data Date field, the three "Update Progress For" rules, and
        // the recalculation switch — and its Apply "changes Current Data date to the New Data
        // Date you specify" (printed "Page 182 of 187"). So the window takes this project's
        // context and the layout's selection, and reads every date, label and count from
        // /p6/update-progress rather than guessing them here. `canRecord` mirrors the Admin >
        // Project "Apply Actuals" box (G57530-01, chunk 489) that both writes bind to; the server
        // stays the authority. A run rewrites activity rows and moves the data date, so the
        // workspace is re-read when the run is applied and again when the dialog closes.
        mountWorkspaceUpdateProgressDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          canRecord: canWriteProject(activeWorkspaceRoles),
          selectedActivityIds: selectedActivityIdList(state),
          projectName: activeProjectLabel(state.context.project_id),
          onApplied: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
          onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
        });
        return;
      }
      case "tools.top-down-estimation": {
        // Help v26 Ch.11 step 1, printed under all three procedures: "Choose Tools, Top Down
        // Estimation." (pages.txt:24375, :24396, :24450 and :24453). Ch.14 gives that window its
        // fields (printed "Page 176 of 187" to "Page 177 of 187") and its Function Point boxes
        // (printed "Page 69 of 187" to "Page 70 of 187"), and the window is mounted over
        // p6-top-down-estimation.v1 (workspace-top-down-estimation.ts). Every number the page
        // shows — adjusted units, the distribution, the function-point totals — is the server's
        // own, so an open project is the only input here: the read needs the project read and
        // Apply/Save As need Ch.11's printed "Add/Edit Activities Except Relationships" box, which
        // the route re-checks. An apply rewrites remaining units, so the workspace is re-read after
        // it and again when the dialog closes.
        mountWorkspaceTopDownEstimationDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          canRecord: canWriteProject(activeWorkspaceRoles),
          projectName: activeProjectLabel(state.context.project_id),
          onApplied: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
          onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
        });
        return;
      }
      case "tools.status-updates": {
        // Help v26 Ch.11 step 1, printed under all four approval procedures: "Choose Tools, Approvals,
        // Status Updates." (pages.txt:23299 approve or reject, :23317 override, :23343 hold, :23361
        // discussion). Ch.14 prints that window's controls (printed "Page 169 of 187") and CUBI mounts
        // them over p6-status-update.v1 (workspace-status-update.ts). The window is a reader and a
        // messenger: the Pending/Held/Rejected counts, the Old and New columns, the Out-of-Date mark
        // and the reviewer split all come from the server, and Ch.11's workflow — including which
        // reviewer may act and whether the project is checked out — stays behind the route, which
        // re-checks it on every write. An approve applies progress to activities, so the workspace is
        // re-read after a batch that applied anything and again when the dialog closes.
        mountWorkspaceStatusUpdateDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          projectName: activeProjectLabel(state.context.project_id),
          onApplied: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
          onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
        });
        return;
      }
      case "tools.publish.site": {
        // Help v26 Ch.10 "Publishing Project Web sites" (printed pp.1-5 of 5): the Project Web
        // Site Publisher. CUBI mounts the window over p6-project-website.v1
        // (workspace-project-website.ts); `canPublish` only decides which write controls are
        // painted - the project privilege project.publish_project_website is enforced by the
        // route on every write, and a refusal is shown on the panel with its code.
        mountWorkspaceProjectWebsiteDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          canPublish: canWriteProject(activeWorkspaceRoles),
          onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
        });
        return;
      }
      case "tools.job-services": {
        // Help v26 Ch.11 step 1 opens the window with "Choose Tools, Job Services."
        // (engineering pages.txt:23579) on the hot key Alt-T, J (:2182), and Ch.14 prints
        // the dialog's own controls (:32792-32847); CUBI mounts them over
        // p6-job-services.v1 (workspace-job-services.ts). `canAdminister` only decides
        // which write controls are painted — Ch.12's global.administer_job_services
        // access level (:26218) is enforced by the route on every write, and the panel
        // shows that refusal with the privilege named, the same split the global-change
        // case documents for its gate. No workspace re-read follows: storing a job moves
        // the register's own rows, not the activity table. Running one would, and this
        // installation has no Job Service Server component (:23560-23561), which the
        // window records on its panel instead of offering a run.
        mountWorkspaceJobServicesDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          canAdminister: canAdministerProject(activeWorkspaceRoles),
        });
        return;
      }
      case "tools.issue-navigation": {
        // Help v26 Ch.6 "Use the issue navigator" (pages.txt:16700-16701, footer Page 43 of 61) and the
        // window reference (pages.txt:32776-32789, footer Page 92 of 187): one window lists the open
        // issues of the projects the session can reach,
        // the user selects a row, and the window's buttons "display the selected issue's details" in
        // the window that owns them — in that issue's own project. So the read is
        // /api/p6/issue-navigator, which decides per project what was scanned and what it could not
        // read; nothing here re-derives which issues count as open. A row in another project runs the
        // same canonical switch the project tab strip performs, and the destination register is told
        // which record to land on, because Help's jump is to the issue and not to the window.
        mountWorkspaceIssueNavigatorDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          projects: currentBootstrap?.openableProjects() ?? [],
          onJump: (target, row) => {
            // Help's Issue Navigator names a destination for each button (printed Page 92 of 187):
            // Activities and WBS their windows, Resources "the selected issue's resource details in
            // the Resources window", Issue Details the Project Issues window, and Tracking "the
            // selected issue's details with its assigned tracking layout" — the layout's own
            // register, which is a command (View ▸ Layout ▸ Open) rather than a project window.
            const menu: WorkspaceMenuKey = target === "issues"
              ? "issues"
              : target === "wbs" ? "wbs" : target === "resources" ? "resources" : "schedule";
            const sameProject = row.project_id === state.context.project_id;
            const layoutId = row.issue.trackingLayoutId;
            if (target === "issues") requestIssueReveal(row.project_id, row.issue.issueId);
            if (target === "tracking") {
              if (!layoutId) return;
              requestTrackingLayoutReveal(layoutId);
              if (!sameProject) {
                // The register belongs to the project it reads, so the command has to run after the
                // switch paints; the parked reveal is then claimed by that window's first read.
                pendingDesktopAction = () => runDesktopCommand("view.tracking-layouts");
                return;
              }
              runDesktopCommand("view.tracking-layouts");
              return;
            }
            const resourceId = row.issue.resourceId;
            if (target === "resources" && sameProject && resourceId) {
              // Armed before the window is activated, because activating it renders and the action
              // rides that render: clicking the row runs the Resources window's own selection path.
              pendingDesktopAction = () => {
                let landed = false;
                container.querySelectorAll<HTMLElement>("[data-resource-row]").forEach((item) => {
                  if (landed || item.dataset.resourceId !== resourceId) return;
                  landed = true;
                  item.scrollIntoView({ block: "center", inline: "nearest" });
                  item.click();
                  item.focus?.({ preventScroll: true });
                });
              };
            }
            if (!sameProject) {
              switchProjectTab(row.project_id, menu);
              return;
            }
            activateWindow(menu);
            if (target === "issues") return;
            // Inside the open project the shell can resolve the row the issue points at, the same
            // way Find does; across projects the destination window opens and the user selects it.
            if (target === "resources") return;
            revealFindHit(menu, target === "wbs"
              ? { key: `wbs:${row.issue.wbsId}`, label: row.issue.wbsId ?? "", detail: row.issue.issueId }
              : { key: `activity:${row.issue.activityId}`, label: row.issue.activityId ?? "", detail: row.issue.issueId });
          },
        });
        return;
      }
      case "tools.global-change": {
        // Help v26 Ch.11: Tools > Global Change opens the specification register. The
        // register's own /catalogue response decides which fields and operators the window
        // offers, so nothing here pre-declares them; `canRecord` only disables the write
        // controls a reader would be refused anyway, and the server's privilege gate
        // (project.run_global_change / global.edit_global_change_definitions) stays the
        // authority. The workspace is re-read when the window closes because a driven
        // statement writes activity rows the table still shows at their old values.
        mountWorkspaceGlobalChangesDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          canRecord: canWriteProject(activeWorkspaceRoles),
          // Help's `User:` cell (pages.txt:32204) names an account, and the directory behind it is
          // an administration route: a project session reads the register but not necessarily the
          // names, so an empty read makes the window fall back to a typed id with the reason on
          // screen. Same split the tracking-layouts dialog documents at :3795-3805.
          users: async () => {
            const view = await loadUsers(
              new FetchApiTransport(window.location.origin),
              state.context,
            );
            return view.ok ? view.data.users : [];
          },
          onClosed: () => { void refreshWorkspaceAfterWbsMutation(state.selectedWbsId); },
        });
        return;
      }
      case "admin.language": {
        const current = availableLocales.indexOf(state.locale);
        const next = availableLocales[(current + 1) % availableLocales.length] ?? "en";
        changeLocale(next);
        return;
      }
      case "admin.calendar":
        toggleCalendar();
        return;
      default:
        return;
    }
  };

  const openTabs = getOpenWindows();
  const tabsWithActive = openWorkspaceWindow(openTabs, state.activeMenu);
  if (tabsWithActive.length !== openTabs.length) rememberOpenWindows(tabsWithActive);

  const t = (en: string, persian: string): string => translateWorkspaceUiText(state.locale, en, persian);
  // Only the server's schedule-settings record supplies the project Data Date.
  // Until that read resolves every overlay and the CD filter token stay unset.
  const projectDataDate = activeProjectDataDateFor(state.context.project_id);
  const chromeProject = {
    name: activeProjectLabel(state.context.project_id),
    dataDate: projectDataDate ?? "—",
    baseline: activeBaselineNameFor(state.context.project_id) ?? "—",
    user: "—",
    database: t("Preview", "پیش‌نمایش"),
    layout: layoutDisplayName(state.p6Layout, state.locale),
    filter: state.activityFilter.trim() || t("All Activities", "همهٔ فعالیت‌ها"),
  };
  // CB-30: the stored paper contract and the printed bands. The contract is what currentPageSetup
  // reads and the dialog writes; the band nodes are written here because only this pass holds the
  // values they print. A subject the session has not resolved is left empty, so the sheet says
  // nothing rather than the placeholder the chrome shows.
  const pageSetup = currentPageSetup(state.context.project_id);
  const bandText = (value: string | null | undefined): string => {
    const text = (value ?? "").trim();
    return text === "—" ? "" : text;
  };
  applyPrintedBands(pageSetup, {
    "project-name": bandText(chromeProject.name),
    "project-id": bandText(state.context.project_id),
    "layout-name": bandText(chromeProject.layout),
    "data-date": bandText(projectDataDate),
    "baseline-name": bandText(chromeProject.baseline),
    "user-name": bandText(activeWorkspaceUserId),
    "printed-date": printedDateValue(),
  });
  const chromeLayout = {
    groupBy: state.activityGroupBy,
    ganttScale: state.ganttScale,
    showRelationships: state.showGanttRelationships,
    density: visualPreferences.density,
  } as const;
  const applyDesktopVisuals = (): void => {
    const table = visualPreferences.presentation.table;
    desktopHost.dataset.density = visualPreferences.density;
    // Table presentation styles the workspace below the chrome, so it is
    // applied at the document root where both regions inherit it.
    document.documentElement.dataset.tableDensity = visualPreferences.density;
    document.documentElement.dataset.tableRowMode = table.rowHeightMode;
    document.documentElement.dataset.showIcons = String(table.showIcons);
    document.documentElement.dataset.chromeTitle = String(visualPreferences.presentation.chrome.titleBar);
    document.documentElement.dataset.chromeMenu = String(visualPreferences.presentation.chrome.menuBar);
    document.documentElement.dataset.chromeStatus = String(visualPreferences.presentation.chrome.statusBar);
    document.documentElement.dataset.chromeRails = String(visualPreferences.presentation.chrome.toolRails);
    document.documentElement.dataset.lineNumbers = String(table.lineNumbers);
    document.documentElement.style.setProperty("--cp-p6-row-height", `${table.rowHeight}px`);
    document.documentElement.style.setProperty("--cp-p6-font-size", `${table.fontSize}px`);
    document.documentElement.style.setProperty("--cp-p6-font-family", presentationFontFamily(table.fontFamily));
    document.documentElement.style.setProperty("--cp-p6-text-color", table.textColor);
    document.documentElement.style.setProperty("--cp-p6-bg-color", table.backgroundColor);
  };
  applyDesktopVisuals();

  const applyLayoutOptions = (patch: DesktopLayoutPatch): void => {
    let next = state;
    if (patch.groupLevels) next = setActivityGroupLevels(next, patch.groupLevels);
    else if (patch.groupBy) next = setActivityGroupBy(next, patch.groupBy);
    if (patch.sortLevels) {
      next = setActivitySortLevels(next, patch.sortLevels);
    } else if (patch.sortColumnId !== undefined) {
      next = setActivitySort(next, patch.sortColumnId, patch.sortDirection ?? next.activitySort?.direction ?? "asc");
    } else if (patch.sortDirection && next.activitySort) {
      next = setActivitySort(next, next.activitySort.columnId, patch.sortDirection);
    }
    if (
      patch.groupLevels
      || patch.groupBy
      || patch.sortLevels
      || patch.sortColumnId !== undefined
      || patch.sortDirection
    ) {
      // The window follows the new group and sort criteria at once, whichever way the switch stands
      // (engineering pages.txt:24288-24290 and the Note at :24299-24301).
      autoReorg.reorganize(state.activeMenu);
    }
    if (patch.ganttScale) next = setGanttScale(next, patch.ganttScale);
    if (patch.showRelationships !== undefined) next = setGanttRelationshipsVisible(next, patch.showRelationships);

    let presentationChanged = false;
    if (patch.presentation) {
      if (
        JSON.stringify(patch.presentation.filters ?? null)
        !== JSON.stringify(visualPreferences.presentation.filters ?? null)
      ) {
        // Applying a saved Activity Filter is one of Help's always-reorganize actions
        // (engineering pages.txt:24299-24301), unlike the colour and font rows of the same dialog.
        autoReorg.reorganize(state.activeMenu);
      }
      rememberVisualPreferences({
        density: patch.density ?? visualPreferences.density,
        presentation: normalizePresentation(patch.presentation),
      });
      presentationChanged = true;
    } else if (
      patch.density
      || patch.rowHeight !== undefined
      || patch.fontSize !== undefined
      || patch.fontFamily !== undefined
      || patch.textColor !== undefined
      || patch.backgroundColor !== undefined
      || patch.rowHeightMode !== undefined
      || patch.showIcons !== undefined
      || patch.lineNumbers !== undefined
      || patch.bars !== undefined
    ) {
      const base = visualPreferences.presentation;
      const table = { ...base.table };
      if (patch.rowHeight !== undefined) table.rowHeight = patch.rowHeight;
      if (patch.fontSize !== undefined) table.fontSize = patch.fontSize;
      if (patch.fontFamily) table.fontFamily = patch.fontFamily;
      if (patch.textColor) table.textColor = patch.textColor;
      if (patch.backgroundColor) table.backgroundColor = patch.backgroundColor;
      if (patch.rowHeightMode) table.rowHeightMode = patch.rowHeightMode;
      if (patch.showIcons !== undefined) table.showIcons = patch.showIcons;
      if (patch.lineNumbers !== undefined) table.lineNumbers = patch.lineNumbers;
      rememberVisualPreferences({
        density: patch.density ?? visualPreferences.density,
        presentation: normalizePresentation({ ...base, table, bars: patch.bars ?? base.bars }),
      });
      presentationChanged = true;
    }
    applyDesktopVisuals();
    if (presentationChanged) {
      // Show the change immediately, then publish it with the saved layout so a
      // reload or another session reads the same table and bar presentation. The
      // two renders are one user action, so the sequence keeps the mounted
      // register windows alive across the save round trip instead of reloading
      // the window the user is looking at.
      const endRepaint = beginWorkspaceRepaint(workspace);
      renderApp(container, next, persistence);
      const publishPreference = async (): Promise<void> => {
        // Read the layout when the write actually runs, not when the Apply was clicked: by then an
        // earlier Apply's revision has landed, so this one appends instead of clashing with it.
        const current = currentWorkspaceState ?? next;
        if (current.p6Layout && current.p6FieldRegistry) {
          const base = current.p6Layout;
          const bumped: LayoutDefinition = {
            ...base,
            revision: base.revision + 1,
            metadata: {
              ...(base.metadata ?? {}),
              presentation: visualPreferences.presentation,
              presentationUpdatedAt: visualPreferences.updatedAt,
            },
          };
          await commitLayout(setP6Presentation(current, current.p6FieldRegistry, bumped));
        }
        // A render before or during the write can already have started the
        // revision refetch; its repaint belongs to the same apply.
        await pendingLayoutRevisionRepaint;
      };
      void queueLayoutPublish(publishPreference).finally(endRepaint);
      return;
    }
    if (next !== state) renderApp(container, next, persistence);
  };

  const goWorkspaceHome = (): void => {
    if (workspaceHasPendingEdits(container)) {
      const prompt = translateWorkspaceUiText(
        state.locale,
        "You have unsaved changes in this workspace. Leave without saving?",
        "شما تغییرات ذخیره‌نشده در این محیط کار دارید. بدون ذخیره خارج می‌شوید؟",
      );
      if (!window.confirm(prompt)) return;
    }
    if (document.fullscreenElement) {
      void document.exitFullscreen?.().catch(() => undefined);
    }
    // Navigation only: the authenticated session and every saved project
    // revision stay untouched. The Home page re-opens this workspace later.
    window.location.assign(publicHomeHref());
  };

  /**
   * Report Wizard host half: the dialog markup is pure, so every value the user
   * edits is folded into the draft here and the two server operations the wizard
   * owns (store a definition, run a stored report) are the only requests it makes.
   */
  const reportWizardScopeKey = () => `${activeWorkspaceUserId || "anon"}:${state.context.project_id || "none"}`;
  const reportWizardReopen = () => {
    renderAppPreservingDrafts(container, state, persistence);
    // notify: false keeps this a display move. Firing the open again would call
    // openReportWizard, which reopens the dialog through this very function, and
    // the page would recurse until it stops responding.
    openDesktopDialog(desktopHost, "report-wizard", { notify: false });
  };
  const reportWizardDefinitionPreview = (draft: ReportWizardDraft, wizard: ReportWizardState): ReportWizardPreview | null =>
    draft.subject && draft.columns.length
      ? { kind: "definition", lines: reportWizardDefinitionLines(draft, wizard.catalogue, state.locale) }
      : null;
  const openReportWizard = async (): Promise<void> => {
    const key = reportWizardScopeKey();
    // A different user or project is a different authorisation boundary, so the
    // half-built draft is dropped rather than re-validated against it.
    if (reportWizardKey !== key) reportWizardState = null;
    reportWizardKey = key;
    if (reportWizardLoading) {
      reportWizardReopen();
      return;
    }
    // Every user-initiated open re-reads the catalogue and the stored definitions:
    // the dialog promises "the list is the report catalogue the server declares",
    // so a report deleted from the register cannot still look available here.
    reportWizardLoading = true;
    reportWizardState = { ...currentReportWizardState(), busy: true, error: null };
    reportWizardReopen();
    try {
      const loaded = await loadReportWizardModel(aiTransport, state.context);
      // The wizard's own read-result rule: a read starts at the subject step with an empty
      // draft and no preview, and a failed read cannot leave a previous visit's preview up.
      reportWizardState = reportWizardReadResult(currentReportWizardState(), loaded.ok
        ? { ok: true, catalogue: loaded.catalogue, reports: loaded.reports, seed: state.context.project_id }
        : { ok: false, error: loaded.error });
    } finally {
      reportWizardLoading = false;
      reportWizardReopen();
    }
  };
  const applyReportWizard = async (
    action: ReportWizardAction,
    payload: { draft: ReportWizardDraft; step?: ReportWizardStep; column?: string; targetReportId?: string },
  ): Promise<void> => {
    const wizard = currentReportWizardState();
    const store = (patch: Partial<ReportWizardState>) => {
      reportWizardState = { ...wizard, busy: false, error: null, ...patch };
      reportWizardReopen();
    };
    if (action === "cancel") {
      store({ draft: payload.draft });
      return;
    }
    if (action === "column-add" || action === "column-remove" || action === "column-up" || action === "column-down" || action === "column-all" || action === "column-none") {
      const kind = action.slice("column-".length) as "add" | "remove" | "up" | "down" | "all" | "none";
      const edited = editReportWizardColumns(payload.draft, wizard.catalogue, kind === "all" || kind === "none" ? { kind } : { kind, key: payload.column ?? "" });
      store({ draft: edited, preview: reportWizardDefinitionPreview(edited, wizard) });
      return;
    }
    if (action === "step" || action === "subject" || action === "binding") {
      const step = action === "step" ? payload.step ?? payload.draft.step : payload.draft.step;
      const draft = { ...payload.draft, step };
      store({ step, draft, preview: reportWizardDefinitionPreview(draft, wizard) });
      return;
    }
    if (action === "modify") {
      const target = payload.targetReportId ?? payload.draft.modifyReportId ?? "";
      const entry = wizard.reports.find((item) => item.reportId === target);
      if (!entry) {
        store({ draft: payload.draft, error: target ? `REPORT_NOT_FOUND: ${target}` : "REPORT_NOT_SELECTED" });
        return;
      }
      const draft = { ...reportWizardDraftFromEntry(entry), step: "fields" as ReportWizardStep };
      store({ step: "fields", draft, preview: reportWizardDefinitionPreview(draft, wizard) });
      return;
    }
    if (action === "run") {
      const reportId = payload.draft.modifyReportId ?? payload.draft.reportId;
      if (!wizard.reports.some((item) => item.reportId === reportId)) {
        // The contract runs a stored definition, never an ad-hoc one, so Run has
        // to say so instead of sending a definition the server would ignore.
        store({ draft: payload.draft, error: "REPORT_NOT_STORED: save the report with Finish before running it" });
        return;
      }
      store({ draft: payload.draft, busy: true });
      const running = await runReportWizard(aiTransport, state.context, reportId, reportWizardRunParameters(payload.draft));
      if (running.ok) {
        reportWizardState = { ...currentReportWizardState(), draft: payload.draft, busy: false, error: null, preview: running.preview };
      } else {
        reportWizardState = { ...currentReportWizardState(), draft: payload.draft, busy: false, error: running.error };
      }
      reportWizardReopen();
      return;
    }
    // Finish: validate against the same rules the server applies, store the
    // definition, then re-read the list so the Reports window and the wizard's
    // own Run button see the stored revision rather than a remembered one.
    const codes = validateReportWizardDraft(payload.draft, wizard.catalogue);
    if (codes.length) {
      store({ draft: payload.draft, error: codes.join(", ") });
      return;
    }
    store({ draft: payload.draft, busy: true });
    const stored = await storeReportWizard(aiTransport, state.context, payload.draft, wizard.catalogue);
    if (!stored.ok) {
      reportWizardState = { ...currentReportWizardState(), draft: payload.draft, busy: false, error: stored.error };
      reportWizardReopen();
      return;
    }
    const loaded = await loadReportWizardModel(aiTransport, state.context);
    const draft: ReportWizardDraft = {
      ...payload.draft,
      reportId: stored.reportId,
      modifyReportId: stored.reportId,
      modifyRevision: stored.revision,
    };
    reportWizardState = loaded.ok
      ? { ...currentReportWizardState(), draft, catalogue: loaded.catalogue, reports: loaded.reports, busy: false, error: null, preview: reportWizardDefinitionPreview(draft, { ...wizard, catalogue: loaded.catalogue }) }
      : { ...currentReportWizardState(), draft, busy: false, error: loaded.error, preview: reportWizardDefinitionPreview(draft, wizard) };
    reportWizardReopen();
  };

  /**
   * Tools > Publish > Activity Layouts / Tracking Layouts (Help v26 printed pp.147 and 161
   * of 187; procedures pages.txt:22913-22918 and 22922-22927). The rows are the two stored
   * layout registers, read when the dialog opens — `activityPublishRows` over
   * /p6/layouts/{project,user}/activity, `trackingPublishRows` over the /p6/tracking-layouts
   * list, whose own row shape carries the name and the kind Help calls Display Type.
   *
   * Select produces Help's published layout as far as this deployment can: one snapshot
   * document per chosen layout, whose columns are the ones the stored layout defines and
   * whose body is the project's activity rows read through them, offered through the
   * browser's own download. Help's "specify a location and type a filename" step cannot
   * exist in a page, which is the DOCUMENTED DIVERGENCE recorded against K104/K105 rather
   * than a claim that a web site was written. Sorting the Display Type column reorders the
   * display and issues no request at all.
   */
  const publishLayoutsDialogName = (kind: PublishLayoutKind): "publish-activity-layouts" | "publish-tracking-layouts" =>
    kind === "activity" ? "publish-activity-layouts" : "publish-tracking-layouts";
  const currentPublishLayouts = (kind: PublishLayoutKind): PublishLayoutsDialogState =>
    (kind === "activity" ? publishActivityLayoutsState : publishTrackingLayoutsState)
    ?? { kind, rows: [], draft: defaultPublishLayoutsDraft(), busy: false, error: null, written: [] };
  const storePublishLayouts = (kind: PublishLayoutKind, next: PublishLayoutsDialogState): void => {
    if (kind === "activity") publishActivityLayoutsState = next;
    else publishTrackingLayoutsState = next;
  };
  const publishLayoutsReopen = (kind: PublishLayoutKind): void => {
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, publishLayoutsDialogName(kind), { notify: false });
  };
  const publishLayoutsFailure = (kind: PublishLayoutKind, code: string): string =>
    translateWorkspaceUiText(
      state.locale,
      `${kind === "activity" ? "Activity" : "Tracking"} layout register read failed (${code})`,
      `خواندن رجیستر چیدمان‌های ${kind === "activity" ? "فعالیت" : "رهگیری"} شکست خورد (${code})`,
    );
  /** The rows Help publishes: the full read model, never the filtered or collapsed grid. */
  const publishSnapshotActivities = (): readonly WorkspaceActivityRow[] =>
    currentWorkspaceState?.activities ?? state.activities ?? [];
  const readPublishLayoutRows = async (kind: PublishLayoutKind): Promise<{ rows: readonly PublishLayoutRow[]; error: string | null }> => {
    if (kind === "activity") {
      const catalog = await loadLayoutCatalog(aiTransport, state.context, "activity");
      return { rows: activityPublishRows(catalog, state.locale), error: null };
    }
    const listed = await listTrackingLayouts(aiTransport, state.context, { limit: TRACKING_LAYOUT_LIST_LIMIT_MAX });
    if (!listed.ok) return { rows: [], error: publishLayoutsFailure(kind, listed.error.code) };
    return { rows: trackingPublishRows(listed.data.layouts, state.locale), error: null };
  };
  const openPublishLayouts = async (kind: PublishLayoutKind): Promise<void> => {
    const key = `${activeWorkspaceUserId || "anon"}:${state.context.project_id || "none"}`;
    if (publishLayoutsKey !== key) {
      // A pick list belongs to the project whose registers it names; carrying it across
      // the boundary would offer an id the new project's register does not hold.
      publishLayoutsKey = key;
      publishActivityLayoutsState = null;
      publishTrackingLayoutsState = null;
    }
    const current = currentPublishLayouts(kind);
    if (publishLayoutsLoading[kind]) {
      publishLayoutsReopen(kind);
      return;
    }
    publishLayoutsLoading[kind] = true;
    storePublishLayouts(kind, { ...current, busy: true, error: null });
    publishLayoutsReopen(kind);
    try {
      const read = await readPublishLayoutRows(kind);
      storePublishLayouts(kind, publishLayoutsReadResult(currentPublishLayouts(kind), read));
    } finally {
      publishLayoutsLoading[kind] = false;
      publishLayoutsReopen(kind);
    }
  };
  /**
   * One snapshot document per picked layout. The activity register already carries the
   * columns; a tracking list row does not (the service returns `as_entry`), so its stored
   * document is opened here and each visible pane becomes a section of the file.
   */
  const publishLayoutsSelect = async (kind: PublishLayoutKind, selected: readonly string[]): Promise<void> => {
    const current = currentPublishLayouts(kind);
    const picked = current.rows.filter((row) => selected.includes(row.id));
    if (!picked.length) {
      storePublishLayouts(kind, { ...current, draft: { ...current.draft, selected }, busy: false, error: null });
      publishLayoutsReopen(kind);
      return;
    }
    storePublishLayouts(kind, { ...current, draft: { ...current.draft, selected }, busy: true, error: null });
    publishLayoutsReopen(kind);
    const activities = publishSnapshotActivities();
    const projectLabel = activeProjectLabel(state.context.project_id);
    const written: PublishLayoutWritten[] = [];
    let failure: string | null = null;
    try {
      for (const row of picked) {
        let sections: { title: string; columns: readonly PublishLayoutColumn[] }[];
        let scopeLabel: string | null = null;
        if (kind === "activity") {
          sections = [{ title: translateWorkspaceUiText(state.locale, "Activities", "فعالیت‌ها"), columns: row.columns }];
          scopeLabel = layoutScopeLabel(row.id as StoredLayoutScope, state.locale);
        } else {
          const opened = await openTrackingLayout(aiTransport, state.context, row.id);
          if (!opened.ok) {
            failure = publishLayoutsFailure(kind, opened.error.code);
            continue;
          }
          sections = trackingLayoutSections(opened.data.layout, state.locale);
          scopeLabel = layoutAvailabilityLabel(opened.data.layout.available_to, state.locale);
        }
        if (!sections.some((section) => section.columns.length)) {
          failure = translateWorkspaceUiText(
            state.locale,
            `The layout "${row.name}" defines no visible columns, so nothing was written for it.`,
            `چیدمان «${row.name}» هیچ ستون آشکاری تعریف نمی‌کند، بنابراین برای آن چیزی نوشته نشد.`,
          );
          continue;
        }
        const text = publishSnapshotDocument({ kind, row, sections, activities, projectLabel, locale: state.locale, scopeLabel });
        const fileName = publishFileName(row.name);
        offerPublishDownload(fileName, text);
        written.push({
          layoutId: row.id,
          layoutName: row.name,
          fileName,
          byteSize: publishSnapshotByteSize(text),
          rowCount: activities.length,
          columnCount: sections.reduce((total, section) => total + section.columns.length, 0),
        });
      }
    } finally {
      storePublishLayouts(kind, {
        ...currentPublishLayouts(kind),
        busy: false,
        error: failure,
        written: written.length
          ? [...currentPublishLayouts(kind).written, ...written].slice(-10)
          : currentPublishLayouts(kind).written,
      });
      publishLayoutsReopen(kind);
    }
  };
  const applyPublishLayouts = async (
    kind: PublishLayoutKind,
    action: PublishLayoutsAction,
    payload: { selected: readonly string[] },
  ): Promise<void> => {
    if (action === "reload") {
      await openPublishLayouts(kind);
      return;
    }
    if (action === "select") {
      await publishLayoutsSelect(kind, payload.selected);
      return;
    }
    if (action === "toggle") {
      // Help's tick is a display-state change only: nothing is fetched and nothing is
      // written, and the reopened dialog is what enables Select for the layouts picked.
      const current = currentPublishLayouts(kind);
      storePublishLayouts(kind, { ...current, draft: { ...current.draft, selected: payload.selected }, busy: false, error: null });
      publishLayoutsReopen(kind);
      return;
    }
    // Help p.161: "To sort the display, click the Display Type column label." That is a
    // display order over the rows already read; the stored layout is untouched, and the
    // witness proves it by re-reading the register after the click.
    const current = currentPublishLayouts(kind);
    storePublishLayouts(kind, {
      ...current,
      draft: { selected: payload.selected, sort: nextPublishLayoutSort(current.draft.sort) },
      busy: false,
      error: null,
    });
    publishLayoutsReopen(kind);
  };

  /**
   * Enterprise > Resource Codes / Project Codes host half (CB-36). Help gives the
   * Dictionaries toolbar two windows, and both addresses are the same stored
   * table filtered by its free-text `subject_area` column (the field is
   * `subject_area: str` at p6_code_repository.py:33, the column is NOT NULL at :78 and
   * indexed at :83; the deployed POST forwards the area the client names,
   * project_lifecycle_routes.py:9825). So each window re-reads
   * the whole dictionary rather than one area: ids are unique across the project's
   * codes, not per area (PRIMARY KEY tenant_id, project_id, code_id at
   * p6_code_repository.py:80), and refusing
   * a collision before sending it is what lets the form name the field at fault.
   */
  const codeDictionaryScopeKey = () => `${activeWorkspaceUserId || "anon"}:${state.context.project_id || "none"}`;
  const codeDictionaryReopen = (name: CodeDictionaryDialogName): void => {
    // ADM-004d: every render of the window states the levels the stored separator gives
    // the draft, so the two preference fields are refreshed from the row the loader last
    // read before markup, and a separator saved while the window is open shows on the
    // next keystroke-driven repaint instead of waiting for a reload.
    const shown = currentCodeDictionaryState(name);
    const ceiling = codeCeilingValue(shown.subjectArea, activeCodeLimits);
    if (shown.separator !== activeCodeSeparator || shown.levelCeiling !== ceiling) {
      storeCodeDictionary(name, { separator: activeCodeSeparator, levelCeiling: ceiling });
    }
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, name, { notify: false });
  };
  const storeCodeDictionary = (
    name: CodeDictionaryDialogName,
    patch: Partial<CodeDictionaryDialogState>,
  ): void => {
    codeDictionaryStates[name] = { ...currentCodeDictionaryState(name), ...patch };
  };
  const openCodeDictionary = async (name: CodeDictionaryDialogName): Promise<void> => {
    const key = codeDictionaryScopeKey();
    if (codeDictionaryKey !== key) {
      for (const dialog of CODE_DICTIONARY_DIALOGS) {
        codeDictionaryStates[dialog] = defaultCodeDictionaryState(dialog);
      }
    }
    codeDictionaryKey = key;
    if (codeDictionaryLoading[name]) {
      codeDictionaryReopen(name);
      return;
    }
    codeDictionaryLoading[name] = true;
    storeCodeDictionary(name, { busy: true, error: null });
    codeDictionaryReopen(name);
    try {
      const loaded = await loadCodeDictionary(aiTransport, state.context);
      // A read replaces the previous outcome: `dictionaryReadResult` drops the stored
      // notice, the refusal and the refused text, so a reopened window cannot confirm a
      // code the operator stored in an earlier visit.
      codeDictionaryStates[name] = dictionaryReadResult(
        name,
        currentCodeDictionaryState(name),
        loaded.ok ? { ok: true, dictionary: loaded.data } : { ok: false, error: loaded.error.code },
      );
    } finally {
      codeDictionaryLoading[name] = false;
      codeDictionaryReopen(name);
    }
  };
  const applyCodeDictionary = async (
    name: CodeDictionaryDialogName,
    action: "create" | "reload",
    draft: NewCodeDraft,
  ): Promise<void> => {
    if (action === "reload") {
      await openCodeDictionary(name);
      return;
    }
    const current = currentCodeDictionaryState(name);
    // The same measurement p6_code_api.py:142-148 makes against the ceiling, so the form
    // refuses the level the project service would refuse - and exempts the one account the
    // service exempts (p6_data_limits.py:413-429). With no preferences row read yet the
    // limits stay empty, so the server's answer is the only one.
    const verdict = validateNewCode(draft, current.dictionary, current.subjectArea, {
      separator: current.separator ?? activeCodeSeparator,
      ceiling: current.levelCeiling ?? null,
      ownerExempt: isPlatformOwner(activeWorkspaceRoles),
    });
    if (!verdict.ok) {
      // Field-level refusal: nothing is sent, so the dictionary cannot have moved
      // and the rows on screen stay truthful.
      storeCodeDictionary(name, {
        draft,
        refusal: { field: verdict.field, code: verdict.code },
        storedCodeId: null,
        busy: false,
        error: null,
      });
      codeDictionaryReopen(name);
      return;
    }
    storeCodeDictionary(name, { draft, refusal: null, busy: true, error: null });
    codeDictionaryReopen(name);
    const created = await createCodeDefinition(aiTransport, state.context, {
      codeId: verdict.payload.codeId,
      name: verdict.payload.name,
      subjectArea: verdict.payload.subjectArea,
      scopeKind: CODE_DICTIONARY_SCOPE_KIND,
      // An enterprise dictionary row is named by the enterprise it belongs to. The route
      // honours that: a GLOBAL write is rebuilt on the catalogue's own scope and stored
      // against its sentinel project, not the opened one (project_lifecycle_routes.py:11079-11090,
      // GLOBAL_CATALOGUE_PROJECT_ID at p6_code_repository.py:23), which is what makes this
      // window's row readable from every other project in the tenant.
      scopeKey: state.context.tenant_id,
      values: verdict.payload.values,
    });
    if (!created.ok) {
      storeCodeDictionary(name, { busy: false, error: created.error.code, storedCodeId: null });
      codeDictionaryReopen(name);
      return;
    }
    // Help's window is a table of stored codes, so the new row is reported only
    // once the dictionary read returns it - the same rule the activity pane follows.
    const loaded = await loadCodeDictionary(aiTransport, state.context);
    storeCodeDictionary(name, loaded.ok
      ? {
          dictionary: loaded.data,
          draft: defaultNewCodeDraft(),
          refusal: null,
          busy: false,
          error: null,
          read: true,
          storedCodeId: verdict.payload.codeId,
        }
      : { busy: false, error: loaded.error.code, storedCodeId: verdict.payload.codeId });
    codeDictionaryReopen(name);
  };

  /**
   * Report Groups host half: open reloads the stored outline, every other
   * action writes through the group contract and re-reads it, so the dialog
   * never shows a row the server does not hold.
   */
  const reportOrganizationsScopeKey = () => `${activeWorkspaceUserId || "anon"}:${state.context.project_id || "none"}`;
  const reportGroupsReopen = () => {
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, "report-groups", { notify: false });
  };
  const openReportGroups = async (): Promise<void> => {
    const key = reportOrganizationsScopeKey();
    if (reportGroupsKey !== key) reportGroupsState = null;
    reportGroupsKey = key;
    if (reportGroupsLoading) {
      reportGroupsReopen();
      return;
    }
    reportGroupsLoading = true;
    reportGroupsState = { ...currentReportGroupsState(), busy: true, error: null };
    reportGroupsReopen();
    try {
      const loaded = await loadReportGroups(aiTransport, state.context);
      reportGroupsState = reportGroupsReadResult(currentReportGroupsState(), loaded);
    } finally {
      reportGroupsLoading = false;
      reportGroupsReopen();
    }
  };
  const applyReportGroups = async (action: ReportGroupsAction, draft: ReportGroupsDraft, groupId?: string): Promise<void> => {
    const current = currentReportGroupsState();
    const store = (patch: Partial<ReportGroupsDialogState>) => {
      reportGroupsState = { ...current, busy: false, error: null, ...patch };
      reportGroupsReopen();
    };
    if (action === "reload") {
      await openReportGroups();
      return;
    }
    if (action === "cancel-edit" || action === "rename") {
      store({ draft });
      return;
    }
    if (action === "create") {
      if (!draft.groupId || !draft.name) {
        store({ draft, error: "REPORT_GROUP_ID_AND_NAME_REQUIRED" });
        return;
      }
      store({ draft, busy: true });
      const created = await createReportGroup(aiTransport, state.context, draft);
      if (!created.ok) {
        reportGroupsState = { ...currentReportGroupsState(), draft, busy: false, error: created.error };
        reportGroupsReopen();
        return;
      }
      const loaded = await loadReportGroups(aiTransport, state.context);
      reportGroupsState = loaded.ok
        ? { groups: loaded.groups, draft: { groupId: "", name: "", parentId: draft.parentId, position: draft.position + 1, editing: "" }, busy: false, error: null, loaded: true }
        : { ...currentReportGroupsState(), draft: { groupId: "", name: "", parentId: "", position: 0, editing: "" }, busy: false, error: loaded.error, loaded: false };
      reportGroupsReopen();
      return;
    }
    if (action === "update") {
      const targetId = draft.editing || groupId || "";
      const stored = current.groups.find((item) => item.groupId === targetId);
      if (!stored) {
        store({ draft, error: `REPORT_GROUP_NOT_FOUND: ${targetId}` });
        return;
      }
      store({ draft, busy: true });
      const updated = await updateReportGroup(aiTransport, state.context, { ...draft, groupId: targetId }, stored.revision);
      if (!updated.ok) {
        reportGroupsState = { ...currentReportGroupsState(), draft, busy: false, error: updated.error };
        reportGroupsReopen();
        return;
      }
      const loaded = await loadReportGroups(aiTransport, state.context);
      reportGroupsState = loaded.ok
        ? { groups: loaded.groups, draft: { ...draft, editing: "" }, busy: false, error: null, loaded: true }
        : { ...currentReportGroupsState(), draft, busy: false, error: loaded.error, loaded: false };
      reportGroupsReopen();
      return;
    }
    if (action === "delete" && groupId) {
      const stored = current.groups.find((item) => item.groupId === groupId);
      if (!stored) {
        store({ draft, error: `REPORT_GROUP_NOT_FOUND: ${groupId}` });
        return;
      }
      store({ draft, busy: true });
      const removed = await deleteReportGroup(aiTransport, state.context, groupId, stored.revision);
      if (!removed.ok) {
        reportGroupsState = { ...currentReportGroupsState(), draft, busy: false, error: removed.error };
        reportGroupsReopen();
        return;
      }
      const loaded = await loadReportGroups(aiTransport, state.context);
      reportGroupsState = loaded.ok
        ? { groups: loaded.groups, draft: draft.editing === groupId ? { ...draft, editing: "" } : draft, busy: false, error: null, loaded: true }
        : { ...currentReportGroupsState(), draft, busy: false, error: loaded.error, loaded: false };
      reportGroupsReopen();
      return;
    }
    if ((action === "move-up" || action === "move-down") && groupId) {
      const stored = current.groups.find((item) => item.groupId === groupId);
      if (!stored) {
        store({ draft, error: `REPORT_GROUP_NOT_FOUND: ${groupId}` });
        return;
      }
      // The plan writes each stored row's own name and parent (never the
      // editor draft), so an arrow can never rename or re-parent a group.
      const plans = planGroupMove(current.groups, groupId, action);
      if (!plans.length) return;
      store({ draft, busy: true });
      for (const plan of plans) {
        const moved = await updateReportGroup(
          aiTransport,
          state.context,
          { groupId: plan.row.groupId, name: plan.row.name, parentId: plan.row.parentId ?? "", position: plan.position, editing: "" },
          plan.row.revision,
        );
        if (!moved.ok) {
          reportGroupsState = { ...currentReportGroupsState(), draft, busy: false, error: moved.error };
          reportGroupsReopen();
          return;
        }
      }
      const loaded = await loadReportGroups(aiTransport, state.context);
      reportGroupsState = loaded.ok
        ? { groups: loaded.groups, draft, busy: false, error: null, loaded: true }
        : { ...currentReportGroupsState(), draft, busy: false, error: loaded.error, loaded: false };
      reportGroupsReopen();
      return;
    }
    store({ draft });
  };
  /**
   * Level Resources host half: open reads the catalogue contract once per
   * scope, the priority-* actions edit the draft locally, and Run writes the
   * eight dialog controls through the settings CAS, executes the one
   * authoritative leveled calculation, and reads the run's log document back —
   * the dialog never shows a result the register does not hold.
   */
  const levelResourcesReopen = () => {
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, "level-resources", { notify: false });
  };
  const currentLevelResourcesState = (): LevelResourcesDialogState =>
    levelResourcesState ?? defaultLevelResourcesState();
  const openLevelResources = async (): Promise<void> => {
    const key = reportOrganizationsScopeKey();
    if (levelResourcesKey !== key) levelResourcesState = null;
    levelResourcesKey = key;
    if (levelResourcesLoading) {
      levelResourcesReopen();
      return;
    }
    levelResourcesLoading = true;
    levelResourcesState = { ...currentLevelResourcesState(), busy: true, error: null };
    levelResourcesReopen();
    try {
      const catalogue = await loadLevelResourcesCatalogue(aiTransport, state.context);
      levelResourcesState = levelResourcesReadResult(currentLevelResourcesState(), { ok: true, catalogue });
    } catch (error) {
      levelResourcesState = levelResourcesReadResult(currentLevelResourcesState(), {
        ok: false,
        error: error instanceof Error ? error.message : "LEVEL_RESOURCES_UNAVAILABLE",
      });
    } finally {
      levelResourcesLoading = false;
      levelResourcesReopen();
    }
  };
  /**
   * Monitor Thresholds host half (Help v26 printed p.103 of 187, procedure printed p.46 of 61).
   * Opening reads the open project's threshold register; Monitor posts one immutable run per active
   * threshold through the shipped contract and then re-reads, so the dialog's counts come from the
   * store rather than from what the client hoped to write. A refusal keeps its code: the window
   * names the threshold that did not run instead of showing a batch that silently missed it.
   */
  const monitorThresholdsReopen = () => {
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, "monitor-thresholds", { notify: false });
  };
  const currentMonitorThresholdsState = (): MonitorThresholdsDialogState =>
    monitorThresholdsState ?? defaultMonitorThresholdsState();
  const openMonitorThresholds = async (): Promise<void> => {
    if (monitorThresholdsLoading) {
      monitorThresholdsReopen();
      return;
    }
    await applyMonitorThresholds("reload", { draft: currentMonitorThresholdsState().draft });
  };
  const applyMonitorThresholds = async (
    action: MonitorThresholdsAction,
    payload: MonitorThresholdsActionPayload,
  ): Promise<void> => {
    const current = currentMonitorThresholdsState();
    const draft = payload.draft ?? current.draft;
    // One read or batch at a time: a second submit while the first is in flight is folded into the
    // stored draft so the choice the user just made is the one the next repaint shows.
    if (monitorThresholdsLoading || current.busy) {
      monitorThresholdsState = { ...current, draft };
      return;
    }
    if (action === "reload") {
      monitorThresholdsLoading = true;
      monitorThresholdsState = { ...current, draft, busy: true, error: null };
      monitorThresholdsReopen();
      const reloaded = await loadThresholds(aiTransport, state.context);
      monitorThresholdsState = monitorThresholdsReadResult(current, reloaded.ok
        ? { ok: true, records: reloaded.data, draft }
        : { ok: false, error: reloaded.error.code, draft });
      monitorThresholdsLoading = false;
      monitorThresholdsReopen();
      return;
    }
    if (current.records === null) {
      // The register read has not landed yet. Running now would report a batch of zero thresholds as
      // a pass, so the window says what is missing instead.
      monitorThresholdsState = { ...current, draft, error: "THRESHOLDS_NOT_LOADED" };
      monitorThresholdsReopen();
      return;
    }
    monitorThresholdsState = { ...current, draft, busy: true, error: null, progress: null };
    monitorThresholdsReopen();
    const run = await monitorAllThresholds(
      aiTransport,
      state.context,
      current.records,
      draft,
      (done, total) => {
        monitorThresholdsState = {
          ...(monitorThresholdsState ?? current),
          progress: { done, total },
        };
        monitorThresholdsReopen();
      },
    );
    if (!run.ok) {
      // Nothing was written, so the previous run's outcome stays on screen: it still describes a
      // batch that happened, and replacing it with an empty block would read as "monitored nothing".
      monitorThresholdsState = {
        ...current,
        draft,
        busy: false,
        error: run.error.code,
        progress: null,
      };
      monitorThresholdsReopen();
      return;
    }
    // Re-read so the register the dialog counts is the register the server now holds: a monitored
    // threshold can raise an issue, and a count read from the pre-run list would be stale on repaint.
    const reread = await loadThresholds(aiTransport, state.context);
    monitorThresholdsState = monitorThresholdsReadResult(current, reread.ok
      ? { ok: true, records: reread.data, draft, result: run.data }
      : { ok: false, error: reread.error.code, draft, result: run.data });
    monitorThresholdsLoading = false;
    monitorThresholdsReopen();
  };
  const applyLevelResources = async (action: LevelResourcesAction, payload: LevelResourcesActionPayload): Promise<void> => {
    const current = currentLevelResourcesState();
    const store = (patch: Partial<LevelResourcesDialogState>) => {
      levelResourcesState = { ...current, ...patch };
      levelResourcesReopen();
    };
    if (action === "reload") {
      await openLevelResources();
      return;
    }
    if (action === "priority-add" && payload.fieldName) {
      store({
        draft: {
          ...current.draft,
          priorityRows: priorityRowAdd(current.draft.priorityRows, payload.fieldName, payload.sortOrder ?? "ASCENDING"),
        },
        runError: null,
      });
      return;
    }
    if (action === "priority-remove" && typeof payload.index === "number") {
      store({
        draft: {
          ...current.draft,
          priorityRows: priorityRowRemove(current.draft.priorityRows, payload.index),
        },
        runError: null,
      });
      return;
    }
    if (action === "priority-move" && typeof payload.index === "number") {
      store({
        draft: {
          ...current.draft,
          priorityRows: priorityRowMove(current.draft.priorityRows, payload.index, payload.direction === "down" ? "down" : "up"),
        },
        runError: null,
      });
      return;
    }
    if (action === "run") {
      const draft = payload.draft ?? current.draft;
      store({ draft, busy: true, error: null, runError: null });
      try {
        const saved = await loadStoredScheduleSettings(aiTransport, state.context);
        if (!saved) {
          store({ busy: false, runError: "PROJECT_SCHEDULE_SETTINGS_NOT_FOUND" });
          return;
        }
        const issues = levelingDraftIssues(draft, currentLevelResourcesState().catalogue);
        if (issues.length > 0) {
          store({ busy: false, runError: issues[0] });
          return;
        }
        const savedResult = await aiTransport.post<Record<string, unknown>, Record<string, unknown>>(
          `/api/projects/${encodeURIComponent(state.context.project_id)}/p6/schedule/settings`,
          buildSettingsBody(saved, draft),
          state.context,
          crypto.randomUUID(),
        );
        if (!savedResult.ok) {
          store({ busy: false, runError: savedResult.error.code });
          return;
        }
        const run = await runAuthoritativeSchedule(aiTransport, state.context, state.locale);
        const runIdentity = typeof run.data.calculation_run_identity === "string" ? run.data.calculation_run_identity : null;
        if (!runIdentity) {
          store({ busy: false, runError: "LEVELING_RUN_IDENTITY_MISSING", result: null });
          return;
        }
        const logResult = await aiTransport.get<unknown>(
          `/api/projects/${encodeURIComponent(state.context.project_id)}/p6/leveling-log/by-run/${encodeURIComponent(runIdentity)}`,
          state.context,
        );
        if (!logResult.ok) {
          store({ busy: false, runError: logResult.error.code, result: null });
          return;
        }
        store({ busy: false, result: parseLevelingLogDocument(logResult.data) });
      } catch (error) {
        store({ busy: false, runError: error instanceof Error ? error.message : "LEVEL_RESOURCES_RUN_FAILED" });
      }
      return;
    }
  };
  /**
   * File > Select Project Portfolio host half (Help v26 Alt-F, L; the dialog sentence is
   * pages.txt:2853-2862 and the procedure "Change the current portfolio" is pages.txt:6750-6759).
   * Open reads the session's portfolio contract; OK stores the choice and then applies Help's own
   * consequence in Help's order - the projects that are open close, and the Projects window
   * re-renders from the register the server narrowed through that choice. The dialog never shows
   * a portfolio the read did not return, and a stored preference is re-read from the server rather
   * than echoed from what was clicked.
   */
  const portfolioReopen = (): void => {
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, "select-portfolio", { notify: false });
  };
  const currentPortfolioState = (): PortfolioSelectionDialogState =>
    portfolioState ?? {
      selection: null,
      draftKey: ALL_PORTFOLIO_KEY,
      busy: false,
      loaded: false,
      error: null,
    };
  const openPortfolioPicker = async (): Promise<void> => {
    if (portfolioLoading) {
      portfolioReopen();
      return;
    }
    portfolioLoading = true;
    portfolioState = { ...currentPortfolioState(), busy: true, error: null };
    portfolioReopen();
    try {
      const selection = await loadPortfolioSelection(aiTransport, state.context);
      portfolioState = portfolioReadResult(currentPortfolioState(), { ok: true, selection });
    } catch (error) {
      portfolioState = portfolioReadResult(currentPortfolioState(), {
        ok: false,
        error: error instanceof Error ? error.message : "PORTFOLIO_SELECTION_UNAVAILABLE",
      });
    } finally {
      portfolioLoading = false;
      portfolioReopen();
    }
  };
  const applyPortfolioSelection = async (
    action: "select" | "reload",
    payload: { portfolioKey: string },
  ): Promise<void> => {
    const current = currentPortfolioState();
    if (action === "reload") {
      await openPortfolioPicker();
      return;
    }
    if (!current.selection) {
      portfolioReopen();
      return;
    }
    if (!current.selection.persisted) {
      portfolioState = { ...current, busy: false, error: "PORTFOLIO_STORE_UNAVAILABLE" };
      portfolioReopen();
      return;
    }
    if (payload.portfolioKey === current.selection.current) {
      // Help closes the open projects as a consequence of opening a portfolio. Choosing the
      // portfolio that is already current has no such consequence, so nothing is written and no
      // project is closed - the dialog just reports the state it read.
      portfolioReopen();
      return;
    }
    portfolioState = { ...current, draftKey: payload.portfolioKey, busy: true, error: null };
    portfolioReopen();
    try {
      const selection = await storePortfolioSelection(
        aiTransport,
        state.context,
        payload.portfolioKey,
      );
      portfolioState = {
        selection,
        draftKey: selection.current,
        busy: false,
        loaded: true,
        error: null,
      };
      // The Projects window renders the bootstrap's cached register, so it has to be re-read
      // before the close-all render or the narrowing would be invisible.
      await currentBootstrap?.refreshProjects();
      runDesktopCommand("project.close-all");
    } catch (error) {
      portfolioState = {
        ...currentPortfolioState(),
        busy: false,
        error: error instanceof Error ? error.message : "PORTFOLIO_SELECTION_STORE_FAILED",
      };
      portfolioReopen();
    }
  };
  /**
   * Tools > Summarize host half. `summarize_catalogue` is read once per project when
   * the dialog opens, the scope radio and the "Summarize to WBS Level" field edit the
   * draft locally, and Run POSTs `summarize_run_result` over the same route with the
   * compare-and-set revisions the read carried plus the tab set Help's Open Projects
   * half names. The register owns every rolled value: a refused run keeps the server's
   * stable code in `runError` instead of a result, and a successful one is followed by
   * a fresh read so the table shows what the store now holds.
   */
  const summarizeReopen = () => {
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, "summarize", { notify: false });
  };
  const currentSummarizeState = (): SummarizeDialogState => summarizeState ?? defaultSummarizeState();
  const openSummarize = async (scope?: SummarizeScope): Promise<void> => {
    const key = reportOrganizationsScopeKey();
    if (summarizeKey !== key) summarizeState = null;
    summarizeKey = key;
    const previous = currentSummarizeState();
    const requestedScope = scope ?? previous.draft.scope;
    if (summarizeLoading) {
      summarizeReopen();
      return;
    }
    summarizeLoading = true;
    summarizeState = { ...previous, draft: { ...previous.draft, scope: requestedScope }, busy: true, error: null };
    summarizeReopen();
    try {
      const catalogue = await loadSummarizeCatalogue(aiTransport, state.context);
      summarizeState = summarizeReadResult(currentSummarizeState(), requestedScope, { ok: true, catalogue });
    } catch (error) {
      summarizeState = summarizeReadResult(currentSummarizeState(), requestedScope, {
        ok: false,
        error: error instanceof Error ? error.message : "SUMMARIZE_CATALOGUE_UNAVAILABLE",
      });
    } finally {
      summarizeLoading = false;
      summarizeReopen();
    }
  };
  const applySummarize = async (action: SummarizeAction, payload: SummarizeActionPayload): Promise<void> => {
    const current = currentSummarizeState();
    const store = (patch: Partial<SummarizeDialogState>) => {
      summarizeState = { ...current, ...patch };
      summarizeReopen();
    };
    const draft = payload.draft ?? current.draft;
    if (action === "close") {
      // The shell has already dismissed the dialog. Keep the draft so the next
      // Alt-T, Z reopens on the choices the user left, then let the read refresh values.
      summarizeState = { ...current, draft };
      return;
    }
    if (action === "scope") {
      store({ draft, runError: null });
      return;
    }
    if (action === "reload") {
      await openSummarize(draft.scope);
      return;
    }
    if (action === "run") {
      if (!current.catalogue) {
        store({ draft, busy: false, runError: current.error ?? "SUMMARIZE_CATALOGUE_UNAVAILABLE" });
        return;
      }
      store({ draft, busy: true, error: null, runError: null });
      try {
        const issues = summarizeDraftIssues(draft, current.catalogue);
        if (issues.length > 0) {
          store({ busy: false, runError: issues[0].message });
          return;
        }
        const openProjectIds = projectTabsForShell().map((tab) => tab.id);
        const result = await runSummarize(
          aiTransport,
          state.context,
          buildSummarizeRunBody(draft, current.catalogue, openProjectIds),
          crypto.randomUUID(),
        );
        // Re-read the register so the table the user sees is the stored answer,
        // exactly as the catalogue read at open was. The run itself stays reported;
        // a failed follow-up read is shown as a read error, not as a failed run.
        let catalogueAfter = current.catalogue;
        let readError: string | null = null;
        try {
          catalogueAfter = await loadSummarizeCatalogue(aiTransport, state.context);
        } catch (error) {
          readError = error instanceof Error ? error.message : "SUMMARIZE_CATALOGUE_UNAVAILABLE";
        }
        summarizeState = {
          ...current,
          draft,
          catalogue: catalogueAfter,
          busy: false,
          error: readError,
          loaded: true,
          result,
          runError: null,
        };
      } catch (error) {
        // A rejected roll-up keeps the server's code (SUMMARIZE_REVISION_CONFLICT,
        // SUMMARIZE_STORE_UNAVAILABLE, a privilege denial) and no result, so the dialog
        // reports the failure instead of a run that did not happen.
        store({ busy: false, result: null, runError: error instanceof Error ? error.message : "SUMMARIZE_RUN_FAILED" });
      }
      summarizeReopen();
      return;
    }
    if (action === "remove") {
      // Ch. 11 printed p. 10: after a cleared box the rows "are not removed; you must remove them
      // manually". This is that step, and it is the only half of the sentence the run cannot do —
      // the POST's own delete is scoped to the modes the stored section marks. Like the run, the
      // receipt is reported first and then the register is re-read, so the table under it is what the
      // store holds rather than what the dialog computed from the answer.
      const modes = payload.removeModes ?? [];
      if (!current.catalogue) {
        store({ draft, busy: false, removalError: current.error ?? "SUMMARIZE_CATALOGUE_UNAVAILABLE" });
        return;
      }
      if (modes.length === 0) {
        // Refused here for the reason the server refuses it: an unnamed removal would have to read as
        // "every mode", and neither the page nor the register says that.
        store({ draft, busy: false, removal: null, removalError: "SUMMARIZE_REMOVAL_MODES_REQUIRED" });
        return;
      }
      store({ draft, busy: true, error: null, removal: null, removalError: null });
      try {
        const removal = await removeSummarizeSpreads(
          aiTransport,
          state.context,
          buildSummarizeRemovalBody(modes, current.catalogue),
        );
        let catalogueAfter = current.catalogue;
        let readError: string | null = null;
        try {
          catalogueAfter = await loadSummarizeCatalogue(aiTransport, state.context);
        } catch (error) {
          readError = error instanceof Error ? error.message : "SUMMARIZE_CATALOGUE_UNAVAILABLE";
        }
        summarizeState = {
          ...current,
          draft,
          catalogue: catalogueAfter,
          busy: false,
          error: readError,
          loaded: true,
          result: null,
          runError: null,
          removal,
          removalError: null,
        };
      } catch (error) {
        // A refused removal deleted nothing, so the rows stay on screen and the stable code
        // (SUMMARIZE_REVISION_CONFLICT, PRIVILEGE_DENIED, a privilege the profile lacks) is the
        // statement of why.
        store({
          busy: false,
          removal: null,
          removalError: error instanceof Error ? error.message : "SUMMARIZE_REMOVAL_FAILED",
        });
      }
      summarizeReopen();
      return;
    }
  };
  const reportBatchesReopen = () => {
    renderAppPreservingDrafts(container, state, persistence);
    openDesktopDialog(desktopHost, "report-batches", { notify: false });
  };
  const openReportBatches = async (): Promise<void> => {
    const key = reportOrganizationsScopeKey();
    if (reportBatchesKey !== key) reportBatchesState = null;
    reportBatchesKey = key;
    if (reportBatchesLoading) {
      reportBatchesReopen();
      return;
    }
    reportBatchesLoading = true;
    reportBatchesState = { ...currentReportBatchesState(), busy: true, error: null };
    reportBatchesReopen();
    try {
      const loaded = await loadReportBatchModel(aiTransport, state.context);
      reportBatchesState = reportBatchesReadResult(currentReportBatchesState(), loaded);
    } finally {
      reportBatchesLoading = false;
      reportBatchesReopen();
    }
  };
  const applyReportBatches = async (action: ReportBatchesAction, draft: ReportBatchesDraft, batchId?: string): Promise<void> => {
    const current = currentReportBatchesState();
    const store = (patch: Partial<ReportBatchesDialogState>) => {
      reportBatchesState = { ...current, busy: false, error: null, ...patch };
      reportBatchesReopen();
    };
    if (action === "reload") {
      await openReportBatches();
      return;
    }
    if (action === "cancel-edit" || action === "rename" || action === "member-add" || action === "member-remove" || action === "member-up" || action === "member-down") {
      store({ draft });
      return;
    }
    if (action === "create") {
      if (!draft.batchId || !draft.name || !draft.reportIds.length) {
        store({ draft, error: "REPORT_BATCH_ID_NAME_AND_MEMBERS_REQUIRED" });
        return;
      }
      store({ draft, busy: true });
      const created = await createReportBatch(aiTransport, state.context, draft);
      if (!created.ok) {
        reportBatchesState = { ...currentReportBatchesState(), draft, busy: false, error: created.error };
        reportBatchesReopen();
        return;
      }
      const loaded = await loadReportBatchModel(aiTransport, state.context);
      reportBatchesState = loaded.ok
        ? { batches: loaded.batches, reports: loaded.reports, draft: { batchId: "", name: "", reportIds: [], editing: "" }, results: null, busy: false, error: null, loaded: true }
        : { ...currentReportBatchesState(), draft: { batchId: "", name: "", reportIds: [], editing: "" }, busy: false, error: loaded.error, loaded: false };
      reportBatchesReopen();
      return;
    }
    if (action === "save") {
      const targetId = draft.editing || batchId || "";
      const stored = current.batches.find((item) => item.batchId === targetId);
      if (!stored) {
        store({ draft, error: `REPORT_BATCH_NOT_FOUND: ${targetId}` });
        return;
      }
      store({ draft, busy: true });
      const updated = await updateReportBatch(aiTransport, state.context, { ...draft, batchId: targetId }, stored.revision);
      if (!updated.ok) {
        reportBatchesState = { ...currentReportBatchesState(), draft, busy: false, error: updated.error };
        reportBatchesReopen();
        return;
      }
      const loaded = await loadReportBatchModel(aiTransport, state.context);
      reportBatchesState = loaded.ok
        ? { batches: loaded.batches, reports: loaded.reports, draft: { ...draft, editing: "" }, results: null, busy: false, error: null, loaded: true }
        : { ...currentReportBatchesState(), draft, busy: false, error: loaded.error, loaded: false };
      reportBatchesReopen();
      return;
    }
    if (action === "delete" && batchId) {
      const stored = current.batches.find((item) => item.batchId === batchId);
      if (!stored) {
        store({ draft, error: `REPORT_BATCH_NOT_FOUND: ${batchId}` });
        return;
      }
      store({ draft, busy: true });
      const removed = await deleteReportBatch(aiTransport, state.context, batchId, stored.revision);
      if (!removed.ok) {
        reportBatchesState = { ...currentReportBatchesState(), draft, busy: false, error: removed.error };
        reportBatchesReopen();
        return;
      }
      const loaded = await loadReportBatchModel(aiTransport, state.context);
      reportBatchesState = loaded.ok
        ? { batches: loaded.batches, reports: loaded.reports, draft: draft.editing === batchId ? { ...draft, editing: "" } : draft, results: null, busy: false, error: null, loaded: true }
        : { ...currentReportBatchesState(), draft, busy: false, error: loaded.error, loaded: false };
      reportBatchesReopen();
      return;
    }
    if (action === "run" && batchId) {
      if (!current.batches.some((item) => item.batchId === batchId)) {
        store({ draft, error: `REPORT_BATCH_NOT_FOUND: ${batchId}` });
        return;
      }
      store({ draft, busy: true });
      const run = await runReportBatch(aiTransport, state.context, batchId);
      reportBatchesState = run.ok
        ? { ...currentReportBatchesState(), draft, busy: false, error: null, results: run.run }
        : { ...currentReportBatchesState(), draft, busy: false, error: run.error };
      reportBatchesReopen();
      return;
    }
    store({ draft });
  };

  // CB-64 / CB-61: one read of the rail document feeds both the View > Toolbars rows and the lock checkmark, so a
  // menu can never report a state the toolbars themselves do not have.
  const railToolbarConfig: ToolbarWorkspaceConfig = activeWorkspaceUserId
    ? readToolbarConfig(activeWorkspaceUserId, toolbarWorkspaceKey(state.context.project_id))
    : defaultToolbarConfig();
  const railToolbars = toolbarFamilyRows(railToolbarConfig);

  // CB-69 — Help's band is derived from what the operator already sees, never stored: the data date, the
  // displayed timescale and the number of increments (:15046-15048, :15107-15112). It is computed here even
  // while the feature is off so the Tools rail can decide whether its icon is enabled, and so a press paints
  // the band the same ruler would have drawn a moment earlier.
  const spotlightBand = spotlightWindow(projectDataDate ?? null, state.ganttScale, state.spotlightSpan);

  renderDesktopShell(
    desktopHost,
    {
      locale: state.locale,
      activeWindow: state.activeMenu,
      openWindows: getOpenWindows(),
      // WS-011: while the area is tiled the shell's own strip is gone and each group paints its tabs.
      tabGroups: getTabGroupArrangement(state.context.project_id, getOpenWindows(), state.activeMenu),
      projectTabs: projectTabsForShell(),
      recentProjects: recentProjectsForShell(),
      // ADM-004o: the portfolio's own project rows for the Welcome dialog's Open Existing list.
      welcomeProjects: welcomeProjectsForShell(),
      // Tools > Launching External Applications: the rows are the administrator's dictionary as the
      // server listed and ranked them, including the two Help disabled states.
      externalApplications: activeExternalApplications,
      // ADM-004b: the Admin Preferences Online Help pair the Help menu and F1 obey.
      onlineHelp: activeOnlineHelpFor(state.context.project_id),
      // Project > Set Default Project shows whether the open project already is
      // the one this browser opens next.
      defaultProjectId: activeWorkspaceUserId ? readDefaultProject(activeWorkspaceUserId) : null,
      capabilities: {
        canUndoLayout: Boolean(historyView?.canUndo),
        canRedoLayout: Boolean(historyView?.canRedo),
        hasWbs: state.wbsNodes.length > 0,
        hasSelectedActivity: Boolean(state.selectedActivityId),
        hasMultiSelection: selectedActivityIdList(state).length > 1,
        hasActivities: state.activities.length > 0,
        hasRelationships: state.relationships.length > 0,
        // Help's Dissolve precondition for the row the shell acts on
        // (pages.txt:11287-11288), computed from the relationships this session loaded so the
        // Edit menu row, the rail icon and the activity context menu state one rule.
        dissolveRefusal: dissolveRefusal(state.selectedActivityId, state.relationships),
        hasAssignmentPeriods: activeActivityUsageSource(state.context.project_id).periods.length > 0,
        hasMultipleWindows: getOpenWindows().length > 1,
        canOpenFieldChooser: Boolean(state.p6Layout && state.p6FieldRegistry),
        hasLayout: Boolean(state.p6Layout),
        groupByWbs: state.activityGroupBy === "wbs",
        canWrite: canWriteProject(activeWorkspaceRoles),
        hasClipboard: hasActivityClipboard(state.context.project_id),
        canAdminister: canAdministerProject(activeWorkspaceRoles),
      },
      hiddenToolbarGroups: activeWorkspaceUserId ? readHiddenToolbarGroups(activeWorkspaceUserId) : [],
      // CB-61: the View-menu checkmark and the rails read one persisted document, so the row cannot
      // drift from what the rail menu is actually enforcing.
      toolbarsLocked: railToolbarConfig.locked,
      // CB-64: Help's View > Toolbars rows are the same document's families, in the order the rails paint them.
      railToolbars,
      ganttVisible: state.visiblePanels.gantt,
      // CB-69 — Help's View > Progress Spotlight row carries a checkmark (its Tools Toolbar row says the
      // feature is enabled or disabled, :3156), so the menu and the rail are handed the same two values the
      // Gantt is painted from rather than a copy the shell could fall behind.
      progressSpotlight: state.progressSpotlight,
      spotlightBand,
      autoReorgDisabled: autoReorg.disabledWindows(),
      dirtyWindows: workspaceHasPendingEdits(container) ? [state.activeMenu] : [],
      project: chromeProject,
      layout: chromeLayout,
      sortColumns: state.columns.map((column) => ({ id: column.id, label: activeIndustryLabel(column.label) })),
      sortColumnId: state.activitySort?.columnId ?? null,
      sortDirection: state.activitySort?.direction ?? "asc",
      sortLevels: state.activitySortLevels,
      groupLevels: state.activityGroupLevels,
      presentation: visualPreferences.presentation,
      detailsVisible: state.visiblePanels.details && !(state.activeMenu === "schedule" && readWorkspaceBottomLayout(state, activeActivityUsageSource(state.context.project_id)) === "none"),
      activityTopLayout: state.activeMenu === "schedule" ? readWorkspaceTopLayout(state, activeActivityUsageSource(state.context.project_id)) : undefined,
      activityBottomLayout: state.activeMenu === "schedule" ? readWorkspaceBottomLayout(state, activeActivityUsageSource(state.context.project_id)) : undefined,
      theme: activeWorkspaceTheme,
      dataAvailability: presentationDataAvailability(state.activities),
      dataDate: projectDataDate,
      activities: state.activities,
      wbsNodes: state.wbsNodes,
      // Edit > User Preferences previews on the project's own calendar: its date
      // system and the Hours per Time Period the snapshot declares.
      calendarMode: state.calendarMode,
      calendarFactors: state.projectCalendar?.factors ?? null,
      shortcutOverrides: activeWorkspaceUserId ? readShortcutOverrides(activeWorkspaceUserId) : {},
      // Help p.66 Page Setup: the printed paper is a per-user, per-project choice.
      // Reading it here also re-applies the rules, so a restored session prints the
      // way the dialog last left it even when the user never opens it again.
      pageSetup,
      pageSetupTab,
      // ADM-004o: the Email, Assistance and Startup tabs of the same dialog edit this record, so the
      // panels are drawn from what the account stored rather than from the shipped defaults.
      userPreferences: currentUserPreferences(),
      // Tools > Check Schedule (Help p.34): the sheet is per user and project;
      // the report is this session's, produced by the real schedule engine.
      scheduleCheck: (() => {
        const projectId = state.context.project_id;
        const key = scheduleCheckKey(activeWorkspaceUserId, projectId);
        return {
          tab: scheduleCheckTab,
          settings: readScheduleCheckSettings(activeWorkspaceUserId, projectId),
          projects: projectTabsForShell().map((tab) => ({ id: tab.id, label: tab.name })),
          copyFromProjectId: projectId,
          reportFileName: scheduleCheckFileNames.get(key) ?? scheduleCheckDefaultFileName(projectId),
          report: scheduleCheckReports.get(key) ?? null,
          running: scheduleCheckRunning,
          error: scheduleCheckError,
        } satisfies ScheduleCheckDialogState;
      })(),
      // Tools > Report Wizard: the draft plus whatever the report catalogue and
      // the stored report list returned when the dialog was opened.
      reportWizard: currentReportWizardState(),
      // Tools > Report Groups / Batch Reports: the stored outline and registry
      // the organization contract served on open, plus the draft being edited.
      reportGroups: currentReportGroupsState(),
      reportBatches: currentReportBatchesState(),
      // Tools > Level Resources: the catalogue contract and draft the host owns;
      // without this pass the dialog would forever show its loading state.
      levelResources: currentLevelResourcesState(),
      // File > Select Project Portfolio: the session's portfolio rows and current choice,
      // read by the host. Without this pass the dialog would forever show its loading state.
      portfolio: currentPortfolioState(),
      // Tools > Summarize: the p6-summarize.v1 catalogue, the scope the fly-out chose
      // and the draft the host owns; without this pass the dialog would forever show
      // its loading state.
      summarize: currentSummarizeState(),
      // Tools > Publish > Activity Layouts / Tracking Layouts: the two stored layout
      // registers the host read, the picks and sort of the open display, and the snapshot
      // files this session wrote. Without this pass the dialogs show their loading state.
      publishActivityLayouts: currentPublishLayouts("activity"),
      publishTrackingLayouts: currentPublishLayouts("tracking"),
      // Tools > Monitor Thresholds: the register the host read on open, the stored draft and the
      // last batch's result. Witness run 4 caught this pass missing - the host did read the register
      // and did store the answer, but the renderer never received it, so the dialog kept painting
      // "Loading the project's thresholds…" with Monitor disabled forever.
      monitorThresholds: currentMonitorThresholdsState(),
      // Enterprise > Resource Codes / Project Codes / Global Activity Codes: the dictionary the
      // host read and the create draft each window is holding. Without this pass the dialogs
      // show their loading state forever. Built from the family so the third window cannot be
      // left out of the render while it is still in the type.
      codeDictionaries: Object.fromEntries(
        CODE_DICTIONARY_DIALOGS.map((dialog) => [dialog, currentCodeDictionaryState(dialog)]),
      ),
    },
    {
      onWindowOpen: activateWindow,
      onWindowClose: closeDesktopWindow,
      onWindowReorder: reorderDesktopWindows,
      onProjectTabOpen: switchProjectTab,
      onProjectTabClose: closeProjectTab,
      // Tools > Launching External Applications (Help v26 Ch.11, row 113). The shell hands over the
      // dictionary identity of the pressed row only; the seven tags, the substituted tokens and the
      // not-performed execution all come back from /resolve, so the window cannot display a command
      // line this client assembled — and owner decision D1 means it never claims one ran.
      onExternalApplicationLaunch: (entry) => {
        mountWorkspaceExternalApplicationLaunchDialog({
          transport: new FetchApiTransport(window.location.origin),
          context: state.context,
          locale: state.locale,
          entry,
          selection: externalApplicationLaunchSelection({
            openProjectIds: openProjectIdsForShell(state.context),
            selectedProjectId: state.context.project_id,
            selectedBaselineId: activeBaselineFactsFor(state.context)?.baselineId,
            projectCodes: (currentBootstrap?.openableProjects() ?? [])
              .map((project) => project.project_id),
            locale: state.locale,
          }),
        });
      },
      onCommand: runDesktopCommand,
      onLayoutOptions: applyLayoutOptions,
      // Edit > User Preferences > Password tab (Help ch.2 printed pages 83-84).
      // The reveal reads the rule the server will apply; OK posts the credential
      // change. Neither goes through the layout patch, and no re-render follows,
      // because the answer has to stay on the open dialog the user is looking at.
      onAccountPasswordReveal: () => { void loadAccountPasswordRule(() => accountPasswordPanelOf(desktopHost)); },
      onAccountPassword: (entry) => { void submitAccountPasswordPanel(() => accountPasswordPanelOf(desktopHost), entry); },
      // Page Setup is browser-local too: store the paper contract, write the @page
      // rules the print pass reads, then re-render so the dialog reopens with the
      // values the user just applied. Help p.111 "Apply: Click to see your selections
      // without closing this dialog box" adds one more step: the rules are re-applied
      // after this render, because a fit-to-pages number measured before the surface was
      // rebuilt measures the page the user has just changed.
      // The reopen belongs to Apply alone. The shell closes the dialog before it notifies for every
      // other button, so reopening here undid OK: the press applied the contract and the dialog was
      // on screen again in the same tick, which is why OK looked ineffective.
      onPageSetup: (setup, tab, keepOpen) => {
        pageSetupTab = tab ?? pageSetupTab;
        storePageSetup(state.context.project_id, setup);
        renderAppPreservingDrafts(container, state, persistence);
        applyPageSetup(setup);
        if (keepOpen) openDesktopDialog(desktopHost, "page-setup");
      },
      /**
       * ADM-004o — Edit > User Preferences OK for the three register tabs. The shell already refused
       * anything secret-shaped or half-entered, so what arrives here is a record the module would
       * itself have read back. Storing it re-renders, which is what makes the effect visible without a
       * reload: the wizard boxes decide the next New Activity or New Resource press, and the Startup
       * Window decides the next boot. CUBI writes nothing to the server here — there is no user-tier
       * preference route, and inventing one would be a second register beside the browser's.
       *
       * TB-FUNC-02f: the repaint publishes `currentWorkspaceState`, not the `state` this options object
       * was built for. The shell keeps the callback from the render that opened the dialog, so an
       * operator who selects a row while the dialog is open - or whose click wins the race with this
       * repaint - would have that click published over by a snapshot older than the screen, and the
       * eight selection-dependent icons would then honestly refuse a row nobody released. The measured
       * case was OK followed immediately by selecting A190: the row reported aria-selected="true" and
       * stood unselected 300 ms later. Same rule the background reads already follow (:8338, :8343).
       */
      onUserPreferences: (preferences) => {
        if (!activeWorkspaceUserId) return;
        writeUserPreferences(activeWorkspaceUserId, preferences);
        renderAppPreservingDrafts(container, currentWorkspaceState ?? state, persistence);
      },
      /**
       * ADM-004o: the Welcome dialog's pressed button, each one handed to the surface that already
       * performs it — Help's four actions (engineering:37562-37578) are four real commands here rather
       * than four labels over one no-op. "Do not show this window again" is the dialog's own write: it
       * rewrites the account's record with only that field changed, because the Welcome form carries no
       * preference fields at all and parsing it as one would have cleared the mail profile.
       */
      onWelcome: (action, payload) => {
        if (payload.dontShow && activeWorkspaceUserId) {
          writeUserPreferences(activeWorkspaceUserId, withWelcomeSuppressed(currentUserPreferences()));
        }
        if (action === "portfolio") {
          void openPortfolioPicker();
          return;
        }
        if (action === "create") {
          // The one project creation form this build has lives on the projects page (main.ts
          // appendCreateProjectForm), so the button goes there instead of claiming a wizard.
          window.location.assign(publicHomeHref());
          return;
        }
        if (action === "last") {
          const last = recentProjectsForShell()[0];
          if (last) switchProjectTab(last.id);
          else if (payload.dontShow) renderAppPreservingDrafts(container, state, persistence);
          return;
        }
        if (action === "open") {
          const wanted = payload.projectId.trim();
          // The dialog lists rows the host read from the register; an id outside that list opens
          // nothing, and a real one runs the same canonical switch the project tab strip runs.
          if (wanted && welcomeProjectsForShell().some((project) => project.id === wanted)) {
            switchProjectTab(wanted);
            return;
          }
          renderAppPreservingDrafts(container, state, persistence);
          return;
        }
        if (payload.dontShow) renderAppPreservingDrafts(container, state, persistence);
      },
      /**
       * Tools > Check Schedule. "run" saves the sheet, runs the authoritative
       * schedule query and renders the engine's own findings against the user's
       * targets; "save" stores the sheet; "default" restores Help's shipped
       * values; "copy" loads the source project's sheet; "report" downloads the
       * produced report as CSV.
       */
      onScheduleCheck: (action, payload) => {
        const projectId = state.context.project_id;
        const key = scheduleCheckKey(activeWorkspaceUserId, projectId);
        scheduleCheckTab = payload.tab;
        scheduleCheckError = null;
        if (payload.reportFileName.trim()) scheduleCheckFileNames.set(key, payload.reportFileName.trim());
        const reopen = () => {
          renderAppPreservingDrafts(container, state, persistence);
          openDesktopDialog(desktopHost, "check-schedule");
        };
        if (action === "default") {
          writeScheduleCheckSettings(activeWorkspaceUserId, projectId, defaultScheduleCheckSettings());
          scheduleCheckReports.delete(key);
          scheduleCheckFileNames.delete(key);
          reopen();
          return;
        }
        if (action === "copy") {
          if (payload.copyFromProjectId && payload.copyFromProjectId !== projectId) {
            const source = readScheduleCheckSettings(activeWorkspaceUserId, payload.copyFromProjectId);
            writeScheduleCheckSettings(activeWorkspaceUserId, projectId, source);
          }
          reopen();
          return;
        }
        if (action === "report") {
          const report = scheduleCheckReports.get(key);
          if (report) {
            const requested = scheduleCheckFileNames.get(key) || scheduleCheckDefaultFileName(projectId);
            const saved = scheduleCheckSavedNames.get(key) ?? new Set<string>();
            // Help: without "Overwrite existing", a name already used gets a timestamp.
            let fileName = requested;
            if (!payload.overwrite && saved.has(requested)) {
              const dot = requested.lastIndexOf(".");
              const stamp = new Date().toISOString().slice(11, 19).replace(/:/g, "");
              fileName = dot > 0
                ? `${requested.slice(0, dot)}-${stamp}${requested.slice(dot)}`
                : `${requested}-${stamp}`;
            }
            downloadScheduleCheckReport(fileName, report);
            saved.add(fileName);
            scheduleCheckSavedNames.set(key, saved);
          }
          return;
        }
        // Save and Check Schedule both persist the sheet, which is Help's own
        // wording for the Check Schedule button.
        writeScheduleCheckSettings(activeWorkspaceUserId, projectId, payload.settings);
        if (action !== "run") {
          reopen();
          return;
        }
        scheduleCheckRunning = true;
        reopen();
        void (async () => {
          try {
            const run = await runAuthoritativeSchedule(aiTransport, state.context, state.locale);
            const check = extractScheduleCheck(run.data);
            if (!check) throw new Error("SCHEDULE_CHECK_MISSING");
            scheduleCheckReports.set(key, evaluateScheduleCheck(check, payload.settings));
          } catch (error) {
            scheduleCheckError = error instanceof Error ? error.message : String(error);
          } finally {
            scheduleCheckRunning = false;
            reopen();
          }
        })();
      },
      onLocaleChange: (locale) => changeLocale(locale),
      /**
       * Tools > Report Wizard. The dialog renders nothing it has not been told,
       * so opening it triggers the two catalogue reads the report contract
       * serves; every later step is a local edit over that model.
       */
      onDialogOpen: (name) => {
        if (name === "report-wizard") void openReportWizard();
        if (name === "report-groups") void openReportGroups();
        if (name === "report-batches") void openReportBatches();
        if (name === "level-resources") void openLevelResources();
        // Tools > Monitor Thresholds reads the register on open, so the dialog never counts a
        // threshold the store does not hold.
        if (name === "monitor-thresholds") void openMonitorThresholds();
        if (name === "select-portfolio") void openPortfolioPicker();
        if (name === "summarize") void openSummarize();
        // Tools > Publish > Activity Layouts / Tracking Layouts read their own register on
        // open, so the dialog never renders a layout the stored contract does not hold.
        if (name === "publish-activity-layouts") void openPublishLayouts("activity");
        if (name === "publish-tracking-layouts") void openPublishLayouts("tracking");
        // The three dictionary windows each read the stored code dictionary on open, so none of
        // them can list a code the table lacks. The predicate, not a name list: a window added
        // to the family has to fetch like the others.
        if (isCodeDictionaryDialog(name)) void openCodeDictionary(name);
        // publish-announcement is static: the announcement dialog has no fetch.
      },
      onCodeDictionary: (name, action, draft) => {
        void applyCodeDictionary(name, action, draft);
      },
      onReportWizard: (action, payload) => {
        void applyReportWizard(action, payload);
      },
      onReportGroups: (action, draft, groupId) => {
        void applyReportGroups(action, draft, groupId);
      },
      onReportBatches: (action, draft, batchId) => {
        void applyReportBatches(action, draft, batchId);
      },
      onLevelResources: (action, payload) => {
        void applyLevelResources(action, payload);
      },
      onMonitorThresholds: (action, payload) => {
        void applyMonitorThresholds(action, payload);
      },
      onPortfolio: (action, payload) => {
        void applyPortfolioSelection(action, payload);
      },
      onSummarize: (action, payload) => {
        void applySummarize(action, payload);
      },
      onPublishLayouts: (kind, action, payload) => {
        void applyPublishLayouts(kind, action, payload);
      },
      onHome: goWorkspaceHome,
      // Rebinding is a browser-local preference: persist it, then re-render so
      // the key handler and the catalogue use the same effective chords, and
      // reopen the dialog at the same place.
      onShortcutOverridesChange: (next) => {
        if (!activeWorkspaceUserId) return;
        rememberShortcutOverrides(activeWorkspaceUserId, next);
        renderAppPreservingDrafts(container, state, persistence);
        openDesktopDialog(desktopHost, "shortcuts");
      },
    },
  );
  // ADM-004o row 116: Application > "Show the Issue Navigator Dialog at Startup" and "Show the
  // Welcome Dialog at Startup" (pages.txt:2336-2343) have to be visible on a boot, which is the only
  // moment Help's sentence is about. One-shot at module level, so the re-render every command causes
  // does not raise a dialog the user has just closed.
  applyStartupDialogs(desktopHost, runDesktopCommand);
  const activeTitle = WINDOW_TITLES[state.activeMenu];
  desktopStatus.innerHTML = renderStatusBar({
    locale: state.locale,
    project: chromeProject,
    layout: chromeLayout,
    activeWindowTitle: translateWorkspaceUiText(state.locale, activeTitle.en, activeTitle.fa),
    openWindowCount: getOpenWindows().length,
  });

  const requestLayoutRevisions = (layout: LayoutDefinition): Promise<LayoutDefinition[]> => {
    const history = getLayoutHistory(state.context, layout);
    if (history.revisions) return Promise.resolve(history.revisions);
    if (!history.revisionRequest) {
      const epoch = history.revisionEpoch;
      const request = loadP6LayoutRevisions(aiTransport, state.context, layout.scope, layout.view_id)
        .then((loaded) => {
          if (history.revisionEpoch === epoch) {
            history.revisions = loaded;
            history.revisionLoadFailed = false;
          }
          return loaded;
        });
      history.revisionRequest = request;
      const release = () => {
        if (history.revisionRequest === request) history.revisionRequest = null;
      };
      void request.then(release, release);
    }
    return history.revisionRequest;
  };

  const invalidateLayoutRevisions = (history: LayoutHistoryState): void => {
    history.revisionEpoch += 1;
    history.revisions = null;
    history.revisionRequest = null;
    history.revisionLoadFailed = false;
  };

  const reloadLatestLayout = async (scope: LayoutDefinition["scope"], viewId: string): Promise<boolean> => {
    const latest = await persistence.load(scope, viewId);
    if (!latest || !state.p6FieldRegistry) return false;
    const latestHistory = getLayoutHistory(state.context, latest);
    latestHistory.noticeKey = "conflict";
    invalidateLayoutRevisions(latestHistory);
    renderApp(container, setP6Presentation(state, state.p6FieldRegistry, latest), persistence);
    return true;
  };

  const reportLayoutFailure = async (error: unknown): Promise<void> => {
    const code = error instanceof Error ? error.message : "";
    console.error("P6 layout save failed", error);
    const failedLayout = state.p6Layout;
    if (failedLayout) {
      const failedHistory = getLayoutHistory(state.context, failedLayout);
      failedHistory.undo.length = 0;
      failedHistory.redo.length = 0;
      // Both codes mean the client's base no longer matches the stored head:
      // another writer published this revision (immutable) or moved further
      // ahead (conflict). Reloading the head is the only safe recovery.
      const staleBase = code === "REVISION_CONFLICT" || code === "IMMUTABLE_LAYOUT_REVISION";
      failedHistory.noticeKey = staleBase ? "conflict" : "failed";
      if (staleBase) {
        try {
          if (await reloadLatestLayout(failedLayout.scope, failedLayout.view_id)) return;
        } catch (reloadError) {
          console.error("P6 layout reload failed", reloadError);
        }
      }
    }
    renderApp(container, state, persistence);
  };

  const commitLayout = async (next: WorkspaceState): Promise<LayoutDefinition | null> => {
    if (!next.p6Layout || !next.p6FieldRegistry) return null;
    try {
      const saved = await persistence.save(withCollapsedWbsMetadata(
        presentationMetadata(next.p6Layout),
        getCollapsedWbsIds(next.context.project_id),
      ));
      const savedHistory = getLayoutHistory(next.context, saved);
      const previous = currentWorkspaceState?.p6Layout ?? state.p6Layout;
      if (previous) savedHistory.undo.push(previous);
      savedHistory.redo.length = 0;
      savedHistory.noticeKey = null;
      invalidateLayoutRevisions(savedHistory);
      /**
       * TB-FUNC-02f — the paint takes the selection from the screen, not from the snapshot the write started
       * with. `next` was read before `persistence.save` was awaited, and that round trip measured 1.4 s on the
       * served preview, so a row clicked while the layout POST was in flight was painted back to unselected by
       * this line. Measured with the paint primitives instrumented (`renderMainWorkspace` rebuilding
       * `div.workspace` from `commitLayout` ← `publishPreference`, stack in the leg-13 rehearsal log): the click
       * reached the DOM - aria-selected="true" - and 300 ms later the row stood unselected with nothing failing.
       * Only the layout travels in this write, so the layout is what this paint may change; the selection the
       * operator made since the snapshot is carried over by the same helper the WBS re-read uses, which also
       * keeps `selectedActivityId` and `selectedActivityIds` agreeing so a selected row never refuses its own
       * commands. Like there, a live screen holding no selection leaves `next` alone rather than re-selecting.
       */
      renderApp(
        container,
        carryActivitySelection(setP6Presentation(next, next.p6FieldRegistry, saved), currentWorkspaceState ?? next),
        persistence,
      );
      // Wait for the revision repaint this render queued (or one it inherited),
      // so callers treat the write as published only after the workspace settled.
      await pendingLayoutRevisionRepaint;
      return saved;
    } catch (error) {
      await reportLayoutFailure(error);
      return null;
    }
  };

  const saveCurrentLayout = async (name?: string): Promise<void> => {
    if (!state.p6Layout || !state.p6FieldRegistry) return;
    const saved = await queueLayoutPublish(async () => {
      // Same reason as the preference apply: the base has to be the revision this page holds when the
      // write runs, so a Save pressed right after a dialog Apply appends rather than clashes.
      const current = currentWorkspaceState ?? state;
      if (!current.p6Layout || !current.p6FieldRegistry) return null;
      const base = current.p6Layout;
      const layoutName = name ?? (typeof base.metadata?.layoutName === "string" && base.metadata.layoutName.trim()
        ? base.metadata.layoutName
        : "Activity Layout");
      const networkLayout = buildActivityNetworkLayoutMetadata(container, current, layoutName);
      const bumped = withGroupSortMetadata({
        ...base,
        revision: base.revision + 1,
        metadata: {
          ...(base.metadata ?? {}),
          ...(name ? { layoutName: name } : {}),
          presentation: visualPreferences.presentation,
          presentationUpdatedAt: visualPreferences.updatedAt,
          activityNetwork: networkLayout,
        },
      }, current.activityGroupBy, current.activitySortLevels, Date.now(), current.activityGroupLevels);
      return commitLayout(setP6Presentation(current, current.p6FieldRegistry, bumped));
    });
    if (saved) {
      layoutPreviewBase = null;
      layoutPreviewScope = null;
      layoutPreviewContextKey = null;
      rememberStoredLayoutSelection(state.context, saved);
    }
  };

  /**
   * Save As copies the current columns and presentation into the user layout
   * scope under a new name, so the project layout is never overwritten. It is a
   * real write: the server assigns the next revision. The store keys layouts by
   * project and scope, so "user" names the scope, not a per-user partition.
   */
  const saveLayoutAs = async (name: string): Promise<void> => {
    const base = currentWorkspaceState?.p6Layout ?? state.p6Layout;
    const registry = currentWorkspaceState?.p6FieldRegistry ?? state.p6FieldRegistry;
    if (!base || !registry) return;
    const targetScope: StoredLayoutScope = "user";
    try {
      const catalog = await loadLayoutCatalog(aiTransport, state.context, base.view_id);
      const existing = catalog[targetScope];
      const snapshot = currentWorkspaceState ?? state;
      const saved = await persistence.save(withCollapsedWbsMetadata(withGroupSortMetadata({
        schema_version: base.schema_version,
        scope: targetScope,
        view_id: base.view_id,
        revision: existing ? existing.revision + 1 : 0,
        columns: base.columns,
        metadata: {
          ...(base.metadata ?? {}),
          layoutName: name,
          presentation: visualPreferences.presentation,
          presentationUpdatedAt: visualPreferences.updatedAt,
          activityNetwork: buildActivityNetworkLayoutMetadata(container, snapshot, name),
        },
      }, snapshot.activityGroupBy, snapshot.activitySortLevels, Date.now(), snapshot.activityGroupLevels), getCollapsedWbsIds(snapshot.context.project_id)));
      layoutPreviewBase = null;
      layoutPreviewScope = null;
      layoutPreviewContextKey = null;
      rememberStoredLayoutSelection(state.context, saved);
      const latest = currentWorkspaceState ?? state;
      renderApp(container, setP6Presentation(latest, registry, saved), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  const layoutFileName = (name: string): string => {
    const slug = name.trim().replace(/[^\w.-]+/g, "-").replace(/^-+|-+$/g, "");
    return `${slug || "layout"}.cubi-layout.json`;
  };

  /** Downloads presentation only; the file can never carry project data. */
  const exportCurrentLayout = (): void => {
    const base = currentWorkspaceState?.p6Layout ?? state.p6Layout;
    if (!base) return;
    const text = serializeLayoutDocument(base, layoutDisplayName(base, state.locale));
    const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = layoutFileName(layoutDisplayName(base, state.locale));
    anchor.rel = "noopener";
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  };

  /**
   * Imports an exported layout into the user scope. The catalog supplies the
   * next revision, the registry rejects columns this project does not have,
   * and the project layout is never overwritten.
   */
  const importLayout = async (text: string): Promise<void> => {
    const base = currentWorkspaceState?.p6Layout ?? state.p6Layout;
    const registry = currentWorkspaceState?.p6FieldRegistry ?? state.p6FieldRegistry;
    if (!base || !registry) return;
    let document: ReturnType<typeof parseLayoutDocument>;
    try {
      document = parseLayoutDocument(text, registry);
    } catch (error) {
      await reportLayoutFailure(error);
      return;
    }
    try {
      const catalog = await loadLayoutCatalog(aiTransport, state.context, document.layout.view_id);
      const existing = catalog.user;
      const saved = await persistence.save({
        ...document.layout,
        scope: "user",
        revision: existing ? existing.revision + 1 : 0,
        metadata: {
          ...document.layout.metadata,
          layoutName: document.name,
          presentation: visualPreferences.presentation,
          presentationUpdatedAt: visualPreferences.updatedAt,
        },
      });
      layoutPreviewBase = null;
      layoutPreviewScope = null;
      layoutPreviewContextKey = null;
      rememberStoredLayoutSelection(state.context, saved);
      const latest = currentWorkspaceState ?? state;
      renderApp(container, setP6Presentation(latest, registry, saved), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  /**
   * Creates the user's own Activity layout from the canonical default column
   * set. The layout service keeps one user document per view, so creating a
   * new one replaces the previous user layout after confirming that loss; the
   * shared project layout is never touched.
   */
  const newLayoutFromDefault = async (name: string): Promise<void> => {
    const snapshot = currentWorkspaceState ?? state;
    const registry = snapshot.p6FieldRegistry;
    const base = snapshot.p6Layout;
    if (!registry || !base) return;
    try {
      const [defaults, catalog] = await Promise.all([
        loadP6DefaultLayout(aiTransport, snapshot.context, "user", base.view_id),
        loadLayoutCatalog(aiTransport, snapshot.context, base.view_id),
      ]);
      if (!defaults) throw new Error("P6_LAYOUT_DEFAULT_NOT_DEFINED");
      const existing = catalog.user;
      if (existing && !window.confirm(translateWorkspaceUiText(
        snapshot.locale,
        `The user layout “${layoutDisplayName(existing, snapshot.locale)}” will be replaced. Continue?`,
        `چیدمان کاربری «${layoutDisplayName(existing, snapshot.locale)}» جایگزین می‌شود. ادامه می‌دهید؟`,
      ))) return;
      const saved = await persistence.save(withCollapsedWbsMetadata(withGroupSortMetadata({
        ...defaults,
        scope: "user",
        view_id: base.view_id,
        revision: existing ? existing.revision + 1 : 0,
        metadata: {
          ...(defaults.metadata ?? {}),
          layoutName: name,
          presentation: visualPreferences.presentation,
          presentationUpdatedAt: visualPreferences.updatedAt,
        },
      }, snapshot.activityGroupBy, snapshot.activitySortLevels, Date.now(), snapshot.activityGroupLevels), getCollapsedWbsIds(snapshot.context.project_id)));
      layoutPreviewBase = null;
      layoutPreviewScope = null;
      layoutPreviewContextKey = null;
      rememberStoredLayoutSelection(snapshot.context, saved);
      renderApp(container, setP6Presentation(currentWorkspaceState ?? state, registry, saved), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  /**
   * Restores the canonical default column set, presentation and group/sort plan
   * into the user layout scope. Reset never rewrites the shared project layout;
   * the existing user layout name is kept so the user can recognise the result.
   */
  const resetLayoutToDefault = async (): Promise<void> => {
    const snapshot = currentWorkspaceState ?? state;
    const registry = snapshot.p6FieldRegistry;
    const base = snapshot.p6Layout;
    if (!registry || !base) return;
    try {
      const [defaults, catalog] = await Promise.all([
        loadP6DefaultLayout(aiTransport, snapshot.context, "user", base.view_id),
        loadLayoutCatalog(aiTransport, snapshot.context, base.view_id),
      ]);
      if (!defaults) throw new Error("P6_LAYOUT_DEFAULT_NOT_DEFINED");
      const existing = catalog.user;
      const storedName = existing && typeof existing.metadata?.layoutName === "string"
        ? existing.metadata.layoutName.trim()
        : "";
      const savedAt = Date.now();
      const presentation = normalizePresentation(undefined);
      const saved = await persistence.save(withCollapsedWbsMetadata(withGroupSortMetadata({
        ...defaults,
        scope: "user",
        view_id: base.view_id,
        revision: existing ? existing.revision + 1 : 0,
        metadata: {
          ...(defaults.metadata ?? {}),
          layoutName: storedName || layoutDisplayName(base, snapshot.locale),
          presentation,
          presentationUpdatedAt: savedAt,
        },
      }, "wbs", [{ columnId: "wbs", direction: "asc" }], savedAt, [{ fieldId: "wbs", direction: "asc" }]), new Set<string>()));
      rememberVisualPreferences({
        density: visualPreferences.density,
        presentation,
        updatedAt: savedAt,
      });
      layoutPreviewBase = null;
      layoutPreviewScope = null;
      layoutPreviewContextKey = null;
      rememberStoredLayoutSelection(snapshot.context, saved);
      let next = setActivityGroupBy(currentWorkspaceState ?? state, "wbs");
      next = setActivitySortLevels(next, [{ columnId: "wbs", direction: "asc" }]);
      renderApp(container, setP6Presentation(next, registry, saved), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  const reloadStoredLayout = async (scope: StoredLayoutScope): Promise<void> => {    const base = currentWorkspaceState?.p6Layout ?? state.p6Layout;
    const registry = currentWorkspaceState?.p6FieldRegistry ?? state.p6FieldRegistry;
    if (!base || !registry) return;
    try {
      const layout = await persistence.load(scope, base.view_id);
      if (!layout) return;
      layoutPreviewBase = null;
      layoutPreviewScope = null;
      layoutPreviewContextKey = null;
      rememberStoredLayoutSelection(state.context, layout);
      renderApp(container, setP6Presentation(currentWorkspaceState ?? state, registry, layout), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  /**
   * A stored user-layout selection survives a reload and a project switch. The
   * project layout loads first, so this read restores the user layout without
   * a second stored pointer on the server. An open preview owns the window,
   * and a layout that is already the user layout needs no second render, so
   * neither case can loop.
   */
  const restoreStoredLayoutSelection = (): void => {
    if (!activeWorkspaceUserId) return;
    if (layoutPreviewScope !== null) return;
    const selection = readStoredLayoutSelection(state.context);
    if (!selection || selection.scope !== "user" || selection.viewId !== "activity") return;
    if (state.p6Layout?.scope === "user") return;
    void persistence.load("user", selection.viewId).then((layout) => {
      const latest = currentWorkspaceState;
      if (!layout || !latest || !latest.p6FieldRegistry) return;
      if (latest.context.project_id !== state.context.project_id) return;
      renderApp(container, setP6Presentation(latest, latest.p6FieldRegistry, layout), persistence);
    }).catch((error: unknown) => console.error("Stored layout selection could not be restored", error));
  };

  const mutateLayout = (mutate: () => WorkspaceState): void => {
    void queueLayoutPublish(async () => {
      try {
        return await commitLayout(mutate());
      } catch (error) {
        // Queued work cannot reach the caller's try block, so the failure the caller used to report
        // synchronously is reported here instead.
        await reportLayoutFailure(error);
        return null;
      }
    });
  };

  /**
   * The Columns dialog edits a local draft and publishes it through the same
   * layout contract as the inline chooser. Defaults are read from the server so
   * the browser does not keep a second definition of the default layout.
   */
  const openColumnsDialog = (): void => {
    if (!state.p6FieldRegistry || !state.p6Layout) return;
    const initial = state.p6Layout;
    openP6ColumnsDialog({
      registry: state.p6FieldRegistry,
      layout: initial,
      locale: state.locale,
      canWrite: canWriteProject(activeWorkspaceRoles),
      loadDefaults: () => loadP6DefaultLayout(aiTransport, state.context, initial.scope, initial.view_id),
      loadCopySources: async () => {
        const catalog = await loadLayoutCatalog(aiTransport, state.context, "activity");
        const currentScope = (currentWorkspaceState?.p6Layout ?? initial).scope;
        const sources: { scope: "project" | "user"; name: string; layout: LayoutDefinition }[] = [];
        for (const scope of ["project", "user"] as const) {
          const layout = catalog[scope];
          if (!layout || layout.scope !== scope || scope === currentScope) continue;
          const name = typeof layout.metadata?.layoutName === "string" ? layout.metadata.layoutName : "";
          sources.push({ scope, name, layout });
        }
        return sources;
      },
      commit: async (draft) => {
        const latest = currentWorkspaceState ?? state;
        if (!latest.p6FieldRegistry || !latest.p6Layout) return null;
        return commitLayout(setP6Presentation(latest, latest.p6FieldRegistry, {
          ...draft,
          scope: latest.p6Layout.scope,
          view_id: latest.p6Layout.view_id,
          metadata: latest.p6Layout.metadata ?? {},
        }));
      },
    });
  };

  const undoLayout = async (): Promise<void> => {
    const layout = state.p6Layout;
    const registry = state.p6FieldRegistry;
    if (!layout || !registry) return;
    const history = getLayoutHistory(state.context, layout);
    if (!history.undo.length) {
      try {
        const revisions = await requestLayoutRevisions(layout);
        const currentIndex = revisions.findIndex((revision) => revision.revision === layout.revision);
        const older = currentIndex < 0 ? [] : revisions.slice(currentIndex + 1);
        if (!older.length) {
          history.noticeKey = "empty";
          renderApp(container, state, persistence);
          return;
        }
        for (const revision of older.slice().reverse()) history.undo.push(revision);
      } catch (error) {
        console.error("P6 layout history read failed", error);
        history.noticeKey = "failed";
        renderApp(container, state, persistence);
        return;
      }
    }
    const target = history.undo.pop();
    if (!target) return;
    try {
      const saved = await persistence.save(presentationMetadata({ ...target, revision: layout.revision + 1 }));
      history.redo.push(layout);
      history.noticeKey = "undone";
      invalidateLayoutRevisions(history);
      renderApp(container, setP6Presentation(state, registry, saved), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  const redoLayout = async (): Promise<void> => {
    const layout = state.p6Layout;
    const registry = state.p6FieldRegistry;
    if (!layout || !registry) return;
    const history = getLayoutHistory(state.context, layout);
    const target = history.redo.pop();
    if (!target) return;
    try {
      const saved = await persistence.save(presentationMetadata({ ...target, revision: layout.revision + 1 }));
      history.undo.push(layout);
      history.noticeKey = "redone";
      invalidateLayoutRevisions(history);
      renderApp(container, setP6Presentation(state, registry, saved), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  const restoreLayout = async (revision: number): Promise<void> => {
    const layout = state.p6Layout;
    const registry = state.p6FieldRegistry;
    if (!layout || !registry) return;
    const history = getLayoutHistory(state.context, layout);
    let revisions: LayoutDefinition[];
    try {
      revisions = await requestLayoutRevisions(layout);
    } catch (error) {
      console.error("P6 layout history read failed", error);
      history.noticeKey = "failed";
      renderApp(container, state, persistence);
      return;
    }
    const target = revisions.find((item) => item.revision === revision);
    if (!target || target.revision >= layout.revision) {
      history.noticeKey = "empty";
      renderApp(container, state, persistence);
      return;
    }
    try {
      const saved = await persistence.save(presentationMetadata({ ...target, revision: layout.revision + 1 }));
      history.undo.push(layout);
      history.redo.length = 0;
      history.noticeKey = "restored";
      invalidateLayoutRevisions(history);
      renderApp(container, setP6Presentation(state, registry, saved), persistence);
    } catch (error) {
      await reportLayoutFailure(error);
    }
  };

  const toolbarWorkspace = activeWorkspaceUserId
    ? readToolbarConfig(activeWorkspaceUserId, toolbarWorkspaceKey(state.context.project_id))
    : defaultToolbarConfig();
  const saveToolbarConfig = (next: ToolbarWorkspaceConfig): void => {
    // Toolbar preferences are user- and project-scoped browser preferences;
    // they never touch the saved Activity Layout or project records.
    if (activeWorkspaceUserId) {
      writeToolbarConfig(activeWorkspaceUserId, toolbarWorkspaceKey(state.context.project_id), next);
    }
    renderAppPreservingDrafts(container, state, persistence);
  };

  // WS-011 — a tab clicked inside a group becomes that group's active tab (:1726-1732), and because the
  // group holds a real window the root follows it through the same activation the chrome tabs use.
  const selectTabGroupWindow = (menu: WorkspaceMenuKey): void => {
    const open = getOpenWindows();
    const projectId = state.context.project_id;
    const next = activateTabGroupWindow(getTabGroupArrangement(projectId, open, state.activeMenu), menu);
    rememberTabGroupArrangementFor(projectId, next, open, menu);
    activateWindow(menu);
  };

  // A released splitter names the pair it divides; the model keeps every other band or column where it
  // was (:1766-1768), so the host only stores the result and repaints from the arrangement.
  const resizeTabGroupPair = (split: TabGroupSplitRef, percent: number): void => {
    const open = getOpenWindows();
    const projectId = state.context.project_id;
    const next = resizeTabGroupSplit(getTabGroupArrangement(projectId, open, state.activeMenu), split, percent);
    rememberTabGroupArrangementFor(projectId, next, open, state.activeMenu);
    renderAppPreservingDrafts(container, state, persistence);
  };

  // The drop outline the drag drew (:1741-1761) decides which of the three model moves runs: a new band
  // below the last one, a new group at the band's outer-most edge, or the tab joining another group.
  const dropTabGroupWindow = (
    menu: WorkspaceMenuKey,
    target: "new-band" | "new-column" | "merge-into",
    bandId: string,
    groupId: string,
  ): void => {
    const open = getOpenWindows();
    const projectId = state.context.project_id;
    const current = getTabGroupArrangement(projectId, open, state.activeMenu);
    const moved = target === "merge-into"
      ? moveTabGroupWindow(current, menu, { bandId, groupId })
      : target === "new-band"
        ? tileHorizontally(current, menu, open)
        : tileVertically(current, menu, open);
    if (!moved.ok) return;
    rememberTabGroupArrangementFor(projectId, moved.arrangement, open, state.activeMenu);
    renderAppPreservingDrafts(container, state, persistence);
  };

  const loadNetworkCopySources = async (): Promise<NetworkCopySource[]> => {
    const current = currentWorkspaceState ?? state;
    try {
      const catalog = await loadLayoutCatalog(aiTransport, current.context, "activity");
      const sources: NetworkCopySource[] = [];
      for (const scope of ["project", "user"] as const) {
        const layout = catalog[scope];
        if (!layout || layout.scope !== scope) continue;
        const raw = layout.metadata?.activityNetwork;
        sources.push({
          scope,
          name: layoutDisplayName(layout, current.locale),
          revision: layout.revision,
          layout: parseNetworkLayoutObject(raw),
        });
      }
      return sources;
    } catch {
      return [];
    }
  };

  renderMainWorkspace(workspace, state, {
    // WS-011 — the tiling plane: the arrangement divides the window area and each gesture writes back.
    tabGroups: getTabGroupArrangement(state.context.project_id, getOpenWindows(), state.activeMenu),
    onTabGroupSelect: selectTabGroupWindow,
    onTabGroupResize: resizeTabGroupPair,
    onTabGroupDrop: dropTabGroupWindow,
    openWindows: getOpenWindows(),
    presentation: visualPreferences.presentation,
    autoReorg,
    loadNetworkCopySources,
    dataDate: projectDataDate,
    // CB-31: the Options tab's print stamps come from the stored Page Setup.
    pageSetup: currentPageSetup(state.context.project_id),
    activityDurationDefault: activeActivityDurationDefaultFor(state.context.project_id),
    // Row 114: the Assistance box decides whether adding an activity is guided (engineering:10940).
    useNewActivityWizard: wizardEnabledFor(currentUserPreferences(), "activity"),
    toolbarConfig: toolbarWorkspace,
    onToolbarConfigChange: saveToolbarConfig,
    canAdminister: canAdministerProject(activeWorkspaceRoles),
    // The contextual rail derives its Add commands from the same session roles
    // and dispatches the same desktop commands as the toolbar and menus.
    canWrite: canWriteProject(activeWorkspaceRoles),
    // The right-click Paste row reads the same in-memory clipboard the chords do.
    activityClipboard: hasActivityClipboard(state.context.project_id),
    onDesktopCommand: (command) => runDesktopCommand(command),
    // Rail and toolbar icons that name a window live outside the desktop host,
    // so the shell router cannot reach them; this is the identical activation
    // the menu bar, the workspace menu and the tabs use.
    onDesktopWindow: (menu) => activateWindow(menu),
    // The Projects window renders the session's own project list and the
    // authoritative metadata row; both come from the server, never from a guess.
    // Shared reference projects travel separately: they are openable but never
    // become personal tabs.
    projects: currentBootstrap?.openableProjects() ?? [],
    sharedProjects: currentBootstrap?.sharedProjects() ?? [],
    projectSummary: activeProjectSummary,
    costAccounts: activeCostAccountsProjectId === state.context.project_id ? activeCostAccounts : [],
    activityUsage: activeActivityUsageSource(state.context.project_id),
    onActivityUsageRefresh: () => {
      void loadActiveAssignmentPeriods(container, state.context, true);
    },
    earnedValuePeriodSeries: activeEarnedValuePeriodSeriesSource(state.context),
    onEarnedValuePeriodsRefresh: () => {
      void loadActiveEarnedValuePeriodSeries(container, state.context, true);
    },
    onProjectOpen: (projectId) => {
      // Opening the project that is already current still lands on Activities,
      // so the Projects register is a real entry point to the activity grid.
      if (projectId === state.context.project_id) {
        activateWindow("schedule");
        return;
      }
      switchProjectTab(projectId, "schedule");
    },
    // The register's scenario journey (Help v26 p.19-24): main.ts owns the
    // ScenarioClient, the merge dialog and the register refresh; the view only
    // classifies the row and hands over its id.
    onScenarioContextCommand: (command, projectId) => {
      void runScenarioContextCommand(command, projectId);
    },
    // SC-41: the row's own Delete (Help v26 p.24, Ch.12). Not a scenario command - the write
    // removes the project, and p.24 only describes what that leaves behind in a reflection.
    onProjectDelete: (projectId) => {
      runProjectDeleteCommand(projectId);
    },
    // The pp.24-25 menu states: the view reads the cached answer for the row it is painting,
    // and a right-click asks for a fresh one so the next menu is current (the merge that
    // just landed, the checkout that just happened) without a page reload.
    scenarioMenuState: (projectId) => scenarioMenuStates.get(projectId),
    // p.24's Source Project field, painted from the batch this session's row list asked for.
    scenarioSourceLink: (projectId) => scenarioSourceLinks.get(projectId),
    onScenarioMenuProbe: (projectId) => {
      void prefetchScenarioMenuStates(projectId);
    },
    // The interactive Details surface may only replace the pane while it is
    // actually showing Details; Trace Logic and a hidden pane are untouched.
    enhanceActivityDetails: (host, detailsState) => {
      if (detailsState.activeMenu !== "schedule" || readWorkspaceBottomLayout(detailsState, activeActivityUsageSource(detailsState.context.project_id)) !== "details") return;
      enhanceActivityDetails(
        host,
        {
          locale: detailsState.locale,
          activities: detailsState.activities,
          selectedActivityId: detailsState.selectedActivityId,
          relationships: detailsState.relationships,
          projectName: activeProjectLabel(detailsState.context.project_id),
          dataDate: projectDataDate ?? "—",
          calendarMode: detailsState.calendarMode,
          transport: getDetailsTransport(),
          state: detailsState,
          canWrite: canWriteProject(activeWorkspaceRoles),
          // The resources tab prints stored rates and costs in the preferred form.
          formats: visualPreferences.presentation.formats,
        },
        (activityId) => renderApp(container, selectActivity(detailsState, activityId), persistence),
      );
    },
    onGanttCommand: (command) => openDesktopDialog(desktopHost, command),
    onActivityContextCommand: (command) => {
      switch (command) {
        case "details":
          if (!state.visiblePanels.details) {
            activateWindow("schedule");
            pendingDesktopFocusSelector = "#cp-details";
            setDetailsVisible(true);
          } else {
            pendingDesktopFocusSelector = "#cp-details";
            activateWindow("schedule");
          }
          return;
        case "add":
          runDesktopCommand("project.add-activity");
          return;
        case "link":
          runDesktopCommand("edit.link");
          return;
        case "columns":
          runDesktopCommand("view.fields");
          return;
        case "line-numbers":
          runDesktopCommand("view.line-numbers");
          return;
        case "font-row":
          openDesktopDialog(desktopHost, "font-row");
          return;
        case "group-sort":
          openDesktopDialog(desktopHost, "group-sort");
          return;
        case "filters":
          openDesktopDialog(desktopHost, "filters");
          return;
        case "edit.export-excel":
          runDesktopCommand("edit.export-excel");
          return;
        case "activity.assign-resources":
          runDesktopCommand("activity.assign-resources");
          return;
      }
    },
    onWindowClose: (menu) => closeDesktopWindow(menu),
    onMenuSelect: (menu) => {
      rememberWorkspaceMenu(menu);
      rememberOpenWindows(openWorkspaceWindow(getOpenWindows(), menu));
      renderApp(container, { ...state, activeMenu: menu }, persistence);
    },
    onWbsSelect: (wbsId) => {
      renderApp(container, selectWbs(state, wbsId), persistence);
    },
    onWbsCreate: async (input) => {
      try {
        const parent = input.parentWbsId && input.parentWbsId !== "__project__" ? state.wbsNodes.find((node) => node.id === input.parentWbsId) : null;
        const response = await aiTransport.post<
          { wbs_id: string; parent_kind: "project" | "wbs"; parent_wbs_id: string | null; code: string; name: string; sequence_number: number },
          { wbs: { wbs_id: string } }
        >(projectWbsPath(), {
          wbs_id: `WBS-${Date.now().toString(36).toUpperCase()}-${Math.random().toString(36).slice(2, 8).toUpperCase()}`,
          parent_kind: parent ? "wbs" : "project",
          parent_wbs_id: parent?.id ?? null,
          code: input.code,
          name: input.name,
          sequence_number: input.sequenceNumber,
        }, state.context);
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(response.data.wbs.wbs_id);
      } catch (error) {
        reportWbsMutationError(error);
      }
    },
    onWbsUpdate: async (wbsId, input) => {
      try {
        const node = state.wbsNodes.find((item) => item.id === wbsId);
        if (!node) throw new Error("WBS_NOT_FOUND");
        if (!aiTransport.patch) throw new Error("PATCH_TRANSPORT_UNAVAILABLE");
        const response = await aiTransport.patch<
          { expected_revision: number; parent_kind: "project" | "wbs"; parent_wbs_id: string | null; code: string; name: string; sequence_number: number },
          unknown
        >(projectWbsPath(wbsId), {
          expected_revision: node.recordRevision,
          parent_kind: input.parentKind ?? node.parentKind,
          parent_wbs_id: input.parentWbsId !== undefined ? input.parentWbsId : node.parentWbsId,
          code: input.code,
          name: input.name,
          sequence_number: input.sequenceNumber,
          ...(input.status ? { status: input.status } : {}),
          ...(input.percentCompleteTechnique ? { percent_complete_technique: input.percentCompleteTechnique } : {}),
        }, state.context);
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(wbsId);
      } catch (error) {
        reportWbsMutationError(error);
      }
    },
    onWbsMove: async (wbsId, direction) => {
      try {
        // Read the live state: the arrow may be pressed twice in a row, and each
        // move re-reads the whole WBS.
        const live = currentWorkspaceState ?? state;
        const writes = wbsMovePlan(live.wbsNodes, wbsId, direction);
        if (!writes?.length) throw new Error("WBS_MOVE_NOT_AVAILABLE");
        if (!aiTransport.patch) throw new Error("PATCH_TRANSPORT_UNAVAILABLE");
        for (const write of writes) {
          const response = await aiTransport.patch<
            { expected_revision: number; parent_kind: "project" | "wbs"; parent_wbs_id: string | null; code: string; name: string; sequence_number: number },
            unknown
          >(projectWbsPath(write.id), {
            expected_revision: write.recordRevision,
            parent_kind: write.parentKind,
            parent_wbs_id: write.parentWbsId,
            code: write.localCode,
            name: write.name,
            sequence_number: write.sequenceNumber,
          }, live.context);
          if (!response.ok) throw new Error(response.error.code);
        }
        await refreshWorkspaceAfterWbsMutation(wbsId);
      } catch (error) {
        reportWbsMutationError(error);
      }
    },
    onWbsCopy: async (wbsId, targetParentWbsId, rootCode) => {
      try {
        const node = state.wbsNodes.find((item) => item.id === wbsId);
        if (!node) throw new Error("WBS_NOT_FOUND");
        const response = await aiTransport.post<Record<string, unknown>, { root_wbs_id: string }>(
          `${projectWbsPath(wbsId)}/copy`,
          {
            expected_revision: node.recordRevision,
            target_parent_wbs_id: targetParentWbsId,
            code: rootCode,
          },
          state.context,
        );
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(response.data.root_wbs_id);
      } catch (error) {
        reportWbsMutationError(error);
      }
    },
    onWbsMilestonesUpdate: async (wbsId, milestones, expectedRevision) => {
      try {
        if (!aiTransport.put) throw new Error("PUT_TRANSPORT_UNAVAILABLE");
        const response = await aiTransport.put<Record<string, unknown>, unknown>(
          `${projectWbsPath(wbsId)}/milestones`,
          {
            expected_revision: expectedRevision,
            milestones: milestones.map((item) => ({
              milestone_id: item.id,
              name: item.name,
              weight: item.weight,
              completed: item.completed,
              sequence_number: item.sequenceNumber,
            })),
          },
          state.context,
        );
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(wbsId);
      } catch (error) {
        reportWbsMutationError(error);
      }
    },
    onWbsDelete: async (wbsId) => {
      if (!wbsId) return;
      try {
        const node = state.wbsNodes.find((item) => item.id === wbsId);
        if (!node) throw new Error("WBS_NOT_FOUND");
        if (!aiTransport.delete) throw new Error("DELETE_TRANSPORT_UNAVAILABLE");
        const response = await aiTransport.delete<{ expected_revision: number; activity_action: "reject" | "reassign_to_parent" }, unknown>(
          projectWbsPath(wbsId), { expected_revision: node.recordRevision, activity_action: "reject" }, state.context,
        );
        if (!response.ok) {
          if (response.error.code === "WBS_IN_USE") {
            // The V26 delete topic offers a cascade or an activity reassignment
            // decision. Reassignment is offered when the element has a WBS
            // parent; the cascade branch stays unavailable because no audited
            // activity-delete path exists.
            const guidance = wbsClipboardLabels(state.locale).deleteGuidance;
            container.querySelectorAll<HTMLElement>("[data-wbs-delete-guidance]").forEach((element) => {
              element.hidden = false;
              const text = element.querySelector<HTMLElement>("[data-wbs-delete-guidance-text]");
              if (text) text.textContent = guidance;
              else element.textContent = guidance;
              const reassign = element.querySelector<HTMLButtonElement>("[data-wbs-delete-reassign]");
              const hasChildren = state.wbsNodes.some((item) => item.parentKind === "wbs" && item.parentWbsId === wbsId);
              if (reassign) reassign.hidden = node.parentKind !== "wbs" || !node.parentWbsId || hasChildren;
            });
            return;
          }
          throw new Error(response.error.code);
        }
        await refreshWorkspaceAfterWbsMutation(null);
      } catch (error) {
        reportWbsMutationError(error);
      }
    },
    onWbsReassignDelete: async (wbsId) => {
      if (!wbsId) return;
      try {
        const node = state.wbsNodes.find((item) => item.id === wbsId);
        if (!node) throw new Error("WBS_NOT_FOUND");
        if (!aiTransport.delete) throw new Error("DELETE_TRANSPORT_UNAVAILABLE");
        const response = await aiTransport.delete<{ expected_revision: number; activity_action: "reject" | "reassign_to_parent" }, unknown>(
          projectWbsPath(wbsId), { expected_revision: node.recordRevision, activity_action: "reassign_to_parent" }, state.context,
        );
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(null);
      } catch (error) {
        reportWbsMutationError(error);
      }
    },
    onActivityCreate: async (input) => {
      try {
        const response = await aiTransport.post<
          { contract_version: string; activity_id: string; name: string; duration_value: number; duration_unit: string; wbs_id: string; activity_type: string; status: string; status_code: string; percent_complete_type: string; duration_type: string; cost_account_id: string | null; leveling_priority: string },
          { activity: { activity_id: string } }
        >(`/api/projects/${encodeURIComponent(state.context.project_id)}/p6/activities`, {
          contract_version: "p6-activity-master-api.v1",
          activity_id: input.activityId,
          name: input.name,
          duration_value: input.durationValue,
          duration_unit: input.durationUnit,
          wbs_id: input.wbsId,
          activity_type: input.activityType,
          status: input.status,
          status_code: input.statusCode,
          percent_complete_type: input.percentCompleteType,
          duration_type: input.durationType,
          cost_account_id: input.costAccountId,
          leveling_priority: input.levelingPriority,
        }, state.context);
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(input.wbsId);
      } catch (error) {
        console.error("Activity creation failed", error);
        const message = error instanceof Error ? error.message : "ACTIVITY_CREATE_FAILED";
        const panel = container.querySelector<HTMLElement>("#cp-activity-grid");
        if (panel) {
          let notice = panel.querySelector<HTMLElement>("[data-activity-error]");
          if (!notice) { notice = document.createElement("p"); notice.dataset.activityError = "true"; notice.setAttribute("role", "alert"); panel.prepend(notice); }
          notice.textContent = message;
        }
      }
    },
    onRelationshipCreate: async (input) => {
      try {
        const response = await aiTransport.post<
          { relationship_id: string; predecessor_id: string; successor_id: string; relationship_type: string; lag_value: string; lag_unit: string },
          { relationship: { relationship_id: string } }
        >(`/api/projects/${encodeURIComponent(state.context.project_id)}/p6/relationships`, {
          relationship_id: `REL-${Date.now().toString(36).toUpperCase()}-${Math.random().toString(36).slice(2, 8).toUpperCase()}`,
          predecessor_id: input.predecessorId,
          successor_id: input.successorId,
          relationship_type: input.type,
          lag_value: input.lagValue,
          lag_unit: input.lagUnit,
        }, state.context);
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
      } catch (error) {
        reportRelationshipError(error);
      }
    },
    onRelationshipUpdate: async (relationshipId, recordRevision, input) => {
      try {
        if (!aiTransport.patch) throw new Error("PATCH_TRANSPORT_UNAVAILABLE");
        const response = await aiTransport.patch<
          {
            expected_revision: number;
            predecessor_id: string;
            successor_id: string;
            relationship_type: string;
            lag_value: string;
            lag_unit: string;
          },
          unknown
        >(
          `/api/projects/${encodeURIComponent(state.context.project_id)}/p6/relationships/${encodeURIComponent(relationshipId)}`,
          {
            expected_revision: recordRevision,
            predecessor_id: input.predecessorId,
            successor_id: input.successorId,
            relationship_type: input.type,
            lag_value: input.lagValue,
            lag_unit: input.lagUnit,
          },
          state.context,
        );
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
      } catch (error) {
        reportRelationshipError(error);
      }
    },
    onRelationshipDelete: async (relationshipId, recordRevision) => {
      try {
        if (!aiTransport.delete) throw new Error("DELETE_TRANSPORT_UNAVAILABLE");
        const response = await aiTransport.delete<{ expected_revision: number }, unknown>(
          `/api/projects/${encodeURIComponent(state.context.project_id)}/p6/relationships/${encodeURIComponent(relationshipId)}`,
          { expected_revision: recordRevision }, state.context,
        );
        if (!response.ok) throw new Error(response.error.code);
        await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
      } catch (error) {
        reportRelationshipError(error);
      }
    },
    onRelationshipLagSave: async (relationshipId, draft) => {
      try {
        const result = await saveRelationshipLag(
          aiTransport, state.context.project_id, relationshipId, draft, state.context,
        );
        if (!result.ok) {
          reportRelationshipLag(result);
          return;
        }
        await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
        reportRelationshipLag(result, {
          en: "Lag calendar saved. The next schedule uses it for this relationship.",
          fa: "تقویم وقفه ذخیره شد. زمان‌بندی بعدی آن را برای این رابطه به کار می‌گیرد.",
        });
      } catch (error) {
        reportRelationshipError(error);
      }
    },
    onRelationshipLagClear: async (relationshipId) => {
      try {
        const result = await clearRelationshipLag(
          aiTransport, state.context.project_id, relationshipId, state.context,
        );
        if (!result.ok) {
          reportRelationshipLag(result);
          return;
        }
        await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
        reportRelationshipLag(result, {
          en: "Override removed. This relationship follows the project option again.",
          fa: "جایگزینی برداشته شد. این رابطه دوباره از گزینهٔ کل پروژه پیروی می‌کند.",
        });
      } catch (error) {
        reportRelationshipError(error);
      }
    },
    onActivityEdit: async (activityId) => {
      const panel = container.querySelector<HTMLElement>("#cp-activity-grid");
      if (!panel) return;
      try {
        const response = await aiTransport.get<{
          activity: {
            activity_id: string;
            name: string;
            duration_value: string | number;
            duration_unit: string;
            wbs_id: string | null;
            duration_type?: string;
            cost_account_id?: string | null;
            suspend_date?: string | null;
            resume_date?: string | null;
            primary_resource_id?: string | null;
            record_revision: number;
          };
        }>(`/api/projects/${encodeURIComponent(state.context.project_id)}/p6/activities/${encodeURIComponent(activityId)}`, state.context);
        if (!response.ok) throw new Error(response.error.code);
        const activity = response.data.activity;
        const old = panel.querySelector<HTMLElement>("[data-activity-update-form]");
        old?.remove();
        const form = document.createElement("form");
        form.className = "cp-p6-inline-activity-editor";
        form.dataset.activityUpdateForm = activity.activity_id;
        const editTitle = t("Edit activity", "ویرایش فعالیت");
        form.setAttribute("aria-label", editTitle);
        form.innerHTML = "";
        const heading = document.createElement("h3");
        heading.textContent = editTitle;
        form.append(heading);
        const addInput = (name: string, labelText: string, value: string, type = "text") => {
          const label = document.createElement("label");
          label.append(document.createTextNode(labelText + " "));
          const input = document.createElement("input");
          input.name = name;
          input.type = type;
          input.value = value;
          input.required = true;
          if (name === "duration_value") { input.min = "0"; input.step = "any"; }
          if (name === "name") input.maxLength = 180;
          label.append(input);
          form.append(label);
        };
        addInput("name", t("Activity name", "نام فعالیت"), activity.name);
        addInput("duration_value", t("Duration", "مدت"), String(activity.duration_value), "number");
        const unitLabel = document.createElement("label");
        unitLabel.append(document.createTextNode(t("Duration unit", "واحد مدت") + " "));
        const unit = document.createElement("select");
        unit.name = "duration_unit";
        for (const [value, labelText] of [["working-day", t("Working day", "روز کاری")], ["working-hour", t("Working hour", "ساعت کاری")]] as const) {
          const option = document.createElement("option");
          option.value = value;
          option.textContent = labelText;
          option.selected = activity.duration_unit === value;
          unit.append(option);
        }
        unitLabel.append(unit);
        form.append(unitLabel);
        const wbsLabel = document.createElement("label");
        wbsLabel.append(document.createTextNode("WBS "));
        const wbsSelect = document.createElement("select");
        wbsSelect.name = "wbs_id";
        wbsSelect.required = true;
        for (const node of state.wbsNodes) {
          const option = document.createElement("option");
          option.value = node.id;
          option.textContent = node.localCode + " — " + node.name;
          option.selected = node.id === activity.wbs_id;
          wbsSelect.append(option);
        }
        wbsLabel.append(wbsSelect);
        form.append(wbsLabel);
        const durationTypeLabel = document.createElement("label");
        durationTypeLabel.append(document.createTextNode(t("Duration type", "نوع مدت") + " "));
        const durationTypeSelect = document.createElement("select");
        durationTypeSelect.name = "duration_type";
        const durationTypeOptions: Array<[string, string]> = [
          ["Fixed Units/Time", t("Fixed Units/Time", "واحد/زمان ثابت")],
          ["Fixed Duration & Units/Time", t("Fixed Duration & Units/Time", "مدت و واحد/زمان ثابت")],
          ["Fixed Units", t("Fixed Units", "واحد ثابت")],
          ["Fixed Duration & Units", t("Fixed Duration & Units", "مدت و واحد ثابت")],
        ];
        for (const [value, labelText] of durationTypeOptions) {
          const option = document.createElement("option");
          option.value = value;
          option.textContent = labelText;
          option.selected = (activity.duration_type ?? "Fixed Duration & Units") === value;
          durationTypeSelect.append(option);
        }
        durationTypeLabel.append(durationTypeSelect);
        form.append(durationTypeLabel);
        const costAccountLabel = document.createElement("label");
        costAccountLabel.append(document.createTextNode(t("Cost account", "حساب هزینه") + " "));
        const costAccountSelect = document.createElement("select");
        costAccountSelect.name = "cost_account_id";
        const noneOption = document.createElement("option");
        noneOption.value = "";
        noneOption.textContent = t("No cost account", "بدون حساب هزینه");
        costAccountSelect.append(noneOption);
        for (const account of activeCostAccountsProjectId === state.context.project_id ? activeCostAccounts : []) {
          const option = document.createElement("option");
          option.value = account.account_id;
          option.textContent = account.name ? `${account.account_id} — ${account.name}` : account.account_id;
          option.selected = account.account_id === (activity.cost_account_id ?? "");
          costAccountSelect.append(option);
        }
        if (activity.cost_account_id && !Array.from(costAccountSelect.options).some((option) => option.value === activity.cost_account_id)) {
          const stored = document.createElement("option");
          stored.value = activity.cost_account_id;
          stored.textContent = activity.cost_account_id;
          stored.selected = true;
          costAccountSelect.append(stored);
        }
        costAccountSelect.value = activity.cost_account_id ?? "";
        costAccountLabel.append(costAccountSelect);
        form.append(costAccountLabel);
        // RES-006: Ch. 5 printed pages 25-26 of 68 (PDF 219-220) set the Primary Resource
        // on the activity's own General tab, and Ch. 14 printed page 153 of 187 (PDF 674)
        // lists "the ID of each resource in your
        // organization", so the editor offers register entries and never free text. The
        // stored id is kept selectable even when the register read failed or the resource
        // is inactive, so opening the editor cannot silently drop the reference; the
        // empty choice is the symmetric clear the route already implements.
        const primaryResourceLabel = document.createElement("label");
        primaryResourceLabel.append(document.createTextNode(t("Primary resource", "منبع اصلی") + " "));
        const primaryResourceSelect = document.createElement("select");
        primaryResourceSelect.name = "primary_resource_id";
        const storedPrimaryResource = activity.primary_resource_id ?? "";
        const noResourceOption = document.createElement("option");
        noResourceOption.value = "";
        noResourceOption.textContent = t("No primary resource", "بدون منبع اصلی");
        primaryResourceSelect.append(noResourceOption);
        const dictionaryChoices = activeResourceDictionaryProjectId === state.context.project_id
          ? buildResourceChoices(activeResourceDictionary, storedPrimaryResource)
          : (storedPrimaryResource ? [{ resourceId: storedPrimaryResource, label: storedPrimaryResource, isActive: false }] : []);
        for (const choice of dictionaryChoices) {
          const option = document.createElement("option");
          option.value = choice.resourceId;
          option.textContent = choice.isActive
            ? choice.label
            : `${choice.label} — ${t("unavailable", "در دسترس نیست")}`;
          option.selected = choice.resourceId === storedPrimaryResource;
          primaryResourceSelect.append(option);
        }
        primaryResourceSelect.value = storedPrimaryResource;
        primaryResourceLabel.append(primaryResourceSelect);
        form.append(primaryResourceLabel);
        if (activeResourceDictionaryProjectId === state.context.project_id && activeResourceDictionaryError) {
          const notice = document.createElement("p");
          notice.dataset.activityResourceNotice = "true";
          notice.setAttribute("role", "status");
          notice.textContent = `${t("Stored resources could not be read", "خواندن منابع ذخیره‌شده ناموفق بود")} (${activeResourceDictionaryError})`;
          form.append(notice);
        }
        // Help Ch. 6 *Updating Projects* > *Suspend or resume an activity's progress*,
        // printed page 16 of 61 (PDF page 278): "In the Status tab, enter a Suspend
        // date. When the activity resumes, enter a Resume date." The inputs are
        // optional -- Help makes the pair a modifier on an activity that already has
        // an actual start -- and an empty one is sent as an explicit null, because the
        // route preserves an omitted key and clears a null one.
        const addDateInput = (name: string, labelText: string, value: string | null | undefined) => {
          const label = document.createElement("label");
          label.append(document.createTextNode(labelText + " "));
          const input = document.createElement("input");
          input.name = name;
          input.type = "date";
          input.required = false;
          input.value = value ? value.slice(0, 10) : "";
          label.append(input);
          form.append(label);
          return input;
        };
        const suspendInput = addDateInput("suspend_date", t("Suspend date", "تاریخ توقف"), activity.suspend_date);
        const resumeInput = addDateInput("resume_date", t("Resume date", "تاریخ ازسرگیری"), activity.resume_date);
        const save = document.createElement("button");
        save.type = "submit";
        save.textContent = t("Save changes", "ذخیره تغییرات");
        form.append(save);
        const createForm = panel.querySelector("[data-activity-create-form]");
        if (createForm) createForm.after(form);
        else panel.append(form);
        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          const name = (form.elements.namedItem("name") as HTMLInputElement).value.trim();
          const durationValue = Number((form.elements.namedItem("duration_value") as HTMLInputElement).value);
          const wbsId = (form.elements.namedItem("wbs_id") as HTMLSelectElement).value;
          if (!name || !Number.isFinite(durationValue) || durationValue < 0 || !wbsId) return;
          try {
            if (!aiTransport.patch) throw new Error("PATCH_TRANSPORT_UNAVAILABLE");
            const updated = await aiTransport.patch<
              { contract_version: string; expected_revision: number; name: string; duration_value: number; duration_unit: string; wbs_id: string; duration_type: string; cost_account_id: string | null; suspend_date: string | null; resume_date: string | null; primary_resource_id: string | null },
              { activity: { activity_id: string } }
            >(`/api/projects/${encodeURIComponent(state.context.project_id)}/p6/activities/${encodeURIComponent(activity.activity_id)}`, {
              contract_version: "p6-activity-master-api.v1",
              expected_revision: activity.record_revision,
              name,
              duration_value: durationValue,
              duration_unit: unit.value,
              wbs_id: wbsId,
              duration_type: durationTypeSelect.value,
              cost_account_id: costAccountSelect.value || null,
              suspend_date: suspendInput.value || null,
              resume_date: resumeInput.value || null,
              primary_resource_id: primaryResourceSelect.value || null,
            }, state.context);
            if (!updated.ok) throw new Error(updated.error.code);
            // The edit is committed; the refreshed grid must not resurrect the
            // closed editor with its pre-save values.
            form.remove();
            // Activity Details is a separate read model with its own cache, and this editor
            // writes the same record its Status tab prints (Help v26, printed page 16 of 61:
            // "In the Status tab, enter a Suspend date"). Drop the cached row so the tab
            // shows the dates that were just saved instead of the pre-edit ones.
            invalidateActivityDetailsCache(state.context, activity.activity_id);
            await refreshWorkspaceAfterWbsMutation(wbsId);
          } catch (error) {
            let notice = form.querySelector<HTMLElement>("[data-activity-error]");
            if (!notice) {
              notice = document.createElement("p");
              notice.dataset.activityError = "true";
              notice.setAttribute("role", "alert");
              form.prepend(notice);
            }
            notice.textContent = error instanceof Error ? error.message : "ACTIVITY_UPDATE_FAILED";
          }
        });
        form.querySelector<HTMLInputElement>('[name="name"]')?.focus();
      } catch (error) {
        let notice = panel.querySelector<HTMLElement>("[data-activity-error]");
        if (!notice) {
          notice = document.createElement("p");
          notice.dataset.activityError = "true";
          notice.setAttribute("role", "alert");
          panel.prepend(notice);
        }
        notice.textContent = error instanceof Error ? error.message : "ACTIVITY_LOAD_FAILED";
      }
    },
    onActivitySelect: (activityId, selection) => {
      const next = selection?.range
        ? selectActivityRange(state, activityId, selection.orderedIds ?? [])
        : selection?.additive
          ? toggleActivitySelection(state, activityId)
          : selectActivity(state, activityId);
      renderApp(container, next, persistence);
      focusActivityRow(container, activityId);
    },
    onGanttActivitySelect: (activityId, selection) => {
      const next = selection?.range
        ? selectActivityRange(state, activityId, selection.orderedIds ?? [])
        : selection?.additive
          ? toggleActivitySelection(state, activityId)
          : selectActivity(state, activityId);
      renderApp(container, next, persistence);
      focusActivityRow(container, activityId);
    },
    onGanttScaleChange: (ganttScale) => {
      renderApp(container, setGanttScale(state, ganttScale), persistence);
    },
    onGanttAxisChange: (patch) => {
      // Help v26's timescale drags (user-guide printed p.9 of 37). The state
      // change redraws the axis, which rebuilds the scroll container, so the
      // horizontal position is carried across by hand: a pan must read as the
      // content following the pointer, not as the view jumping back to the start.
      let next = state;
      if (Number.isFinite(patch.ganttPanDays)) next = setGanttPanDays(next, patch.ganttPanDays);
      if (Number.isFinite(patch.ganttZoom)) next = setGanttZoom(next, patch.ganttZoom);
      if (next === state) return;
      const chart = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
      const scrollLeft = chart?.scrollLeft ?? 0;
      renderApp(container, next, persistence);
      const nextChart = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
      if (nextChart && chart) nextChart.scrollLeft = scrollLeft;
    },
    onGanttRelationshipsChange: (visible) => {
      renderApp(container, setGanttRelationshipsVisible(state, visible), persistence);
    },
    onSpotlightSpanChange: (span) => {
      // CB-69 — the drag on the curtain's new-data-date edge (engineering pages.txt:15110-15112) and the
      // arrow keys on that same slider both arrive as an absolute increment count. Like the timescale drag
      // above, the accepted step rebuilds the section, so the horizontal position is carried across by hand:
      // widening a band must not throw the operator back to the start of the chart they were looking at.
      const next = setProgressSpotlightSpan(state, span);
      if (next === state) return;
      const spotlightChart = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
      const spotlightScrollLeft = spotlightChart?.scrollLeft ?? 0;
      renderApp(container, next, persistence);
      const nextSpotlightChart = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
      if (nextSpotlightChart && spotlightChart) nextSpotlightChart.scrollLeft = spotlightScrollLeft;
    },
    onGanttDisplayToggle: (kind, visible) => {
      // Layout Options owns the same presentation block as the Bars dialog, so
      // a toggle here is persisted with the saved layout instead of a second
      // browser-only flag.
      const base = visualPreferences.presentation;
      const presentation: WorkspacePresentation = kind === "baseline"
        ? { ...base, bars: { ...base.bars, baseline: { ...base.bars.baseline, visible } } }
        : kind === "progress-line"
          ? { ...base, gantt: { ...base.gantt, progressLine: { ...base.gantt.progressLine, visible } } }
          : { ...base, gantt: { ...base.gantt, dataDateLine: { ...base.gantt.dataDateLine, visible } } };
      applyLayoutOptions({ presentation });
    },
    onProjectSettings: () => {
      openProjectSettings(container, state, persistence);
    },
    onActivityFilterChange: (filterText) => {
      // Applying a filter reorganizes the window whatever the Auto-Reorganization switch says
      // (engineering pages.txt:24299-24301).
      autoReorg.reorganize(state.activeMenu);
      renderApp(container, setActivityFilter(state, filterText), persistence);
    },
    // The toolbar button and the Edit menu / Ctrl+A shortcut share this one
    // scope transition, so no surface can select a different population.
    onSelectAll: () => runDesktopCommand("edit.select-all"),
    onActivityGroupByChange: (groupBy) => {
      // Changing the group or sort criteria is Help's "change views" action: the window follows the new
      // criteria whatever the switch says, then holds that new order (engineering pages.txt:24299-24301).
      autoReorg.reorganize(state.activeMenu);
      renderApp(container, setActivityGroupBy(state, groupBy), persistence);
    },
    onActivityGroupLevelsChange: (levels) => {
      autoReorg.reorganize(state.activeMenu);
      renderApp(container, setActivityGroupLevels(state, levels), persistence);
    },
    onActivitySortChange: (columnId) => {
      const direction = state.activitySort?.columnId === columnId
        ? state.activitySort.direction
        : "asc";
      autoReorg.reorganize(state.activeMenu);
      renderApp(container, setActivitySort(state, columnId, direction), persistence);
    },
    onActivitySortSet: (columnId, direction) => {
      autoReorg.reorganize(state.activeMenu);
      renderApp(container, setActivitySort(state, columnId, direction), persistence);
    },
    onActivitySortDirectionToggle: () => {
      autoReorg.reorganize(state.activeMenu);
      renderApp(container, toggleActivitySortDirection(state), persistence);
    },
    onP6FieldAdd: (fieldId) => mutateLayout(() => addP6Field(state, fieldId)),
    onP6FieldAddMany: (fieldIds) => mutateLayout(() => addP6Fields(state, fieldIds)),
    onP6FieldReorder: (orderedFieldIds) => mutateLayout(() => reorderP6Fields(state, orderedFieldIds)),
    onP6FieldWidthChange: (fieldId, width) => mutateLayout(() => updateP6FieldPresentation(state, fieldId, { width })),
    onP6ColumnWidthsReset: (widths) => mutateLayout(() => {
      if (!state.p6Layout || !state.p6FieldRegistry) return state;
      return setP6Presentation(state, state.p6FieldRegistry, {
        ...state.p6Layout,
        revision: state.p6Layout.revision + 1,
        columns: state.p6Layout.columns.map((column) =>
          widths[column.field_id] === undefined ? column : { ...column, width: widths[column.field_id] }),
      });
    }),
    onP6FieldPresentationChange: (fieldId, patch) => mutateLayout(() => updateP6FieldPresentation(state, fieldId, patch)),
    onP6FieldVisibilityChange: (fieldId, visible) => mutateLayout(() => updateP6FieldPresentation(state, fieldId, { visible })),
    onP6FieldRemove: (fieldId) => mutateLayout(() => removeP6Field(state, fieldId)),
    onP6LayoutUndo: () => { void undoLayout(); },
    onP6LayoutRedo: () => { void redoLayout(); },
    onP6LayoutRestore: (revision) => { void restoreLayout(revision); },
    onRailAction: (action) => {
      switch (action) {
        case "comments":
          openWorkspaceComments(container);
          return;
        case "details":
          // Record Details is the Activities window's bottom pane. From any
          // other window the command first returns to Activities, then opens
          // the pane, instead of firing into a window that cannot show it.
          if (state.activeMenu === "schedule") {
            runDesktopCommand("view.bottom-details");
          } else {
            pendingDesktopAction = () => runDesktopCommand("view.bottom-details");
            activateWindow("schedule");
          }
          return;
        case "help":
          openDesktopDialog(desktopHost, "shortcuts");
          return;
        case "assistant":
        case "proposals": {
          // Both are workspace overlays with real behaviour; the rail button is
          // the only floating entry, so its pressed state mirrors the panel.
          const selector = action === "assistant" ? "#cp-ai-assistant-chat" : "#cp-ai-action-panel";
          const panel = document.querySelector<HTMLDetailsElement>(selector);
          if (!panel) return;
          panel.open = !panel.open;
          const button = container.querySelector<HTMLElement>(`[data-rail-action="${action}"]`);
          button?.setAttribute("aria-expanded", String(panel.open));
          if (panel.open) panel.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true });
          return;
        }
        case "projects":
        case "eps":
          activateWindow("project");
          return;
        case "wbs":
          openWorkspaceDrawer(container, "[data-wbs-drawer]");
          return;
        case "activities":
          activateWindow("schedule");
          return;
        case "resources":
        case "assignments":
          activateWindow("resources");
          openWorkspaceDrawer(container, "[data-tools-drawer]");
          return;
        case "reports":
          activateWindow("reports");
          return;
        case "documents":
          activateWindow("documents");
          return;
        case "expenses":
          activateWindow("expenses");
          return;
        case "risks":
        case "issues":
          activateWindow("control");
          return;
        case "forms":
          openFormsSurface(container, state);
          return;
        case "settings":
          activateWindow("settings");
          return;
        case "tools":
          openWorkspaceDrawer(container, "[data-tools-drawer]");
          return;
        case "notebook": {
          const openNotebook = (): void => {
            const tab = document.querySelector<HTMLElement>("#cp-details [data-detail-tab='notebook']");
            if (tab) tab.click();
          };
          if (state.activeMenu === "schedule" || state.activeMenu === "project") {
            openNotebook();
          } else {
            pendingDesktopAction = openNotebook;
            activateWindow("schedule");
          }
          return;
        }
        default:
          return;
      }
    },
    layoutHistory: historyView,
  });
  if (
    activityEditor
    && !activityEditor.isConnected
    && activityEditorId
    && state.activities.some((activity) => activity.id === activityEditorId)
  ) {
    const panel = workspace.querySelector<HTMLElement>("#cp-activity-grid");
    if (panel) {
      const createForm = panel.querySelector("[data-activity-create-form]");
      if (createForm) createForm.after(activityEditor);
      else panel.append(activityEditor);
    }
  }
  if (
    state.p6Layout
    && layoutHistory
    && layoutHistory.revisions === null
    && !layoutHistory.revisionRequest
    && !layoutHistory.revisionLoadFailed
  ) {
    // Publishing a layout invalidates its revision list, so the write is only
    // finished once the refetch has repainted. commitLayout waits on that repaint
    // to keep a preference apply's repaint sequence open across it.
    pendingLayoutRevisionRepaint = requestLayoutRevisions(state.p6Layout)
      .then(() => {
        repaintWorkspaceAfterBackgroundRead(container, currentWorkspaceState ?? state, persistence, true);
      })
      .catch((error) => {
        console.error("P6 layout history read failed", error);
        layoutHistory.revisionLoadFailed = true;
        repaintWorkspaceAfterBackgroundRead(container, currentWorkspaceState ?? state, persistence, true);
      });
  }
  if (layoutHistory && !preserveLayoutNotice && !layoutHistory.revisionRequest) {
    layoutHistory.noticeKey = null;
  }
  void mountScheduleCyclePanels(workspace, aiTransport, state.context, state.locale, (facts) => {
    try {
      // A schedule query can finish after another render has replaced this
      // panel's captured state. Project the authoritative result onto the
      // latest state for the same project revision so the grid and Gantt stay
      // synchronized after repeated schedule runs.
      const latest = currentWorkspaceState;
      if (
        !latest ||
        latest.context.tenant_id !== state.context.tenant_id ||
        latest.context.project_id !== state.context.project_id ||
        latest.context.revision !== state.context.revision
      ) return;
      const next = applyAuthoritativeScheduleFacts(latest, facts);
      if (next !== latest) repaintWorkspaceAfterBackgroundRead(container, next, persistence);
    } catch (error) {
      console.error("Authoritative schedule result projection failed", error);
    }
  });

  const calendarPage = workspace.querySelector<HTMLElement>("[data-calendar-page]");
  if (calendarPage) {
    mountWorkspaceCalendarPage(calendarPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      catalog: state.calendarCatalog,
    });
  }

  const rolesPage = workspace.querySelector<HTMLElement>("[data-roles-page]");
  if (rolesPage) {
    mountWorkspaceRolesPage(rolesPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
    });
  }

  // A layout preview belongs to the project it was opened in. Switching project
  // must not carry the preview (or its Cancel target) into the new workspace.
  const layoutContextKey = `${state.context.tenant_id}:${state.context.project_id}`;
  if (layoutPreviewContextKey && layoutPreviewContextKey !== layoutContextKey) {
    layoutPreviewBase = null;
    layoutPreviewScope = null;
    layoutPreviewContextKey = null;
  }
  const layoutSelectorHost = workspace.querySelector<HTMLElement>("[data-layout-selector-host]");
  if (layoutSelectorHost && state.activeMenu === "schedule") {
    // Group/sort and presentation edits stay local until Save, so the selector
    // reports them instead of claiming the stored revision already contains them.
    const layoutDirty = layoutPreviewScope === null && layoutHasUnsavedChanges({
      layout: state.p6Layout,
      groupBy: state.activityGroupBy,
      groupLevels: state.activityGroupLevels,
      sortLevels: state.activitySortLevels,
      presentation: visualPreferences.presentation,
    });
    mountWorkspaceLayoutSelector(layoutSelectorHost, {
      locale: state.locale,
      current: state.p6Layout,
      previewScope: layoutPreviewScope,
      // The default policy grants layout writes (PROJECT_WRITE) to these roles
      // and to none else, so the control mirrors the server gate.
      canSave: canWriteProject(activeWorkspaceRoles),
      dirty: layoutDirty,
      // Delete needs a layout-service route that does not exist yet; the button
      // states that truthfully instead of pretending a removal happened.
      canDelete: false,
      deleteReason: translateWorkspaceUiText(
        state.locale,
        "Deleting a stored layout needs a layout-service delete endpoint; it is not available yet.",
        "حذف چیدمان ذخیره‌شده به نقطهٔ پایانی حذف در سرویس چیدمان نیاز دارد؛ هنوز در دسترس نیست.",
      ),
      confirmDiscard: (message) => window.confirm(message),
      loadCatalog: () => loadLayoutCatalog(aiTransport, state.context, "activity"),
      onPreview: (entry) => {
        if (!state.p6FieldRegistry) return;
        if (!layoutPreviewBase) {
          layoutPreviewBase = state.p6Layout;
          layoutPreviewContextKey = layoutContextKey;
        }
        layoutPreviewScope = entry.scope;
        renderApp(container, setP6Presentation(state, state.p6FieldRegistry, entry.layout), persistence);
      },
      onApply: () => {
        if (state.p6Layout) rememberStoredLayoutSelection(state.context, state.p6Layout);
        layoutPreviewBase = null;
        layoutPreviewScope = null;
        layoutPreviewContextKey = null;
        renderApp(container, state, persistence);
      },
      onCancel: () => {
        const base = layoutPreviewBase;
        layoutPreviewBase = null;
        layoutPreviewScope = null;
        layoutPreviewContextKey = null;
        if (base && state.p6FieldRegistry) {
          renderApp(container, setP6Presentation(state, state.p6FieldRegistry, base), persistence);
        } else {
          renderApp(container, state, persistence);
        }
      },
      onSave: () => {
        void saveCurrentLayout();
      },
      onSaveAs: (name) => {
        void saveLayoutAs(name);
      },
      onRename: (name) => {
        void saveCurrentLayout(name);
      },
      onNew: (name) => {
        void newLayoutFromDefault(name);
      },
      onResetDefault: () => {
        void resetLayoutToDefault();
      },
      onExport: exportCurrentLayout,
      onImport: (text) => {
        void importLayout(text);
      },
      onReload: (scope) => {
        void reloadStoredLayout(scope);
      },
    });
    restoreStoredLayoutSelection();
  }

  const assignmentsPage = workspace.querySelector<HTMLElement>("[data-assignments-page]");
  if (assignmentsPage) {
    updateWorkspaceAssignmentsPage(assignmentsPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canWrite: canWriteProject(activeWorkspaceRoles),
      activities: state.activities.map((activity) => ({
        id: activity.id,
        code: activity.code,
        name: activity.name,
      })),
      // Edit > User Preferences governs the Units/Time and cost display form.
      presentation: visualPreferences.presentation,
      // …and the Dates tab reads period dates in this project's calendar.
      calendarMode: state.calendarMode,
    });
  }

  const resourcesPage = workspace.querySelector<HTMLElement>("[data-resources-page]");
  if (resourcesPage) {
    updateWorkspaceResourcesPage(resourcesPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      // The usage profile prints the stored rate in the preferred form.
      presentation: visualPreferences.presentation,
      calendarMode: state.calendarMode,
      // Row 114: the Assistance box decides whether New Resource is guided (user-guide:2961).
      useNewResourceWizard: wizardEnabledFor(currentUserPreferences(), "resource"),
    });
  }

  const expensesPage = workspace.querySelector<HTMLElement>("[data-expenses-page]");
  if (expensesPage) {
    mountWorkspaceExpensesPage(expensesPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canWrite: canWriteProject(activeWorkspaceRoles),
      activities: state.activities.map((activity) => ({
        id: activity.id,
        code: activity.code,
        name: activity.name,
      })),
      wbsNodes: state.wbsNodes.map((node) => ({
        id: node.id,
        code: node.localCode,
        name: node.name,
      })),
    });
  }

  const thresholdsPage = workspace.querySelector<HTMLElement>("[data-thresholds-page]");
  if (thresholdsPage) {
    mountWorkspaceThresholdsPage(thresholdsPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canWrite: canWriteProject(activeWorkspaceRoles),
    });
  }

  const risksPage = workspace.querySelector<HTMLElement>("[data-risks-page]");
  if (risksPage) {
    mountWorkspaceRisksPage(risksPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canWrite: canWriteProject(activeWorkspaceRoles),
    });
  }

  const reportsPage = workspace.querySelector<HTMLElement>("[data-reports-page]");
  if (reportsPage) {
    mountWorkspaceReportsPage(reportsPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canWrite: canWriteProject(activeWorkspaceRoles),
    });
  }

  const trackingPage = workspace.querySelector<HTMLElement>("[data-tracking-page]");
  if (trackingPage) {
    mountWorkspaceTrackingPage(trackingPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
    });
  }

  const administrationPage = workspace.querySelector<HTMLElement>("[data-administration-page]");
  if (administrationPage) {
    mountWorkspaceAdministrationPage(administrationPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canAdmin: canAdministerProject(activeWorkspaceRoles),
      initialTab: pendingAdminTab ?? undefined,
      // The General tab is the only place these defaults change, so the cached
      // copy is dropped here and read back from the server (ch. 12 printed p. 5:
      // the new duration "applies only to activities added after the change").
      onPreferencesSaved: () => {
        // The reload below re-renders the workspace and remounts this window, so the tab
        // the administrator is on is captured first and handed back as initialTab. Without
        // it a save on the Industry tab (ch. 12 printed p. 9) or the Exception Site List
        // lands the dialog on General and its confirmation line with it.
        //
        // What the handover does not buy, measured by ADM-006's own walk on this path (HS-009): the
        // remount carries the tab and starts a fresh module state, so the notice is empty again before a
        // 100 ms DOM sample can see it - the client's "Preferences saved." was recorded by a
        // MutationObserver installed before the submit, across 200 live samples that all read empty. No
        // printed page asks for that line, and ADM-006's clause is the stored choice and the defaults
        // tied to it, so the carry is booked in the matrix row and in
        // docs/workspace/evidence/line3-hs009-adm006-witness-2026-12-23/witness.md rather than widened
        // into the mount signature here.
        const openedTab = openAdminTabOf(workspace);
        if (openedTab) {
          pendingAdminTab = openedTab;
        }
        activeActivityDurationDefaultProjectId = null;
        void loadActiveActivityDurationDefault(container, state.context);
        // ADM-004b: the Online Help URL / F1 switch the administrator just saved drive the
        // Help menu row and F1, so the cached pair is re-read and the shell repainted.
        activeOnlineHelpProjectId = null;
        activeOnlineHelpPreference = null;
        activeTimeAbbrevProjectId = null;
        activeTimeAbbrev = {};
        activeCodeHierarchyProjectId = null;
        activeCodeSeparator = "";
        activeCodeLimits = {};
        // ADM-004h: the Industry tab is the same row, so its derived vocabulary goes stale here
        // too. Clearing it keeps the captions as the pages wrote them until the re-read lands the
        // new industry, rather than leaving a half-switched sheet on screen.
        clearIndustryTerminologySnapshot();
        void loadActiveOnlineHelpPreference(container, state.context);
      },
    });
    // Seed the memory from the handover so a repaint that arrives before this window's own reads land -
    // when no body is painted and nothing can be read back - still knows the tab it is remounting.
    if (pendingAdminTab) rememberedAdminTab = pendingAdminTab;
    pendingAdminTab = null;
  }

  const exchangePage = workspace.querySelector<HTMLElement>("[data-exchange-page]");
  if (exchangePage) {
    mountWorkspaceExchangePage(exchangePage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canWrite:
        canWriteProject(activeWorkspaceRoles),
    });
  }

  const backupPage = workspace.querySelector<HTMLElement>("[data-backup-page]");
  if (backupPage) {
    mountWorkspaceBackupPage(backupPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      canWrite:
        canWriteProject(activeWorkspaceRoles),
      canRestore: isProjectAdmin(activeWorkspaceRoles),
    });
  }

  const issuesPage = workspace.querySelector<HTMLElement>("[data-issues-page]");
  if (issuesPage) {
    mountWorkspaceIssuesPage(issuesPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      activities: state.activities.map((activity) => ({
        id: activity.id,
        code: activity.code,
        name: activity.name,
      })),
      wbsNodes: state.wbsNodes.map((node) => ({
        id: node.id,
        code: node.localCode,
        name: node.name,
      })),
    });
  }

  const documentsPage = workspace.querySelector<HTMLElement>("[data-documents-page]");
  if (documentsPage) {
    mountWorkspaceDocumentsPage(documentsPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      // PROJECT_WRITE is granted to planner and project_admin by the default
      // policy, so the register mirrors that server gate exactly.
      canWrite: canWriteProject(activeWorkspaceRoles),
      canApprove: isProjectAdmin(activeWorkspaceRoles),
    });
  }

  const costPage = workspace.querySelector<HTMLElement>("[data-cost-page]");
  if (costPage) {
    mountWorkspaceCostPage(costPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      onNavigate: (menu) => activateWindow(menu),
      canWrite: canWriteProject(activeWorkspaceRoles),
      canApprove: isProjectAdmin(activeWorkspaceRoles),
    });
  }

  const progressPage = workspace.querySelector<HTMLElement>("[data-progress-page]");
  if (progressPage) {
    mountWorkspaceProgressPage(progressPage, {
      transport: aiTransport,
      context: state.context,
      locale: state.locale,
      initialActivityId: progressSelection,
      onUpdated: async (activity) => {
        // Progress is stored by the shared activity service. Re-read the
        // workspace so the activity grid and Gantt show the same persisted
        // values, while keeping the Progress window and selection in place.
        progressSelection = activity.activityId;
        const refreshed = await new WorkspaceReadClient(aiTransport).load(state.context, {
          locale: state.locale,
          calendarMode: state.calendarMode,
          primaryCalendarId: activeProjectSummary?.project_id === state.context.project_id ? activeProjectSummary.primary_calendar_id ?? null : null,
        });
        if (!refreshed.ok) return;
        const nextState = await hydrateRelationshipLagRegister(
          await loadP6Presentation(refreshed.data, aiTransport, state.context),
          aiTransport,
        );
        // Progress writes refresh the data; the Activities criteria the operator set stay put, exactly as
        // in `refreshWorkspaceAfterWbsMutation` (engineering pages.txt:24287-24291).
        const live = currentWorkspaceState ?? state;
        renderApp(
          container,
          carryActivityViewCriteria({ ...nextState, activeMenu: "progress", locale: live.locale }, live),
          persistence,
        );
      },
    });
  }

  // Comments are scoped to the item currently selected in the workspace: an
  // activity, the selected WBS element, or the project as a whole. They are
  // browser-local notes and must never look like project database records.
  const selectedWbsNode = state.wbsNodes.find((node) => node.id === state.selectedWbsId);
  const commentsEntity =
    state.activeMenu === "schedule" && state.selectedActivityId
      ? { entityKind: "activity" as const, entityId: state.selectedActivityId, entityLabel: state.selectedActivityId }
      : state.activeMenu === "project" && selectedWbsNode
        ? { entityKind: "wbs" as const, entityId: selectedWbsNode.id, entityLabel: `${selectedWbsNode.localCode} — ${selectedWbsNode.name}` }
        : {
            entityKind: (state.activeMenu === "schedule" ? "project" : state.activeMenu) as "project" | "progress" | "resources" | "cost" | "documents" | "reports" | "control" | "settings",
            entityId: state.context.project_id,
            entityLabel: state.context.project_id,
          };
  enhanceWorkspaceComments(workspace, {
    projectId: state.context.project_id,
    locale: state.locale,
    ...commentsEntity,
  });

  const formulaColumnFieldIds = (state.p6Layout?.columns ?? []).map(
    (column) => column.field_id,
  );
  const refreshFormulaProjection = async (): Promise<void> => {
    // Re-read the workspace so the registry includes the newly saved formula as
    // a computed Activity field. The column is not silently inserted into the
    // layout; the planner chooses "Show in grid" explicitly.
    await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
  };
  const addFormulaColumnToLayout = async (formulaId: string): Promise<void> => {
    let next: WorkspaceState = state;
    if (state.p6FieldRegistry) {
      const registry = await createP6FieldRegistryProvider(
        aiTransport,
        state.context,
      ).getRegistry();
      next = { ...state, p6FieldRegistry: registry };
    }
    try {
      next = addP6Field(next, formulaId);
    } catch (error) {
      if (!(error instanceof Error) || error.message !== "FIELD_ALREADY_IN_LAYOUT") {
        throw error;
      }
      return;
    }
    await commitLayout(next);
    await refreshWorkspaceAfterWbsMutation(state.selectedWbsId);
  };
  mountFormulaEditorPanel(
    workspace,
    aiTransport,
    state.context,
    state.locale,
    state.p6FieldRegistry?.fields ?? [],
    {
      canWrite:
        canWriteProject(activeWorkspaceRoles),
      layoutFieldIds: formulaColumnFieldIds,
      onCreated: async () => {
        await refreshFormulaProjection();
      },
      onApply: async (record) => {
        await addFormulaColumnToLayout(record.formula.formula_id);
      },
    },
  );
  mountInterchangePanel(
    workspace,
    aiTransport,
    state.context,
    state.locale,
    state.activities,
  );
  mountCapacityPanel(workspace, aiTransport, state.context, state.locale);
  if (pendingDesktopFocusSelector) {
    const selector = pendingDesktopFocusSelector;
    pendingDesktopFocusSelector = null;
    focusWhenReady(selector);
  }
  if (pendingDesktopAction) {
    const action = pendingDesktopAction;
    pendingDesktopAction = null;
    window.setTimeout(action, 0);
  }
  syncWindowDirtyIndicator(container);
}
/**
 * Reads the authoritative project row once per opened project. The Projects
 * window and the title bar show its real name, start date and calendar; a
 * failed read leaves them blank instead of inventing values.
 */
async function loadActiveProjectSummary(
  container: HTMLElement,
  bootstrap: ProjectBootstrap,
  projectId: string,
): Promise<void> {
  const result = await bootstrap.loadProjectSummary(projectId);
  if (!result.ok) return;
  const current = currentWorkspaceState;
  if (!current || current.context.project_id !== projectId) return;
  activeProjectSummary = result.data.project;
  activeProjectSummaryProjectId = projectId;
  // Only the Projects window and the chrome consume this record. Re-rendering
  // any other surface would discard an editor the user opened while this read
  // was in flight, so the render waits until something visible depends on it.
  const listedName = currentBootstrap?.openableProjects()
    .find((project) => project.project_id === projectId)?.name;
  if (current.activeMenu === "project" || (result.data.project.name && result.data.project.name !== listedName)) {
    repaintWorkspaceAfterBackgroundRead(container, current);
  }
}

/**
 * Reads the open project's real cost-account hierarchy once. Project defaults
 * and the activity editor choose from these stored accounts; the browser never
 * invents an account identifier.
 */
async function loadActiveCostAccounts(
  container: HTMLElement,
  bootstrap: ProjectBootstrap,
  projectId: string,
): Promise<void> {
  if (activeCostAccountsProjectId === projectId || activeCostAccountsInflight.has(projectId)) return;
  activeCostAccountsInflight.add(projectId);
  try {
    const result = await bootstrap.loadProjectCostAccounts(projectId);
    const current = currentWorkspaceState;
    if (!current || current.context.project_id !== projectId) return;
    activeCostAccounts = result.ok
      ? result.data.cost_accounts
          .map((entry) => entry.cost_account)
          .filter((entry) => entry && typeof entry.account_id === "string" && entry.account_id.trim())
      : [];
    activeCostAccountsProjectId = projectId;
    repaintWorkspaceAfterBackgroundRead(container, current);
  } finally {
    activeCostAccountsInflight.delete(projectId);
  }
}

/**
 * Reads the project's resource master once per opened project so the activity
 * editor's Primary Resource choices come from the register. A failure is kept as
 * an error code and the editor still shows the stored id: the read model's rule is
 * that an unavailable field is reported, not estimated.
 */
async function loadActiveResourceDictionary(
  container: HTMLElement,
  context: ProjectContext,
): Promise<void> {
  const projectId = context.project_id;
  if (activeResourceDictionaryProjectId === projectId || activeResourceDictionaryInflight.has(projectId)) return;
  activeResourceDictionaryInflight.add(projectId);
  try {
    const result = await loadResourceDictionary(new FetchApiTransport(window.location.origin), context);
    const current = currentWorkspaceState;
    if (!current || current.context.project_id !== projectId) return;
    activeResourceDictionary = result.ok ? result.data : [];
    activeResourceDictionaryError = result.ok ? null : result.error.code;
    activeResourceDictionaryProjectId = projectId;
    repaintWorkspaceAfterBackgroundRead(container, current);
  } finally {
    activeResourceDictionaryInflight.delete(projectId);
  }
}

/**
 * The tabs this browser has open, which is what Help's disable rules read: "$PROJECT_CODES or
 * $PROJECT_IDS … are disabled on the Tools menu when you do not have any projects open" (23089-23091).
 * An empty strip is reported as the URL's own project rather than as nothing, because the request
 * proves that window exists; the server treats an explicit empty list as "nothing is open".
 */
function openProjectIdsForShell(context: ProjectContext): string[] {
  const open = currentBootstrap?.projectTabs()?.open ?? [];
  return open.length ? [...open] : [context.project_id];
}

/** Reads the Tools rows of the external-application dictionary for one open-project set. */
async function loadActiveExternalApplications(
  container: HTMLElement,
  context: ProjectContext,
): Promise<void> {
  const key = `${context.project_id}|${openProjectIdsForShell(context).join(",")}`;
  if (activeExternalApplicationsKey === key || activeExternalApplicationsInflight.has(key)) return;
  activeExternalApplicationsInflight.add(key);
  try {
    const result = await loadExternalApplicationMenu(
      new FetchApiTransport(window.location.origin),
      context,
      {
        openProjects: openProjectIdsForShell(context),
        selectedProject: context.project_id,
        language: currentWorkspaceState?.locale ?? "en",
      },
    );
    const current = currentWorkspaceState;
    if (!current || current.context.project_id !== context.project_id) return;
    if (result.ok) {
      activeExternalApplications = result.data;
      activeExternalApplicationsError = null;
    } else {
      // A refused read shows no rows rather than rows this client invented; the code is kept so the
      // audit record can say whether it was 403 PRIVILEGE_DENIED or an unavailable dictionary.
      activeExternalApplications = [];
      activeExternalApplicationsError = result.error.code;
    }
    activeExternalApplicationsKey = key;
    repaintWorkspaceAfterBackgroundRead(container, current);
  } finally {
    activeExternalApplicationsInflight.delete(key);
  }
}

/**
 * Reads the Data Date once per opened project from the schedule settings the
 * server owns. A missing or failed read leaves the Gantt without a Data Date
 * line instead of inventing a project reference date.
 */
async function loadActiveProjectDataDate(container: HTMLElement, context: ProjectContext): Promise<void> {
  const projectId = context.project_id;
  if (activeProjectDataDateInflight.has(projectId)) return;
  activeProjectDataDateInflight.add(projectId);
  try {
    const result = await loadScheduleDataDate(new FetchApiTransport(window.location.origin), context);
    if (!result.ok) return;
    const current = currentWorkspaceState;
    if (!current || current.context.project_id !== projectId) return;
    if (activeProjectDataDateProjectId === projectId && activeProjectDataDate === result.data) return;
    activeProjectDataDate = result.data;
    activeProjectDataDateProjectId = projectId;
    repaintWorkspaceAfterBackgroundRead(container, current);
    void loadActiveEarnedValuePeriodSeries(container, context);
  } finally {
    activeProjectDataDateInflight.delete(projectId);
  }
}

function activeProjectDataDateFor(projectId: string): string | null {
  return activeProjectDataDateProjectId === projectId ? activeProjectDataDate : null;
}

/**
 * Reads the General tab default activity duration from the Admin Preferences row
 * the server owns. ch. 12 printed p. 5 makes it "the default activity duration for
 * new activities added in all projects", so the Add Activity form starts from it;
 * a refused read or an unset field leaves the form's own starting value rather than
 * inventing a duration (Decision Register D-603).
 */
async function loadActiveActivityDurationDefault(
  container: HTMLElement,
  context: ProjectContext,
): Promise<void> {
  const projectId = context.project_id;
  if (activeActivityDurationDefaultInflight.has(projectId)) return;
  activeActivityDurationDefaultInflight.add(projectId);
  try {
    const result = await loadPreferences(
      new FetchApiTransport(window.location.origin),
      context,
    );
    if (!result.ok) return;
    const current = currentWorkspaceState;
    if (!current || current.context.project_id !== projectId) return;
    if (
      activeActivityDurationDefaultProjectId === projectId &&
      activeActivityDurationDefault === result.data.defaultActivityDuration
    ) {
      return;
    }
    activeActivityDurationDefault = result.data.defaultActivityDuration;
    activeActivityDurationDefaultProjectId = projectId;
    repaintWorkspaceAfterBackgroundRead(container, current);
  } finally {
    activeActivityDurationDefaultInflight.delete(projectId);
  }
}

function activeActivityDurationDefaultFor(projectId: string): string {
  return activeActivityDurationDefaultProjectId === projectId
    ? activeActivityDurationDefault
    : "";
}

// ADM-004b: the Admin Preferences Online Help pair the Help menu and F1 obey (Help ch.12
// printed p.8 of 49, ch.14 printed p.108). Read once per project activation and again after
// Admin Preferences saves; null means the pair was never read and the shell follows the
// printed defaults (Oracle URL on, local help for F1).
let activeOnlineHelpProjectId: string | null = null;
let activeOnlineHelpPreference: { url: string; enabled: boolean; f1Online: boolean } | null = null;
const activeOnlineHelpInflight = new Set<string>();
// ADM-004c: the Admin Preferences Time Periods abbreviations (Help ch.14 printed p.173) the
// duration/unit display labels obey; keyed to the project whose preferences were read.
type AdminTimeAbbreviations = Partial<Record<"hour" | "day" | "week" | "month" | "year", string>>;
let activeTimeAbbrevProjectId: string | null = null;
let activeTimeAbbrev: AdminTimeAbbreviations = {};
// ADM-004d: the General tab's Code Separator (G57530-01 p. 38, ch. 14 printed p. 72) and
// the five *Code tree maximum levels* fields (ch. 14 printed pp. 44-45) the code
// dictionary measures a value's levels against. Both come from the same preferences read
// the Online Help pair uses, keyed to the project that read produced, so the window
// states the rule the server applies instead of a second one.
let activeCodeHierarchyProjectId: string | null = null;
let activeCodeSeparator = "";
let activeCodeLimits: Record<string, number | null> = {};

function adminTimeAbbreviationsOf(preferences: { timePeriods?: { abbreviations?: Record<string, string> } | null } | null): AdminTimeAbbreviations {
  const raw = preferences?.timePeriods?.abbreviations ?? {};
  const out: AdminTimeAbbreviations = {};
  const pairs: ReadonlyArray<readonly ["hour" | "day" | "week" | "month" | "year", string]> = [
    ["hour", "abbreviationHour"],
    ["day", "abbreviationDay"],
    ["week", "abbreviationWeek"],
    ["month", "abbreviationMonth"],
    ["year", "abbreviationYear"],
  ];
  for (const [unit, key] of pairs) {
    const value = typeof raw[key] === "string" ? raw[key].trim() : "";
    if (value.length > 0 && value.length <= 12) out[unit] = value;
  }
  return out;
}


async function loadActiveOnlineHelpPreference(
  container: HTMLElement,
  context: ProjectContext,
): Promise<void> {
  const projectId = context.project_id;
  if (activeOnlineHelpInflight.has(projectId)) return;
  activeOnlineHelpInflight.add(projectId);
  try {
    const result = await loadPreferences(
      new FetchApiTransport(window.location.origin),
      context,
    );
    if (!result.ok) return;
    const current = currentWorkspaceState;
    if (!current || current.context.project_id !== projectId) return;
    const rawUrl = result.data.onlineHelpUrl;
    const url = rawUrl === null ? ONLINE_HELP_DEFAULT_URL : rawUrl.trim();
    const enabled = result.data.onlineHelpEnabled === null
      ? url.length > 0
      : result.data.onlineHelpEnabled === true && url.length > 0;
    const f1Online = enabled && result.data.onlineHelpF1Enabled === true;
    const nextAbbrev = adminTimeAbbreviationsOf(result.data);
    const abbrevChanged = activeTimeAbbrevProjectId !== projectId
      || JSON.stringify(activeTimeAbbrev) !== JSON.stringify(nextAbbrev);
    activeTimeAbbrevProjectId = projectId;
    activeTimeAbbrev = nextAbbrev;
    // The separator is trimmed exactly as workspace-administration.ts:7969 stores one
    // typed character, and an empty cell means the tab never defined one, which the
    // server reads as "no hierarchy" rather than "a separator of nothing".
    const nextSeparator =
      typeof result.data.codeSeparator === "string" ? result.data.codeSeparator.trim() : "";
    const nextLimits = { ...(result.data.dataLimits ?? {}) };
    const codeHierarchyChanged = activeCodeHierarchyProjectId !== projectId
      || activeCodeSeparator !== nextSeparator
      || JSON.stringify(activeCodeLimits) !== JSON.stringify(nextLimits);
    activeCodeHierarchyProjectId = projectId;
    activeCodeSeparator = nextSeparator;
    activeCodeLimits = nextLimits;
    // ADM-004h: the same row carries the Industry tab choice, and ch. 12 printed p. 9 makes it
    // decide which of the two printed vocabularies the budget, cost and duration captions use.
    // The printed Note makes a change effective for a user from their next login, so this read -
    // the one activation already performs - is where the snapshot is set; onPreferencesSaved below
    // is where the administrator who made the change picks it up in their own session.
    const nextIndustry = industrySnapshotFromPreferences(projectId, result.data);
    const industryChanged =
      JSON.stringify(readIndustryTerminologySnapshot(projectId))
      !== JSON.stringify(nextIndustry);
    setIndustryTerminologySnapshot(nextIndustry);
    // Keep the one presentation object every renderer reads in step with the stored row.
    visualPreferences.presentation.formats.timeAbbreviations = nextAbbrev;
    const previous = activeOnlineHelpProjectId === projectId ? activeOnlineHelpPreference : null;
    if (
      previous !== null
      && previous.url === url
      && previous.enabled === enabled
      && previous.f1Online === f1Online
      && !abbrevChanged
      && !codeHierarchyChanged
      && !industryChanged
    ) {
      // Nothing moved, so the window this session fell back to is spent: either an earlier read
      // already applied the industry's window, or the reader has since chosen one of their own.
      industryStartupSessionMenu = null;
      return;
    }
    activeOnlineHelpProjectId = projectId;
    activeOnlineHelpPreference = { url, enabled, f1Online };
    const startupMenu = industryStartupMenuWhenUnremembered(
      current.activeMenu,
      industryStartupSessionMenu,
      moduleMenuFromPath(window.location.pathname) ?? readWorkspaceMenuPreference(),
    );
    industryStartupSessionMenu = null;
    repaintWorkspaceAfterBackgroundRead(
      container,
      startupMenu ? { ...current, activeMenu: startupMenu } : current,
    );
  } finally {
    activeOnlineHelpInflight.delete(projectId);
  }
}

function activeOnlineHelpFor(projectId: string): { url: string; enabled: boolean; f1Online: boolean } | null {
  return activeOnlineHelpProjectId === projectId ? activeOnlineHelpPreference : null;
}

function baselineScopeKey(context: ProjectContext): string {
  return `${context.tenant_id}:${context.project_id}:${context.revision}`;
}

function activeBaselineFactsFor(context: ProjectContext): ActiveBaselineFacts | null {
  return activeBaselineFacts && activeBaselineFacts.scopeKey === baselineScopeKey(context)
    ? activeBaselineFacts
    : null;
}

/** Status-bar name of the baseline currently projected onto the Gantt. */
function activeBaselineNameFor(projectId: string): string | null {
  const current = currentWorkspaceState;
  if (!current || current.context.project_id !== projectId) return null;
  return activeBaselineFactsFor(current.context)?.name ?? null;
}

/**
 * Picks the baseline whose stored windows the Gantt projects. The newest
 * PRIMARY baseline wins; a single USER_SELECTED baseline is accepted only when
 * it is the project's only baseline. Anything ambiguous leaves the Gantt with
 * no baseline bar rather than choosing a baseline the project did not assign.
 */
function selectCurrentBaseline(baselines: readonly BaselineRecord[]): BaselineRecord | null {
  if (!baselines.length) return null;
  const newestFirst = [...baselines].sort((left, right) => {
    const leftTime = Number.isFinite(Date.parse(left.createdAt)) ? Date.parse(left.createdAt) : 0;
    const rightTime = Number.isFinite(Date.parse(right.createdAt)) ? Date.parse(right.createdAt) : 0;
    return rightTime - leftTime;
  });
  return newestFirst.find((item) => item.baselineType === "PRIMARY") ?? (baselines.length === 1 ? baselines[0]! : null);
}

function sameBaselineFacts(left: ActiveBaselineFacts, right: ActiveBaselineFacts): boolean {
  if (left.scopeKey !== right.scopeKey || left.baselineId !== right.baselineId) return false;
  const leftIds = Object.keys(left.activities);
  if (leftIds.length !== Object.keys(right.activities).length) return false;
  return leftIds.every((id) => {
    const a = left.activities[id]!;
    const b = right.activities[id];
    return Boolean(b) && a.start === b!.start && a.finish === b!.finish;
  });
}

/**
 * Reads the selected stored baseline once per opened project, then projects
 * its activity windows into the baseline cells. A failed or empty read leaves
 * the Gantt without baseline bars instead of drawing a derived window.
 */
async function loadActiveProjectBaseline(container: HTMLElement, context: ProjectContext): Promise<void> {
  const scopeKey = baselineScopeKey(context);
  if (activeBaselineInflight.has(scopeKey)) return;
  activeBaselineInflight.add(scopeKey);
  try {
    const transport = new FetchApiTransport(window.location.origin);
    const listed = await loadBaselines(transport, context);
    if (!listed.ok) return;
    const selected = selectCurrentBaseline(listed.data);
    if (!selected) return;
    const read = await loadBaselineActivityDates(transport, context, selected.baselineId);
    if (!read.ok) return;
    const activities: Record<string, { start: string; finish: string }> = {};
    for (const row of read.data) {
      activities[row.activityId] = { start: row.plannedStart, finish: row.plannedFinish };
    }
    const current = currentWorkspaceState;
    if (!current || baselineScopeKey(current.context) !== scopeKey) return;
    const next: ActiveBaselineFacts = { scopeKey, baselineId: selected.baselineId, name: selected.name, activities };
    if (activeBaselineFacts && sameBaselineFacts(activeBaselineFacts, next)) return;
    activeBaselineFacts = next;
    repaintWorkspaceAfterBackgroundRead(container, current);
  } finally {
    activeBaselineInflight.delete(scopeKey);
    void loadActiveEarnedValuePeriodSeries(container, context);
  }
}

/** The authoritative assignment-period read the Activity Usage views project. */
function activeActivityUsageSource(projectId: string) {
  if (activeAssignmentPeriodsProjectId !== projectId) {
    return { status: "loading" as const, errorCode: null, periods: [] as readonly AssignmentPeriod[] };
  }
  return {
    status: activeAssignmentPeriodsStatus,
    errorCode: activeAssignmentPeriodsError,
    periods: activeAssignmentPeriods,
  };
}

/**
 * Reads the stored assignment periods once per opened project. The Activity
 * Usage Profile and Spreadsheet only ever display these persisted facts; a
 * failed read leaves them disabled with the server's error code.
 */
async function loadActiveAssignmentPeriods(
  container: HTMLElement,
  context: ProjectContext,
  force = false,
): Promise<void> {
  const projectId = context.project_id;
  if (activeAssignmentPeriodsInflight.has(projectId)) return;
  if (!force && activeAssignmentPeriodsProjectId === projectId && activeAssignmentPeriodsStatus === "loaded") return;
  activeAssignmentPeriodsInflight.add(projectId);
  const previousProject = activeAssignmentPeriodsProjectId;
  activeAssignmentPeriodsProjectId = projectId;
  activeAssignmentPeriodsStatus = "loading";
  activeAssignmentPeriodsError = null;
  if (previousProject !== projectId) activeAssignmentPeriods = [];
  const current = currentWorkspaceState;
  if (current && current.context.project_id === projectId) repaintWorkspaceAfterBackgroundRead(container, current);
  try {
    const result = await loadAssignmentPeriods(new FetchApiTransport(window.location.origin), context);
    if (!currentWorkspaceState || currentWorkspaceState.context.project_id !== projectId) return;
    if (result.ok) {
      activeAssignmentPeriods = result.data;
      activeAssignmentPeriodsStatus = "loaded";
    } else {
      activeAssignmentPeriodsStatus = "error";
      activeAssignmentPeriodsError = result.error.code;
    }
    repaintWorkspaceAfterBackgroundRead(container, currentWorkspaceState);
  } finally {
    activeAssignmentPeriodsInflight.delete(projectId);
  }
}

/** Identity of the financial-period series state: scope, baseline and Data Date. */
function earnedValuePeriodSeriesKey(context: ProjectContext): string {
  const baselineId = activeBaselineFactsFor(context)?.baselineId ?? "";
  const dataDate = activeProjectDataDateFor(context.project_id) ?? "";
  return `${baselineScopeKey(context)}:${baselineId}:${dataDate}`;
}

function activeEarnedValuePeriodSeriesSource(context: ProjectContext): EarnedValuePeriodSeriesSource {
  return activeEarnedValuePeriodSeriesKey === earnedValuePeriodSeriesKey(context)
    ? activeEarnedValuePeriodSeries
    : DISABLED_EVM_PERIOD_SERIES;
}

/**
 * Reads the financial-period Earned Value series for the Activity Usage Profile
 * only while its Data tab option is on. The series always comes from the stored
 * financial periods, period actuals and the shared EVM core; a missing baseline
 * or a server error is surfaced instead of drawing a derived curve.
 */
async function loadActiveEarnedValuePeriodSeries(
  container: HTMLElement,
  context: ProjectContext,
  force = false,
): Promise<void> {
  let enabled = false;
  try {
    enabled = readProfileOptions(window.localStorage, context, "activity-usage").financialPeriods;
  } catch {
    enabled = false;
  }
  if (!enabled) {
    activeEarnedValuePeriodSeries = DISABLED_EVM_PERIOD_SERIES;
    activeEarnedValuePeriodSeriesKey = null;
    return;
  }
  const projectId = context.project_id;
  const key = earnedValuePeriodSeriesKey(context);
  if (activeEarnedValuePeriodSeriesInflight.has(key)) return;
  if (!force && activeEarnedValuePeriodSeriesKey === key && activeEarnedValuePeriodSeries.status === "loaded") return;
  activeEarnedValuePeriodSeriesInflight.add(key);
  const baselineId = activeBaselineFactsFor(context)?.baselineId ?? null;
  const current = currentWorkspaceState;
  if (baselineId === null) {
    activeEarnedValuePeriodSeries = { status: "error", errorCode: "BASELINE_REQUIRED", series: null };
    activeEarnedValuePeriodSeriesKey = key;
    activeEarnedValuePeriodSeriesProjectId = projectId;
    activeEarnedValuePeriodSeriesInflight.delete(key);
    if (current && current.context.project_id === projectId) repaintWorkspaceAfterBackgroundRead(container, current);
    return;
  }
  activeEarnedValuePeriodSeries = { status: "loading", errorCode: null, series: null };
  activeEarnedValuePeriodSeriesKey = key;
  activeEarnedValuePeriodSeriesProjectId = projectId;
  if (current && current.context.project_id === projectId) repaintWorkspaceAfterBackgroundRead(container, current);
  try {
    const result = await loadEarnedValuePeriodSeries(
      new FetchApiTransport(window.location.origin),
      context,
      { baselineId, dataDate: activeProjectDataDateFor(projectId) },
    );
    const latest = currentWorkspaceState;
    if (!latest || earnedValuePeriodSeriesKey(latest.context) !== key) return;
    activeEarnedValuePeriodSeries = result.ok
      ? { status: "loaded", errorCode: null, series: result.data }
      : { status: "error", errorCode: result.error.code, series: null };
    repaintWorkspaceAfterBackgroundRead(container, latest);
  } finally {
    activeEarnedValuePeriodSeriesInflight.delete(key);
  }
}

/** The name the server already gave us for this project, from record or session list. */
function activeProjectLabel(projectId: string): string {
  if (activeProjectSummary && activeProjectSummaryProjectId === projectId && activeProjectSummary.name) {
    return activeProjectSummary.name;
  }
  const listed = currentBootstrap?.openableProjects()
    .find((project) => project.project_id === projectId)?.name
    ?? currentBootstrap?.sharedProjects()
      .find((project) => project.project_id === projectId)?.name;
  return listed || projectId;
}

function renderBootstrapState(
  container: HTMLElement,
  state: ProjectBootstrapState,
  bootstrap: ProjectBootstrap,
  locale: WorkspaceLocale = getInitialLocale(),
): void {
  applyDocumentLocale(locale);
  const t = getBootstrapLabels(locale);
  if (state.status === "ready") {
    // The server confirmed this context, so it is safe to remember it and to
    // reopen the same project and menu after a refresh.
    currentBootstrap = bootstrap;
    // The Projects register can be right-clicked before anything else in the session
    // happens, so pp.24-25's menu answers are read as soon as the server confirms the context.
    void prefetchScenarioMenuStates();
    void prefetchScenarioSourceLinks(container);
    activeWorkspaceUserId = state.userId;
    activeWorkspaceRoles = state.roles;
    if (!state.sharedReference) {
      rememberOpenedProject(state.userId, state.context.project_id);
    }
    if (activeProjectSummaryProjectId !== state.context.project_id) activeProjectSummary = null;
    activeProjectSummaryProjectId = state.context.project_id;
    if (activeCostAccountsProjectId !== state.context.project_id) {
      activeCostAccounts = [];
      activeCostAccountsProjectId = null;
    }
    if (activeResourceDictionaryProjectId !== state.context.project_id) {
      activeResourceDictionary = [];
      activeResourceDictionaryProjectId = null;
      activeResourceDictionaryError = null;
    }
    if (activeProjectDataDateProjectId !== state.context.project_id) {
      activeProjectDataDate = null;
      activeProjectDataDateProjectId = null;
    }
    // Baseline windows are revision-scoped; a project or revision transition
    // drops them so the outgoing project's bars never paint on the new one.
    if (activeBaselineFacts && !activeBaselineFactsFor(state.context)) {
      activeBaselineFacts = null;
    }
    if (activeAssignmentPeriodsProjectId !== state.context.project_id) {
      activeAssignmentPeriods = [];
      activeAssignmentPeriodsProjectId = null;
      activeAssignmentPeriodsStatus = "loaded";
      activeAssignmentPeriodsError = null;
    }
    if (
      activeEarnedValuePeriodSeriesProjectId !== null
      && activeEarnedValuePeriodSeriesProjectId !== state.context.project_id
    ) {
      activeEarnedValuePeriodSeries = DISABLED_EVM_PERIOD_SERIES;
      activeEarnedValuePeriodSeriesKey = null;
      activeEarnedValuePeriodSeriesProjectId = null;
    }
    // A project transition discards the previous project's unsaved overlay:
    // it is bound to the old context and must not be saved against the new one.
    container.querySelector<HTMLElement>("[data-project-settings-panel]")?.remove();
    // A project tab owns its windows and layout; restore that set before the
    // first paint so the outgoing project's tabs never flash on the new one.
    switchProjectWindows(state.context.project_id);
    renderApp(container, applyRememberedMenu(state.workspace));
    void loadActiveProjectSummary(container, bootstrap, state.context.project_id);
    void loadActiveCostAccounts(container, bootstrap, state.context.project_id);
    void loadActiveResourceDictionary(container, state.context);
    void loadActiveExternalApplications(container, state.context);
    void loadActiveProjectDataDate(container, state.context);
    void loadActiveActivityDurationDefault(container, state.context);
    void loadActiveOnlineHelpPreference(container, state.context);
    void loadActiveProjectBaseline(container, state.context);
    void loadActiveAssignmentPeriods(container, state.context);
    return;
  }

  container.innerHTML = "";

  if (state.status === "loading" || state.status === "opening" || state.status === "creating") {
    const message = state.status === "opening"
      ? t.opening
      : state.status === "creating"
        ? t.creating
        : t.loading;
    const loading = document.createElement("main");
    loading.className = "cp-shell-loading";
    loading.setAttribute("role", "status");
    loading.setAttribute("aria-live", "polite");
    loading.append(createBootstrapHeader(locale, (next) => {
      rememberWorkspaceLocale(next, getAvailableWorkspaceLocales());
      renderBootstrapState(container, state, bootstrap, next);
    }, t.workspaceTitle));
    const text = document.createElement("p");
    text.textContent = message;
    loading.append(text);
    container.append(loading);
    return;
  }

  const renderWithLocale = (next: WorkspaceLocale): void => {
    const available = getAvailableWorkspaceLocales();
    rememberWorkspaceLocale(next, available);
    renderBootstrapState(container, state, bootstrap, next);
  };

  const page = document.createElement("main");
  page.dir = getWorkspaceLocaleDirection(locale);
  page.className = state.status === "empty" || state.status === "selecting"
    ? "cp-project-selection"
    : "cp-shell-error";
  page.append(createBootstrapHeader(locale, renderWithLocale, t.workspaceTitle));

  const appendCreateProjectForm = (): void => {
    const idSuffix = state.status;
    const hintId = `cp-project-name-hint-${idSuffix}`;
    const errorId = `cp-project-name-error-${idSuffix}`;

    const section = document.createElement("section");
    section.className = "cp-project-create";

    const heading = document.createElement("h2");
    heading.textContent = t.createProject;
    section.append(heading);

    const form = document.createElement("form");
    form.className = "cp-project-create-form";
    form.noValidate = true;

    const label = document.createElement("label");
    label.textContent = t.projectName;
    const input = document.createElement("input");
    input.name = "projectName";
    input.id = "cp-project-name";
    input.type = "text";
    input.required = true;
    input.minLength = 2;
    input.maxLength = 120;
    input.autocomplete = "organization";
    input.placeholder = t.projectNamePlaceholder;
    input.setAttribute("aria-describedby", `${hintId} ${errorId}`);
    label.append(input);

    const hint = document.createElement("small");
    hint.id = hintId;
    hint.className = "cp-form-hint";
    hint.textContent = t.projectNameHint;

    const businessDomainLabel = document.createElement("label");
    businessDomainLabel.textContent = t.projectBusinessDomain;
    const businessDomainSelect = document.createElement("select");
    businessDomainSelect.name = "projectBusinessDomain";
    businessDomainSelect.id = "cp-project-business-domain";
    for (const [value, text] of [
      ["", t.businessDomainNotClassified],
      ["construction", t.businessDomainConstruction],
      ["oil_gas", t.businessDomainOilGas],
      ["infrastructure", t.businessDomainInfrastructure],
      ["industrial", t.businessDomainIndustrial],
      ["energy", t.businessDomainEnergy],
      ["other", t.businessDomainOther],
    ] as const) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = text;
      businessDomainSelect.append(option);
    }
    businessDomainLabel.append(businessDomainSelect);

    const descriptionLabel = document.createElement("label");
    descriptionLabel.textContent = t.projectDescription;
    const descriptionInput = document.createElement("textarea");
    descriptionInput.name = "projectDescription";
    descriptionInput.id = "cp-project-description";
    descriptionInput.rows = 3;
    descriptionInput.maxLength = 2000;
    descriptionInput.placeholder = t.projectDescriptionPlaceholder;
    descriptionLabel.append(descriptionInput);

    const startDateLabel = document.createElement("label");
    startDateLabel.textContent = t.projectStartDate;
    const startDateInput = document.createElement("input");
    startDateInput.name = "projectStartDate";
    startDateInput.id = "cp-project-start-date";
    startDateInput.type = "date";
    startDateLabel.append(startDateInput);

    const dateSystemLabel = document.createElement("label");
    dateSystemLabel.textContent = t.projectDateSystem;
    const dateSystemSelect = document.createElement("select");
    dateSystemSelect.name = "projectDateSystem";
    dateSystemSelect.id = "cp-project-date-system";
    for (const [value, text] of [
      ["gregorian", t.dateSystemGregorian],
      ["jalali", t.dateSystemJalali],
    ] as const) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = text;
      dateSystemSelect.append(option);
    }
    dateSystemLabel.append(dateSystemSelect);

    const dateErrorId = `cp-project-start-date-error-${idSuffix}`;
    startDateInput.setAttribute("aria-describedby", dateErrorId);
    const dateError = document.createElement("p");
    dateError.id = dateErrorId;
    dateError.className = "cp-form-error";
    dateError.setAttribute("role", "alert");
    dateError.hidden = true;
    const showDateError = (): void => {
      dateError.textContent = t.validationStartDateInvalid;
      dateError.hidden = false;
      startDateInput.setAttribute("aria-invalid", "true");
    };
    const clearDateError = (): void => {
      dateError.hidden = true;
      dateError.textContent = "";
      startDateInput.removeAttribute("aria-invalid");
    };
    const syncStartDateInput = (): void => {
      const raw = startDateInput.value.trim();
      if (dateSystemSelect.value === "jalali") {
        const canonical = isValidCanonicalIsoDate(raw) ? raw : null;
        startDateInput.type = "text";
        startDateInput.inputMode = "numeric";
        startDateInput.placeholder = t.projectStartDateJalaliPlaceholder;
        startDateInput.value = canonical ? formatJalaliDateInput(canonical) : raw;
        clearDateError();
        return;
      }

      let canonical = raw;
      if (raw) {
        canonical = parseJalaliDateInput(raw)
          ?? (isValidCanonicalIsoDate(raw) ? raw : "");
        if (!canonical) {
          // Never discard invalid typed input by coercing it to a native date
          // field. Keep the user's value and the selected Jalali mode instead.
          dateSystemSelect.value = "jalali";
          showDateError();
          return;
        }
      }
      startDateInput.type = "date";
      startDateInput.inputMode = "";
      startDateInput.placeholder = "";
      startDateInput.value = canonical;
      clearDateError();
    };
    dateSystemSelect.addEventListener("change", syncStartDateInput);
    startDateInput.addEventListener("input", clearDateError);

    const errorMessage = document.createElement("p");
    errorMessage.id = errorId;
    errorMessage.className = "cp-form-error";
    errorMessage.setAttribute("role", "alert");
    errorMessage.hidden = true;

    const showError = (message: string): void => {
      errorMessage.textContent = message;
      errorMessage.hidden = false;
      input.setAttribute("aria-invalid", "true");
    };
    const clearError = (): void => {
      errorMessage.hidden = true;
      errorMessage.textContent = "";
      input.removeAttribute("aria-invalid");
    };

    form.append(label, hint, businessDomainLabel, descriptionLabel, startDateLabel, dateSystemLabel, dateError, errorMessage);

    const submit = document.createElement("button");
    submit.type = "submit";
    submit.textContent = t.createAndOpen;
    form.append(submit);

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearError();
      const name = input.value.trim();
      if (!name) {
        showError(t.validationNameRequired);
        input.focus();
        return;
      }
      if (name.length < 2 || name.length > 120) {
        showError(t.validationNameLength);
        input.focus();
        return;
      }
      const rawStartDate = startDateInput.value.trim();
      const selectedDateSystem = dateSystemSelect.value === "jalali" ? "jalali" : "gregorian";
      const canonicalStartDate = rawStartDate
        ? selectedDateSystem === "jalali"
          ? parseJalaliDateInput(rawStartDate)
          : isValidCanonicalIsoDate(rawStartDate) ? rawStartDate : null
        : null;
      if (rawStartDate && !canonicalStartDate) {
        showDateError();
        startDateInput.focus();
        return;
      }

      submit.disabled = true;
      input.disabled = true;
      descriptionInput.disabled = true;
      startDateInput.disabled = true;
      dateSystemSelect.disabled = true;
      businessDomainSelect.disabled = true;
      submit.textContent = t.creating;
      form.setAttribute("aria-busy", "true");
      const next = await bootstrap.createProject(createProjectId(), name, locale, {
        description: descriptionInput.value.trim(),
        start_date: canonicalStartDate,
        date_system: selectedDateSystem,
        business_domain: businessDomainSelect.value as
          | "construction"
          | "oil_gas"
          | "infrastructure"
          | "industrial"
          | "energy"
          | "other"
          | "",
      });
      form.removeAttribute("aria-busy");
      if (!next) return;
      if (next.status === "ready") {
        renderBootstrapState(container, next, bootstrap, locale);
        return;
      }
      submit.disabled = false;
      input.disabled = false;
      descriptionInput.disabled = false;
      startDateInput.disabled = false;
      dateSystemSelect.disabled = false;
      businessDomainSelect.disabled = false;
      submit.textContent = t.createAndOpen;
      if (next.status === "error") {
        const copy = getBootstrapErrorCopy(locale, next.error);
        showError(`${t.createFailed} (${copy.reference})`);
        input.focus();
        return;
      }
      renderBootstrapState(container, next, bootstrap, locale);
    });

    section.append(form);
    page.append(section);
  };

  if (state.status === "empty" || (state.status === "error" && state.error.code === "NO_PROJECTS_AVAILABLE")) {
    const heading = document.createElement("h1");
    heading.textContent = t.createFirstProject;
    page.append(heading);

    const message = document.createElement("p");
    message.textContent = t.noProjects;
    page.append(message);

    appendCreateProjectForm();
    container.append(page);
    return;
  }

  if (state.status === "selecting") {
    const heading = document.createElement("h1");
    heading.textContent = t.selectProject;
    page.append(heading);

    const description = document.createElement("p");
    description.textContent = t.selectProjectDescription;
    page.append(description);

    const list = document.createElement("div");
    list.className = "cp-project-list";
    list.setAttribute("role", "list");
    list.setAttribute("aria-label", t.projectListAria);
    // Shared reference builds are appended to their own list below, so the lock
    // and its release have to see both groups rather than only the personal one.
    const pickerLists: HTMLElement[] = [list];

    const appendOption = (
      project: ProjectSummary,
      shared: boolean,
      target: HTMLElement = list,
    ): void => {
      const button = document.createElement("button");
      button.type = "button";
      button.setAttribute("role", "listitem");
      button.className = `cp-project-option${shared ? " is-shared" : ""}`;
      button.dataset.projectId = project.project_id;
      const name = document.createElement("strong");
      name.textContent = project.name;
      const revision = document.createElement("span");
      revision.textContent = shared ? `R${project.revision} · ${t.sharedReference}` : `R${project.revision}`;
      button.append(name, revision);
      button.addEventListener("click", async () => {
        const cards = pickerLists.flatMap((group) =>
          Array.from(group.querySelectorAll<HTMLButtonElement>("button")),
        );
        cards.forEach((item) => { item.disabled = true; });
        button.setAttribute("aria-busy", "true");
        try {
          const next = await bootstrap.selectProject(project.project_id, locale);
          // A null state means a newer selection superseded this one; the picker is
          // still on screen, so its cards have to answer again.
          if (next) renderBootstrapState(container, next, bootstrap, locale);
        } finally {
          // An open that is refused, times out, or is superseded must leave the register
          // clickable. Without this the picker stays disabled on the same page forever,
          // which is how one unreadable project became a dead end.
          cards.forEach((item) => { item.disabled = false; });
          button.removeAttribute("aria-busy");
        }
      });
      target.append(button);
    };

    const shared = state.sharedProjects ?? [];
    for (const project of state.projects) appendOption(project, false);
    if (shared.length) {
      const note = document.createElement("p");
      note.className = "cp-project-list-note";
      note.textContent = t.sharedReferenceHeading;
      page.append(list, note);
      const sharedList = document.createElement("div");
      sharedList.className = "cp-project-list";
      sharedList.setAttribute("role", "list");
      sharedList.setAttribute("aria-label", t.sharedReferenceHeading);
      pickerLists.push(sharedList);
      for (const project of shared) appendOption(project, true, sharedList);
      page.append(sharedList);
    } else {
      page.append(list);
    }

    appendCreateProjectForm();
    container.append(page);
    return;
  }

  const error = state.status === "error" ? state.error : null;
  if (!error) {
    container.append(page);
    return;
  }
  const copy = getBootstrapErrorCopy(locale, error);

  const heading = document.createElement("h1");
  heading.textContent = copy.title;
  page.append(heading);

  const message = document.createElement("p");
  message.className = "cp-error-message";
  message.textContent = copy.message;
  page.append(message);

  const reference = document.createElement("p");
  reference.className = "cp-error-reference";
  reference.append(document.createTextNode(`${t.errorReference}: `));
  const code = document.createElement("code");
  code.textContent = copy.reference;
  reference.append(code);
  page.append(reference);

  const actions = document.createElement("div");
  actions.className = "cp-error-actions";

  if (isSessionBootstrapError(error)) {
    const signIn = document.createElement("button");
    signIn.type = "button";
    signIn.textContent = t.errorSignIn;
    signIn.addEventListener("click", () => {
      const rememberedProject = new URLSearchParams(window.location.search).get("project");
      const nextPath = workspaceLoginNextPath(rememberedProject);
      window.location.assign(
        `${resolveWorkspaceLoginPath()}?next=${encodeURIComponent(nextPath)}`,
      );
    });
    actions.append(signIn);
  }

  const retryStart = async (): Promise<void> => {
    renderBootstrapState(container, { status: "loading" }, bootstrap, locale);
    const next = await bootstrap.start(readRequestedProjectId(window.location.search), locale);
    if (next) renderBootstrapState(container, next, bootstrap, locale);
  };

  if (error.available_actions.includes("retry") || error.retryable) {
    const retry = document.createElement("button");
    retry.type = "button";
    retry.textContent = t.retry;
    retry.addEventListener("click", () => { void retryStart(); });
    actions.append(retry);
  }

  if (error.available_actions.includes("refresh")) {
    const refresh = document.createElement("button");
    refresh.type = "button";
    refresh.textContent = t.refresh;
    refresh.addEventListener("click", () => { void retryStart(); });
    actions.append(refresh);
  }

  // Both actions above re-run the same boot. When the failure belongs to one
  // project rather than to the session, File > Select Project has to be reachable
  // from the error page too: choosing a different project is the recovery Help
  // describes, and without it the only way out of a project that will not open is a
  // reload into the same remembered tab.
  const canOfferTheRegister =
    bootstrap.openableProjects().length > 0 || bootstrap.sharedProjects().length > 0;
  if (!isSessionBootstrapError(error) && canOfferTheRegister) {
    const choose = document.createElement("button");
    choose.type = "button";
    choose.dataset.bootstrapAction = "select-project";
    choose.textContent = t.selectProject;
    choose.addEventListener("click", async () => {
      choose.disabled = true;
      renderBootstrapState(container, { status: "loading" }, bootstrap, locale);
      const next = await bootstrap.closeAllProjects();
      renderBootstrapState(container, next, bootstrap, locale);
    });
    actions.append(choose);
  }

  page.append(actions);
  container.append(page);
}

function createBootstrapHeader(
  locale: WorkspaceLocale,
  onLocaleChange: (locale: WorkspaceLocale) => void,
  title: string,
): HTMLElement {
  const header = document.createElement("header");
  header.className = "cp-bootstrap-bar";

  const brand = document.createElement("a");
  brand.className = "cp-bootstrap-brand";
  brand.href = publicHomeHref();
  brand.textContent = "CUBI";
  brand.setAttribute("aria-label", "CUBI Platform");
  brand.title = title;

  header.append(brand, createLanguageSwitch(locale, onLocaleChange));
  return header;
}

function publicHomeHref(): string {
  const path = window.location.pathname.replace(/\/?app(?:\/index\.html)?\/?$/, "/");
  return path || "/";
}

/**
 * Documentation page for one interface language. The public site publishes English
 * at the site root and every other locale under its language prefix, so the
 * workspace links the copy that actually exists instead of a missing path.
 */
function documentationHref(locale: string): string {
  return locale && locale !== "en" ? `/${locale}/documentation/` : "/documentation/";
}

function createProjectId(): string {
  try {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return crypto.randomUUID();
    }
  } catch {
    // Fall through to a time-based id when the crypto API is unavailable.
  }
  return `project-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function getInitialLocale(): WorkspaceLocale {
  const available = getAvailableWorkspaceLocales();
  const remembered = readWorkspaceLocalePreference(available);
  if (remembered) return remembered;
  const language = navigator.language.toLowerCase();
  const detected = language.startsWith("fa")
    ? "fa"
    : language.startsWith("ar")
      ? "ar"
      : language.startsWith("de")
        ? "de"
        : language.startsWith("fr")
          ? "fr"
          : language.startsWith("ja")
            ? "ja"
            : language.startsWith("ko")
              ? "ko"
              : language.startsWith("ru")
                ? "ru"
                : language.startsWith("zh")
                  ? "zh"
                  : "en";
  return available.includes(detected) ? detected : "en";
}

async function boot(): Promise<void> {
  const container = document.getElementById("app");
  if (!container) throw new Error("APP_ROOT_NOT_FOUND");

  if (window.location.pathname === "/admin" || window.location.pathname === "/admin/" || window.location.pathname.startsWith("/admin/")) {
    const { GlobalAdminClient, mountGlobalAdmin } = await import("./global-admin.js");
    await mountGlobalAdmin(
      container,
      getInitialLocale(),
      new GlobalAdminClient(window.location.origin),
    );
    return;
  }

  if (window.location.pathname === "/workbench" || window.location.pathname === "/workbench/" || window.location.pathname.startsWith("/workbench/")) {
    const { mountPersonalWorkbench } = await import("./personal-workbench.js");
    await mountPersonalWorkbench(container);
    return;
  }

  if (window.location.pathname === "/" || window.location.pathname === "/index.html") {
    renderLandingPage(container);
    return;
  }

  // Canonicalize legacy visual-demo URLs to the single authenticated workspace.
  // The old demo module remains in the repository as a migration reference only;
  // it is never mounted as a second application shell.
  if (window.location.pathname === "/app") {
    const parameters = new URLSearchParams(window.location.search);
    if (parameters.get("view") !== "live") {
      parameters.set("view", "live");
      window.history.replaceState({}, "", `/app?${parameters.toString()}`);
    }
  }

  const sessionApi = new FetchSessionApi(window.location.origin);
  const syncRuntime = new WebSyncRuntime();
  const workspaceReadClient = new WorkspaceReadClient(
    new FetchApiTransport(window.location.origin),
  );
  const bootstrap = new ProjectBootstrap({
    sessionApi,
    syncRuntime,
    workspaceReadClient,
    p6PresentationLoader: async (state, context) => {
      const transport = new FetchApiTransport(window.location.origin);
      return hydrateRelationshipLagRegister(await loadP6Presentation(state, transport, context), transport);
    },
    preferredProjectIdForUser: (userId) => readWorkspaceProjectPreference(userId),
    defaultProjectIdForUser: (userId) => readDefaultProject(userId),
    projectTabsForUser: (userId) => readProjectTabs(userId),
    rememberProjectTabsForUser: (userId, state) => rememberProjectTabs(userId, state),
  });

  const initialLocale = getInitialLocale();
  renderBootstrapState(container, { status: "loading" }, bootstrap, initialLocale);

  const startupTimer = window.setTimeout(() => {
    renderWorkspaceStartup(container, initialLocale, "slow");
  }, 20000);
  try {
    const state = await bootstrap.start(
      readRequestedProjectId(window.location.search),
      initialLocale,
    );
    if (state && state.status === "error" && isSessionBootstrapError(state.error)) {
      // An expired or revoked session belongs on the sign-in page, not on a
      // retry screen that can never succeed without credentials.
      const nextPath = workspaceLoginNextPath(
        new URLSearchParams(window.location.search).get("project"),
      );
      window.location.assign(
        `${resolveWorkspaceLoginPath()}?next=${encodeURIComponent(nextPath)}`,
      );
      return;
    }
    if (state) renderBootstrapState(container, state, bootstrap, initialLocale);
  } catch (error) {
    const locale = getInitialLocale();
    const t = getBootstrapLabels(locale);
    applyDocumentLocale(locale);
    container.innerHTML = `<main class="cp-shell-error" dir="${getWorkspaceLocaleDirection(locale)}"><h1>${t.errorTitle}</h1><p>${t.unableToInitialize}</p></main>`;
    console.error(error);
  } finally {
    window.clearTimeout(startupTimer);
  }
}

void boot().catch((error: unknown) => {
  const container = document.getElementById("app");
  const locale = getInitialLocale();
  console.error("CUBI workspace startup failed unexpectedly", error);
  if (container) renderWorkspaceStartup(container, locale, "failed");
});
