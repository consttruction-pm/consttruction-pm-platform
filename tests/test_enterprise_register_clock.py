"""The Enterprise register windows must authenticate with a UTC-aware now.

``ProjectLifecycleAPI.get_session``/``open_project`` refuse a naive ``now``
(``SessionError: NOW_MUST_BE_TIMEZONE_AWARE`` -- application/project_lifecycle.py). Every
route family in this line therefore calls ``self._now()`` once per request and hands the
result straight to that boundary, so a family whose no-clock fallback returns local naive
time is unreachable over HTTP on both engines: the deployed app answers
``401 SESSION_REQUIRED`` for a signed-in administrator. That is exactly how the tracking
layout, leveling log and Global Change windows behaved before TRK-002, and only the live
HTTP witness caught it, because every offline composition test injects a clock.

These tests pin the rule offline so it cannot regress silently:

* each family's fallback is timezone-aware, in UTC, and current;
* an injected clock still wins, so tests keep their deterministic time;
* no route module in the HTTP layer grows a second naive ``_now()`` fallback, checked
  against the source rather than a hand-kept list, so a seventh family inherits the rule.
"""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from construction_pm.http.apply_actuals_routes import ApplyActualsHttpRoutes
from construction_pm.http.comparisons_routes import ComparisonsHttpRoutes
from construction_pm.http.global_change_definition_routes import (
    GlobalChangeDefinitionHttpRoutes,
)
from construction_pm.http.global_change_routes import GlobalChangeHttpRoutes
from construction_pm.http.leveling_log_routes import LevelingLogHttpRoutes
from construction_pm.http.project_checker_routes import ProjectCheckerHttpRoutes
from construction_pm.http.tracking_layout_routes import TrackingLayoutHttpRoutes

HTTP_DIR = Path(__file__).resolve().parents[1] / "src" / "construction_pm" / "http"

FAMILIES = [
    pytest.param(TrackingLayoutHttpRoutes, id="tracking-layouts"),
    pytest.param(LevelingLogHttpRoutes, id="leveling-log"),
    pytest.param(GlobalChangeHttpRoutes, id="global-changes"),
    pytest.param(GlobalChangeDefinitionHttpRoutes, id="global-change-definitions"),
    pytest.param(ApplyActualsHttpRoutes, id="apply-actuals"),
    pytest.param(ComparisonsHttpRoutes, id="comparisons"),
    # The Project Checker dialog answers 401 SESSION_REQUIRED on this fallback, and every
    # offline composition test for it injects a clock, so only these guards see the default.
    pytest.param(ProjectCheckerHttpRoutes, id="project-checker"),
]


class _Holder:
    """Just the ``_clock`` attribute ``_now`` reads, without a full constructor."""

    def __init__(self, clock):
        self._clock = clock


class _FixedClock:
    def __init__(self, moment: datetime):
        self._moment = moment

    def now(self) -> datetime:
        return self._moment


@pytest.mark.parametrize("routes", FAMILIES)
def test_the_no_clock_fallback_is_timezone_aware_utc(routes) -> None:
    moment = routes._now(_Holder(None))

    assert moment.tzinfo is not None, (
        f"{routes.__name__} handed a naive now to the session boundary; the deployed "
        "register window answers 401 SESSION_REQUIRED for a signed-in user"
    )
    assert moment.utcoffset() == timedelta(0), moment.utcoffset()
    # UTC, not merely "some" zone: the register stamps sort as text and the deployment
    # compares them against session expiry, so a local zone would be a silent shift.
    assert datetime.now(timezone.utc) - moment <= timedelta(minutes=5), moment


@pytest.mark.parametrize("routes", FAMILIES)
def test_an_injected_clock_still_wins(routes) -> None:
    pinned = datetime(2026, 10, 25, tzinfo=timezone.utc)

    assert routes._now(_Holder(_FixedClock(pinned))) == pinned


def _now_functions() -> list[tuple[str, ast.FunctionDef]]:
    found: list[tuple[str, ast.FunctionDef]] = []
    for module in sorted(HTTP_DIR.glob("*.py")):
        tree = ast.parse(module.read_text(encoding="utf-8"), filename=str(module))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_now":
                found.append((module.name, node))
    return found


def test_every_route_family_resolves_now_through_a_clock() -> None:
    """Guard the rule for families this file does not import.

    A ``_now`` may delegate to an injected clock and must otherwise return an aware UTC
    time; the bare ``datetime.now()`` and ``datetime.utcnow()`` forms are naive by
    construction, which is what made the registers unreachable.
    """
    functions = _now_functions()
    assert functions, "no _now fallback found under the HTTP layer; the guard drifted"

    offenders: list[str] = []
    for module_name, function in functions:
        for call in ast.walk(function):
            if not isinstance(call, ast.Call):
                continue
            callee = call.func
            if not isinstance(callee, ast.Attribute):
                continue
            # Only the standard-library factory is naive by construction; ``self._clock.now()``
            # is the whole point of the fallback and must not be flagged.
            owner = callee.value
            if not (isinstance(owner, ast.Name) and owner.id == "datetime"):
                continue
            if callee.attr == "utcnow":
                offenders.append(f"{module_name}: {function.name} -> datetime.utcnow()")
            elif callee.attr == "now" and not call.args and not call.keywords:
                offenders.append(f"{module_name}: {function.name} -> datetime.now()")

    assert not offenders, sorted(offenders)
