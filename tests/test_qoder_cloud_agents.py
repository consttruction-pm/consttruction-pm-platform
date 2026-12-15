"""The outbound Qoder Cloud Agents client, exercised against an injected opener.

Nothing here reaches the network: the opener is a fake, so every assertion is
about the request CUBI would send and about how a failure is refused.
"""

from __future__ import annotations

import io
import json
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

import pytest

from construction_pm.qoder_cloud_agents import (
    DEFAULT_QODER_API_BASE,
    MAX_EVENT_PAGE,
    MAX_MESSAGE_CHARS,
    MAX_TOKEN_TTL_SECONDS,
    QoderCloudAgentsClient,
    QoderCloudAgentsError,
    QoderCloudAgentsUnavailable,
    _RejectRedirects,
    client_from_environment,
)

KEY = "pt-" + "a" * 40
OTHER_KEY = "pt-" + "b" * 40


class _Response:
    def __init__(self, payload: object, status: int = 200) -> None:
        self.status = status
        self._body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.closed = False

    def read(self, limit: int = -1) -> bytes:
        if limit is None or limit < 0:
            chunk, self._body = self._body, b""
            return chunk
        chunk, self._body = self._body[:limit], self._body[limit:]
        return chunk

    def close(self) -> None:
        self.closed = True


class _Opener:
    def __init__(self, *answers: object) -> None:
        self.answers = list(answers)
        self.calls: list[dict[str, object]] = []
        self.returned: list[_Response] = []

    def open(self, request: Request, timeout: float | None = None) -> _Response:
        self.calls.append(
            {
                "method": request.get_method(),
                "url": request.full_url,
                "headers": {key.lower(): value for key, value in request.headers.items()},
                "body": request.data,
                "timeout": timeout,
            }
        )
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        self.returned.append(answer)
        return answer


def _client(*answers: object, **kwargs: object) -> tuple[QoderCloudAgentsClient, _Opener]:
    opener = _Opener(*answers)
    return QoderCloudAgentsClient(KEY, opener=opener, **kwargs), opener


def _http_error(status: int, body: object = None) -> HTTPError:
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    return HTTPError("https://api.qoder.com", status, "boom", {}, io.BytesIO(raw))


def _query(call: dict[str, object]) -> dict[str, list[str]]:
    return parse_qs(urlsplit(str(call["url"])).query)


def _body(call: dict[str, object]) -> dict[str, object]:
    raw = call["body"]
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(str(raw))


# -- construction ------------------------------------------------------------


def test_an_empty_key_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient("   ")
    assert excinfo.value.code == "QODER_API_KEY_REQUIRED"


def test_a_key_that_could_split_a_header_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient("pt-abcdef\r\nX-Injected: 1")
    assert excinfo.value.code == "QODER_API_KEY_INVALID"


def test_a_key_below_the_minimum_length_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient("pt-abc")
    assert excinfo.value.code == "QODER_API_KEY_INVALID"


def test_a_plaintext_base_url_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient(KEY, base_url="http://api.qoder.com")
    assert excinfo.value.code == "QODER_BASE_URL_REQUIRES_HTTPS"


def test_a_plaintext_base_url_is_allowed_only_when_asked() -> None:
    client = QoderCloudAgentsClient(
        KEY, base_url="http://127.0.0.1:8080", allow_insecure=True, opener=_Opener()
    )
    assert client.base_url == "http://127.0.0.1:8080"


def test_a_base_url_with_a_query_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient(KEY, base_url="https://api.qoder.com?leak=1")
    assert excinfo.value.code == "QODER_BASE_URL_INVALID"


def test_a_base_url_without_a_host_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient(KEY, base_url="https:///api")
    assert excinfo.value.code == "QODER_BASE_URL_INVALID"


def test_an_invalid_timeout_is_refused() -> None:
    for timeout in (0, -1, 121, True, "10"):
        with pytest.raises(QoderCloudAgentsError) as excinfo:
            QoderCloudAgentsClient(KEY, timeout=timeout)  # type: ignore[arg-type]
        assert excinfo.value.code == "QODER_TIMEOUT_INVALID"


