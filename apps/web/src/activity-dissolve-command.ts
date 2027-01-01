/**
 * ENG-KEY-K023 — the shell half of Help v26's Edit > Dissolve.
 *
 * `activity-dissolve.ts` holds the contract (path, body, result, Help's refusal and rejoin rules);
 * this module runs it once against the served family: ask for confirmation with what the command
 * will join, send the write with an Idempotency-Key that survives an uncertain outcome, read the
 * receipt back, and refresh the rows the command rewired. `src/construction_pm/http/dissolve_routes.py`
 * is the authority: it takes the tenant, project and revision from the opened session and asks the
 * relationships box and the delete box, so nothing here decides whether the write is allowed.
 *
 * `runActivityDissolve` takes its transport, its confirmation and its notice through a deps object
 * so the whole flow is testable without a DOM (`activity-dissolve-command.test.ts`), exactly as the
 * delete flow keeps its transport in `main.ts`'s `postActivityOperation`.
 */
import {
  activityDissolvePath,
  activityDissolveRequest,
  dissolvePlan,
  dissolveRefusal,
  isDissolveOutcomeUncertain,
  type ActivityDissolveResult,
  type DissolveRefusal,
} from "./activity-dissolve.js";
import { createActivityOperationKey } from "./activity-operation-idempotency.js";
import type { ApiResult, ApiTransport, ClientError } from "./client.js";
import type { WorkspaceRelationshipRow, WorkspaceState } from "./workspace-model.js";

type LocalizedText = { en: string; fa: string };

/**
 * The one dissolve whose outcome may still be in doubt. A retry of the same command replays the
 * original key and the revision armed with it, so the server returns the committed receipt instead
 * of rewiring the pair a second time; any other start abandons the pending key.
 */
export class ActivityDissolveJournal {
  private pending: {
    key: string;
    projectId: string;
    activityId: string;
    retainLag: boolean;
    expectedRevision: number;
  } | null = null;

  constructor(private readonly createKey: () => string = createActivityOperationKey) {}

  peek(): { projectId: string; activityId: string; retainLag: boolean } | null {
    return this.pending;
  }

  begin(input: {
    projectId: string;
    activityId: string;
    retainLag: boolean;
    expectedRevision: number;
  }): { key: string; expectedRevision: number } {
    const current = this.pending;
    if (
      current
      && current.projectId === input.projectId
      && current.activityId === input.activityId
      && current.retainLag === input.retainLag
    ) {
      return { key: current.key, expectedRevision: current.expectedRevision };
    }
    const key = this.createKey();
    this.pending = { key, ...input };
    return { key, expectedRevision: input.expectedRevision };
  }

  /** The outcome is known - success or a definitive refusal - so the key is released. */
  settle(key: string): void {
    if (this.pending && this.pending.key === key) this.pending = null;
  }
}

/**
 * The window's one dissolve journal. It outlives a call on purpose: when a send is lost the pending
 * key has to still be there for the next attempt of the same command, which is exactly what a
 * per-call journal would throw away. `main.ts` runs Edit > Dissolve through it, and a test passes
 * its own journal to watch the key being armed and released.
 */
export const activityDissolveJournal = new ActivityDissolveJournal();

export type DissolveCommandDeps = {
  projectId: string;
  /** The rows the command could act on; Help's Dissolve takes exactly one activity. */
  activityIds: readonly string[];
  relationships: readonly WorkspaceRelationshipRow[];
  /** The loaded row's own optimistic-lock revision, never the project revision. */
  loadExpectedRevision: (activityId: string) => Promise<number | undefined>;
  send: (
    path: string,
    request: ReturnType<typeof activityDissolveRequest>,
    idempotencyKey: string,
  ) => Promise<ApiResult<ActivityDissolveResult>>;
  confirm: (message: string) => boolean;
  notify: (message: string, kind: "ok" | "error") => void;
  /** Picks the language of one bilingual line; the shell's locale helper. */
  translate: (text: LocalizedText) => string;
  /** Help's "Retain lag" preference (pages.txt:29500-29503); off is Help's default. */
  retainLag?: boolean;
  /** Reloads the activity rows and their links so the rejoined pairs are visible. */
  afterDissolve: () => Promise<void>;
};

