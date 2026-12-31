from __future__ import annotations

from http.cookies import SimpleCookie
from typing import Callable, Iterable, Mapping
from urllib.parse import urlsplit

from .project_lifecycle_routes import ProjectLifecycleHttpRoutes

StartResponse = Callable[[str, list[tuple[str, str]]], None]


class ProjectLifecycleWsgiApp:
    """Dependency-free WSGI adapter for the existing lifecycle HTTP boundary.

    This adapter contains transport translation only. Authentication, tenant
    isolation, project authorization, and lifecycle decisions stay in the
    application service behind ProjectLifecycleHttpRoutes.
    """

    DEFAULT_BODY_LIMIT = 1_048_576
    DEFAULT_P6_IMPORT_BODY_LIMIT = 50 * 1_024 * 1_024
    DEFAULT_FORM_ASSET_BODY_LIMIT = 21 * 1_024 * 1_024
    DEFAULT_DOCUMENT_CONTENT_BODY_LIMIT = 25 * 1_024 * 1_024

    def __init__(
        self,
        routes: ProjectLifecycleHttpRoutes,
        *,
        extra_routes: Iterable[object] = (),
        default_body_limit: int = DEFAULT_BODY_LIMIT,
        p6_import_body_limit: int = DEFAULT_P6_IMPORT_BODY_LIMIT,
        form_asset_body_limit: int = DEFAULT_FORM_ASSET_BODY_LIMIT,
        document_content_body_limit: int = DEFAULT_DOCUMENT_CONTENT_BODY_LIMIT,
    ) -> None:
        if default_body_limit <= 0 or p6_import_body_limit <= 0:
            raise ValueError("body limits must be positive")
        if p6_import_body_limit < default_body_limit:
            raise ValueError("P6 import body limit must not be smaller than default limit")
        if form_asset_body_limit < default_body_limit:
            raise ValueError("form asset body limit must not be smaller than default limit")
        if document_content_body_limit < default_body_limit:
            raise ValueError("document content body limit must not be smaller than default limit")
        self._routes = routes
        self._extra_routes = tuple(extra_routes)
        self._default_body_limit = default_body_limit
        self._p6_import_body_limit = p6_import_body_limit
        self._form_asset_body_limit = form_asset_body_limit
        self._document_content_body_limit = document_content_body_limit

    def __call__(self, environ: dict[str, object], start_response: StartResponse) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        raw_path = str(environ.get("PATH_INFO", "/"))
        path = urlsplit(raw_path).path
        query_string = str(environ.get("QUERY_STRING", "") or "")
        if query_string and (
            path.startswith("/api/forms/")
            or (path.startswith("/api/projects/") and "/forms" in path)
            or (path.startswith("/api/projects/") and "/p6/issues" in path)
            or (path.startswith("/api/projects/") and "/p6/expenses" in path)
            or (path.startswith("/api/projects/") and path.endswith("/documents"))
            or (path.startswith("/api/projects/") and "/documents/" in path)
            or (path.startswith("/api/projects/") and path.endswith("/budget/lines"))
            or (path.startswith("/api/projects/") and path.endswith("/budget/funding"))
            # The Spending Plan tab is read per currency (Help v26 pages.txt:42221-42224, printed
            # p. 62 of 79), so ?currency= has to reach the route. Without it the grid still answers
            # 200 with 52 months but an empty currency, and the client's parseSpendingPlan refuses
            # the body as INVALID_SPENDING_PLAN_GRID - a green HTTP response the browser cannot use.
            or (path.startswith("/api/projects/") and path.endswith("/budget/spending-plan"))
            or (path.startswith("/api/projects/") and "/budget/spending-plan/" in path)
            or (path.startswith("/api/projects/") and path.endswith("/cost/accounts"))
            or (path.startswith("/api/projects/") and path.endswith("/cost/expenses"))
            or (path.startswith("/api/projects/") and path.endswith("/cost/cash-flow"))
            or (path.startswith("/api/projects/") and "/cost/accounts/" in path)
            or (path.startswith("/api/projects/") and "/cost/expenses/" in path)
            or (path.startswith("/api/projects/") and "/thresholds" in path)
            or (path.startswith("/api/projects/") and "/risks" in path)
            or (path.startswith("/api/projects/") and "/reports" in path)
            or (path.startswith("/api/projects/") and "/closeout" in path)
            or (path.startswith("/api/projects/") and path.endswith("/p6/code-assignments"))
            or (path.startswith("/api/projects/") and path.endswith("/tracking/read"))
            # The Resource Explorer pane takes its view, filter, grouping, conditions and
            # selected element from the query string (Help v26 Ch. 8, printed pp. 13, 16 and
            # 17 of 31), so the query has to survive to the route boundary here too.
            or (
                path.startswith("/api/projects/")
                and path.endswith("/tracking/resource-explorer")
            )
            or (path.startswith("/api/projects/") and "/p6/global-changes" in path)
            or (path.startswith("/api/projects/") and "/p6/tracking-layouts" in path)
            # The saved Global Change specifications register pages its list and takes
            # the delete guard as ?revision=, both from the query string.
            or (path.startswith("/api/projects/") and "/p6/global-change-definitions" in path)
            # The leveling log lists by verdict and page size.
            or (path.startswith("/api/projects/") and "/p6/leveling-log" in path)
            # The comparisons window groups by activity or subject area, and pages its
            # recorded runs.
            or (path.startswith("/api/projects/") and "/p6/comparisons" in path)
            # The Apply Actuals dialog pages its runs register and names the row it shows
            # from the project list, both through the query string.
            or (path.startswith("/api/projects/") and "/p6/apply-actuals" in path)
            # The Tools menu read decides Help's two display rules from the shell's open
            # projects, and a launch substitutes tokens from the same selection (corpus
            # 23048-23049, 23089-23091, 23092-23093); the register list filters with ?visible and ?limit,
            # and the guarded delete names its row only as ?expected_revision. Dropping the
            # query here would silently answer every Tools read with the unfiltered default.
            or (path.startswith("/api/projects/") and "/external-applications" in path)
            # The Project Checker pages its run register from the query string (?limit=)
            # and answers report.html for a stored run.
            or (path.startswith("/api/projects/") and "/p6/project-checker" in path)
            # The authorization server reads its request - client, scope, PKCE
            # challenge and callback state - from the query string.
            or path.startswith("/api/oauth/")
            or path == "/.well-known/oauth-authorization-server"
            # The Update Progress dialog asks for its counts and its plan against a New Data
            # Date it has not committed to yet, and pages its receipts register, both through the
            # query string.
            or (path.startswith("/api/projects/") and "/p6/update-progress" in path)
            # The Top Down Estimation window browses by WBS element and resource, pages its
            # history register and deletes one weight, all from the query string. Dropping it
            # here would make every filtered read answer with the unfiltered default.
            or (path.startswith("/api/projects/") and "/p6/top-down-estimation" in path)
            # The Status Updates window filters the card list by view (?state), groups it by
            # Project/Resource/Review (?group_by), searches it and pages its thread, all from the
            # query string. Dropping it here would answer every view with the unfiltered Pending
            # list, which is a green response with the wrong cards in it.
            or (path.startswith("/api/projects/") and "/p6/status-update" in path)
            # The Issue Navigator filters, pages and narrows its scan from the query string
            # (?state, ?status, ?priority, ?owner, ?issue_type, ?search, ?limit, ?project).
            or path.startswith("/api/p6/")
            or (path.startswith("/api/projects/") and "/administration" in path)
            or (path.startswith("/api/projects/") and "/exchange" in path)
            or (path.startswith("/api/projects/") and "/backup" in path)
        ):
            # Form and issue endpoints read filters and locale from the query
            # string; carry it on the routed path so the shared handler sees it.
            path = f"{path}?{query_string}"
        cookie_header = str(environ.get("HTTP_COOKIE", ""))
        cookies = SimpleCookie()
        cookies.load(cookie_header)
        cookie_values = {key: morsel.value for key, morsel in cookies.items()}
        request_headers = self._request_headers(environ)
        limit = self._body_limit(method, path)
        try:
            length = int(str(environ.get("CONTENT_LENGTH", "0") or "0"))
        except ValueError:
            length = -1
        if length < 0:
            status, headers, body = self._error(400, "INVALID_CONTENT_LENGTH")
        elif length > limit:
            status, headers, body = self._error(413, "REQUEST_BODY_TOO_LARGE")
        else:
            stream = environ.get("wsgi.input")
            body = b""
            if length and hasattr(stream, "read"):
                body = _read_request_body(stream, length)
            if len(body) > limit:
                status, headers, body = self._error(413, "REQUEST_BODY_TOO_LARGE")
            elif length and len(body) != length:
                # A short read is a truncated request, never a complete body.
                status, headers, body = self._error(400, "REQUEST_BODY_INCOMPLETE")
            else:
                status, headers, body = self._dispatch(
                    method, path, cookies=cookie_values, body=body, headers=request_headers
                )
        reason = {200: "OK", 201: "Created", 202: "Accepted", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed", 409: "Conflict", 413: "Payload Too Large", 415: "Unsupported Media Type", 422: "Unprocessable Entity", 502: "Bad Gateway", 503: "Service Unavailable"}.get(status, "Internal Server Error")  # 422 is a refusal the body asked for, not a server fault; unmapped statuses fall to the last resort.
        response_headers = [("Content-Length", str(len(body))), *headers.items(),
                            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")]
        start_response(f"{status} {reason}", response_headers)
        return [body]

    def _dispatch(
        self,
        method: str,
        path: str,
        *,
        cookies: dict[str, str],
        body: bytes,
        headers: dict[str, str],
    ) -> tuple[int, dict[str, str], bytes]:
        """Ask the additively mounted route families first, then the lifecycle router.

        An extra route returns ``None`` for a path it does not own, so mounting a
        new family cannot shadow an existing lifecycle route: the lifecycle
        application still answers every path it answered before.
        """

        for routes in self._extra_routes:
            owns = getattr(routes, "owns", None)
            if callable(owns) and not owns(path):
                continue
            response = routes.handle(
                method, path, cookies=cookies, body=body, headers=headers
            )
            if response is not None:
                return response
        return self._routes.handle(
            method, path, cookies=cookies, body=body, headers=headers
        )

    def _body_limit(self, method: str, path: str) -> int:
        path = urlsplit(path).path
        if method == "POST" and path.startswith("/api/projects/") and "/p6/interchange/" in path and path.endswith("/import"):
            return self._p6_import_body_limit
        # Ch.13's Finish is the same payload by another door: a check-in apply carries the XML
        # document the user picked, so it gets the import limit rather than the default.
        if (
            method == "POST"
            and path.startswith("/api/projects/")
            and "/p6/remote-exchange/sessions/" in path
            and path.endswith("/apply")
        ):
            return self._p6_import_body_limit
        if method == "POST" and (
            path.endswith("/forms/assets") or path == "/api/forms/organization/assets"
        ):
            return self._form_asset_body_limit
        if (
            method == "POST"
            and path.startswith("/api/projects/")
            and "/documents/" in path
            and path.endswith("/content")
        ):
            return self._document_content_body_limit
        return self._default_body_limit

    @staticmethod
    def _error(status: int, code: str) -> tuple[int, dict[str, str], bytes]:
        return (status, {"Content-Type": "application/json; charset=utf-8"}, ('{"code":"' + code + '"}').encode("utf-8"))

    @staticmethod
    def _request_headers(environ: Mapping[str, object]) -> dict[str, str]:
        headers: dict[str, str] = {}
        content_type = environ.get("CONTENT_TYPE")
        if content_type:
            # WSGI exposes Content-Type outside the HTTP_* namespace.
            headers["Content-Type"] = str(content_type)
        for key, value in environ.items():
            if not key.startswith("HTTP_") or key == "HTTP_COOKIE":
                continue
            if value is None:
                continue
            header_name = "-".join(part.capitalize() for part in key[5:].split("_"))
            headers[header_name] = str(value)
        return headers


def _read_request_body(stream, length: int) -> bytes:
    """Read exactly ``length`` bytes, or fewer only on end of stream.

    WSGI permits ``read()`` to return a short buffer, so one call is not
    enough to conclude the request body arrived complete.
    """
    chunks: list[bytes] = []
    remaining = length
    while remaining > 0:
        chunk = stream.read(min(remaining, 65536))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)
