"""Preview repository writes for the platform owner (Help: Administer Users).

``ProjectLifecycleService`` passes ``platform_owner=True`` to the repository for
a ``global_admin`` session, exactly as it does for the Postgres repository.
Before the Scenario Service exercised this path, the preview repository did not
accept the keyword, so a project owner in the preview runtime could read every
project in the tenant but could not rename one, change its status, take a
checkout lease, or see its status history.

These tests pin the repaired contract and, just as important, the boundary: the
widening happens only when the caller states it, so an ordinary non-member is
still refused by the same SQL.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from construction_pm.preview.runtime import (
    PreviewRepositories,
    PreviewProjectInitializer,
)
from construction_pm.preview.storage import (
    PREVIEW_TENANT_ID,
    PreviewProjectRepository,
    PreviewStore,
)


CREATED = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
OWNER = "owner-1"
AUTHOR = "author-1"
STRANGER = "stranger-1"


def _stack(project_id: str = "CUBI-OWN"):
    """Real preview store plus the seeded project the lifecycle service creates."""

    connection = sqlite3.connect(":memory:")
    store = PreviewStore(connection)
    repositories = PreviewRepositories.create(connection)
    projects = PreviewProjectRepository(
        store,
        initializer=PreviewProjectInitializer(repositories),
        member_user_ids=(),
    )
    projects.create_for_user(
        PREVIEW_TENANT_ID, AUTHOR, project_id, "Tower Block A"
    )
    return store, projects, project_id


def test_the_owner_changes_status_of_a_project_they_are_not_a_member_of() -> None:
    _, projects, project_id = _stack()

    updated = projects.set_status_for_user(
        PREVIEW_TENANT_ID,
        OWNER,
        project_id,
        status="what_if",
        expected_revision=0,
        actor_user_id=OWNER,
        recorded_at=CREATED,
        platform_owner=True,
    )

    assert updated is not None
    assert updated.status == "what_if"
    assert updated.settings_revision == 1


def test_the_same_write_without_the_owner_flag_stays_member_gated() -> None:
    store, projects, project_id = _stack()

    refused = projects.set_status_for_user(
        PREVIEW_TENANT_ID,
        STRANGER,
        project_id,
        status="what_if",
        expected_revision=0,
        actor_user_id=STRANGER,
        recorded_at=CREATED,
    )

    assert refused is None
    stored = store.get_for_tenant(PREVIEW_TENANT_ID, project_id)
    assert stored is not None
    assert stored.status == "active"
    assert stored.settings_revision == 0


def test_the_owner_updates_metadata_and_the_row_reads_back() -> None:
    store, projects, project_id = _stack()

    updated = projects.update_for_user(
        PREVIEW_TENANT_ID,
        OWNER,
        project_id,
        expected_revision=0,
        name="Tower Block A (renamed by owner)",
        description="owner edit",
        platform_owner=True,
    )

    assert updated is not None
    assert updated.name == "Tower Block A (renamed by owner)"
    assert updated.settings_revision == 1
    assert updated.project_id == project_id
    # The owner is not a member, so the member-filtered read still hides it.
    assert store.get_for_user(PREVIEW_TENANT_ID, project_id, OWNER) is None


def test_the_owner_sees_status_history_that_membership_filtering_hides() -> None:
    _, projects, project_id = _stack()
    projects.set_status_for_user(
        PREVIEW_TENANT_ID,
        OWNER,
        project_id,
        status="planned",
        expected_revision=0,
        actor_user_id=OWNER,
        recorded_at=CREATED,
        platform_owner=True,
    )

    owner_history = projects.status_history_for_user(
        PREVIEW_TENANT_ID, project_id, OWNER, platform_owner=True
    )
    owner_without_flag = projects.status_history_for_user(
        PREVIEW_TENANT_ID, project_id, OWNER
    )
    author_history = projects.status_history_for_user(
        PREVIEW_TENANT_ID, project_id, AUTHOR
    )

    assert [(event.from_status, event.to_status) for event in owner_history] == [
        ("active", "planned")
    ]
    assert owner_history[0].actor_user_id == OWNER
    # Without the flag the owner is treated like any other non-member.
    assert owner_without_flag == ()
    # The creating member still sees their own project's event: the owner path
    # widens the owner's read, it does not narrow anyone else's.
    assert [event.to_status for event in author_history] == ["planned"]


def test_the_owner_takes_and_releases_a_checkout_lease() -> None:
    store, projects, project_id = _stack()

    checked_out = projects.set_checkout_for_user(
        PREVIEW_TENANT_ID,
        OWNER,
        project_id,
        checked_out=True,
        expected_revision=0,
        actor_user_id=OWNER,
        changed_at=CREATED,
        platform_owner=True,
    )
    assert checked_out is not None
    assert checked_out.checkout_state == "checked_out"
    assert store.checkout_holder(PREVIEW_TENANT_ID, project_id) == OWNER

    checked_in = projects.set_checkout_for_user(
        PREVIEW_TENANT_ID,
        OWNER,
        project_id,
        checked_out=False,
        expected_revision=checked_out.settings_revision,
        actor_user_id=OWNER,
        changed_at=CREATED,
        platform_owner=True,
    )
    assert checked_in is not None
    assert checked_in.checkout_state == "checked_in"
    assert store.checkout_holder(PREVIEW_TENANT_ID, project_id) is None