export type DissolveCommandOutcome =
  | "dissolved"
  | "cancelled"
  | "no-activity"
  | "one-activity"
  | "row-refused"
  | "no-revision"
  | "refused";

/**
 * Run Edit > Dissolve over the served family. Every refusal path leaves the data untouched and
 * says why in the window's own notice, because the row is a schedule edit the operator must be
 * able to explain to whoever asks what changed.
 */
export async function runActivityDissolve(
  deps: DissolveCommandDeps,
  journal: ActivityDissolveJournal = activityDissolveJournal,
): Promise<DissolveCommandOutcome> {
  const ids = deps.activityIds.filter((id) => typeof id === "string" && id.length > 0);
  if (!ids.length) {
    deps.notify(deps.translate(dissolveNeedsRow), "error");
    return "no-activity";
  }
  if (ids.length > 1) {
    deps.notify(deps.translate(dissolveOneActivityOnly(ids.length)), "error");
    return "one-activity";
  }
  const activityId = ids[0];
  const refusal = dissolveRefusal(activityId, deps.relationships);
  if (refusal) {
    deps.notify(deps.translate(dissolveRowRefusal(refusal)), "error");
    return "row-refused";
  }
  const retainLag = deps.retainLag === true;
  const plan = dissolvePlan(activityId, deps.relationships, { retainLag });
  if (!deps.confirm(deps.translate(dissolveConfirmation(activityId, plan)))) return "cancelled";
  const revision = await deps.loadExpectedRevision(activityId);
  if (!Number.isSafeInteger(revision) || (revision as number) < 1) {
    deps.notify(deps.translate(dissolveNoRevision), "error");
    return "no-revision";
  }
  const armed = journal.begin({
    projectId: deps.projectId,
    activityId,
    retainLag,
    expectedRevision: revision as number,
  });
  // The replayed body has to be the armed one: `p6_activity_operations.py:885-897` folds
  // `expected_revisions` into the request hash, so a retry that reloaded a newer revision under the
  // same key would be refused as a reused key instead of returning the committed receipt.
  const request = activityDissolveRequest({
    expectedRevision: armed.expectedRevision,
    idempotencyKey: armed.key,
    retainLag,
  });
  const response = await deps.send(
    activityDissolvePath(deps.projectId, activityId),
    request,
    armed.key,
  );
  if (!response.ok) {
    if (!isDissolveOutcomeUncertain(response.error)) journal.settle(armed.key);
    deps.notify(deps.translate(dissolveErrorNotice(response.error)), "error");
    return "refused";
  }
  journal.settle(armed.key);
  await deps.afterDissolve();
  deps.notify(deps.translate(dissolveReceiptNotice(activityId, response.data)), "ok");
  return "dissolved";
}

const dissolveNeedsRow: LocalizedText = {
  en: "Dissolve needs one activity row: it deletes that activity and joins its predecessor to its successors.",
  fa: "انحلال یک ردیف فعالیت می‌خواهد؛ آن فعالیت را حذف و پیشینش را به پسین‌هایش وصل می‌کند.",
};

const dissolveOneActivityOnly = (count: number): LocalizedText => ({
  en: `Dissolve acts on one activity at a time; ${count} rows are selected.`,
  fa: `انحلال فقط یک فعالیت را می‌پذیرد؛ ${count} ردیف انتخاب شده است.`,
});

const dissolveNoRevision: LocalizedText = {
  en: "The selected activity is no longer in the loaded rows, so nothing was sent.",
  fa: "فعالیت انتخاب‌شده دیگر در ردیف‌های بارگذاری‌شده نیست، پس چیزی ارسال نشد.",
};

/** Help's own refusal (pages.txt:11287-11288), stated for the row under the pointer. */
export function dissolveRowRefusal(refusal: DissolveRefusal): LocalizedText {
  if (refusal === "NO_ACTIVITY") return dissolveNeedsRow;
  return refusal === "NO_PREDECESSOR"
    ? { en: "Dissolve needs an activity with a predecessor; this row has none.", fa: "انحلال فعالیتی با پیش‌نیاز می‌خواهد؛ این ردیف پیش‌نیاز ندارد." }
    : { en: "Dissolve needs an activity with a successor; this row has none.", fa: "انحلال فعالیتی با پس‌نیاز می‌خواهد؛ این ردیف پس‌نیاز ندارد." };
}

