"""Stdlib HTTPS transport with classification, abort, and SSE parsing.

Deliberately small: no third-party dependency is added to the product
runtime, the credential headers are only ever passed through (never echoed),
and every failure leaves the process with a ProviderError carrying a
non-sensitive summary. Tests inject a fake transport; production uses the
urllib one.
"""

from __future__ import annotations

import json
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Iterator, Mapping, Optional, Tuple

from .contracts import ErrorKind, ProviderError

JsonDict = dict


class AbortFlag:
    """Cooperative cancellation: the turn loop flips it, requests check it."""

    def __init__(self) -> None:
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def raise_if_cancelled(self) -> None:
        if self._cancelled:
            raise ProviderError(ErrorKind.CANCELLED, None, "request cancelled", False)


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


class HttpsTransport:
    """One POST of JSON, one parsed reply. Timeouts become TIMEOUT errors."""

    def __init__(self, *, ssl_context: Optional[ssl.SSLContext] = None) -> None:
        self._ssl_context = ssl_context or ssl.create_default_context()

    def post_json(
        self,
        url: str,
        headers: Mapping[str, str],
        payload: JsonDict,
        *,
        timeout: float,
        abort: Optional[AbortFlag] = None,
    ) -> HttpResponse:
        if abort is not None:
            abort.raise_if_cancelled()
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(url, data=data, method="POST")
        for name, value in headers.items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(  # nosec - URL comes from validated profile
                request, timeout=timeout, context=self._ssl_context
            ) as response:
                return HttpResponse(response.status, dict(response.headers.items()), response.read())
        except urllib.error.HTTPError as error:
            body = error.read() if hasattr(error, "read") else b""
            return HttpResponse(error.code, dict(error.headers.items()) if error.headers else {}, body)
        except (socket.timeout, TimeoutError) as exc:
            raise ProviderError(ErrorKind.TIMEOUT, None, "the provider did not answer within the time limit", True) from exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise ProviderError(ErrorKind.TIMEOUT, None, "the provider did not answer within the time limit", True) from exc
            raise ProviderError(ErrorKind.NETWORK, None, "the provider endpoint could not be reached", True) from exc
        except ssl.SSLError as exc:
            raise ProviderError(ErrorKind.NETWORK, None, "the provider TLS handshake failed", True) from exc

    def get_json(
        self,
        url: str,
        headers: Mapping[str, str],
        *,
        timeout: float,
        abort: Optional[AbortFlag] = None,
    ) -> HttpResponse:
        """One GET, no body, no side effect — monitoring probes only
        (mission 63844). Failures classify through the same table as POST."""
        if abort is not None:
            abort.raise_if_cancelled()
        request = urllib.request.Request(url, method="GET")
        for name, value in headers.items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(  # nosec - URL comes from validated profile
                request, timeout=timeout, context=self._ssl_context
            ) as response:
                return HttpResponse(response.status, dict(response.headers.items()), response.read())
        except urllib.error.HTTPError as error:
            body = error.read() if hasattr(error, "read") else b""
            return HttpResponse(error.code, dict(error.headers.items()) if error.headers else {}, body)
        except (socket.timeout, TimeoutError) as exc:
            raise ProviderError(ErrorKind.TIMEOUT, None, "the provider did not answer the probe within the time limit", True) from exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise ProviderError(ErrorKind.TIMEOUT, None, "the provider did not answer the probe within the time limit", True) from exc
            raise ProviderError(ErrorKind.NETWORK, None, "the provider endpoint could not be reached", True) from exc
        except ssl.SSLError as exc:
            raise ProviderError(ErrorKind.NETWORK, None, "the provider TLS handshake failed", True) from exc

    def post_stream(
        self,
        url: str,
        headers: Mapping[str, str],
        payload: JsonDict,
        *,
        timeout: float,
        abort: Optional[AbortFlag] = None,
    ) -> Iterator[str]:
        """Yield decoded SSE data payloads (the text after ``data:``)."""
        if abort is not None:
            abort.raise_if_cancelled()
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(url, data=data, method="POST")
        for name, value in headers.items():
            request.add_header(name, value)
        request.add_header("Accept", "text/event-stream")
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=self._ssl_context) as response:
                if response.status >= 400:
                    classify_status(response.status, b"")
                for raw_line in response:
                    if abort is not None and abort.cancelled:
                        raise ProviderError(ErrorKind.CANCELLED, None, "stream cancelled", False)
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or line.startswith(":"):
                        continue
                    if line.startswith("data:"):
                        chunk = line[len("data:"):].strip()
                        if chunk == "[DONE]":
                            return
                        yield chunk
        except urllib.error.HTTPError as error:
            body = error.read() if hasattr(error, "read") else b""
            classify_status(error.code, body)
        except (socket.timeout, TimeoutError) as exc:
            raise ProviderError(ErrorKind.TIMEOUT, None, "the provider stream stalled past the time limit", True) from exc
        except urllib.error.URLError as exc:
            raise ProviderError(ErrorKind.NETWORK, None, "the provider stream could not be opened", True) from exc


def classify_status(status: int, body: bytes) -> None:
    """Turn a non-2xx HTTP status into a classified, retry-safe decision."""
    if status in (401, 403):
        raise ProviderError(ErrorKind.AUTH, status, "the provider rejected the configured credential", False)
    if status == 402:
        raise ProviderError(ErrorKind.INSUFFICIENT_FUNDS, status, "the provider account has no spendable balance for this request", False)
    if status == 429:
        raise ProviderError(ErrorKind.RATE_LIMIT, status, "the provider is rate limiting this account", False)
    if status == 408:
        raise ProviderError(ErrorKind.TIMEOUT, status, "the provider timed out the request", True)
    if 500 <= status <= 599:
        raise ProviderError(ErrorKind.SERVER, status, "the provider reported a server-side failure", True)
    summary = ""
    try:
        parsed = json.loads(body.decode("utf-8", errors="replace") or "{}")
        error = parsed.get("error") if isinstance(parsed, dict) else None
        if isinstance(error, dict):
            summary = str(error.get("message") or error.get("type") or "")[:200]
    except (ValueError, AttributeError):
        summary = ""
    raise ProviderError(
        ErrorKind.INVALID_RESPONSE,
        status,
        ("the provider refused the request: " + summary) if summary else "the provider refused the request",
        False,
    )


def parse_json_response(response: HttpResponse) -> JsonDict:
    if response.status >= 400:
        classify_status(response.status, response.body)
    try:
        parsed = json.loads(response.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProviderError(ErrorKind.INVALID_RESPONSE, response.status, "the provider returned a body that is not valid JSON", False) from exc
    if not isinstance(parsed, dict):
        raise ProviderError(ErrorKind.INVALID_RESPONSE, response.status, "the provider returned a non-object body", False)
    return parsed


# Backwards-friendly alias used by adapters.
StatusClassifier = Callable[[int, bytes], None]