def test_an_invalid_response_bound_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient(KEY, max_response_bytes=0)
    assert excinfo.value.code == "QODER_MAX_RESPONSE_BYTES_INVALID"


def test_an_invalid_template_id_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        QoderCloudAgentsClient(KEY, default_template_id="tmpl/../../etc")
    assert excinfo.value.code == "QODER_TEMPLATE_ID_INVALID"


def test_the_repr_never_shows_the_key() -> None:
    client = QoderCloudAgentsClient(KEY, default_template_id="tmpl_support")
    assert KEY not in repr(client)
    assert "tmpl_support" in repr(client)


# -- deployment environment --------------------------------------------------


def test_no_credential_means_no_client() -> None:
    assert client_from_environment({}) is None


def test_a_blank_credential_means_no_client() -> None:
    assert client_from_environment({"CUBI_QODER_API_KEY": "   "}) is None


def test_the_deployed_key_builds_the_official_base() -> None:
    client = client_from_environment({"CUBI_QODER_API_KEY": KEY}, opener=_Opener())
    assert client is not None
    assert client.base_url == DEFAULT_QODER_API_BASE
    assert client.default_template_id is None


def test_the_template_and_timeout_come_from_the_environment() -> None:
    client = client_from_environment(
        {
            "CUBI_QODER_API_KEY": KEY,
            "CUBI_QODER_TEMPLATE_ID": "tmpl_support",
            "CUBI_QODER_TIMEOUT_SECONDS": "4.5",
            "CUBI_QODER_BASE_URL": "https://api.qoder.com/",
        },
        opener=_Opener(),
    )
    assert client is not None
    assert client.default_template_id == "tmpl_support"
    assert client.base_url == "https://api.qoder.com"


def test_a_bad_timeout_in_the_environment_is_refused() -> None:
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client_from_environment(
            {"CUBI_QODER_API_KEY": KEY, "CUBI_QODER_TIMEOUT_SECONDS": "soon"},
            opener=_Opener(),
        )
    assert excinfo.value.code == "QODER_TIMEOUT_INVALID"


# -- identities --------------------------------------------------------------


def test_the_identity_lookup_filters_by_the_cubi_user() -> None:
    client, opener = _client(_Response({"data": []}))
    assert client.find_identity("user-1") is None
    call = opener.calls[0]
    assert call["method"] == "GET"
    assert str(call["url"]).startswith("https://api.qoder.com/api/v1/forward/identities?")
    assert _query(call)["external_id"] == ["user-1"]


def test_an_existing_identity_is_never_created_again() -> None:
    client, opener = _client(
        _Response({"data": [{"id": "idn_1", "external_id": "user-1", "enabled": True}]})
    )
    identity = client.ensure_identity("user-1")
    assert identity == {"identity_id": "idn_1", "created": False, "enabled": True}
    assert [call["method"] for call in opener.calls] == ["GET"]


def test_an_identity_belonging_to_another_user_is_not_matched() -> None:
    client, opener = _client(
        _Response({"data": [{"id": "idn_9", "external_id": "user-2", "enabled": True}]}),
        _Response({"id": "idn_1", "enabled": True}),
    )
    identity = client.ensure_identity("user-1")
    assert identity == {"identity_id": "idn_1", "created": True, "enabled": True}
    assert [call["method"] for call in opener.calls] == ["GET", "POST"]


def test_only_the_cubi_user_id_travels_as_the_external_id() -> None:
    client, opener = _client(_Response({"data": []}), _Response({"id": "idn_1"}))
    client.ensure_identity("user-1")
    body = _body(opener.calls[1])
    assert body == {"external_id": "user-1", "enabled": True}


def test_an_external_id_with_a_path_separator_is_refused() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.find_identity("user-1/../user-2")
    assert excinfo.value.code == "QODER_EXTERNAL_ID_INVALID"
    assert opener.calls == []


def test_an_identity_id_that_could_escape_the_path_is_refused() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.disable_identity("../../admin/identities")
    assert excinfo.value.code == "QODER_IDENTITY_ID_INVALID"
    assert opener.calls == []


