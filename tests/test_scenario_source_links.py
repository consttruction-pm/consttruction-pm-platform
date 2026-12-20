"""SC-13: the three open printed-p.24 clauses, read the way the clause states them.

The column (clause 2a) and the OBS assignment (clause 2c) are behaviour this suite
proves; the Contributor module note (clause 2b) has no module to gate against yet, so
the suite pins the inventory that makes that true (DEC-016).

G57535-02 (printed p.24 of 61) answers "Can I view the link in the reflection to the
source project?" with a procedure that ends "The system responds by displaying the name
of the Project ID in the Source Project field of reflection projects. Note that this
field is read-only." The same page states the two consequences this suite pins: several
reflections may point at one source, and deleting the source project takes the value out
of the field.

These tests run on the same SQLite stack as ``tests/test_scenario_service.py`` so the
column is proven against the repository the merge itself resolves its source from
(DEC-014): one authority, read in batch, never wider than the rows the session can read.
The HTTP shape lives in ``tests/test_scenario_http_routes.py``; the rendered cell and its
read-only-ness live in ``apps/web/src/workspace-view.test.ts``.
"""

from __future__ import annotations

import pytest

from construction_pm.application.project_lifecycle import ProjectLifecycleError
from construction_pm.p6_obs_repository import P6OBSNode
from construction_pm.preview.storage import PREVIEW_TENANT_ID
from construction_pm.scenario_api import SCENARIO_SOURCE_LINKS_VERSION
from construction_pm.scenario_repository import ScenarioRecord
from test_scenario_service import NOW, SOURCE, Harness, _seed_source


@pytest.fixture
def harness() -> object:
    """The same stack the service suite runs on, opened per test."""

    stack = Harness()
    try:
        yield stack
    finally:
        stack.close()


def _author(stack: Harness) -> str:
    """One signed-in session, reused for every row of the same page."""

    return stack.sign_in("author-1", ("project_admin",))


def _two_reflections(stack: Harness, author: str) -> tuple[str, str]:
    """Two reflections of one source, which p.24 explicitly allows."""

    first = stack.service.create_reflection(author, SOURCE, now=stack.clock())
    second = stack.service.create_reflection(author, SOURCE, now=stack.clock())
    return first["scenario"]["project_id"], second["scenario"]["project_id"]


def test_the_column_answers_a_whole_page_from_one_store_read(harness: Harness) -> None:
    author = _author(harness)
    _seed_source(harness, author)
    first, second = _two_reflections(harness, author)
    harness.create_project(author, "CUBI-PLAIN", "Dockside Depot")

    page = harness.service.source_links(
        author, [SOURCE, first, second, "CUBI-PLAIN", "CUBI-NEVER-CREATED"], now=harness.clock()
    )

    assert page["contract_version"] == SCENARIO_SOURCE_LINKS_VERSION
    assert page["kind"] == "scenario_source_links"
    assert page["requested"] == 5
    # Both reflections answer with the source's Project ID, which is what the field
    # displays; several reflections of one source is the documented case, not a conflict.
    assert {pid: link["source_project_id"] for pid, link in page["links"].items()} == {
        first: SOURCE,
        second: SOURCE,
    }
    # The source project and an ordinary project are readable rows that are not
    # reflections, and a row the session has never seen is in neither bucket.
    assert page["unlinked"] == (SOURCE, "CUBI-PLAIN")
    assert page["orphaned"] == ()


