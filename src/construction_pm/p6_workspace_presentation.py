"""Materialize the canonical activity presentation for a project scope.

Projects created through the production lifecycle (and projects imported before
the field catalogue was versioned) have no ``p6_field_registry`` or default
layout rows, so the Activity Grid renders no cells and its CSV export is a
column-less blank. The Preview runtime seeds these rows eagerly at project
creation; the deployed runtime composes its own graph and never ran that step.

``ensure_project_presentation`` is the single, idempotent materializer both
surfaces read through. It uses the same curated presentation catalogue the
supported provisioning path seeds (``scripts/provision_workspace.py``), and only
writes when the scope has no field at the current revision and no default
layout. An existing customised registry or layout is never overwritten.
"""

from __future__ import annotations

from .backend_p0.models import BackendScope
from .p6_field_registry import get_field
from .p6_field_registry_repository import P6FieldRegistryRepository
from .p6_layout_defaults import (
    DEFAULT_ACTIVITY_LAYOUT_ID,
    P6_LAYOUT_DEFAULTS_VERSION,
    default_activity_columns,
)
from .p6_layout_definition_repository import (
    P6LayoutPersistenceError,
    PersistedP6Layout,
    P6LayoutRepository,
)

PROJECT_FIELD_REGISTRY_VERSION = "p6-field-registry.v1"
PROJECT_LAYOUT_SCOPE = "project"

# Curated presentation catalogue seeded per project. This mirrors the subset the
# supported provisioning path writes and covers every column in the default
# Activity Table layout plus the workspace fallback columns. It is deliberately
# narrower than the full P6 Activity catalogue so a first read stays a single
# bounded transaction.
ACTIVITY_PRESENTATION_FIELD_IDS: tuple[str, ...] = (
    "activity.id",
    "activity.name",
    "activity.status",
    "activity.type",
    "activity.wbs",
    "activity.leveling_priority",
    "activity.status_code",
    "activity.planned_duration",
    "activity.planned_finish",
    "activity.actual_start",
    "activity.actual_finish",
    # PRO-004: Help's Tip on the suspend/resume page says these dates "can show as
    # columns", and a column can only be offered if it is in the curated catalogue.
    "activity.suspend_date",
    "activity.resume_date",
    "activity.remaining_duration",
    "activity.duration_percent_complete",
    "activity.early_start",
    "activity.early_finish",
    "activity.late_start",
    "activity.late_finish",
    "activity.total_float",
    "activity.free_float",
    "activity.is_critical",
    # RES-006. Help Ch. 3 "Primary Resources", printed page 49 of 66 (PDF 171): "P6
    # Professional allows you to assign primary resources to activities. An activity's
    # primary resource is typically the resource who is responsible for coordinating an
    # activity's work." The activity's own Details General tab carries the field: Ch. 16
    # "General tab - Activity Details" opens on printed page 27 of 79 and its "Primary
    # Resource: The name of the selected activity's primary resource." line is on printed
    # page 28 of 79 (PDF 764). The acceptance clause asks for it in the table too, which
    # is only possible while both registry entries are in the seeded catalogue: the name
    # resolves through the register, the id is what the editor writes.
    "activity.primary_resource",
    "activity.primary_resource_id",
)


def ensure_project_presentation(
    field_repository: P6FieldRegistryRepository,
    layout_repository: P6LayoutRepository,
    scope: BackendScope,
    *,
    registry_version: str = PROJECT_FIELD_REGISTRY_VERSION,
) -> None:
    """Seed the activity field catalogue and default layout once per project.

    Safe to call on every read: the field write is guarded by the current
    revision being empty, and the layout write by the absence of any default
    layout. Both are idempotent for an identical definition.
    """

    scope.validate()
    # Additive, not first-write-wins: a project seeded before the curated set grew must
    # gain only the fields it lacks, otherwise a field added to the catalogue later is
    # unreachable for every existing project -- the Columns dialog never offers it, and
    # "can show as columns" is untestable for the projects that already exist.
    seeded = {
        entry.field.field_id for entry in field_repository.list_fields(scope, registry_version)
    }
    missing = tuple(
        field_id
        for field_id in ACTIVITY_PRESENTATION_FIELD_IDS
        if field_id not in seeded
    )
    if missing:
        field_repository.ensure_catalog(
            scope,
            registry_version,
            tuple(get_field(field_id) for field_id in missing),
        )
    try:
        existing_layout = layout_repository.get(
            scope, PROJECT_LAYOUT_SCOPE, DEFAULT_ACTIVITY_LAYOUT_ID
        )
    except P6LayoutPersistenceError:
        # Layout reads are revision-scoped; a layout written at a different
        # project revision means the project already has a presentation. Leave
        # it untouched rather than failing the surrounding read.
        return
    if existing_layout is not None:
        return
    try:
        layout_repository.upsert(
            PersistedP6Layout(
                scope=scope,
                layout_scope=PROJECT_LAYOUT_SCOPE,
                view_id=DEFAULT_ACTIVITY_LAYOUT_ID,
                revision=1,
                columns=default_activity_columns(),
                metadata={
                    "source": "cubi-production-runtime",
                    "seed_version": P6_LAYOUT_DEFAULTS_VERSION,
                    "layoutName": "Classic Schedule Layout",
                },
            )
        )
    except P6LayoutPersistenceError:
        # A concurrent writer or a historical revision already owns the layout.
        return


__all__ = [
    "ACTIVITY_PRESENTATION_FIELD_IDS",
    "PROJECT_FIELD_REGISTRY_VERSION",
    "PROJECT_LAYOUT_SCOPE",
    "ensure_project_presentation",
]
