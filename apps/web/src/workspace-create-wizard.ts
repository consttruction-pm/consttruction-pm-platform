/**
 * ADM-004o row 114 — `Set wizard options` (Help user-guide pages.txt:2254-2260, engineering
 * pages.txt:29206-29208).
 *
 * Help's own words about what the box does are these: "If the Use New Resource Wizard checkbox is
 * marked in the User Preferences dialog box, the New Resource Wizard displays each time you add a
 * resource to guide you through the process" (user-guide:2961-2963), and the same sentence for
 * activities (engineering:10940-10942). Nowhere does the corpus enumerate the wizard's pages, so the
 * step grouping below is CUBI's own reading of the two forms - and the field names in it are the real
 * control names of those forms, proved against the markup the forms render: the activity half in
 * `workspace-create-wizard.test.ts`, the resource half in `workspace-resources.test.ts`. A name that
 * drifts, or a control the guide never pages, fails a test rather than silently hiding a field.
 *
 * One engine serves both forms. It owns only the guided presentation: the panels a step shows, the
 * progress line, and the Prev/Next/Finish/Cancel states. Creating the row stays where it always was -
 * Finish runs the same form submit, which calls the same `createActivity` / `createResource` command -
 * because a second creation path would be a second engine, and the reference asks for a guide, not a
 * new writer.
 *
 * Each host keeps the current page where its own values live, which is why the two look different from
 * the outside: the resource form owns a draft (`state.draft`), so its guide is a number in that state and
 * a repaint of the form is enough; the activity panel owns none (its submit path reads the DOM), so its
 * guide sets `hidden` on the panels of the form already on screen and records the page on that element.
 * Both ways, no typed value is ever re-derived from a render.
 */
export const CREATE_WIZARD_CONTRACT = "cubi-create-wizard.v1";

export type CreateWizardKind = "activity" | "resource";

export type CreateWizardStep = {
  key: string;
  /** English and Persian titles, in the order the workspace's own t() helper expects. */
  title: readonly [string, string];
  /** The control names that appear on this page, in the order the flat form lists them. */
  fields: readonly string[];
};

export const CREATE_WIZARD_STEPS: Record<CreateWizardKind, readonly CreateWizardStep[]> = {
  activity: [
    { key: "identity", title: ["Identity", "شناسه"], fields: ["activity_id", "name", "wbs_id"] },
    { key: "duration", title: ["Duration", "مدت"], fields: ["duration_value", "duration_unit", "duration_type"] },
    { key: "type-status", title: ["Type and status", "نوع و وضعیت"], fields: ["activity_type", "status", "status_code", "percent_complete_type"] },
    { key: "cost-leveling", title: ["Cost and leveling", "هزینه و تسطیح"], fields: ["cost_account_id", "leveling_priority"] },
  ],
  resource: [
    { key: "identity", title: ["Identity", "شناسه"], fields: ["resource-id", "resource-name", "resource-type"] },
    { key: "structure", title: ["Structure", "ساختار"], fields: ["resource-parent", "resource-calendar"] },
    { key: "capacity", title: ["Capacity and contact", "ظرفیت و تماس"], fields: ["resource-units", "resource-uom", "resource-email", "resource-active"] },
  ],
};

/**
 * The controls the flat form marks mandatory. In the guided form the same fields stay mandatory - the
 * guide refuses to advance past a page that leaves one empty - but they are marked here rather than
 * left as `required` attributes, because an invalid control inside a hidden panel blocks a submit the
 * browser cannot focus, which would read as Finish doing nothing.
 */
const CREATE_WIZARD_REQUIRED: Record<CreateWizardKind, readonly string[]> = {
  activity: ["activity_id", "name", "duration_value", "wbs_id"],
  resource: ["resource-id", "resource-name"],
};

/**
 * Every word the guide puts into markup passes here. The engine's own text is a static bilingual table,
 * but the labels arrive from the host, and a builder that emits an attribute or a text node unescaped is
 * the kind of hole that stays hidden until a string with a quote in it is added years later.
 */
