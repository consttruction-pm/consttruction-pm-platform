"""The composed application's clock is optional, and every consumer proves it.

``build_project_lifecycle_wsgi_app`` takes ``clock: Clock | None = None`` and forwards it
to eight families (Apply Actuals, Update Progress, Status Update, Top-Down Estimation,
Comparisons, Job Services, Project Website and the scenario services). The preview runtime
hands a ``PreviewClock`` because its fixtures need one written moment; the deployed call
hands none, which is a measured difference between the two surfaces and -- unlike the
missing ``backup_api`` or ``cost_inputs_resolver`` -- not a defect: the deployment has no
fake time to pin, and each of its eight consumers reads real UTC when no clock arrives.
Leaving the keyword out is therefore the honest shape, and this module keeps it that way.

The legs are behavioural, not status codes. Each service is built without a clock and asked
for the moment it would stamp a run with: an unbound clock must return a timezone-aware
value close to real now rather than raising or returning ``None`` that lands in a timestamp
column. The last leg is the invariant behind all of them: inside the composition, every
``clock.now`` sits in an expression that first tests ``clock is not None``, so a future
consumer cannot turn the deployed omission into an ``AttributeError`` on one route.
"""

from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

import pytest

from construction_pm.apply_actuals_api import ApplyActualsService
from construction_pm.comparisons_api import ComparisonsError, ComparisonsService
from construction_pm.job_services import JobServiceService
from construction_pm.project_website import _now_iso
from construction_pm.update_progress_api import UpdateProgressService

REPO = Path(__file__).resolve().parents[1]
COMPOSITION = REPO / "src" / "construction_pm" / "http" / "production_composition.py"


def _fresh(service) -> datetime:
    """The service's own stamp, with no clock bound anywhere."""

    moment = service._now()
    assert isinstance(moment, datetime), moment
    assert moment.tzinfo is not None, "a naive run timestamp would sort wrong"
    delta = abs((datetime.now(timezone.utc) - moment).total_seconds())
    assert delta < 120, delta
    return moment


def test_update_progress_stamps_a_run_without_a_bound_clock() -> None:
    service = UpdateProgressService(settings=None, activities=None, runs=None, clock=None)
    _fresh(service)


def test_apply_actuals_stamps_a_run_without_a_bound_clock() -> None:
    service = ApplyActualsService(
        settings=None,
        activities=None,
        periods=None,
        actuals=None,
        runs=None,
        clock=None,
    )
    _fresh(service)


def test_job_services_and_the_website_register_read_real_utc_when_unbound() -> None:
    """The two remaining shapes: a defaulted callable and a defaulted helper argument."""

    service = JobServiceService(register=None, clock=None)
    moment = service._clock()
    assert isinstance(moment, datetime) and moment.tzinfo is not None, moment
    assert abs((datetime.now(timezone.utc) - moment).total_seconds()) < 120, moment
    stamp = _now_iso(None)
    assert datetime.fromisoformat(stamp).tzinfo is not None, stamp


def test_comparisons_answers_a_scope_read_without_a_bound_clock() -> None:
    """The comparisons window passes ``now`` only when a clock arrived.

    The leg keeps that contract visible: an unbound service must not hand ``None`` into
    the engine's ``now`` parameter, it must leave the keyword out so the engine stamps
    the recorded run itself.
    """

    recorded: dict[str, object] = {}

    class _Differences:
        def compare(self, session_id, project_id, *, group_by, persist, **kwargs):
            recorded.update(kwargs)
            recorded["persist"] = persist
            return {
                "contract_version": "p6-scenario-diff.v1",
                "tenant_id": "T-1",
                "project_id": project_id,
                "run": {"run_id": "CMP-1"},
                "result": {"sources": {"compared": {"tenant_id": "T-1", "project_id": project_id}}},
            }

    service = ComparisonsService(differences=_Differences(), runs=None, clock=None)
    payload = service.record(
        session_id="s1",
        project_id="P-1",
        tenant_id="T-1",
        actor_user_id="u1",
        group_by="activity",
    )
    assert payload["run"]["run_id"] == "CMP-1", payload
    assert "now" not in recorded, recorded

    # The same read with no clock still proves the scope it was answered for, which is the
    # tenant check this service owns independently of the timestamp.
    class _WrongScope(_Differences):
        def compare(self, session_id, project_id, *, group_by, persist, **kwargs):
            return {
                "contract_version": "p6-scenario-diff.v1",
                "run": {"run_id": "CMP-2"},
                "result": {"sources": {"compared": {"tenant_id": "T-2", "project_id": "P-2"}}},
            }

    crossed = ComparisonsService(differences=_WrongScope(), runs=None, clock=None)
    with pytest.raises(ComparisonsError) as raised:
        crossed.record(
            session_id="s1",
            project_id="P-1",
            tenant_id="T-1",
            actor_user_id="u1",
            group_by="activity",
        )
    assert raised.value.code == "COMPARISONS_CROSS_SCOPE", raised.value


# ------------------------------------------------------------------- the composition rule


def _none_test(node: ast.AST) -> str | None:
    """``"is"`` / ``"is not"`` when the expression tests ``clock`` against ``None``."""

    if not isinstance(node, ast.Compare) or not isinstance(node.left, ast.Name):
        return None
    if node.left.id != "clock" or len(node.ops) != 1:
        return None
    comparator = node.comparators[0]
    if not (isinstance(comparator, ast.Constant) and comparator.value is None):
        return None
    if isinstance(node.ops[0], ast.Is):
        return "is"
    if isinstance(node.ops[0], ast.IsNot):
        return "is not"
    return None


def _guarded_attribute_lines(tree: ast.AST) -> tuple[set[int], set[int]]:
    """Every line that reads ``clock.now`` and every line that reads it behind a None test.

    Two spellings guard the read, and both put it in the branch that only runs when the
    clock arrived: ``clock=None if clock is None else clock.now`` and
    ``**({"clock": clock.now} if clock is not None else {})``.
    """

    reads: set[int] = set()
    guarded: set[int] = set()
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "now"
            and isinstance(node.value, ast.Name)
            and node.value.id == "clock"
        ):
            reads.add(node.lineno)
            current: ast.AST = node
            while current in parents:
                parent = parents[current]
                if isinstance(parent, ast.IfExp):
                    test = _none_test(parent.test)
                    if test == "is" and current is parent.orelse:
                        guarded.add(node.lineno)
                        break
                    if test == "is not" and id(current) in {
                        id(item) for item in ast.walk(parent.body)
                    }:
                        guarded.add(node.lineno)
                        break
                current = parent
    return reads, guarded


def test_every_forwarded_clock_read_is_guarded_in_the_composition() -> None:
    """The deployed omission is safe only while every ``clock.now`` is tested first."""

    tree = ast.parse(COMPOSITION.read_text(encoding="utf-8"))
    reads, guarded = _guarded_attribute_lines(tree)
    assert reads, "the composition no longer forwards a clock at all"
    assert reads == guarded, sorted(reads - guarded)
