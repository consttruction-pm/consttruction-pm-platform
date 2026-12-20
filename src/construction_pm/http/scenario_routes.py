"""WSGI boundary for the reflection dialogs.

Help G57535-02 gives the reflection its two dialogs one journey: *Create Reflection*
in the Projects view context menu (printed p.19-20 of 61, where “Otherwise, the system
responds by displaying the Copy Baselines dialog box.” is the sheet's answer for a source
that holds baselines) and *Merge Reflection into Source Project*, which opens the *Preview
Changes to Project* dialog (printed p.112-114 of 187, “Use the Preview Changes to Project
dialog box to choose which changes made to a reflection should be merged into the source
project.”, and p.21-22 of 61, “If there are any changes to merge, the system responds by
displaying the Preview Changes to Project dialog box.”). This module serves both under
``/api/projects/{id}/scenario*``:
the create/list routes for the source project, and the grid, the apply and the merge
log for the reflection. The one route that is not about a single project —
``/api/scenario/source-links``, the Projects register's Source Project column
(printed p.24 of 61, “The system responds by displaying the name of the Project ID in the
Source Project field of reflection projects. Note that this field is read-only.”) — sits under
``/api/scenario`` because a page of rows has no
one project id to hang a path on. Both shapes share this module's session
resolution, so neither can be reached without the cookie.

Like :mod:`construction_pm.knowledge.http_routes`, it is a middleware in front of
the lifecycle application rather than an edit to the shared route table: it answers
only its own paths and delegates everything else untouched. The transport holds no
authorisation logic and no product rules of its own — the session is resolved from
the same ``cp_session`` cookie the rest of the product uses, and the scenario
services apply the documented privilege, checkout, selection and option gates to
that same session. Every refusal therefore reaches an HTTP caller with the same
code the library raises, so a dialog can never be more permissive than the service
(DEC-010).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from typing import Any, Callable, Mapping
from urllib.parse import parse_qs, unquote

from construction_pm.application.project_lifecycle import SessionError
from construction_pm.scenario_api import ScenarioError

_SESSION_COOKIE = "cp_session"

# Help p.113 names the element kinds a merge never deletes; the transport only needs
# the dialog inputs, which the service validates.
_MERGE_BODY_FIELDS = frozenset({"selection", "options", "run_id"})

# Help p.19-20: the Copy Baselines dialog answers before the copy is made. The
# transport shape-checks the inputs; the service owns what they mean.
_CREATE_BODY_FIELDS = frozenset({"name", "reflection_project_id", "options"})


class UtcClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


# Stable codes keep their HTTP status in one place, so a client never guesses from the
# message text. Codes not listed here are the service's own request refusals (400).
_STATUS_BY_CODE = {
    "SCENARIO_NOT_A_REFLECTION": 404,
    "SCENARIO_RUN_NOT_FOUND": 404,
    "SCENARIO_BASELINE_NOT_FOUND": 404,
    "SCENARIO_ALREADY_MERGED": 409,
    "SCENARIO_CROSS_TENANT_LINK": 409,
    "SCENARIO_SOURCE_CHECKED_OUT": 409,
    "SCENARIO_NOTHING_TO_MERGE": 409,
    "SCENARIO_NOTHING_TO_APPLY": 409,
    "SCENARIO_RUN_STALE": 409,
    "SCENARIO_REFLECTION_ALREADY_EXISTS": 409,
    # The create dialog's identity conflicts: the offered id is the source itself, or
    # the auto-naming could not find a free reflection id.
    "SCENARIO_SELF_REFERENCE": 409,
    "SCENARIO_REFLECTION_ID_EXHAUSTED": 409,
    # The lifecycle refuses an unknown or unauthorized project with one code so the
    # project's existence is not leaked; the rest of the product answers it with 403
    # (project_lifecycle_routes), and this surface keeps that convention.
    "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED": 403,
    "SCENARIO_SUPERUSER_REQUIRED": 403,
    "SCENARIO_MERGE_WRITE_DENIED": 403,
    # p.88's Note refused the what-if mark: a grant problem the session can ask an
    # administrator to fix, not a storage failure (SCENARIO_STATUS_WRITE_FAILED, 500).
    "SCENARIO_STATUS_WRITE_DENIED": 403,
    # The create refuses a shared reference source by the data's nature, not by a
    # missing grant: no role on that project unlocks it (DEC-013).
    "SCENARIO_SHARED_REFERENCE_READ_ONLY": 403,
    "SCENARIO_BASELINE_SURFACE_UNAVAILABLE": 503,
    "SCENARIO_LIFECYCLE_BOUNDARY_UNAVAILABLE": 503,
    "SCENARIO_BASELINE_COPY_REFUSED": 409,
    # Write and boundary failures the client cannot fix by editing the request.
    "SCENARIO_COPY_FAILED": 500,
    "SCENARIO_XER_BACKUP_FAILED": 500,
    "SCENARIO_LINK_WRITE_FAILED": 500,
    "SCENARIO_STATUS_WRITE_FAILED": 500,
    "SCENARIO_REFLECTION_ROOT_MISSING": 500,
    "SCENARIO_WBS_HIERARCHY_UNRESOLVED": 500,
    "SCENARIO_MERGE_ACTIVITY_WRITE_REJECTED": 500,
    "SCENARIO_MERGE_RELATIONSHIP_WRITE_REJECTED": 500,
    "SCENARIO_MERGE_JOURNAL_WRITE_FAILED": 500,
    "SCENARIO_MERGE_TRANSACTION_UNAVAILABLE": 500,
    "SCENARIO_MERGE_WBS_REFERENCE_MISSING": 500,
    "SCENARIO_MERGE_ENDPOINT_MISSING": 500,
    "SCENARIO_BASELINE_COPY_FAILED": 500,
    "SCENARIO_MERGE_APPLY_FAILED": 500,
    "SCENARIO_CLOCK_MUST_BE_TIMEZONE_AWARE": 500,
}

_REASONS = {
    200: "OK",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    500: "Internal Server Error",
    503: "Service Unavailable",
}


class ScenarioHttpMiddleware:
    """Serves the merge dialog over the existing authenticated session."""

    def __init__(
        self,
        app: Callable,
        *,
        scenarios: object,
        merge: object,
        lifecycle_api: object,
        clock: object = None,
    ) -> None:
        self._app = app
        self._scenarios = scenarios
        self._merge = merge
        self._lifecycle = lifecycle_api
        self._clock = clock or UtcClock()

    def __call__(self, environ: Mapping[str, object], start_response: Callable):
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        path = str(environ.get("PATH_INFO", "") or "/")
        if not self._owns(path):
            return self._app(environ, start_response)
        try:
            status, headers, body = self._handle(method, path, environ)
        except SessionError:
            status, headers, body = _error(401, "SESSION_INVALID")
        except ScenarioError as exc:
            status, headers, body = _scenario_error(exc)
        except (ValueError, TypeError) as exc:
            # A repository or policy layer raises ValueError subclasses with a stable
            # code as the first argument; it is surfaced, not rewritten.
            code = str(exc) or "REQUEST_INVALID"
            status, headers, body = _scenario_error(ScenarioError(code, code))
        start_response(status, headers)
        return [body]

    # ------------------------------------------------------------------ routing

    @staticmethod
    def _owns(path: str) -> bool:
        parts = [part for part in path.split("?")[0].strip("/").split("/") if part]
        if parts[:2] == ["api", "scenario"]:
            # The register-wide reads are named here rather than under a project id,
            # because the column answers a page of rows at once (p.24).
            return len(parts) == 3 and parts[2] == "source-links"
        return (
            len(parts) >= 4
            and parts[0] == "api"
            and parts[1] == "projects"
            and bool(unquote(parts[2]))
            and parts[3] == "scenario"
        )

    def _handle(
        self, method: str, path: str, environ: Mapping[str, object]
    ) -> tuple[str, list[tuple[str, str]], bytes]:
        session_id = self._session_id(environ)
        if not session_id:
            return _error(401, "SESSION_REQUIRED")
        # Resolving the cookie through the lifecycle service is what puts these routes
        # on the same identity path as the rest of the product: an expired or unknown
        # session never reaches a scenario service call.
        session = self._lifecycle.get_session(session_id, now=self._clock.now())  # type: ignore[attr-defined]
        # The same session object that puts these routes on the product's identity path also
        # carries the roles the Admin Preferences ceilings are read against: the platform-owner
        # account is exempt from a ceiling (p6_data_limits.for_actor), and an exemption cannot
        # be applied to a request whose actor was never asked.
        actor_roles = frozenset(getattr(session, "roles", ()) or ())
        parts = [unquote(part) for part in path.split("?")[0].strip("/").split("/") if part]
        if parts[1] == "scenario":
            # GET /api/scenario/source-links?projects=a,b,c — the register's Source
            # Project column (p.24). A pure read like menu-state: nothing is audited,
            # and the link is carried exactly as the repository stores it (DEC-014).
            if method != "GET":
                return _error(405, "METHOD_NOT_ALLOWED")
            return _json(
                200,
                self._scenarios.source_links(  # type: ignore[attr-defined]
                    session_id, _query_project_ids(environ)
                ),
            )
        project_id = parts[2]
        tail = parts[4:]

        if not tail:
            if method != "GET":
                return _error(405, "METHOD_NOT_ALLOWED")
            # The dialog labels the source and the reflection; a project without a
            # stored link is not a reflection, and p.24 hides the menu for it.
            reflection = self._scenarios.get_reflection(session_id, project_id)  # type: ignore[attr-defined]
            if reflection is None:
                return _scenario_error(ScenarioError("SCENARIO_NOT_A_REFLECTION", project_id))
            return _json(200, reflection)

        if tail == ["reflections"]:
            # p.19-20: “If the project does not contain any baselines, the system responds
            # by creating a reflection.” The list feeds the Projects view's Source Project
            # column and the dialog's "reflection (x)" label (the FAQ allows several
            # reflections per source, “Can I have multiple reflections pointing to the same
            # source project?”); the create is the Create Reflection context menu, including
            # its Copy Baselines answer.
            if method == "GET":
                return _json(
                    200,
                    self._scenarios.list_for_source(session_id, project_id),  # type: ignore[attr-defined]
                )
            if method == "POST":
                return _json(
                    201,
                    self._scenarios.create_reflection(  # type: ignore[attr-defined]
                        session_id,
                        project_id,
                        now=self._clock.now(),
                        actor_roles=actor_roles,
                        **self._create_arguments(environ),
                    ),
                )
            return _error(405, "METHOD_NOT_ALLOWED")

        if tail == ["copy-baselines"]:
            # The Copy Baselines dialog's content (G57535-02 p.20 of 61, corpus 15420-15424, and
            # the dialog's own definition at 30097-30107): which baselines the source has, which
            # one the read-only Project Baseline column marks, and the Admin Preferences number
            # the Copy column is bounded by. A pure read like menu-state and source-links —
            # nothing is audited, and every value is read from the store that owns it (DEC-014).
            if method != "GET":
                return _error(405, "METHOD_NOT_ALLOWED")
            return _json(
                200,
                self._scenarios.copy_baselines(  # type: ignore[attr-defined]
                    session_id,
                    project_id,
                    now=self._clock.now(),
                    actor_roles=actor_roles,
                ),
            )

        if tail == ["merge", "preview"]:
            if method != "POST":
                return _error(405, "METHOD_NOT_ALLOWED")
            return _json(
                200,
                self._merge.merge(  # type: ignore[attr-defined]
                    session_id, project_id, dry_run=True, **self._merge_arguments(environ)
                ),
            )
        if tail == ["merge"]:
            if method != "POST":
                return _error(405, "METHOD_NOT_ALLOWED")
            return _json(
                200,
                self._merge.merge(  # type: ignore[attr-defined]
                    session_id, project_id, **self._merge_arguments(environ)
                ),
            )
        if tail == ["menu-state"]:
            # p.25's hide/disable rules are read here so the register states the same
            # answer the merge applies. It is a pure read: no refusal is audited, and no
            # code in this payload is an HTTP status (the menu codes are menu reasons).
            if method != "GET":
                return _error(405, "METHOD_NOT_ALLOWED")
            return _json(
                200,
                self._merge.menu_state(session_id, project_id, now=self._clock.now()),  # type: ignore[attr-defined]
            )
        if tail == ["merge", "history"]:
            if method != "GET":
                return _error(405, "METHOD_NOT_ALLOWED")
            return _json(
                200,
                self._merge.merge_history(session_id, project_id),  # type: ignore[attr-defined]
            )
        return _error(404, "ROUTE_NOT_FOUND")

    # ------------------------------------------------------------------ helpers

    def _merge_arguments(self, environ: Mapping[str, object]) -> dict[str, Any]:
        """Shape-check the dialog's inputs; the service decides what they mean."""

        body = _body(environ)
        unknown = sorted(set(body) - _MERGE_BODY_FIELDS)
        if unknown:
            raise ScenarioError("REQUEST_BODY_FIELD_UNKNOWN").with_detail(fields=unknown)
        options = body.get("options")
        if options is not None and not isinstance(options, Mapping):
            raise ScenarioError("SCENARIO_OPTION_INVALID").with_detail(
                option="options", received=type(options).__name__
            )
        selection = body.get("selection")
        if selection is not None and not isinstance(selection, (Mapping, list, tuple)):
            raise ScenarioError("SCENARIO_SELECTION_INVALID").with_detail(
                received=type(selection).__name__
            )
        run_id = body.get("run_id")
        if run_id is not None and (not isinstance(run_id, str) or not run_id.strip()):
            raise ScenarioError("SCENARIO_RUN_NOT_FOUND", "run_id must be a non-empty string")
        arguments: dict[str, Any] = {
            "selection": list(selection) if isinstance(selection, (list, tuple)) else selection,
            "options": dict(options) if options else None,
        }
        if run_id is not None:
            arguments["run_id"] = run_id.strip()
        return arguments

    def _create_arguments(self, environ: Mapping[str, object]) -> dict[str, Any]:
        """Shape-check the Create Reflection dialog's inputs (p.19-20)."""

        body = _body(environ)
        unknown = sorted(set(body) - _CREATE_BODY_FIELDS)
        if unknown:
            raise ScenarioError("REQUEST_BODY_FIELD_UNKNOWN").with_detail(fields=unknown)
        arguments: dict[str, Any] = {}
        for field in ("name", "reflection_project_id"):
            value = body.get(field)
            if value is None:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ScenarioError("REQUEST_BODY_FIELD_INVALID").with_detail(
                    field=field, received=type(value).__name__
                )
            arguments[field] = value.strip()
        options = body.get("options")
        if options is not None and not isinstance(options, Mapping):
            raise ScenarioError("SCENARIO_OPTION_INVALID").with_detail(
                option="options", received=type(options).__name__
            )
        if options:
            arguments["options"] = dict(options)
        return arguments

    @staticmethod
    def _session_id(environ: Mapping[str, object]) -> str | None:
        raw = environ.get("HTTP_COOKIE")
        if not raw:
            return None
        jar = SimpleCookie()
        try:
            jar.load(str(raw))
        except Exception:  # noqa: BLE001 - a malformed cookie is unauthenticated
            return None
        morsel = jar.get(_SESSION_COOKIE)
        return None if morsel is None else morsel.value