/**
 * What the write will do, before it happens: Help's sentence plus the pairs the rejoin produces,
 * read off the loaded links by the same `dissolvePlan` the server's receipt is asserted against in
 * tests/test_dissolve_production_composition.py. The lag clause names the Calculations box that
 * decided the rejoin, so the sentence speaks from the account's preference rather than from the
 * numbers it happens to see - the clause `622956073` added and `6d47dfb68` silently dropped.
 */
export function dissolveConfirmation(
  activityId: string,
  plan: ReturnType<typeof dissolvePlan>,
): LocalizedText {
  // Persian lists are separated with «، » across the client; the english lines keep ", ".
  // A pair is written the way the arrow itself shows it - `A145 → A180 (FS, lag 3d)` - because the
  // Gantt badge and this dialog are the operator's two readings of one rejoin, and the badge
  // shortens the unit (`workspace-network.ts::lagLabel`), so the preview says `3d`, not
  // `3working-day`. A zero-lag pair gets no lag clause at all, which is also what the rail draws.
  const pair = (
    link: { predecessorId: string; successorId: string; type: string; lagValue: string; lagUnit: string },
    comma: string,
    lagWord: string,
  ) => {
    const lag = link.lagValue === "0" || link.lagValue === ""
      ? ""
      : `${comma} ${lagWord} ${link.lagValue}${link.lagUnit === "working-hour" ? "h" : "d"}`;
    return `${link.predecessorId} → ${link.successorId} (${link.type}${lag})`;
  };
  const joinedEn = plan.created.map((link) => pair(link, ",", "lag")).join(", ");
  const joinedFa = plan.created.map((link) => pair(link, "،", "تأخیر")).join("، ");
  return {
    en: `Dissolve ${activityId}? ${plan.predecessorIds.length} predecessor(s) and ${plan.successorIds.length} successor(s) rejoin as ${joinedEn}. ${plan.removed.length} links are removed. ${
      plan.retainLag
        // The rule is named with the box that decides it, so a marked account is never left guessing
        // whether the sum it sees came from its preference or from the data. A retained pair whose
        // halves are both zero shows no lag and still says this - the rule applied, the sum is zero.
        ? "Retain lag is marked on the Calculations tab of your User Preferences, so the lag of the predecessor and successor relationships is added together and carried onto the new relationship."
        : "Lag is dropped, as Help defaults."}`,
    fa: `انحلال ${activityId}؟ ${plan.predecessorIds.length} پیش‌نیاز و ${plan.successorIds.length} پس‌نیاز به‌صورت ${joinedFa} وصل می‌شوند. ${plan.removed.length} پیوند حذف می‌شود. ${
      plan.retainLag
        ? "«حفظ تأخیر» در زبانهٔ محاسباتِ ترجیحات کاربری علامت خورده است، پس تأخیر رابطهٔ پیشین و پسین با هم جمع و به رابطهٔ تازه منتقل می‌شود."
        : "فاصله حذف می‌شود، طبق پیش‌فرض Help."}`,
  };
}

/** The receipt the server returned, in the operator's words: what joined, with what lag. */
export function dissolveReceiptNotice(
  activityId: string,
  result: ActivityDissolveResult,
): LocalizedText {
  const links = (result.created_links ?? []).map((link) => {
    const lag = link.lag_value === "0" ? "" : ` ${link.lag_value}${link.lag_unit}`;
    return `${link.predecessor_id}→${link.successor_id} ${link.relationship_type}${lag}`;
  });
  return {
    en: `Dissolved ${activityId}; ${links.length} link(s) joined: ${links.join(", ")}.`,
    fa: `${activityId} منحل شد؛ ${links.length} پیوند وصل شد: ${links.join("، ")}.`,
  };
}

/**
 * A refusal worded from what the server actually said. The privilege denial names the box that
 * spoke (its label and Help pages, from `denial_detail`), the lag-unit refusal names both units,
 * and everything else falls back to the stable code so a screenshot is still traceable.
 */
