"""PRO-004's three open decisions — D1, D4, D5 — taken against Help v26 and pinned.

The requirement row (matrix line 119) carried these three as questions, and the group-4 witness row
(matrix §2.1, 2026-12-22) left them "open exactly as the requirement cell states them". Under the
owner's standing directive that line 2 decides against Help v26 rather than wait, each is answered here
from the corpus, and the answer is pinned so a later change to either side has to pass this file.

Corpus (`docs/reference/help/engineering-v26/pages.txt`):

* printed p.16 of 61, *Suspend or resume an activity's progress* — "Indicate this interruption by
  specifying suspend and resume dates in the Status tab of Activity Details" (15181-15183); "When you
  enter a suspend or resume date, the activity is suspended or resumed at the beginning of the specified
  day" (15195-15196); the Tip "You can show suspend and resume dates as columns." (15211).
* printed p.4 of 68, the activity field dictionary — the Suspend Date / Resume Date entries, including
  "You can only enter a suspend date on Task Dependent and Resource Dependent activities." (10820-10830).
* the only Activity Status values the chapter bodies ever name are *Completed*, *In Progress* and
  *Not Started* (22265, 22296, 22314), as the three values the Activity Status filter offers.

D1 (is a suspended activity a display state?) is answered **yes, derived**: Help states the interruption
as two dates and never adds a fourth status, so the model's three-value `ActivityStatus` is the released
vocabulary and `status` must not move when the pair is written.

D4 (do the two columns ship visible?) is answered **no, offered**: Help's sentence is permissive ("can
show"), so the default Activity Table layout excludes the pair while both curated catalogues and the
field registry carry them, which is what makes the Columns dialog able to offer them.

D5 (does the type refusal share the persistence error family?) is answered **yes**: the Task Dependent /
Resource Dependent rule is raised by the canonical module, refused by the store before anything is
written, and served by the route under the one released code string — not a seventh one.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from pathlib import Path
import sqlite3

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    ActivityPersistenceError,
    SQLiteActivityMasterRepository,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.importing.reference_projects import ACTIVITY_STATUSES
from construction_pm.p6_field_registry import get_field
from construction_pm.p6_layout_defaults import default_layout_columns
from construction_pm.p6_workspace_presentation import ACTIVITY_PRESENTATION_FIELD_IDS
from construction_pm.preview.fixtures import CURATED_FIELD_IDS
from construction_pm.scheduling.activity import ActivityStatus, ActivityType
from construction_pm.scheduling.activity_suspend_resume import (
    SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT,
    suspend_resume_violation,
)
from construction_pm.scheduling.time_duration import DurationUnit

SCOPE = BackendScope("T-PRO004D", "P-PRO004D", 3)
ACTUAL_START = date(2026, 11, 2)
SUSPEND = date(2026, 11, 6)
RESUME = date(2026, 11, 9)
SUSPEND_PAIR = ("activity.suspend_date", "activity.resume_date")

_REPO_ROOT = Path(__file__).resolve().parents[1]
_LIFECYCLE_ROUTE = _REPO_ROOT / "src" / "construction_pm" / "http" / "project_lifecycle_routes.py"


def _record(**overrides: object) -> ActivityMaster:
    fields: dict[str, object] = {
        "scope": SCOPE,
        "activity_id": "A-SUS-D",
        "duration_value": Decimal("5"),
        "duration_unit": DurationUnit.WORKING_DAY,
        "actual_start": ACTUAL_START,
        "record_revision": 3,
        "activity_type": ActivityType.TASK_DEPENDENT,
        "status": ActivityStatus.IN_PROGRESS,
        "name": "Erect structural steel",
    }
    fields.update(overrides)
    return ActivityMaster(**fields)  # type: ignore[arg-type]


def _store() -> SQLiteActivityMasterRepository:
    return SQLiteActivityMasterRepository(sqlite3.connect(":memory:"))


def test_d1_the_suspension_is_two_dates_and_the_status_keeps_helps_three_values() -> None:
    """D1: "Indicate this interruption by specifying suspend and resume dates" — not by a new status.

    Help's own status vocabulary, as far as the corpus states it, is the three values the filter
    examples name. ``ActivityStatus`` therefore stays three-valued, the word "Suspended" is not a value
    it will accept, and writing the pair leaves ``status`` where it was.
    """
    assert {status.value for status in ActivityStatus} == {"Not Started", "In Progress", "Completed"}
    with pytest.raises(ValueError):
        ActivityStatus.from_p6_value("Suspended")

    repository = _store()
    before = repository.save(_record())
    after = repository.save(
        _record(record_revision=before.record_revision, suspend_date=SUSPEND, resume_date=RESUME),
        expected_revision=before.record_revision,
    )
    assert after.status is ActivityStatus.IN_PROGRESS
    assert after.suspend_date == SUSPEND and after.resume_date == RESUME
    read_back = repository.get(SCOPE, "A-SUS-D")
    assert read_back is not None
    assert read_back.status is ActivityStatus.IN_PROGRESS
    assert (read_back.suspend_date, read_back.resume_date) == (SUSPEND, RESUME)


def test_d1_the_reference_import_vocabulary_stays_a_booked_divergence() -> None:
    """The import validator accepts one status the scheduling model refuses, and this file says so.

    ``reference_projects.ACTIVITY_STATUSES`` carries "Suspended" (line 44) because a reference workbook
    may state a suspension in its Status column, while ``ActivityStatus`` — the vocabulary the served
    schedule speaks — has D1's three values. The pair is a recorded divergence owned by the engine's
    line, not a defect this unit silently repairs: this test exists so that whoever unifies the two
    vocabularies has to come back to matrix line 119 and say which side moved.
    """
    wider = ACTIVITY_STATUSES - {status.value for status in ActivityStatus}
    assert wider == {"Suspended"}


def test_d4_the_pair_is_offered_by_every_catalogue_and_absent_from_the_default_layout() -> None:
    """D4: "You can show suspend and resume dates as columns" — capability, not a shipped default.

    So the two ids are absent from the canonical default layout (the set the Activities window starts
    from and the Columns dialog's Default action restores) and present in both curated catalogues and
    the registry, which is what lets the dialog offer them without the first paint carrying them.
    """
    default_ids = [column.field_id for column in default_layout_columns("activity")]
    assert default_ids, "the default Activity Table layout came back empty"
    for field_id in SUSPEND_PAIR:
        assert field_id not in default_ids
        assert field_id in CURATED_FIELD_IDS
        assert field_id in ACTIVITY_PRESENTATION_FIELD_IDS

    registry = {
        "activity.suspend_date": "Suspend Date",
        "activity.resume_date": "Resume Date",
    }
    for field_id, display_name in registry.items():
        field = get_field(field_id)
        assert field.display_name == display_name
        assert field.writable and not field.computed, "the Status tab's dates are entered, not derived"


def test_d5_the_type_rule_is_the_canonical_module_and_refuses_before_anything_is_written() -> None:
    """D5: the type refusal is the same error family as the ordering refusals, with no half-write.

    The canonical module names the code, the store refuses the record carrying it, and the row on disk
    is left exactly as it was — same dates, same type, same revision — which is the property the group-4
    browser witness reads back as "nothing half-wrote".
    """
    assert suspend_resume_violation(
        actual_start=ACTUAL_START,
        actual_finish=None,
        suspend_date=SUSPEND,
        resume_date=None,
        activity_type=ActivityType.LEVEL_OF_EFFORT,
    ) == SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT

    repository = _store()
    stored = repository.save(_record())
    with pytest.raises(ActivityPersistenceError, match=SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT):
        repository.save(
            _record(
                record_revision=stored.record_revision,
                activity_type=ActivityType.LEVEL_OF_EFFORT,
                suspend_date=SUSPEND,
            ),
            expected_revision=stored.record_revision,
        )
    refused = repository.get(SCOPE, "A-SUS-D")
    assert refused is not None
    assert refused.suspend_date is None and refused.resume_date is None
    assert refused.activity_type is ActivityType.TASK_DEPENDENT
    assert refused.record_revision == stored.record_revision


def test_d5_the_route_speaks_only_released_suspend_resume_codes() -> None:
    """The route states the rule with its own code instead of surfacing a persistence failure.

    That is deliberate (its comment says so), but a second vocabulary in the HTTP layer is exactly how
    the deployed client's localisation would drift, so the scan below fails if the file ever raises a
    suspend/resume code the canonical module does not declare.
    """
    source = _LIFECYCLE_ROUTE.read_text(encoding="utf-8")
    # Match every quoted SCREAMING token in the file and keep the suspend/resume ones, rather than
    # building the words into the pattern: a code that *starts* with SUSPEND would slip past
    # "[A-Z0-9_]*SUSPEND", which is the exact miss this scan exists to close.
    named = {
        token
        for token in re.findall(r'"([A-Z][A-Z0-9_]{3,})"', source)
        if "SUSPEND" in token or "RESUME" in token
    }
    assert named == {SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT}, named
