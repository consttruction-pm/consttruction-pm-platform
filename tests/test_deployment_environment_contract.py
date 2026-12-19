"""The "Required environment variables" table is the loader's contract, not a suggestion.

`docs/deploy/PRODUCTION_VERCEL.md` lists twelve environment rows and seven of them carry a number or a
behaviour that a deployment depends on: `CONSTRUCTION_PM_DB_POOL_SIZE` is "1-8, default 2",
`CONSTRUCTION_PM_DB_CONNECT_TIMEOUT` is "2-30, default 10", `CONSTRUCTION_PM_SESSION_SECRET` is
"at least 32 characters", an empty `CONSTRUCTION_PM_DB_SCHEMA` "means the connection default",
`CONSTRUCTION_PM_PUBLIC_ORIGIN` must be an "Exact HTTPS origin",
`CONSTRUCTION_PM_INSECURE_COOKIES` is "never in production" - the table says only the loopback E2E
harness avoids the `Secure` flag, and it does so by constructing settings directly - and
`CONSTRUCTION_PM_DATABASE_URL`, marked required, is only the first of the two keys the loader reads.
Row 78 measured all of it off the loader itself (@`row78-env-table-1797704800.json`, 37 claims, all
reproduced by `ProductionSettings.from_environment` and `load_identity_settings`) and off the platform's
own inventory (@`row78-env-witness-1797704037.json`, which is where the DSN fallback stopped being
theoretical: production carries the integration key and not the app key).

Nothing in the suite read those numbers before this file: the existing production-runtime gates compose
the runtime and check the missing-configuration code, and the entrypoint gates read the two committed
`vercel.json` files. A silent widening of the pool clamp, a dropped lower bound on the connect timeout,
or a secret floor that falls to 16 characters would have shipped with CI green while the table kept
printing the old values.

No test here opens a socket, touches a database, or reads a real deployment's environment: every case
passes an explicit mapping to `from_environment`, the DSNs point at port 1 and at `.invalid` hosts, and
neither is ever a PostgreSQL listener.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

import pytest

from construction_pm.deployment.production_runtime import (
    ProductionConfigurationError,
    ProductionSettings,
)
from construction_pm.identity_session import load_identity_settings

SECRET = "abcdefghijklmnopqrstuvwxyz012345"          # exactly 32 characters
# The canonical production alias, which is also the stored value of the real
# `CONSTRUCTION_PM_PUBLIC_ORIGIN`; no credential is involved and nothing connects to it here.
HTTPS_ORIGIN = "https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
# Port 1 is never a PostgreSQL listener, so a loader that decided to connect would fail here rather
# than quietly passing against a developer database.
DEAD_DSN = "postgresql://gate:gate@127.0.0.1:1/cubi_environment_gate"
# A .invalid host cannot resolve, so this DSN is only ever parsed.
SESSION_POOLER_DSN = "postgresql://gate:gate@session-pooler.invalid:6543/cubi_environment_gate"


def _repo_root() -> Path:
    """The checkout that owns this test file, found by marker rather than by directory name."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "src" / "construction_pm").is_dir() and (
            parent / "docs" / "deploy" / "PRODUCTION_VERCEL.md"
        ).is_file():
            return parent
    raise AssertionError(f"no checkout root above {here}")


REPO_ROOT = _repo_root()
WEB_ROOT = REPO_ROOT / "apps" / "web"


def _env(**overrides: str | None) -> dict[str, str]:
    """A complete production environment, with `None` used to delete a key."""
    base = {
        "CONSTRUCTION_PM_DATABASE_URL": DEAD_DSN,
        "CONSTRUCTION_PM_SESSION_SECRET": SECRET,
        "CONSTRUCTION_PM_PUBLIC_ORIGIN": HTTPS_ORIGIN,
        # Always supplied: the loader must not walk the filesystem looking for a static root.
        "CUBI_WEB_ROOT": str(WEB_ROOT),
    }
    for key, value in overrides.items():
        if value is None:
            base.pop(key, None)
        else:
            base[key] = value
    return base


def _settings(**overrides: str | None) -> ProductionSettings:
    return ProductionSettings.from_environment(_env(**overrides))


def _code(overrides: dict[str, str | None]) -> str:
    env = _env(**overrides)
    with pytest.raises(ProductionConfigurationError) as caught:
        ProductionSettings.from_environment(env)
    return str(caught.value)


def test_the_documented_defaults_are_what_the_loader_uses():
    """Unset and empty both fall back to the two numbers the table prints."""
    unset = _settings()
    empty = _settings(CONSTRUCTION_PM_DB_POOL_SIZE="", CONSTRUCTION_PM_DB_CONNECT_TIMEOUT="")
    assert unset.max_pool_size == 2, unset.max_pool_size
    assert unset.connect_timeout == 10, unset.connect_timeout
    assert (empty.max_pool_size, empty.connect_timeout) == (2, 10), empty
    assert unset.schema == "", unset.schema
    assert unset.secure_cookies is True, unset.secure_cookies
    assert Path(str(unset.static_root)) == WEB_ROOT, unset.static_root


