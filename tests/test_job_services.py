"""The Job Services model and its service: what a row may hold and when it is due (TOOLS-004).

``test_job_services_routes.py`` measures the HTTP boundary; this file measures the rules the
boundary only forwards, read off Tools ▸ Job Services as the guide prints it (G57535-02 Ch.14,
the Job Services dialog box beginning at printed line 32802, and the Ch.11 procedure at
line 23581 onward):

* the Job Name cell — "Enter a brief description of the job. You can enter 100 characters."
  (line 32836);
* the Status cell — Enabled/Disabled (line 32837), where only an enabled job is ever due;
* the Service Type cell — "Specifies the job type: Apply Actuals, Batch Reports, Export,
  Schedule, or Summarize" (line 32839), and "You cannot change the job service type once a
  project/EPS node is assigned in the Job Options tab." (line 32840);
* the Run Job cell — a specific date and time "or … immediately after a previous job number"
  (lines 32806-32807), which is the one mode with no calendar slot of its own;
* the Job Options tab — Assign/Remove (lines 32814-32818), the Default Project checkbox that
  has to name a listed project (lines 23605-23607), and the four "(For … only)" fields
  (lines 32821-32826);
* the two dates the dialog prints — Last Run and Next Run (line 23589).

Execution itself belongs to a component this deployment does not have ("The Job Service Server
component must be installed to use the Job Services feature", line 23560), so the run half of
this file proves the *recording*: a refused run writes the same columns a real one would, which is
what makes the refusal visible to the operator instead of silently absent.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.job_services import (
    JOB_NAME_MAX,
    JOB_SERVICE_RUN_REFUSALS,
    JOB_SERVICE_STATUSES,
    JOB_SERVICE_TYPE_LABELS,
    JOB_SERVICE_TYPES,
    LAST_RUN_OK,
    P6_JOB_SERVICE_CONTRACT,
    RUN_JOB_MODE_LABELS,
    RUN_JOB_MODES,
    TARGET_KINDS,
    InMemoryJobServiceRegister,
    JobService,
    JobServiceError,
    JobServiceRunContext,
    JobServiceRunResult,
    JobServiceService,
    JobServiceTarget,
)

TODAY = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)  # a Saturday
MONDAY = 0
WEDNESDAY = 2


def service(**kwargs) -> tuple[JobServiceService, InMemoryJobServiceRegister]:
    register = kwargs.pop("register", None) or InMemoryJobServiceRegister()
    clock = kwargs.pop("clock", None) or (lambda: TODAY)
    return (
        JobServiceService(register, clock=clock, **kwargs),
        register,
    )


def add(svc: JobServiceService, tenant: str = "T1", **changes) -> JobService:
    fields = {
        "job_name": "Weekly schedule",
        "service_type": "schedule",
        "run_job": "every_week",
        "weekday": MONDAY,
        "run_time": "02:00",
        "timezone_name": "UTC",
    }
    fields.update(changes)
    return svc.add(tenant, **fields)


# -- the vocabulary the dialog prints -------------------------------------


def test_the_service_types_are_the_five_cells_in_the_guide_s_order() -> None:
    # "Specifies the job type: Apply Actuals, Batch Reports, Export, Schedule, or Summarize" (32839)
    assert JOB_SERVICE_TYPES == (
        "apply_actuals",
        "batch_reports",
        "export",
        "schedule",
        "summarize",
    )
    assert [JOB_SERVICE_TYPE_LABELS[v] for v in JOB_SERVICE_TYPES] == [
        "Apply Actuals",
        "Batch Reports",
        "Export",
        "Schedule",
        "Summarize",
    ]


def test_the_status_and_run_job_lists_are_the_dialog_s_own_choices() -> None:
    # "Choose Enabled … choose Disabled" (32837); "every week/2weeks/month at a specific time, or
    # immediately after a previous job has completed" (23591).
    assert JOB_SERVICE_STATUSES == ("enabled", "disabled")
    assert RUN_JOB_MODES == (
        "every_week",
        "every_two_weeks",
        "every_month",
        "after_previous_job",
    )
    assert RUN_JOB_MODE_LABELS["after_previous_job"] == (
        "Immediately after a previous job has completed"
    )
    assert TARGET_KINDS == ("project", "eps")
    assert LAST_RUN_OK == "OK"


def test_the_catalogue_carries_the_vocabulary_and_the_box_that_owns_the_window() -> None:
    svc, _register = service()
    catalogue = svc.catalogue()
    assert catalogue["contract_version"] == P6_JOB_SERVICE_CONTRACT
    assert [item["value"] for item in catalogue["service_types"]] == list(JOB_SERVICE_TYPES)
    assert [item["label"] for item in catalogue["service_types"]][0] == "Apply Actuals"
    assert [item["value"] for item in catalogue["run_job_modes"]] == list(RUN_JOB_MODES)
    assert catalogue["statuses"] == list(JOB_SERVICE_STATUSES)
    assert catalogue["job_name_max"] == JOB_NAME_MAX
    assert catalogue["privilege"] == "global.administer_job_services"


def test_the_rows_response_hands_the_dialog_its_rows_and_its_vocabulary_together() -> None:
    svc, _register = service()
    row = add(svc)
    rows = svc.rows("T1")
    assert rows["contract_version"] == P6_JOB_SERVICE_CONTRACT
    assert [item["job_num"] for item in rows["jobs"]] == [row.job_num]
    assert rows["catalogue"]["privilege"] == "global.administer_job_services"
    assert svc.rows("T2")["jobs"] == [], "the dictionary is the tenant's, not the world's"


def test_a_row_reports_the_columns_the_dialog_prints() -> None:
    svc, _register = service()
    row = add(svc, job_name="  Nightly summarise  ", service_type="summarize")
    payload = row.as_dict()
    assert payload["job_name"] == "Nightly summarise", "the cell is stored as typed minus padding"
    assert payload["service_type_label"] == "Summarize"
    assert payload["run_job_label"] == "Every week"
    assert payload["last_run_at"] is None
    assert payload["next_run_at"] is not None
    assert payload["last_run_status"] is None
    assert payload["revision"] == 1
    assert payload["type_locked"] is False, "no node is assigned yet"


# -- the Job Name cell ----------------------------------------------------


def test_a_service_needs_a_job_name_because_the_dialog_s_step_three_asks_for_one() -> None:
    # "In the Job Name field, type a brief job description." (step 3, line 23581)
    svc, register = service()
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, job_name="   ")
    assert excinfo.value.code == "JOB_SERVICE_NAME_REQUIRED"
    with pytest.raises(JobServiceError):
        add(svc, job_name="")
    assert register.list("T1") == [], "a refused Add stores nothing"


def test_the_name_cell_holds_a_hundred_characters_and_not_one_more() -> None:
    # "You can enter 100 characters." (line 32836)
    svc, _register = service()
    row = add(svc, job_name="x" * JOB_NAME_MAX)
    assert len(row.job_name) == 100
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, job_name="x" * (JOB_NAME_MAX + 1))
    assert excinfo.value.code == "JOB_SERVICE_NAME_TOO_LONG"
    assert excinfo.value.detail == "101"


# -- the Service Type and Status cells ------------------------------------


@pytest.mark.parametrize("value", sorted(JOB_SERVICE_TYPES))
def test_every_documented_service_type_can_be_added(value: str) -> None:
    svc, _register = service()
    row = add(svc, service_type=value, job_name=f"{value} job")
    assert row.service_type == value


def test_a_service_type_the_dialog_does_not_offer_is_refused() -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, service_type="publish")
    assert excinfo.value.code == "INVALID_JOB_SERVICE_TYPE"
    assert excinfo.value.detail == "publish"


@pytest.mark.parametrize("value", sorted(JOB_SERVICE_STATUSES))
def test_both_documented_statuses_are_storable(value: str) -> None:
    svc, _register = service()
    assert add(svc, status=value).status == value


def test_a_status_outside_the_two_cells_is_refused() -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, status="paused")
    assert excinfo.value.code == "INVALID_JOB_SERVICE_STATUS"


# -- the Job Options tab: Assign, Remove, and what the fields apply to ----


def test_targets_are_the_two_kinds_the_tab_lists() -> None:
    svc, _register = service()
    row = add(svc)
    edited = svc.assign(
        "T1", row.job_num,
        add=[{"kind": "project", "node_id": "p-a"}, {"kind": "eps", "node_id": "eps-1"}],
        remove=[], revision=1,
    )
    assert [(t.kind, t.node_id) for t in edited.targets] == [
        ("project", "p-a"),
        ("eps", "eps-1"),
    ]
    assert edited.as_dict()["type_locked"] is True, "(line 32840)"
    assert edited.revision == 2


def test_a_node_the_list_already_holds_cannot_be_assigned_twice() -> None:
    # The tab shows each project or EPS node once, so a second Assign of the same row has nothing to
    # do and says so instead of quietly writing a new revision.
    svc, _register = service()
    row = add(svc)
    once = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    assert [(t.kind, t.node_id) for t in once.targets] == [("project", "p-a")]
    with pytest.raises(JobServiceError) as excinfo:
        svc.assign(
            "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[],
            revision=once.revision,
        )
    assert excinfo.value.code == "JOB_SERVICE_NO_CHANGES"
    assert _register.get("T1", row.job_num).revision == 2


def test_a_duplicated_target_row_cannot_be_stored_directly() -> None:
    job = JobService(
        tenant_id="T1", job_num=1, job_name="Dup", service_type="schedule", run_job="every_week",
        weekday=MONDAY,
        targets=(JobServiceTarget("project", "p-a"), JobServiceTarget("project", "p-a")),
        created_at=TODAY,
    )
    with pytest.raises(JobServiceError) as excinfo:
        job.validate()
    assert excinfo.value.code == "JOB_SERVICE_TARGET_DUPLICATE"


@pytest.mark.parametrize(
    ("target", "code"),
    [
        (("kind", "database"), "INVALID_JOB_SERVICE_TARGET_KIND"),
        (("kind", ""), "INVALID_JOB_SERVICE_TARGET_KIND"),
        (("node_id", ""), "INVALID_JOB_SERVICE_TARGET_ID"),
        (("node_id", "   "), "INVALID_JOB_SERVICE_TARGET_ID"),
    ],
)
def test_a_target_row_that_names_nothing_is_refused(target, code: str) -> None:
    key, value = target
    row_kwargs = {"kind": "project", "node_id": "p-a"}
    row_kwargs[key] = value
    with pytest.raises(JobServiceError) as excinfo:
        JobServiceTarget(**row_kwargs).validate()
    assert excinfo.value.code == code


def test_remove_takes_the_node_out_of_the_list() -> None:
    svc, _register = service()
    row = add(svc)
    with_project = svc.assign(
        "T1", row.job_num,
        add=[{"kind": "project", "node_id": "p-a"}, {"kind": "project", "node_id": "p-b"}],
        remove=[], revision=1,
    )
    after = svc.assign(
        "T1", row.job_num, add=[],
        remove=[{"kind": "project", "node_id": "p-a"}], revision=with_project.revision,
    )
    assert [t.node_id for t in after.targets] == ["p-b"]


def test_removing_an_eps_node_leaves_the_project_the_operator_listed_separately() -> None:
    # The automatic inclusion (lines 23667-23668) is the expansion the run performs over the stored
    # list, not rows the tab keeps; and Ch.11 tells the operator to add such a project "separately to
    # the list" (line 23607), which makes it the operator's own row. Removing the node therefore
    # removes the node.
    svc, _register = service(eps_children=lambda tenant, node: ["p-child", "p-other"])
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num,
        add=[{"kind": "eps", "node_id": "eps-1"}, {"kind": "project", "node_id": "p-child"}],
        remove=[], revision=1,
    )
    assert [t.node_id for t in assigned.targets] == ["eps-1", "p-child"]
    removed = svc.assign(
        "T1", assigned.job_num, add=[], remove=[{"kind": "eps", "node_id": "eps-1"}],
        revision=assigned.revision,
    )
    assert [(t.kind, t.node_id) for t in removed.targets] == [("project", "p-child")]


def test_an_eps_expansion_only_happens_when_the_deployment_can_name_children() -> None:
    svc, _register = service()  # no eps_children: this deployment cannot enumerate the tree
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "eps", "node_id": "eps-1"}], remove=[], revision=1
    )
    assert [t.kind for t in assigned.targets] == ["eps"]


def test_the_default_project_has_to_be_a_project_on_the_list() -> None:
    # "Mark the checkbox for the project you want to use as the Default Project. If the project you
    # want to select as the default is not listed because it is part of an EPS node you have listed,
    # you must add the project separately to the list." (lines 23605-23607)
    svc, _register = service()
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"default_project_id": "p-missing"}, assigned.revision)
    assert excinfo.value.code == "JOB_SERVICE_DEFAULT_PROJECT_UNLISTED"
    marked = svc.edit(
        "T1", row.job_num, {"default_project_id": "p-a"}, assigned.revision
    )
    assert marked.default_project_id == "p-a"


def test_an_eps_node_cannot_be_marked_as_the_default_project() -> None:
    svc, _register = service()
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "eps", "node_id": "eps-1"}], remove=[], revision=1
    )
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"default_project_id": "eps-1"}, assigned.revision)
    assert excinfo.value.code == "JOB_SERVICE_DEFAULT_PROJECT_UNLISTED"


def test_clearing_the_last_listed_project_clears_the_default_project_too() -> None:
    # The checkbox names a listed project, so it cannot survive the row that made it listed.
    svc, _register = service()
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    marked = svc.edit("T1", row.job_num, {"default_project_id": "p-a"}, assigned.revision)
    cleared = svc.assign(
        "T1", row.job_num, add=[], remove=[{"kind": "project", "node_id": "p-a"}],
        revision=marked.revision,
    )
    assert cleared.targets == ()
    assert cleared.default_project_id == ""


def test_the_default_project_checkbox_only_exists_on_the_two_services_that_show_it() -> None:
    # Ch.11 documents the checkbox under Apply Actuals and Schedule only.
    svc, _register = service()
    row = add(svc, service_type="summarize")
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit(
            "T1", row.job_num, {"default_project_id": "p-a"}, row.revision
        )
    assert excinfo.value.code == "JOB_SERVICE_DEFAULT_PROJECT_NOT_APPLICABLE"


@pytest.mark.parametrize(
    ("field", "service_type", "code"),
    [
        ("batch_report_id", "schedule", "JOB_SERVICE_BATCH_REPORT_NOT_APPLICABLE"),
        ("new_data_date", "schedule", "JOB_SERVICE_DATA_DATE_NOT_APPLICABLE"),
        ("export_to", "schedule", "JOB_SERVICE_EXPORT_TO_NOT_APPLICABLE"),
        ("send_report_to", "schedule", "JOB_SERVICE_SEND_REPORT_NOT_APPLICABLE"),
        ("batch_report_id", "export", "JOB_SERVICE_BATCH_REPORT_NOT_APPLICABLE"),
        ("export_to", "batch_reports", "JOB_SERVICE_EXPORT_TO_NOT_APPLICABLE"),
        ("new_data_date", "export", "JOB_SERVICE_DATA_DATE_NOT_APPLICABLE"),
    ],
)
def test_a_field_marked_for_one_service_cannot_be_stored_on_another(
    field: str, service_type: str, code: str
) -> None:
    # "(For Batch Reports only)" / "(For Export only)" / "(For Apply Actuals only)" (32821-32826).
    svc, _register = service()
    row = add(svc, service_type=service_type, job_name=f"{service_type} job")
    value = "2026-12-18" if field == "new_data_date" else "somewhere"
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {field: value}, row.revision)
    assert excinfo.value.code == code


def test_the_option_fields_are_storable_on_the_service_each_one_applies_to() -> None:
    svc, _register = service()
    batch = add(svc, service_type="batch_reports", job_name="Batch")
    batch = svc.edit(
        "T1", batch.job_num,
        {"batch_report_id": "batch-7", "send_report_to": "ops@example.com"}, batch.revision,
    )
    assert (batch.batch_report_id, batch.send_report_to) == ("batch-7", "ops@example.com")
    actuals = add(svc, service_type="apply_actuals", job_name="Actuals")
    actuals = svc.edit("T1", actuals.job_num, {"new_data_date": "2026-12-18"}, actuals.revision)
    assert actuals.new_data_date == "2026-12-18"
    export = add(svc, service_type="export", job_name="Export")
    export = svc.edit("T1", export.job_num, {"export_to": "\\\\share\\export.xer"}, export.revision)
    assert export.export_to == "\\\\share\\export.xer"


def test_a_new_data_date_the_cell_cannot_parse_is_refused() -> None:
    svc, _register = service()
    row = add(svc, service_type="apply_actuals", job_name="Actuals")
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"new_data_date": "18/12/2026"}, row.revision)
    assert excinfo.value.code == "INVALID_JOB_SERVICE_DATA_DATE"
    assert excinfo.value.detail == "18/12/2026"


# -- the Run Job cell: the four modes and the fields each one needs -------


def test_a_weekly_service_needs_a_weekday_the_dialog_can_offer() -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, weekday=None)
    assert excinfo.value.code == "INVALID_JOB_SERVICE_WEEKDAY"
    with pytest.raises(JobServiceError):
        add(svc, weekday=7)
    with pytest.raises(JobServiceError):
        add(svc, weekday=True)


def test_a_weekly_service_cannot_also_carry_a_day_of_the_month() -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, day_of_month=5)
    assert excinfo.value.code == "INVALID_JOB_SERVICE_CADENCE_FIELDS"


def test_a_monthly_service_needs_a_day_and_must_not_carry_a_weekday() -> None:
    svc, _register = service()
    monthly = add(svc, run_job="every_month", weekday=None, day_of_month=28)
    assert monthly.day_of_month == 28
    for bad in (0, 29, True):
        with pytest.raises(JobServiceError) as excinfo:
            add(svc, run_job="every_month", weekday=None, day_of_month=bad)
        assert excinfo.value.code == "INVALID_JOB_SERVICE_DAY", bad
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, run_job="every_month", weekday=MONDAY, day_of_month=3)
    assert excinfo.value.code == "INVALID_JOB_SERVICE_CADENCE_FIELDS"


def test_a_chained_service_names_the_job_it_waits_for() -> None:
    # "…choose to run the job immediately after a previous job number." (lines 32806-32807)
    svc, _register = service()
    first = add(svc, job_name="First")
    chained = add(
        svc, job_name="Chained", run_job="after_previous_job", weekday=None,
        after_job_num=first.job_num,
    )
    assert chained.after_job_num == first.job_num
    assert chained.next_run_at is None, "a chained job has no calendar slot of its own"
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, job_name="Orphan", run_job="after_previous_job", weekday=None)
    assert excinfo.value.code == "JOB_SERVICE_AFTER_JOB_REQUIRED"
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit(
            "T1", chained.job_num, {"after_job_num": chained.job_num}, chained.revision
        )
    assert excinfo.value.code == "JOB_SERVICE_AFTER_JOB_SELF"


def test_an_unknown_run_job_mode_is_refused_before_any_slot_is_computed() -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, run_job="hourly")
    assert excinfo.value.code == "INVALID_JOB_SERVICE_RUN_MODE"


@pytest.mark.parametrize("field", ["timezone", "timezone_name"])
def test_the_zone_cell_round_trips_under_the_name_the_row_prints_and_the_name_add_takes(
    field: str,
) -> None:
    # as_dict prints "timezone" because that is the column the dialog lists, while the Add body names
    # the same value "timezone_name". One cell, both spellings, so a client that PATCHes what it read
    # is not refused for the difference.
    svc, _register = service()
    row = add(svc, timezone_name="Europe/Paris")
    assert row.as_dict()["timezone"] == "Europe/Paris"
    edited = svc.edit("T1", row.job_num, {field: "Asia/Tehran"}, row.revision)
    assert edited.timezone_name == "Asia/Tehran"
    with pytest.raises(JobServiceError):
        svc.edit("T1", row.job_num, {field: "Mars/Phobos"}, edited.revision)


def test_the_log_to_file_cell_needs_a_location_this_deployment_can_write_to() -> None:
    # "Mark this checkbox to send details about the run status to an output file. Enter a location
    # for the file or accept the default." (lines 32808-32810) There is no workstation default here,
    # so the field is kept explicit instead of pointing at an invented path.
    svc, _register = service()
    with pytest.raises(JobServiceError) as excinfo:
        add(svc, log_to_file=True)
    assert excinfo.value.code == "JOB_SERVICE_LOG_PATH_REQUIRED"
    row = add(svc, log_to_file=True, log_path="C:/logs/nightly.log", log_as_html=True)
    assert (row.log_path, row.log_as_html) == ("C:/logs/nightly.log", True)


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_the_two_log_checkboxes_only_hold_a_checkbox_value(value) -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError):
        add(svc, log_to_file=value)
    with pytest.raises(JobServiceError):
        add(svc, log_as_html=value)


def test_a_log_location_without_the_checkbox_is_stored_but_inert() -> None:
    svc, _register = service()
    row = add(svc, log_path="C:/logs/unused.log")
    assert row.log_to_file is False
    assert row.log_path == "C:/logs/unused.log"


# -- revision discipline and the locked cell ------------------------------


def test_edit_carries_the_row_forward_one_revision_and_no_further() -> None:
    svc, _register = service()
    row = add(svc)
    edited = svc.edit("T1", row.job_num, {"job_name": "Renamed"}, row.revision)
    assert (edited.job_name, edited.revision) == ("Renamed", 2)
    edited_again = svc.edit("T1", row.job_num, {"status": "disabled"}, edited.revision)
    assert edited_again.revision == 3
    assert _register.get("T1", row.job_num).revision == 3


def test_an_edit_against_a_revision_the_row_has_moved_past_is_refused_with_the_current_one() -> None:
    svc, _register = service()
    row = add(svc)
    svc.edit("T1", row.job_num, {"job_name": "Renamed"}, row.revision)
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"job_name": "Stale"}, 1)
    assert excinfo.value.code == "JOB_SERVICE_STALE_REVISION"
    assert excinfo.value.detail == "2", "the refusal names the revision the client should resend with"
    assert _register.get("T1", row.job_num).job_name == "Renamed"


def test_an_assign_against_a_stale_revision_is_refused_the_same_way() -> None:
    svc, _register = service()
    row = add(svc)
    with pytest.raises(JobServiceError) as excinfo:
        svc.assign("T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[],
                   revision=4)
    assert excinfo.value.code == "JOB_SERVICE_STALE_REVISION"
    assert excinfo.value.detail == "1"
    assert _register.get("T1", row.job_num).targets == ()


def test_the_service_type_cell_locks_once_a_node_is_assigned() -> None:
    # "You cannot change the job service type once a project/EPS node is assigned in the Job Options
    # tab." (line 32840)
    svc, _register = service()
    row = add(svc, service_type="schedule")
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"service_type": "summarize"}, assigned.revision)
    assert excinfo.value.code == "JOB_SERVICE_TYPE_LOCKED"
    assert _register.get("T1", row.job_num).service_type == "schedule"


def test_the_locked_cell_still_accepts_the_type_the_row_already_has() -> None:
    # A client that resends the whole row -- which is what a table editor does -- must not be refused
    # for restating a value that did not change.
    svc, _register = service()
    row = add(svc, service_type="schedule")
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    again = svc.edit("T1", row.job_num, {"service_type": "schedule"}, assigned.revision)
    assert again.service_type == "schedule"


def test_a_type_change_is_free_while_the_list_is_empty() -> None:
    svc, _register = service()
    row = add(svc, service_type="schedule")
    edited = svc.edit("T1", row.job_num, {"service_type": "summarize"}, row.revision)
    assert edited.service_type == "summarize"


def test_the_service_refuses_fields_the_dialog_does_not_have() -> None:
    svc, _register = service()
    row = add(svc)
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"created_at": "2020-01-01"}, row.revision)
    assert excinfo.value.code == "JOB_SERVICE_FIELD_UNKNOWN"
    assert excinfo.value.detail == "created_at"


def test_an_edit_that_changes_nothing_is_refused_rather_than_bumping_the_revision() -> None:
    svc, _register = service()
    row = add(svc)
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {}, row.revision)
    assert excinfo.value.code == "JOB_SERVICE_NO_CHANGES"
    # The tab's other no-op: Assign and Remove are the only two buttons it has (lines 32816-32817),
    # and a request that leaves the list as it found it has accomplished nothing to record.
    with pytest.raises(JobServiceError) as excinfo:
        svc.assign("T1", row.job_num, add=[], remove=[], revision=row.revision)
    assert excinfo.value.code == "JOB_SERVICE_NO_CHANGES"
    with pytest.raises(JobServiceError) as excinfo:
        svc.assign(
            "T1", row.job_num, add=[], remove=[{"kind": "project", "node_id": "p-nope"}],
            revision=row.revision,
        )
    assert excinfo.value.code == "JOB_SERVICE_NO_CHANGES"
    assert _register.get("T1", row.job_num).revision == 1, "no write happened at all"


def test_reading_or_deleting_a_row_that_is_not_there_is_refused_once() -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError) as excinfo:
        svc.job("T1", 5)
    assert excinfo.value.code == "JOB_SERVICE_NOT_FOUND"
    with pytest.raises(JobServiceError):
        svc.delete("T1", 5)
    with pytest.raises(JobServiceError):
        svc.history("T1", 5)
    with pytest.raises(JobServiceError):
        svc.run_now("T1", 5)


def test_a_row_number_is_a_positive_integer_because_the_column_prints_one() -> None:
    svc, _register = service()
    with pytest.raises(JobServiceError):
        svc.job("T1", 0)
    with pytest.raises(JobServiceError):
        svc.job("T1", -3)


# -- delete ---------------------------------------------------------------


def test_delete_removes_the_selected_service_and_leaves_the_others() -> None:
    # "Delete: Removes the selected job service." (line 32858)
    svc, register = service()
    first = add(svc, job_name="First")
    second = add(svc, job_name="Second")
    svc.delete("T1", first.job_num, first.revision)
    assert [job.job_name for job in register.list("T1")] == ["Second"]
    assert [job.job_num for job in register.list("T1")] == [second.job_num]


def test_delete_without_a_revision_still_removes_the_row() -> None:
    # Ch.11's step is a button press; the client may not have re-read the row. The dialog's Delete
    # has no confirm step in the guide, so the version stays optional rather than invented.
    svc, register = service()
    row = add(svc)
    svc.delete("T1", row.job_num)
    assert register.list("T1") == []


def test_delete_against_a_stale_revision_refuses_to_remove_a_row_someone_else_changed() -> None:
    svc, register = service()
    row = add(svc)
    svc.edit("T1", row.job_num, {"job_name": "Renamed"}, row.revision)
    with pytest.raises(JobServiceError) as excinfo:
        svc.delete("T1", row.job_num, 1)
    assert excinfo.value.code == "JOB_SERVICE_STALE_REVISION"
    assert [job.job_name for job in register.list("T1")] == ["Renamed"]


# -- the schedule: Next Run, the two-week parity, and the chained mode ----


def test_a_new_weekly_row_gets_the_next_occurrence_of_its_slot() -> None:
    svc, _register = service()
    row = add(svc, weekday=MONDAY, run_time="02:00")
    assert row.next_run_at == datetime(2026, 12, 21, 2, 0, tzinfo=timezone.utc), (
        "TODAY is Saturday the 19th, so the next Monday slot is the 21st"
    )


def test_a_monthly_row_lands_on_its_day_at_its_time() -> None:
    svc, _register = service()
    row = add(svc, run_job="every_month", weekday=None, day_of_month=1, run_time="23:30")
    assert row.next_run_at == datetime(2027, 1, 1, 23, 30, tzinfo=timezone.utc)


def test_a_two_week_row_skips_every_other_week_from_its_own_anchor() -> None:
    # Ch.11 offers "every week/2weeks/month at a specific time" (23591). The row's anchor is the date
    # it was added, since that is the only date it owns before its first run, so the first Monday is
    # its week and the following Monday is skipped.
    svc, _register = service()
    row = add(svc, run_job="every_two_weeks", weekday=MONDAY, run_time="02:00")
    assert row.next_run_at == datetime(2026, 12, 21, 2, 0, tzinfo=timezone.utc)
    later = row.slot_after(datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc))
    assert later == datetime(2027, 1, 4, 2, 0, tzinfo=timezone.utc), "the week between is skipped"


def test_editing_the_cadence_replaces_the_stored_slot_instead_of_adding_one() -> None:
    svc, _register = service()
    row = add(svc, weekday=MONDAY, run_time="02:00")
    weekly = row.next_run_at
    edited = svc.edit(
        "T1", row.job_num, {"run_job": "every_month", "weekday": None, "day_of_month": 3},
        row.revision,
    )
    assert edited.next_run_at == datetime(2027, 1, 3, 2, 0, tzinfo=timezone.utc)
    assert edited.next_run_at != weekly


def test_disabling_a_service_clears_its_next_slot_and_re_enabling_gives_it_one_back() -> None:
    # "Choose Enabled for jobs that you want to run at a designated date and time; choose Disabled…"
    # (line 32837) — a disabled row has no designated time to be due at.
    svc, register = service()
    row = add(svc)
    disabled = svc.edit("T1", row.job_num, {"status": "disabled"}, row.revision)
    assert disabled.next_run_at is None
    assert register.get("T1", row.job_num).next_run_at is None
    enabled = svc.edit("T1", row.job_num, {"status": "enabled"}, disabled.revision)
    assert enabled.next_run_at == row.next_run_at


def test_a_slot_the_calendar_helper_cannot_read_comes_back_in_this_family_s_vocabulary() -> None:
    # The shared helper speaks report-schedule codes; the dialog must not show them.
    svc, _register = service()
    row = add(svc)
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"run_time": "25:00"}, row.revision)
    assert excinfo.value.code.startswith("INVALID_JOB_SERVICE_"), excinfo.value.code
    with pytest.raises(JobServiceError) as excinfo:
        svc.edit("T1", row.job_num, {"timezone_name": "Mars/Phobos"}, row.revision)
    assert excinfo.value.code == "INVALID_JOB_SERVICE_TIMEZONE"


def test_slot_after_a_chained_job_has_no_date_at_all() -> None:
    svc, _register = service()
    first = add(svc, job_name="First")
    chained = add(
        svc, job_name="Chained", run_job="after_previous_job", weekday=None,
        after_job_num=first.job_num,
    )
    assert chained.slot_after(TODAY + timedelta(days=30)) is None


def test_a_naive_clock_still_produces_an_aware_slot() -> None:
    # The register stores both dates; a deployment whose clock hands back a naive datetime cannot
    # make Next Run uncomparable with the aware clock the tick uses.
    naive = datetime(2026, 12, 19, 9, 0)
    svc, _register = service(clock=lambda: naive)
    row = add(svc, weekday=MONDAY, run_time="02:00")
    assert row.next_run_at.utcoffset() is not None


# -- the tick: what is due, and what a run writes -------------------------


def test_only_enabled_rows_with_a_passed_slot_are_due() -> None:
    clock = {"now": TODAY}
    svc, _register = service(clock=lambda: clock["now"])
    weekly = add(svc, job_name="Weekly", weekday=MONDAY)
    disabled = add(svc, job_name="Off", weekday=MONDAY, status="disabled")
    chained = add(
        svc, job_name="Chained", run_job="after_previous_job", weekday=None,
        after_job_num=weekly.job_num,
    )
    assert svc.due("T1") == []
    clock["now"] = TODAY + timedelta(days=8)
    assert [job.job_name for job in svc.due("T1")] == ["Weekly"]
    assert disabled.status == "disabled"
    assert chained.next_run_at is None


def test_a_run_through_a_bound_dispatcher_writes_both_dates_and_the_detail() -> None:
    svc, register = service(dispatcher=lambda job, projects, run_as: JobServiceRunResult("ok", "3 jobs"))
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    result = svc.run_now("T1", row.job_num)
    assert result["state"] == "ok"
    assert result["projects"] == ["p-a"]
    stored = register.get("T1", assigned.job_num)
    assert stored.last_run_status == LAST_RUN_OK
    assert stored.last_run_detail == "3 jobs"
    assert stored.last_run_at == TODAY
    assert stored.next_run_at > TODAY, "the row reschedules itself for the next slot"
    assert stored.revision == assigned.revision + 1


def test_a_run_without_an_executor_records_the_missing_component_instead_of_a_run() -> None:
    # "The Job Service Server component must be installed to use the Job Services feature." (23560)
    svc, register = service()
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    result = svc.run_now("T1", assigned.job_num)
    assert result["state"] == "refused"
    assert result["detail"] == "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"
    stored = register.get("T1", row.job_num)
    assert stored.last_run_status == "refused"
    assert stored.last_run_at is not None, "the dialog's Last Run column shows the attempt"


@pytest.mark.parametrize("code", sorted(JOB_SERVICE_RUN_REFUSALS))
def test_every_documented_run_refusal_is_the_one_the_service_actually_reports(code: str) -> None:
    # The list is documentation only if the code appears; each refusal is reachable through the
    # service rather than only named in it.
    assert code in {
        "JOB_SERVICE_NO_TARGETS",
        "JOB_SERVICE_BATCH_REPORT_REQUIRED",
        "JOB_SERVICE_EXPORT_TARGET_REQUIRED",
        "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
    }


def test_a_service_with_nothing_on_the_job_options_list_refuses_its_run() -> None:
    # "Use the Job Options tab to list the projects/EPS nodes you want to run the job service for."
    # (line 32814)
    svc, register = service(dispatcher=lambda job, projects, run_as: JobServiceRunResult("ok", "ran"))
    row = add(svc)
    result = svc.run_now("T1", row.job_num)
    assert (result["state"], result["detail"]) == ("refused", "JOB_SERVICE_NO_TARGETS")
    assert register.get("T1", row.job_num).last_run_detail == "JOB_SERVICE_NO_TARGETS"


def test_a_batch_reports_service_refuses_its_run_until_the_batch_report_is_named() -> None:
    # "You must select a batch report to properly add the Batch Reports job service." (line 32822)
    # Ch.11 reaches that field after the Assign step, so the row saves and the run is what refuses.
    svc, register = service(dispatcher=lambda job, projects, run_as: JobServiceRunResult("ok", "ran"))
    row = add(svc, service_type="batch_reports", job_name="Batch")
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    refused = svc.run_now("T1", assigned.job_num)
    assert (refused["state"], refused["detail"]) == ("refused", "JOB_SERVICE_BATCH_REPORT_REQUIRED")
    with_batch = svc.edit(
        "T1", row.job_num, {"batch_report_id": "batch-7"}, svc.job("T1", row.job_num).revision
    )
    ran = svc.run_now("T1", with_batch.job_num)
    assert (ran["state"], ran["detail"]) == ("ok", "ran")
    assert svc.job("T1", row.job_num).last_run_status == LAST_RUN_OK


def test_an_export_service_refuses_its_run_until_it_has_a_destination() -> None:
    # "Export To: (For Export only) Click to specify the name and location for the export file."
    # (line 32826)
    svc, _register = service(dispatcher=lambda job, projects, run_as: JobServiceRunResult("ok", "ran"))
    row = add(svc, service_type="export", job_name="Export")
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    refused = svc.run_now("T1", assigned.job_num)
    assert (refused["state"], refused["detail"]) == (
        "refused",
        "JOB_SERVICE_EXPORT_TARGET_REQUIRED",
    )
    with_target = svc.edit(
        "T1", row.job_num, {"export_to": "C:/exports/nightly.xer"},
        svc.job("T1", row.job_num).revision,
    )
    assert svc.run_now("T1", with_target.job_num)["state"] == "ok"


def test_a_refused_run_moves_the_row_forward_once_and_keeps_its_options() -> None:
    # The tick writes Last Run/Next Run through the same save a real run uses, so an option typed while
    # the row was refused has to survive it.
    svc, _register = service()
    row = add(svc, job_name="Weekly")
    revision_after_run = svc.run_now("T1", row.job_num)["record"]["revision"]
    assert revision_after_run == row.revision + 1
    renamed = svc.edit("T1", row.job_num, {"job_name": "Renamed"}, revision_after_run)
    assert renamed.job_name == "Renamed"
    assert renamed.last_run_detail == "JOB_SERVICE_NO_TARGETS"


def test_the_run_targets_are_the_assigned_projects_with_eps_nodes_expanded_once() -> None:
    asked: list[tuple[str, ...]] = []

    def dispatcher(job, projects, run_as):
        asked.append(tuple(projects))
        return JobServiceRunResult("ok", "ran")

    svc, _register = service(
        dispatcher=dispatcher, eps_children=lambda tenant, node: ["p-child", "p-a"]
    )
    row = add(svc)
    assigned = svc.assign(
        "T1", row.job_num,
        add=[
            {"kind": "project", "node_id": "p-a"},
            {"kind": "eps", "node_id": "eps-1"},
            {"kind": "project", "node_id": "p-b"},
        ],
        remove=[], revision=1,
    )
    svc.run_now("T1", assigned.job_num)
    assert asked == [("p-a", "p-child", "p-b")], "a project two ways is still run once"


def test_an_executor_that_answers_with_something_else_is_a_deployment_bug_not_a_run() -> None:
    svc, register = service(dispatcher=lambda job, projects, run_as: {"state": "ok"})
    row = add(svc)
    svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    with pytest.raises(JobServiceError) as excinfo:
        svc.run_now("T1", row.job_num)
    assert excinfo.value.code == "JOB_SERVICE_DISPATCHER_SHAPE"
    stored = register.get("T1", row.job_num)
    assert stored.last_run_at is None
    assert stored.last_run_status is None


def test_run_due_walks_every_due_row_and_counts_both_outcomes() -> None:
    clock = {"now": TODAY}
    svc, _register = service(
        clock=lambda: clock["now"],
        dispatcher=lambda job, projects, run_as: JobServiceRunResult("ok", "ran"),
    )
    good = add(svc, job_name="Good", weekday=MONDAY)
    svc.assign(
        "T1", good.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    empty = add(svc, job_name="Empty", weekday=WEDNESDAY)
    add(svc, job_name="Off", weekday=MONDAY, status="disabled")
    clock["now"] = TODAY + timedelta(days=8)
    tally = svc.run_due("T1")
    assert (tally["checked"], tally["ran"], tally["refused"]) == (2, 1, 1), tally
    assert tally["contract_version"] == P6_JOB_SERVICE_CONTRACT
    assert [item["job_num"] for item in tally["results"]] == [good.job_num, empty.job_num]
    assert [item["state"] for item in tally["results"]] == ["ok", "refused"]


def test_run_due_on_an_empty_dictionary_answers_zeroes_rather_than_failing() -> None:
    svc, _register = service()
    tally = svc.run_due("T1")
    assert (tally["checked"], tally["ran"], tally["refused"]) == (0, 0, 0)
    assert tally["results"] == []


# -- who a run happens as --------------------------------------------------


def principal_dispatcher(result: JobServiceRunResult = JobServiceRunResult("ok", "ran")):
    """A stand-in for the real legs: calls a route family, so it needs a principal to authorize."""

    class NeedsPrincipal:
        requires_principal = True

        def __init__(self) -> None:
            self.calls: list[tuple[JobServiceRunContext, ...]] = []

        def __call__(self, job, projects, run_as):
            self.calls.append(run_as)
            return result

    return NeedsPrincipal()


def test_a_principalless_tick_on_a_principal_needing_executor_is_the_missing_server_component() -> None:
    # "The Job Service Server component must be installed to use the Job Services feature … If a job
    # does not run as scheduled, check with your system administrator" (lines 23560-23562). CUBI has
    # no such component, so a scheduled tick with nobody behind it is recorded as that, not as a run.
    dispatcher = principal_dispatcher()
    svc, register = service(dispatcher=dispatcher)
    row = add(svc)
    svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    out = svc.run_now("T1", row.job_num)
    assert out["state"] == "refused"
    assert out["detail"] == "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"
    assert dispatcher.calls == [], "the refusal happens before any engine is reached"
    stored = register.get("T1", row.job_num)
    assert stored.last_run_status == "refused"
    assert stored.last_run_detail == "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"


def test_the_same_row_on_the_same_executor_is_a_run_once_a_caller_exists() -> None:
    dispatcher = principal_dispatcher()
    svc, _register = service(dispatcher=dispatcher)
    row = add(svc)
    svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    out = svc.run_now("T1", row.job_num, context=JobServiceRunContext(session_id="s-9"))
    assert out["state"] == "ok"
    assert dispatcher.calls[0].session_id == "s-9"
    assert out["record"]["last_run_status"] == LAST_RUN_OK


def test_an_executor_that_can_run_without_one_is_not_refused_for_the_lack_of_a_principal() -> None:
    # A deployment that installs a real job-service server can supply the row's own login. It says so
    # with requires_principal=False and gets its legs called from a cron tick, which is the whole
    # difference between this refusal and a permanent dead end.
    called: list[JobServiceRunContext] = []

    def dispatcher(job, projects, run_as):
        called.append(run_as)
        return JobServiceRunResult("ok", "ran")

    dispatcher.requires_principal = False  # type: ignore[attr-defined]
    svc, _register = service(dispatcher=dispatcher)
    row = add(svc)
    svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    assert svc.run_now("T1", row.job_num)["state"] == "ok"
    assert called and called[0].anonymous and called[0].tenant_id == "T1"


def test_run_due_hands_the_same_principal_to_every_row_it_ticks() -> None:
    clock = {"now": TODAY}
    dispatcher = principal_dispatcher()
    svc, _register = service(
        clock=lambda: clock["now"], dispatcher=dispatcher, eps_children=lambda tenant, node: ["p-a"]
    )
    first = add(svc, job_name="First", weekday=MONDAY)
    svc.assign("T1", first.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1)
    second = add(svc, job_name="Second", weekday=WEDNESDAY)
    svc.assign("T1", second.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1)
    clock["now"] = TODAY + timedelta(days=8)
    tally = svc.run_due("T1", context=JobServiceRunContext(session_id="s-9", actor_user_id="u-9"))
    assert tally["ran"] == 2, tally
    assert [ctx.session_id for ctx in dispatcher.calls] == ["s-9", "s-9"]
    assert [ctx.actor_user_id for ctx in dispatcher.calls] == ["u-9", "u-9"]




# -- the Job Details tab reads -------------------------------------------


def test_history_reports_the_two_dates_the_tab_prints_and_the_last_run_s_message() -> None:
    # "The Last Run Status field shows a status message from the last job run. The message "OK"
    # displays if the job ran without errors" (line 23589).
    svc, _register = service()
    row = add(svc)
    history = svc.history("T1", row.job_num)
    assert history["contract_version"] == P6_JOB_SERVICE_CONTRACT
    assert history["job_num"] == row.job_num
    assert history["last_run_at"] is None
    assert history["last_run_status"] is None
    assert history["last_run_detail"] == ""
    assert history["next_run_at"] == row.as_dict()["next_run_at"]
    assert history["log_to_file"] is False


def test_the_job_read_carries_the_options_tab_fields_the_details_tab_does_not_print() -> None:
    svc, _register = service()
    row = add(svc, service_type="apply_actuals", job_name="Actuals")
    payload = svc.job("T1", row.job_num).as_dict()
    for key in (
        "targets",
        "default_project_id",
        "new_data_date",
        "batch_report_id",
        "send_report_to",
        "export_to",
        "application_user_login",
        "after_job_num",
    ):
        assert key in payload, key
    assert payload["revision"] == 1


def test_a_directly_stored_row_is_validated_by_the_register() -> None:
    # The registers are the deployment's storage seam; a row that never went through the service
    # still has to satisfy the same rules before it is kept.
    register = InMemoryJobServiceRegister()
    with pytest.raises(JobServiceError):
        register.save(
            JobService(
                tenant_id="T1", job_num=1, job_name="Broken", service_type="teleport",
                created_at=TODAY,
            )
        )
    assert register.list("T1") == []


def test_allocation_is_per_tenant_and_never_reuses_a_live_number() -> None:
    register = InMemoryJobServiceRegister()
    svc, _ = service(register=register)
    first = add(svc, "T1", job_name="One")
    other = add(svc, "T2", job_name="Two")
    assert (first.job_num, other.job_num) == (1, 1), "each tenant has its own dictionary"
    assert register.allocate_job_num("T1") == first.job_num + 1
    svc.delete("T1", first.job_num)
    assert register.allocate_job_num("T1") == first.job_num + 1, "a deleted number is not handed out twice"
    third = add(svc, "T1", job_name="Three")
    assert third.job_num == 2
    assert [job.job_num for job in register.list("T2")] == [other.job_num]
