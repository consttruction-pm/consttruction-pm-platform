import sqlite3
import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_code_assignment_repository import (
    P6CodeAssignment,
    P6CodeAssignmentPersistenceError,
    SQLiteP6CodeAssignmentRepository,
    P6CodeAssignmentApplicationService,
)


def scope(revision: int = 1) -> BackendScope:
    return BackendScope("tenant-code-assignment", "project-code-assignment", revision)


def assignment(metadata: str | None = "source=xer") -> P6CodeAssignment:
    return P6CodeAssignment(scope(), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1", metadata)


def test_round_trip_scope_isolation_and_deterministic_list() -> None:
    repo = SQLiteP6CodeAssignmentRepository(sqlite3.connect(":memory:"))
    first = assignment()
    assert repo.upsert(first) == first
    assert repo.upsert(first) == first
    assert repo.get(scope(), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1") == first
    repo.upsert(P6CodeAssignment(scope(), "STATUS", "open", "ACTIVITY", "activity-1"))
    assert [x.code_id for x in repo.list(scope())] == ["ACTIVITY_TYPE", "STATUS"]
    assert repo.get(BackendScope("other", "project-code-assignment", 1), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1") is None


def test_immutable_assignment_and_revision_isolation() -> None:
    repo = SQLiteP6CodeAssignmentRepository(sqlite3.connect(":memory:"))
    repo.upsert(assignment())
    with pytest.raises(P6CodeAssignmentPersistenceError, match="IMMUTABLE_ASSIGNMENT"):
        repo.upsert(assignment("changed"))
    assert repo.list(BackendScope("tenant-code-assignment", "project-code-assignment", 2)) == ()


def test_invalid_assignment_fails_closed() -> None:
    repo = SQLiteP6CodeAssignmentRepository(sqlite3.connect(":memory:"))
    bad = P6CodeAssignment(scope(), "", "a", "ACTIVITY", "activity-1")
    with pytest.raises(P6CodeAssignmentPersistenceError, match="INVALID_CODE_ID"):
        repo.upsert(bad)


def test_delete_removes_exactly_the_keyed_assignment() -> None:
    repo = SQLiteP6CodeAssignmentRepository(sqlite3.connect(":memory:"))
    repo.upsert(assignment())
    other = P6CodeAssignment(scope(), "STATUS", "open", "ACTIVITY", "activity-1")
    repo.upsert(other)

    assert repo.delete(scope(), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1") is True
    assert repo.list(scope()) == (other,)
    assert repo.get(scope(), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1") is None
    # A second removal reports the absence; it never invents a success.
    assert repo.delete(scope(), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1") is False
    # Another revision's identically keyed row is not this revision's to delete.
    assert repo.delete(
        BackendScope("tenant-code-assignment", "project-code-assignment", 2),
        "STATUS", "open", "ACTIVITY", "activity-1",
    ) is False
    assert repo.list(scope()) == (other,)


def test_delete_requires_the_full_key() -> None:
    repo = SQLiteP6CodeAssignmentRepository(sqlite3.connect(":memory:"))
    repo.upsert(assignment())
    for kwargs, code in (
        (("", "a", "ACTIVITY", "activity-1"), "INVALID_CODE_ID"),
        (("ACTIVITY_TYPE", "", "ACTIVITY", "activity-1"), "INVALID_VALUE_ID"),
        (("ACTIVITY_TYPE", "a", "", "activity-1"), "INVALID_OWNER_TYPE"),
        (("ACTIVITY_TYPE", "a", "ACTIVITY", ""), "INVALID_OWNER_ID"),
    ):
        with pytest.raises(P6CodeAssignmentPersistenceError, match=code):
            repo.delete(scope(), *kwargs)
    assert repo.list(scope()) != ()


class TransactionManager:
    def __init__(self) -> None:
        self.entered = 0
        self.exited = 0

    class _Transaction:
        def __init__(self, manager: "TransactionManager") -> None:
            self.manager = manager

        def __enter__(self):
            self.manager.entered += 1
            return self

        def __exit__(self, exc_type, exc, tb):
            self.manager.exited += 1
            return False

    def transaction(self):
        return self._Transaction(self)


def test_application_service_owns_assignment_transaction_boundary() -> None:
    repo = SQLiteP6CodeAssignmentRepository(sqlite3.connect(":memory:"))
    manager = TransactionManager()
    service = P6CodeAssignmentApplicationService(repo, manager)
    item = assignment()

    assert service.save(item) == item
    assert service.read(scope(), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1") == item
    assert service.list(scope()) == (item,)
    assert service.delete(scope(), "ACTIVITY_TYPE", "a", "ACTIVITY", "activity-1") is True
    assert service.list(scope()) == ()
    # save, read, list, delete, list: one transaction per service call.
    assert (manager.entered, manager.exited) == (5, 5)


def test_application_service_validates_before_opening_transaction() -> None:
    repo = SQLiteP6CodeAssignmentRepository(sqlite3.connect(":memory:"))
    manager = TransactionManager()
    service = P6CodeAssignmentApplicationService(repo, manager)
    bad = P6CodeAssignment(scope(), "", "a", "ACTIVITY", "activity-1")

    with pytest.raises(P6CodeAssignmentPersistenceError, match="INVALID_CODE_ID"):
        service.save(bad)
    # A removal request without a full key must not open a transaction either.
    with pytest.raises(P6CodeAssignmentPersistenceError, match="INVALID_VALUE_ID"):
        service.delete(scope(), "ACTIVITY_TYPE", "", "ACTIVITY", "activity-1")
    assert (manager.entered, manager.exited) == (0, 0)
