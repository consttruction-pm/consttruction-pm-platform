// CB-39 layer 1 - Tools > Monitor Thresholds.
//
// Help v26, engineering-v26 printed p.103 of 187 (corpus pages.txt:33364-33375), names the surface and its five
// controls verbatim: "Use the Monitor Thresholds dialog box to monitor all of the open project's thresholds at once",
// then "Use original threshold monitor windows", "Use new threshold monitor window", "From Date", "To Date" and
// "Monitor: Monitors all thresholds according to the options you specify." The procedure is "To monitor all
// thresholds at once", pages.txt:16862-16880, on printed pp.46-47 of 61 (the page footers themselves sit at
// pages.txt:16872 and pages.txt:16927). Every coordinate here was resolved against the corpus file at HEAD
// by this unit's citation resolver; an earlier draft cited 17169-17198, which is unrelated risk text.
//
// What this module does and does not claim. The bulk fan-out is real: every active threshold of the open project is
// monitored through the existing POST /api/projects/{pid}/thresholds/{tid}/monitor contract, one immutable run each,
// fail-isolated so one refused threshold cannot hide the others. The chosen *window* is not: the shipped monitor
// endpoint takes no date arguments (src/construction_pm/http/project_lifecycle_routes.py:6183 ->
// threshold_application.py:230 - tenant, project, revision, threshold id, context, actor, occurred_at), so no
// client-side date can reach it. `windowCarriedToServer` records that fact in the result instead of in a comment,
// which is what keeps the register row at PARTIAL with a machine-visible reason rather than at an unproven MATCH.
// Layers 2 and 3 of cb39-plan.md (an optional from_date/to_date on the contract, and period-scoped metrics) are
// backend work outside line 5's declared scope and are not faked here.
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  monitorThreshold,
  type ThresholdRecord,
  type ThresholdRunRecord,
} from "./workspace-thresholds.js";

/** Help's two-way choice. There is no third state, so an unrecognised value is an error, not a default. */
export const MONITOR_WINDOW_CHOICES = ["original", "new"] as const;
export type MonitorWindowChoice = (typeof MONITOR_WINDOW_CHOICES)[number];

export type MonitorThresholdsDraft = {
  windowChoice: MonitorWindowChoice;
  fromDate: string;
  toDate: string;
};

/** A form-shaped reader: the same structural type `readLevelResourcesForm` accepts, so a FormData or a plain object works. */
export type MonitorFormReader = {
  get(name: string): FormDataEntryValue | null;
  getAll?(name: string): FormDataEntryValue[];
};

/** Field names are exported because the dialog markup, the draft-restore path and the witness all have to agree on them. */
export const MONITOR_THRESHOLD_FORM_FIELDS = {
  windowChoice: "monitorThresholdWindow",
  fromDate: "monitorThresholdFromDate",
  toDate: "monitorThresholdToDate",
} as const;

export function defaultMonitorThresholdsDraft(): MonitorThresholdsDraft {
  // Help's procedure lists the original-windows choice first, and a dialog that opened with a half-typed window
  // would monitor a range nobody asked for.
  return { windowChoice: "original", fromDate: "", toDate: "" };
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Mirrors the client error DTO the thresholds module uses, so a refusal renders through the same notice path. */
function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: "error.request.invalid",
      available_actions: [],
    },
  };
}

/**
 * Read the dialog's controls over the previous draft. A missing radio group keeps the previous choice rather than
 * silently switching to the other one: the shell folds the form into the draft on every repaint, and a fold that
 * flips the user's selection is the CB-37 class of defect this unit inherits.
 */
export function readMonitorThresholdsForm(
  data: MonitorFormReader,
  previous: MonitorThresholdsDraft = defaultMonitorThresholdsDraft(),
): MonitorThresholdsDraft {
  const raw = data.get(MONITOR_THRESHOLD_FORM_FIELDS.windowChoice);
  const windowChoice: MonitorWindowChoice =
    typeof raw === "string" && (MONITOR_WINDOW_CHOICES as readonly string[]).includes(raw)
      ? (raw as MonitorWindowChoice)
      : previous.windowChoice;
  const text = (name: string): string => {
    const value = data.get(name);
    return typeof value === "string" ? value.trim() : "";
  };
  return {
    windowChoice,
    // The original-windows choice disables both inputs; a stale value left in the DOM must not survive the fold.
    fromDate: windowChoice === "new" ? text(MONITOR_THRESHOLD_FORM_FIELDS.fromDate) : "",
    toDate: windowChoice === "new" ? text(MONITOR_THRESHOLD_FORM_FIELDS.toDate) : "",
  };
}

