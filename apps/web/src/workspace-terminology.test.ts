import assert from "node:assert/strict";
import { test } from "node:test";

import {
  INDUSTRY_TERMINOLOGY_LABELS,
  activeIndustryLabel,
  activeIndustryTerminology,
  activeIndustryText,
  clearIndustryTerminologySnapshot,
  industryColumnLabel,
  industryColumnText,
  industryLabel,
  industryLabelKeyOf,
  industrySayArgs,
  industryServerLabels,
  industrySnapshotFromPreferences,
  industryStartupMenu,
  industryStartupMenuWhenUnremembered,
  readIndustryTerminologySnapshot,
  setIndustryTerminologySnapshot,
  type IndustryTerminologySnapshot,
} from "./workspace-terminology.js";

const budgeted = (projectId = "P1"): IndustryTerminologySnapshot => ({
  projectId,
  terminology: "budgeted",
  startupWindow: "activities",
  labels: {
    units: "Budgeted Units",
    cost: "Budgeted Cost",
    duration: "Original Duration",
  },
});

const planned = (projectId = "P1"): IndustryTerminologySnapshot => ({
  projectId,
  terminology: "planned",
  startupWindow: "projects",
  labels: {
    units: "Planned Units",
    cost: "Planned Cost",
    duration: "Planned Duration",
  },
});

test("the client table is the server's spelling of the printed column", () => {
  // G57535-02 ch. 12 printed p. 9 (engineering-v26/pages.txt:25488-25497): two industries read
  // "Budgeted Units Budgeted Cost Original Duration", two read "Planned Units Planned Cost Planned
  // Duration". The server's INDUSTRY_TERMINOLOGY_LABELS is the authority; this table mirrors it.
  assert.deepEqual(
    {
      budgeted: INDUSTRY_TERMINOLOGY_LABELS.budgeted.units.en,
      cost: INDUSTRY_TERMINOLOGY_LABELS.budgeted.cost.en,
      duration: INDUSTRY_TERMINOLOGY_LABELS.budgeted.duration.en,
    },
    { budgeted: "Budgeted Units", cost: "Budgeted Cost", duration: "Original Duration" },
  );
  assert.deepEqual(
    {
      units: INDUSTRY_TERMINOLOGY_LABELS.planned.units.en,
      cost: INDUSTRY_TERMINOLOGY_LABELS.planned.cost.en,
      duration: INDUSTRY_TERMINOLOGY_LABELS.planned.duration.en,
    },
    { units: "Planned Units", cost: "Planned Cost", duration: "Planned Duration" },
  );
  // Every pair carries both languages, so a caption never arrives untranslated.
  for (const terminology of ["budgeted", "planned"] as const) {
    for (const key of ["units", "cost", "duration", "budget"] as const) {
      const pair = INDUSTRY_TERMINOLOGY_LABELS[terminology][key];
      assert.ok(pair.en.trim().length > 0, `${terminology}.${key}.en`);
      assert.ok(pair.fa.trim().length > 0, `${terminology}.${key}.fa`);
      assert.equal(pair.fa.match(/[\u4e00-\u9fff\u0660-\u0669]/g), null, pair.fa);
    }
  }
});

test("the neutral spellings map to the printed column they stand for", () => {
  assert.equal(industryLabelKeyOf("Budgeted Units"), "units");
  assert.equal(industryLabelKeyOf("Planned Units"), "units");
  assert.equal(industryLabelKeyOf("Budgeted or Planned Units"), "units");
  assert.equal(industryLabelKeyOf("Budgeted Cost"), "cost");
  assert.equal(industryLabelKeyOf("Planned Cost"), "cost");
  assert.equal(industryLabelKeyOf("Budgeted or Planned Cost"), "cost");
  assert.equal(industryLabelKeyOf("Original Duration"), "duration");
  assert.equal(industryLabelKeyOf("Planned Duration"), "duration");
  assert.equal(industryLabelKeyOf("Budgeted or Planned Duration"), "duration");
  // One header carries units in one view and cost in another, so it maps to the shared first word.
  assert.equal(industryLabelKeyOf("Budgeted or Planned"), "budget");
  // Three paint sites in this tree spell the same caption in a lowercase casing; they resolve too, so a
  // field is never left on the old vocabulary because its author typed "cost" instead of "Cost".
  assert.equal(industryLabelKeyOf("Budgeted units"), "units");
  assert.equal(industryLabelKeyOf("Planned cost"), "cost");
  assert.equal(industryLabelKeyOf("Budgeted cost"), "cost");
  // A caption the printed page never spells belongs to the surface that owns it.
  for (const caption of [
    "Budgeted Labour Units",
    "Remaining Cost",
    "Actual Units",
    "Budgeted or Planned Expense",
    "planned_units",
    "",
  ]) {
    assert.equal(industryLabelKeyOf(caption), null, caption);
  }
});

