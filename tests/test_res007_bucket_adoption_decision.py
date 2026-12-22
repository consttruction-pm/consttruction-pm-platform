"""RES-007 §5.2 — adopting an imported bucket, decided against Help v26 rather than left open.

The bundle that opened this row closed five of its items and parked one: *"Whether adoption through
PUT is the right verb for that transition, rather than a dedicated action, is the part that stays
owner-owned"* (`docs/workspace/evidence/line3-res007-future-buckets-2026-12-13/
res-007-future-bucket-planning-audit.md` §5.2). This unit takes that decision on the corpus, under
the owner's standing instruction that line 2 answers its own transferred share instead of waiting.

**The decision: the typed edit *is* the adoption, and no dedicated verb gets built.** Help describes
one gesture whose consequence is automatic, in the two places a reader of Ch.5 would look:

* printed p.43 of 68 (corpus 12978-12989), *Manually Planning Future Period Assignments* FAQ — "Can
  I manually enter future period values for an assignment that already has an assigned resource
  curve? **Yes.**" followed by the Note, "When you apply a resource curve to an assignment and then
  manually modify future period values for that assignment, the resource curve is removed from the
  assignment and the assignment is designated as a 'Manual' curve."
* printed p.53 of 68 (corpus 13543-13550), the Tip that opens the procedure — "You can apply a
  resource curve to an assignment before you enter/edit future period values for the assignment …
  Once you modify a resource curve's distribution, the curve is removed from the assignment."

Neither sentence names a second action. The chapter's own verb list stays the three the 'Edit Future
Periods' privilege grants — enter, modify, delete — and the flip out of the imported/curved state is
listed as a *consequence* of modifying, in the same breath. A dedicated "adopt" command would
therefore be a control the reference product does not have, and CUBI's
``origin="MANUAL"``-on-typed-write rule is the corpus-shaped implementation, so it stands.

What the corpus does say that this build does **not** do is recorded below rather than changed: an
*Update Existing* import is stated to **lose** manual buckets when the file carries none (printed
p.49 of 68, corpus 13301-13309), whereas CUBI answers a disagreeing import with 409
``IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE`` and keeps the typed number. The divergence is on the
import side, not the edit side, and the importer is not this row's code — it is booked there.

Nothing here promotes the row. ``WIRED_WRITE`` is a statement about the served bucket family and this
file is a pytest unit: no browser, no artifact, no status change.
"""

import inspect
import re
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentPeriodValue,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    SQLiteP6ResourceRepository,
)
from construction_pm.p6_resource_write_api import P6ResourceWriteAPI
from construction_pm.resources.future_periods import MANUAL_CURVE, assignment_curve

REPO_ROOT = Path(__file__).resolve().parents[1]
CORPUS = REPO_ROOT / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"
SCOPE = BackendScope("tenant-a", "project-a", 1)
ADOPTION_WORDS = re.compile(r"adopt|convert|takeover|take_over|unprotect|claim|promote", re.I)
BUCKET_SURFACE = (
    "src/construction_pm/p6_resource_write_api.py",
    "src/construction_pm/p6_resource_assignment_repository.py",
    "src/construction_pm/resources/future_periods.py",
    "src/construction_pm/http/project_lifecycle_routes.py",
)


class TransactionManager:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def transaction(self):
        yield


def auth(*, writer: bool = True) -> AuthorizationContext:
    roles = frozenset({"viewer", "planner"}) if writer else frozenset({"viewer"})
    return AuthorizationContext("tenant-a", "project-a", "u1", roles)


def hourly_rate() -> dict[str, Decimal]:
    """The assignment Help's own conversion example assumes: eight hours to a day."""

    return dict(
        units_per_time=Decimal("8"),
        units_per_time_period="hour",
        hours_per_units_time_period=Decimal("8"),
    )


def build_api():
    connection = sqlite3.connect(":memory:")
    manager = TransactionManager(connection)
    period_repository = SQLiteP6ResourceAssignmentPeriodRepository(connection)
    assignment_repository = SQLiteP6ResourceAssignmentRepository(connection)
    resources = SQLiteP6ResourceRepository(connection)
    resources.save(
        P6Resource(
            tenant_id="tenant-a",
            project_id="project-a",
            project_revision=1,
            resource_id="res-1",
            name="Crew",
        )
    )
    P6ResourceAssignmentApplicationService(assignment_repository, manager).save(
        P6ResourceAssignment(
            scope=SCOPE,
            assignment_id="ra-1",
            activity_id="act-1",
            resource_id="res-1",
            units=Decimal("40"),
            **hourly_rate(),
        )
    )
    service = P6ResourceAssignmentPeriodApplicationService(period_repository, manager)
    api = P6ResourceWriteAPI(
        service,
        default_project_policy(),
        resources,
        assignment_service=P6ResourceAssignmentApplicationService(assignment_repository, manager),
    )
    return connection, period_repository, service, api


