"""Application boundary: the project's assigned baseline -> Check Schedule's baseline facts.

Help's Check Schedule puts three analyses on the project baseline: the percentage of activities
"scheduled to finish later than the corresponding activity in the project baseline", with a second
clause for an activity that has no counterpart - "it is considered to fail this test if its remaining
early finish date is later than its planned finish date" (engineering-v26 pages.txt:30742-30749, printed
p. 52 of 187); the list of "activities missing from the assigned baseline" the report prints by project,
activity id and name (pages.txt:16235 and :16293-16294, printed p. 34 and p. 36 of 61); and the Baseline
Execution Index, "the number of completed activities in the project against the number of baseline
activities calculated to finish before the open project's data date" (pages.txt:30750-30764, printed
p. 52 of 187). None of the three is answerable from an immutable schedule snapshot: baseline windows
live in their own revision-scoped table, and which baseline is *the* project baseline is an assignment,
not a schedule input.

So this module reads, and only reads, what the analyses need:

* the assigned project baseline comes from ``P6BaselineAssignmentAPI.project_baseline_source``, the
  same authorized read Tools > Summarize uses to decide whether baseline rows may be rolled at all
  (summarize.py:811), so the check and the rollup can never disagree about which baseline is current;
* the per-activity windows come from ``P6BaselineActivityAPI.list``, which answers the persisted
  ``planned_finish`` for one baseline id under ``PROJECT_READ`` and refuses a baseline that is gone.
  The same rows are listed twice over on purpose: ``finishes`` for the analyses that compare a date,
  ``covered`` for the ones that only ask whether the baseline holds a row for the activity at all;
* an unassigned slot is a distinct answer from an unreadable one. ``{"assigned": False, ...}`` means
  the project has no project baseline: the analysis reports itself as not run rather than comparing
  every activity against nothing. A read that failed, or a composition with no seam at all, returns
  ``None`` and says the same thing - which is why this module never guesses a baseline, sorts the
  list, or picks the newest snapshot on its own.

No date, no float and no calculation identity is touched: like the Resource / Cost seam beside it,
this is a check-only read beside the snapshot.
"""

from __future__ import annotations

from typing import Callable, Mapping

from .backend_p0.models import BackendScope
from .application.authorization import AuthorizationContext
from .p6_baseline_activity_api import P6BaselineActivityAPI
from .p6_baseline_assignment_api import P6BaselineAssignmentAPI
from .p6_baseline_assignment import BASELINE_SOURCE_BASELINE
from .scheduling.schedule_checks import BASELINE_FACT_KEYS

#: What one answered read states: whether the project has a baseline at all, which one, and the
#: finish date it gives each activity. The key list lives in the check layer - the same direction the
#: Resource / Cost seam imports ``ASSIGNMENT_COUNT_KEYS`` - so the writer and the reader of these
#: facts cannot drift apart, and this module re-exports it for callers that build a payload by hand.

#: A seam the schedule query provider calls per answered query: scope plus authorized caller in,
#: one baseline-fact mapping (or ``None`` when nothing could be read) out.
BaselineFactsResolver = Callable[
    [BackendScope, AuthorizationContext], Mapping[str, object] | None
]


def _trimmed(value: object) -> str:
    return "" if value is None else str(value).strip()


def build_schedule_baseline_facts_resolver(
    baseline_assignment_api: P6BaselineAssignmentAPI | None,
    baseline_activity_api: P6BaselineActivityAPI | None,
) -> BaselineFactsResolver | None:
    """Bind the two authorized reads into one Late Activities fact seam, or refuse to half-answer.

    The slot and the windows are separate stores for a reason - an operator assigns a baseline without
    recapturing it - so a composition that can read only one of them cannot say what the analysis
    means. ``None`` is therefore the honest return when either side is unwired, and the check layer
    reports the analysis as unrun instead of scoring a project against a baseline nobody read.
    """
    if baseline_assignment_api is None or baseline_activity_api is None:
        return None

    def resolve(
        scope: BackendScope, auth_context: AuthorizationContext
    ) -> Mapping[str, object] | None:
        source = baseline_assignment_api.project_baseline_source(
            scope, auth_context=auth_context
        )
        baseline_id = _trimmed((source or {}).get("baseline_id"))
        if not baseline_id:
            # Nothing assigned is an answer, not a failure: the analysis declines and says why.
            return {"assigned": False, "baseline_id": None, "finishes": {}, "covered": []}
        if _trimmed((source or {}).get("kind")) != BASELINE_SOURCE_BASELINE:
            # The slot may point at the current project data rather than a captured baseline
            # (p6_baseline_assignment.py:51-53). Comparing a schedule with its own live dates would
            # report every activity on time, so this is treated as having no baseline to compare.
            return {"assigned": False, "baseline_id": None, "finishes": {}, "covered": []}
        listed = baseline_activity_api.list(
            scope, baseline_id, auth_context=auth_context
        )
        rows = listed.get("activities") if isinstance(listed, dict) else None
        if not isinstance(rows, (list, tuple)):
            return None
        finishes: dict[str, str] = {}
        covered: list[str] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            activity_id = _trimmed(row.get("activity_id"))
            if not activity_id:
                continue
            # The row exists whether or not it carries a window, and the two baseline analyses ask
            # different questions about it: "is this activity in the assigned baseline at all" versus
            # "what date did the baseline give it". Recording coverage separately is what stops the
            # first question from being answered with the second one's blanks.
            covered.append(activity_id)
            finish = _trimmed(row.get("planned_finish"))
            if not finish:
                # A baseline row that carries no finish cannot answer either half of the Late
                # Activities pass rule; the activity then falls to Help's no-counterpart clause rather
                # than being compared against a blank date - but it is still a row the baseline holds.
                continue
            finishes[activity_id] = finish
        return {
            "assigned": True,
            "baseline_id": baseline_id,
            "finishes": finishes,
            "covered": covered,
        }

    return resolve


__all__ = [
    "BASELINE_FACT_KEYS",
    "BaselineFactsResolver",
    "build_schedule_baseline_facts_resolver",
]
