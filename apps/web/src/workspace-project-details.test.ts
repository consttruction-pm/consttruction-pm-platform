import assert from "node:assert/strict";
import test from "node:test";

import {
  PROJECT_DETAILS_TABS,
  projectDetailsMenuItems,
  renderProjectDetailsBody,
  renderProjectDetailsDialog,
  type ProjectDetailsData,
} from "./workspace-project-details.js";

const DATA: ProjectDetailsData = {
  projectId: "P-1",
  tenantId: "T-1",
  projectRevision: 7,
  calculationRunIdentity: "649385baec94103763c36c802b3d17b6c0744ea67bd7dbc481c3e490a7fa6063",
  scheduleProjection: "schedule.query.result",
  authoritative: true,
  summary: {
    activityCount: 12,
    notStartedCount: 3,
    inProgressCount: 4,
    completedCount: 5,
    criticalCount: 2,
    projectFinish: "2026-11-30",
    meanPercentComplete: "41.7",
    meanPercentBasis: "unweighted_mean_of_persisted_percent_complete",
    diagnosticCount: 1,
  },
};

test("the Project Details menu carries the one documented command", () => {
  const items = projectDetailsMenuItems("en");
  assert.equal(items.length, 1);
  assert.equal(items[0].command, "project-details");
  assert.equal(items[0].label, "Project Details…");
  assert.equal(items[0].icon, "details");
  assert.equal(projectDetailsMenuItems("fa-IR")[0].label, "جزئیات پروژه…");
});

test("the dialog opens on General and hides Status", () => {
  const body = renderProjectDetailsBody({ data: DATA, locale: "en" });
  assert.match(body, /data-project-details-tab="general" aria-selected="true"/);
  assert.match(body, /data-project-details-tab="status" aria-selected="false"/);
  assert.match(body, /data-project-details-panel="general" role="tabpanel">/);
  assert.match(body, /data-project-details-panel="status" role="tabpanel" hidden>/);
  assert.deepEqual([...PROJECT_DETAILS_TABS], ["general", "status"]);
});

test("General shows the stored project identity and schedule provenance", () => {
  const body = renderProjectDetailsBody({ data: DATA, locale: "en" });
  assert.match(body, /data-project-details-field="project-id"><dt>Project ID<\/dt><dd>P-1<\/dd>/);
  assert.match(body, /data-project-details-field="revision"><dt>Revision<\/dt><dd>7<\/dd>/);
  assert.match(body, /data-project-details-field="tenant"><dt>Tenant<\/dt><dd>T-1<\/dd>/);
  assert.match(body, /data-project-details-field="calculation-run"><dt>Calculation run<\/dt><dd><code>649385ba/);
  assert.match(body, /data-project-details-field="schedule-projection"><dt>Schedule projection<\/dt><dd><code>schedule.query.result<\/code>/);
  assert.match(body, /data-project-details-field="authoritative"><dt>Authoritative<\/dt><dd>Yes<\/dd>/);
  assert.match(body, /project codes are not stored in the tracking read model/);
});

test("Status shows the published summary counts and finish", () => {
  const body = renderProjectDetailsBody({ data: DATA, locale: "en", tab: "status" });
  assert.match(body, /data-project-details-tab="status" aria-selected="true"/);
  assert.match(body, /data-project-details-panel="general" role="tabpanel" hidden>/);
  assert.match(body, /data-project-details-field="project-finish"><dt>Project finish<\/dt><dd>2026-11-30<\/dd>/);
  assert.match(body, /data-project-details-field="activities"><dt>Activities<\/dt><dd>12<\/dd>/);
  assert.match(body, /data-project-details-field="not-started"><dt>Not started<\/dt><dd>3<\/dd>/);
  assert.match(body, /data-project-details-field="in-progress"><dt>In progress<\/dt><dd>4<\/dd>/);
  assert.match(body, /data-project-details-field="completed"><dt>Completed<\/dt><dd>5<\/dd>/);
  assert.match(body, /data-project-details-field="critical"><dt>Critical<\/dt><dd>2<\/dd>/);
  assert.match(body, /data-project-details-field="mean-percent"><dt>Mean % complete<\/dt><dd>41.7<\/dd>/);
  assert.match(body, /data-project-details-field="diagnostics"><dt>Diagnostics<\/dt><dd>1<\/dd>/);
  assert.match(body, /unweighted_mean_of_persisted_percent_complete/);
  assert.match(body, /not stored in the tracking read model/);
});

test("a missing finish and mean percent render as a dash, never as a zero", () => {
  const body = renderProjectDetailsBody({
    data: {
      ...DATA,
      summary: { ...DATA.summary, projectFinish: null, meanPercentComplete: null },
    },
    locale: "en",
    tab: "status",
  });
  assert.match(body, /data-project-details-field="project-finish"><dt>Project finish<\/dt><dd>—<\/dd>/);
  assert.match(body, /data-project-details-field="mean-percent"><dt>Mean % complete<\/dt><dd>—<\/dd>/);
});

test("the dialog escapes stored values", () => {
  const body = renderProjectDetailsDialog({
    data: {
      ...DATA,
      projectId: "<img src=x onerror=alert(1)>",
      tenantId: "\"T\"&<",
      scheduleProjection: "<script>",
    },
    locale: "en",
  });
  assert.ok(!body.includes("<img"));
  assert.ok(!body.includes("<script>"));
  assert.match(body, /&lt;img src=x onerror=alert\(1\)&gt;/);
  assert.match(body, /&quot;T&quot;&amp;&lt;/);
});

test("the dialog wrapper names the project and offers the documented tabs", () => {
  const dialog = renderProjectDetailsDialog({ data: DATA, locale: "en" });
  assert.match(dialog, /<dialog class="cp-project-details" data-project-details-dialog data-project-id="P-1"/);
  assert.match(dialog, /<strong>Project Details — P-1<\/strong>/);
  assert.match(dialog, /data-project-details-cancel/);
  assert.match(dialog, /<footer class="cp-project-details-foot">/);
  const persian = renderProjectDetailsDialog({ data: DATA, locale: "fa-IR" });
  assert.match(persian, /جزئیات پروژه/);
  assert.match(persian, /data-project-details-tab="general"[^>]*>عمومی</);
  assert.match(persian, /data-project-details-tab="status"[^>]*>وضعیت</);
});