def test_metadata_is_bounded() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.ensure_identity("user-1", metadata={f"k{index}": "v" for index in range(9)})
    assert excinfo.value.code == "QODER_METADATA_TOO_LARGE"
    assert opener.calls == []


def test_metadata_keys_must_be_plain_identifiers() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.ensure_identity("user-1", metadata={"Tenant Id": "t-1"})
    assert excinfo.value.code == "QODER_METADATA_INVALID"
    assert opener.calls == []


def test_a_disconnect_disables_the_identity() -> None:
    client, opener = _client(_Response({"id": "idn_1", "enabled": False}))
    assert client.disable_identity("idn_1") == {"identity_id": "idn_1", "enabled": False}
    assert opener.calls[0]["method"] == "POST"
    assert str(opener.calls[0]["url"]).endswith("/api/v1/forward/identities/idn_1/disable")


def test_a_reconnect_enables_the_identity() -> None:
    client, opener = _client(_Response({"id": "idn_1", "enabled": True}))
    assert client.enable_identity("idn_1") == {"identity_id": "idn_1", "enabled": True}
    assert str(opener.calls[0]["url"]).endswith("/api/v1/forward/identities/idn_1/enable")


# -- service account tokens --------------------------------------------------


def test_a_token_is_issued_inside_the_documented_ttl() -> None:
    client, opener = _client(
        _Response(
            {
                "access_token": "sat-" + "c" * 40,
                "auth_token_id": "atk_1",
                "expires_in": 300,
                "identity_id": "idn_1",
            }
        )
    )
    issued = client.issue_service_token("idn_1", ttl_seconds=300)
    assert issued["auth_token_id"] == "atk_1"
    assert _body(opener.calls[0]) == {"ttl_seconds": 300}
    assert str(opener.calls[0]["url"]).endswith(
        "/api/v1/forward/identities/idn_1/service_account_tokens"
    )


def test_a_ttl_above_the_documented_bound_is_refused() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.issue_service_token("idn_1", ttl_seconds=MAX_TOKEN_TTL_SECONDS + 1)
    assert excinfo.value.code == "QODER_TOKEN_TTL_INVALID"
    assert opener.calls == []


def test_a_token_without_a_secret_is_not_reported_as_issued() -> None:
    client, _opener = _client(_Response({"auth_token_id": "atk_1"}))
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.issue_service_token("idn_1")
    assert excinfo.value.code == "QODER_TOKEN_NOT_ISSUED"


def test_a_revocation_reports_the_platform_answer() -> None:
    client, opener = _client(_Response({"revoked": True}))
    assert client.revoke_service_token("atk_1", reason="cubi_disconnect") == {
        "revoked": True
    }
    assert str(opener.calls[0]["url"]).endswith(
        "/api/v1/forward/service_account_tokens/atk_1/revoke"
    )
    assert _body(opener.calls[0])["reason"] == "cubi_disconnect"


def test_the_identity_bound_client_carries_the_minted_token() -> None:
    client, opener = _client(
        _Response(
            {
                "access_token": "sat-" + "c" * 40,
                "auth_token_id": "atk_1",
                "expires_in": 300,
                "identity_id": "idn_1",
            }
        ),
        _Response({"id": "sess_1", "identity_id": "idn_1", "status": "running"}),
    )
    scoped, token_id = client.identity_client("idn_1")
    assert token_id == "atk_1"
    scoped.get_session("sess_1")
    assert opener.calls[1]["headers"]["authorization"] == "Bearer sat-" + "c" * 40


def test_the_identity_bound_client_never_carries_the_deployment_key() -> None:
    client, _opener = _client(
        _Response(
            {
                "access_token": "sat-" + "c" * 40,
                "auth_token_id": "atk_1",
                "expires_in": 300,
                "identity_id": "idn_1",
            }
        )
    )
    scoped, _token_id = client.identity_client("idn_1")
    assert KEY not in repr(scoped)
    assert scoped._api_key == "sat-" + "c" * 40


# -- sessions and turns ------------------------------------------------------