test("an unset industry derives nothing and leaves every caption as the page wrote it", () => {
  // A runtime without migration step 42 has no industry column at all, and ch. 12 printed p. 9 prints
  // no starting industry, so absence is the unset choice rather than a failed read.
  const snapshot = industrySnapshotFromPreferences("P1", {
    onlineHelpUrl: null,
    defaultActivityDuration: "",
  });
  assert.deepEqual(snapshot, {
    projectId: "P1",
    terminology: null,
    startupWindow: null,
    labels: null,
  });
  setIndustryTerminologySnapshot(snapshot);
  assert.equal(activeIndustryTerminology(), null);
  assert.equal(industryStartupMenu(), null);
  assert.deepEqual(
    activeIndustryText("Budgeted or Planned Cost", "هزینهٔ بودجه‌ای"),
    { en: "Budgeted or Planned Cost", fa: "هزینهٔ بودجه‌ای" },
  );
  assert.equal(activeIndustryLabel("Budgeted Units"), "Budgeted Units");
  clearIndustryTerminologySnapshot();
});

test("the caption a page prints follows the stored industry in both languages", () => {
  setIndustryTerminologySnapshot(budgeted());
  // The activity details sheet printed the neutral pair before this unit existed.
  assert.deepEqual(activeIndustryText("Budgeted or Planned Cost", "هزینهٔ بودجه‌ای"), {
    en: "Budgeted Cost",
    fa: INDUSTRY_TERMINOLOGY_LABELS.budgeted.cost.fa,
  });
  assert.deepEqual(activeIndustryText("Budgeted or Planned", "بودجه‌ای یا برنامه‌ای"), {
    en: "Budgeted",
    fa: INDUSTRY_TERMINOLOGY_LABELS.budgeted.budget.fa,
  });
  assert.equal(activeIndustryLabel("Budgeted or Planned Duration"), "Original Duration");
  setIndustryTerminologySnapshot(planned());
  assert.deepEqual(activeIndustryText("Budgeted or Planned Cost", "هزینهٔ بودجه‌ای"), {
    en: "Planned Cost",
    fa: INDUSTRY_TERMINOLOGY_LABELS.planned.cost.fa,
  });
  assert.deepEqual(activeIndustryText("Budgeted or Planned", "بودجه‌ای یا برنامه‌ای"), {
    en: "Planned",
    fa: INDUSTRY_TERMINOLOGY_LABELS.planned.budget.fa,
  });
  assert.equal(activeIndustryLabel("Original Duration"), "Planned Duration");
  // The assignment form and the summarize-baseline dialog print the lowercase casing; the industry still
  // moves them, and both halves of the pair arrive from the same printed row.
  assert.deepEqual(activeIndustryText("Budgeted units", "واحد بودجه‌ای"), {
    en: "Planned Units",
    fa: INDUSTRY_TERMINOLOGY_LABELS.planned.units.fa,
  });
  assert.deepEqual(activeIndustryText("Budgeted cost", "هزینهٔ بودجه‌شده"), {
    en: "Planned Cost",
    fa: INDUSTRY_TERMINOLOGY_LABELS.planned.cost.fa,
  });
  setIndustryTerminologySnapshot(budgeted());
  assert.deepEqual(activeIndustryText("Planned cost", "هزینهٔ برنامه‌ای"), {
    en: "Budgeted Cost",
    fa: INDUSTRY_TERMINOLOGY_LABELS.budgeted.cost.fa,
  });
  clearIndustryTerminologySnapshot();
});

test("the pair every paint site spreads is the pair that gets printed", () => {
  // Thirty-plus caption sites never call activeIndustryText; they spread industrySayArgs into
  // say/t/text/uiText. A table that resolves when read directly and not through the spread paints
  // nothing, so the spread itself is the guard this unit's surfaces depend on (D-615).
  setIndustryTerminologySnapshot(budgeted());
  assert.deepEqual(industrySayArgs("Budgeted or Planned Cost", "هزینهٔ بودجه‌ای"), [
    "Budgeted Cost",
    INDUSTRY_TERMINOLOGY_LABELS.budgeted.cost.fa,
  ]);
  setIndustryTerminologySnapshot(planned());
  assert.deepEqual(industrySayArgs("Planned cost", "هزینهٔ برنامه‌ای"), [
    "Planned Cost",
    INDUSTRY_TERMINOLOGY_LABELS.planned.cost.fa,
  ]);
  // The optional project argument selects that project's stored row, exactly as the direct read does,
  // so a caption rendered for another project is not painted with this one's vocabulary.
  assert.deepEqual(industrySayArgs("Budgeted Units", "واحد بودجه", "P2"), ["Budgeted Units", "واحد بودجه"]);
  clearIndustryTerminologySnapshot();
});

test("a caption that already matches the industry keeps its own wording", () => {
  // The tree ships two Persian registers for the planned cost caption; the sweep moves terminology,
  // it does not retranslate a caption that is already right (D-615).
  setIndustryTerminologySnapshot(planned());
  assert.deepEqual(activeIndustryText("Planned Cost", "هزینهٔ برنامه‌ریزی‌شده"), {
    en: "Planned Cost",
    fa: "هزینهٔ برنامه‌ریزی‌شده",
  });
  assert.deepEqual(activeIndustryText("Budgeted Units", "واحد بودجه"), {
    en: "Planned Units",
    fa: INDUSTRY_TERMINOLOGY_LABELS.planned.units.fa,
  });
  clearIndustryTerminologySnapshot();
});

