"""WSGI boundary for the Scenario Merge dialog.

Help G57535-02 puts merge behind one entry point — *Merge Reflection into Source
Project* in the Projects view context menu, which opens the *Preview Changes to
Project* dialog (printed p.21-22 of 61 and p.112-114 of 187). The dialog needs
three things from the server: the difference grid with the Merge column, the apply
itself, and the log of what a previous merge did. This module serves exactly those,
under ``/api/projects/{reflection}/scenario*``.

Like :mod:`construction_pm.knowledge.http_routes`, it is a middleware in front of
the lifecycle application rather than an edit to the shared route table: it answers
only its own paths and delegates everything else untouched. The transport holds no
authorisation logic and no product rules of its own — the session is resolved from
the same ``cp_session`` cookie the rest of the product uses, and
:class:`~construction_pm.scenario_merge.ScenarioMergeService` applies the documented
superuser, checkout, selection and option gates to that same session. Every refusal
therefore reaches an HTTP caller with the same code the library raises, so a dialog
can never be more permissive than the service (DEC-010).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from typing import Any, Callable, Mapping
from urllib.parse import unquote

from construction_pm.application.project_lifecycle import SessionError
from construction_pm.scenario_api import ScenarioError

_SESSION_COOKIE = "cp_session"

# Help p.113 names the element kinds a merge never deletes; the transport only needs
# the dialog inputs, which the service validates.
_MERGE_BODY_FIELDS = frozenset({"selection", "options", "run_id"})


class UtcClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


# Stable codes keep their HTTP status in one place, so a client never guesses from the
# message text. Codes not listed here are the service's own request refusals (400).
_STATUS_BY_CODE = {
    "SCENARIO_NOT_A_REFLECTION": 404,
    "SCENARIO_RUN_NOT_FOUND": 404,
    "SCENARIO_ALREADY_MERGED": 409,
    "SCENARIO_CROSS_TENANT_LINK": 409,
    "SCENARIO_SOURCE_CHECKED_OUT": 409,
    "SCENARIO_NOTHING_TO_MERGE": 409,
    "SCENARIO_NOTHING_TO_APPLY": 409,
    "SCENARIO_RUN_STALE": 409,
    "SCENARIO_SUPERUSER_REQUIRED": 403,
    "SCENARIO_MERGE_WRITE_DENIED": 403,
    "SCENARIO_BASELINE_SURFACE_UNAVAILABLE": 503,
    "SCENARIO_BASELINE_COPY_REFUSED": 409,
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
        self._lifecycle.get_session(session_id, now=self._clock.now())  # type: ignore[attr-defined]
        parts = [unquote(part) for part in path.split("?")[0].strip("/").split("/") if part]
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