export function dissolveErrorNotice(error: ClientError): LocalizedText {
  // Two measured shapes: a gate denial carries the route's own fields at the top of `details`
  // (dissolve_routes.py:365 -> privilege_gates.py:210-220), an engine refusal nests its counters
  // under `detail` (dissolve_routes.py:409). Both are read here rather than one of them guessed at.
  const envelope = (error.details ?? {}) as Record<string, unknown>;
  const detail = (typeof envelope.detail === "object" && envelope.detail !== null
    ? envelope.detail
    : {}) as Record<string, unknown>;
  const value = (key: string): unknown => envelope[key] ?? detail[key];
  const text = (key: string): string | undefined =>
    typeof value(key) === "string" ? (value(key) as string) : undefined;
  const number = (key: string): number | undefined =>
    typeof value(key) === "number" && Number.isFinite(value(key)) ? (value(key) as number) : undefined;
  const named = (fallback: string): string => text("privilege_label") ?? text("privilege") ?? fallback;
  const page = (key: string): string => {
    const value = number(key);
    return value === undefined ? "" : ` (Help p.${value})`;
  };
  switch (error.code) {
    case "PRIVILEGE_DENIED":
      return {
        en: `Your role is not granted "${named("the activity relationship edits")}"${page("help_page")}, so CUBI did not run Dissolve.`,
        fa: `نقش شما «${named("ویرایش روابط فعالیت")}»${page("help_page")} ندارد، پس انحلال اجرا نشد.`,
      };
    case "DISSOLVE_NOT_AUTHORIZED":
      return {
        en: "Dissolve deletes an activity and rewires its links; the project policy does not allow this session to do that.",
        fa: "انحلال یک فعالیت را حذف و پیوندهایش را بازنویسی می‌کند؛ سیاست پروژه این اجازه را به این نشست نمی‌دهد.",
      };
    case "MODULE_ACCESS_DENIED":
      return {
        en: "The Engineering module is not open to this session, so its activity commands cannot run.",
        fa: "ماژول مهندسی برای این نشست باز نیست، پس فرمان‌های فعالیت آن اجرا نمی‌شوند.",
      };
    case "SESSION_REQUIRED":
      return {
        en: "Your session expired; sign in again before dissolving the activity.",
        fa: "نشست شما پایان یافت؛ پیش از انحلال دوباره وارد شوید.",
      };
    case "AUTHORIZATION_DENIED":
    case "CROSS_SCOPE_ACCESS":
      return {
        en: "This project is not open to your session with a write role, so the command was refused.",
        fa: "این پروژه با نقش نوشتن برای نشست شما باز نیست، پس فرمان رد شد.",
      };
    case "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS":
      return {
        en: "Help leaves Dissolve disabled unless the activity has both a predecessor and a successor.",
        fa: "Help انحلال را مگر فعالیت هم پیش‌نیاز داشته باشد و هم پس‌نیاز، غیرفعال می‌گذارد.",
      };
    case "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH": {
      const pred = text("predecessor_lag_unit") ?? "the predecessor's unit";
      const succ = text("successor_lag_unit") ?? "the successor's unit";
      return {
        en: `Retain lag cannot add ${pred} to ${succ}; dissolve without retaining lag, or put the two relationships on one unit.`,
        fa: `نگه‌داشتن فاصله نمی‌تواند ${pred} را با ${succ} جمع کند؛ بدون نگه‌داشتن فاصله منحل کنید یا هر دو رابطه را هم‌واحد کنید.`,
      };
    }
    case "P6_ACTIVITY_DISSOLVE_BLOCKED_DEPENDENCIES":
      return {
        en: "Other rows in the project still depend on this activity, so CUBI left the schedule untouched.",
        fa: "ردیف‌های دیگر پروژه هنوز به این فعالیت وابسته‌اند، پس CUBI برنامه را دست‌نخورده گذاشت.",
      };
    case "P6_ACTIVITY_DISSOLVE_DELETE_REFUSED":
      return {
        en: "The activity delete was refused, so none of its links were rewired.",
        fa: "حذف فعالیت رد شد، پس هیچ‌یک از پیوندهایش بازنویسی نشد.",
      };
    case "P6_REVISION_CONFLICT":
      return {
        en: "The activity changed since the rows were loaded. Refresh the table and dissolve again.",
        fa: "فعالیت پس از بارگذاری ردیف‌ها تغییر کرده است. جدول را تازه‌سازی و دوباره منحل کنید.",
      };
    case "P6_IDEMPOTENCY_KEY_IN_PROGRESS":
      return {
        en: "The first attempt is still being settled; wait for it instead of dissolving twice.",
        fa: "تلاش نخست هنوز در جریان است؛ به‌جای انحلال دوباره صبر کنید.",
      };
    case "P6_ACTIVITY_NOT_FOUND":
      return {
        en: "The activity no longer exists in this project, so nothing was rewired.",
        fa: "این فعالیت دیگر در پروژه نیست، پس پیوندی بازنویسی نشد.",
      };
    default:
      return {
        en: `Dissolve failed (${error.code}).`,
        fa: `انحلال ناموفق بود (${error.code}).`,
      };
  }
}

