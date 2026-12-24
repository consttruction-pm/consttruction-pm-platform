"""OAuth 2.1 Authorization Code + PKCE against the real CUBI identity.

Owner decision 1 makes CUBI the authority for identity and permissions and allows
no anonymous or shared access. These tests drive the service exactly as a
connector would - register, authorize, redeem, refresh, revoke - over a real
``IdentityService`` and a real SQLite grant store, and they assert the §9 rules:
a wrong password or a dead session cannot reach a token, a role change or a
deactivation is felt on the next call, and no credential is stored in the clear.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    CODE_PREFIX,
    OAUTH_SCOPES,
    OPERATOR_REDIRECT_ALLOWLIST,
    REFRESH_TOKEN_PREFIX,
    SCOPE_IDENTITY,
    OAuthAuthorizationService,
    OAuthError,
    hash_credential,
    verify_pkce,
)
from construction_pm.oauth_store import SQLiteOAuthStore


PASSWORD = "correct-horse-battery"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
# Grants come back with the scope set in the canonical order the store keeps it
# in, so tests compare against this rather than the request order.
ALL_SCOPES = " ".join(OAUTH_SCOPES)
# Grants come back with the scope set in the canonical order the store keeps it
# in, so tests compare against this rather than the request order.
GRANT_SCOPES = tuple(sorted(OAUTH_SCOPES))
GRANT_SCOPE_TEXT = " ".join(GRANT_SCOPES)


class _Clock:
    """A clock the test moves, so expiry and TTL are deterministic."""

    def __init__(self, now: datetime | None = None) -> None:
        self.value = now or datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.value

    def advance(self, delta: timedelta) -> None:
        self.value = self.value + delta


def _verifier() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(48)).decode("ascii").rstrip("=")


def _challenge(verifier: str) -> str:
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .decode("ascii")
        .rstrip("=")
    )


@pytest.fixture(name="world")
def _world():
    conn = sqlite3.connect(":memory:")
    identity_store = SQLiteIdentityStore(conn)
    identity_store.initialize()
    identity_store.upsert_user(
        IdentityUser(
            user_id="u-1",
            tenant_id="t-1",
            email="hasan@cubi.test",
            display_name="Hasan",
            roles=frozenset({"planner"}),
            password_hash=hash_password(PASSWORD),
            username="hasan",
            account_type="pro_user",
        )
    )
    # The operator registration path is gated on platform ownership, so the world has
    # both a plain account owner and an owner of the deployment. The roles are the real
    # vocabulary from ``application.authorization``, not a stand-in name.
    identity_store.upsert_user(
        IdentityUser(
            user_id="u-owner",
            tenant_id="t-1",
            email="owner@cubi.test",
            display_name="Owner",
            roles=frozenset({"global_admin"}),
            password_hash=hash_password(PASSWORD),
            username="owner",
            account_type="global_admin",
        )
    )
    clock = _Clock()
    identity = IdentityService(identity_store, csrf_secret="s" * 40, now=clock)
    store = SQLiteOAuthStore(conn)
    store.initialize()
    oauth = OAuthAuthorizationService(store, identity, issuer="https://cubi.test", clock=clock)
    client, _secret = oauth.register_client(
        client_name="Qoder Desktop",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
    )
    return {
        "conn": conn,
        "identity": identity,
        "identity_store": identity_store,
        "store": store,
        "oauth": oauth,
        "client": client,
        "clock": clock,
    }


def _login(world, username: str = "hasan", password: str = PASSWORD) -> str:
    return world["identity"].login(username, password).token


def _authorize(world, *, token, scopes=ALL_SCOPES, client=None, consent=None,
               redirect_uri=REDIRECT_URI, verifier=None, state="state-1", method="S256"):
    """One ``/authorize`` call. ``token`` is always explicit so a test controls
    exactly which session the connection is bound to."""

    verifier = verifier or _verifier()
    outcome = world["oauth"].authorize(
        session_token=token,
        client_id=(client or world["client"]).client_id,
        redirect_uri=redirect_uri,
        response_type="code",
        scope=scopes,
        state=state,
        code_challenge=_challenge(verifier),
        code_challenge_method=method,
        consent=consent,
    )
    return outcome, verifier


def _code_from(redirect_url: str | None) -> str:
    assert redirect_url is not None, "the authorization step produced no redirect"
    return redirect_url.split("code=")[1].split("&")[0]


def _grant_pair(world, *, scopes=ALL_SCOPES, client=None):
    """Complete the flow to a token pair, as a connected Qoder Desktop would."""

    token = _login(world)
    outcome, verifier = _authorize(world, token=token, scopes=scopes, client=client, consent="allow")
    return world["oauth"].exchange_code(
        client_id=(client or world["client"]).client_id,
        code=_code_from(outcome.redirect_url),
        redirect_uri=REDIRECT_URI,
        code_verifier=verifier,
    )


def _set_user(world, **changes):
    """Rewrite the account row, the only place identity and roles live."""

    user = world["identity_store"].find_user_by_id("u-1")
    fields = {
        "user_id": user.user_id,
        "tenant_id": user.tenant_id,
        "email": user.email,
        "display_name": user.display_name,
        "roles": user.roles,
        "password_hash": user.password_hash,
        "username": user.username,
        "account_type": user.account_type,
        "active": True,
    }
    fields.update(changes)
    world["identity_store"].upsert_user(IdentityUser(**fields))


class TestPKCE:
    def test_s256_matches_the_challenge(self):
        verifier = _verifier()
        assert verify_pkce(verifier, _challenge(verifier), "S256") is True

    def test_the_wrong_verifier_is_refused(self):
        assert verify_pkce(_verifier(), _challenge(_verifier()), "S256") is False

    def test_plain_is_never_accepted(self):
        # OAuth 2.1 removes the plain transform; a public client has nothing else
        # to prove it started the flow.
        verifier = _verifier()
        assert verify_pkce(verifier, verifier, "plain") is False
        assert verify_pkce(verifier, "", "") is False

    @pytest.mark.parametrize("verifier", ["", "short", "x" * 42, _verifier() * 4])
    def test_malformed_verifier_is_refused(self, verifier):
        assert verify_pkce(verifier, _challenge(_verifier()), "S256") is False


class TestAuthorization:
    def test_the_first_connection_asks_the_account_owner_to_confirm(self, world):
        outcome, verifier = _authorize(world, token=_login(world))
        assert outcome.redirect_url is None
        assert outcome.consent is not None
        assert outcome.consent.scopes == tuple(ALL_SCOPES.split())
        assert outcome.consent.user.user_id == "u-1"

    def test_declining_records_no_consent_and_issues_no_code(self, world):
        outcome, verifier = _authorize(world, token=_login(world))
        assert outcome.consent is not None
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].authorize(
                session_token=_login(world),
                client_id=world["client"].client_id,
                redirect_uri=REDIRECT_URI,
                response_type="code",
                scope=ALL_SCOPES,
                code_challenge=_challenge(verifier),
                code_challenge_method="S256",
                consent="deny",
            )
        assert excinfo.value.code == "access_denied"
        # The transport turns this into a refusal page, never a redirect.
        assert excinfo.value.status == 403
        assert (
            world["store"].find_consent(user_id="u-1", client_id=world["client"].client_id) is None
        )

    def test_an_approved_consent_is_stood_for_the_next_connection(self, world):
        token = _login(world)
        first, verifier = _authorize(world, token=token)
        assert first.consent is not None
        allowed = world["oauth"].authorize(
            session_token=token,
            client_id=world["client"].client_id,
            redirect_uri=REDIRECT_URI,
            response_type="code",
            scope=ALL_SCOPES,
            code_challenge=_challenge(verifier),
            code_challenge_method="S256",
            consent="allow",
        )
        assert allowed.redirect_url is not None
        second, _ = _authorize(world, token=_login(world))
        assert second.redirect_url is not None
        assert second.consent is None

    def test_the_state_is_echoed_and_an_absent_one_is_not_invented(self, world):
        token = _login(world)
        echoed, verifier = _authorize(world, token=token, state="abc123", consent="allow")
        assert "state=abc123" in echoed.redirect_url
        silent, _ = _authorize(world, token=_login(world), state="", consent="allow")
        assert "state=" not in silent.redirect_url

    def test_an_unregistered_redirect_uri_is_refused(self, world):
        with pytest.raises(OAuthError) as excinfo:
            _authorize(world, token=_login(world), redirect_uri="https://evil.example/steal")
        assert excinfo.value.code == "invalid_client"

    def test_an_installed_app_may_use_any_loopback_port(self, world):
        outcome, _ = _authorize(
            world,
            token=_login(world),
            redirect_uri="http://127.0.0.1:9999/callback",
            consent="allow",
        )
        assert outcome.redirect_url is not None
        assert "127.0.0.1:9999" in outcome.redirect_url

    def test_a_lookalike_loopback_host_is_refused(self, world):
        with pytest.raises(OAuthError):
            _authorize(
                world, token=_login(world), redirect_uri="http://127.0.0.1.evil.example:53124/callback"
            )

    def test_a_missing_pkce_challenge_is_refused(self, world):
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].authorize(
                session_token=_login(world),
                client_id=world["client"].client_id,
                redirect_uri=REDIRECT_URI,
                response_type="code",
                scope="cubi.identity",
            )
        assert excinfo.value.code == "invalid_request"
        assert "code_challenge" in excinfo.value.description

    @pytest.mark.parametrize("method", ["plain", "s256", "S256 "])
    def test_only_the_exact_s256_spelling_is_accepted(self, world, method):
        with pytest.raises(OAuthError):
            _authorize(world, token=_login(world), method=method)

    def test_an_absent_challenge_method_defaults_to_s256(self, world):
        token = _login(world)
        verifier = _verifier()
        outcome = world["oauth"].authorize(
            session_token=token,
            client_id=world["client"].client_id,
            redirect_uri=REDIRECT_URI,
            response_type="code",
            scope="cubi.identity",
            code_challenge=_challenge(verifier),
            consent="allow",
        )
        assert outcome.redirect_url is not None

    def test_a_disabled_client_is_refused_as_unauthorized(self, world):
        world["store"].revoke_client(world["client"].client_id, now=world["clock"]())
        with pytest.raises(OAuthError) as excinfo:
            _authorize(world, token=_login(world))
        assert excinfo.value.code == "unauthorized_client"

    def test_an_unknown_client_is_refused_as_invalid(self, world):
        with pytest.raises(OAuthError) as excinfo:
            _authorize(world, token=_login(world), client=_missing_client(world))
        assert excinfo.value.code == "invalid_client"

    def test_no_session_never_reaches_a_code(self, world):
        verifier = _verifier()
        for token in (None, "", "   ", "not-a-session-token"):
            with pytest.raises(OAuthError) as excinfo:
                world["oauth"].authorize(
                    session_token=token,
                    client_id=world["client"].client_id,
                    redirect_uri=REDIRECT_URI,
                    response_type="code",
                    scope="cubi.identity",
                    code_challenge=_challenge(verifier),
                    code_challenge_method="S256",
                )
            assert excinfo.value.code == "login_required"
            assert excinfo.value.status == 401

    def test_a_logged_out_session_cannot_authorize(self, world):
        token = _login(world)
        world["identity"].logout(token)
        with pytest.raises(OAuthError) as excinfo:
            _authorize(world, token=token)
        assert excinfo.value.code == "login_required"
        assert excinfo.value.status == 401

    def test_an_expired_session_cannot_authorize(self, world):
        token = _login(world)
        world["clock"].advance(timedelta(hours=13))
        with pytest.raises(OAuthError) as excinfo:
            _authorize(world, token=token)
        assert excinfo.value.code == "login_required"

    def test_a_disabled_account_cannot_sign_in_or_authorize(self, world):
        # §9: an inactive account must not reach a connection. CUBI login refuses
        # it, and a session minted before the deactivation buys nothing either.
        from construction_pm.identity_session import IdentityError

        _set_user(world, active=False)
        with pytest.raises(IdentityError):
            _login(world)

    def test_a_deactivation_ends_a_live_session_for_authorize(self, world):
        token = _login(world)
        _set_user(world, active=False)
        with pytest.raises(OAuthError) as excinfo:
            _authorize(world, token=token)
        assert excinfo.value.code == "invalid_grant"

    def test_a_deactivation_ends_a_live_bearer(self, world):
        tokens = _grant_pair(world)
        _set_user(world, active=False)
        assert world["oauth"].resolve_access_token(tokens.access_token) is None

    def test_an_unknown_scope_is_refused_not_dropped(self, world):
        with pytest.raises(OAuthError) as excinfo:
            _authorize(world, token=_login(world), scopes="cubi.identity cubi.admin")
        assert excinfo.value.code == "invalid_scope"

    def test_a_scope_outside_the_registration_is_refused(self, world):
        limited, _secret = world["oauth"].register_client(
            client_name="Reader Only",
            redirect_uris=[REDIRECT_URI],
            scopes=["cubi.identity"],
            client_id="reader-only-client",
        )
        with pytest.raises(OAuthError) as excinfo:
            _authorize(
                world, token=_login(world), client=limited, scopes="cubi.identity cubi.tools.invoke"
            )
        assert excinfo.value.code == "invalid_scope"

    def test_a_narrower_scope_is_carried_through_to_the_token(self, world):
        token = _login(world)
        outcome, verifier = _authorize(
            world, token=token, scopes="cubi.identity cubi.tools.invoke", consent="allow"
        )
        tokens = world["oauth"].exchange_code(
            client_id=world["client"].client_id,
            code=_code_from(outcome.redirect_url),
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
        )
        assert tokens.scope == ("cubi.identity", "cubi.tools.invoke")
        identity = world["oauth"].resolve_access_token(tokens.access_token)
        assert identity is not None
        assert identity.has_scope("cubi.tools.invoke") is True
        assert identity.has_scope("cubi.project.select") is False


def _missing_client(world):
    """A client object that is not in the store, for the unknown-client case."""

    from construction_pm.oauth_authorization import OAuthClient

    return OAuthClient(
        client_id="not-registered-client",
        client_name="Not Registered",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
    )


class TestCodeRedemption:
    def test_the_code_buys_a_bearer_and_a_refresh_token(self, world):
        tokens = _grant_pair(world)
        assert tokens.access_token.startswith(ACCESS_TOKEN_PREFIX)
        assert tokens.refresh_token.startswith("cqrt_")
        assert tokens.token_type == "Bearer"
        assert tokens.expires_in == 900
        body = tokens.to_body()
        assert body["scope"] == GRANT_SCOPE_TEXT
        assert body["refresh_token"] == tokens.refresh_token

    def test_a_code_is_spent_once(self, world):
        token = _login(world)
        outcome, verifier = _authorize(world, token=token, consent="allow")
        code = _code_from(outcome.redirect_url)
        world["oauth"].exchange_code(
            client_id=world["client"].client_id,
            code=code,
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
        )
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=world["client"].client_id,
                code=code,
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
            )
        assert excinfo.value.code == "invalid_grant"

    def test_a_replayed_code_leaves_no_extra_token_behind(self, world):
        token = _login(world)
        outcome, verifier = _authorize(world, token=token, consent="allow")
        code = _code_from(outcome.redirect_url)
        first = world["oauth"].exchange_code(
            client_id=world["client"].client_id,
            code=code,
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
        )
        with pytest.raises(OAuthError):
            world["oauth"].exchange_code(
                client_id=world["client"].client_id,
                code=code,
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
            )
        rows = world["conn"].execute("SELECT kind FROM oauth_token").fetchall()
        assert [row[0] for row in rows] == ["access", "refresh"]
        assert world["oauth"].resolve_access_token(first.access_token) is not None

    def test_a_code_bound_to_another_client_is_refused(self, world):
        other, _secret = world["oauth"].register_client(
            client_name="Other Connector",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            client_id="other-connector-1",
        )
        token = _login(world)
        outcome, verifier = _authorize(world, token=token, consent="allow")
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=other.client_id,
                code=_code_from(outcome.redirect_url),
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
            )
        assert excinfo.value.code == "invalid_grant"

    def test_the_redirect_uri_must_match_the_bound_one(self, world):
        token = _login(world)
        outcome, verifier = _authorize(
            world, token=token, redirect_uri="http://127.0.0.1:9999/callback", consent="allow"
        )
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=world["client"].client_id,
                code=_code_from(outcome.redirect_url),
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
            )
        assert excinfo.value.code == "invalid_grant"

    def test_the_verifier_must_match_the_challenge(self, world):
        token = _login(world)
        outcome, _used = _authorize(world, token=token, consent="allow")
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=world["client"].client_id,
                code=_code_from(outcome.redirect_url),
                redirect_uri=REDIRECT_URI,
                code_verifier=_verifier(),
            )
        assert excinfo.value.code == "invalid_grant"

    def test_an_expired_code_is_refused(self, world):
        token = _login(world)
        outcome, verifier = _authorize(world, token=token, consent="allow")
        world["clock"].advance(timedelta(minutes=6))
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=world["client"].client_id,
                code=_code_from(outcome.redirect_url),
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
            )
        assert excinfo.value.code == "invalid_grant"

    def test_a_session_that_died_while_the_code_held_is_refused(self, world):
        token = _login(world)
        outcome, verifier = _authorize(world, token=token, consent="allow")
        code = _code_from(outcome.redirect_url)
        world["identity"].logout(token)
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=world["client"].client_id,
                code=code,
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
            )
        assert excinfo.value.code == "invalid_grant"

    def test_a_confidential_client_must_present_its_secret(self, world):
        confidential, secret = world["oauth"].register_client(
            client_name="Trusted Connector",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            public=False,
            client_id="trusted-connector-1",
        )
        assert confidential.token_endpoint_auth_method == "client_secret_post"
        assert secret is not None and secret.startswith("ocs_")
        token = _login(world)
        outcome, verifier = _authorize(world, token=token, client=confidential, consent="allow")
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=confidential.client_id,
                code=_code_from(outcome.redirect_url),
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
            )
        assert excinfo.value.code == "invalid_client"
        tokens = world["oauth"].exchange_code(
            client_id=confidential.client_id,
            code=_code_from(outcome.redirect_url),
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
            client_secret=secret,
        )
        assert tokens.access_token.startswith(ACCESS_TOKEN_PREFIX)

    def test_a_wrong_secret_is_refused(self, world):
        confidential, secret = world["oauth"].register_client(
            client_name="Trusted Connector",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            public=False,
            client_id="trusted-connector-3",
        )
        token = _login(world)
        outcome, verifier = _authorize(world, token=token, client=confidential, consent="allow")
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].exchange_code(
                client_id=confidential.client_id,
                code=_code_from(outcome.redirect_url),
                redirect_uri=REDIRECT_URI,
                code_verifier=verifier,
                client_secret=secret[:-1],
            )
        assert excinfo.value.code == "invalid_client"


class TestRefresh:
    def test_rotation_mints_a_new_pair(self, world):
        first = _grant_pair(world)
        second = world["oauth"].refresh(
            client_id=world["client"].client_id, refresh_token=first.refresh_token
        )
        assert second.refresh_token != first.refresh_token
        assert second.access_token != first.access_token
        assert second.scope == GRANT_SCOPES

    def test_the_spent_refresh_token_is_refused(self, world):
        first = _grant_pair(world)
        world["oauth"].refresh(
            client_id=world["client"].client_id, refresh_token=first.refresh_token
        )
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].refresh(
                client_id=world["client"].client_id, refresh_token=first.refresh_token
            )
        assert excinfo.value.code == "invalid_grant"

    def test_presenting_a_spent_token_kills_the_whole_family(self, world):
        # The theft case: the real client already rotated, so this request comes
        # from whoever holds a copy. Every token of the grant dies with it.
        first = _grant_pair(world)
        second = world["oauth"].refresh(
            client_id=world["client"].client_id, refresh_token=first.refresh_token
        )
        with pytest.raises(OAuthError):
            world["oauth"].refresh(
                client_id=world["client"].client_id, refresh_token=first.refresh_token
            )
        assert world["oauth"].resolve_access_token(second.access_token) is None
        assert world["oauth"].resolve_access_token(first.access_token) is None
        assert world["oauth"].resolve_access_token(second.refresh_token) is None

    def test_a_refresh_may_narrow_scopes_but_never_widen_them(self, world):
        first = _grant_pair(world, scopes="cubi.identity cubi.tools.invoke")
        narrowed = world["oauth"].refresh(
            client_id=world["client"].client_id,
            refresh_token=first.refresh_token,
            scope="cubi.identity",
        )
        assert narrowed.scope == ("cubi.identity",)
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].refresh(
                client_id=world["client"].client_id,
                refresh_token=narrowed.refresh_token,
                scope=ALL_SCOPES,
            )
        assert excinfo.value.code == "invalid_scope"

    def test_a_refresh_after_logout_is_refused(self, world):
        session_token = _login(world)
        outcome, verifier = _authorize(world, token=session_token, consent="allow")
        tokens = world["oauth"].exchange_code(
            client_id=world["client"].client_id,
            code=_code_from(outcome.redirect_url),
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
        )
        world["identity"].logout(session_token)
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].refresh(
                client_id=world["client"].client_id, refresh_token=tokens.refresh_token
            )
        assert excinfo.value.code == "invalid_grant"

    def test_an_expired_refresh_token_is_refused(self, world):
        first = _grant_pair(world)
        world["clock"].advance(timedelta(days=31))
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].refresh(
                client_id=world["client"].client_id, refresh_token=first.refresh_token
            )
        assert excinfo.value.code == "invalid_grant"


class TestBearerResolution:
    def test_the_identity_is_read_from_the_account_row(self, world):
        tokens = _grant_pair(world)
        identity = world["oauth"].resolve_access_token(tokens.access_token)
        assert identity is not None
        assert identity.user_id == "u-1"
        assert identity.tenant_id == "t-1"
        assert identity.roles == frozenset({"planner"})
        assert identity.account_type == "pro_user"
        assert identity.client_id == world["client"].client_id

    def test_a_role_change_is_felt_on_the_next_call(self, world):
        tokens = _grant_pair(world)
        _set_user(world, roles=frozenset({"viewer", "planner"}))
        identity = world["oauth"].resolve_access_token(tokens.access_token)
        assert identity is not None
        assert identity.roles == frozenset({"viewer", "planner"})

    def test_an_account_type_change_is_felt_on_the_next_call(self, world):
        tokens = _grant_pair(world)
        _set_user(world, account_type="global_admin")
        identity = world["oauth"].resolve_access_token(tokens.access_token)
        assert identity.account_type == "global_admin"

    def test_a_deactivated_account_loses_the_bearer_immediately(self, world):
        tokens = _grant_pair(world)
        _set_user(world, active=False)
        assert world["oauth"].resolve_access_token(tokens.access_token) is None

    def test_logout_ends_every_token_it_authorized(self, world):
        session_token = _login(world)
        outcome, verifier = _authorize(world, token=session_token, consent="allow")
        tokens = world["oauth"].exchange_code(
            client_id=world["client"].client_id,
            code=_code_from(outcome.redirect_url),
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
        )
        world["identity"].logout(session_token)
        assert world["oauth"].resolve_access_token(tokens.access_token) is None
        stored = world["store"].find_token(
            kind="access", token_hash_value=hash_credential(tokens.access_token)
        )
        assert stored is not None and stored["revoked_at"] is not None
        stored_refresh = world["store"].find_token(
            kind="refresh", token_hash_value=hash_credential(tokens.refresh_token)
        )
        assert stored_refresh["revoked_at"] is not None

    def test_an_expired_bearer_is_refused(self, world):
        tokens = _grant_pair(world)
        world["clock"].advance(timedelta(minutes=16))
        assert world["oauth"].resolve_access_token(tokens.access_token) is None

    @pytest.mark.parametrize("token", [None, "", "coat_", "cp_session-cookie-value", "cac_x"])
    def test_a_non_bearer_is_never_interpreted_as_one(self, world, token):
        assert world["oauth"].resolve_access_token(token) is None

    def test_the_refresh_token_is_not_an_access_token(self, world):
        tokens = _grant_pair(world)
        assert world["oauth"].resolve_access_token(tokens.refresh_token) is None


class TestRevocationAndIntrospection:
    def test_revoking_kills_the_family(self, world):
        tokens = _grant_pair(world)
        assert world["oauth"].revoke(
            client_id=world["client"].client_id, token=tokens.refresh_token
        ) == {"revoked": True}
        assert world["oauth"].resolve_access_token(tokens.access_token) is None
        assert world["oauth"].resolve_access_token(tokens.refresh_token) is None

    def test_revoking_by_session_needs_no_client_credential(self, world):
        # This is the CUBI "disconnect this connector" path: the account owner
        # acts with their session, and a public client has no secret to show.
        session_token = _login(world)
        outcome, verifier = _authorize(world, token=session_token, consent="allow")
        tokens = world["oauth"].exchange_code(
            client_id=world["client"].client_id,
            code=_code_from(outcome.redirect_url),
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
        )
        assert world["oauth"].revoke(
            token=tokens.access_token, session_token=session_token
        ) == {"revoked": True}
        assert world["oauth"].resolve_access_token(tokens.access_token) is None

    def test_a_dead_session_cannot_use_the_owner_revocation_path(self, world):
        tokens = _grant_pair(world)
        session_token = _login(world)
        world["identity"].logout(session_token)
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].revoke(token=tokens.access_token, session_token=session_token)
        assert excinfo.value.code == "login_required"
        assert excinfo.value.status == 401

    def test_an_anonymous_revocation_request_is_refused(self, world):
        tokens = _grant_pair(world)
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].revoke(token=tokens.access_token, session_token=None)
        assert excinfo.value.code == "login_required"
        assert world["oauth"].resolve_access_token(tokens.access_token) is not None

    def test_a_token_from_another_client_is_not_revocable(self, world):
        tokens = _grant_pair(world)
        other, _secret = world["oauth"].register_client(
            client_name="Other Connector",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            client_id="other-connector-2",
        )
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].revoke(client_id=other.client_id, token=tokens.access_token)
        assert excinfo.value.code == "invalid_client"
        assert world["oauth"].resolve_access_token(tokens.access_token) is not None

    def test_revoking_an_unknown_token_still_answers_success(self, world):
        # RFC 7009: an invalid token is not an error to the caller.
        assert world["oauth"].revoke(
            client_id=world["client"].client_id, token=f"{ACCESS_TOKEN_PREFIX}missing"
        ) == {"revoked": False}

    def test_introspection_is_closed_to_public_clients(self, world):
        tokens = _grant_pair(world)
        with pytest.raises(OAuthError) as excinfo:
            world["oauth"].introspect(
                client_id=world["client"].client_id, token=tokens.access_token
            )
        assert excinfo.value.code == "unauthorized_client"

    def test_a_confidential_client_sees_the_live_claims(self, world):
        confidential, secret = world["oauth"].register_client(
            client_name="Trusted Connector",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            public=False,
            client_id="trusted-connector-2",
        )
        tokens = _grant_pair(world)
        report = world["oauth"].introspect(
            client_id=confidential.client_id,
            token=tokens.access_token,
            client_secret=secret,
        )
        assert report["active"] is True
        assert report["sub"] == "u-1"
        assert report["client_id"] == world["client"].client_id
        assert report["token_type"] == "Bearer"
        assert report["iss"] == "https://cubi.test"
        assert report["scope"] == GRANT_SCOPE_TEXT
        assert report["exp"] > 0
        assert secret not in str(report)
        assert world["oauth"].introspect(
            client_id=confidential.client_id,
            token=f"{ACCESS_TOKEN_PREFIX}missing",
            client_secret=secret,
        ) == {"active": False}

    def test_withdrawing_a_connection_ends_its_tokens(self, world):
        tokens = _grant_pair(world)
        session_token = _login(world)
        withdrawn = world["oauth"].drop_consent(
            session_token=session_token, client_id=world["client"].client_id
        )
        assert withdrawn == {"revoked": True}
        assert (
            world["store"].find_consent(user_id="u-1", client_id=world["client"].client_id) is None
        )
        assert world["oauth"].resolve_access_token(tokens.access_token) is None
        outcome, _ = _authorize(world, token=_login(world))
        assert outcome.consent is not None

    def test_the_connected_list_names_the_connector(self, world):
        token = _login(world)
        _authorize(world, token=token, consent="allow")
        listed = world["oauth"].connected_clients(session_token=_login(world))
        assert len(listed) == 1
        assert listed[0]["client_id"] == world["client"].client_id
        assert listed[0]["scopes"] == list(GRANT_SCOPES)


class TestClientRegistrationAndMetadata:
    def test_a_public_client_stores_no_secret(self, world):
        client, secret = world["oauth"].register_client(
            client_name="Qoder CLI",
            redirect_uris=["http://127.0.0.1:1/callback"],
            client_id="qoder-cli-client",
        )
        assert secret is None
        assert client.token_endpoint_auth_method == "none"
        assert client.confidential is False
        row = world["conn"].execute(
            "SELECT secret_hash FROM oauth_clients WHERE client_id=?", ("qoder-cli-client",)
        ).fetchone()
        assert row[0] is None

    def test_a_duplicate_client_id_is_refused(self, world):
        with pytest.raises(OAuthError):
            world["oauth"].register_client(
                client_name="Copy",
                redirect_uris=[REDIRECT_URI],
                client_id=world["client"].client_id,
            )

    @pytest.mark.parametrize("uri", ["/relative/only", "not-a-url", "https://x.test/#frag"])
    def test_a_malformed_redirect_uri_is_refused(self, world, uri):
        with pytest.raises(OAuthError):
            world["oauth"].register_client(client_name="Copy", redirect_uris=[uri])

    def test_the_metadata_advertises_only_what_this_server_accepts(self, world):
        metadata = world["oauth"].metadata()
        assert metadata["issuer"] == "https://cubi.test"
        assert metadata["authorization_endpoint"] == "https://cubi.test/api/oauth/authorize"
        assert metadata["token_endpoint"] == "https://cubi.test/api/oauth/token"
        assert metadata["code_challenge_methods_supported"] == ["S256"]
        assert metadata["grant_types_supported"] == ["authorization_code", "refresh_token"]
        assert metadata["response_types_supported"] == ["code"]
        assert metadata["scopes_supported"] == list(OAUTH_SCOPES)
        # Fail-closed in both directions of the switch: with no policy passed, the
        # document may not promise an endpoint the deployment has not opened.
        assert "registration_endpoint" not in metadata

    def test_the_metadata_names_registration_only_when_the_switch_is_open(self, world):
        open_doc = world["oauth"].metadata(allow_dynamic_registration=True)
        assert open_doc["registration_endpoint"] == "https://cubi.test/api/oauth/register"
        # Everything a static connector needs is unaffected by the switch: an
        # operator-registered client authorizes against the same endpoints either way.
        closed = world["oauth"].metadata()
        assert {k: v for k, v in open_doc.items() if k != "registration_endpoint"} == closed


class TestOperatorRegistration:
    """``register_operator_client`` - the route that makes §12's refusal true.

    The three guarantees the docstring promises are each pinned here on the service,
    before any HTTP layer can weaken them: a live owner session, a closed redirect
    set, and a client that carries no secret. The last leg then walks the whole flow
    with the registered client, because a connector identity that cannot redeem a code
    would pass every check above and still be useless.
    """

    def test_the_operator_registers_a_public_client_with_both_grants(self, world):
        client = world["oauth"].register_operator_client(
            session_token=_login(world, "owner"),
            client_name="Qoder Desktop",
            redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
            client_id="cubi-qoder-desktop",
        )
        assert client.client_id == "cubi-qoder-desktop"
        assert list(client.redirect_uris) == sorted(OPERATOR_REDIRECT_ALLOWLIST)
        assert list(client.grant_types) == ["authorization_code", "refresh_token"]
        assert client.token_endpoint_auth_method == "none"
        assert client.confidential is False
        assert set(client.scopes) == set(OAUTH_SCOPES)
        row = world["conn"].execute(
            "SELECT secret_hash FROM oauth_clients WHERE client_id=?",
            ("cubi-qoder-desktop",),
        ).fetchone()
        assert row[0] is None

    def test_an_anonymous_caller_is_asked_to_sign_in(self, world):
        with pytest.raises(OAuthError) as raised:
            world["oauth"].register_operator_client(
                session_token=None,
                client_name="Nobody",
                redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
            )
        assert raised.value.status == 401
        assert raised.value.code == "login_required"

    def test_a_signed_in_non_owner_is_refused(self, world):
        before = world["conn"].execute("SELECT count(*) FROM oauth_clients").fetchone()[0]
        with pytest.raises(OAuthError) as raised:
            world["oauth"].register_operator_client(
                session_token=_login(world),
                client_name="Planner tries",
                redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
            )
        assert raised.value.status == 403
        assert raised.value.code == "access_denied"
        # The refusal happens before the store is touched, so a rejected caller cannot
        # fill the client table with rows nobody authorized.
        assert world["conn"].execute(
            "SELECT count(*) FROM oauth_clients"
        ).fetchone()[0] == before

    @pytest.mark.parametrize(
        "uri",
        [
            "https://attacker.example/oauth/callback",
            "http://localhost:52425/oauth/callback",
            "http://127.0.0.1:52425/login",
            "http://127.0.0.1.evil.example:52425/oauth/callback",
        ],
    )
    def test_a_redirect_uri_outside_the_allowlist_is_refused(self, world, uri):
        with pytest.raises(OAuthError) as raised:
            world["oauth"].register_operator_client(
                session_token=_login(world, "owner"),
                client_name="Off allowlist",
                redirect_uris=[uri],
            )
        assert raised.value.status == 400
        assert "allowlist" in raised.value.description
        assert not world["conn"].execute(
            "SELECT 1 FROM oauth_clients WHERE client_name=?", ("Off allowlist",)
        ).fetchone()

    def test_one_off_allowlist_uri_spoils_the_whole_array(self, world):
        """A permitted URI does not carry a rejected one past the gate.

        The alternative - register the allowed half and drop the rest - is what a
        per-entry filter would do, and it would leave the caller holding a client that
        is not the one it described.
        """
        allowed = sorted(OPERATOR_REDIRECT_ALLOWLIST)[0]
        with pytest.raises(OAuthError) as raised:
            world["oauth"].register_operator_client(
                session_token=_login(world, "owner"),
                client_name="Two URIs",
                redirect_uris=[allowed, "https://attacker.example/cb"],
            )
        assert raised.value.status == 400
        assert "attacker.example" in raised.value.description

    def test_no_redirect_uri_at_all_is_refused(self, world):
        for uris in ([], ["", "  "]):
            with pytest.raises(OAuthError) as raised:
                world["oauth"].register_operator_client(
                    session_token=_login(world, "owner"),
                    client_name="Empty",
                    redirect_uris=uris,
                )
            assert raised.value.code == "invalid_request"

    @pytest.mark.parametrize("pinned", ["QODER", "ab", "with space", "q" * 129, "-lead"])
    def test_a_client_id_outside_the_operator_shape_is_refused(self, world, pinned):
        with pytest.raises(OAuthError) as raised:
            world["oauth"].register_operator_client(
                session_token=_login(world, "owner"),
                client_name="Bad id",
                redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
                client_id=pinned,
            )
        assert raised.value.code == "invalid_request"
        assert "client_id" in raised.value.description

    def test_an_unknown_scope_is_refused_and_a_known_one_is_kept(self, world):
        with pytest.raises(OAuthError) as raised:
            world["oauth"].register_operator_client(
                session_token=_login(world, "owner"),
                client_name="Greedy",
                redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
                scopes="cubi.identity cubi.superuser",
            )
        assert raised.value.code == "invalid_scope"
        assert "cubi.superuser" in raised.value.description
        narrow = world["oauth"].register_operator_client(
            session_token=_login(world, "owner"),
            client_name="Narrow",
            redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
            scopes="cubi.identity",
        )
        assert list(narrow.scopes) == [SCOPE_IDENTITY]

    def test_a_pinned_id_already_taken_is_refused_rather_than_updated(self, world):
        session = _login(world, "owner")
        first = world["oauth"].register_operator_client(
            session_token=session,
            client_name="Qoder Desktop",
            redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
            client_id="cubi-stable",
        )
        with pytest.raises(OAuthError) as raised:
            world["oauth"].register_operator_client(
                session_token=session,
                client_name="Impostor",
                redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
                client_id="cubi-stable",
            )
        assert raised.value.code == "invalid_client"
        stored, secret_hash = world["store"].find_client("cubi-stable")
        assert stored.client_name == first.client_name
        assert stored.redirect_uris == first.redirect_uris
        assert secret_hash is None

    def test_the_registered_client_walks_the_whole_loopback_flow(self, world):
        """A pinned operator client is usable, including from a port that moved.

        RFC 8252 lets an installed app listen on any loopback port, and the connector
        does: the registered URI is ``:52425`` while this run redeems from ``:52999``.
        ``OAuthClient.allows_dynamic_port`` is what forgives it, and nothing else about
        the flow differs from a dynamically registered client - which is the property
        that makes a static client worth operating at all.
        """

        client = world["oauth"].register_operator_client(
            session_token=_login(world, "owner"),
            client_name="Qoder Desktop",
            redirect_uris=list(OPERATOR_REDIRECT_ALLOWLIST),
            client_id="cubi-flow-client",
        )
        assert client.allows_dynamic_port is True
        moved = "http://127.0.0.1:52999/oauth/callback"
        outcome, verifier = _authorize(
            world,
            token=_login(world),
            client=client,
            redirect_uri=moved,
            consent="allow",
        )
        tokens = world["oauth"].exchange_code(
            client_id=client.client_id,
            code=_code_from(outcome.redirect_url),
            redirect_uri=moved,
            code_verifier=verifier,
        )
        assert tokens.access_token.startswith(ACCESS_TOKEN_PREFIX)
        identity = world["oauth"].resolve_access_token(tokens.access_token)
        assert identity.user_id == "u-1"
        refreshed = world["oauth"].refresh(
            client_id=client.client_id, refresh_token=tokens.refresh_token
        )
        assert refreshed.access_token != tokens.access_token


class TestNoPlaintextCredential:
    def test_the_store_holds_only_hashes_of_issued_credentials(self, world):
        session_token = _login(world)
        outcome, verifier = _authorize(world, token=session_token, consent="allow")
        code = _code_from(outcome.redirect_url)
        tokens = world["oauth"].exchange_code(
            client_id=world["client"].client_id,
            code=code,
            redirect_uri=REDIRECT_URI,
            code_verifier=verifier,
        )
        rows = world["conn"].execute(
            "SELECT code_hash FROM oauth_authorization_code"
        ).fetchall()
        assert [row[0] for row in rows] == [hash_credential(code)]
        stored = world["conn"].execute("SELECT token_hash, kind FROM oauth_token").fetchall()
        assert sorted(row[1] for row in stored) == ["access", "refresh"]
        assert {row[0] for row in stored} == {
            hash_credential(tokens.access_token),
            hash_credential(tokens.refresh_token),
        }
        # Nothing anywhere in the grant tables reproduces a live credential.
        dump = str(stored) + str(rows)
        for credential in (code, tokens.access_token, tokens.refresh_token, verifier):
            assert credential not in dump
        assert PASSWORD not in dump

    def test_a_client_secret_is_never_stored_in_the_clear(self, world):
        client, secret = world["oauth"].register_client(
            client_name="Trusted Connector",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            public=False,
        )
        row = world["conn"].execute(
            "SELECT secret_hash FROM oauth_clients WHERE client_id=?", (client.client_id,)
        ).fetchone()
        assert secret is not None
        assert row[0] == hash_credential(secret)
        assert secret not in str(row)

    def test_the_authorize_redirect_carries_only_the_code(self, world):
        outcome, _verifier = _authorize(world, token=_login(world), consent="allow")
        assert outcome.redirect_url is not None
        assert outcome.redirect_url.count(CODE_PREFIX) == 1
        assert ACCESS_TOKEN_PREFIX not in outcome.redirect_url
        assert REFRESH_TOKEN_PREFIX not in outcome.redirect_url
