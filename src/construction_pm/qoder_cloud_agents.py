"""Outbound client for the Qoder Cloud Agents Forward API.

This is the reverse direction of the CUBI <-> Qoder connection: a CUBI user asks
the CUBI assistant to run a turn on that user's own Qoder Cloud Agent, and CUBI
reads the agent's reply back. The Forward API is the officially documented
mechanism for an external service to drive a Cloud Agent on a user's behalf
(``https://docs.qoder.com/cloud-agents/api/forward/...``).

The client performs no agent work itself and holds no CUBI identity: it only
speaks the documented HTTP contract. What it does enforce is the boundary:

* HTTPS only, unless a deployment explicitly opts into plaintext for a test
  opener; redirects are refused rather than followed.
* The credential is read from the deployment's secret store (environment), never
  from a request payload, and it never appears in an exception message, in
  ``repr``, or in any value this module returns.
* Every identifier that lands in a URL path is matched against a strict token
  pattern, so a model-supplied id cannot climb out of the API prefix.
* Responses are size- and time-bounded, and any transport, status, or payload
  error raises. A caller therefore never reads an unverified "success".

The deployment supplies ``CUBI_QODER_API_KEY`` (a Qoder Personal Access Token or
Service Account Key), and optionally ``CUBI_QODER_BASE_URL``,
``CUBI_QODER_TEMPLATE_ID`` and ``CUBI_QODER_TIMEOUT_SECONDS``. Without the key
``client_from_environment`` returns ``None`` and the reverse direction stays
switched off - there is no degraded mode and no demo surface.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable, Mapping, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

DEFAULT_QODER_API_BASE = "https://api.qoder.com"
FORWARD_API_PREFIX = "/api/v1/forward"
DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_RESPONSE_BYTES = 1_048_576
# Documented Forward limit: a request body may not exceed 4 MB.
MAX_REQUEST_BYTES = 4 * 1024 * 1024
# Documented bound for a service account token's ttl_seconds.
MAX_TOKEN_TTL_SECONDS = 43_200
# One tool call mints a token for exactly that call and lets it expire; a
# longer-lived per-user secret is never held.
DEFAULT_SESSION_TOKEN_TTL_SECONDS = 300
# The assistant's own per-message limit; a longer turn is refused here too.
MAX_MESSAGE_CHARS = 6_000
MAX_EVENT_PAGE = 100
MAX_METADATA_ENTRIES = 8

_PATH_TOKEN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_QUERY_TOKEN = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_METADATA_KEY = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_ERROR_CODE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_TEMPLATE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")

REPLY_EVENT_TYPES = ("agent.message", "session.status_idle", "session.error")


class QoderCloudAgentsError(Exception):
    """A permanent refusal: the request was wrong, or the platform said no."""

    def __init__(
        self,
        code: str,
        *,
        status: int | None = None,
        error_code: str | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.error_code = error_code


class QoderCloudAgentsUnavailable(QoderCloudAgentsError):
    """A transport or server-side failure; the caller may retry the same call."""


class _RejectRedirects(HTTPRedirectHandler):
    """An agent API must answer directly; a redirect is never followed."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        raise HTTPError(req.full_url, code, "qoder redirect refused", headers, fp)