def test_the_column_is_one_batched_read_per_tenant_not_one_per_row(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The column exists for a register with many rows, so it must not query per row."""

    author = _author(harness)
    _seed_source(harness, author)
    first, second = _two_reflections(harness, author)
    harness.create_project(author, "CUBI-PLAIN", "Dockside Depot")

    reads: list[str] = []
    real = harness.scenarios.list_for_tenant

    def counting(tenant_id: str):
        reads.append(tenant_id)
        return real(tenant_id)

    monkeypatch.setattr(harness.scenarios, "list_for_tenant", counting)

    page = harness.service.source_links(
        author, [SOURCE, first, second, "CUBI-PLAIN"], now=harness.clock()
    )

    assert len(page["links"]) == 2
    assert reads == [PREVIEW_TENANT_ID], f"expected one tenant read, got {reads}"


def test_the_column_never_names_a_source_the_merge_would_not_resolve(
    harness: Harness,
) -> None:
    """The cell and the merge read the same stored link; a second answer is forbidden."""

    author = _author(harness)
    _seed_source(harness, author)
    reflection, _ = _two_reflections(harness, author)

    page = harness.service.source_links(author, [reflection], now=harness.clock())
    stored = harness.service.require_reflection(PREVIEW_TENANT_ID, reflection)

    assert page["links"][reflection]["source_project_id"] == stored.source_project_id
    assert page["links"][reflection]["tenant_id"] == stored.tenant_id
    assert page["links"][reflection]["source_revision"] == stored.source_revision


def test_a_row_the_session_cannot_read_gets_no_answer(harness: Harness) -> None:
    """Asking for a hidden id neither reveals it nor links it (the never-wider rule)."""

    author = _author(harness)
    _seed_source(harness, author)
    reflection, _ = _two_reflections(harness, author)
    stranger = harness.sign_in("planner-2", ("planner",))

    page = harness.service.source_links(
        stranger, [SOURCE, reflection, "CUBI-SOMETHING-ELSE"], now=harness.clock()
    )

    assert page["links"] == {}
    assert page["unlinked"] == ()
    assert page["requested"] == 3


def test_a_link_that_crosses_tenants_is_not_served(harness: Harness) -> None:
    """A stored cross-tenant link is a defect; the column hides it instead of showing it."""

    author = _author(harness)
    _seed_source(harness, author)
    harness.create_project(author, "CUBI-CROSS", "Cross-linked Depot")
    harness.scenarios.insert(
        ScenarioRecord(
            tenant_id=PREVIEW_TENANT_ID,
            project_id="CUBI-CROSS",
            source_tenant_id="other-tenant",
            source_project_id="OTHER-SRC",
            source_revision=1,
            created_by=author,
            created_at=NOW,
        )
    )

    page = harness.service.source_links(author, ["CUBI-CROSS"], now=harness.clock())

    assert page["links"] == {}
    assert page["unlinked"] == ("CUBI-CROSS",)


def test_deleting_the_source_project_empties_the_field(harness: Harness) -> None:
    """p.24: "The link is deleted from the source project field in the reflection."

    CUBI has no delete-project surface yet, so the row is removed the way the store would
    remove it. The column has to stop naming a source the session can no longer resolve,
    and it has to say why: an ``orphaned`` row is a stored link with a vanished source,
    which is not the same statement as a row that was never a reflection.
    """

    author = _author(harness)
    _seed_source(harness, author)
    reflection, _ = _two_reflections(harness, author)
    harness.connection.execute(
        "DELETE FROM preview_project WHERE tenant_id=? AND project_id=?",
        (PREVIEW_TENANT_ID, SOURCE),
    )
    harness.connection.commit()

    page = harness.service.source_links(author, [reflection], now=harness.clock())

    assert page["links"] == {}
    assert page["unlinked"] == ()
    assert page["orphaned"] == (reflection,)


def test_deleting_the_source_project_through_the_lifecycle_clears_the_link(
    harness: Harness,
) -> None:
    """p.24: the source's deletion removes the reflection's Source Project link.

    Deleting through the lifecycle service (DEC-023) removes the source and the stored
    link rows, so the surviving reflection is an ordinary project whose field is empty -
    an ``unlinked`` row rather than an ``orphaned`` link to a vanished source.
    """

    author = _author(harness)
    _seed_source(harness, author)
    first, second = _two_reflections(harness, author)

    result = harness.lifecycle.delete_project(author, SOURCE, now=harness.clock())

    assert result["deleted"] is True
    assert result["project_id"] == SOURCE
    with pytest.raises(ProjectLifecycleError) as missing:
        harness.lifecycle.get_project(author, SOURCE, now=harness.clock())
    assert str(missing.value) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
    assert harness.scenarios.get(PREVIEW_TENANT_ID, first) is None
    assert harness.scenarios.get(PREVIEW_TENANT_ID, second) is None
    assert harness.lifecycle.get_project(author, first, now=harness.clock()).status == "what_if"
    assert harness.lifecycle.get_project(author, second, now=harness.clock()).status == "what_if"

    page = harness.service.source_links(author, [first, second], now=harness.clock())
    assert page["links"] == {}
    assert page["orphaned"] == ()
    assert set(page["unlinked"]) == {first, second}


def test_a_shared_reference_project_cannot_be_deleted(harness: Harness) -> None:
    author = _author(harness)
    harness.create_project(author, "CUBI-DAM-001", "Shared Reference")
    harness.connection.execute(
        "INSERT INTO cubi_reference_project "
        "(tenant_id, project_id, source_sha256, project_revision, registered_at) "
        "VALUES (?,?,?,?,?)",
        (PREVIEW_TENANT_ID, "CUBI-DAM-001", "sha", 0, NOW.isoformat()),
    )
    harness.connection.commit()

    with pytest.raises(ProjectLifecycleError) as refused:
        harness.lifecycle.delete_project(author, "CUBI-DAM-001", now=harness.clock())

    assert str(refused.value) == "PROJECT_SHARED_REFERENCE_READ_ONLY"
    assert harness.store.get_for_tenant(PREVIEW_TENANT_ID, "CUBI-DAM-001") is not None


def test_deleting_an_unknown_project_is_denied(harness: Harness) -> None:
    author = _author(harness)
    _seed_source(harness, author)

    with pytest.raises(ProjectLifecycleError) as missing:
        harness.lifecycle.delete_project(author, "CUBI-NEVER-CREATED", now=harness.clock())

    assert str(missing.value) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
    assert harness.store.get_for_tenant(PREVIEW_TENANT_ID, SOURCE) is not None


def test_reading_the_column_writes_nothing_and_audits_nothing(harness: Harness) -> None:
    """A column read is not an event; the merge journal stays the only writer."""

    author = _author(harness)
    _seed_source(harness, author)
    first, second = _two_reflections(harness, author)
    harness.audit.events.clear()
    before = harness.store.get_for_tenant(PREVIEW_TENANT_ID, first)

    page = harness.service.source_links(
        author, [SOURCE, first, second], now=harness.clock()
    )
    again = harness.service.source_links(
        author, [SOURCE, first, second], now=harness.clock()
    )

    assert page["links"] == again["links"]
    assert harness.audit.events == [], f"a read was audited: {harness.audit.events}"
    assert harness.store.get_for_tenant(PREVIEW_TENANT_ID, first) == before


def test_an_empty_page_is_an_answer_not_an_error(harness: Harness) -> None:
    author = _author(harness)
    _seed_source(harness, author)

    page = harness.service.source_links(author, ["", None, SOURCE], now=harness.clock())

    assert page["requested"] == 1
    assert page["links"] == {}
    assert page["unlinked"] == (SOURCE,)


def test_the_reflection_is_created_assigned_to_the_sources_obs(
    harness: Harness,
) -> None:
    """p.24's create procedure: "assigning it to the appropriate OBS."

    CUBI asks the caller for no OBS node when reflecting, so the appropriate one is the
    source's own assignment, carried through the lifecycle service (which validates the
    node) rather than written to a column afterwards.
    """

    author = _author(harness)
    harness.repositories.obs_nodes.upsert(
        P6OBSNode(
            tenant_id=PREVIEW_TENANT_ID,
            obs_id="OBS-CIVIL",
            code="CIVIL",
            name="Civil Works",
            sequence_number=0,
        )
    )
    harness.lifecycle.create_project(
        author, SOURCE, "Tower Block A", obs_id="OBS-CIVIL", now=harness.clock()
    )
    source = harness.lifecycle.get_project(author, SOURCE, now=harness.clock())
    assert source.obs_id == "OBS-CIVIL"

    created = harness.service.create_reflection(author, SOURCE, now=harness.clock())
    reflection_id = created["scenario"]["project_id"]

    reflection = harness.store.get_for_tenant(PREVIEW_TENANT_ID, reflection_id)
    assert reflection is not None and reflection.obs_id == "OBS-CIVIL"
    assert reflection.obs_responsible_manager == source.obs_responsible_manager


def test_the_contributor_module_note_has_no_module_to_gate_yet(harness: Harness) -> None:
    """p.24: "users with Contributor module access (assigned using P6) can not add, delete,
    or edit WBS elements and they can not add or delete activities or delete resource
    assignments."

    CUBI's module inventory is the account's right to enter an environment
    (:data:`construction_pm.security_privileges.MODULES`), and it holds ``engineering`` and
    ``enterprise``. There is no Contributor module to gate against, so WBS and activity
    writes on a reflection travel the gates the product does have: membership on the
    project and the privilege matrix. That is recorded as DEC-016's documented divergence
    rather than as parity.

    The assertion is a pin, not a claim: if a Contributor module is ever added, this fails
    so p.24's sentence is read again instead of quietly becoming unenforced.
    """

    from construction_pm.security_privileges import MODULE_KEYS

    assert MODULE_KEYS == ("engineering", "enterprise"), MODULE_KEYS
    assert "contributor" not in [key.casefold() for key in MODULE_KEYS]
