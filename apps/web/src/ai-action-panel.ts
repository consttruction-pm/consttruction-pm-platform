import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import { AIActionClient, type AIActionProposal, type CreateActivityProposal } from "./ai-action-client.js";
import { translateWorkspaceText } from "./workspace-localization.js";
import { translateUiString } from "./workspace-ui-translations.js";
import { cubiAssistantAvatarUrl } from "./cubi-brand-assets.js";

export type PanelLabels = {
  title: string; description: string; createTitle: string; activityId: string;
  activityName: string; duration: string; durationUnit: string; workingDay: string;
  workingHour: string; prepare: string; refresh: string; proposals: string;
  preparing: string; loading: string; proposalReady: string; rejected: string;
  approved: string; executing: string; executed: string; readExecuted: string; readUnconfirmed: string; noProposals: string;
  proposalCreated: string; proposalFailed: string; listFailed: string;
  executionFailed: string; stale: string; noRetry: string; approve: string;
  reject: string; execute: string; required: string; invalidResponse: string;
  action: string; projectRevision: string; result: string; operationFailed: string; serverUnavailable: string;
  wbs: string; wbsPlaceholder: string; wbsLoading: string; wbsUnavailable: string; refreshFailed: string;
};

const labels: Record<"en" | "fa", PanelLabels> = {
  en: {
    title: "AI Assistant · Actions",
    description: "Prepare an activity proposal, review it, then approve and execute it explicitly. No project change is made before approval.",
    createTitle: "Create activity proposal",
    activityId: "Activity ID", activityName: "Activity name", duration: "Duration",
    durationUnit: "Duration unit", workingDay: "Working day", workingHour: "Working hour",
    prepare: "Prepare proposal", refresh: "Refresh proposals",
    proposals: "Project proposals", preparing: "Preparing proposal…", loading: "Loading proposals…",
    proposalReady: "Proposal is ready for review.", rejected: "Proposal rejected.",
    approved: "Proposal approved.", executing: "Executing approved action…",
    executed: "Activity created successfully.",
    // A recorded read reaches the same "executed" status as a created activity, and the panel
    // lists both, so the shared status word would report a measurement as a project change.
    readExecuted: "Recorded as a read-only measurement. Nothing in the project changed.",
    // An executed read that returned nothing cannot be cited as a measurement, even though
    // the record itself carries the "executed" status.
    readUnconfirmed: "The read finished without returning a citable result, so nothing is reported as measured.",
    noProposals: "There are no action proposals for this project.",
    proposalCreated: "Proposal created. Review the details before approving.",
    proposalFailed: "Could not create the proposal.", listFailed: "Could not load proposals.",
    executionFailed: "The action did not complete.", stale: "Project revision changed. This proposal is stale and cannot be approved or executed.",
    noRetry: "The outcome is uncertain or execution was interrupted. Do not retry this action; it needs reconciliation.",
    approve: "Approve", reject: "Reject", execute: "Execute approved action",
    required: "This field is required.", invalidResponse: "The server returned an invalid action response.",
    action: "Action", projectRevision: "Project revision", result: "Result", operationFailed: "Request failed", serverUnavailable: "This server has not enabled AI action execution.",
    wbs: "WBS node", wbsPlaceholder: "Select a WBS node",
    wbsLoading: "Loading the persisted WBS tree…", wbsUnavailable: "No WBS node is available; create the WBS structure first.",
    refreshFailed: "The action was applied, but the workspace refresh failed.",
  },
  fa: {
    title: "دستیار هوشمند · اقدامات",
    description: "پیشنهاد ایجاد فعالیت را آماده و بررسی کنید؛ سپس آن را صریحاً تأیید و اجرا کنید. پیش از تأیید، تغییری در پروژه انجام نمی‌شود.",
    createTitle: "پیشنهاد ایجاد فعالیت",
    activityId: "شناسه فعالیت", activityName: "نام فعالیت", duration: "مدت",
    durationUnit: "واحد مدت", workingDay: "روز کاری", workingHour: "ساعت کاری",
    prepare: "تهیه پیشنهاد", refresh: "به‌روزرسانی پیشنهادها",
    proposals: "پیشنهادهای پروژه", preparing: "در حال تهیه پیشنهاد…", loading: "در حال دریافت پیشنهادها…",
    proposalReady: "پیشنهاد برای بررسی آماده است.", rejected: "پیشنهاد رد شد.",
    approved: "پیشنهاد تأیید شد.", executing: "در حال اجرای اقدام تأییدشده…",
    executed: "فعالیت با موفقیت ایجاد شد.",
    readExecuted: "به‌عنوان اندازه‌گیری فقط‌خواندنی ثبت شد؛ هیچ بخشی از پروژه تغییر نکرد.",
    readUnconfirmed: "خواندن پایان یافت اما نتیجه‌ای قابل استناد برنگرداند؛ بنابراین چیزی به‌عنوان اندازه‌گیری گزارش نمی‌شود.",
    noProposals: "برای این پروژه پیشنهادی وجود ندارد.",
    proposalCreated: "پیشنهاد ایجاد شد؛ پیش از تأیید، جزئیات را بررسی کنید.",
    proposalFailed: "ایجاد پیشنهاد ناموفق بود.", listFailed: "دریافت پیشنهادها ناموفق بود.",
    executionFailed: "اقدام کامل نشد.", stale: "نسخه پروژه تغییر کرده است؛ این پیشنهاد منقضی شده و قابل تأیید یا اجرا نیست.",
    noRetry: "نتیجه نامطمئن است یا اجرا قطع شده؛ این اقدام را دوباره اجرا نکنید و ابتدا باید نتیجه تطبیق داده شود.",
    approve: "تأیید", reject: "رد", execute: "اجرای اقدام تأییدشده",
    required: "این فیلد الزامی است.", invalidResponse: "پاسخ سرور برای اقدام معتبر نیست.",
    action: "اقدام", projectRevision: "نسخه پروژه", result: "نتیجه", operationFailed: "درخواست ناموفق بود", serverUnavailable: "اجرای اقدامات دستیار در این سرور پیکربندی نشده است.",
    wbs: "گره ساختار شکست کار", wbsPlaceholder: "یک گره WBS انتخاب کنید",
    wbsLoading: "در حال دریافت ساختار شکست کار ذخیره‌شده…", wbsUnavailable: "گره WBS در دسترس نیست؛ ابتدا ساختار شکست کار را ایجاد کنید.",
    refreshFailed: "اقدام اعمال شد، اما به‌روزرسانی فضای کار ناموفق بود.",
  },
};

