from __future__ import annotations

import sqlite3

from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_field_registry_repository import (
    P6FieldRegistryApplicationService,
    SQLiteP6FieldRegistryRepository,
)
from construction_pm.p6_layout_defaults import default_activity_columns
from construction_pm.p6_layout_definition_repository import (
    LayoutColumn,
    PersistedP6Layout,
    SQLiteP6LayoutRepository,
)
from construction_pm.p6_workspace_presentation import (
    ACTIVITY_PRESENTATION_FIELD_IDS,
    PROJECT_FIELD_REGISTRY_VERSION,
    PROJECT_LAYOUT_SCOPE,
    ensure_project_presentation,
    get_field,
)

SCOPE = BackendScope("tenant-a", "project-a", 0)


def _repositories():
    connection = sqlite3.connect(":memory:")
    fields = SQLiteP6FieldRegistryRepository(connection)
    layouts = SQLiteP6LayoutRepository(connection)
    return connection, fields, layouts


def test_seeds_the_activity_catalogue_and_default_layout() -> None:
    _, fields, layouts = _repositories()

    ensure_project_presentation(fields, layouts, SCOPE)

    listed = fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION, "Activity")
    seeded_ids = {record.field.field_id for record in listed}
    assert seeded_ids == set(ACTIVITY_PRESENTATION_FIELD_IDS)

    layout = layouts.get(SCOPE, PROJECT_LAYOUT_SCOPE, "activity")
    assert layout is not None
    assert [column.field_id for column in layout.columns] == [
        column.field_id for column in default_activity_columns()
    ]
    # Every default grid column resolves to a seeded field, so the grid renders
    # real cells instead of an empty table.
    assert {column.field_id for column in layout.columns} <= seeded_ids


def test_seeding_is_idempotent() -> None:
    _, fields, layouts = _repositories()

    ensure_project_presentation(fields, layouts, SCOPE)
    first_count = len(
        fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION, "Activity")
    )
    first_layout = layouts.get(SCOPE, PROJECT_LAYOUT_SCOPE, "activity")

    ensure_project_presentation(fields, layouts, SCOPE)
    second_count = len(
        fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION, "Activity")
    )
    second_layout = layouts.get(SCOPE, PROJECT_LAYOUT_SCOPE, "activity")

    assert first_count == second_count == len(ACTIVITY_PRESENTATION_FIELD_IDS)
    assert first_layout == second_layout


def test_existing_custom_layout_is_not_overwritten() -> None:
    _, fields, layouts = _repositories()
    custom = PersistedP6Layout(
        scope=SCOPE,
        layout_scope=PROJECT_LAYOUT_SCOPE,
        view_id="activity",
        revision=1,
        columns=(
            LayoutColumn("activity.id", True, 0, "Id", 88.0, "start", False, False),
        ),
        metadata={"source": "user"},
    )
    layouts.upsert(custom)

    ensure_project_presentation(fields, layouts, SCOPE)

    stored = layouts.get(SCOPE, PROJECT_LAYOUT_SCOPE, "activity")
    assert stored is not None
    assert stored.metadata == {"source": "user"}
    assert [column.field_id for column in stored.columns] == ["activity.id"]


def test_fields_are_rescoped_after_a_project_revision_change() -> None:
    _, fields, layouts = _repositories()
    ensure_project_presentation(fields, layouts, SCOPE)

    # A status change bumps the project revision; the registry rows still belong
    # to the previous revision and would otherwise read as empty.
    next_scope = BackendScope("tenant-a", "project-a", 1)
    assert fields.list_fields(next_scope, PROJECT_FIELD_REGISTRY_VERSION) == ()

    ensure_project_presentation(fields, layouts, next_scope)

    listed = fields.list_fields(next_scope, PROJECT_FIELD_REGISTRY_VERSION)
    assert {record.field.field_id for record in listed} == set(
        ACTIVITY_PRESENTATION_FIELD_IDS
    )