def imported_bucket(period_start: str, *, units: str, cost: str = "100") -> P6ResourceAssignmentPeriodValue:
    """One bucket as the reference file leaves it: no origin is passed, so the column defaults to IMPORTED."""

    return P6ResourceAssignmentPeriodValue(
        scope=SCOPE,
        assignment_id="ra-1",
        activity_id="act-1",
        resource_id="res-1",
        period_start=period_start,
        units=Decimal(units),
        cost=Decimal(cost),
    )


def typed(api: P6ResourceWriteAPI, period_start: str, entry: str) -> dict:
    return api.plan_future_bucket(
        scope=SCOPE,
        assignment_id="ra-1",
        period_start=period_start,
        planned_units=entry,
        timescale="week",
        auth_context=auth(),
    )


# --------------------------------------------------------------- the corpus itself


def test_decision_the_corpus_offers_one_gesture_and_names_the_flip_as_its_result() -> None:
    """The two sentences the decision rests on are pinned in place, with their printed pages."""

    lines = CORPUS.read_text(encoding="utf-8", errors="replace").split("\n")

    def window(start: int, end: int) -> str:
        return " ".join(line.strip() for line in lines[start - 1 : end]).split()

    def as_text(start: int, end: int) -> str:
        return " ".join(" ".join(window(start, end)).split())

    faq = as_text(12978, 12989)
    assert "already has an assigned resource curve?" in faq
    assert "the resource curve is removed from the assignment and the assignment is designated as a 'Manual' curve." in faq
    assert "Page 43 of 68" in lines[13001]

    tip = as_text(13543, 13550)
    assert "before you enter/edit future period values for the assignment" in tip
    assert "Once you modify a resource curve's distribution, the curve is removed from the assignment." in tip
    assert "Page 53 of 68" in lines[13573]

    # And the same page states the grid's own affordance, which is what makes an
    # un-adoptable bucket visible rather than merely refused.
    grid = as_text(13551, 13552)
    assert "white background" in grid
    assert "gray background" in grid

    # The booked divergence: the import side of the same chapter.
    imports = as_text(13301, 13309)
    assert "You will lose manual future period buckets" in imports
    assert "You choose the Update Existing import action." in imports
    assert "manual future period buckets remain intact" in imports
    assert "Page 49 of 68" in lines[13335]


# --------------------------------------------------------------- the decided behaviour


def test_the_typed_edit_adopts_the_bucket_it_overwrites() -> None:
    """One write does both jobs: the user's number lands and the provenance becomes MANUAL."""

    _, repository, _, api = build_api()
    api.save_assignment_period(imported_bucket("2026-10-08", units="10"), auth_context=auth())
    assert repository.get(SCOPE, "ra-1", "2026-10-08").origin == "IMPORTED"

    result = typed(api, "2026-10-08", "2d")

    stored = repository.get(SCOPE, "ra-1", "2026-10-08")
    assert stored.origin == "MANUAL"
    assert stored.units == Decimal("16")  # "2d" at eight hours per day, printed p.54 of 68
    assert result["period"]["origin"] == "MANUAL"
    assert result["period"]["curve"] == MANUAL_CURVE == "Manual"


def test_adoption_is_per_cell_and_the_curve_designation_derives_from_the_origins() -> None:
    """Help's flip is an assignment-level effect reached cell by cell; the store keeps only the fact."""

    _, repository, service, api = build_api()
    api.save_assignment_period(imported_bucket("2026-10-08", units="10"), auth_context=auth())
    api.save_assignment_period(imported_bucket("2026-10-15", units="10"), auth_context=auth())

    origins = [item.origin for item in service.list(SCOPE, "ra-1")]
    assert origins == ["IMPORTED", "IMPORTED"]
    assert assignment_curve(origins) is None  # nobody typed, so nothing is called Manual

    typed(api, "2026-10-15", "3h")

    stored = {row.period_start: row for row in service.list(SCOPE, "ra-1")}
    assert stored["2026-10-08"].origin == "IMPORTED"
    assert stored["2026-10-15"].origin == "MANUAL"
    assert assignment_curve(row.origin for row in stored.values()) == MANUAL_CURVE
    assert repository.get(SCOPE, "ra-1", "2026-10-15").units == Decimal("3")