def test_a_session_starts_from_the_identity_and_the_template() -> None:
    client, opener = _client(_Response({"id": "sess_1"}), default_template_id="tmpl_support")
    started = client.start_session(identity_id="idn_1", title="Support", idempotency_key="k-1")
    assert started == {
        "session_id": "sess_1",
        "identity_id": "idn_1",
        "template_id": "tmpl_support",
    }
    assert _body(opener.calls[0]) == {
        "identity_id": "idn_1",
        "template_id": "tmpl_support",
        "title": "Support",
    }
    assert opener.calls[0]["headers"]["idempotency-key"] == "k-1"


def test_a_session_without_any_template_is_refused() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.start_session(identity_id="idn_1")
    assert excinfo.value.code == "QODER_TEMPLATE_ID_REQUIRED"
    assert opener.calls == []


def test_the_session_owner_is_read_from_the_platform() -> None:
    client, opener = _client(
        _Response(
            {
                "id": "sess_1",
                "identity_id": "idn_1",
                "status": "running",
                "title": "Support",
                "template": {"id": "tmpl_support"},
            }
        )
    )
    session = client.get_session("sess_1")
    assert session == {
        "session_id": "sess_1",
        "identity_id": "idn_1",
        "status": "running",
        "title": "Support",
        "template_id": "tmpl_support",
    }
    assert opener.calls[0]["method"] == "GET"


def test_a_session_without_an_identity_is_refused() -> None:
    client, _opener = _client(_Response({"id": "sess_1"}))
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.get_session("sess_1")
    assert excinfo.value.code == "QODER_SESSION_IDENTITY_UNKNOWN"


def test_a_message_is_sent_as_one_user_message_event() -> None:
    client, opener = _client(_Response({"id": "evt_1"}))
    sent = client.send_message(session_id="sess_1", text="run the report", idempotency_key="k-2")
    assert sent == {"session_id": "sess_1", "accepted": True, "event_id": "evt_1"}
    body = _body(opener.calls[0])
    assert body == {
        "events": [
            {
                "type": "user.message",
                "content": [{"type": "text", "text": "run the report"}],
            }
        ]
    }
    assert str(opener.calls[0]["url"]).endswith("/api/v1/forward/sessions/sess_1/events")


def test_an_empty_message_is_refused() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.send_message(session_id="sess_1", text="   ")
    assert excinfo.value.code == "QODER_MESSAGE_REQUIRED"
    assert opener.calls == []


def test_a_message_longer_than_the_assistant_limit_is_refused() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.send_message(session_id="sess_1", text="x" * (MAX_MESSAGE_CHARS + 1))
    assert excinfo.value.code == "QODER_MESSAGE_TOO_LONG"
    assert opener.calls == []


def test_the_reply_reads_the_public_event_types() -> None:
    client, opener = _client(
        _Response(
            {
                "data": [
                    {
                        "id": "evt_1",
                        "type": "agent.message",
                        "content": [
                            {"type": "text", "text": "first"},
                            {"type": "image", "url": "ignored"},
                            {"type": "text", "text": "second"},
                        ],
                    },
                    {"id": "evt_2", "type": "session.status_idle", "stop_reason": "end_turn"},
                ],
                "last_id": "evt_2",
                "has_more": False,
            }
        )
    )
    reply = client.read_reply(session_id="sess_1")
    assert reply["messages"] == ["first\nsecond"]
    assert reply["text"] == "first\nsecond"
    assert reply["idle"] is True
    assert reply["stop_reason"] == "end_turn"
    assert reply["error"] is None
    assert reply["last_event_id"] == "evt_2"
    query = _query(opener.calls[0])
    assert query["type"] == ["agent.message,session.status_idle,session.error"]
    assert query["order"] == ["asc"]


def test_a_session_error_event_is_reported_not_hidden() -> None:
    client, _opener = _client(
        _Response(
            {
                "data": [
                    {"id": "evt_1", "type": "session.error", "error": "sandbox_failed"}
                ]
            }
        )
    )
    reply = client.read_reply(session_id="sess_1")
    assert reply["error"] == "sandbox_failed"
    assert reply["idle"] is False
    assert reply["messages"] == []


def test_the_event_page_limit_is_bounded() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.read_events(session_id="sess_1", limit=MAX_EVENT_PAGE + 1)
    assert excinfo.value.code == "QODER_EVENT_LIMIT_INVALID"
    assert opener.calls == []


