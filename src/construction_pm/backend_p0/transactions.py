from __future__ import annotations

import sqlite3
from contextlib import AbstractContextManager
from typing import Protocol


class TransactionManager(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...


class SQLiteTransactionManager:
    """Application-owned transaction boundary; outer transactions use BEGIN IMMEDIATE."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self._savepoint_counter = 0

    def transaction(self) -> AbstractContextManager[None]:
        return _SQLiteTransaction(self)


class _SQLiteTransaction(AbstractContextManager[None]):
    def __init__(self, manager: SQLiteTransactionManager) -> None:
        self.manager = manager
        self.connection = manager.connection
        self._owner = False
        self._savepoint: str | None = None

    def __enter__(self) -> None:
        if self.connection.in_transaction:
            self.manager._savepoint_counter += 1
            self._savepoint = f"backend_p0_sp_{self.manager._savepoint_counter}"
            self.connection.execute(f"SAVEPOINT {self._savepoint}")
        else:
            self.connection.execute("BEGIN IMMEDIATE")
            self._owner = True
        return None

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        if self._savepoint is not None:
            savepoint, self._savepoint = self._savepoint, None
            try:
                if exc_type is None:
                    self.connection.execute(f"RELEASE SAVEPOINT {savepoint}")
                else:
                    self.connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                    self.connection.execute(f"RELEASE SAVEPOINT {savepoint}")
            except sqlite3.OperationalError as error:
                # Several stores answer a rejected write with ``connection.rollback()``
                # and some commit the shared connection, which ends the request
                # transaction and destroys every savepoint inside it. Releasing a
                # savepoint that is already gone raised a raw OperationalError, and the
                # route surfaced that as ``ADMIN_REQUEST_INVALID`` on a request whose
                # work had in fact been accepted - or, on the failure path, let a
                # partially written frame continue unnoticed.
                if "no such savepoint" not in str(error):
                    raise
                if exc_type is not None and self.connection.in_transaction:
                    # Nothing can be rolled back to selectively, so drop the whole
                    # transaction rather than keep half of a failed frame's work.
                    self.connection.rollback()
            return False
        if self._owner:
            if not self.connection.in_transaction:
                # A frame below this one finished the transaction itself, which is how
                # several stores report an accepted or rejected write. There is nothing
                # left for this boundary to commit or roll back.
                return False
            if exc_type is None:
                self.connection.commit()
            else:
                self.connection.rollback()
        return False
