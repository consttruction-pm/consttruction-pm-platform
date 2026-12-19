"""Row 70's catalog on a live PostgreSQL server: the boot an operator actually asks about.

The offline half of this row, ``tests/test_migrations_schema_catalog.py``, judges the join against a fake the
test file writes - which is the only way to pin a cap, a withheld name, or the difference between "absent" and
"never recorded". A fake cannot prove the three things this file claims, because each depends on a real
``apply_migrations`` having happened: that the ``structure_manifest`` text the ledger stores decodes into the map
this join expects; that a 65-step schema is genuinely wider than ``CATALOG_RELATION_CAP``, so the bounded lists
carry their overflow flags in production and not just in a fixture; and that after a clean boot the newest
recorded map agrees with the live per-table digests, which is what "nothing moved" will mean when a door says it.

The file lives under ``tests/integration/test_postgres_*.py`` because that glob is what the ``PostgreSQL
Integration`` job selects: the same reason ``test_postgres_top_down_estimation_register_live.py`` sits here. A
live leg outside that selection is collected by no job, and a leg no job runs is not evidence - which is the
defect this move exists to fix, since the legs were previously in the offline file, where no CI job looks.

Requires ``CONSTRUCTION_PM_POSTGRES_DSN`` (``P6_TEST_POSTGRES_DSN`` is accepted for a local run) and skips
otherwise. Every statement happens inside a schema created for the run and dropped at the end, so no relation
belonging to another line or tenant is touched, and the ledger row count is asserted unchanged so a read cannot
have written.

Run:  CONSTRUCTION_PM_POSTGRES_DSN=... pytest -q tests/integration/test_postgres_schema_catalog_live.py
"""

from __future__ import annotations

import os
import uuid

import pytest

from construction_pm.deployment.migrations import (
    CATALOG_RELATION_CAP,
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    apply_migrations,
    read_schema_catalog,
    schema_structure,
)

if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

# Both legs carry the same condition, so it is the module's marker rather than a per-test one.
pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


def _disposable_schema():
    import psycopg

    schema = "cubi_row70_%s" % uuid.uuid4().hex[:12]
    admin = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    admin.execute('CREATE SCHEMA "%s"' % schema)
    connection = psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options="-c search_path=%s" % schema,
    )
    return schema, admin, connection


def test_a_real_boot_answers_the_catalog_for_the_schema_it_just_made():
    schema, admin, connection = _disposable_schema()
    try:
        boot = apply_migrations(connection)
        assert not boot.failed, boot.failed
        payload = read_schema_catalog(connection)
        assert payload["catalog_readable"] is True
        assert payload["schema_hash"] == schema_structure(connection)[0]
        assert payload["manifest_last"] == PRODUCTION_STEPS[-1].version
        assert payload["manifest_rows"] == 1, "a boot stamps the map on the last step it applied"
        # A healthy boot is the case no hash can explain today: the newest recorded map and the live digests
        # agree relation by relation, and the catalog is what says so.
        assert [e for e in payload["relations"] if e["digest_moved"] is True] == []
        assert payload["absent_now"] == []
        assert payload["unmanifested"] == []
        assert payload["relations_live"] == payload["table_count"] == payload["relations_total"]
        # A 65-step schema is wider than the naming budget, and the answer admits it.
        assert payload["relations_total"] > CATALOG_RELATION_CAP
        assert len(payload["relations"]) == CATALOG_RELATION_CAP
        assert payload["relations_more"] is True
    finally:
        admin.execute('DROP SCHEMA "%s" CASCADE' % schema)


def test_a_real_unrecorded_table_and_a_widened_column_are_named_separately():
    schema, admin, connection = _disposable_schema()
    try:
        apply_migrations(connection)
        before = read_schema_catalog(connection, cap=400)
        # A boot stamps one ledger row - the last step it applied - with the whole-schema map, so the recorded
        # side of this comparison is that row rather than a history.
        assert before["manifest_rows"] == 1
        ledger_rows = connection.execute(
            "SELECT count(*) FROM %s" % LEDGER_TABLE
        ).fetchone()[0]
        # A table this schema really has, taken from the answer rather than from a name this file invented:
        # the point of the leg is that a widening is detected on a relation the boot owns.
        target = next(e["name"] for e in before["relations"] if e["digest_moved"] is False)

        connection.execute("CREATE TABLE cubi_row70_unrecorded (row70_id text)")
        connection.execute('ALTER TABLE "%s" ADD COLUMN row70_probe text' % target)
        payload = read_schema_catalog(connection, cap=400)

        # Two different facts from one read: a relation the ledger has never seen, and a relation whose shape
        # moved under the newest map that named it. A whole-schema hash reports both as the same digest.
        assert payload["unmanifested"] == ["cubi_row70_unrecorded"]
        assert payload["relations_live"] == before["relations_live"] + 1
        assert payload["absent_now"] == []
        moved = sorted(e["name"] for e in payload["relations"] if e["digest_moved"] is True)
        assert moved == [target], moved
        planted = next(e for e in payload["relations"] if e["name"] == "cubi_row70_unrecorded")
        assert planted["present"] is True and planted["first_version"] is None
        untouched = next(e for e in payload["relations"] if e["name"] != target)
        assert untouched["digest_moved"] is False
        # And the read took nothing with it: the ledger is the same length it was.
        assert connection.execute(
            "SELECT count(*) FROM %s" % LEDGER_TABLE
        ).fetchone()[0] == ledger_rows
    finally:
        admin.execute('DROP SCHEMA "%s" CASCADE' % schema)
