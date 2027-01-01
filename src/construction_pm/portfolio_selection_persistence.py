"""File > Select Project Portfolio: which project set the session's list answers to.

Help G57535-02, *P6 Professional Help*, Chapter 2 "Using Hot Keys"
(``docs/reference/help/engineering-v26/pages.txt:2062``) binds ``Alt-F, L`` to
**Select Project Portfolio**, and the same file describes the command twice more: the
action-toolbar row (``:2853-2862``) says "When you open a portfolio, the module closes all
open projects, then displays the projects contained in the selected portfolio in the Projects
window", and "Change the current portfolio" (``:6750-6759``) gives the sequence File, Select
Project Portfolio -> select a portfolio -> OK -> Yes, with the note that all open projects and
project-related windows close. The Open Project and Welcome dialog texts (``:33562-33564``,
``:37564-37575``) state what the choice is *for*: "Only projects in the selected portfolio are
available in the Open Project table."

CUBI has no portfolio table, and inventing one would be the fake this register forbids: the
product replaced P6's EPS with a persisted **Business Domain** on the project record
(:class:`construction_pm.application.project_lifecycle.ProjectSummary`, field
``business_domain``, whose own comment says "CUBI replaces the P6 EPS classification with a
Business Domain"), and the Enterprise menu that would have owned portfolio authoring was
removed by product decision (``8235b8a``, recorded on ``ENG-KEY-K071`` as
``MENU_ABSENT_BY_PRODUCT_DECISION``). So the portfolio rows here are **derived from the
projects the session can actually read**: one row per business domain those projects carry,
plus Help's own unfiltered state. Nothing is listed that has no project behind it, and a
domain with no project in it is not a portfolio.

What is persisted is only the *choice*, keyed by session id:

``portfolio_selection``
    ``session_id`` -> ``portfolio_key`` plus the instant it was set. It is a login-scoped
    preference, not tenant data: no other session reads it, it survives neither logout nor a
    ``--reset``, and it never appears in a project row. That is why the write is not in
    :mod:`construction_pm.privilege_gates` - ``GATE_RULES`` gates project mutations, and this
    changes no project - and why the read rides the ordinary project read. The module
    docstring of :mod:`construction_pm.privilege_gates` states both rules ("Every other read
    stays under the coarse ``project.read``/``form.read`` policy"; "session read and logout
    stay reachable").

The selection is stored on whichever engine the deployment runs on: the preview slice borrows the
SQLite connection the activity master uses and ``initialize()`` is ``IF NOT EXISTS``; the hosted
composition borrows the request-scoped PostgreSQL connection the same repository is bound to, and
the relation arrives with :mod:`construction_pm.deployment.migrations` step 76 rather than from
composition, like step 50's leveling register. ``None`` is still a real answer, and now only for a
repository the composition does not recognise: without a store the picker still lists the derived
portfolios (they come from the project register), it reports ``persisted=false``, and setting one is
refused with ``PORTFOLIO_STORE_UNAVAILABLE`` rather than remembered in a way that would vanish on the
next request. On the hosted engine that refusal was unreachable-by-design: the deployment always
hands a PostgreSQL repository, so the choice could never be stored at all.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping, Protocol

from .register_transaction import transaction_scope

PORTFOLIO_SCHEMA_VERSION = "1"

#: The wire contract ``apps/web/src/workspace-portfolio.ts`` parses.
PORTFOLIO_SELECTION_CONTRACT = "cubi-portfolio-selection.v1"

#: Help's unfiltered state: every project the session may read (``Open Project`` with no
#: portfolio chosen, which is what the dialog shows before the first selection).
ALL_PORTFOLIO_KEY = "all"

#: The bucket for projects whose persisted ``business_domain`` is the empty string - P6's
#: "no EPS assigned", which Help keeps visible rather than hiding the project.
UNASSIGNED_PORTFOLIO_KEY = "unassigned"

CREATE_PORTFOLIO_SELECTION = """
CREATE TABLE IF NOT EXISTS portfolio_selection (
    session_id TEXT NOT NULL PRIMARY KEY,
    portfolio_key TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    schema_version TEXT NOT NULL DEFAULT '{version}'
)
""".format(version=PORTFOLIO_SCHEMA_VERSION)

#: One statement set for both engines, in the house style of
#: :mod:`construction_pm.mcp_project_selection`: written with ``?`` placeholders and rewritten
#: to ``%s`` only by the PostgreSQL subclass. ``ON CONFLICT`` needs no dialect branch because
#: both engines support the target-column form, and ``updated_at`` stays TEXT rather than
#: TIMESTAMPTZ so one ISO bind cannot hit the type mismatch that made the OAuth client
#: registration answer 500 on Postgres (``tests/test_oauth_store_postgres_types.py``).
SELECT_PORTFOLIO_KEY = (
    "SELECT portfolio_key FROM portfolio_selection WHERE session_id=?"
)

UPSERT_PORTFOLIO_KEY = (
    "INSERT INTO portfolio_selection (session_id, portfolio_key, updated_at, schema_version) "
    "VALUES (?, ?, ?, ?) "
    "ON CONFLICT(session_id) DO UPDATE SET portfolio_key=excluded.portfolio_key, "
    "updated_at=excluded.updated_at, schema_version=excluded.schema_version"
)

COUNT_PORTFOLIO_SESSIONS = (
    "SELECT COUNT(*) FROM portfolio_selection WHERE portfolio_key=?"
)


def _stamp(now: datetime) -> str:
    """The one instant format both engines bind, so a row says the same thing either way."""

    return (
        now.isoformat(timespec="seconds")
        if now.tzinfo is None
        else now.astimezone().isoformat(timespec="seconds")
    )


class PortfolioSelectionError(RuntimeError):
    """A stable code the route passes through unchanged."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class PortfolioOption:
    """One row of the picker: what it selects, how many projects it really contains, and
    where that number came from. ``project_ids`` is the membership itself, so a caller can
    filter without re-deriving it."""

    key: str
    label: str
    project_count: int
    source: str
    project_ids: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "project_count": self.project_count,
            "source": self.source,
            "project_ids": list(self.project_ids),
        }


