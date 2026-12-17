"""The transaction rule every persisted register shares.

Three document registers -- Global Change (UTIL-001), the tracking-layout register
(TRK-002) and the leveling-log register (SCH-005) -- write more than one row per
accepted request, so each needs the same guarantee: the rows land together or not at
all, and a rejected write cannot leave the request that carried it unusable. Each also
runs on two engines, the SQLite file behind the preview slice and the request-scoped
PostgreSQL connection behind the deployment, and the two do not speak the same
transaction dialect.

Stating the rule once is what lets a register carry two thin store classes whose only
differences are placeholders and column types. :mod:`construction_pm.global_change_persistence`
re-exports this function under its original name; the tracking-layout and leveling-log
stores import it from here.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator


@contextmanager
def transaction_scope(connection: object) -> Iterator[None]:
    """Enter the transaction a write needs, in whichever dialect the connection speaks.

    One guarantee in three cases: a statement issued inside this scope is either
    fully applied or fully absent, and the scope never ends a transaction it did
    not open.

    * ``sqlite3.Connection`` -- the historical behavior, unchanged: if the caller is
      already inside a transaction (``GlobalChangeService.apply`` opened one) the
      scope does nothing; otherwise it opens ``BEGIN IMMEDIATE`` and commits, or
      rolls back and re-raises.
    * a psycopg connection, which includes the deployment's ``RequestConnection``
      proxy (it delegates every attribute to the pooled connection) -- psycopg 3.3
      exposes no ``in_transaction`` attribute, so the SQLite test cannot be reused
      here, and the request boundary already owns the transaction. psycopg's own
      ``transaction()`` is the missing primitive: a real ``BEGIN`` while the
      connection is idle, a ``SAVEPOINT`` when a request transaction is already
      open, so a rejected write is discarded selectively instead of ending the
      request that carried it.
    * anything else is left alone. A connection this module does not understand
      must not be handed a ``BEGIN`` in a dialect it may not speak; the composition
      gate is what refuses such a repository instead.
    """

    if isinstance(connection, sqlite3.Connection):
        if connection.in_transaction:
            yield
            return
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            raise
        else:
            connection.commit()
        return

    open_transaction = getattr(connection, "transaction", None)
    if callable(open_transaction):
        with open_transaction():
            yield
        return

    yield


__all__ = ["transaction_scope"]