def test_the_documented_pool_band_is_clamped_at_both_edges():
    """`1-8`: one below lands on 1, one above lands on 8, and the edges pass through."""
    assert _settings(CONSTRUCTION_PM_DB_POOL_SIZE="0").max_pool_size == 1
    assert _settings(CONSTRUCTION_PM_DB_POOL_SIZE="1").max_pool_size == 1
    assert _settings(CONSTRUCTION_PM_DB_POOL_SIZE="2").max_pool_size == 2
    assert _settings(CONSTRUCTION_PM_DB_POOL_SIZE="8").max_pool_size == 8
    assert _settings(CONSTRUCTION_PM_DB_POOL_SIZE="9").max_pool_size == 8
    assert _settings(CONSTRUCTION_PM_DB_POOL_SIZE="99").max_pool_size == 8


def test_the_documented_timeout_band_is_clamped_at_both_edges():
    """`2-30`: the table's band is the loader's band, in both directions."""
    assert _settings(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT="1").connect_timeout == 2
    assert _settings(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT="2").connect_timeout == 2
    assert _settings(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT="30").connect_timeout == 30
    assert _settings(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT="31").connect_timeout == 30
    assert _settings(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT="999").connect_timeout == 30


def test_a_non_numeric_band_value_is_a_crash_not_a_silent_default():
    """The table promises a number; a word is a deployment error, not a default.

    Recorded rather than invented: the loader calls ``int()`` on the raw value, so a typo surfaces as a
    ``ValueError`` at composition. Row 78 measured this as ``ValueError`` and the table does not claim a
    ``ProductionConfigurationError`` code here, so the behaviour is pinned as it is - if a future change
    turns it into a configuration code, this test says so loudly.
    """
    with pytest.raises(ValueError):
        _settings(CONSTRUCTION_PM_DB_POOL_SIZE="two")
    with pytest.raises(ValueError):
        _settings(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT="ten")


def test_the_session_secret_floor_is_thirty_two_characters():
    """`>= 32`: one short is refused, exactly 32 and 33 are accepted."""
    assert len(SECRET) == 32
    assert _settings().session_secret == SECRET
    assert _settings(CONSTRUCTION_PM_SESSION_SECRET=SECRET + "x").session_secret == SECRET + "x"
    for value, label in ((SECRET[:31], "31 characters"), ("   ", "blank")):
        assert _code({"CONSTRUCTION_PM_SESSION_SECRET": value}) == (
            "CONSTRUCTION_PM_SESSION_SECRET_MISSING"
        ), label


def test_an_empty_schema_means_the_connection_default_and_injection_is_refused():
    """The table's "empty means the connection default" and the identifier guard are one rule."""
    assert _settings(CONSTRUCTION_PM_DB_SCHEMA="").schema == ""
    assert _settings(CONSTRUCTION_PM_DB_SCHEMA="   ").schema == ""
    assert _settings(CONSTRUCTION_PM_DB_SCHEMA="cubi_test").schema == "cubi_test"
    for value in ("public; drop table x", '"public"', "1schema", "sch ema"):
        assert _code({"CONSTRUCTION_PM_DB_SCHEMA": value}) == (
            "CONSTRUCTION_PM_DB_SCHEMA_INVALID"
        ), value


def test_an_https_deployment_can_never_mint_an_insecure_cookie():
    """Both arms agree: the hatch is inert over HTTPS and the production path rejects plain HTTP.

    The table marks `CONSTRUCTION_PM_INSECURE_COOKIES` "never in production" and says the loopback E2E
    harness avoids `Secure` by constructing settings directly. Measured: a mapping that sets the hatch
    and an HTTPS origin still yields ``secure_cookies=True``, and a mapping that sets the hatch with a
    plain-HTTP origin never reaches cookies at all - `from_environment` refuses the origin first.
    """
    assert _settings(CONSTRUCTION_PM_INSECURE_COOKIES="true").secure_cookies is True
    assert _code({
        "CONSTRUCTION_PM_PUBLIC_ORIGIN": "http://127.0.0.1:8000",
        "CONSTRUCTION_PM_INSECURE_COOKIES": "true",
    }) == "CONSTRUCTION_PM_PUBLIC_ORIGIN_INVALID"
    assert _code({"CONSTRUCTION_PM_PUBLIC_ORIGIN": "http://db.example"}) == (
        "CONSTRUCTION_PM_PUBLIC_ORIGIN_INVALID"
    )
    assert _code({"CONSTRUCTION_PM_PUBLIC_ORIGIN": None}) == "CONSTRUCTION_PM_PUBLIC_ORIGIN_INVALID"