test("the read's own spelling outranks the client table, and the Persian half still comes from it", () => {
  setIndustryTerminologySnapshot({
    projectId: "P1",
    terminology: "budgeted",
    startupWindow: "activities",
    labels: { units: "Budgeted Labour Units" },
  });
  assert.deepEqual(activeIndustryText("Budgeted Units", "واحد بودجه"), {
    en: "Budgeted Labour Units",
    fa: INDUSTRY_TERMINOLOGY_LABELS.budgeted.units.fa,
  });
  // A key the read does not carry falls back to this table, so no caption is ever printed empty.
  assert.equal(activeIndustryLabel("Budgeted or Planned Cost"), "Budgeted Cost");
  clearIndustryTerminologySnapshot();
});

test("the snapshot belongs to the project that was read", () => {
  setIndustryTerminologySnapshot(budgeted("P1"));
  assert.deepEqual(readIndustryTerminologySnapshot("P1")?.terminology, "budgeted");
  assert.equal(readIndustryTerminologySnapshot("P2"), null);
  assert.equal(activeIndustryTerminology("P2"), null);
  // The other project has no industry of its own yet, so its captions stay neutral.
  assert.deepEqual(activeIndustryText("Budgeted or Planned Cost", "هزینهٔ بودجه‌ای", "P2"), {
    en: "Budgeted or Planned Cost",
    fa: "هزینهٔ بودجه‌ای",
  });
  assert.deepEqual(activeIndustryText("Budgeted or Planned Cost", "هزینهٔ بودجه‌ای", "P1"), {
    en: "Budgeted Cost",
    fa: INDUSTRY_TERMINOLOGY_LABELS.budgeted.cost.fa,
  });
  clearIndustryTerminologySnapshot();
  assert.equal(readIndustryTerminologySnapshot("P1"), null);
});

test("the server labels are trimmed and an all-empty object is no labels at all", () => {
  assert.deepEqual(
    industryServerLabels({ units: "  Planned Units  ", cost: "", duration: "Planned Duration" }),
    { units: "Planned Units", duration: "Planned Duration" },
  );
  assert.equal(industryServerLabels({}), null);
  assert.equal(industryServerLabels(null), null);
  assert.equal(industryServerLabels("Planned Units"), null);
  assert.equal(industryServerLabels({ note: "Budgeted Units" }), null);
});

test("the industry names the startup window in this shell's menu keys", () => {
  // "Activities window" is the activity table, "Projects window" is the project table.
  assert.equal(industryStartupMenu({ ...budgeted(), startupWindow: "activities" }), "schedule");
  assert.equal(industryStartupMenu({ ...planned(), startupWindow: "projects" }), "project");
  assert.equal(industryStartupMenu({ ...planned(), startupWindow: null }), null);
  assert.equal(industryStartupMenu(null), null);
});

test("the startup window yields to a window the reader already chose", () => {
  setIndustryTerminologySnapshot(planned());
  // The printed page gives the industry the default window; a remembered or bookmarked window is the
  // reader's own choice and wins, and navigating away is a choice too.
  assert.equal(industryStartupMenuWhenUnremembered("schedule", "schedule", "resources"), null);
  assert.equal(industryStartupMenuWhenUnremembered("resources", "schedule", null), null);
  assert.equal(industryStartupMenuWhenUnremembered("schedule", null, null), null);
  assert.equal(industryStartupMenuWhenUnremembered("schedule", "schedule", null), "project");
  // A budgeted industry names the window the shell already opens, so nothing moves.
  setIndustryTerminologySnapshot(budgeted());
  assert.equal(industryStartupMenuWhenUnremembered("schedule", "schedule", null), null);
  assert.equal(industryStartupMenuWhenUnremembered("project", "project", null), "schedule");
  clearIndustryTerminologySnapshot();
  // With no industry stored at all, the shell keeps its own starting window (D-612).
  assert.equal(industryStartupMenuWhenUnremembered("schedule", "schedule", null), null);
});

test("the explicit-terminology helpers do not read the store", () => {
  setIndustryTerminologySnapshot(budgeted());
  assert.equal(industryColumnLabel("planned", "Budgeted Units"), "Planned Units");
  assert.equal(industryColumnLabel(null, "Budgeted Units"), "Budgeted Units");
  assert.equal(industryColumnLabel("budgeted", "Activity ID"), "Activity ID");
  assert.deepEqual(industryColumnText("planned", "Budgeted or Planned", "بودجه‌ای یا برنامه‌ای"), {
    en: "Planned",
    fa: INDUSTRY_TERMINOLOGY_LABELS.planned.budget.fa,
  });
  assert.deepEqual(industryColumnText("budgeted", "Activity ID", "شناسه فعالیت"), {
    en: "Activity ID",
    fa: "شناسه فعالیت",
  });
  assert.equal(industryLabel(null, "units"), null);
  assert.equal(industryLabel("budgeted", "nope" as never), null);
  clearIndustryTerminologySnapshot();
});