/**
 * The stated reasons Monitor refuses to run a new window. Codes are stable strings because the register row and the
 * witness both quote them, and because a message would localise away the evidence.
 */
export function monitorWindowIssues(draft: MonitorThresholdsDraft): string[] {
  const issues: string[] = [];
  if (!(MONITOR_WINDOW_CHOICES as readonly string[]).includes(draft.windowChoice)) {
    issues.push("MT_WINDOW_CHOICE");
  }
  if (draft.windowChoice !== "new") return issues;
  if (!draft.fromDate) issues.push("MT_FROM_REQUIRED");
  else if (!ISO_DATE.test(draft.fromDate)) issues.push("MT_FROM_SHAPE");
  if (!draft.toDate) issues.push("MT_TO_REQUIRED");
  else if (!ISO_DATE.test(draft.toDate)) issues.push("MT_TO_SHAPE");
  // Lexicographic compare is correct only because both are shape-checked ISO dates above.
  const shapesOk = issues.length === 0;
  if (shapesOk && draft.toDate < draft.fromDate) issues.push("MT_WINDOW_ORDER");
  return issues;
}

/**
 * Help's procedure "To monitor all thresholds at once" is pages.txt:16862-16866 (step 1 "Choose Tools,
 * Monitor Thresholds", step 2 names both window choices), continuing on the next printed page with
 * "3. Click Monitor." at pages.txt:16880; the page footers put the first part on printed p.46 of 61 and
 * the rest on printed p.47 of 61. Help's Note at pages.txt:16889-16890 says: "If you monitor a threshold
 * whose status is Disabled, no issues are generated." The shipped engine takes that literally one step
 * further and refuses the write outright: threshold_application.py:246-247 raises THRESHOLD_INACTIVE for
 * any threshold whose stored status is not active, so a POST for a disabled row arrives as a per-row API
 * error rather than as a silent zero-issue run. This split therefore keeps disabled rows out of the write
 * set entirely and counts them in `refusedInactive` - DOCUMENTED DIVERGENCE from Help's "all thresholds",
 * adopted because the outcome list can then distinguish "the register said no" from "the monitor found
 * nothing", which is the one thing a batch readout has to get right. Nothing is hidden: every row is named
 * and counted, and the unit tests assert the counts.
 */
export function splitMonitorTargets(records: readonly ThresholdRecord[]): {
  active: ThresholdRecord[];
  inactive: ThresholdRecord[];
} {
  const active: ThresholdRecord[] = [];
  const inactive: ThresholdRecord[] = [];
  for (const record of records) {
    if (record.status === "active") active.push(record);
    else inactive.push(record);
  }
  return { active, inactive };
}

export type MonitorThresholdOutcome = {
  thresholdId: string;
  name: string;
  ok: boolean;
  /** Server error code, or the local code when the transport never answered. */
  code: string | null;
  run: ThresholdRunRecord | null;
};

export type MonitorThresholdsResult = {
  outcomes: MonitorThresholdOutcome[];
  monitored: number;
  failed: number;
  /** Thresholds the register carries but the monitor cannot run, counted rather than dropped. */
  refusedInactive: number;
  /** The window the user chose, echoed for the readout. */
  window: { from: string; to: string } | null;
  /**
   * False while the monitor contract takes no dates. The witness asserts this field, so a future backend that
   * accepts a window has to change the code as well as the verdict.
   */
  windowCarriedToServer: boolean;
  levels: { normal: number; warning: number; issue: number; unknown: number };
};

/**
 * The host-owned dialog state, in the shape `workspace-dialogs.ts` renders and `main.ts` stores.
 * `records` is the register read, never a remembered copy: an unloaded dialog says it is loading
 * instead of listing thresholds it has not fetched, the way the Level Resources window does.
 */
export type MonitorThresholdsDialogState = {
  // `loadThresholds` answers `ApiResult<readonly ThresholdRecord[]>` (workspace-thresholds.ts:299, the shape
  // THR-002 landed), and the dialog only counts and renders this list, so the state stores the read's own
  // readonly array instead of copying it into a mutable one to satisfy a type that never needed mutability.
  records: readonly ThresholdRecord[] | null;
  draft: MonitorThresholdsDraft;
  busy: boolean;
  error: string | null;
  result: MonitorThresholdsResult | null;
  progress: { done: number; total: number } | null;
};