def test_an_identical_reimport_is_a_no_op_and_does_not_borrow_the_users_origin() -> None:
    """Re-writing the same bucket from the file is not an adoption, so provenance cannot drift."""

    _, repository, _, api = build_api()
    api.save_assignment_period(imported_bucket("2026-10-08", units="10"), auth_context=auth())
    api.save_assignment_period(imported_bucket("2026-10-08", units="10"), auth_context=auth())

    assert repository.get(SCOPE, "ra-1", "2026-10-08").origin == "IMPORTED"


def test_a_disagreeing_import_refuses_on_both_sides_of_the_adoption() -> None:
    """Before it, the file cannot be overtyped silently; after it, the file cannot erase the typing.

    The second half is Help's 'manual future period buckets remain intact' half of printed p.49 of 68,
    reached through the edit route rather than the importer.
    """

    _, repository, _, api = build_api()
    api.save_assignment_period(imported_bucket("2026-10-08", units="10"), auth_context=auth())

    with pytest.raises(ValueError, match="IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"):
        api.save_assignment_period(imported_bucket("2026-10-08", units="12"), auth_context=auth())
    assert repository.get(SCOPE, "ra-1", "2026-10-08").units == Decimal("10")

    typed(api, "2026-10-08", "2d")
    with pytest.raises(ValueError, match="IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"):
        api.save_assignment_period(imported_bucket("2026-10-08", units="99"), auth_context=auth())
    assert repository.get(SCOPE, "ra-1", "2026-10-08").units == Decimal("16")


def test_delete_is_the_adopted_buckets_second_verb_and_not_the_imported_ones() -> None:
    """Help's three verbs arrive in an order: a file's bucket is neither editable nor deletable until typed."""

    _, repository, _, api = build_api()
    api.save_assignment_period(imported_bucket("2026-10-22", units="5", cost="50"), auth_context=auth())

    with pytest.raises(ValueError, match="IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"):
        api.delete_future_bucket(
            scope=SCOPE, assignment_id="ra-1", period_start="2026-10-22", auth_context=auth()
        )
    assert repository.get(SCOPE, "ra-1", "2026-10-22") is not None

    typed(api, "2026-10-22", "4h")
    result = api.delete_future_bucket(
        scope=SCOPE, assignment_id="ra-1", period_start="2026-10-22", auth_context=auth()
    )
    assert result["deleted"] is True
    assert repository.get(SCOPE, "ra-1", "2026-10-22") is None


def test_adoption_is_a_write_so_the_privilege_answers_before_the_row_moves() -> None:
    """A reader cannot reach the flip, which is what keeps it inside 'Edit Future Periods'."""

    _, repository, _, api = build_api()
    api.save_assignment_period(imported_bucket("2026-10-08", units="10"), auth_context=auth())

    with pytest.raises(AuthorizationError, match="RESOURCE_WRITE_NOT_AUTHORIZED"):
        api.plan_future_bucket(
            scope=SCOPE,
            assignment_id="ra-1",
            period_start="2026-10-08",
            planned_units="2d",
            timescale="week",
            auth_context=auth(writer=False),
        )
    assert repository.get(SCOPE, "ra-1", "2026-10-08").origin == "IMPORTED"


# --------------------------------------------------------------- the tripwires


def test_no_dedicated_adoption_verb_exists_on_the_bucket_surface() -> None:
    """If a separate adopt/convert command is ever built, this fails and the decision gets re-read.

    Three independent locks: no method named for adoption on either service or the repository, no
    adoption flag on the write the grid already makes, and no fifth verb or third sub-path on the
    route family that serves it.
    """

    for subject in (
        P6ResourceWriteAPI,
        P6ResourceAssignmentPeriodApplicationService,
        SQLiteP6ResourceAssignmentPeriodRepository,
    ):
        named = [name for name in vars(subject) if ADOPTION_WORDS.search(name)]
        assert named == [], f"{subject.__name__} grew an adoption-named member: {named}"

    parameters = inspect.signature(P6ResourceWriteAPI.plan_future_bucket).parameters
    assert not [name for name in parameters if ADOPTION_WORDS.search(name)], parameters

    routes = (REPO_ROOT / "src" / "construction_pm" / "http" / "project_lifecycle_routes.py").read_text(
        encoding="utf-8"
    )
    handler = routes.split("def _handle_future_bucket_route", 1)[1].split("\n    def ", 1)[0]
    assert 'method not in {"POST", "PUT", "PATCH", "DELETE"}' in handler
    assert 'parts not in (["plan"], ["spread"])' in handler
    for path in BUCKET_SURFACE:
        source = (REPO_ROOT / path).read_text(encoding="utf-8", errors="replace")
        assert "/adopt" not in source, path
        assert "resource-assignment-periods/convert" not in source, path