def _query_project_ids(environ: Mapping[str, object]) -> tuple[str, ...]:
    """The rows the register is asking about: ``?projects=a,b`` or repeated keys.

    Order is kept and duplicates dropped, so the caller can zip the answer against its
    own page without a second parse. An empty list is a valid question with an empty
    answer; the service decides what the rows mean.
    """

    query = parse_qs(str(environ.get("QUERY_STRING", "") or ""), keep_blank_values=False)
    ids: list[str] = []
    for value in query.get("projects", ()):
        for part in value.split(","):
            stripped = unquote(part).strip()
            if stripped and stripped not in ids:
                ids.append(stripped)
    return tuple(ids)


def _body(environ: Mapping[str, object]) -> dict[str, Any]:
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except (TypeError, ValueError):
        length = 0
    stream = environ.get("wsgi.input")
    raw = b"" if stream is None or length <= 0 else stream.read(length)
    if not raw:
        return {}
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ScenarioError("REQUEST_JSON_INVALID", "the request body is not JSON") from exc
    if not isinstance(value, dict):
        raise ScenarioError("REQUEST_BODY_MUST_BE_OBJECT", "the request body must be an object")
    return value


def _scenario_error(exc: ScenarioError) -> tuple[str, list[tuple[str, str]], bytes]:
    code = str(exc.code or "REQUEST_INVALID")
    status = _STATUS_BY_CODE.get(code, 400)
    payload: dict[str, Any] = {
        "code": code,
        "message_key": f"error.{code.lower()}",
        "message": str(exc) or code,
    }
    detail = dict(getattr(exc, "detail", {}) or {})
    if detail:
        payload["detail"] = detail
        # ``ClientError`` (apps/web/src/client.ts) forwards ``payload.details`` and nothing
        # else, and every other route module in this product names the field that way;
        # the scenario routes were the one exception, so a refusal's own reason - and,
        # from SC-12 on, the ``prmReflectionMerge.log`` location p.25 promises to notify -
        # died in the payload instead of reaching the screen. Same object, both keys.
        payload["details"] = detail
    return _json(status, payload)


def _json(status: int, payload: object) -> tuple[str, list[tuple[str, str]], bytes]:
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    return (
        f"{status} {_REASONS.get(status, 'OK')}",
        [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ],
        body,
    )


def _error(status: int, code: str) -> tuple[str, list[tuple[str, str]], bytes]:
    return _json(status, {"code": code, "message_key": f"error.{code.lower()}"})


__all__ = ["ScenarioHttpMiddleware"]