export type MonitorThresholdsAction = "monitor" | "reload";

export type MonitorThresholdsActionPayload = {
  draft?: MonitorThresholdsDraft;
};

export function defaultMonitorThresholdsState(): MonitorThresholdsDialogState {
  return {
    records: null,
    draft: defaultMonitorThresholdsDraft(),
    busy: false,
    error: null,
    result: null,
    progress: null,
  };
}

/**
 * What a register read answered. It is a discriminated union rather than `{ records, error }` pairs
 * because clearing a failed read is this rule's job: a caller that hands back the listing it already
 * held must not be able to keep it on screen by forgetting to null it. The first draft of the rule
 * took `records` either way, the mutation control stayed green on a planted stale-listing defect, and
 * that is the shape this replaces.
 */
export type MonitorThresholdsRead =
  | { ok: true; records: readonly ThresholdRecord[]; draft?: MonitorThresholdsDraft; result?: MonitorThresholdsResult | null }
  | { ok: false; error: string; draft?: MonitorThresholdsDraft; result?: MonitorThresholdsResult | null };

/**
 * The read-result rule for this window, in the shape CB-37 established for every dialog family: the
 * in-flight patch keeps what the dialog already shows, and a landed read replaces the outcome that
 * read describes. Two consequences are deliberate. A failed register read clears `records`, because a
 * count of thresholds the store may no longer hold is a false statement about the project - and
 * Monitor is disabled until a read lands. A completed batch's `result` survives a later failed read,
 * because it reports runs that happened, not what the register contains now.
 */
export function monitorThresholdsReadResult(
  current: MonitorThresholdsDialogState,
  read: MonitorThresholdsRead,
): MonitorThresholdsDialogState {
  return {
    ...current,
    draft: read.draft ?? current.draft,
    records: read.ok ? read.records : null,
    error: read.ok ? null : read.error,
    result: read.result === undefined ? current.result : read.result,
    busy: false,
    progress: null,
  };
}

/**
 * Monitor every active threshold of the open project, one POST each, in register order. Sequential rather than
 * Promise.all: each write appends an immutable run and may raise an issue, so a burst would interleave server-side
 * sequence numbers for no user-visible gain. A failure never aborts the batch - it is recorded on that threshold and
 * the loop continues, which is what lets the readout name exactly what did not run.
 */
export async function monitorAllThresholds(
  transport: ApiTransport,
  context: ProjectContext,
  records: readonly ThresholdRecord[],
  draft: MonitorThresholdsDraft,
  onProgress?: (done: number, total: number) => void,
): Promise<ApiResult<MonitorThresholdsResult>> {
  const issues = monitorWindowIssues(draft);
  if (issues.length > 0) return localError(issues[0] ?? "MT_WINDOW_CHOICE");
  const { active, inactive } = splitMonitorTargets(records);
  const outcomes: MonitorThresholdOutcome[] = [];
  const levels = { normal: 0, warning: 0, issue: 0, unknown: 0 };
  for (let index = 0; index < active.length; index += 1) {
    const record = active[index]!;
    const result = await monitorThreshold(transport, context, record.thresholdId);
    if (!result.ok) {
      outcomes.push({ thresholdId: record.thresholdId, name: record.name, ok: false, code: result.error.code, run: null });
      levels.unknown += 1;
    } else {
      outcomes.push({ thresholdId: record.thresholdId, name: record.name, ok: true, code: null, run: result.data.run });
      if (result.data.run.level === "normal") levels.normal += 1;
      else if (result.data.run.level === "warning") levels.warning += 1;
      else if (result.data.run.level === "issue") levels.issue += 1;
      else levels.unknown += 1;
    }
    onProgress?.(index + 1, active.length);
  }
  return {
    ok: true,
    data: {
      outcomes,
      monitored: outcomes.filter((o) => o.ok).length,
      failed: outcomes.filter((o) => !o.ok).length,
      refusedInactive: inactive.length,
      window: draft.windowChoice === "new" ? { from: draft.fromDate, to: draft.toDate } : null,
      windowCarriedToServer: false,
      levels,
    },
  };
}