def test_a_project_seeded_before_an_addition_receives_the_missing_fields() -> None:
    """RES-006: the primary-resource pair joins the curated catalogue after the fact.

    A project whose registry was seeded earlier keeps its rows and gains only the
    definitions it lacks, so the Columns dialog can offer the new fields without a
    migration and without re-pointing anything the user already has.
    """
    from construction_pm.p6_field_registry import get_field

    connection = sqlite3.connect(":memory:")
    fields = SQLiteP6FieldRegistryRepository(connection)
    layouts = SQLiteP6LayoutRepository(connection)
    legacy = tuple(
        get_field(field_id)
        for field_id in ACTIVITY_PRESENTATION_FIELD_IDS
        if field_id not in {"activity.primary_resource", "activity.primary_resource_id"}
    )
    fields.ensure_catalog(SCOPE, PROJECT_FIELD_REGISTRY_VERSION, legacy)
    assert len(fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION)) == len(legacy)

    ensure_project_presentation(fields, layouts, SCOPE)

    listed = fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION)
    assert {record.field.field_id for record in listed} == set(ACTIVITY_PRESENTATION_FIELD_IDS)
    # The backfill is additive: nothing the project already held is rewritten.
    assert [column.field_id for column in layouts.get(SCOPE, PROJECT_LAYOUT_SCOPE, "activity").columns] == [
        column.field_id for column in default_activity_columns()
    ]


def test_application_service_runs_the_initializer_on_list() -> None:
    connection, fields, layouts = _repositories()
    service = P6FieldRegistryApplicationService(
        repository=fields,
        transaction_manager=SQLiteTransactionManager(connection),
        presentation_initializer=lambda scope: ensure_project_presentation(
            fields, layouts, scope
        ),
    )

    listed = service.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION, "Activity")

    assert listed
    assert {record.field.field_id for record in listed} == set(
        ACTIVITY_PRESENTATION_FIELD_IDS
    )


def test_curated_catalogue_offers_the_suspend_resume_pair() -> None:
    """PRO-004: Help's Tip says the dates "can show as columns" (printed 16 of 61, PDF 278).

    A column reaches the grid only through the Columns dialog, and the dialog offers a
    field only if the curated catalogue lists it -- so membership is the guarantee.
    """

    assert "activity.suspend_date" in ACTIVITY_PRESENTATION_FIELD_IDS
    assert "activity.resume_date" in ACTIVITY_PRESENTATION_FIELD_IDS

    _, fields, layouts = _repositories()
    ensure_project_presentation(fields, layouts, SCOPE)

    seeded = {
        record.field.field_id for record in fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION)
    }
    assert {"activity.suspend_date", "activity.resume_date"} <= seeded


def test_fields_added_after_a_project_was_seeded_backfill_on_the_next_read() -> None:
    """First-write-wins seeding would make a later catalogue addition unreachable forever."""

    _, fields, layouts = _repositories()
    legacy_ids = tuple(
        field_id
        for field_id in ACTIVITY_PRESENTATION_FIELD_IDS
        if field_id not in {"activity.suspend_date", "activity.resume_date"}
    )
    fields.ensure_catalog(
        SCOPE,
        PROJECT_FIELD_REGISTRY_VERSION,
        tuple(get_field(field_id) for field_id in legacy_ids),
    )
    before = [record.field.field_id for record in fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION)]
    assert "activity.suspend_date" not in before
    assert len(before) == len(legacy_ids)

    ensure_project_presentation(fields, layouts, SCOPE)
    ensure_project_presentation(fields, layouts, SCOPE)

    after = [record.field.field_id for record in fields.list_fields(SCOPE, PROJECT_FIELD_REGISTRY_VERSION)]
    assert {"activity.suspend_date", "activity.resume_date"} <= set(after)
    assert len(after) == len(set(after)) == len(ACTIVITY_PRESENTATION_FIELD_IDS)