def test_an_after_id_that_could_escape_the_path_is_refused() -> None:
    client, opener = _client()
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.read_events(session_id="sess_1", after_id="evt_1/../evt_2")
    assert excinfo.value.code == "QODER_EVENT_ID_INVALID"
    assert opener.calls == []


# -- failures ----------------------------------------------------------------


def test_a_401_is_a_permanent_refusal() -> None:
    client, _opener = _client(_http_error(401))
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_UNAUTHORIZED"
    assert not isinstance(excinfo.value, QoderCloudAgentsUnavailable)


def test_a_409_carries_the_platform_error_code() -> None:
    client, _opener = _client(
        _http_error(409, {"error": {"code": "ADMIN_IDENTITY_READ_ONLY"}})
    )
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.disable_identity("idn_1")
    assert excinfo.value.code == "QODER_CONFLICT"
    assert excinfo.value.error_code == "ADMIN_IDENTITY_READ_ONLY"
    assert excinfo.value.status == 409


def test_a_429_is_retryable() -> None:
    client, _opener = _client(_http_error(429))
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_RATE_LIMITED"


def test_a_server_error_is_retryable() -> None:
    client, _opener = _client(_http_error(503))
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_HTTP_503"


def test_a_transport_failure_is_unavailable() -> None:
    client, _opener = _client(URLError("no route"))
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_UNAVAILABLE"


def test_a_redirect_is_never_followed() -> None:
    with pytest.raises(HTTPError):
        _RejectRedirects().redirect_request(
            Request("https://api.qoder.com/api/v1/forward/identities"),
            io.BytesIO(b""),
            302,
            "found",
            {},
            "https://evil.example/steal",
        )
    default = QoderCloudAgentsClient(KEY)
    assert any(isinstance(handler, _RejectRedirects) for handler in default._opener.handlers)


def test_an_oversized_response_is_refused() -> None:
    client, _opener = _client(_Response({"data": [], "padding": "x" * 5_000}), max_response_bytes=1_024)
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_RESPONSE_TOO_LARGE"


def test_a_non_json_response_is_refused() -> None:
    response = _Response(None)
    response._body = b"<html>not json</html>"
    client, _opener = _client(response)
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_RESPONSE_INVALID"


def test_a_non_object_response_is_refused() -> None:
    response = _Response(None)
    response._body = b"[1, 2, 3]"
    client, _opener = _client(response)
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_RESPONSE_INVALID"


def test_an_unexpected_status_is_refused() -> None:
    client, _opener = _client(_Response({"data": []}, status=500))
    with pytest.raises(QoderCloudAgentsUnavailable) as excinfo:
        client.find_identity("user-1")
    assert excinfo.value.code == "QODER_HTTP_500"


def test_the_response_is_closed() -> None:
    client, opener = _client(_Response({"data": []}))
    client.find_identity("user-1")
    assert opener.returned[0].closed is True


def test_the_timeout_reaches_the_opener() -> None:
    client, opener = _client(_Response({"data": []}), timeout=2.5)
    client.find_identity("user-1")
    assert opener.calls[0]["timeout"] == 2.5


def test_the_key_appears_only_in_the_authorization_header() -> None:
    client, opener = _client(
        _Response({"data": []}), _Response({"data": []}), _Response({"id": "idn_1"})
    )
    client.find_identity("user-1")
    client.ensure_identity("user-1")
    assert len(opener.calls) == 3
    for call in opener.calls:
        assert call["headers"]["authorization"] == f"Bearer {KEY}"
        assert KEY not in str(call["url"])
        assert KEY not in str(call["body"])


def test_no_failure_message_carries_the_key() -> None:
    client, _opener = _client(_http_error(401))
    with pytest.raises(QoderCloudAgentsError) as excinfo:
        client.find_identity("user-1")
    assert KEY not in str(excinfo.value)
    assert KEY not in repr(excinfo.value)


def test_a_second_deployment_key_is_never_accepted_for_the_first_client() -> None:
    client, opener = _client(_Response({"data": []}))
    client.find_identity("user-1")
    assert opener.calls[0]["headers"]["authorization"] != f"Bearer {OTHER_KEY}"
