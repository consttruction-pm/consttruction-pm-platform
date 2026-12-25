import assert from "node:assert/strict";
import test from "node:test";

import {
  CREATE_WIZARD_CONTRACT,
  clampWizardStep,
  createWizardFieldNames,
  createWizardFooterMarkup,
  createWizardIncomplete,
  createWizardMissingOnStep,
  createWizardPanelAttributes,
  createWizardProgressMarkup,
  createWizardRequiredFields,
  createWizardStepCount,
  createWizardStepOf,
  createWizardSteps,
  stepCreateWizard,
} from "./workspace-create-wizard.js";
import { renderMainWorkspace } from "./workspace-view.js";
import { createWorkspaceState, withWbsNodes } from "./workspace-model.js";

/* ── the engine, on its own ─────────────────────────────────────────────────────────────── */

test("each kind pages every control its form has, and no control sits on two pages", () => {
  assert.deepEqual(
    { activity: createWizardStepCount("activity"), resource: createWizardStepCount("resource") },
    { activity: 4, resource: 3 },
  );
  for (const kind of ["activity", "resource"] as const) {
    const names = createWizardFieldNames(kind);
    assert.equal(new Set(names).size, names.length, `${kind}: no control is paged twice`);
    for (const required of createWizardRequiredFields(kind)) {
      assert.notEqual(createWizardStepOf(kind, required), null, `${kind}: ${required} needs a page to be checked on`);
    }
    for (const step of createWizardSteps(kind)) {
      assert.equal(step.fields.length > 0, true, `${kind}: ${step.key} is not an empty page`);
      assert.equal(step.title[0].length > 0 && step.title[1].length > 0, true, `${kind}: ${step.key} is titled in both languages`);
    }
  }
  assert.equal(createWizardStepOf("activity", "no_such_field"), null, "an unknown name belongs to no page");
});

test("a stray step value is clamped into the guide instead of hiding every page", () => {
  assert.equal(clampWizardStep("activity", null), 1);
  assert.equal(clampWizardStep("activity", 0), 1);
  assert.equal(clampWizardStep("activity", -4), 1);
  assert.equal(clampWizardStep("activity", 99), 4);
  assert.equal(clampWizardStep("activity", "3"), 3);
  assert.equal(clampWizardStep("activity", "2.7"), 2);
  assert.equal(clampWizardStep("activity", "abc"), 1);
  assert.equal(clampWizardStep("activity", Number.NaN), 1);
  assert.equal(clampWizardStep("activity", undefined), 1);
});

test("advancing refuses to bury an empty mandatory field; going back never does", () => {
  const empty = { activity_id: "", name: "  ", duration_value: "", wbs_id: "" };
  const blocked = stepCreateWizard("activity", 1, "next", empty);
  assert.deepEqual(blocked, { step: 1, missing: ["activity_id", "name", "wbs_id"], blocked: true }, "the page stays and says what is short");
  assert.deepEqual(createWizardMissingOnStep("activity", 1, empty), ["activity_id", "name", "wbs_id"]);
  assert.deepEqual(createWizardMissingOnStep("activity", 2, empty), ["duration_value"], "each page answers only for its own mandatory names");

  const filled = { activity_id: "A-101", name: "Foundation", duration_value: "1", wbs_id: "WBS-1" };
  assert.deepEqual(stepCreateWizard("activity", 1, "next", filled), { step: 2, missing: [], blocked: false });
  assert.deepEqual(stepCreateWizard("activity", 1, "prev", filled), { step: 1, missing: [], blocked: false }, "backing up commits nothing, so it is never refused");
  assert.deepEqual(stepCreateWizard("activity", 4, "next", filled), { step: 4, missing: [], blocked: false }, "the last page does not advance past itself");
  assert.deepEqual(stepCreateWizard("resource", "99", "next", { "resource-id": "R-1", "resource-name": "Crew" }), { step: 3, missing: [], blocked: false });
  assert.deepEqual(createWizardIncomplete("activity", filled), [], "the guide is complete once its mandatory names hold text");
  assert.deepEqual(createWizardIncomplete("resource", { "resource-id": "R-1" }), ["resource-name"]);
});

test("the panel attributes name the contract, the form, and the page", () => {
  assert.equal(
    createWizardPanelAttributes("resource", 2),
    `data-wizard-contract="${CREATE_WIZARD_CONTRACT}" data-wizard-kind="resource" data-wizard-step="2"`,
  );
});

