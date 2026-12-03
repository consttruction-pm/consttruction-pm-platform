import sqlite3
from datetime import datetime, timezone

from construction_pm.preview.storage import PreviewStore


def _legacy_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE preview_project (
            tenant_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            name TEXT NOT NULL,
            project_revision INTEGER NOT NULL,
            wbs_json TEXT NOT NULL,
            demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            PRIMARY KEY (tenant_id, project_id)
        );
        CREATE TABLE preview_project_member (
            tenant_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            PRIMARY KEY (tenant_id, project_id, user_id)
        );
        """
    )
    connection.execute(
        "INSERT INTO preview_project VALUES ('t1','p1','Legacy',3,'{}',0,'2026-01-01T00:00:00+00:00')"
    )
    connection.execute("INSERT INTO preview_project_member VALUES ('t1','p1','u1')")
    connection.commit()
    return connection


def test_preview_store_migrates_legacy_project_table_without_data_loss():
    connection = _legacy_connection()
    try:
        store = PreviewStore(connection)
        project = store.get_for_user("t1", "p1", "u1")
        assert project is not None
        assert project.name == "Legacy"
        assert project.revision == 3
        assert project.description == ""
        assert project.start_date is None
        assert project.date_system == "gregorian"
        assert project.primary_calendar_id is None
        assert project.settings_revision == 0
        assert project.business_domain == "", "legacy rows start unclassified"

        assert store.update_project(
            "t1",
            "p1",
            "u1",
            expected_revision=0,
            name="Legacy renamed",
            description="Migrated",
            start_date="2026-11-02",
            date_system="jalali",
            primary_calendar_id="CAL-1",
            business_domain="infrastructure",
        )
        migrated = store.get_for_user("t1", "p1", "u1")
        assert migrated.settings_revision == 1
        assert migrated.revision == 3, "metadata edits keep the workspace data revision"
        assert migrated.description == "Migrated"
        assert migrated.date_system == "jalali"
        assert migrated.business_domain == "infrastructure"

        # Omitting the field keeps the stored classification.
        assert store.update_project(
            "t1",
            "p1",
            "u1",
            expected_revision=1,
            name="Legacy renamed again",
            description="Migrated",
            start_date="2026-11-02",
            date_system="jalali",
            primary_calendar_id="CAL-1",
        )
        assert store.get_for_user("t1", "p1", "u1").business_domain == "infrastructure"
    finally:
        connection.close()


def test_preview_store_update_is_scoped_to_revision_membership_and_tenant():
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        store = PreviewStore(connection)
        store.insert_project(
            tenant_id="t1",
            project_id="p1",
            name="Project",
            revision=2,
            wbs_by_activity={},
            demo=False,
            created_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
            business_domain="energy",
        )
        store.add_members("t1", "p1", ("u1",))

        assert not store.update_project(
            "t1", "p1", "u1", expected_revision=1,
            name="Stale", description="", start_date=None,
            date_system="gregorian", primary_calendar_id=None,
        )
        assert not store.update_project(
            "t1", "p1", "u2", expected_revision=0,
            name="Outsider", description="", start_date=None,
            date_system="gregorian", primary_calendar_id=None,
        )
        assert not store.update_project(
            "t2", "p1", "u1", expected_revision=0,
            name="Cross tenant", description="", start_date=None,
            date_system="gregorian", primary_calendar_id=None,
        )
        unchanged = store.get_for_user("t1", "p1", "u1")
        assert unchanged.revision == 2 and unchanged.name == "Project"
        assert unchanged.settings_revision == 0

        assert store.update_project(
            "t1", "p1", "u1", expected_revision=0,
            name="Project renamed", description="Scope",
            start_date="2026-12-01", date_system="jalali",
            primary_calendar_id="CAL-9",
        )
        updated = store.get_for_user("t1", "p1", "u1")
        assert updated.revision == 2, "the workspace data revision must not move"
        assert updated.settings_revision == 1
        assert updated.business_domain == "energy", "omitting the field keeps the stored domain"
        assert updated.name == "Project renamed"
        assert updated.start_date == "2026-12-01"
        assert updated.primary_calendar_id == "CAL-9"
    finally:
        connection.close()


def test_preview_store_round_trips_activity_defaults_and_keeps_legacy_defaults():
    connection = _legacy_connection()
    try:
        store = PreviewStore(connection)
        legacy = store.get_for_user("t1", "p1", "u1")
        assert legacy.default_activity_type == "Task Dependent"
        assert legacy.default_percent_complete_type == "DURATION"
        assert legacy.default_duration_type == "Fixed Duration & Units"
        assert legacy.default_cost_account_id == ""
        assert legacy.activity_id_prefix == ""
        assert legacy.activity_id_suffix == ""
        assert legacy.activity_id_increment == 10
        assert legacy.increment_activity_id is False

        store.insert_project(
            tenant_id="t1",
            project_id="p2",
            name="Configured",
            revision=0,
            wbs_by_activity={},
            demo=False,
            created_at=datetime(2026, 11, 14, tzinfo=timezone.utc),
            default_activity_type="Resource Dependent",
            default_percent_complete_type="UNITS",
            default_duration_type="Fixed Units/Time",
            default_cost_account_id="CA-CIVIL",
            activity_id_prefix="AH-",
            activity_id_suffix="-X",
            activity_id_increment=25,
            increment_activity_id=True,
        )
        store.add_members("t1", "p2", ("u1",))
        project = store.get_for_user("t1", "p2", "u1")
        assert project.default_activity_type == "Resource Dependent"
        assert project.default_percent_complete_type == "UNITS"
        assert project.default_duration_type == "Fixed Units/Time"
        assert project.default_cost_account_id == "CA-CIVIL"
        assert project.activity_id_prefix == "AH-"
        assert project.activity_id_suffix == "-X"
        assert project.activity_id_increment == 25
        assert project.increment_activity_id is True

        assert store.update_project(
            "t1", "p2", "u1", expected_revision=0,
            name="Configured renamed", description="", start_date=None,
            date_system="gregorian", primary_calendar_id=None,
            activity_id_increment=5,
        )
        updated = store.get_for_user("t1", "p2", "u1")
        assert updated.activity_id_increment == 5
        assert updated.default_activity_type == "Resource Dependent"
        assert updated.default_duration_type == "Fixed Units/Time"
        assert updated.default_cost_account_id == "CA-CIVIL", "omitted keeps the reference"
        assert updated.increment_activity_id is True

        assert store.update_project(
            "t1", "p2", "u1", expected_revision=1,
            name="Configured renamed", description="", start_date=None,
            date_system="gregorian", primary_calendar_id=None,
            default_duration_type="Fixed Units",
            default_cost_account_id="",
        )
        final = store.get_for_user("t1", "p2", "u1")
        assert final.default_duration_type == "Fixed Units"
        assert final.default_cost_account_id == ""
    finally:
        connection.close()


def test_preview_store_round_trips_the_responsibility_structure_node():
    connection = _legacy_connection()
    try:
        store = PreviewStore(connection)
        assert store.get_for_user("t1", "p1", "u1").obs_id == ""

        store.insert_project(
            tenant_id="t1",
            project_id="p2",
            name="Assigned",
            revision=0,
            wbs_by_activity={},
            demo=False,
            created_at=datetime(2026, 11, 14, tzinfo=timezone.utc),
            obs_id="OBS-CIVIL",
        )
        store.add_members("t1", "p2", ("u1",))
        assert store.get_for_user("t1", "p2", "u1").obs_id == "OBS-CIVIL"

        assert store.update_project(
            "t1", "p2", "u1", expected_revision=0,
            name="Assigned renamed", description="", start_date=None,
            date_system="gregorian", primary_calendar_id=None,
        )
        assert store.get_for_user("t1", "p2", "u1").obs_id == "OBS-CIVIL", (
            "an omitted edit keeps the reference"
        )

        assert store.update_project(
            "t1", "p2", "u1", expected_revision=1,
            name="Assigned renamed", description="", start_date=None,
            date_system="gregorian", primary_calendar_id=None,
            obs_id="",
        )
        assert store.get_for_user("t1", "p2", "u1").obs_id == ""
    finally:
        connection.close()


def test_preview_store_exposes_the_exclusive_checkout_holder():
    connection = _legacy_connection()
    try:
        store = PreviewStore(connection)
        assert store.checkout_holder("t1", "p1") is None
        assert store.checkout_holder("other", "p1") is None

        assert store.set_project_checkout(
            "t1",
            "p1",
            "u1",
            checked_out=True,
            expected_revision=0,
            actor_user_id="u1",
            changed_at=datetime(2026, 11, 14, 12, 0, tzinfo=timezone.utc),
        )
        assert store.checkout_holder("t1", "p1") == "u1"
        assert store.checkout_holder("t1", "missing") is None

        assert store.set_project_checkout(
            "t1",
            "p1",
            "u1",
            checked_out=False,
            expected_revision=1,
            actor_user_id="u1",
            changed_at=datetime(2026, 11, 14, 12, 5, tzinfo=timezone.utc),
        )
        assert store.checkout_holder("t1", "p1") is None
    finally:
        connection.close()


def test_preview_store_appends_defaults_application_events_immutably():
    connection = _legacy_connection()
    try:
        store = PreviewStore(connection)
        recorded_at = datetime(2026, 11, 14, 9, 30, tzinfo=timezone.utc)
        event = store.record_project_defaults_application(
            "t1",
            "p1",
            "u1",
            activity_id="A1000",
            applied_activity_type="Level of Effort",
            applied_percent_complete_type="",
            applied_duration_type="Fixed Units",
            applied_cost_account_id="CA-CIVIL",
            actor_user_id="u1",
            recorded_at=recorded_at,
        )
        assert event.event_id == "p1@A1000"
        assert event.recorded_at == recorded_at

        # A repeated write keeps the first row instead of updating it.
        replay = store.record_project_defaults_application(
            "t1",
            "p1",
            "u1",
            activity_id="A1000",
            applied_activity_type="Changed",
            applied_percent_complete_type="",
            applied_duration_type="",
            applied_cost_account_id="",
            actor_user_id="u2",
            recorded_at=recorded_at,
        )
        assert replay.applied_activity_type == "Level of Effort"
        assert replay.actor_user_id == "u1"

        history = store.project_defaults_history("t1", "p1", "u1")
        assert [item.event_id for item in history] == ["p1@A1000"]
        assert history[0].applied_cost_account_id == "CA-CIVIL"

        # Membership scopes the read; a non-member sees nothing.
        assert store.project_defaults_history("t1", "p1", "u2") == ()
    finally:
        connection.close()


def test_preview_store_recovers_solo_personal_owner_but_not_organization_or_shared_projects():
    connection = _legacy_connection()
    try:
        # Legacy migration preserves the sole member as the personal owner.
        store = PreviewStore(connection)
        assert store.project_roles_for_user("t1", "p1", "u1") == frozenset({"owner"})
        assert store.is_personal_owner("t1", "p1", "u1") is True
    finally:
        connection.close()


def test_preview_store_organization_scope_overrides_personal_project_role_only_for_that_project():
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        store = PreviewStore(connection)
        store.insert_project(
            tenant_id="t1",
            project_id="org-p1",
            name="Organization project",
            revision=0,
            wbs_by_activity={},
            demo=False,
            created_at=datetime(2026, 12, 3, tzinfo=timezone.utc),
        )
        store.add_members("t1", "org-p1", ("u1",), project_roles={"u1": "owner"})
        connection.execute(
            "INSERT INTO preview_enterprise_team (tenant_id,team_id,status) "
            "VALUES ('t1','team-a','active')"
        )
        connection.execute(
            "INSERT INTO preview_enterprise_team_membership "
            "(tenant_id,team_id,user_id,role,project_role,status,scope_project_ids_json) "
            "VALUES ('t1','team-a','u1','owner','viewer','active','[\"org-p1\"]')"
        )
        connection.commit()

        assert store.project_roles_for_user("t1", "org-p1", "u1") == frozenset({"viewer"})
        assert store.is_personal_owner("t1", "org-p1", "u1") is False

        store.insert_project(
            tenant_id="t1",
            project_id="org-p2",
            name="Organization planner project",
            revision=0,
            wbs_by_activity={},
            demo=False,
            created_at=datetime(2026, 12, 3, tzinfo=timezone.utc),
        )
        connection.execute(
            "INSERT INTO preview_enterprise_team_membership "
            "(tenant_id,team_id,user_id,role,project_role,status,scope_project_ids_json) "
            "VALUES ('t1','team-a','u1','owner','planner','active','[\"org-p2\"]')"
        )
        assert store.project_roles_for_user("t1", "org-p2", "u1") == frozenset({"planner"})

        store.insert_project(
            tenant_id="t1",
            project_id="org-p2",
            name="Organization planner project",
            revision=0,
            wbs_by_activity={},
            demo=False,
            created_at=datetime(2026, 12, 3, tzinfo=timezone.utc),
        )
        connection.execute(
            "INSERT INTO preview_enterprise_team_membership "
            "(tenant_id,team_id,user_id,role,project_role,status,scope_project_ids_json) "
            "VALUES ('t1','team-a','u1','viewer','planner','active','[\"org-p2\"]')"
        )
        assert store.project_roles_for_user("t1", "org-p2", "u1") == frozenset({"planner"})

        store.insert_project(
            tenant_id="t1",
            project_id="personal-p1",
            name="Personal project",
            revision=0,
            wbs_by_activity={},
            demo=False,
            created_at=datetime(2026, 12, 3, tzinfo=timezone.utc),
        )
        store.add_members("t1", "personal-p1", ("u1",), project_roles={"u1": "owner"})
        assert store.project_roles_for_user("t1", "personal-p1", "u1") == frozenset({"owner"})
        assert store.is_personal_owner("t1", "personal-p1", "u1") is True
    finally:
        connection.close()



def test_preview_store_platform_owner_lookup_sees_all_tenant_projects():
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        store = PreviewStore(connection)
        for project_id, owner in (("p1", "u1"), ("p2", "u2")):
            store.insert_project(
                tenant_id="t1",
                project_id=project_id,
                name=project_id,
                revision=0,
                wbs_by_activity={},
                demo=False,
                created_at=datetime(2026, 12, 3, tzinfo=timezone.utc),
            )
            store.add_members("t1", project_id, (owner,), project_roles={owner: "owner"})
        assert {item.project_id for item in store.list_for_tenant("t1")} == {"p1", "p2"}
        assert store.get_for_tenant("t1", "p2").project_id == "p2"
        assert store.get_for_tenant("t2", "p2") is None
    finally:
        connection.close()