class PortfolioSelectionStore(Protocol):
    """The session's current portfolio, read and written."""

    def get(self, *, session_id: str) -> str:
        ...

    def set(self, *, session_id: str, portfolio_key: str, now: datetime) -> str:
        ...


class SQLitePortfolioSelectionStore:
    """The selection table over the deployment's SQLite connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        with self.connection:
            self.connection.execute(CREATE_PORTFOLIO_SELECTION)

    def get(self, *, session_id: str) -> str:
        _require_session(session_id)
        row = self.connection.execute(
            SELECT_PORTFOLIO_KEY,
            (session_id,),
        ).fetchone()
        return ALL_PORTFOLIO_KEY if row is None else str(row[0])

    def set(self, *, session_id: str, portfolio_key: str, now: datetime) -> str:
        _require_session(session_id)
        key = _require_key(portfolio_key)
        stamp = _stamp(now)
        with self.connection:
            self.connection.execute(
                UPSERT_PORTFOLIO_KEY,
                (session_id, key, stamp, PORTFOLIO_SCHEMA_VERSION),
            )
        return key

    def sessions_using(self, portfolio_key: str) -> int:
        """How many live sessions currently answer to ``portfolio_key``.

        Not part of the request path - it is what a test uses to prove the table is real
        rather than an echo of the argument.
        """
        return int(
            self.connection.execute(
                COUNT_PORTFOLIO_SESSIONS,
                (_require_key(portfolio_key),),
            ).fetchone()[0]
        )


class PostgresPortfolioSelectionStore:
    """The same preference table on the deployment's PostgreSQL connection.

    The hosted composition hands repositories a request-scoped connection, so this class differs
    from :class:`SQLitePortfolioSelectionStore` in exactly two things: the placeholder the driver
    speaks, and who owns the transaction. ``with connection:`` is SQLite's idiom and would commit
    a request transaction the boundary opened, so a write runs inside
    :func:`~construction_pm.register_transaction.transaction_scope`, which issues a real ``BEGIN``
    only when the connection is idle and a ``SAVEPOINT`` when a request already holds one - the
    same rule the leveling-log and tracking-layout registers follow.

    Two initialization halves, because a migration step and a composition do not own the same
    transaction: :meth:`initialize_schema` emits the relation and commits nothing (migration step
    76 calls it inside the transaction the boot owns), while :meth:`initialize` additionally
    commits, for a caller that holds its own connection. The relation itself arrives with the
    migration on a deployed database, exactly like step 50's leveling register, so composition
    never runs DDL against a pooled request connection.
    """

    placeholder = "%s"

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def _sql(self, statement: str) -> str:
        return statement.replace("?", self.placeholder)

    def initialize_schema(self) -> None:
        self.connection.execute(CREATE_PORTFOLIO_SELECTION)

    def initialize(self) -> None:
        self.initialize_schema()
        commit = getattr(self.connection, "commit", None)
        if callable(commit):
            commit()

    def get(self, *, session_id: str) -> str:
        _require_session(session_id)
        row = self.connection.execute(
            self._sql(SELECT_PORTFOLIO_KEY), (session_id,)
        ).fetchone()
        return ALL_PORTFOLIO_KEY if row is None else str(row[0])

    def set(self, *, session_id: str, portfolio_key: str, now: datetime) -> str:
        _require_session(session_id)
        key = _require_key(portfolio_key)
        stamp = _stamp(now)
        with transaction_scope(self.connection):
            self.connection.execute(
                self._sql(UPSERT_PORTFOLIO_KEY),
                (session_id, key, stamp, PORTFOLIO_SCHEMA_VERSION),
            )
        return key

    def sessions_using(self, portfolio_key: str) -> int:
        return int(
            self.connection.execute(
                self._sql(COUNT_PORTFOLIO_SESSIONS), (_require_key(portfolio_key),)
            ).fetchone()[0]
        )


class InMemoryPortfolioSelectionStore:
    """The same contract for a deployment with no SQLite connection.

    Deliberately not composed by :mod:`construction_pm.http.production_composition`: a
    process-local dict would make the picker promise a filter that only one worker remembers,
    which is worse than refusing. It exists so the derivation and the matching rules can be
    exercised without a database, and so a deployment that does want a volatile preference can
    say so in one place.
    """

    def __init__(self) -> None:
        self._keys: dict[str, str] = {}

    def initialize(self) -> None:  # mirrors the SQLite store's lifecycle hook
        return None

    def get(self, *, session_id: str) -> str:
        _require_session(session_id)
        return self._keys.get(session_id, ALL_PORTFOLIO_KEY)

    def set(self, *, session_id: str, portfolio_key: str, now: datetime) -> str:
        _require_session(session_id)
        key = _require_key(portfolio_key)
        self._keys[session_id] = key
        return key


def derive_portfolios(projects: Iterable[Any]) -> tuple[PortfolioOption, ...]:
    """The portfolios a project register implies: Help's unfiltered row, then one row per
    business domain that actually has a project in it, ordered by size and then by key so the
    list is stable across requests.

    ``projects`` is any iterable with ``project_id`` and ``business_domain`` attributes
    (``ProjectSummary`` in production, a mapping-backed stand-in in tests). A project with no
    domain lands in :data:`UNASSIGNED_PORTFOLIO_KEY` rather than disappearing, because a
    portfolio that silently drops records is not the filter Help describes.
    """

    listed = list(projects)
    buckets: dict[str, list[tuple[str, ...]]] = {}
    for project in listed:
        project_id = str(_attr(project, "project_id") or "")
        domain = str(_attr(project, "business_domain") or "").strip()
        key = domain if domain else UNASSIGNED_PORTFOLIO_KEY
        buckets.setdefault(key, []).append((project_id,))
    # The unfiltered row keeps the register's own order; only the derived buckets are sorted,
    # because a portfolio's membership has no order of its own until the list is drawn.
    all_ids = tuple(str(_attr(project, "project_id") or "") for project in listed)
    options = [
        PortfolioOption(
            key=ALL_PORTFOLIO_KEY,
            label="All Projects",
            project_count=len(all_ids),
            source="session-project-register",
            project_ids=all_ids,
        )
    ]
    for key in sorted(buckets, key=lambda name: (-len(buckets[name]), name)):
        if key == ALL_PORTFOLIO_KEY:
            continue
        options.append(
            PortfolioOption(
                key=key,
                label=key.replace("_", " ").title() if key != UNASSIGNED_PORTFOLIO_KEY else "Unclassified",
                project_count=len(buckets[key]),
                source="project.business_domain",
                project_ids=tuple(sorted(item[0] for item in buckets[key])),
            )
        )
    return tuple(options)


def portfolio_keys(options: Iterable[PortfolioOption]) -> tuple[str, ...]:
    return tuple(option.key for option in options)


def is_known_portfolio(options: Iterable[PortfolioOption], key: str) -> bool:
    return key in portfolio_keys(options)


def matches_portfolio(project: Any, portfolio_key: str) -> bool:
    """Help's filter sentence, applied to one record."""

    if portfolio_key == ALL_PORTFOLIO_KEY:
        return True
    domain = str(_attr(project, "business_domain") or "").strip()
    if portfolio_key == UNASSIGNED_PORTFOLIO_KEY:
        return domain == ""
    return domain == portfolio_key