test("the progress line counts the pages the guide has and escapes the words it is given", () => {
  const markup = createWizardProgressMarkup("activity", 2, "Duration", { step: "Step", of: "of" });
  assert.match(markup, /data-wizard-progress="activity">Step 2 of 4: Duration</);
  assert.match(markup, /<h4 data-wizard-heading="activity">Duration<\/h4>/);
  assert.match(
    createWizardProgressMarkup("activity", 2, `A"><script`, { step: "S<1", of: "o>f" }),
    /S&lt;1 2 o&gt;f 4: A&quot;&gt;&lt;script/,
    "a label is text, never markup",
  );
});

test("the footer walks the guide and keeps Cancel reachable", () => {
  const labels = { prev: "Prev", next: "Next", finish: "Finish", cancel: "Cancel" };
  const first = createWizardFooterMarkup("activity", labels, 1, false);
  assert.match(first, /data-wizard-action="activity:prev" disabled aria-disabled="true"/);
  assert.match(first, /data-wizard-action="activity:next">Next</);
  assert.match(first, /class="cp-wizard-finish" data-wizard-action="activity:finish">Finish/);
  assert.match(first, /data-wizard-action="activity:cancel">Cancel</);
  const last = createWizardFooterMarkup("activity", labels, createWizardStepCount("activity"), false);
  assert.match(last, /data-wizard-action="activity:next" disabled aria-disabled="true"/);
  assert.doesNotMatch(last, /activity:prev" disabled/);
  const busy = createWizardFooterMarkup("resource", labels, 2, true);
  assert.match(busy, /data-wizard-action="resource:finish" disabled aria-disabled="true">Finish/);
  assert.match(busy, /data-wizard-action="resource:prev" disabled aria-disabled="true"/, "while the form is busy the whole footer waits");
  assert.doesNotMatch(busy, /resource:cancel" disabled/, "a user can always leave the guide");
});

/* ── the guide over the forms the workspace really renders ────────────────────────────────── */

type FakeControl = { value: string; disabled?: boolean };

type FakePanel = { dataset: { wizardStep: string }; hidden: boolean; outerHTML?: string };

/** A form that behaves like the rendered one enough for the guide: named values, panels, replaceable blocks. */
function fakeActivityForm(values: Record<string, string>, opts: { disabledWbs?: boolean } = {}) {
  const panels: FakePanel[] = createWizardSteps("activity").map((_, index) => ({
    dataset: { wizardStep: String(index + 1) },
    hidden: index > 0,
  }));
  const status: { outerHTML: string } = { outerHTML: "" };
  const footer: { outerHTML: string } = { outerHTML: "" };
  const note: { textContent: string; hidden: boolean } = { textContent: "", hidden: true };
  let submits = 0;
  let resets = 0;
  const form = {
    dataset: { wizardCurrent: "1" } as Record<string, string>,
    panels,
    status,
    footer,
    note,
    submits: () => submits,
    resets: () => resets,
    requestSubmit: () => { submits += 1; },
    reset: () => { resets += 1; },
    querySelector: (selector: string): unknown => {
      if (selector === "[data-wizard-status]") return status;
      if (selector === "[data-wizard-footer]") return footer;
      if (selector === "[data-activity-wizard-note]") return note;
      const name = selector.match(/^\[name="([^"]+)"\]$/)?.[1];
      if (!name) return null;
      if (!(name in values)) return null;
      const control: FakeControl = { value: values[name], disabled: name === "wbs_id" && opts.disabledWbs === true };
      return control;
    },
    querySelectorAll: (selector: string): FakePanel[] => (selector === "[data-wizard-step]" ? panels : []),
  };
  return form;
}

type FakeForm = ReturnType<typeof fakeActivityForm>;

/** Mounts the schedule window with the guide asked for, then clicks one of the guide's buttons. */
function mountWizardHost(useNewActivityWizard: boolean, locale: "en" | "fa" = "en") {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const state = {
    ...withWbsNodes(
      createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, locale),
      [{ id: "WBS-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Root", sequenceNumber: 0, recordRevision: 1 }],
    ),
    activeMenu: "schedule" as const,
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, { useNewActivityWizard });
  return {
    container,
    html: () => container.innerHTML,
    click: (action: string, form: FakeForm) => {
      const target = {
        dataset: { wizardAction: action },
        closest: (selector: string) => {
          if (selector === "form[data-activity-create-form]") return form;
          // The window's click listener only reaches a target its own selector list names.
          return selector.includes("data-wizard-action") ? target : null;
        },
      };
      listeners.get("click")?.({ target } as unknown as Event);
    },
  };
}

const FLAT_ACTIVITY_ORDER = [
  "activity_id", "name", "duration_value", "duration_unit", "wbs_id", "activity_type",
  "status", "status_code", "percent_complete_type", "duration_type", "cost_account_id", "leveling_priority",
];

function namesIn(html: string): string[] {
  return [...html.matchAll(/name="([^"]+)"/g)].map((match) => match[1]);
}

function activityFormMarkup(html: string): string {
  return html.match(/<form class="cp-activity-editor"[\s\S]*?<\/form>/)?.[0] ?? "";
}

test("with the box off, the activity form is the form it always was", () => {
  const markup = activityFormMarkup(mountWizardHost(false).html());
  assert.deepEqual(namesIn(markup), FLAT_ACTIVITY_ORDER, "the flat order is untouched by the guide's page order");
  assert.match(markup, /name="activity_id" required maxlength="80"/);
  assert.match(markup, /name="name" required maxlength="180"/);
  assert.match(markup, /name="duration_value" type="number" min="0" step="any" value="1" required/);
  assert.match(markup, /name="wbs_id" required/);
  assert.match(markup, /<button type="submit"/);
  assert.doesNotMatch(markup, /data-wizard-contract|data-wizard-action/);
});

test("with the box on, the same twelve controls are paged and nothing else changes", () => {
  const markup = activityFormMarkup(mountWizardHost(true).html());
  assert.deepEqual(namesIn(markup), createWizardFieldNames("activity"), "the guide lists its controls in its own page order");
  assert.deepEqual([...namesIn(markup)].sort(), [...FLAT_ACTIVITY_ORDER].sort(), "and that list is the flat form's list, reordered — nothing added, nothing dropped");
  assert.equal(markup.split(`<div ${`data-wizard-contract="${CREATE_WIZARD_CONTRACT}"`}`).length - 1, createWizardStepCount("activity"));
  assert.match(markup, /data-wizard-contract="cubi-create-wizard.v1" data-wizard-kind="activity" data-wizard-step="1">/);
  assert.match(markup, /data-wizard-kind="activity" data-wizard-step="2" hidden/);
  assert.match(markup, /Step 1 of 4: Identity/);
  assert.doesNotMatch(markup, / required/, "the mandatory marks move to the guide, not to hidden controls");
  assert.doesNotMatch(markup, /<button type="submit"/, "Finish validates the guide before the form runs");
  assert.match(markup, /data-wizard-action="activity:finish"/);
  assert.match(markup, /data-wizard-action="activity:cancel"/);
  assert.match(markup, /data-activity-wizard="cubi-create-wizard.v1"/);
  createWizardSteps("activity").forEach((step, index) => {
    const start = markup.indexOf(`data-wizard-step="${index + 1}"`);
    const end = markup.indexOf(`<div data-wizard-contract=`, start);
    assert.deepEqual(
      namesIn(markup.slice(start, end === -1 ? markup.length : end)),
      [...step.fields],
      `step ${index + 1} shows its own controls, in order`,
    );
  });
});

test("the guide titles its pages in the language the window is in", () => {
  const host = mountWizardHost(true, "fa");
  const markup = activityFormMarkup(host.html());
  assert.match(markup, /گام 1 از 4: شناسه/);
  assert.match(markup, /data-wizard-action="activity:prev" disabled aria-disabled="true">قبلی</);
  assert.match(markup, /data-wizard-action="activity:next">بعدی</);
  assert.match(markup, /data-wizard-action="activity:cancel">لغو</);
  const titles = createWizardSteps("activity").map((step) => step.title[1]);
  const form = fakeActivityForm({ activity_id: "A-101", name: "پی‌ریزی", duration_value: "1", wbs_id: "WBS-1" });
  for (let index = 1; index < titles.length; index += 1) {
    host.click("activity:next", form);
    assert.equal(form.dataset.wizardCurrent, String(index + 1));
    assert.equal(
      form.status.outerHTML.includes(`گام ${index + 1} از ${titles.length}: ${titles[index]}`),
      true,
      `step ${index + 1} is titled in Persian as well as in English`,
    );
  }
});

test("the guide pages a live form in place, and refuses to leave a short page", () => {
  const host = mountWizardHost(true);
  const form = fakeActivityForm({ activity_id: "", name: "", duration_value: "1", wbs_id: "WBS-1" });
  host.click("activity:next", form);
  assert.equal(form.dataset.wizardCurrent, "1", "an empty identity page cannot be left");
  assert.equal(form.panels[0]!.hidden, false);
  assert.match(form.note.textContent, /must be filled before the next step/);
  assert.equal(form.note.hidden, false);
  assert.match(form.status.outerHTML, /Step 1 of 4/);
  assert.equal(form.submits(), 0, "a refused move is not a create");

  form.dataset.wizardCurrent = "1";
  const filled = fakeActivityForm({ activity_id: "A-101", name: "Foundation", duration_value: "1", wbs_id: "WBS-1" });
  host.click("activity:next", filled);
  assert.equal(filled.dataset.wizardCurrent, "2");
  assert.deepEqual(filled.panels.map((panel) => panel.hidden), [true, false, true, true], "one page shows at a time");
  assert.match(filled.footer.outerHTML, /data-wizard-action="activity:prev">Prev</, "back is reachable from page 2");
  assert.match(filled.status.outerHTML, /Step 2 of 4: Duration/);
  assert.equal(filled.note.hidden, true, "a move that worked clears the refusal");

  host.click("activity:prev", filled);
  assert.equal(filled.dataset.wizardCurrent, "1");
  host.click("activity:prev", filled);
  assert.equal(filled.dataset.wizardCurrent, "1", "page 1 has no page before it");
});

test("Finish runs the form's own submit only when the guide is complete", () => {
  const host = mountWizardHost(true);
  const short = fakeActivityForm({ activity_id: "A-101", name: "", duration_value: "1", wbs_id: "WBS-1" });
  short.dataset.wizardCurrent = "3";
  host.click("activity:finish", short);
  assert.equal(short.submits(), 0);
  assert.equal(short.dataset.wizardCurrent, "1", "the guide opens the page that is short of a name");
  assert.match(short.note.textContent, /is required before the activity can be created\. The guide opened step 1\./);

  const complete = fakeActivityForm({ activity_id: "A-101", name: "Foundation", duration_value: "1", wbs_id: "WBS-1" });
  complete.dataset.wizardCurrent = "4";
  host.click("activity:finish", complete);
  assert.equal(complete.submits(), 1, "the create command stays the writer; the guide only hands the form over");
  assert.equal(complete.note.hidden, true);

  const noWbs = fakeActivityForm({ activity_id: "A-101", name: "Foundation", duration_value: "1", wbs_id: "" }, { disabledWbs: true });
  host.click("activity:finish", noWbs);
  assert.equal(noWbs.submits(), 0, "an activity needs a WBS element, guided or not");
  assert.match(noWbs.footer.outerHTML, /activity:finish" disabled aria-disabled="true"/, "and Finish says so");

  const cancelled = fakeActivityForm({ activity_id: "A-101", name: "Foundation", duration_value: "1", wbs_id: "WBS-1" });
  cancelled.dataset.wizardCurrent = "3";
  host.click("activity:cancel", cancelled);
  assert.equal(cancelled.resets(), 1, "Cancel abandons the row being typed, as Help's Cancel does");
  assert.equal(cancelled.dataset.wizardCurrent, "1");
  assert.equal(cancelled.submits(), 0);
});

test("an unknown guide verb moves nothing, and a stray page value is clamped", () => {
  const host = mountWizardHost(true);
  const form = fakeActivityForm({ activity_id: "A-101", name: "Foundation", duration_value: "1", wbs_id: "WBS-1" });
  host.click("activity:teleport", form);
  assert.equal(form.dataset.wizardCurrent, "1");
  assert.equal(form.submits(), 0);
  form.dataset.wizardCurrent = "77";
  host.click("activity:next", form);
  assert.equal(form.dataset.wizardCurrent, "4", "a damaged dataset value lands on the last page, not outside the guide");
  assert.deepEqual(form.panels.map((panel) => panel.hidden), [true, true, true, false]);
});

test("the guide's mandatory list is the flat form's own required marks, and no more", () => {
  // The guide drops `required` from its hidden pages, so its own list has to be the browser's list. If a
  // control gains a required mark, or loses one, this fails instead of the guide quietly disagreeing.
  const flat = activityFormMarkup(mountWizardHost(false).html());
  const marked = [...flat.matchAll(/<(?:input|select)[^>]*name="([^"]+)"[^>]*>/g)]
    .filter((match) => /\brequired\b/.test(match[0]))
    .map((match) => match[1]!);
  assert.deepEqual(
    [...marked].sort(),
    [...createWizardRequiredFields("activity")].sort(),
    "the guide refuses to leave exactly the pages the flat form refuses to submit without",
  );
});