export function localeLabels(locale: string): PanelLabels {
  const baseline = labels[locale.toLowerCase().startsWith("fa") ? "fa" : "en"];
  return Object.fromEntries(
    Object.entries(baseline).map(([key, fallback]) => {
      const packValue = translateWorkspaceText(locale, `aiAction.${key}`, fallback);
      return [key, translateUiString(locale, packValue) ?? packValue];
    }),
  ) as PanelLabels;
}

export type WbsOption = Readonly<{ id: string; label: string }>;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function invalidWbsResponse<T>(): ApiResult<T> {
  const error: ClientError = {
    code: "INVALID_WBS_OPTIONS_RESPONSE",
    retryable: false,
    message_key: "error.wbs.invalid_response",
    available_actions: ["refresh"],
  };
  return { ok: false, error };
}

/**
 * Reads the project's persisted WBS tree so an activity proposal can only name a
 * real node. The server still re-checks the same scope before the proposal and
 * before execution; the browser never invents or caches hierarchy data.
 */
export async function loadProjectWbs(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<readonly WbsOption[]>> {
  const result = await transport.get<unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/p6/wbs`,
    context,
  );
  if (!result.ok) return result;
  const data = result.data;
  if (!isRecord(data) || !Array.isArray(data.wbs_nodes)) return invalidWbsResponse<readonly WbsOption[]>();
  const options: WbsOption[] = [];
  for (const node of data.wbs_nodes) {
    if (!isRecord(node)) return invalidWbsResponse<readonly WbsOption[]>();
    const wbs = isRecord(node.wbs) ? node.wbs : node;
    const id = typeof wbs.wbs_id === "string" ? wbs.wbs_id.trim() : "";
    if (!id) return invalidWbsResponse<readonly WbsOption[]>();
    const code = typeof wbs.code === "string" ? wbs.code.trim() : "";
    const name = typeof wbs.name === "string" ? wbs.name.trim() : "";
    const label = [code, name].filter(Boolean).join(" · ") || id;
    options.push(Object.freeze({ id, label: `${label} (${id})` }));
  }
  return { ok: true, data: Object.freeze(options) };
}

function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className?: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const result = document.createElement(tag);
  if (className) result.className = className;
  if (text !== undefined) result.textContent = text;
  return result;
}

function addField(
  form: HTMLFormElement,
  labelText: string,
  name: string,
  type: "text" | "number",
  requiredText: string,
): HTMLInputElement {
  const label = element("label", "cp-ai-action-field", labelText);
  const input = element("input");
  input.name = name;
  input.type = type;
  input.required = true;
  input.autocomplete = "off";
  if (type === "number") {
    input.min = "0";
    input.step = "any";
  }
  input.setAttribute("aria-label", labelText);
  input.setAttribute("data-required-message", requiredText);
  label.append(input);
  form.append(label);
  return input;
}

function button(text: string, className: string, disabled = false): HTMLButtonElement {
  const item = element("button", className, text);
  item.type = "button";
  item.disabled = disabled;
  return item;
}

function statusText(status: string, t: PanelLabels): string {
  const known: Record<string, string> = {
    proposed: t.proposalReady,
    approved: t.approved,
    rejected: t.rejected,
    executing: t.executing,
    executed: t.executed,
    stale: t.stale,
    uncertain: t.noRetry,
    denied: t.operationFailed,
    blocked: t.operationFailed,
  };
  return known[status] ?? status;
}

export function proposalLabel(proposal: AIActionProposal, t: PanelLabels): string {
  // A read has no activity name; its tool is the only thing the user asked for, while a
  // record with neither a name nor a tool still has to be identifiable by its id.
  const name = typeof proposal.payload.name === "string"
    ? proposal.payload.name
    : proposal.action === "read"
      ? proposal.tool_name
      : proposal.proposal_id;
  const id = typeof proposal.payload.activity_id === "string" ? proposal.payload.activity_id : "";
  return id ? `${name} (${id})` : name;
}

/** The state line for one stored record; a read is not a project change that "succeeded". */
export function recordStateText(proposal: AIActionProposal, t: PanelLabels): string {
  if (proposal.action === "read" && proposal.status === "executed") {
    // The server marks a read as executed as soon as it runs, so only the returned
    // payload can say whether there is anything the user may cite.
    return proposal.result === null ? t.readUnconfirmed : t.readExecuted;
  }
  return statusText(proposal.status, t);
}

/** Mounts the authenticated project's explicitly approval-gated AI action surface. */
export function mountAIActionPanel(
  appShell: HTMLElement,
  transport: ApiTransport,
  context: ProjectContext,
  locale: string,
  hooks: { onExecuted?: () => void | Promise<void> } = {},
): () => Promise<void> {
  const previous = appShell.querySelector<HTMLDetailsElement>("#cp-ai-action-panel");
  const wasOpen = previous?.open ?? false;
  previous?.remove();

  const t = localeLabels(locale);
  const client = new AIActionClient(transport);
  const details = element("details", "cp-ai-action-panel");
  details.id = "cp-ai-action-panel";
  details.open = wasOpen;
  details.dir = locale.toLowerCase().startsWith("fa") ? "rtl" : "ltr";

  const summary = element("summary", "cp-ai-action-summary");
  const avatar = element("img", "cp-ai-action-avatar");
  avatar.src = cubiAssistantAvatarUrl();
  avatar.alt = "";
  avatar.width = 44;
  avatar.height = 44;
  avatar.decoding = "async";
  avatar.setAttribute("aria-hidden", "true");
  const summaryTitle = element("span", "cp-ai-action-summary-title", t.title);
  summary.append(avatar, summaryTitle);
  details.append(summary);
  const content = element("div", "cp-ai-action-content");
  content.append(element("p", "cp-ai-action-description", t.description));

  const form = element("form", "cp-ai-action-form");
  const formHeading = element("h3", "", t.createTitle);
  form.append(formHeading);
  const wbsLabel = element("label", "cp-ai-action-field", t.wbs);
  const wbs = element("select");
  wbs.name = "wbs_id";
  wbs.required = true;
  wbs.disabled = true;
  wbs.setAttribute("aria-label", t.wbs);
  const wbsInitial = element("option", "", t.wbsLoading);
  wbsInitial.value = "";
  wbs.append(wbsInitial);
  wbsLabel.append(wbs);
  form.append(wbsLabel);
  const activityId = addField(form, t.activityId, "activity_id", "text", t.required);
  const activityName = addField(form, t.activityName, "name", "text", t.required);
  const duration = addField(form, t.duration, "duration_value", "number", t.required);
  const unitLabel = element("label", "cp-ai-action-field", t.durationUnit);
  const unit = element("select");
  unit.name = "duration_unit";
  for (const [value, text] of [
    ["working-day", t.workingDay],
    ["working-hour", t.workingHour],
  ] as const) {
    const option = element("option", "", text);
    option.value = value;
    unit.append(option);
  }
  unitLabel.append(unit);
  form.append(unitLabel);
  const submit = element("button", "cp-ai-action-primary", t.prepare);
  submit.type = "submit";
  form.append(submit);

  const message = element("p", "cp-ai-action-message");
  message.setAttribute("role", "status");
  message.setAttribute("aria-live", "polite");

  const listSection = element("section", "cp-ai-action-proposals");
  const listHeader = element("div", "cp-ai-action-list-header");
  listHeader.append(element("h3", "", t.proposals));
  const refresh = button(t.refresh, "cp-ai-action-secondary");
  listHeader.append(refresh);
  const list = element("ul", "cp-ai-action-list");
  listSection.append(listHeader, list);

  content.append(form, message, listSection);
  details.append(content);
  appShell.append(details);

  const setMessage = (text: string, kind = ""): void => {
    message.textContent = text;
    message.dataset.kind = kind;
  };

  const operationError = (code: string): string => {
    if (code === "AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN" ||
        code === "AI_ACTION_EXECUTION_STATE_NOT_PERSISTED" ||
        code === "AI_ACTION_EXECUTION_RESULT_NOT_PERSISTED") return t.noRetry;
    if (code === "INVALID_AI_ACTION_RESPONSE") return t.invalidResponse;
    if (code === "ROUTE_NOT_FOUND") return t.serverUnavailable;
    return `${t.operationFailed}: ${code}`;
  };

  const loadWbs = async (): Promise<void> => {
    const current = wbs.value;
    const result = await loadProjectWbs(transport, context);
    wbs.replaceChildren();
    if (!result.ok) {
      const unavailable = element("option", "", t.wbsUnavailable);
      unavailable.value = "";
      wbs.append(unavailable);
      wbs.disabled = true;
      setMessage(operationError(result.error.code), "error");
      return;
    }
    if (result.data.length === 0) {
      const empty = element("option", "", t.wbsUnavailable);
      empty.value = "";
      wbs.append(empty);
      wbs.disabled = true;
      return;
    }
    const placeholder = element("option", "", t.wbsPlaceholder);
    placeholder.value = "";
    wbs.append(placeholder);
    for (const option of result.data) {
      const item = element("option", "", option.label);
      item.value = option.id;
      wbs.append(item);
    }
    wbs.disabled = false;
    if (current && result.data.some((option) => option.id === current)) wbs.value = current;
  };

  const refreshProposals = async (): Promise<void> => {
    await loadWbs();
    refresh.disabled = true;
    const result = await client.listProposals(context);
    refresh.disabled = false;
    list.replaceChildren();
    if (!result.ok) {
      setMessage(operationError(result.error.code), "error");
      return;
    }
    if (result.data.proposals.length === 0) {
      list.append(element("li", "cp-ai-action-empty", t.noProposals));
      return;
    }
    for (const proposal of result.data.proposals) {
      const item = element("li", "cp-ai-action-proposal");
      const heading = element("h4", "", proposalLabel(proposal, t));
      const state = element("p", "cp-ai-action-state", recordStateText(proposal, t));
      const idLine = element("p", "cp-ai-action-metadata", `ID: ${proposal.proposal_id}`);
      const revisionLine = element("p", "cp-ai-action-metadata", `${t.projectRevision}: ${proposal.project_revision_id}`);
      item.append(heading, state, idLine, revisionLine);
      if (proposal.is_stale || proposal.project_revision_id !== String(context.revision)) {
        item.append(element("p", "cp-ai-action-warning", t.stale));
      } else if (proposal.status === "uncertain" || proposal.status === "executing" ||
                 proposal.status === "blocked") {
        item.append(element("p", "cp-ai-action-warning", t.noRetry));
      } else if (proposal.status === "proposed" && proposal.requires_human_approval) {
        const controls = element("div", "cp-ai-action-controls");
        const approve = button(t.approve, "cp-ai-action-primary");
        const reject = button(t.reject, "cp-ai-action-secondary");
        approve.addEventListener("click", async () => {
          approve.disabled = true;
          reject.disabled = true;
          const decision = await client.decide(context, proposal.proposal_id, true);
          if (!decision.ok) setMessage(operationError(decision.error.code), "error");
          else setMessage(t.approved, "success");
          await refreshProposals();
        });
        reject.addEventListener("click", async () => {
          approve.disabled = true;
          reject.disabled = true;
          const decision = await client.decide(context, proposal.proposal_id, false);
          if (!decision.ok) setMessage(operationError(decision.error.code), "error");
          else setMessage(t.rejected, "success");
          await refreshProposals();
        });
        controls.append(approve, reject);
        item.append(controls);
      } else if (proposal.status === "approved") {
        const execute = button(t.execute, "cp-ai-action-primary");
        execute.addEventListener("click", async () => {
          execute.disabled = true;
          setMessage(t.executing);
          const result = await client.execute(context, proposal.proposal_id);
          if (!result.ok) {
            setMessage(operationError(result.error.code), "error");
          } else if (result.data.status === "executed") {
            setMessage(t.executed, "success");
            try {
              await hooks.onExecuted?.();
            } catch (error) {
              console.error("Workspace refresh after AI action failed", error);
              setMessage(t.refreshFailed, "warning");
            }
          } else {
            setMessage(statusText(result.data.status, t), "warning");
          }
          await refreshProposals();
        });
        item.append(execute);
      } else if (proposal.status === "executed" && proposal.result) {
        const serialized = JSON.stringify(proposal.result);
        item.append(element("p", "cp-ai-action-result", `${t.result}: ${serialized}`));
      }
      list.append(item);
    }
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const rawDuration = duration.value.trim();
    const wbsId = wbs.value;
    if (!wbsId || !activityId.value.trim() || !activityName.value.trim() || !rawDuration ||
        !Number.isFinite(Number(rawDuration)) || Number(rawDuration) < 0) {
      setMessage(t.required, "error");
      return;
    }
    submit.disabled = true;
    setMessage(t.preparing);
    const result = await client.proposeActivity(context, {
      activity_id: activityId.value.trim(),
      name: activityName.value.trim(),
      duration_value: rawDuration,
      duration_unit: unit.value as CreateActivityProposal["duration_unit"],
      wbs_id: wbsId,
    });
    submit.disabled = false;
    if (!result.ok) {
      // A network error can happen after the server persisted the proposal; refresh
      // first and let the user inspect state before submitting another proposal.
      setMessage(`${t.proposalFailed}: ${result.error.code}`, "error");
      await refreshProposals();
      return;
    }
    form.reset();
    wbs.value = "";
    setMessage(t.proposalCreated, "success");
    await refreshProposals();
  });

  refresh.addEventListener("click", () => { void refreshProposals(); });
  details.addEventListener("toggle", () => {
    });
  if (details.open) void refreshProposals();
  return refreshProposals;
}