def filter_projects(projects: Iterable[Any], portfolio_key: str) -> tuple[Any, ...]:
    return tuple(project for project in projects if matches_portfolio(project, portfolio_key))


def portfolio_payload(
    *,
    projects: Iterable[Any],
    current_key: str,
    persisted: bool,
) -> dict[str, Any]:
    """The answer ``GET /api/session/portfolio`` gives: the rows, the current one, and whether
    the current one is stored data or only this request's default."""

    options = derive_portfolios(projects)
    key = current_key if is_known_portfolio(options, current_key) else ALL_PORTFOLIO_KEY
    return {
        "contract_version": PORTFOLIO_SELECTION_CONTRACT,
        "portfolios": [option.as_dict() for option in options],
        "current": key,
        "persisted": bool(persisted),
        "current_project_count": next(
            (option.project_count for option in options if option.key == key), 0
        ),
        "total_project_count": len(list(projects)),
    }


def _attr(project: Any, name: str) -> Any:
    if isinstance(project, Mapping):
        return project.get(name)
    return getattr(project, name, None)


def _require_session(session_id: str) -> None:
    if not str(session_id or ""):
        raise PortfolioSelectionError("PORTFOLIO_SESSION_REQUIRED")


def _require_key(portfolio_key: str) -> str:
    key = str(portfolio_key or "").strip()
    if not key or len(key) > 120 or any(char in key for char in "\r\n\t"):
        raise PortfolioSelectionError("PORTFOLIO_KEY_INVALID")
    return key
