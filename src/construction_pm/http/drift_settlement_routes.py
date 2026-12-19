"""HTTP boundary for the drift-settlement register and the schema catalog (rows 68 and 70).

Namespace: ``/api/deployment/drift/settlements`` and ``/api/deployment/catalog``.

| Method | Path | Meaning |
| --- | --- | --- |
| POST | ``/api/deployment/drift/settlements`` | sign off one proven-benign revision finding, as this identity |
| GET | ``/api/deployment/drift/settlements`` | the acknowledgements this deployment holds, newest register order |
| GET | ``/api/deployment/catalog`` | which relations the schema holds, the ledger remembers, and disagree about |

Row 67 made a settled finding legible in ``/api/health/ready`` but left `settled_by` to "whoever holds a DSN
session": the writer :func:`construction_pm.deployment.migrations.record_drift_settlement` had no caller, so the
only way to record an acknowledgement was to open the database. That makes the register a place a conclusion can
be stored but never made, and it puts an unauthenticated-by-design readiness body next to a table whose whole
value is that a named person looked at a row. This module supplies the missing caller.

Two properties carry over unchanged from the writer, and the tests here exist mainly to hold them:

* **The actor is the session, never the body.** ``settled_by`` comes from ``session.user_id`` after the
  lifecycle service has authenticated the ``cp_session`` cookie. A body naming somebody else is ignored, and a
  session whose own id the actor gate refuses is refused with ``SETTLEMENT_ACTOR_INVALID`` rather than silently
  rewritten -- an acknowledgement is a witness statement, so the name on it has to be the name of the witness.
* **The refusals are the writer's.** No status rule is invented here: the version, kind and note are validated,
  then :func:`record_drift_settlement` recomputes the finding from the ledger and the registry in front of it and
  raises ``MigrationError``. Each code and each detail maps to one HTTP status below, so a renamed step, a step
  whose body moved, or a database recorded at a later revision than the code all answer the same way through this
  door as through a ``psql`` session.

Gate: the platform owner, the same basis ``GET /api/audit`` uses for its tenant-wide view
(privilege_gates.py records that D-44 puts this account first). The register is deployment-scoped, not
project-scoped, so there is no project to open and no ``/api/projects`` privilege to ask the matrix about; the
identity is a table-wide read of who signed what, which is the kind of thing the tenant-wide audit endpoint is
already gated on.

Nothing here writes DDL. The table arrives with migration step 64, and a build that has not run it answers
``SETTLEMENT_STORE_UNAVAILABLE`` (503 on the write, ``register_readable: false`` on the read) rather than
creating the table or pretending the register is empty.

**Why the catalog rides this door instead of getting its own module.** :func:`read_schema_catalog` answers a
different question from the register - which relations moved, not who signed off a finding - but it needs the
same four things this file already provides and nothing else: the ``cp_session`` cookie resolved through the
lifecycle service, the platform-owner gate, the central audit sink, and the error shape the platform's clients
branch on. A sibling module would copy all four to serve one more path, which is the duplication the platform's
rules forbid, and it would put a second, separately-reviewable authentication gate in front of a schema
inventory. So ``owns()`` accepts both paths and ``handle()`` gates verbs per path: the catalog is GET-only, and a
write there is refused by the same three lines that already protect the settlement namespace. One owner basis
means one place to audit a refusal, and the mount decision in ``production_composition.py`` - Postgres only -
now governs both doors, so a preview slice cannot expose a schema inventory it has no table for.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import urlsplit

from ..application.authorization import is_platform_owner
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..deployment.migrations import (
    MigrationError,
    read_drift_settlements,
    read_schema_catalog,
    record_drift_settlement,
)

SESSION_COOKIE = "cp_session"
SETTLEMENT_NAMESPACE = "settlements"
SETTLEMENT_PATH = "/api/deployment/drift/settlements"
CONTRACT_VERSION = "cubi-drift-settlement.v1"
CATALOG_NAMESPACE = "catalog"
CATALOG_PATH = "/api/deployment/catalog"
CATALOG_CONTRACT_VERSION = "cubi-schema-catalog.v1"
#: Both doors, so :meth:`DriftSettlementHttpRoutes.owns` has one set to consult and any future path on this
#: family is a decision about the gate rather than an edit scattered through ``handle``.
OWNED_PATHS = frozenset({SETTLEMENT_PATH, CATALOG_PATH})

#: ``MigrationError.code`` for a refusal the caller can fix by sending something else.
_STATUS_BY_CODE = {
    "DRIFT_KIND_NOT_SETTLEABLE": 400,
    "SETTLEMENT_ACTOR_INVALID": 403,
}
#: ``DRIFT_NOT_SETTLEABLE`` arrives as one code with five reasons; the reason decides the status.
_STATUS_BY_DETAIL = {
    "step-unknown": 404,
    "row-unrecorded": 409,
    "step-renamed": 409,
    "revision-not-older": 409,
    "identity-changed": 409,
}
_BAD_REQUEST = frozenset(
    {
        "REQUEST_BODY_INVALID",
        "SETTLEMENT_VERSION_INVALID",
        "SETTLEMENT_NOTE_INVALID",
    }
)


class SessionGateway(Protocol):
    """The part of the lifecycle application service this router needs."""

    def get_session(self, session_id: str, *, now: datetime) -> Any: ...


class AuditRecorder(Protocol):
    def record(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_kind: str,
        entity_id: str | None = None,
        detail: dict[str, object] | None = None,
    ) -> None: ...


class DriftSettlementHttpRoutes:
    """One POST that says an operator examined a finding, one GET that shows who said it, one GET that names
    the relations behind a hash."""

    def __init__(
        self,
        *,
        connection: Any,
        sessions: SessionGateway,
        audit_recorder: AuditRecorder | None = None,
        clock: Any | None = None,
        steps: Any | None = None,
    ) -> None:
        self._connection = connection
        self._sessions = sessions
        self._audit_recorder = audit_recorder
        self._clock = clock
        # ``steps`` exists for a test that wants a registry other than the deployed one; production passes
        # nothing and the writer reads PRODUCTION_STEPS, which is the only honest answer on a real deployment.
        self._steps = steps

    # -- routing ----------------------------------------------------------
    def owns(self, path: str) -> bool:
        return urlsplit(path).path.rstrip("/") in OWNED_PATHS

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        if not self.owns(path):
            return None
        verb = (method or "").upper()
        # One boolean decides everything per-namespace below: which verbs exist, which contract version an
        # answer carries, and which audit action a refusal leaves behind.
        catalog = urlsplit(path).path.rstrip("/") == CATALOG_PATH
        contract = CATALOG_CONTRACT_VERSION if catalog else CONTRACT_VERSION
        if verb not in ({"GET"} if catalog else {"GET", "POST"}):
            return self._method_not_allowed(contract)
        session_id = (cookies or {}).get(SESSION_COOKIE)
        if not session_id:
            return self._error(
                401, "SESSION_REQUIRED", "error.session.required", contract=contract
            )
        try:
            session = self._sessions.get_session(session_id, now=self._now())
        except (ProjectLifecycleError, SessionError):
            return self._error(
                401, "SESSION_REQUIRED", "error.session.required", contract=contract
            )
        if not is_platform_owner(session.roles):
            self._record_audit(
                tenant_id=session.tenant_id,
                actor_user_id=session.user_id,
                action="schema.catalog.denied" if catalog else "drift.settlement.denied",
                entity_kind="security",
                entity_id="AUTHORIZATION_DENIED",
            )
            return self._error(
                403, "AUTHORIZATION_DENIED", "error.authorization.denied", contract=contract
            )
        if catalog:
            return self._catalog(session)
        if verb == "GET":
            return self._read(session)
        return self._write(path=path, body=body, session=session)

    # -- the read ---------------------------------------------------------
    def _read(self, session: Any) -> tuple[int, dict[str, str], bytes]:
        payload = read_drift_settlements(self._connection)
        return self._json(
            200,
            {
                "contract_version": CONTRACT_VERSION,
                "tenant_id": session.tenant_id,
                **payload,
            },
        )

    # -- the catalog ------------------------------------------------------
    def _catalog(self, session: Any) -> tuple[int, dict[str, str], bytes]:
        """The relation inventory, with the unreadable case kept distinct from the empty one.

        :func:`read_schema_catalog` never raises: a database it cannot read answers
        ``catalog_readable: false``, which is why this returns 200 rather than the write path's 503. The write
        needs a status because the caller has to know nothing was recorded; a read has nothing to record, and the
        fact the caller wants - "this build cannot say", as distinct from "this schema holds nothing" - is a
        payload field. A successful read is not audited, exactly as the settlement read is not: the platform's
        audit register records decisions and refusals, and gating this path on the owner identity is what makes
        the read itself unremarkable.
        """

        payload = read_schema_catalog(self._connection)
        return self._json(
            200,
            {
                "contract_version": CATALOG_CONTRACT_VERSION,
                "tenant_id": session.tenant_id,
                **payload,
            },
        )

    # -- the write --------------------------------------------------------
    def _write(
        self, *, path: str, body: bytes, session: Any
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = _json_body(body)
        if error is not None:
            return error
        assert payload is not None
        version, kind, note, invalid = _settlement_request(payload)
        if invalid is not None:
            return invalid
        try:
            settlement = record_drift_settlement(
                self._connection,
                version=version,
                kind=kind,
                # The actor is the authenticated identity. A "settled_by" key in the body is dropped by
                # _settlement_request, so a caller cannot pick whose name lands on the acknowledgement.
                settled_by=str(session.user_id),
                note=note,
                **({"steps": self._steps} if self._steps is not None else {}),
            )
        except MigrationError as exc:
            status = _status_for(exc)
            self._record_audit(
                tenant_id=session.tenant_id,
                actor_user_id=session.user_id,
                action="drift.settlement.denied",
                entity_kind="schema_drift_settlement",
                entity_id=exc.code if not exc.detail else f"{exc.code}:{exc.detail}",
                detail={"version": version},
            )
            # ``reason`` is only ever the writer's own short vocabulary. The kind is deliberately absent: for
            # DRIFT_KIND_NOT_SETTLEABLE the exception detail is the caller's string, and an error body has no
            # reason to carry an arbitrary client value back out.
            details: dict[str, object] = {"version": version}
            if exc.code == "DRIFT_NOT_SETTLEABLE" and exc.detail:
                details["reason"] = exc.detail
            return self._error(status, exc.code, _message_key(exc), details)
        except Exception:  # noqa: BLE001 - a database outage is a named refusal, never a traceback body
            self._record_audit(
                tenant_id=session.tenant_id,
                actor_user_id=session.user_id,
                action="drift.settlement.unavailable",
                entity_kind="schema_drift_settlement",
                entity_id="SETTLEMENT_STORE_UNAVAILABLE",
                detail={"version": version},
            )
            return self._error(
                503,
                "SETTLEMENT_STORE_UNAVAILABLE",
                "error.drift_settlement.store_unavailable",
                {"version": version},
            )
        self._record_audit(
            tenant_id=session.tenant_id,
            actor_user_id=session.user_id,
            action="drift.settlement.record",
            entity_kind="schema_drift_settlement",
            entity_id=f"{settlement['version']}:{settlement['kind']}",
            detail={
                "recorded_revision": settlement["recorded_revision"],
                "registry_revision": settlement["registry_revision"],
                "registry_checksum": settlement["registry_checksum"],
                "note_present": note is not None,
            },
        )
        return self._json(
            200, {"contract_version": CONTRACT_VERSION, "settlement": settlement}
        )

    # -- helpers ----------------------------------------------------------
    def _now(self) -> datetime:
        if self._clock is not None and hasattr(self._clock, "now"):
            return self._clock.now()
        return datetime.now(timezone.utc)

    def _record_audit(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        action: str,
        entity_kind: str,
        entity_id: str | None,
        detail: dict[str, object] | None = None,
    ) -> None:
        if self._audit_recorder is None:
            return
        try:
            self._audit_recorder.record(
                tenant_id=tenant_id,
                project_id=None,
                actor_user_id=actor_user_id,
                action=action,
                entity_kind=entity_kind,
                entity_id=entity_id,
                detail=detail,
            )
        except Exception:  # noqa: BLE001 - an audit failure never masks the answered request
            return

    @staticmethod
    def _json(status: int, payload: object) -> tuple[int, dict[str, str], bytes]:
        return (
            status,
            {"Content-Type": "application/json; charset=utf-8"},
            json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8"),
        )

    @classmethod
    def _error(
        cls,
        status: int,
        code: str,
        message_key: str,
        details: dict[str, object] | None = None,
        contract: str = CONTRACT_VERSION,
    ) -> tuple[int, dict[str, str], bytes]:
        retryable = status >= 500
        payload: dict[str, object] = {
            "code": code,
            "retryable": retryable,
            "message_key": message_key,
            "available_actions": ["retry"] if retryable else [],
            "contract_version": contract,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @classmethod
    def _method_not_allowed(cls, contract: str = CONTRACT_VERSION) -> tuple[
        int, dict[str, str], bytes
    ]:
        return cls._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed", contract=contract
        )


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, DriftSettlementHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, DriftSettlementHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def _settlement_request(
    payload: Mapping[str, Any],
) -> tuple[int, str, str | None, tuple[int, dict[str, str], bytes] | None]:
    """``(version, kind, note, error)`` from the body, with no identity read from it at all.

    Only three keys are meaningful, and a fourth that tries to name the actor is dropped rather than refused:
    refusing an unknown key would make every future field a breaking change, while honouring ``settled_by``
    would let any platform-owner session attribute a finding to a colleague.
    """

    raw_version = payload.get("version")
    if isinstance(raw_version, bool) or raw_version is None:
        return 0, "", None, DriftSettlementHttpRoutes._error(
            400, "SETTLEMENT_VERSION_INVALID", "error.drift_settlement.version_invalid"
        )
    if isinstance(raw_version, int):
        version = raw_version
    elif isinstance(raw_version, str) and raw_version.strip().isdigit():
        version = int(raw_version.strip())
    else:
        return 0, "", None, DriftSettlementHttpRoutes._error(
            400, "SETTLEMENT_VERSION_INVALID", "error.drift_settlement.version_invalid"
        )
    if version < 1:
        return 0, "", None, DriftSettlementHttpRoutes._error(
            400, "SETTLEMENT_VERSION_INVALID", "error.drift_settlement.version_invalid"
        )
    raw_kind = payload.get("kind", "revision")
    if not isinstance(raw_kind, str) or not raw_kind.strip():
        return 0, "", None, DriftSettlementHttpRoutes._error(
            400, "DRIFT_KIND_NOT_SETTLEABLE", "error.drift_settlement.kind_not_settleable"
        )
    kind = raw_kind.strip()
    note = payload.get("note")
    if note is not None and not isinstance(note, str):
        return 0, "", None, DriftSettlementHttpRoutes._error(
            400, "SETTLEMENT_NOTE_INVALID", "error.drift_settlement.note_invalid"
        )
    return version, kind, note, None


def _status_for(error: MigrationError) -> int:
    if error.code in _STATUS_BY_CODE:
        return _STATUS_BY_CODE[error.code]
    if error.code == "DRIFT_NOT_SETTLEABLE":
        return _STATUS_BY_DETAIL.get(error.detail, 409)
    return 409


def _message_key(error: MigrationError) -> str:
    """One message key per named refusal, so a client can branch on the reason it got.

    ``DRIFT_NOT_SETTLEABLE`` arrives as one code with several reasons, so the reason joins the key; the rest of
    the codes are already unique enough to stand alone.
    """

    if error.code == "DRIFT_NOT_SETTLEABLE":
        return "error.drift_settlement." + (error.detail or "not_settleable").replace("-", "_")
    if error.code == "DRIFT_KIND_NOT_SETTLEABLE":
        return "error.drift_settlement.kind_not_settleable"
    if error.code == "SETTLEMENT_ACTOR_INVALID":
        return "error.drift_settlement.actor_invalid"
    return "error.drift_settlement.not_settleable"


__all__ = [
    "CATALOG_CONTRACT_VERSION",
    "CATALOG_NAMESPACE",
    "CATALOG_PATH",
    "CONTRACT_VERSION",
    "DriftSettlementHttpRoutes",
    "OWNED_PATHS",
    "SETTLEMENT_NAMESPACE",
    "SETTLEMENT_PATH",
    "SESSION_COOKIE",
    "_json_body",
    "_settlement_request",
    "_status_for",
]
