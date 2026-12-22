"""The tenant's application-wide Admin Preferences row, and how a project resolves to a row.

G57535-02 ch. 12 printed p. 3 of 49 and G57530-01 §4 administration chunk 36 - its own footer
"Page 1 of 7" - open the dialog with the same words: "Your organization can define a series of
application-wide parameters and values that apply to all projects." That lead alone is not yet an
address, because the Admin Categories page borrows it; the page is identified by the sentence
beside it - "While all users can view these settings, a user must have special security privileges
to edit them" - which prints on those two pages and nowhere else, and on the same page the next
sentence names who writes them: "Application administrators use the Admin Preferences dialog box to
establish default settings. You can use this dialog box to check the defaults that have been
defined." So the printed model has two tiers: one application-wide row per organization, and the
check-the-defaults view of it from any project.
``tests/test_admin_preferences_limit_pages_v26.py`` measures the placement rather than retyping it.

CUBI keys the dialog on ``(tenant_id, project_id)``, which is the divergence recorded as the open half of
D-711: the row is per project, so a project that has never saved has no values to show and the register
create had no ceiling to read. This module closes that half without a second preferences engine. The
application-wide row is *one more row of the same table*, under the reserved project id below:
``project_administration_preferences`` is keyed on ``(tenant_id, project_id)`` with no foreign key to the
projects table, so a reserved value is a legal key in SQLite and Postgres alike, keeps the same twenty-four
columns, the same ``revision`` optimistic lock, and the same audit action, and needs no migration step.

The resolution order is the printed one: the project's own row, else the tenant's application-wide row,
else the shipped defaults. Presence, not content, decides - a row that stores the defaults is a row the
administrator saved, and it wins over the application-wide row. The stores report presence on the record
itself (``AdministrationPreferences.row_present``) rather than with a second query, so the rule costs one
read for a project that has a row and two for a project that does not.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover - annotation only, so the module stays import-cycle free
    from .administration_persistence import AdministrationPreferences

#: The reserved ``project_id`` that carries the organization-wide row. It is not a project, and it is not
#: reached as one either: the administration preamble opens the path's project before it dispatches
#: (``http/project_lifecycle_routes.py:7700-7707``), so the row is read and written through the session's own
#: ``/api/projects/<project>/administration/application-preferences`` - the path's project authorizes the
#: call, this key owns the row - and the same key typed as the path's project is answered by the register's
#: own ``PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`` 403 rather than by a guard added here.
APPLICATION_SCOPE_PROJECT_ID = "__application__"

#: The three answers ``resolve_preferences`` can give, in the order the printed dialog states them.
SCOPE_PROJECT = "project"
SCOPE_APPLICATION = "application"
SCOPE_DEFAULTS = "defaults"

PREFERENCE_SCOPES: tuple[str, ...] = (SCOPE_PROJECT, SCOPE_APPLICATION, SCOPE_DEFAULTS)


def is_application_scope(project_id: object) -> bool:
    """Whether a project id is the reserved application-wide key rather than a project."""

    return project_id == APPLICATION_SCOPE_PROJECT_ID


def resolve_preferences(
    store: Any, tenant_id: str, project_id: str
) -> tuple["AdministrationPreferences", str]:
    """The row that answers for ``project_id``, and which tier answered.

    ``store`` is anything with ``read_preferences(tenant_id, project_id)`` - the SQLite and Postgres stores,
    the ``AdministrationStore`` protocol, and the policy builders of the five tab modules all share this one
    rule, so the value the dialog shows and the value a write is checked against cannot drift apart.

    A record whose ``row_present`` flag was never set is treated as absent. That is the safe direction: the
    stores set the flag, and a hand-built record keeps answering exactly as it did before this module existed
    rather than being replaced by a row nobody asked for.
    """

    own = store.read_preferences(tenant_id, project_id)
    if getattr(own, "row_present", False):
        # Asked for the reserved key by name, the answering row *is* the application-wide one,
        # and saying ``project`` there would tell the dialog its own defaults are a project's
        # choice. The tiers describe where a value lives, not which path asked for it.
        return own, (
            SCOPE_APPLICATION if is_application_scope(project_id) else SCOPE_PROJECT
        )
    if is_application_scope(project_id):
        return own, SCOPE_DEFAULTS
    application = store.read_preferences(tenant_id, APPLICATION_SCOPE_PROJECT_ID)
    if getattr(application, "row_present", False):
        return application, SCOPE_APPLICATION
    return own, SCOPE_DEFAULTS


__all__ = [
    "APPLICATION_SCOPE_PROJECT_ID",
    "PREFERENCE_SCOPES",
    "SCOPE_APPLICATION",
    "SCOPE_DEFAULTS",
    "SCOPE_PROJECT",
    "is_application_scope",
    "resolve_preferences",
]