def _clean(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    printable = "".join(character for character in value if character.isprintable())
    return printable.strip()[:limit]


def _path_token(value: object, code: str) -> str:
    if not isinstance(value, str) or not _PATH_TOKEN.fullmatch(value):
        raise QoderCloudAgentsError(code)
    return value


def _metadata(value: object) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise QoderCloudAgentsError("QODER_METADATA_INVALID")
    if len(value) > MAX_METADATA_ENTRIES:
        raise QoderCloudAgentsError("QODER_METADATA_TOO_LARGE")
    cleaned: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not _METADATA_KEY.fullmatch(key):
            raise QoderCloudAgentsError("QODER_METADATA_INVALID")
        text = _clean(item, 120)
        if not text:
            raise QoderCloudAgentsError("QODER_METADATA_INVALID")
        cleaned[key] = text
    return cleaned


class QoderCloudAgentsClient:
    """Fail-closed client for the Qoder Cloud Agents Forward API."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_QODER_API_BASE,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        default_template_id: str | None = None,
        allow_insecure: bool = False,
        opener=None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise QoderCloudAgentsError("QODER_API_KEY_REQUIRED")
        secret = api_key.strip()
        # The key becomes a header value; anything unprintable could split it.
        # The bound is wide because a Service Account Token is a JWT.
        if not secret.isprintable() or not 8 <= len(secret) <= 4_096:
            raise QoderCloudAgentsError("QODER_API_KEY_INVALID")
        if not isinstance(base_url, str) or not base_url.strip():
            raise QoderCloudAgentsError("QODER_BASE_URL_INVALID")
        parsed = urlsplit(base_url.strip())
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise QoderCloudAgentsError("QODER_BASE_URL_INVALID")
        if parsed.scheme == "http" and not allow_insecure:
            raise QoderCloudAgentsError("QODER_BASE_URL_REQUIRES_HTTPS")
        if parsed.query or parsed.fragment:
            raise QoderCloudAgentsError("QODER_BASE_URL_INVALID")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 120
        ):
            raise QoderCloudAgentsError("QODER_TIMEOUT_INVALID")
        if (
            isinstance(max_response_bytes, bool)
            or not isinstance(max_response_bytes, int)
            or max_response_bytes < 1
        ):
            raise QoderCloudAgentsError("QODER_MAX_RESPONSE_BYTES_INVALID")
        if default_template_id is not None and (
            not isinstance(default_template_id, str)
            or not _TEMPLATE_ID.fullmatch(default_template_id)
        ):
            raise QoderCloudAgentsError("QODER_TEMPLATE_ID_INVALID")
        self._api_key = secret
        self._base_url = base_url.strip().rstrip("/")
        self._timeout = float(timeout)
        self._max_response_bytes = max_response_bytes
        self._default_template_id = default_template_id
        self._allow_insecure = allow_insecure
        self._opener = build_opener(_RejectRedirects) if opener is None else opener

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(base_url={self._base_url!r}, "
            f"template={self._default_template_id!r})"
        )

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def default_template_id(self) -> str | None:
        return self._default_template_id

    # -- transport ---------------------------------------------------------

    def _url(self, path: str, params: Mapping[str, str] | None) -> str:
        url = f"{self._base_url}{FORWARD_API_PREFIX}{path}"
        if params:
            url = f"{url}?{urlencode(params)}"
        return url

    def _status_error(self, exc: HTTPError) -> QoderCloudAgentsError:
        status = int(getattr(exc, "code", 0) or 0)
        error_code: str | None = None
        try:
            raw = exc.read(8_192)
            payload = json.loads(raw.decode("utf-8"))
            candidate = payload.get("error", {}) if isinstance(payload, dict) else {}
            if isinstance(candidate, Mapping):
                reported = candidate.get("code")
                if isinstance(reported, str) and _ERROR_CODE.fullmatch(reported):
                    error_code = reported
        except (OSError, ValueError, AttributeError):
            error_code = None
        if status in (401, 403, 404, 409, 422):
            code = {
                401: "QODER_UNAUTHORIZED",
                403: "QODER_FORBIDDEN",
                404: "QODER_NOT_FOUND",
                409: "QODER_CONFLICT",
                422: "QODER_REQUEST_REJECTED",
            }[status]
            return QoderCloudAgentsError(code, status=status, error_code=error_code)
        if status == 429:
            return QoderCloudAgentsUnavailable("QODER_RATE_LIMITED", status=status)
        return QoderCloudAgentsUnavailable(f"QODER_HTTP_{status}", status=status)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        body: Mapping[str, object] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            if len(data) > MAX_REQUEST_BYTES:
                raise QoderCloudAgentsError("QODER_REQUEST_TOO_LARGE")
            headers["Content-Type"] = "application/json"
        if idempotency_key is not None:
            key = _clean(idempotency_key, 128)
            if not key or not key.isprintable():
                raise QoderCloudAgentsError("QODER_IDEMPOTENCY_KEY_INVALID")
            headers["Idempotency-Key"] = key
        request = Request(self._url(path, params), data=data, headers=headers, method=method)
        try:
            response = self._opener.open(request, timeout=self._timeout)
        except HTTPError as exc:
            raise self._status_error(exc) from None
        except (URLError, TimeoutError, OSError) as exc:
            raise QoderCloudAgentsUnavailable("QODER_UNAVAILABLE") from exc
        try:
            return self._payload(response)
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                close()

    def _payload(self, response: object) -> dict[str, Any]:
        status = getattr(response, "status", None) or getattr(response, "code", None)
        if status is not None and int(status) not in (200, 201, 202, 204):
            code = int(status)
            if code in (401, 403, 404, 409, 422):
                raise QoderCloudAgentsError(
                    {
                        401: "QODER_UNAUTHORIZED",
                        403: "QODER_FORBIDDEN",
                        404: "QODER_NOT_FOUND",
                        409: "QODER_CONFLICT",
                        422: "QODER_REQUEST_REJECTED",
                    }[code],
                    status=code,
                )
            if code == 429:
                raise QoderCloudAgentsUnavailable("QODER_RATE_LIMITED", status=code)
            raise QoderCloudAgentsUnavailable(f"QODER_HTTP_{code}", status=code)
        try:
            raw = response.read(self._max_response_bytes + 1)  # type: ignore[attr-defined]
        except (OSError, ValueError) as exc:
            raise QoderCloudAgentsUnavailable("QODER_RESPONSE_UNREADABLE") from exc
        if len(raw) > self._max_response_bytes:
            raise QoderCloudAgentsUnavailable("QODER_RESPONSE_TOO_LARGE")
        if not raw.strip():
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise QoderCloudAgentsUnavailable("QODER_RESPONSE_INVALID") from None
        if not isinstance(parsed, dict):
            raise QoderCloudAgentsUnavailable("QODER_RESPONSE_INVALID")
        return parsed

    # -- identities --------------------------------------------------------

    def find_identity(self, external_id: str) -> dict[str, Any] | None:
        """Return the Forward Identity that belongs to one CUBI user, if any."""

        external = self._external_id(external_id)
        payload = self._request(
            "GET", "/identities", params={"external_id": external, "limit": "100"}
        )
        return _first_matching_identity(payload, external)

    def ensure_identity(
        self,
        external_id: str,
        *,
        display_name: str | None = None,
        metadata: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """Return the user's Identity, creating it once and only once.

        The CUBI user id is the ``external_id``; no other CUBI identifier is
        sent, and the Identity id is the only thing worth storing afterwards.
        """

        external = self._external_id(external_id)
        # Everything the caller supplied is checked before the first request, so
        # a malformed argument never reaches the platform.
        name = _clean(display_name, 120)
        cleaned_metadata = _metadata(metadata)
        found = self.find_identity(external)
        if found is not None:
            return {
                "identity_id": _path_token(found.get("id"), "QODER_IDENTITY_ID_INVALID"),
                "created": False,
                "enabled": bool(found.get("enabled", True)),
            }
        body: dict[str, object] = {"external_id": external, "enabled": True}
        if name:
            body["name"] = name
        if cleaned_metadata:
            body["metadata"] = cleaned_metadata
        created = self._request("POST", "/identities", body=body)
        return {
            "identity_id": _path_token(created.get("id"), "QODER_IDENTITY_ID_INVALID"),
            "created": True,
            "enabled": bool(created.get("enabled", True)),
        }

    def disable_identity(self, identity_id: str) -> dict[str, Any]:
        """Disconnect: the Identity accepts no new execution request afterwards."""

        target = _path_token(identity_id, "QODER_IDENTITY_ID_INVALID")
        payload = self._request("POST", f"/identities/{target}/disable")
        return {
            "identity_id": _path_token(payload.get("id", target), "QODER_IDENTITY_ID_INVALID"),
            "enabled": bool(payload.get("enabled", False)),
        }

    def enable_identity(self, identity_id: str) -> dict[str, Any]:
        """Reconnect: new execution requests and new turns in existing sessions."""

        target = _path_token(identity_id, "QODER_IDENTITY_ID_INVALID")
        payload = self._request("POST", f"/identities/{target}/enable")
        return {
            "identity_id": _path_token(payload.get("id", target), "QODER_IDENTITY_ID_INVALID"),
            "enabled": bool(payload.get("enabled", True)),
        }

    # -- service account tokens -------------------------------------------

    def issue_service_token(
        self,
        identity_id: str,
        *,
        ttl_seconds: int = 3_600,
        metadata: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """Mint an Identity-bound token. Its secret is returned once, never stored here."""

        target = _path_token(identity_id, "QODER_IDENTITY_ID_INVALID")
        if (
            isinstance(ttl_seconds, bool)
            or not isinstance(ttl_seconds, int)
            or not 1 <= ttl_seconds <= MAX_TOKEN_TTL_SECONDS
        ):
            raise QoderCloudAgentsError("QODER_TOKEN_TTL_INVALID")
        body: dict[str, object] = {"ttl_seconds": ttl_seconds}
        cleaned_metadata = _metadata(metadata)
        if cleaned_metadata:
            body["metadata"] = cleaned_metadata
        payload = self._request(
            "POST", f"/identities/{target}/service_account_tokens", body=body
        )
        token = payload.get("access_token")
        if not isinstance(token, str) or not token.strip():
            raise QoderCloudAgentsUnavailable("QODER_TOKEN_NOT_ISSUED")
        return {
            "access_token": token,
            "auth_token_id": _clean(payload.get("auth_token_id"), 128),
            "expires_in": payload.get("expires_in"),
            "identity_id": _path_token(
                payload.get("identity_id", target), "QODER_IDENTITY_ID_INVALID"
            ),
        }

    def revoke_service_token(
        self,
        auth_token_id: str,
        *,
        target_credential_id: str | None = None,
        target_expires_at: str | None = None,
        reason: str = "cubi_disconnect",
    ) -> dict[str, Any]:
        """Revoke a token permanently; revocation cannot be undone."""

        target = _path_token(auth_token_id, "QODER_AUTH_TOKEN_ID_INVALID")
        body: dict[str, object] = {"reason": _clean(reason, 120) or "cubi_disconnect"}
        if target_credential_id is not None:
            body["target_credential_id"] = _path_token(
                target_credential_id, "QODER_CREDENTIAL_ID_INVALID"
            )
        if target_expires_at is not None:
            body["target_expires_at"] = _clean(target_expires_at, 64)
        payload = self._request(
            "POST", f"/service_account_tokens/{target}/revoke", body=body
        )
        return {"revoked": bool(payload.get("revoked", False))}

    def identity_client(
        self,
        identity_id: str,
        *,
        ttl_seconds: int = DEFAULT_SESSION_TOKEN_TTL_SECONDS,
    ) -> tuple["QoderCloudAgentsClient", str]:
        """Return a client bound to one Identity's token, plus that token's id.

        The deployment credential provisions the Identity; the session calls
        themselves run on a token that "can act only as that Identity and cannot
        operate on another Identity's data". The token lives for this call only -
        it is neither stored nor returned to any caller.
        """

        issued = self.issue_service_token(identity_id, ttl_seconds=ttl_seconds)
        child = QoderCloudAgentsClient(
            issued["access_token"],
            base_url=self._base_url,
            timeout=self._timeout,
            max_response_bytes=self._max_response_bytes,
            default_template_id=self._default_template_id,
            allow_insecure=self._allow_insecure,
            opener=self._opener,
        )
        return child, issued["auth_token_id"]

    # -- sessions ---------------------------------------------------------

    def get_session(self, session_id: str) -> dict[str, Any]:
        """Read one session's stable fields, including the Identity that owns it.

        This is what makes a session id safe to accept from a model: the caller
        compares the returned ``identity_id`` with the Identity it derived from
        the authenticated CUBI user, and refuses the call when they differ.
        """

        session = _path_token(session_id, "QODER_SESSION_ID_INVALID")
        payload = self._request("GET", f"/sessions/{session}")
        template = payload.get("template")
        return {
            "session_id": _path_token(payload.get("id", session), "QODER_SESSION_ID_INVALID"),
            "identity_id": _path_token(
                payload.get("identity_id"), "QODER_SESSION_IDENTITY_UNKNOWN"
            ),
            "status": _clean(payload.get("status"), 32),
            "title": _clean(payload.get("title"), 200),
            "template_id": _clean(
                template.get("id") if isinstance(template, Mapping) else None, 128
            ),
        }

    def start_session(
        self,
        *,
        identity_id: str,
        template_id: str | None = None,
        title: str | None = None,
        metadata: Mapping[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        identity = _path_token(identity_id, "QODER_IDENTITY_ID_INVALID")
        template = template_id if template_id is not None else self._default_template_id
        if not isinstance(template, str) or not _TEMPLATE_ID.fullmatch(template):
            raise QoderCloudAgentsError("QODER_TEMPLATE_ID_REQUIRED")
        body: dict[str, object] = {"identity_id": identity, "template_id": template}
        cleaned_title = _clean(title, 200)
        if cleaned_title:
            body["title"] = cleaned_title
        cleaned_metadata = _metadata(metadata)
        if cleaned_metadata:
            body["metadata"] = cleaned_metadata
        payload = self._request(
            "POST", "/sessions", body=body, idempotency_key=idempotency_key
        )
        session_id = payload.get("id") or payload.get("session_id")
        return {
            "session_id": _path_token(session_id, "QODER_SESSION_ID_INVALID"),
            "identity_id": identity,
            "template_id": template,
        }

    def send_message(
        self,
        *,
        session_id: str,
        text: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Send one user turn. The platform refuses forged agent or status events."""

        session = _path_token(session_id, "QODER_SESSION_ID_INVALID")
        if not isinstance(text, str) or not text.strip():
            raise QoderCloudAgentsError("QODER_MESSAGE_REQUIRED")
        if len(text) > MAX_MESSAGE_CHARS:
            raise QoderCloudAgentsError("QODER_MESSAGE_TOO_LONG")
        body = {
            "events": [
                {
                    "type": "user.message",
                    "content": [{"type": "text", "text": text}],
                }
            ]
        }
        payload = self._request(
            "POST", f"/sessions/{session}/events", body=body, idempotency_key=idempotency_key
        )
        return {"session_id": session, "accepted": True, "event_id": _clean(payload.get("id"), 128)}

    def read_events(
        self,
        *,
        session_id: str,
        after_id: str | None = None,
        limit: int = 20,
        types: Sequence[str] = REPLY_EVENT_TYPES,
    ) -> list[dict[str, Any]]:
        session = _path_token(session_id, "QODER_SESSION_ID_INVALID")
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= MAX_EVENT_PAGE
        ):
            raise QoderCloudAgentsError("QODER_EVENT_LIMIT_INVALID")
        names = tuple(name for name in types if isinstance(name, str) and name.strip())
        if not names or any(len(name) > 64 for name in names):
            raise QoderCloudAgentsError("QODER_EVENT_TYPES_INVALID")
        params = {"limit": str(limit), "order": "asc", "type": ",".join(names)}
        if after_id is not None:
            params["after_id"] = _path_token(after_id, "QODER_EVENT_ID_INVALID")
        payload = self._request("GET", f"/sessions/{session}/events", params=params)
        data = payload.get("data")
        if not isinstance(data, list):
            raise QoderCloudAgentsUnavailable("QODER_RESPONSE_INCOMPLETE")
        return [event for event in data if isinstance(event, dict)]

    def read_reply(
        self,
        *,
        session_id: str,
        after_id: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Read one page of agent output. Never polls and never waits for a turn."""

        events = self.read_events(session_id=session_id, after_id=after_id, limit=limit)
        messages: list[str] = []
        stop_reason: str | None = None
        failure: str | None = None
        last_event_id: str | None = None
        for event in events:
            event_id = event.get("id")
            if isinstance(event_id, str) and _PATH_TOKEN.fullmatch(event_id):
                last_event_id = event_id
            kind = event.get("type")
            if kind == "agent.message":
                text = _event_text(event.get("content"))
                if text:
                    messages.append(text)
            elif kind == "session.status_idle":
                stop_reason = _clean(event.get("stop_reason"), 64) or "idle"
            elif kind == "session.error":
                failure = _clean(event.get("error"), 256) or "session_error"
        return {
            "session_id": session_id,
            "messages": messages,
            "text": "\n\n".join(messages),
            "idle": stop_reason is not None,
            "stop_reason": stop_reason,
            "error": failure,
            "last_event_id": last_event_id,
            "event_count": len(events),
        }

    def _external_id(self, value: object) -> str:
        if not isinstance(value, str) or not _QUERY_TOKEN.fullmatch(value):
            raise QoderCloudAgentsError("QODER_EXTERNAL_ID_INVALID")
        return value


def _first_matching_identity(payload: Mapping[str, Any], external_id: str) -> dict[str, Any] | None:
    data = payload.get("data")
    candidates: Iterable[object] = data if isinstance(data, list) else ()
    for candidate in candidates:
        if isinstance(candidate, dict) and candidate.get("external_id") == external_id:
            return candidate
    return None


def _event_text(content: object) -> str:
    if not isinstance(content, list):
        return ""
    parts = [
        block["text"]
        for block in content
        if isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
    ]
    return "\n".join(parts).strip()


def client_from_environment(
    environment: Mapping[str, str],
    *,
    opener=None,
) -> QoderCloudAgentsClient | None:
    """Build the configured client, or ``None`` when no credential is deployed.

    Returning ``None`` is the disabled state: nothing is registered, no request
    is ever attempted, and the deployment reports the direction as unavailable
    rather than pretending a connection exists.
    """

    raw_key = environment.get("CUBI_QODER_API_KEY")
    if not isinstance(raw_key, str) or not raw_key.strip():
        return None
    raw_timeout = _clean(environment.get("CUBI_QODER_TIMEOUT_SECONDS"), 16)
    try:
        timeout = DEFAULT_TIMEOUT_SECONDS if not raw_timeout else float(raw_timeout)
    except ValueError:
        raise QoderCloudAgentsError("QODER_TIMEOUT_INVALID") from None
    base_url = environment.get("CUBI_QODER_BASE_URL") or DEFAULT_QODER_API_BASE
    template_id = environment.get("CUBI_QODER_TEMPLATE_ID") or None
    return QoderCloudAgentsClient(
        raw_key,
        base_url=base_url,
        timeout=timeout,
        default_template_id=template_id,
        opener=opener,
    )


__all__ = [
    "DEFAULT_MAX_RESPONSE_BYTES",
    "DEFAULT_QODER_API_BASE",
    "DEFAULT_TIMEOUT_SECONDS",
    "FORWARD_API_PREFIX",
    "MAX_EVENT_PAGE",
    "MAX_MESSAGE_CHARS",
    "MAX_REQUEST_BYTES",
    "MAX_TOKEN_TTL_SECONDS",
    "QoderCloudAgentsClient",
    "QoderCloudAgentsError",
    "QoderCloudAgentsUnavailable",
    "REPLY_EVENT_TYPES",
    "client_from_environment",
]