def test_the_insecure_cookie_hatch_is_loopback_only_and_word_limited():
    """`1`, `true` and `yes` disable `Secure` for a non-HTTPS origin; nothing else does.

    This is the harness arm the table describes, read at the layer where the hatch lives. An HTTPS
    origin ignores every spelling of the variable, and a plain-HTTP origin without the variable stays
    secure, so the escape hatch is a deliberate act rather than a default.
    """
    http = "http://127.0.0.1:8000"
    assert load_identity_settings({"CONSTRUCTION_PM_SESSION_SECRET": SECRET,
                                   "CONSTRUCTION_PM_PUBLIC_ORIGIN": HTTPS_ORIGIN,
                                   "CONSTRUCTION_PM_INSECURE_COOKIES": "true"}
                                  )["secure_cookies"] is True
    for word in ("1", "true", "yes"):
        assert load_identity_settings({"CONSTRUCTION_PM_SESSION_SECRET": SECRET,
                                       "CONSTRUCTION_PM_PUBLIC_ORIGIN": http,
                                       "CONSTRUCTION_PM_INSECURE_COOKIES": word}
                                      )["secure_cookies"] is False, word
    assert load_identity_settings({"CONSTRUCTION_PM_SESSION_SECRET": SECRET,
                                   "CONSTRUCTION_PM_PUBLIC_ORIGIN": http}
                                  )["secure_cookies"] is True
    assert load_identity_settings({"CONSTRUCTION_PM_SESSION_SECRET": SECRET,
                                   "CONSTRUCTION_PM_PUBLIC_ORIGIN": http,
                                   "CONSTRUCTION_PM_INSECURE_COOKIES": "maybe"}
                                  )["secure_cookies"] is True


def test_the_environment_is_read_from_the_mapping_it_is_given():
    """Two calls with different mappings give different settings: nothing is captured at import.

    The section says secrets are read at request time, so a settings object must not be a module-level
    singleton: the same function called twice with a different pool size returns the two different
    numbers, and the trailing slash on an origin is normalised on each read.
    """
    first = ProductionSettings.from_environment(_env(CONSTRUCTION_PM_DB_POOL_SIZE="3"))
    second = ProductionSettings.from_environment(_env(CONSTRUCTION_PM_DB_POOL_SIZE="6"))
    assert (first.max_pool_size, second.max_pool_size) == (3, 6)
    slashed = ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_PUBLIC_ORIGIN=HTTPS_ORIGIN + "/"))
    assert slashed.public_origin == HTTPS_ORIGIN, slashed.public_origin
    assert first.session_secret == second.session_secret == SECRET


def test_the_dsn_and_pooler_shape_the_table_describes_is_enforced():
    """Only a PostgreSQL DSN loads, and a pooler host has to look like Supabase's own."""
    assert _code({"CONSTRUCTION_PM_DATABASE_URL": None}) == "CONSTRUCTION_PM_DATABASE_URL_INVALID"
    assert _code({"CONSTRUCTION_PM_DATABASE_URL": "mysql://u:p@h/db"}) == (
        "CONSTRUCTION_PM_DATABASE_URL_INVALID"
    )
    assert _code({"CUBI_DATABASE_POOLER_HOST": "evil.example.com"}) == (
        "CUBI_DATABASE_POOLER_HOST_INVALID"
    )
    assert _code({"CUBI_DATABASE_POOLER_HOST": "aws-.pooler.supabase.com"}) == (
        "CUBI_DATABASE_POOLER_HOST_INVALID"
    )
    # The socket-style DSN is still a postgres URI and loads without any pooler involvement.
    assert ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DATABASE_URL="postgres://u:p@/cubi")).max_pool_size == 2


def test_the_documented_dsn_key_wins_and_the_transaction_pooler_key_is_never_read():
    """The table's required key is a preference, not the only source - and one key is excluded on purpose.

    Row 78 read the platform inventory and found production carrying `POSTGRES_URL_NON_POOLING` rather
    than `CONSTRUCTION_PM_DATABASE_URL` (@`row78-env-witness-1797704037.json`), which is exactly what the
    loader's comment describes: use the app-specific key when the branch has one, otherwise the Supabase
    integration's session-pooler DSN, and never `POSTGRES_URL`, whose transaction pooling is incompatible
    with this runtime's prepared statements. All three arms are pinned so neither the documented fallback
    nor its deliberate exclusion can be edited away silently. No connection is attempted: the hosts are
    synthetic and the loader only parses.
    """
    session_only = ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DATABASE_URL=None, POSTGRES_URL_NON_POOLING=SESSION_POOLER_DSN))
    assert urlparse(session_only.database_url).hostname == "session-pooler.invalid", session_only
    both = ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DATABASE_URL=DEAD_DSN, POSTGRES_URL_NON_POOLING=SESSION_POOLER_DSN))
    assert urlparse(both.database_url).hostname == "127.0.0.1", both
    assert _code({
        "CONSTRUCTION_PM_DATABASE_URL": None,
        "POSTGRES_URL": "postgresql://u:p@transaction-pooler.invalid:6543/cubi",
    }) == "CONSTRUCTION_PM_DATABASE_URL_INVALID"