function escapeWizardText(value: string): string {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function createWizardSteps(kind: CreateWizardKind): readonly CreateWizardStep[] {
  return CREATE_WIZARD_STEPS[kind] ?? [];
}

export function createWizardStepCount(kind: CreateWizardKind): number {
  return createWizardSteps(kind).length;
}

/** Every control name the wizard pages claim, used by the drift guard against the forms' markup. */
export function createWizardFieldNames(kind: CreateWizardKind): string[] {
  return createWizardSteps(kind).flatMap((step) => [...step.fields]);
}

export function createWizardRequiredFields(kind: CreateWizardKind): readonly string[] {
  return CREATE_WIZARD_REQUIRED[kind] ?? [];
}

/** The page a control belongs to, or null when the wizard claims no page for it. */
export function createWizardStepOf(kind: CreateWizardKind, field: string): number | null {
  const index = createWizardSteps(kind).findIndex((step) => step.fields.includes(field));
  return index >= 0 ? index + 1 : null;
}

/** A step index clamped into the range the wizard has, so a stray dataset value cannot hide every page. */
export function clampWizardStep(kind: CreateWizardKind, raw: unknown): number {
  const count = createWizardStepCount(kind);
  if (count <= 0) return 0;
  const value = typeof raw === "number" && Number.isFinite(raw) ? Math.trunc(raw) : Number.parseInt(String(raw ?? ""), 10);
  if (!Number.isFinite(value)) return 1;
  return Math.min(count, Math.max(1, value));
}

/**
 * The attributes a step panel carries. The forms render their own fields inside it, so this module
 * never paints a control it does not own - it only says which page the control sits on.
 */
export function createWizardPanelAttributes(kind: CreateWizardKind, index: number): string {
  return `data-wizard-contract="${CREATE_WIZARD_CONTRACT}" data-wizard-kind="${kind}" data-wizard-step="${index}"`;
}

/** What a page move decided: where the guide landed, and what it refused to leave behind. */
export type CreateWizardStepResult = {
  step: number;
  /** Mandatory names still empty on the page the user was leaving. */
  missing: string[];
  /** The move the guide refused, so the caller can say so instead of looking idle. */
  blocked: boolean;
};

/**
 * Walk the guide one page in a direction. `values` is the form read at the moment of the press, so
 * the page being left is checked before it is hidden: a mandatory control the user has not filled is
 * reported rather than buried under a panel they cannot see. Advancing is refused while that stands;
 * going back never is, because nothing is being committed.
 */
export function stepCreateWizard(
  kind: CreateWizardKind,
  current: unknown,
  direction: "prev" | "next",
  values: Readonly<Record<string, string>>,
): CreateWizardStepResult {
  const step = clampWizardStep(kind, current);
  if (direction === "prev") {
    return { step: Math.max(1, step - 1), missing: [], blocked: false };
  }
  const target = Math.min(createWizardStepCount(kind), step + 1);
  const missing = createWizardMissingOnStep(kind, step, values);
  if (missing.length) return { step, missing, blocked: true };
  return { step: target, missing: [], blocked: false };
}

/** The mandatory names this page owns that the submitted values leave empty. */
export function createWizardMissingOnStep(
  kind: CreateWizardKind,
  step: unknown,
  values: Readonly<Record<string, string>>,
): string[] {
  const number = clampWizardStep(kind, step);
  return createWizardRequiredFields(kind)
    .filter((field) => createWizardStepOf(kind, field) === number)
    .filter((field) => (values[field] ?? "").trim() === "");
}

/** Whether the whole guide is complete enough to run the form's own submit. */
export function createWizardIncomplete(kind: CreateWizardKind, values: Readonly<Record<string, string>>): string[] {
  return createWizardRequiredFields(kind).filter((field) => (values[field] ?? "").trim() === "");
}

/** The progress line and page title, so the guide always says how far into it the user is. */
export function createWizardProgressMarkup(
  kind: CreateWizardKind,
  step: number,
  title: string,
  words: { step: string; of: string },
): string {
  const safe = escapeWizardText(title);
  return `<p class="cp-calendar-hint" data-wizard-progress="${kind}">${escapeWizardText(words.step)} ${clampWizardStep(kind, step)} ${escapeWizardText(words.of)} ${createWizardStepCount(kind)}: ${safe}</p>
    <h4 data-wizard-heading="${kind}">${safe}</h4>`;
}

/**
 * The four controls Help's guide is driven by. The verbs are namespaced by kind so one host can hold
 * both forms; Finish is deliberately a plain button rather than a submit, because the guide checks the
 * page it is leaving before it lets the form's own submit path run - the create command stays the only
 * writer either way.
 */
export function createWizardFooterMarkup(
  kind: CreateWizardKind,
  labels: { prev: string; next: string; finish: string; cancel: string },
  step: number,
  busy: boolean,
): string {
  const off = (blocked: boolean): string => (blocked || busy ? ' disabled aria-disabled="true"' : "");
  const last = step >= createWizardStepCount(kind);
  return `<div class="cp-calendar-panel-actions" data-wizard-footer="${kind}">
      <button type="button" data-wizard-action="${kind}:prev"${off(step <= 1)}>${escapeWizardText(labels.prev)}</button>
      <button type="button" data-wizard-action="${kind}:next"${off(last)}>${escapeWizardText(labels.next)}</button>
      <button type="button" class="cp-wizard-finish" data-wizard-action="${kind}:finish"${off(busy)}>${escapeWizardText(labels.finish)}</button>
      <button type="button" data-wizard-action="${kind}:cancel">${escapeWizardText(labels.cancel)}</button>
    </div>`;
}
