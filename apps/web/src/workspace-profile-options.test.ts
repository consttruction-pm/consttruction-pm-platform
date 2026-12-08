import assert from "node:assert/strict";
import test from "node:test";
import {
  PROFILE_OPTIONS_DEFAULTS,
  normalizeProfileOptions,
  profileChartBackground,
  profileChartClassName,
  profileOptionsMenuItems,
  profileOptionsStorageKey,
  readProfileOptions,
  renderProfileLegend,
  renderProfileOptionsBody,
  renderProfileOptionsDialog,
  storeProfileOptions,
} from "./workspace-profile-options.js";

function memoryStorage() {
  const rows = new Map<string, string>();
  return {
    rows,
    getItem: (key: string) => rows.get(key) ?? null,
    setItem: (key: string, value: string) => {
      rows.set(key, value);
    },
  };
}

const CONTEXT = { tenant_id: "tenant-1", project_id: "preview-rps-01" };

test("profile options default to the current render and reject unknown colours", () => {
  assert.deepEqual(PROFILE_OPTIONS_DEFAULTS, { showLegend: false, threeDBars: false, backgroundColor: null, financialPeriods: false });
  assert.deepEqual(normalizeProfileOptions(null), PROFILE_OPTIONS_DEFAULTS);
  assert.deepEqual(normalizeProfileOptions("nope"), PROFILE_OPTIONS_DEFAULTS);
  assert.deepEqual(normalizeProfileOptions({ showLegend: true, threeDBars: true, backgroundColor: "#ABCDEF", financialPeriods: true }), {
    showLegend: true,
    threeDBars: true,
    backgroundColor: "#abcdef",
    financialPeriods: true,
  });
  // A value the colour input could never produce falls back to the stylesheet default.
  assert.equal(normalizeProfileOptions({ backgroundColor: "red" }).backgroundColor, null);
  assert.equal(normalizeProfileOptions({ backgroundColor: "javascript:alert(1)" }).backgroundColor, null);
  assert.deepEqual(normalizeProfileOptions({ showLegend: "yes", threeDBars: 1, financialPeriods: "yes" }), PROFILE_OPTIONS_DEFAULTS);
});

test("profile options round-trip per project and surface", () => {
  const storage = memoryStorage();
  const chosen = { showLegend: true, threeDBars: true, backgroundColor: "#102030", financialPeriods: true };
  assert.deepEqual(readProfileOptions(storage, CONTEXT, "activity-usage"), PROFILE_OPTIONS_DEFAULTS);
  assert.deepEqual(storeProfileOptions(storage, CONTEXT, "activity-usage", chosen), chosen);
  assert.deepEqual(readProfileOptions(storage, CONTEXT, "activity-usage"), chosen);
  // The Resource Usage profile keeps its own record.
  assert.deepEqual(readProfileOptions(storage, CONTEXT, "resource-usage"), PROFILE_OPTIONS_DEFAULTS);
  assert.equal(
    profileOptionsStorageKey(CONTEXT, "resource-usage"),
    "cubi:workspace:usage-profile-options:v1:tenant-1:preview-rps-01:resource-usage",
  );
  assert.deepEqual(readProfileOptions(storage, { ...CONTEXT, project_id: "other" }, "activity-usage"), PROFILE_OPTIONS_DEFAULTS);
  storage.rows.set(profileOptionsStorageKey(CONTEXT, "activity-usage"), "not-json");
  assert.deepEqual(readProfileOptions(storage, CONTEXT, "activity-usage"), PROFILE_OPTIONS_DEFAULTS);
});

test("profile options survive unreadable storage and null storage", () => {
  const broken = {
    getItem: () => {
      throw new Error("denied");
    },
    setItem: () => {
      throw new Error("denied");
    },
  };
  assert.deepEqual(readProfileOptions(broken, CONTEXT, "activity-usage"), PROFILE_OPTIONS_DEFAULTS);
  assert.deepEqual(
    storeProfileOptions(broken, CONTEXT, "activity-usage", { showLegend: true, threeDBars: false, backgroundColor: null, financialPeriods: false }),
    { showLegend: true, threeDBars: false, backgroundColor: null, financialPeriods: false },
  );
  assert.deepEqual(readProfileOptions(null, CONTEXT, "activity-usage"), PROFILE_OPTIONS_DEFAULTS);
  assert.deepEqual(storeProfileOptions(null, CONTEXT, "resource-usage", PROFILE_OPTIONS_DEFAULTS), PROFILE_OPTIONS_DEFAULTS);
});

