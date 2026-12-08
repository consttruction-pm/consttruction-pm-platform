"""Service behind the Comparisons window (CUBI-003).

Scope discipline first: every rule that decides *what counts as a difference* lives in
:mod:`construction_pm.scenario_diff` (the scenario line's engine) and this module never
restates one. There is no field table, no status derivation, no grouping algorithm and no
identity-matching rule here. What this service adds is exactly the three things a transport
needs and an engine should not care about:

1. **shape** — the engine returns ``{"contract_version", "kind", "run", "result"}``; the
   window needs a stable ``p6-comparisons.v1`` envelope around it, plus the history rows a
   saved-run picker lists;
2. **scope** — the caller's tenant and project are re-checked against what the engine
   answered, so a routing mistake cannot show one tenant's comparison in another tenant's
   window;
3. **refusal** — a stored difference run is immutable, and applying it is *not* this
   window's job. :meth:`ComparisonsService.refuse_mutation` and
   :meth:`ComparisonsService.refuse_apply` say so in code rather than in a comment.

Help basis (Oracle Primavera Cloud Portal Help v26, G57535-02):

* Activities Window, ``docs/reference/help/engineering-v26/pages.txt`` page index 738
  (printed "Page 2 of 79"): "Compare projects against each other or against their baselines
  in an additional activities column". That is the Engineering-side comparison command, and
  it is a *view*: nothing on that page lets a comparison change a project.
* Preview Changes to Project dialog box, page index 633 (printed "Page 112 of 187"): "choose
  which changes made to a reflection should be merged into the source project". That is the
  merge step, and it is a different dialog -- served by the scenario line's
  ``POST /api/projects/<id>/scenario/merge`` routes, which this window links to instead of
  duplicating.
* the same dialog's field list, page index 634 (printed "Page 113 of 187"): *Group Changes
  by* (Subject Area / Activity), the four *Status* values (Added, Updated, Not in Reflection,
  Duplicate Record), *Field*, *Value before merging* (source) and *Value after merging*
  (reflection). Those are the engine's ``grouped()``, ``status``, ``fields`` and
  ``before``/``after`` -- surfaced unchanged, which is why a comparison read here and a merge
  preview cannot disagree.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Mapping, Protocol

from .scenario_api import ScenarioError
from .scenario_diff import (
    COMPARED_DOMAINS,
    DIFF_SERVICE_VERSION,
    GROUP_BY_ACTIVITY,
    GROUP_BY_SUBJECT_AREA,
    HELP_STATUS_LABEL,
    NOT_COMPARED_DOMAINS,
    ScenarioDifferenceService,
)
from .scenario_repository import (
    RUN_DIFFERENCE,
    ScenarioPersistenceError,
)

#: Both engine layers refuse with their own exception types: the services use
#: ``ScenarioError``, the store uses ``ScenarioPersistenceError``. Neither reaches the
#: transport raw; :meth:`ComparisonsService._translate` is the only place they are read.
_ENGINE_EXCEPTIONS = (ScenarioError, ScenarioPersistenceError)

COMPARISONS_CONTRACT = "p6-comparisons.v1"
COMPARISONS_NAMESPACE = "comparisons"

#: ``/p6/comparisons/history`` returns newest first; the engine's own list is oldest first.
DEFAULT_HISTORY_LIMIT = 50
HISTORY_LIMIT_MAX = 200

HELP_BASIS: dict[str, dict[str, object]] = {
    "compare_column": {
        "document": "G57535-02",
        "chapter": "Activities Window",
        "page_index": 738,
        "printed": "Page 2 of 79",
    },
    "merge_dialog": {
        "document": "G57535-02",
        "chapter": "Preview Changes to Project dialog box",
        "page_index": 633,
        "printed": "Page 112 of 187",
    },
    "difference_grid": {
        "document": "G57535-02",
        "chapter": "Preview Changes to Project dialog box",
        "page_index": 634,
        "printed": "Page 113 of 187",
    },
}

# What each engine refusal means at this boundary. The engine's code is kept in the detail
# so a client can still tell which rule fired; the transport code is the window's own
# vocabulary, stable across engine refactors.
_ENGINE_REFUSALS: dict[str, tuple[str, int]] = {
    "SCENARIO_NOT_A_REFLECTION": ("COMPARISONS_NOT_A_REFLECTION", 409),
    "SCENARIO_GROUP_BY_UNKNOWN": ("COMPARISONS_GROUP_BY", 400),
    "SCENARIO_CROSS_TENANT_LINK": ("COMPARISONS_CROSS_TENANT", 403),
    "SCENARIO_RUN_WRITE_FAILED": ("COMPARISONS_RUN_WRITE_FAILED", 500),
    "SCENARIO_NOT_FOUND": ("COMPARISONS_RUN_NOT_FOUND", 404),
    # The store's own immutability rule: an identical recomputation replays the row, a
    # different payload under a taken id is refused rather than allowed to overwrite.
    "SCENARIO_RUN_IMMUTABLE": ("COMPARISONS_IMMUTABLE", 409),
}

# The store rejects a blank identifier with SCENARIO_INVALID_<field>; one window code says
# "you asked about something that has no name here", whatever field it was.
_IDENTIFIER_REFUSAL = ("COMPARISONS_IDENTIFIER", 400)


class ComparisonsError(ValueError):
    """Raised when the Comparisons window cannot answer."""

    def __init__(self, code: str, detail: str | None = None, status: int = 400) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        self.status = status


class DifferenceRunStore(Protocol):
    """The read side of the scenario run store the engine writes to.

    Only ``get_run`` and ``list_runs`` are used, and only with the caller's own tenant, so
    this window can list and reopen stored runs without being able to write one through a
    side door. ``insert_run`` stays behind :meth:`ScenarioDifferenceService.compare`.
    """

    def get_run(self, tenant_id: str, run_id: str) -> Any: ...

    def list_runs(self, tenant_id: str, scenario_project_id: str, *, kind: str) -> tuple[Any, ...]: ...


class ComparisonsService:
    """Reads the engine's difference run for one reflection; records it on request."""

    def __init__(
        self,
        *,
        differences: ScenarioDifferenceService,
        runs: DifferenceRunStore,
        clock: Callable[[], datetime] | None = None,
        audit_recorder: Any | None = None,
    ) -> None:
        self._differences = differences
        self._runs = runs
        self._clock = clock
        self._audit_recorder = audit_recorder

    # -- reads ------------------------------------------------------------
    def view(
        self,
        *,
        session_id: str,
        project_id: str,
        tenant_id: str,
        actor_user_id: str,
        group_by: str = GROUP_BY_ACTIVITY,
    ) -> dict[str, Any]:
        """The grid as it stands right now, without banking a run.

        ``persist=False`` is the point: opening a window is not an event worth an audit
        row. The engine still returns the ``run_id`` and ``result_hash`` this state would be
        stored under, so a client can show what recording would bank; because the payload
        carries its capture instant, the two match only when the record happens at the same
        clock tick as the view (see :meth:`record`).
        """

        payload = self._compare(
            session_id=session_id,
            project_id=project_id,
            tenant_id=tenant_id,
            group_by=group_by,
            persist=False,
        )
        return {
            "contract_version": COMPARISONS_CONTRACT,
            "kind": "comparisons_view",
            "persisted": False,
            "engine_contract_version": payload["contract_version"],
            "project_id": project_id,
            "run": payload["run"],
            "result": payload["result"],
        }

    def latest(
        self,
        *,
        session_id: str,
        project_id: str,
        tenant_id: str,
        actor_user_id: str,
    ) -> dict[str, Any]:
        """Reopen the stored run instead of silently recomputing it (CMP-01 §167)."""

        try:
            payload = self._differences.latest_difference(session_id, project_id)
        except _ENGINE_EXCEPTIONS as exc:
            raise self._translate(exc) from exc
        if payload is None:
            raise ComparisonsError(
                "COMPARISONS_RUN_NOT_FOUND",
                f"no difference run has been recorded for {project_id} yet",
                status=404,
            )
        self._assert_scope(payload, tenant_id=tenant_id, project_id=project_id)
        return {
            "contract_version": COMPARISONS_CONTRACT,
            "kind": "comparisons_latest",
            "persisted": True,
            "engine_contract_version": payload["contract_version"],
            "project_id": project_id,
            "run": payload["run"],
            "result": payload["result"],
        }

    def history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> dict[str, Any]:
        """The recorded difference runs for this reflection, newest first.

        Rows carry the run identity and hash but not the payload:
        :meth:`ScenarioRun.as_dict` is already the "without the payload body" view, which is
        what keeps a picker cheap while ``result_hash`` still proves the stored payload.
        """

        if limit < 1 or limit > HISTORY_LIMIT_MAX:
            raise ComparisonsError("COMPARISONS_LIMIT", str(limit), status=400)
        try:
            runs = self._runs.list_runs(tenant_id, project_id, kind=RUN_DIFFERENCE)
        except _ENGINE_EXCEPTIONS as exc:
            raise self._translate(exc) from exc
        rows = [run.as_dict() for run in reversed(runs)][:limit]
        return {
            "contract_version": COMPARISONS_CONTRACT,
            "kind": "comparisons_history",
            "project_id": project_id,
            "count": len(rows),
            "total_recorded": len(runs),
            "limit": limit,
            "runs": rows,
        }

    def open_run(
        self,
        *,
        tenant_id: str,
        project_id: str,
        run_id: str,
    ) -> dict[str, Any]:
        """One stored run, payload included, addressed by the id the merge step uses."""

        try:
            run = self._runs.get_run(tenant_id, run_id)
        except _ENGINE_EXCEPTIONS as exc:
            raise self._translate(exc) from exc
        if (
            run is None
            or run.kind != RUN_DIFFERENCE
            or run.scenario_project_id != project_id
        ):
            # One answer for "never existed here" and "exists elsewhere": the run id of
            # another project must not be distinguishable, or the window becomes an
            # enumeration oracle.
            raise ComparisonsError(
                "COMPARISONS_RUN_NOT_FOUND", run_id, status=404
            )
        return {
            "contract_version": COMPARISONS_CONTRACT,
            "kind": "comparisons_run",
            "persisted": True,
            "project_id": project_id,
            "run": run.as_dict(),
            "result": dict(run.payload),
        }

    def catalogue(self) -> dict[str, Any]:
        """The vocabularies, taken from the engine's own constants.

        Nothing here is invented: the group-by modes, the four status labels, the compared
        domains and the explicitly-not-compared list are the values the difference set
        itself uses, so a client that renders from this catalogue cannot drift from a grid
        rendered from a run.
        """

        return {
            "contract_version": COMPARISONS_CONTRACT,
            "kind": "comparisons_catalogue",
            "engine_contract_version": DIFF_SERVICE_VERSION,
            "group_by_modes": [GROUP_BY_ACTIVITY, GROUP_BY_SUBJECT_AREA],
            "group_by_default": GROUP_BY_ACTIVITY,
            "statuses": [
                {"value": value, "label": label}
                for value, label in HELP_STATUS_LABEL.items()
            ],
            "compared_domains": list(COMPARED_DOMAINS),
            "not_compared_domains": dict(NOT_COMPARED_DOMAINS),
            "history_limit_default": DEFAULT_HISTORY_LIMIT,
            "history_limit_max": HISTORY_LIMIT_MAX,
            "record_writable": True,
            "run_mutable": False,
            "apply_available_here": False,
            "apply_surface": "POST /api/projects/<source id>/scenario/merge (scenario line)",
            "help_basis": HELP_BASIS,
        }

    # -- the one allowed write ---------------------------------------------
    def record(
        self,
        *,
        session_id: str,
        project_id: str,
        tenant_id: str,
        actor_user_id: str,
        group_by: str = GROUP_BY_ACTIVITY,
    ) -> dict[str, Any]:
        """Bank the current difference as an immutable run.

        The engine writes the row and audits ``scenario.difference.compute`` itself; this
        service deliberately adds no second audit event, because two rows for one action
        would make the trail harder to read, not easier.

        How often a row appears follows from the engine's identity rule and is worth stating
        because the window is where a user notices it: ``run_id`` is the first 16 hex digits
        of the payload digest, and the payload carries ``provenance.captured_at``. So
        recording the same comparison twice in the same instant replays one row, and two
        records at two instants are two rows -- a difference run is an observation with a
        timestamp, not a key on project content. Deduplicating that would mean editing the
        engine's identity rule, which this package does not do.
        """

        payload = self._compare(
            session_id=session_id,
            project_id=project_id,
            tenant_id=tenant_id,
            group_by=group_by,
            persist=True,
        )
        return {
            "contract_version": COMPARISONS_CONTRACT,
            "kind": "comparisons_recorded",
            "persisted": True,
            "engine_contract_version": payload["contract_version"],
            "project_id": project_id,
            "run": payload["run"],
            "result": payload["result"],
        }

    # -- refusals ------------------------------------------------------------
    def refuse_mutation(self, *, action: str, target: str | None = None) -> None:
        """A recorded comparison is evidence; it cannot be edited or deleted."""

        raise ComparisonsError(
            "COMPARISONS_IMMUTABLE",
            f"{action} {target or COMPARISONS_NAMESPACE}",
            status=409,
        )

    def refuse_apply(self) -> None:
        """Nothing in this namespace moves a value from the reflection into the source.

        The merge step needs the checkout lease, the option gates and the optimistic
        concurrency checks that only the scenario line's merge service holds. Exposing an
        "apply" here would be a second, weaker copy of that path.
        """

        raise ComparisonsError(
            "COMPARISONS_APPLY_ELSEWHERE",
            "use POST /api/projects/<source id>/scenario/merge",
            status=405,
        )

    # -- internals -----------------------------------------------------------
    def _compare(
        self,
        *,
        session_id: str,
        project_id: str,
        tenant_id: str,
        group_by: str,
        persist: bool,
    ) -> dict[str, Any]:
        if not tenant_id or not project_id or not session_id:
            raise ComparisonsError(
                "COMPARISONS_SCOPE_REQUIRED", project_id or tenant_id, status=403
            )
        now = self._clock() if self._clock is not None else None
        try:
            payload = self._differences.compare(
                session_id,
                project_id,
                group_by=group_by,
                persist=persist,
                **({"now": now} if now is not None else {}),
            )
        except _ENGINE_EXCEPTIONS as exc:
            raise self._translate(exc) from exc
        self._assert_scope(payload, tenant_id=tenant_id, project_id=project_id)
        return payload

    def _assert_scope(self, payload: Mapping[str, Any], *, tenant_id: str, project_id: str) -> None:
        """The engine authorizes through the session; this proves it answered *this* scope."""

        sources = payload.get("result", {}).get("sources", {}) if isinstance(payload, Mapping) else {}
        compared = sources.get("compared", {}) if isinstance(sources, Mapping) else {}
        if not isinstance(compared, Mapping) or not compared:
            raise ComparisonsError("COMPARISONS_SHAPE_UNKNOWN", project_id, status=500)
        if compared.get("tenant_id") != tenant_id or compared.get("project_id") != project_id:
            raise ComparisonsError("COMPARISONS_CROSS_SCOPE", project_id, status=403)

    @staticmethod
    def _translate(exc: Any) -> ComparisonsError:
        # ``ScenarioError`` carries its code as an attribute; ``ScenarioPersistenceError``
        # puts it in the message, so both are read the same way here.
        code = getattr(exc, "code", None) or (str(exc).strip() or "COMPARISONS_ENGINE_REFUSAL")
        engine_code = code
        if code.startswith("SCENARIO_INVALID_"):
            code, status = _IDENTIFIER_REFUSAL
        else:
            code, status = _ENGINE_REFUSALS.get(code, ("COMPARISONS_ENGINE_REFUSAL", 400))
        detail = str(exc) or engine_code
        # An unmapped engine code reaches the client named only as
        # ``COMPARISONS_ENGINE_REFUSAL``, so the rule that fired is prefixed into the detail
        # instead of being dropped: ``ScenarioError`` puts its message in ``str(exc)`` and
        # keeps the code as an attribute, so the code is usually absent from the text. A
        # mapped code needs no prefix because the transport code already names it.
        if code == "COMPARISONS_ENGINE_REFUSAL" and engine_code not in detail:
            detail = f"{engine_code}: {detail}"
        engine_detail = getattr(exc, "detail", None)
        if engine_detail:
            detail = f"{detail} {dict(engine_detail)}"
        return ComparisonsError(code, detail, status=status)


__all__ = [
    "COMPARISONS_CONTRACT",
    "COMPARISONS_NAMESPACE",
    "COMPARED_DOMAINS",
    "DEFAULT_HISTORY_LIMIT",
    "DIFF_SERVICE_VERSION",
    "GROUP_BY_ACTIVITY",
    "GROUP_BY_SUBJECT_AREA",
    "HELP_BASIS",
    "HISTORY_LIMIT_MAX",
    "ComparisonsError",
    "ComparisonsService",
    "DifferenceRunStore",
]