def test_the_table_in_the_document_prints_the_numbers_the_loader_clamps_to():
    """Read the living table and the loader side by side, so prose and code cannot drift apart.

    This is the guard that makes the previous tests meaningful: it parses the documented ranges out of
    `docs/deploy/PRODUCTION_VERCEL.md` and asserts they are the same numbers the code produces. The
    search is bounded to the lines above the living limit, so an archived row that quotes one of these
    names later in the document cannot satisfy it.
    """
    text = (REPO_ROOT / "docs" / "deploy" / "PRODUCTION_VERCEL.md").read_text(
        encoding="utf-8").replace("\r\n", "\n")
    lines = text.split("\n")
    limit = [i for i, line in enumerate(lines)
             if line.startswith("## Deployment status and the remaining")]
    assert len(limit) == 1, limit
    rows = {}
    for line in lines[:limit[0]]:
        if line.startswith("| `"):
            name = line.split("|")[1].strip().strip("`")
            rows.setdefault(name, line)
    for key in ("CONSTRUCTION_PM_DB_POOL_SIZE", "CONSTRUCTION_PM_DB_CONNECT_TIMEOUT",
                "CONSTRUCTION_PM_SESSION_SECRET", "CONSTRUCTION_PM_DB_SCHEMA",
                "CONSTRUCTION_PM_PUBLIC_ORIGIN", "CONSTRUCTION_PM_INSECURE_COOKIES"):
        assert key in rows, key
    pool = rows["CONSTRUCTION_PM_DB_POOL_SIZE"]
    timeout = rows["CONSTRUCTION_PM_DB_CONNECT_TIMEOUT"]
    band = r"\((\d+)[" + chr(0x2013) + r"-](\d+), default (\d+)\)"
    pool_band = re.search(band, pool)
    timeout_band = re.search(band, timeout)
    assert pool_band is not None, pool
    assert timeout_band is not None, timeout
    assert [int(n) for n in pool_band.groups()] == [1, 8, 2], pool
    assert [int(n) for n in timeout_band.groups()] == [2, 30, 10], timeout
    secret_floor = int(re.search(r"(\d+) characters", rows["CONSTRUCTION_PM_SESSION_SECRET"]
                                 ).group(1))
    assert secret_floor == len(SECRET), (secret_floor, len(SECRET))
    assert ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_SESSION_SECRET="x" * secret_floor)).session_secret == "x" * secret_floor
    with pytest.raises(ProductionConfigurationError) as refused:
        ProductionSettings.from_environment(
            _env(CONSTRUCTION_PM_SESSION_SECRET="x" * (secret_floor - 1)))
    assert str(refused.value) == "CONSTRUCTION_PM_SESSION_SECRET_MISSING"
    assert "Empty means the connection default" in rows["CONSTRUCTION_PM_DB_SCHEMA"]
    assert "https://" in rows["CONSTRUCTION_PM_PUBLIC_ORIGIN"]
    assert "never in production" in rows["CONSTRUCTION_PM_INSECURE_COOKIES"]
    # The required-DSN row is the one row this document had wrong: production satisfies it through the
    # integration key, so the row now names both the fallback and the deliberate exclusion, and the
    # loader's own behaviour is pinned by the test above.
    dsn_row = rows["CONSTRUCTION_PM_DATABASE_URL"]
    assert "POSTGRES_URL_NON_POOLING" in dsn_row, dsn_row
    assert "`POSTGRES_URL`" in dsn_row, dsn_row
    assert "never" in dsn_row, dsn_row
    assert rows["CONSTRUCTION_PM_DATABASE_URL"].split("|")[2].strip().lower().startswith("yes"), dsn_row
    low, high, default = (int(n) for n in pool_band.groups())
    probe = ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DB_POOL_SIZE=str(default)))
    assert probe.max_pool_size == default, probe
    assert ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DB_POOL_SIZE=str(low - 1))).max_pool_size == low
    assert ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DB_POOL_SIZE=str(high + 1))).max_pool_size == high
    low_t, high_t, default_t = (int(n) for n in timeout_band.groups())
    assert ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT=str(default_t))).connect_timeout == default_t
    assert ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT=str(low_t - 1))).connect_timeout == low_t
    assert ProductionSettings.from_environment(
        _env(CONSTRUCTION_PM_DB_CONNECT_TIMEOUT=str(high_t + 1))).connect_timeout == high_t
