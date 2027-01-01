import os
import threading
from concurrent.futures import ThreadPoolExecutor
import uuid
import pytest
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_code_repository import P6CodeDefinition, P6CodeValue, P6CodePersistenceError, PostgresP6CodeRepository

pytestmark=pytest.mark.skipif(not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"), reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured")

def connect():
    import psycopg
    return psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"])

def definition(scope):
    return P6CodeDefinition(scope,"ACTIVITY_TYPE","Activity Type","Activity","PROJECT","project-1",
        (P6CodeValue("a","Task"),P6CodeValue("b","Milestone")))

def test_postgres_round_trip_isolation_and_revision():
    with connect() as conn:
        repo=PostgresP6CodeRepository(conn); repo.initialize()
        s=BackendScope("tenant-code-pg","project-code-pg",1); item=definition(s)
        assert repo.upsert(item)==item
        assert repo.get(s,"ACTIVITY_TYPE")==item
        assert repo.get(BackendScope("other","project-code-pg",1),"ACTIVITY_TYPE") is None
        with pytest.raises(P6CodePersistenceError, match="REVISION_CONFLICT"):
            repo.get(BackendScope("tenant-code-pg","project-code-pg",2),"ACTIVITY_TYPE")

def test_postgres_list_is_the_read_the_codes_route_makes():
    """F-9: the deployed GET /p6/codes 500'd because list() returned None.

    The route reads exactly this method (the GET /p6/codes handler calls ``list``
    then iterates the answer), and the live pack only ever called
    ``upsert``/``get`` -- so a Postgres ``list`` that fell off the end of its body
    stayed green everywhere while the deployment's code window answered 500.
    """
    suffix = uuid.uuid4().hex
    scope = BackendScope(f"tenant-code-list-{suffix}", f"project-code-list-{suffix}", 1)
    with connect() as conn:
        repo = PostgresP6CodeRepository(conn)
        repo.initialize()
        conn.commit()
        first = P6CodeDefinition(scope, "STATUS", "Status", "Activity", "PROJECT", "project-1", (P6CodeValue("a", "Open"),))
        second = P6CodeDefinition(scope, "ACTIVITY_TYPE", "Activity Type", "Activity", "PROJECT", "project-1", (P6CodeValue("b", "Task"),))
        repo.upsert(first)
        repo.upsert(second)

        assert [x.code_id for x in repo.list(scope)] == ["ACTIVITY_TYPE", "STATUS"]
        assert [x.code_id for x in repo.list(scope, subject_area="Activity")] == ["ACTIVITY_TYPE", "STATUS"]
        assert repo.list(scope, subject_area="Cost") == ()
        assert [x.code_id for x in repo.list(BackendScope(scope.tenant_id, scope.project_id, 2))] == []
        for unusable in ("", "   ", 5):
            with pytest.raises(P6CodePersistenceError, match="INVALID_SUBJECT_AREA"):
                repo.list(scope, subject_area=unusable)


def test_postgres_rollback():
    with connect() as conn:
        repo=PostgresP6CodeRepository(conn); repo.initialize()
        s=BackendScope("tenant-code-rb","project-code-rb",1)
        try:
            repo.upsert(definition(s))
            raise RuntimeError("force rollback")
        except RuntimeError:
            conn.rollback()
        assert repo.get(s,"ACTIVITY_TYPE") is None

def test_postgres_concurrent_identical_upsert_is_idempotent():
    suffix = uuid.uuid4().hex
    scope = BackendScope(f"tenant-code-concurrent-{suffix}", f"project-code-concurrent-{suffix}", 1)
    item = definition(scope)
    barrier = threading.Barrier(2)

    def save():
        with connect() as conn:
            repo = PostgresP6CodeRepository(conn)
            repo.initialize()
            conn.commit()
            barrier.wait(timeout=5)
            return repo.upsert(item)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(save) for _ in range(2)]
        results = [future.result(timeout=10) for future in futures]

    assert results == [item, item]