/**
 * Everything the window's dispatch closure owns and this module cannot reach on its own: the open
 * workspace, the rows the command may act on, the transport, the revision read, the notice line and
 * the table refresh. `main.ts` passes them in one argument so `Edit > Dissolve` is a single clause
 * beside Cut, Copy, Paste and Delete.
 */
export type DissolveShellHost = {
  state: WorkspaceState;
  activityIds: readonly string[];
  transport: ApiTransport;
  loadRevisions: (activityIds: readonly string[]) => Promise<Record<string, number>>;
  notice: (message: string, kind: "ok" | "error") => void;
  message: (en: string, fa: string) => string;
  refresh: (selectedWbsId: string | null) => Promise<void>;
  /**
   * Help's "Retain lag" choice, read off the account's Calculations tab by the host
   * (pages.txt:29500-29503, printed as "Regain lag" at :11329). The command stays
   * preference-blind: the shell decides, because the preference belongs to the signed-in
   * user rather than to the request builder.
   */
  retainLag?: boolean;
};

/**
 * Run Edit > Dissolve against the live window. The two things only the shell can do are decided
 * here: the confirmation is the browser's own dialog (Help asks before a delete, and `main.ts`'s
 * Delete clause uses the same one), and the rows are re-read from the served workspace afterwards.
 * A failed re-read is reported rather than swallowed - the dissolve committed, the table is stale.
 */
export function runShellDissolve(host: DissolveShellHost): Promise<DissolveCommandOutcome> {
  const { state } = host;
  const translate = (text: LocalizedText): string => host.message(text.en, text.fa);
  return runActivityDissolve({
    projectId: state.context.project_id,
    activityIds: host.activityIds,
    relationships: state.relationships,
    // The revision read reports a row that left the project by throwing; the flow says so instead.
    loadExpectedRevision: async (activityId) => {
      try {
        return (await host.loadRevisions([activityId]))[activityId];
      } catch {
        return undefined;
      }
    },
    send: (path, request, key) => host.transport.post<unknown, ActivityDissolveResult>(path, request, state.context, key),
    confirm: (message) => typeof window === "undefined" || typeof window.confirm !== "function" || window.confirm(message),
    notify: host.notice,
    translate,
    // The host's answer, forwarded untouched: marked, the engine sums the two lags onto the
    // rejoined arrow; unmarked, the arrow is created at zero, which is Help's own default
    // (:11328-11331). A host that never reads the preference gets the default, not a guess.
    retainLag: host.retainLag === true,
    afterDissolve: async () => {
      try {
        await host.refresh(state.selectedWbsId);
      } catch {
        host.notice(translate(dissolveRefreshFailed), "error");
      }
    },
  });
}

const dissolveRefreshFailed: LocalizedText = {
  en: "The activity was dissolved, but the table could not be re-read; refresh the workspace to see the rejoined links.",
  fa: "فعالیت منحل شد اما جدول دوباره خوانده نشد؛ برای دیدن پیوندهای وصل‌شده فضای کاری را تازه‌سازی کنید.",
};
