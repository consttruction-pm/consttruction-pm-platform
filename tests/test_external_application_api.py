"""The external-application service: two privilege boxes, one menu, and no spawned process.

Help v26 Ch. 14 gives the dictionary two owners, quoted in the corpus at 26202-26204 and
26415-26417: a global "Administer Global External Applications" box over the tenant-wide entries
and a project "Administer Project External Applications" box over the rows of one project. This
file pins that split at the boundary where it is decided -- which entitlement key a write asks
for, and what happens when the profile does not hold it -- together with Ch. 11's menu rules:

* ``<VisibleInMenu>N</VisibleInMenu>`` (23092) keeps an entry off the menu entirely;
* ``<EnableIfNoProjects>N</EnableIfNoProjects>`` (23048) and the ``$PROJECT_CODES`` /
  ``$PROJECT_IDS`` note (23089-23091) grey a row out when nothing is open;
* a resolved launch is a *payload*, not a process: ``execution`` is ``not_performed`` until the
  owner settles decision D1, and the unit says so in the response rather than in a comment.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.external_application_api import (
    GLOBAL_PRIVILEGE,
    PROJECT_PRIVILEGE,
    ExternalApplicationAPI,
    ExternalApplicationLaunchContext,
    ExternalApplicationService,
    record_from_payload,
)
from construction_pm.external_application_persistence import (
    GLOBAL_SCOPE,
    PROJECT_SCOPE,
    ExternalApplicationRecord,
    SQLiteExternalApplicationStore,
)

NOW = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)


def context(*, roles=frozenset({"planner"}), project_id="p1", user_id="u1", tenant_id="t1"):
    return AuthorizationContext(
        tenant_id=tenant_id, project_id=project_id, user_id=user_id, roles=roles
    )


def record(**changes: object) -> ExternalApplicationRecord:
    values: dict[str, object] = {
        "tenant_id": "t1",
        "scope": GLOBAL_SCOPE,
        "project_id": "",
        "entry_name": "Calculator",
        "menu_name": "Calculator",
        "api_application": "N",
        "application": r"C:\windows\system32\calc.exe",
        "enable_if_no_projects": "Y",
        "parameters": "",
        "visible_in_menu": "Y",
        "working_dir": r"C:\windows\system32",
    }
    values.update(changes)
    return ExternalApplicationRecord(**values)  # type: ignore[arg-type]


class Grants:
    """Records the entitlement key each write asks for; answers per key."""

    def __init__(self, allowed: set[str] | None = None) -> None:
        self.allowed = allowed if allowed is not None else {GLOBAL_PRIVILEGE, PROJECT_PRIVILEGE}
        self.calls: list[str] = []

    def __call__(self, ctx: AuthorizationContext, key: str) -> bool:
        self.calls.append(key)
        return key in self.allowed


_MISSING = object()


def build(
    roles=frozenset({"planner"}),
    *,
    store: SQLiteExternalApplicationStore | None = None,
    grants=_MISSING,
):
    store = store or SQLiteExternalApplicationStore(sqlite3.connect(":memory:"))
    store.initialize()
    # ``grants=None`` is a real composition (a deployment without the profile service), so the
    # default has to be distinguishable from it.
    granted = Grants() if grants is _MISSING else grants
    service = ExternalApplicationService(
        store,
        default_project_policy(),
        SQLiteTransactionManager(store.connection),
        privilege_granted=granted,
    )
    return store, service, ExternalApplicationAPI(service)


def launch(**changes: object) -> ExternalApplicationLaunchContext:
    values: dict[str, object] = {
        "user_id": "u1",
        "open_project_ids": ("p1", "p2"),
        "selected_project_id": "p1",
        "selected_baseline_id": "B-1",
        "project_codes": {"p1": ["PRJ-01"], "p2": ["PRJ-02"]},
        "language": "en",
        "country": "US",
    }
    values.update(changes)
    return ExternalApplicationLaunchContext(**values)  # type: ignore[arg-type]


def test_a_write_needs_both_the_project_permission_and_the_scope_box() -> None:
    store, service, _ = build()
    created = service.create(
        record(),
        context=context(),
        idempotency_key="k-1",
        actor_id="u1",
        occurred_at=NOW,
    )
    assert created.revision == 1

    # a viewer holds neither, and the permission answer comes first
    store2, viewer_only, _ = build(frozenset({"viewer"}))
    with pytest.raises(PermissionError, match="EXTERNAL_APPLICATION_PERMISSION_DENIED"):
        viewer_only.create(
            record(),
            context=context(roles=frozenset({"viewer"})),
            idempotency_key="k-1",
            actor_id="u1",
            occurred_at=NOW,
        )
    assert store2.list("t1", GLOBAL_SCOPE, "") == ()

    # a planner who writes but does not hold the box is refused, and nothing half-writes
    grants = Grants({PROJECT_PRIVILEGE})
    store3, service3, _ = build(grants=grants)
    with pytest.raises(PermissionError, match="EXTERNAL_APPLICATION_PRIVILEGE_DENIED"):
        service3.create(
            record(),
            context=context(),
            idempotency_key="k-1",
            actor_id="u1",
            occurred_at=NOW,
        )
    assert store3.list("t1", GLOBAL_SCOPE, "") == ()
    assert grants.calls == [GLOBAL_PRIVILEGE], grants.calls


def test_the_global_and_project_boxes_are_asked_for_by_scope() -> None:
    grants = Grants()
    _, service, _ = build(grants=grants)
    service.create(
        record(scope=GLOBAL_SCOPE),
        context=context(),
        idempotency_key="k-1",
        actor_id="u1",
        occurred_at=NOW,
    )
    service.create(
        record(entry_name="Scheduler", scope=PROJECT_SCOPE, project_id="p1"),
        context=context(),
        idempotency_key="k-2",
        actor_id="u1",
        occurred_at=NOW,
    )
    assert grants.calls == [GLOBAL_PRIVILEGE, PROJECT_PRIVILEGE], grants.calls
    assert service.privilege_key(GLOBAL_SCOPE) == GLOBAL_PRIVILEGE
    assert service.privilege_key(PROJECT_SCOPE) == PROJECT_PRIVILEGE


def test_a_deployment_without_the_profile_hook_leaves_entitlement_to_the_route_matrix() -> None:
    _, service, api = build(grants=None)
    created = service.create(
        record(), context=context(), idempotency_key="k-1", actor_id="u1", occurred_at=NOW
    )
    assert created.revision == 1
    assert api.read(
        tenant_id="t1", scope=GLOBAL_SCOPE, project_id="", entry_name="Calculator", context=context()
    )["entry_name"] == "Calculator"


def test_actor_tenant_and_scope_are_checked_before_the_store_is_touched() -> None:
    store, service, api = build()
    with pytest.raises(PermissionError, match="EXTERNAL_APPLICATION_ACTOR_MISMATCH"):
        service.create(
            record(), context=context(), idempotency_key="k-1", actor_id="someone-else", occurred_at=NOW
        )
    with pytest.raises(PermissionError, match="EXTERNAL_APPLICATION_CROSS_TENANT"):
        service.list(
            tenant_id="t2", scope=GLOBAL_SCOPE, project_id="", context=context()
        )
    with pytest.raises(PermissionError, match="EXTERNAL_APPLICATION_CROSS_SCOPE"):
        service.list(
            tenant_id="t1",
            scope=PROJECT_SCOPE,
            project_id="p2",
            context=context(project_id="p1"),
        )
    assert store.list("t1", GLOBAL_SCOPE, "") == ()
    # and the facade turns them into the same error DTO shape the register uses everywhere
    denied = api.list(tenant_id="t2", scope=GLOBAL_SCOPE, project_id="", context=context())
    assert denied["category"] == "authorization", denied
    assert denied["code"] == "EXTERNAL_APPLICATION_CROSS_TENANT"
    assert denied["contract_version"] == "1.0"
    assert set(denied) == {
        "contract_version",
        "category",
        "code",
        "message",
        "retryable",
    }


def test_revision_conflict_and_missing_entry_come_back_as_conflict_and_validation() -> None:
    _, _, api = build()
    created = api.create(
        record(), context=context(), idempotency_key="k-1", actor_id="u1", occurred_at=NOW
    )
    assert created["revision"] == 1
    assert created["scope"] == GLOBAL_SCOPE
    assert created["working_dir"] == r"C:\windows\system32"

    stale = api.update(
        record(menu_name="Stale"),
        expected_revision=7,
        context=context(),
        actor_id="u1",
        occurred_at=NOW,
    )
    assert stale["category"] == "conflict", stale
    assert stale["code"] == "EXTERNAL_APPLICATION_REVISION_CONFLICT"
    assert stale["retryable"] is False

    missing = api.read(
        tenant_id="t1", scope=GLOBAL_SCOPE, project_id="", entry_name="nope", context=context()
    )
    assert missing["code"] == "EXTERNAL_APPLICATION_NOT_FOUND", missing


def test_delete_reports_the_row_it_destroyed_so_the_route_and_service_agree_on_one_scope() -> None:
    store, service, _ = build()
    service.create(
        record(entry_name="Scoped", scope=PROJECT_SCOPE, project_id="p1"),
        context=context(),
        idempotency_key="k-1",
        actor_id="u1",
        occurred_at=NOW,
    )
    answer = service.delete(
        tenant_id="t1",
        scope=PROJECT_SCOPE,
        project_id="p1",
        entry_name="Scoped",
        expected_revision=1,
        context=context(),
        actor_id="u1",
        occurred_at=NOW,
    )
    assert answer["deleted"] is True
    assert answer["scope"] == PROJECT_SCOPE
    assert answer["revision"] == 1
    assert store.list("t1", PROJECT_SCOPE, "p1") == ()
    # deleting again is a not-found, not a silent success
    again = ExternalApplicationAPI(service).delete(
        tenant_id="t1",
        scope=PROJECT_SCOPE,
        project_id="p1",
        entry_name="Scoped",
        expected_revision=1,
        context=context(),
        actor_id="u1",
        occurred_at=NOW,
    )
    assert again["code"] == "EXTERNAL_APPLICATION_NOT_FOUND", again


def test_the_menu_lists_global_then_project_and_carries_helps_two_disabling_rules() -> None:
    store, service, _ = build()
    service.create(
        record(entry_name="Global"),
        context=context(),
        idempotency_key="k-1",
        actor_id="u1",
        occurred_at=NOW,
    )
    service.create(
        record(entry_name="Hidden", visible_in_menu="N", sort_order=0),
        context=context(),
        idempotency_key="k-2",
        actor_id="u1",
        occurred_at=NOW,
    )
    service.create(
        record(
            entry_name="NeedsProject",
            enable_if_no_projects="N",
            sort_order=1,
        ),
        context=context(),
        idempotency_key="k-3",
        actor_id="u1",
        occurred_at=NOW,
    )
    service.create(
        record(
            entry_name="Scoped",
            scope=PROJECT_SCOPE,
            project_id="p1",
            parameters="$PROJECT_IDS",
        ),
        context=context(),
        idempotency_key="k-4",
        actor_id="u1",
        occurred_at=NOW,
    )

    items = service.menu(
        tenant_id="t1", project_id="p1", context=context(), launch=launch(open_project_ids=())
    )
    # VisibleInMenu=N is absent, the global half comes first, and the project half follows
    assert [item["entry_name"] for item in items] == ["Global", "NeedsProject", "Scoped"]
    assert [item["scope"] for item in items] == [GLOBAL_SCOPE, GLOBAL_SCOPE, PROJECT_SCOPE]
    assert items[0]["enabled"] is True
    # 23048: EnableIfNoProjects=N with nothing open
    assert items[1]["enabled"] is False
    assert items[1]["disabled_reason"] == "EXTERNAL_APPLICATION_NO_OPEN_PROJECT"
    # 23089-23091: a project-bound parameter disables the row even though EnableIfNoProjects=Y
    assert items[2]["enabled"] is False
    assert items[2]["disabled_reason"] == "EXTERNAL_APPLICATION_NO_OPEN_PROJECT"

    with_open = service.menu(
        tenant_id="t1", project_id="p1", context=context(), launch=launch()
    )
    assert [item["enabled"] for item in with_open] == [True, True, True]
    assert all(item["label_en"] for item in with_open)
    assert with_open[2]["api_application"] is False

    # a viewer still reads the menu; a foreign project window does not get its rows
    viewer_items = service.menu(
        tenant_id="t1",
        project_id="p1",
        context=context(roles=frozenset({"viewer"})),
        launch=launch(),
    )
    assert [item["entry_name"] for item in viewer_items] == ["Global", "NeedsProject", "Scoped"]
    assert service.menu(
        tenant_id="t1", project_id="", context=context(), launch=launch()
    )[0]["scope"] == GLOBAL_SCOPE


def test_resolve_substitutes_the_selection_withholds_secrets_and_starts_nothing() -> None:
    store, service, _ = build()
    service.create(
        record(
            parameters='$USER; /ids=$PROJECT_IDS /codes="$PROJECT_CODES" /lang=$LANGUAGE '
            "/country=$COUNTRY /app=$APPNAME /from=$CALLING_APP /spool=$TEMPDIR "
            '/password="$ENC_PASSWORD"',
        ),
        context=context(),
        idempotency_key="k-1",
        actor_id="u1",
        occurred_at=NOW,
    )
    resolved = service.resolve(
        tenant_id="t1",
        scope=GLOBAL_SCOPE,
        project_id="",
        entry_name="Calculator",
        context=context(),
        launch=launch(),
    )
    assert resolved["application"] == r"C:\windows\system32\calc.exe"
    assert resolved["working_dir"] == r"C:\windows\system32"
    assert resolved["substituted"]["$USER"] == "u1"
    assert resolved["substituted"]["$PROJECT_IDS"] == "p1,p2"
    assert resolved["substituted"]["$PROJECT_CODES"] == "p1=PRJ-01,p2=PRJ-02"
    assert resolved["substituted"]["$APPNAME"] == "CUBI Engineering"
    assert "$ENC_PASSWORD" not in resolved["substituted"]
    assert resolved["withheld"] == ["$ENC_PASSWORD"]
    # $TEMPDIR is a workstation path this register has no authority to invent
    assert resolved["unresolved"] == ["$TEMPDIR"]
    assert "$TEMPDIR" in resolved["resolved_parameters"]
    assert "$ENC_PASSWORD" in resolved["resolved_parameters"]
    assert "p1,p2" in resolved["resolved_parameters"]
    assert resolved["revision"] == 1
    # the whole point of D1: the payload is delivered, the process is not started
    assert resolved["execution"] == "not_performed"
    assert resolved["execution_reason"] == "EXTERNAL_APPLICATION_SPAWN_IS_OWNER_DECISION_D1"
    assert store.list("t1", GLOBAL_SCOPE, "") == store.list("t1", GLOBAL_SCOPE, "")


def test_resolve_refuses_a_hidden_entry_and_one_that_needs_an_open_project() -> None:
    _, service, api = build()
    service.create(
        record(entry_name="Hidden", visible_in_menu="N"),
        context=context(),
        idempotency_key="k-1",
        actor_id="u1",
        occurred_at=NOW,
    )
    service.create(
        record(entry_name="Bound", parameters="$PROJECT_CODES"),
        context=context(),
        idempotency_key="k-2",
        actor_id="u1",
        occurred_at=NOW,
    )
    with pytest.raises(ValueError, match="EXTERNAL_APPLICATION_NOT_VISIBLE"):
        service.resolve(
            tenant_id="t1",
            scope=GLOBAL_SCOPE,
            project_id="",
            entry_name="Hidden",
            context=context(),
            launch=launch(),
        )
    with pytest.raises(ValueError, match="EXTERNAL_APPLICATION_NO_OPEN_PROJECT"):
        service.resolve(
            tenant_id="t1",
            scope=GLOBAL_SCOPE,
            project_id="",
            entry_name="Bound",
            context=context(),
            launch=launch(open_project_ids=(), selected_project_id=""),
        )
    refused = api.resolve(
        tenant_id="t1",
        scope=GLOBAL_SCOPE,
        project_id="",
        entry_name="Hidden",
        context=context(),
        launch=launch(),
    )
    assert refused["code"] == "EXTERNAL_APPLICATION_NOT_VISIBLE", refused
    # the project-scoped half obeys the same hiding rule
    service.create(
        record(
            entry_name="ScopedHidden",
            scope=PROJECT_SCOPE,
            project_id="p1",
            visible_in_menu="N",
        ),
        context=context(),
        idempotency_key="k-3",
        actor_id="u1",
        occurred_at=NOW,
    )
    with pytest.raises(ValueError, match="EXTERNAL_APPLICATION_NOT_VISIBLE"):
        service.resolve(
            tenant_id="t1",
            scope=PROJECT_SCOPE,
            project_id="p1",
            entry_name="ScopedHidden",
            context=context(),
            launch=launch(),
        )


def test_history_needs_the_entry_to_exist_and_a_viewer_may_read_it() -> None:
    _, _, api = build()
    api.create(record(), context=context(), idempotency_key="k-1", actor_id="u1", occurred_at=NOW)
    api.update(
        record(menu_name="Renamed"),
        expected_revision=1,
        context=context(user_id="u2"),
        actor_id="u2",
        occurred_at=NOW,
        audit_reason="toolbox rename",
    )
    events = api.history(
        tenant_id="t1", scope=GLOBAL_SCOPE, project_id="", entry_name="Calculator", context=context(roles=frozenset({"viewer"}))
    )
    assert [event["event_type"] for event in events["events"]] == ["created", "updated"]
    assert events["events"][1]["actor_id"] == "u2"
    assert events["events"][1]["reason"] == "toolbox rename"
    assert events["events"][0]["occurred_at"] == NOW.isoformat()

    missing = api.history(
        tenant_id="t1", scope=GLOBAL_SCOPE, project_id="", entry_name="nope", context=context()
    )
    assert missing["code"] == "EXTERNAL_APPLICATION_NOT_FOUND", missing


def test_payload_flags_accept_json_booleans_and_refuse_a_third_value() -> None:
    made = record_from_payload(
        {
            "menu_name": "Visualizer",
            "api_application": True,
            "enable_if_no_projects": False,
            "visible_in_menu": True,
            "application": r"C:\tools\viz.exe",
            "working_dir": r"C:\tools",
            "parameters": "$USER",
            "sort_order": 3,
        },
        tenant_id="t1",
        scope=GLOBAL_SCOPE,
        project_id="",
        entry_name="Visualizer",
    )
    assert made.api_application == "Y"
    assert made.enable_if_no_projects == "N"
    assert made.visible_in_menu == "Y"
    assert made.sort_order == 3

    for bad in ("yes", 1, None, "Y ".strip() + "X"):
        with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_API_APPLICATION"):
            record_from_payload(
                {"api_application": bad, "menu_name": "x", "application": "C:\\x.exe", "working_dir": "C:\\"},
                tenant_id="t1",
                scope=GLOBAL_SCOPE,
                project_id="",
                entry_name="x",
            )
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_SORT_ORDER"):
        record_from_payload(
            {"sort_order": 1.5, "menu_name": "x", "application": "C:\\x.exe", "working_dir": "C:\\"},
            tenant_id="t1",
            scope=GLOBAL_SCOPE,
            project_id="",
            entry_name="x",
        )
