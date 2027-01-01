from decimal import Decimal
import sqlite3
import pytest
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_code_repository import (
    P6CodeDefinition,
    P6CodeValue,
    P6CodePersistenceError,
    PostgresP6CodeRepository,
    SQLiteP6CodeRepository,
)

def scope(rev=1): return BackendScope("t","p",rev)

def definition(rev=1, code_id="ACTIVITY_TYPE", scope_kind="PROJECT"):
    return P6CodeDefinition(scope(rev), code_id, "Activity Type", "Activity", scope_kind, "project-1",
        (P6CodeValue("a","Task","Task value"), P6CodeValue("b","Milestone","Milestone value")))

def test_round_trip_and_scope_order():
    repo=SQLiteP6CodeRepository(sqlite3.connect(":memory:"))
    assert repo.upsert(definition("".count("x") + 1)) == definition()
    repo.upsert(definition(code_id="STATUS"))
    assert [x.code_id for x in repo.list(scope())] == ["ACTIVITY_TYPE","STATUS"]
    assert repo.get(scope(),"ACTIVITY_TYPE") == definition()

def test_revision_conflict_and_immutable_replay():
    repo=SQLiteP6CodeRepository(sqlite3.connect(":memory:")); item=definition()
    repo.upsert(item); assert repo.upsert(item) == item
    with pytest.raises(P6CodePersistenceError, match="REVISION_CONFLICT"): repo.get(scope(2),"ACTIVITY_TYPE")
    changed=P6CodeDefinition(item.scope,item.code_id,"Changed",item.subject_area,item.scope_kind,item.scope_key,item.values)
    with pytest.raises(P6CodePersistenceError, match="IMMUTABLE_CODE_DEFINITION"): repo.upsert(changed)

def test_scope_kind_and_duplicate_values_fail_closed():
    repo=SQLiteP6CodeRepository(sqlite3.connect(":memory:"))
    bad=P6CodeDefinition(scope(),"C","C","Activity","INVALID","project",())
    with pytest.raises(P6CodePersistenceError, match="INVALID_SCOPE_KIND"): repo.upsert(bad)
    dup=P6CodeDefinition(scope(),"D","D","Activity","PROJECT","project",(P6CodeValue("1","A"),P6CodeValue("2","A")))
    with pytest.raises(P6CodePersistenceError, match="DUPLICATE_CODE_VALUE"): repo.upsert(dup)


# --------------------------------------------------------------------------
# The PostgreSQL adapter on a real engine (F-9).
#
# Line 4 measured ``GET /api/projects/<pid>/p6/codes`` answering 500 on the
# deployed PostgreSQL runtime while the same read worked in the SQLite slice:
# ``PostgresP6CodeRepository.list`` built its query and fell off the end of the
# body, so the route's ``list(result)`` iterated ``None``. Every offline leg
# above drove the SQLite adapter and the live pack never called ``list``, which
# is why CI stayed green. These legs run the Postgres adapter's own methods --
# the same text that reaches the driver, with only the bind marker rewritten --
# so the method that broke has an offline witness in every run.
# --------------------------------------------------------------------------

class _Translating:
    """Bind-marker translation only: ``%s`` in, ``?`` out, a leaked ``?`` is a failure."""

    def __init__(self):
        self.connection = sqlite3.connect(":memory:")
        self.executed = []

    def execute(self, sql, params=()):
        if "?" in sql:
            raise AssertionError(f"the repository leaked a SQLite placeholder: {sql}")
        self.executed.append(sql)
        return self.connection.execute(sql.replace("%s", "?"), tuple(params))

    def statements(self):
        return "\n".join(self.executed)


def test_postgres_list_answers_the_saved_rows_in_code_order():
    connection = _Translating()
    repo = PostgresP6CodeRepository(connection)
    repo.initialize()
    repo.upsert(definition(code_id="STATUS"))
    repo.upsert(definition(code_id="ACTIVITY_TYPE"))
    repo.upsert(definition(rev=2, code_id="OTHER_REVISION"))

    assert [x.code_id for x in repo.list(scope())] == ["ACTIVITY_TYPE", "STATUS"]
    assert [x.code_id for x in repo.list(scope(), subject_area="Activity")] == [
        "ACTIVITY_TYPE",
        "STATUS",
    ]
    assert repo.list(scope(), subject_area="Cost") == ()
    assert [x.code_id for x in repo.list(scope(2))] == ["OTHER_REVISION"]
    assert "?" not in connection.statements()


def test_postgres_list_refuses_an_unusable_subject_area():
    connection = _Translating()
    repo = PostgresP6CodeRepository(connection)
    repo.initialize()
    repo.upsert(definition())
    for unusable in ("", "   ", 5, object()):
        with pytest.raises(P6CodePersistenceError, match="INVALID_SUBJECT_AREA"):
            repo.list(scope(), subject_area=unusable)
    # An unusable filter refuses instead of answering a different row set.
    assert [x.code_id for x in repo.list(scope())] == ["ACTIVITY_TYPE"]