test("profile options menu names the Help command of each profile", () => {
  const activity = profileOptionsMenuItems("activity-usage", "en");
  assert.equal(activity.length, 1);
  assert.equal(activity[0]?.command, "activity-usage-profile-options");
  assert.equal(activity[0]?.label, "Activity Usage Profile Options…");
  assert.equal(activity[0]?.icon, "settings");
  const resource = profileOptionsMenuItems("resource-usage", "en");
  assert.equal(resource[0]?.command, "resource-usage-profile-options");
  assert.equal(resource[0]?.label, "Resource Usage Profile Options…");
  // Help p.350 / p.359 spell the dialog after the profile, never as one shared row.
  assert.equal(profileOptionsMenuItems("activity-usage", "fa-IR")[0]?.label, "تنظیمات نیم‌رخ مصرف فعالیت…");
  assert.equal(profileOptionsMenuItems("resource-usage", "fa-IR")[0]?.label, "تنظیمات نیم‌رخ مصرف منابع…");
});

test("activity profile options body offers the Data and Graph tabs from Help p.350 and p.396", () => {
  const body = renderProfileOptionsBody({
    surface: "activity-usage",
    locale: "en",
    options: { showLegend: true, threeDBars: false, backgroundColor: "#102030", financialPeriods: false },
    metric: "cost",
  });
  assert.match(body, /data-profile-options-tab="data"/);
  assert.match(body, /data-profile-options-tab="graph"/);
  assert.match(body, /data-profile-option="metric" value="units"/);
  assert.match(body, /data-profile-option="metric" value="cost" checked/);
  assert.match(body, /data-profile-option="showLegend" checked/);
  assert.match(body, /data-profile-option="threeDBars"/);
  assert.match(body, /data-profile-option="backgroundColor" value="#102030"/);
  assert.match(body, /data-profile-background-state>Background: custom colour/);
  // Help p.350: the Data tab offers the financial-period Actual/Earned Value plot.
  assert.match(body, /data-profile-option="financialPeriods">/);
  assert.match(body, /Display Actual and Earned Value using Financial Period data/);
  assert.match(body, /Planned and actual cost per stored financial period/);
  // The Graph tab starts hidden behind the Data tab, like the reference dialog.
  assert.match(body, /data-profile-options-panel="graph" role="tabpanel" hidden/);
  assert.match(body, /data-profile-options-ok/);
  assert.match(body, /data-profile-options-cancel/);
  assert.match(body, /data-profile-options-default/);
  assert.doesNotMatch(body, /Vertical Lines|Horizontal Lines/);
});

test("the financial-period option renders checked when the profile stores it", () => {
  const body = renderProfileOptionsBody({
    surface: "activity-usage",
    locale: "fa-IR",
    options: { ...PROFILE_OPTIONS_DEFAULTS, financialPeriods: true },
  });
  assert.match(body, /data-profile-option="financialPeriods" checked/);
  assert.match(body, /نمایش مقدار واقعی و کسب‌شده با استفاده از داده‌های دورهٔ مالی/);
});

test("resource profile options body keeps only the Graph tab it can honour", () => {
  const body = renderProfileOptionsBody({
    surface: "resource-usage",
    locale: "fa-IR",
    options: PROFILE_OPTIONS_DEFAULTS,
  });
  assert.doesNotMatch(body, /data-profile-options-panel="data"/);
  assert.doesNotMatch(body, /data-profile-options-tab=/);
  assert.match(body, /data-profile-options-panel="graph" role="tabpanel">/);
  assert.match(body, /تنظیمات نیم‌رخ مصرف منابع/);
  assert.match(body, /نمایش راهنما/);
  assert.match(body, /data-profile-background-state>پس‌زمینه: پیش‌فرض/);
  const dialog = renderProfileOptionsDialog({ surface: "resource-usage", locale: "en", options: PROFILE_OPTIONS_DEFAULTS });
  assert.match(dialog, /<dialog class="cp-profile-options" data-profile-options-dialog data-profile-surface="resource-usage"/);
  assert.match(dialog, /data-profile-options-body/);
});

test("profile chart attributes and legends follow the stored options", () => {
  assert.equal(profileChartClassName("cp-usage-chart", PROFILE_OPTIONS_DEFAULTS), "cp-usage-chart");
  assert.equal(
    profileChartClassName("cp-usage-chart", { ...PROFILE_OPTIONS_DEFAULTS, threeDBars: true }),
    "cp-usage-chart is-3d",
  );
  assert.equal(profileChartBackground(PROFILE_OPTIONS_DEFAULTS), null);
  assert.equal(
    profileChartBackground({ ...PROFILE_OPTIONS_DEFAULTS, backgroundColor: "#102030" }),
    "background-color:#102030",
  );
  assert.match(renderProfileLegend("activity-usage", "en", "cost"), /Cost per stored period/);
  assert.match(renderProfileLegend("activity-usage", "fa-IR", "units"), /واحدها در هر دورهٔ ذخیره‌شده/);
  const resource = renderProfileLegend("resource-usage", "en");
  assert.match(resource, /data-usage-legend-series="within"/);
  assert.match(resource, /data-usage-legend-series="overallocated"/);
});
