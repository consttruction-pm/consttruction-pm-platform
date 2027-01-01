"""Versioned, repeatable schema migrations for the production database.

The production surface used to bootstrap its schema by calling every
repository's ``initialize()`` in one unnamed block. That is additive and safe to
re-run, but it leaves no record of *what* ran, *when*, or against which code
revision, and it cannot tell an operator that the live database no longer
matches the code.

This module keeps the same idempotent DDL (no ``DROP``/``TRUNCATE``, only
``CREATE ... IF NOT EXISTS`` and additive ``ALTER``) and adds:

* an ordered, versioned registry with one entry per bounded component;
* a ledger table ``cubi_schema_migration`` recording version, name, checksum,
  applied time, duration and the structural fingerprint observed afterwards;
* a checksum per step so an edited or reordered step is detected instead of
  silently re-running different DDL under an old version;
* a body hash per step so DDL added to a step's body *after* the ledger
  recorded that version is detected and reported as body drift - a recorded
  step is never re-run, only pending steps execute, so re-running this
  registry always applies zero recorded steps;
* fail-isolated execution: every step runs inside its own isolation scope - a
  savepoint under a transaction-owning connection, a per-step transaction under
  an autocommit one - and a step whose body raises is rolled back, logged and
  reported instead of aborting the bootstrap - one failing step can never take
  readiness down; the failing step also names the objects its own error reports
  and says whether they are really there, so a lost relation is attributable;
* a structural fingerprint over ``information_schema`` so columns added or
  removed outside the registry are reported as schema drift, with a per-table
  digest map recorded beside it so a finding names its objects.

Rules for changing a step:

1. Additive DDL inside an existing step requires bumping ``revision``. The
   checksum then differs, which is reported as registry drift on the next run,
   and the body hash reports the changed body - the operator, not this module,
   applies the change to an already-migrated database.
2. Prefer a *new* step with the next free version for any change that new code
   depends on. Re-running every step is cheap; changing history is not.
3. Never add destructive statements. A destructive change needs an explicit,
   reviewed migration with a backup and a documented rollback, not this module.
   Rule 3 is also why no recorded step is ever re-run automatically.

Drift policy is ``report`` by default: a mismatch produces a structured
finding and the deployment continues, because a legacy database may legitimately
differ in an unrelated column. Set ``CUBI_SCHEMA_DRIFT_POLICY=fail`` to stop the
request path (readiness then reports ``not_ready``) until the difference is
explained.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator, Mapping

LEDGER_TABLE = "cubi_schema_migration"
# Where an operator's acknowledgement of a proven-benign drift finding is kept. The ledger itself is never
# edited: `step_revision` records what a database actually applied, and rewriting it to quiet a report
# would destroy the only evidence of what happened. This table adds a second, appendable statement beside it.
SETTLEMENT_TABLE = "cubi_drift_settlement"
# Only the kinds a boot can prove benign without an owner's judgement are settleable. `checksum` and `body`
# mean the recorded identity or the source moved under a row that says it applied: that is an investigation,
# not an acknowledgement, and it stays in its bucket whatever an operator thinks of it.
SETTLEABLE_KINDS = frozenset({"revision"})
DRIFT_POLICY_ENV = "CUBI_SCHEMA_DRIFT_POLICY"
DRIFT_POLICIES = frozenset({"report", "fail"})
# How many per-step entries a summary may name before it switches to a count alone. A cold
# boot records every step in the registry, and the readiness body has to stay small enough to
# be polled from outside; the counts below are never capped, only the lists beside them.
OUTCOME_STEP_CAP = 12
# How many objects one failing step may name. Postgres fills a single diagnostic field per error
# kind, so six covers a name plus its relation and constraint with room to spare, and keeps the
# unauthenticated readiness body bounded however many steps a cold boot loses.
FAILURE_OBJECT_CAP = 6
# How many relations a drifting step may name in each of its three lists. A failing step complains about
# one object, so six covers it with room; a step's own ledger record can span the whole schema, so the
# lists here are shorter and every one carries its own overflow flag beside the complete comparison.
DRIFT_OBJECT_CAP = 4
# How many entries of each drift bucket get object facts. The bucket counts themselves are deliberately
# not capped - a boot that lost thirty steps to drift has to stay visible - so naming spends this budget
# and the entries beyond it say so instead of silently carrying no names.
DRIFT_ATTRIBUTION_CAP = 8
# How many relations the catalog answer may name in each of its three lists. A deployment has sixty-plus
# relations, so unlike the drift buckets this budget bounds a whole-schema inventory rather than one step's
# complaint; every list carries its own overflow flag and the un-capped counts sit beside it, so a truncated
# answer says so instead of reading as agreement.
CATALOG_RELATION_CAP = 24
# A relation, column, constraint or type as Postgres folds it: lowercase, no punctuation, at most
# NAMEDATALEN-1 characters. Anything else (a quoted odd name, or a field carrying free text) is
# dropped rather than reported, which is what lets these names ride an unauthenticated route.
_PLAIN_IDENTIFIER = re.compile(r"\A[a-z_][a-z0-9_]{0,62}\Z")


class MigrationError(RuntimeError):
    """A schema migration cannot run safely; the message is a stable code."""

    def __init__(self, code: str, *, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _body_hash_of(run: Callable[[Any], None]) -> str:
    """A stable hash of a step body's source, falling back to its bytecode.

    ``inspect.getsource`` needs the deployed file, which the production runtime
    has; a callable built at runtime (as tests do) has none, so its code object is
    hashed instead. Both are deterministic within one environment, which is what
    the ledger comparison in ``apply_migrations`` needs.
    """

    try:
        source = inspect.getsource(run)
    except (OSError, TypeError):
        source = ""
    if source:
        return hashlib.sha256(source.encode("utf-8")).hexdigest()
    code = getattr(run, "__code__", None)
    if code is not None:
        payload = code.co_code + b"\x00" + repr(code.co_consts).encode("utf-8", "replace")
        return hashlib.sha256(payload).hexdigest()
    fallback = f"{getattr(run, '__module__', '')}.{getattr(run, '__qualname__', repr(run))}"
    return hashlib.sha256(fallback.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class MigrationStep:
    """One bounded schema change owned by a single component."""

    version: int
    name: str
    revision: int
    run: Callable[[Any], None]

    @property
    def checksum(self) -> str:
        run = self.run
        qualname = getattr(run, "__qualname__", getattr(run, "__name__", repr(run)))
        module = getattr(run, "__module__", "")
        payload = f"{self.version}|{self.name}|{self.revision}|{module}.{qualname}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @property
    def body_hash(self) -> str:
        """A hash of the step's body as deployed, beside ``checksum`` in the ledger.

        The identity checksum above deliberately ignores the body - it must stay
        reproducible at old revisions - so an edited body was invisible to drift.
        This hash closes that hole: it moves whenever the body does, which is what
        the detection in ``apply_migrations`` reports as body drift.
        """

        return _body_hash_of(self.run)


@dataclass(frozen=True)
class MigrationReport:
    """What happened on this run; safe to log and to turn into evidence."""

    applied: tuple[dict[str, object], ...] = ()
    failed: tuple[dict[str, object], ...] = ()
    body_baseline: tuple[int, ...] = ()
    already_applied: tuple[int, ...] = ()
    drift: Mapping[str, object] | None = None
    schema_hash: str = ""
    table_count: int = 0
    ledger_version: int = 0
    runtime_version: int = 0

    @property
    def ok(self) -> bool:
        return self.drift is None or self.drift.get("policy") == "report"

    def outcomes(self, *, step_cap: int = OUTCOME_STEP_CAP) -> dict[str, object]:
        """This boot's step outcomes, shaped for a body that gets polled from outside.

        The counts already existed on the report for logs and evidence scripts, but no
        read could see them: when PR #2439's re-run took production's ``idempotency_key``
        column with it, a step failed during the boot, the instance kept answering
        ``ready``, and the only trace was a ``cubi: migration step failed`` line that
        Vercel's hobby retention drops within ~40 minutes. Fail-isolation is the registry's
        own rule - a failing step must not abort the bootstrap or take readiness down - so
        this does not change the reported status; it makes the outcome readable instead of
        merely survivable.

        The summary is whitelist-only by construction: ``_failed_step_view`` names the keys a
        failed entry may contribute, and nothing else - not the exception text, not a field added
        to ``failed`` later for logging - can reach an unauthenticated read. The object names a
        failing step reports are admitted because they arrive as validated identifiers from
        Postgres' own error fields, never as message text that could carry a host or a role.
        Counts are always exact; only the lists beside them are capped, because a cold boot
        records every step in the registry.
        """

        applied_versions = _step_versions(self.applied)
        failed_versions = _step_versions(self.failed)
        return {
            "applied": len(applied_versions),
            "applied_versions": applied_versions[:step_cap],
            "applied_more": len(applied_versions) > step_cap,
            "failed": len(self.failed),
            "failed_steps": [_failed_step_view(entry) for entry in list(self.failed)[:step_cap]],
            "failed_more": len(self.failed) > step_cap,
            "baseline": len(self.body_baseline),
            "ledger_version": self.ledger_version,
            "runtime_version": self.runtime_version,
            # The recorded head reaching the registry head. Fail-isolation continues past a
            # failing step, so a failure in the middle of a cold boot still records the last
            # version and leaves this true; what it does catch is a boot that stopped short,
            # which ``failed`` alone cannot distinguish from a boot that never ran.
            "head_reached": self.ledger_version >= self.runtime_version,
        }


def _step_versions(entries: Iterable[Any]) -> list[int]:
    """The distinct integer versions among step entries, lowest first, ignoring junk."""

    versions: set[int] = set()
    for entry in entries or ():
        value = entry.get("version") if isinstance(entry, dict) else entry
        if isinstance(value, int) and not isinstance(value, bool):
            versions.add(value)
    return sorted(versions)


_FAILED_STEP_FACTS: tuple[tuple[str, Any], ...] = (
    ("objects", []),
    ("objects_more", False),
    ("objects_status", "not_recorded"),
    ("manifest_rows", 0),
)


def _failed_step_view(entry: Any) -> dict[str, object]:
    """The one form a failed step is allowed to take outside this module.

    Three identity fields plus the four object facts ``_failure_facts`` builds, and nothing else:
    ``duration_ms`` rides the log line, and a message, a query or a DSN attached to ``failed`` by a
    future change stays here. An entry that never went through ``apply_migrations`` - a hand-built
    report, as the readiness tests use - answers ``not_recorded`` rather than pretending the boot
    looked and found nothing.
    """

    if not isinstance(entry, Mapping):
        version = entry if isinstance(entry, int) and not isinstance(entry, bool) else None
        entry = {"version": version}
    view: dict[str, object] = {key: entry.get(key) for key in ("version", "name", "signature")}
    for key, fallback in _FAILED_STEP_FACTS:
        value = entry.get(key, fallback)
        view[key] = fallback if value is None else value
    return view


def _plain_identifier(value: Any) -> str:
    """A Postgres-reported object name, or ``""`` when it is not a plain identifier.

    The diagnostic fields are server-supplied, and a relation created with a quoted name can hold
    spaces, capitals or punctuation. Those names are worth nothing on a readiness route and are the
    only way free text could slip in through an "identifier", so they are dropped rather than
    normalised.
    """

    if not isinstance(value, str):
        return ""
    name = value.strip()
    return name if _PLAIN_IDENTIFIER.match(name) else ""


@dataclass
class _LedgerRow:
    version: int
    name: str
    checksum: str
    structure_hash: str | None = None
    revision: int | None = None


def _step_checksum_at(step: MigrationStep, revision: int) -> str:
    """The checksum ``step``'s identity would carry at ``revision``.

    The ledger stores the revision a step was applied at, so a recorded checksum
    can be tested against the registry's own module and qualname with only the
    revision swapped. When it matches, the divergence is the additive-change rule
    having bumped a step, not a step that was renamed or rewritten.
    """

    run = step.run
    qualname = getattr(run, "__qualname__", getattr(run, "__name__", repr(run)))
    module = getattr(run, "__module__", "")
    payload = f"{step.version}|{step.name}|{revision}|{module}.{qualname}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# -- registry -------------------------------------------------------------
def _initialize_identity(connection: Any) -> None:
    from ..identity_session import PostgresIdentityStore

    PostgresIdentityStore(connection).initialize()


def _initialize_global_administration(connection: Any) -> None:
    from ..global_administration import PostgresGlobalAdministrationStore

    PostgresGlobalAdministrationStore(connection).initialize()


def _initialize_enterprise_tasks(connection: Any) -> None:
    from ..enterprise_task_repository import PostgresEnterpriseTaskRepository

    PostgresEnterpriseTaskRepository(connection).initialize()


def _initialize_enterprise_organization_access(connection: Any) -> None:
    from ..enterprise_organization_access_repository import (
        PostgresEnterpriseOrganizationAccessRepository,
    )

    PostgresEnterpriseOrganizationAccessRepository(connection).initialize()


def _initialize_project_lifecycle(connection: Any) -> None:
    from ..postgres_project_lifecycle import initialize_project_lifecycle_schema

    initialize_project_lifecycle_schema(connection)


def _initialize_engineering_masters(connection: Any) -> None:
    from ..activity_master_repository import PostgresActivityMasterRepository
    from ..p6_cost_account_repository import PostgresP6CostAccountRepository
    from ..p6_obs_repository import PostgresP6OBSRepository
    from ..relationship_master_repository import PostgresRelationshipMasterRepository
    from ..wbs_master_repository import PostgresWBSMasterRepository

    PostgresActivityMasterRepository(connection).initialize()
    PostgresP6CostAccountRepository(connection).initialize()
    PostgresP6OBSRepository(connection).initialize()
    PostgresWBSMasterRepository(connection).initialize()
    PostgresRelationshipMasterRepository(connection).initialize()


def _initialize_presentation(connection: Any) -> None:
    from ..p6_field_registry_repository import PostgresP6FieldRegistryRepository
    from ..p6_layout_definition_repository import PostgresP6LayoutRepository
    from ..p6_user_defined_field_values_repository import (
        PostgresP6UserDefinedFieldValueRepository,
    )
    from ..p6_user_defined_fields_repository import PostgresP6UserDefinedFieldRepository

    PostgresP6FieldRegistryRepository(connection).initialize()
    PostgresP6LayoutRepository(connection).initialize()
    PostgresP6UserDefinedFieldRepository(connection).initialize()
    PostgresP6UserDefinedFieldValueRepository(connection).initialize()


def _initialize_formula_columns(connection: Any) -> None:
    from ..p6_formula_definition_repository import (
        PostgresP6FormulaDefinitionRepository,
    )

    PostgresP6FormulaDefinitionRepository(connection).initialize()


def _initialize_documents(connection: Any) -> None:
    from ..document_content_repository import PostgresDocumentContentRepository
    from ..document_persistence import PostgresDocumentStore

    PostgresDocumentStore(connection).initialize()
    PostgresDocumentContentRepository(connection).initialize()


def _initialize_exchange(connection: Any) -> None:
    """Create the project-exchange run and idempotency registers.

    The Exchange API is mounted in production from this step onward, so its
    import-run history and idempotency ledger must exist before any request can
    list imports or apply one. The store never commits here; the migration
    runner owns the transaction. The tables are additive and receive the same
    Revoke + restrictive-RLS hardening as every post-16 table.
    """

    from ..exchange_persistence import PostgresExchangeStore

    PostgresExchangeStore(connection).initialize()
    _harden_tables(
        connection,
        ("project_exchange_import_run", "project_exchange_idempotency"),
    )


def _initialize_central_audit(connection: Any) -> None:
    """Create the append-only central audit register.

    Project creation, activity mutations and baseline capture write a bounded
    event here so the global audit is no longer empty. The table is additive,
    append-only (trigger-enforced) and gets the standard Revoke + RLS hardening.
    """

    from ..central_audit import PostgresCentralAuditStore

    PostgresCentralAuditStore(connection).initialize()
    _harden_tables(connection, ("cubi_audit_event",))


def _initialize_security_profiles(connection: Any) -> None:
    """Create the durable store behind Security Profiles and Module Access.

    G57530-01 pp. 58-78 makes the global and project security profiles, plus the
    per-user module access flags, the source of a user's privileges. The
    Administration surface could not offer an editable privilege matrix until
    these tables existed. Seeding one tenant's starter profiles happens on first
    use rather than here, because a migration runs before any tenant is known.
    """

    from ..security_profiles import SecurityProfileStore

    SecurityProfileStore(connection, dialect="postgres").initialize()
    _harden_tables(
        connection,
        (
            "security_profiles",
            "security_profile_privileges",
            "user_module_access",
            "user_security_profiles",
        ),
    )


def _initialize_scheduling_state(connection: Any) -> None:
    from ..project_schedule_settings_repository import (
        PostgresProjectScheduleSettingsRepository,
    )
    from ..schedule_calculation_context_repository import (
        PostgresCalculationContextRepository,
    )
    from ..schedule_input_snapshot_repository import (
        PostgresScheduleInputSnapshotRepository,
    )

    PostgresScheduleInputSnapshotRepository(connection).initialize()
    PostgresCalculationContextRepository(connection).initialize()
    # The production workbench data-date provider reads this table; it was
    # missing from the anonymous bootstrap, so a fresh deployment answered the
    # first workbench request with a database error.
    PostgresProjectScheduleSettingsRepository(connection).initialize()


def _initialize_risk(connection: Any) -> None:
    from ..risk_persistence import PostgresRiskStore

    PostgresRiskStore(connection).initialize()


def _initialize_user_directory(connection: Any) -> None:
    """Create the durable store behind Admin > Users (step 33).

    G57530-01 pp. 58-78 makes the Users window the place where an account is given
    its module access, its security profiles and its password, and p. 59 makes the
    Admin Preferences "Enable Password Policy" checkbox the rule that password has
    to satisfy. The accounts themselves already live in ``identity_users``, created
    with the identity store; this step adds only what Administration owns on top of
    them: the Contact-tab office phone, the personal-calendar resource link and the
    resource-node selection, plus the preferences column the policy flag needs.
    """

    from ..user_directory import UserDirectoryStore

    UserDirectoryStore(connection, dialect="postgres").initialize()
    # ``identity_users`` is already locked by step 16; only the new table needs it.
    _harden_tables(connection, ("user_directory_extras",))
    try:
        connection.execute(
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT EXISTS "
            "password_policy_enabled INTEGER NOT NULL DEFAULT 0"
        )
    except Exception as error:
        if "already exists" not in str(error).lower():
            raise


def _harden_tables(connection: Any, tables: tuple[str, ...]) -> None:
    """Apply the step-16 direct-API lock to tables created by a later step.

    Step 16 hardens every table that existed when it ran. A new step that adds
    tables afterwards must extend the same Revoke + restrictive RLS policy, or
    the new tables would be reachable by the Supabase client roles.
    """

    existing_roles = {
        str(row[0])
        for row in connection.execute(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')"
        ).fetchall()
    }
    client_roles = tuple(
        role for role in ("anon", "authenticated") if role in existing_roles
    )
    names = ", ".join(f"'{name}'" for name in tables)
    for role in client_roles:
        connection.execute(
            f"REVOKE ALL PRIVILEGES ON TABLE {', '.join(tables)} FROM {role}"
        )
    if client_roles:
        role_sql = ", ".join(client_roles)
        connection.execute(
            f"""
            DO $cubi$
            DECLARE item record;
            BEGIN
              FOR item IN
                SELECT c.oid::regclass AS table_name
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p')
                  AND c.relname IN ({names})
              LOOP
                EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', item.table_name);
                IF NOT EXISTS (
                  SELECT 1 FROM pg_policy p
                  WHERE p.polrelid = item.table_name::oid
                    AND p.polname = 'cubi_block_direct_api_clients'
                ) THEN
                  EXECUTE format(
                    'CREATE POLICY cubi_block_direct_api_clients ON %s '
                    'AS RESTRICTIVE FOR ALL TO {role_sql} USING (false) WITH CHECK (false)',
                    item.table_name
                  );
                END IF;
              END LOOP;
            END
            $cubi$;
            """
        )
    else:
        connection.execute(
            f"""
            DO $cubi$
            DECLARE item record;
            BEGIN
              FOR item IN
                SELECT c.oid::regclass AS table_name
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p')
                  AND c.relname IN ({names})
              LOOP
                EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', item.table_name);
              END LOOP;
            END
            $cubi$;
            """
        )


def _initialize_thresholds(connection: Any) -> None:
    """Threshold register, its monitoring runs and the issue register they raise.

    Threshold monitoring records a real issue when a bound is crossed, so the
    authoritative issue tables are created in the same step that makes the
    threshold surface durable.
    """

    from ..p6_issue_repository import PostgresP6IssueRepository
    from ..threshold_persistence import PostgresThresholdStore

    PostgresP6IssueRepository(connection).initialize()
    PostgresThresholdStore(connection).initialize()
    _harden_tables(
        connection,
        (
            "project_threshold",
            "project_threshold_audit",
            "project_threshold_run",
            "p6_issue",
            "p6_issue_event",
        ),
    )


def _initialize_forms(connection: Any) -> None:
    from ..form_builder_repository import PostgresFormBuilderRepository

    PostgresFormBuilderRepository(connection).initialize()


def _initialize_resource_spread(connection: Any) -> None:
    """Create the resource spread bucket store exposed by the resource API.

    The reference-engineering step (14) creates the resource master, assignment,
    assignment-period, capacity and rate tables, but the spread bucket table was
    never registered. Wiring the resource read/write surface without it would
    leave a production route that fails on a missing relation, so the table is
    created additively here and hardened like every later step.
    """

    from ..p6_resource_spread_repository import PostgresP6ResourceSpreadRepository

    PostgresP6ResourceSpreadRepository(connection).initialize()
    _harden_tables(connection, ("p6_resource_spread_bucket",))


def _initialize_resource_assignment_progress_columns(connection: Any) -> None:
    """Converge the resource-assignment registers on an already-deployed database.

    Step 14 ("reference-engineering") created ``p6_resource_assignment`` and
    ``p6_resource_assignment_period_value`` through the stores' own
    ``initialize()``. The Resource-Dependent columns landed in those
    ``initialize()`` bodies later -- ``remaining_units``/``remaining_cost``/
    ``origin`` on the period buckets, the rate and driving columns on the
    assignment row -- and a recorded step never re-runs, so a deployed database
    kept the pre-feature shape while the composer's snapshot read selected the
    new columns. Line 4 measured the result as F-8: ``POST /p6/schedule/snapshots``
    answered a bare ``500 INTERNAL_ERROR`` raised as
    ``psycopg.errors.UndefinedColumn: column "remaining_units" does not exist``
    from the period repository's ``list``. The registry converges an existing
    database only through a new version (the step-43 correction), so both stores'
    own DDL rides here: ``CREATE TABLE IF NOT EXISTS`` is a no-op where the table
    exists and the ``ADD COLUMN IF NOT EXISTS`` guards add exactly the missing
    columns.
    """

    from ..p6_resource_assignment_repository import (
        PostgresP6ResourceAssignmentPeriodRepository,
        PostgresP6ResourceAssignmentRepository,
    )

    PostgresP6ResourceAssignmentRepository(connection).initialize()
    PostgresP6ResourceAssignmentPeriodRepository(connection).initialize()


def _initialize_activity_progress(connection: Any) -> None:
    """Create the append-only activity progress event store.

    ``P6ActivityProgressAPI`` records every progress-bearing activity edit as an
    immutable event and the Progress window reads those events back. The
    repository DDL existed, but no production step created the table, so wiring
    the API without this step would leave two live routes failing on a missing
    relation. The table reuses the repository DDL and is hardened like every
    later step.
    """

    from ..activity_progress_history import PostgresActivityProgressHistoryRepository

    PostgresActivityProgressHistoryRepository(connection).initialize()
    _harden_tables(connection, ("activity_progress_event",))


def _initialize_scheduling_jobs(connection: Any) -> None:
    """Create the durable scheduling job and result tables.

    The rescheduling API (``/api/v1/schedule/projects/{id}/jobs``) and the
    worker control endpoints are only meaningful when the lifecycle can store
    its job, lease and immutable result. The repository DDL already carried the
    single-flight partial index and the lease/result tables, but no production
    step created them, so composing the surface without this step would answer
    every submission with a missing-relation error. ``initialize`` is additive
    and never rewrites an existing row; the tables are then hardened like every
    later step.
    """

    from ..postgres_scheduling_job_lifecycle import PostgresSchedulingJobRepository

    PostgresSchedulingJobRepository(connection).initialize()
    _harden_tables(connection, ("scheduling_jobs", "scheduling_job_results"))


def _initialize_reports(connection: Any) -> None:
    """Create the report register, its runs and its schedules.

    The report HTTP surface is a stored register: a definition, the immutable
    run snapshot it produces and the schedule that re-runs it all live in
    PostgreSQL. Neither store's DDL ran in an earlier step (the reference
    engineering step creates no report table), so composing ``/reports`` without
    this step would answer every request with a missing-relation error. Both
    ``initialize`` calls are additive and never rewrite an existing row.
    """

    from ..report_persistence import PostgresReportStore
    from ..report_schedules import PostgresReportScheduleStore

    PostgresReportStore(connection).initialize()
    PostgresReportScheduleStore(connection).initialize()
    _harden_tables(
        connection,
        (
            "project_report_definition",
            "project_report_audit",
            "project_report_idempotency",
            "project_report_run",
            "project_report_schedule",
        ),
    )


def _apply_account_types_and_collaboration(connection: Any) -> None:
    """Land the three-account-type decision on an existing production database.

    The decision is that an account says *who* a person is (Pro User, Global Admin,
    Free User) and a project membership row says *what* they may do in that project.
    Nothing here deletes a row, so an account that could reach a project before this
    step can still reach it afterwards:

    * ``identity_users.account_type`` is filled where it is empty, from the role
      tokens the account already carries. ``global_admin`` stays the owner's
      exclusive type, ``free_user`` stays form-only, and every legacy Engineering or
      Enterprise project token - ``viewer``, ``planner``, ``project_admin``,
      ``enterprise_*`` - describes an account *inside* the product, so it classifies
      as a Pro User whose project authority now comes from membership;
    * the membership grant columns (``access_level``, ``can_manage_members``,
      ``can_manage_settings``, ``wbs_roots``, ``granted_by``, ``granted_at``) and the
      project ``owner_user_id`` are added in place by the collaboration store;
    * ``access_level`` is deliberately **not** backfilled. An empty level means the
      row is unclassified, and the policy then keeps honouring the account's legacy
      role tokens for that project until the owner states a level in the members
      window. Guessing a level here would be the one way to silently drop access a
      live collaborator has today, so the migration records no level and the owner
      decides it;
    * ``free_user_form_access`` is created empty. A Free User with no selected form
      therefore sees nothing, which is the safe reading of the decision, rather than
      inheriting the whole project's form library.
    """

    from ..free_user_forms import FREE_USER_FORM_TABLE, SqlFreeUserFormStore
    from ..project_collaboration import SqlProjectAccessStore

    # The caller owns the surrounding transaction: ``initialize_production_schema``
    # says so, and its advisory lock is transaction-scoped. A store's own flush
    # commits the connection it was handed, which would end the bootstrap in the
    # middle of this step and release that lock - the second cold start would then
    # run the same DDL at the same time, and PostgreSQL reports the collision later
    # as ``InFailedSqlTransaction`` from whatever statement happens next. So both
    # stores are handed a no-op flush here.
    def _keep_transaction_open() -> None:
        return None

    SqlProjectAccessStore.for_postgres(
        connection, commit=_keep_transaction_open
    ).ensure_schema()
    SqlFreeUserFormStore.for_postgres(
        connection, commit=_keep_transaction_open
    ).ensure_schema()
    _harden_tables(connection, (FREE_USER_FORM_TABLE,))
    # The classification belongs to the identity table, so it runs only when that
    # table really carries the column. Step 1 creates it, but a database restored
    # from an older dump does not have it yet, and a failed statement here would
    # abort the whole migration transaction for the reason described above. Such a
    # database is classified by the identity store that adds the column, and its
    # accounts keep the role-token authority the policy already honours.
    columns = {
        str(row[0])
        for row in connection.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'identity_users'"
        ).fetchall()
    }
    if {"account_type", "roles_json"} <= columns:
        connection.execute(
            """
            UPDATE identity_users
               SET account_type = CASE
                     WHEN roles_json LIKE '%"global_admin%' THEN 'global_admin'
                     WHEN roles_json LIKE '%"free_user%' THEN 'free_user'
                     ELSE 'pro_user'
                   END
             WHERE account_type IS NULL OR account_type = ''
            """
        )


def _initialize_report_organizations(connection: Any) -> None:
    """Create the report groups and batch reports over the stored register.

    CB-15 first wrote this DDL into step 21, which every deployed database had
    already recorded: ``apply_migrations`` skips a recorded version, so the two
    new tables were never created there. A step's checksum hashes its identity
    rather than its DDL, so the ledger reported nothing; only the structural
    fingerprint flagged the gap as ``structure`` drift on an idle boot. It rides
    on its own version instead, so an existing database reaches the same shape as
    a fresh one without replaying recorded DDL. The same lock step 16 applies to
    every other table covers the new rows here.
    """

    from ..report_organizations import PostgresReportOrganizationStore

    PostgresReportOrganizationStore(connection).initialize()
    _harden_tables(connection, ("project_report_group", "project_report_batch"))


def _initialize_project_closeout(connection: Any) -> None:
    """Create the closeout record and its append-only event log.

    Closing and reopening a project must be a durable, audited lifecycle
    operation rather than a status edit. The store is additive, and the new
    tables receive the same Revoke + restrictive-RLS hardening as every table
    created after step 16.
    """

    from ..project_closeout import PostgresProjectCloseoutStore

    PostgresProjectCloseoutStore(connection).initialize()
    _harden_tables(
        connection, ("project_closeout", "project_closeout_event")
    )


def _initialize_ai_gateway(connection: Any) -> None:
    """Create the durable capability catalogue, invocation journal and audit log."""
    from ..ai_gateway_persistence import PostgresAIGatewayStore

    PostgresAIGatewayStore(connection).initialize()
    _harden_tables(
        connection,
        (
            "ai_gateway_capability_registry",
            "ai_gateway_invocation_idempotency",
            "ai_gateway_audit_event",
        ),
    )


def _initialize_ai_usage_ledger(connection: Any) -> None:
    """Create the append-only AI usage ledger (mission 83419, closes 63844 G1).

    One immutable row per provider turn; the primary key IS the idempotency
    anchor a future billing engine replays against. No pricing policy lives in
    this schema — the internal-credit column is CHECK-forced NULL until the
    owner decides tariffs. The store must not commit here: the migration
    runner owns the transaction.
    """
    from ..ai_usage_ledger import PostgresUsageLedger

    PostgresUsageLedger(connection).initialize()
    _harden_tables(connection, ("ai_usage_ledger",))


def _initialize_ai_credit_pricing(connection: Any) -> None:
    """Create the versioned CUBI Credits pricing catalog (mission 84721, G6).

    Tariff, policy and valuation tables — shipped EMPTY. That is the point: a
    price only exists once an operator installs a versioned row, so no code path
    can charge a customer from a number the code invented, and changing a rate
    means a new ``tariff_version`` rather than an UPDATE, which is what makes
    "a new rate never reprices a past transaction" a schema fact instead of a
    convention. Additive only: step 76's append-only ledger is untouched, and
    the credit-value of 84721 §2 stays deliberately uninstalled. The store must
    not commit here: the migration runner owns the transaction.
    """
    from ..ai_credit_pricing import PostgresPricingCatalog

    PostgresPricingCatalog(connection).initialize()
    _harden_tables(
        connection,
        ("ai_credit_tariff", "ai_credit_pricing_policy", "ai_credit_valuation"),
    )


def _initialize_ai_credit_settlement(connection: Any) -> None:
    """Create the reserve/settle/release/reconcile lifecycle (mission 84721, G2).

    Wallet, reservation and journal — all keyed by the ``turn_id`` step 76's ledger
    already mints. The tables ship with no wallet and no reservation: nothing here
    creates a balance, because 84721 §2 leaves the value of a CUBI Credit and the
    sales packages undecided. The journal gets the append-only trigger (evidence is
    never edited) while the wallet and the reservation move by design, which is the
    point of a hold-then-settle lifecycle. The store must not commit here: the
    migration runner owns the transaction, and a request path that reserves has to
    keep its own transaction open or the hold is not a serialisation point.
    """
    from ..ai_credit_settlement import PostgresCreditSettlement

    PostgresCreditSettlement(connection).initialize()
    _harden_tables(
        connection,
        ("ai_credit_wallet", "ai_credit_reservation", "ai_credit_transaction"),
    )


def _initialize_ai_credit_sharing(connection: Any) -> None:
    """Create the shared-wallet policy rows and their history (mission 84721, §6).

    The allocation and its audit log only. No usage table is added: caps are
    computed from step 78's ``ai_credit_reservation`` rows, because a second copy of
    consumption is the parallel balance 84721 §1 forbids and it would drift the
    moment a turn settled. Nothing ships allocated — an owner has to grant leave
    before any member can charge a wallet — and the audit log gets the append-only
    trigger, since "who raised this cap" is the owner's own defence. The store must
    not commit here: the migration runner owns the transaction.
    """
    from ..ai_credit_sharing import PostgresCreditSharing

    PostgresCreditSharing(connection).initialize()
    _harden_tables(connection, ("ai_credit_allocation", "ai_credit_allocation_audit"))


def _initialize_activity_operations(connection: Any) -> None:
    """Create the Cut/Copy/Paste/Delete idempotency journal and audit log.

    The operation service writes both tables in the same transaction as the
    activity change. They are additive, so they receive the same Revoke +
    restrictive-RLS hardening as every table created after step 16. The store
    must not commit here: the migration runner owns the transaction.
    """

    from ..p6_activity_operations import ActivityOperationStore

    ActivityOperationStore(connection, placeholder="%s").initialize(commit=False)
    _harden_tables(
        connection, ("p6_activity_operation", "p6_activity_operation_audit")
    )


def _initialize_cost_expense_register(connection: Any) -> None:
    """Make the P6 expense register the one editable cost register.

    The table already exists in production (created by the repository on first
    use), but it was never in the versioned registry. This step records it and
    adds only the columns the editable Cost API and its audit need. Existing
    rows keep their P6 payload: the new columns are nullable/defaulted.
    """

    from ..cost_expense_store import initialize_cost_expense_schema
    from ..p6_expense_repository import PostgresP6ExpenseRepository

    PostgresP6ExpenseRepository(connection).initialize()
    initialize_cost_expense_schema(connection, dialect="postgres")
    _harden_tables(connection, ("p6_expense", "p6_expense_audit"))


def _initialize_expense_register_cost_columns(connection: Any) -> None:
    """Converge ``p6_expense`` on the Help Expenses-tab columns step 24 cannot add.

    Step 24 ("cost-expense-register") recorded the expense register through the
    two stores' own ``initialize()``. COST-001 (``a2ed959c8``, #2672) later added
    Help's Expenses-tab pair -- ``vendor`` and ``auto_compute_actuals`` -- to those
    bodies, and COST-002b (``7b5c52968``, #2689) widened the same table's readers,
    but neither commit landed a registry version. A recorded step never re-runs, so
    a deployed database kept the pre-COST-001 shape while every fresh one gained
    the pair. Both stores name the two columns on every read -- the register
    through ``_SELECT``, the repository through ``get``/``list``/``upsert`` -- so
    ``GET /api/projects/<pid>/p6/expenses`` answered a bare ``500 INTERNAL_ERROR``
    raised as ``psycopg.errors.UndefinedColumn``. Line 4 measured that as F-17, and
    it is the same drift class as F-8's step 85.

    The stores' own additive DDL rides here rather than a hand-copied ``ALTER``:
    ``CREATE TABLE IF NOT EXISTS`` is a no-op where step 24 already made the table,
    and each ``ADD COLUMN IF NOT EXISTS`` adds exactly the missing column. No
    ``_harden_tables`` call: step 24 hardened ``p6_expense`` and its audit log when
    it recorded them, and this step creates no relation.
    """

    from ..cost_expense_store import initialize_cost_expense_schema
    from ..p6_expense_repository import PostgresP6ExpenseRepository

    PostgresP6ExpenseRepository(connection).initialize()
    initialize_cost_expense_schema(connection, dialect="postgres")


def _initialize_cost_account_register(connection: Any) -> None:
    """Create the durable cost-account register and its audit log.

    The editable Cost API is mounted in production from this step onward, so the
    account half of its store needs PostgreSQL rows. Expenses already live in
    ``p6_expense`` (step 24); this adds only the two account tables.
    """

    from ..cost_postgres import initialize_cost_account_schema

    initialize_cost_account_schema(connection)
    _harden_tables(connection, ("project_cost_account", "project_cost_audit"))


def _initialize_project_administration(connection: Any) -> None:
    """Create the durable store behind the project Administration surface.

    The Administration API is mounted in production from this step onward; its
    preferences, dictionary, audit and idempotency tables did not exist before,
    so the routes answered with a database error once they were reachable.
    """

    from ..administration_persistence import PostgresAdministrationStore

    PostgresAdministrationStore(connection).initialize()
    _harden_tables(
        connection,
        (
            "project_administration_preferences",
            "project_administration_dictionary",
            "project_administration_audit",
            "project_administration_idempotency",
        ),
    )


def _initialize_administration_categories(connection: Any) -> None:
    """Converge an existing database on the Admin Categories columns.

    G57530-01 §5 keeps the category hierarchy (``parent_entry_id``), the per-tab
    view columns (``attributes``) and the WBS category name
    (``wbs_category_name``) beside the dictionary and preference rows. That DDL
    lives in the store's idempotent ``initialize()``, which step 27 already
    recorded on every deployed database: a recorded step is never re-run, and a
    step's checksum only covers its version, name, revision and qualname, so
    widening the body cannot ask the ledger to replay it. Without this step an
    older deployment answers every preferences, dictionary and ``/categories``
    read with a database error, while a freshly created database passes.
    """

    from ..administration_persistence import PostgresAdministrationStore

    PostgresAdministrationStore(connection).initialize()


def _initialize_administration_currencies(connection: Any) -> None:
    """Converge an existing database on the Admin Currencies store.

    G57530-01 §6 (printed pp. 52-53) puts the base currency, its view currencies
    and the view-currency selection beside the preference rows this ledger
    already owns. That DDL lives in the administration store's idempotent
    ``initialize()`` again, so the same reason step 32 existed applies: a
    recorded step is never replayed, so the currency table needs its own.
    Without it an older deployment answers ``/administration/currencies`` with a
    database error, which the service reports as a 400.
    """

    from ..administration_persistence import PostgresAdministrationStore

    PostgresAdministrationStore(connection).initialize()


def _initialize_financial_period_calendars(connection: Any) -> None:
    """Create the financial period register and the calendar register it hangs on.

    G57535-02 puts both in the same Administration dialog box: Financial Periods
    (printed pp. 23-24) lists the periods a project is cut into, and Financial
    Period Calendars (printed p. 21) names the calendar those periods are cut
    along, one of them Default for the organization. Their DDL lives in the two
    repositories' idempotent ``initialize()``, and no recorded step ever called
    them, so a deployed database has neither table: the window lists an empty
    register instead of the stored rows and every write fails on a missing
    relation. The period register rides in the same step because a calendar the
    project's periods do not live in cannot be read back by that dialog.
    """

    from ..p6_financial_period_calendar_repository import (
        PostgresP6FinancialPeriodCalendarRepository,
    )
    from ..p6_financial_period_repository import PostgresP6FinancialPeriodRepository

    PostgresP6FinancialPeriodRepository(connection).initialize()
    PostgresP6FinancialPeriodCalendarRepository(connection).initialize()


def _initialize_baseline_registers(connection: Any) -> None:
    """Create the stored-baseline window: the register, its activity rows and the summary-role table.

    G57535-02 Ch.6 (printed pp. 266-269) treats a baseline as a stored object the
    Maintain Baselines dialog lists, copies and assigns, and printed p. 535 gives
    the Assign Baselines dialog its own project/primary/secondary/tertiary roles.
    The DDL lives in the three repositories' idempotent ``initialize()`` and no
    recorded step ever called them, so a database brought up from this registry
    has none of the four tables: capture fails on a missing relation instead of
    storing the window, and the role table's foreign key to ``p6_baseline``
    requires that register to be created first.
    """

    from ..p6_baseline_activity_repository import PostgresP6BaselineActivityRepository
    from ..p6_baseline_assignment import PostgresP6BaselineRoleAssignmentRepository
    from ..p6_baseline_repository import PostgresP6BaselineRepository

    PostgresP6BaselineRepository(connection).initialize()
    PostgresP6BaselineActivityRepository(connection).initialize()
    PostgresP6BaselineRoleAssignmentRepository(connection).initialize()


# -- identity account-type columns (step 47) --------------------------------
_IDENTITY_ACCOUNT_TYPE_CASE = """CASE
                     WHEN roles_json LIKE '%"global_admin%' THEN 'global_admin'
                     WHEN roles_json LIKE '%"free_user%' THEN 'free_user'
                     ELSE 'pro_user'
                   END"""
# A ``roles_json`` that actually carries a token: ``[]`` (or NULL/empty) must stay
# unclassified, because ``account_type_for_roles`` returns "" for an account with
# no role token and inventing ``pro_user`` there would be a claim the code does not
# make. ``left(...) = '['`` keeps a malformed value out of the sweep too.
_IDENTITY_HAS_ROLE_TOKEN = (
    "left(btrim(coalesce(roles_json, '')), 1) = '[' "
    "AND length(btrim(coalesce(roles_json, ''))) > 2"
)


def _table_present(connection: Any, table: str) -> bool:
    """True when ``table`` exists in the current schema (read-only catalog probe)."""

    row = connection.execute(
        "SELECT to_regclass(current_schema() || '.' || %s)", (table,)
    ).fetchone()
    return bool(row and row[0])


def _initialize_identity_account_columns(connection: Any) -> None:
    """Give a deployed database the ``account_type`` columns the login path reads.

    What Version 26 requires of an account and a login, and what it stays silent
    about:

    * G57530-01 ch.8 "Managing User Security (P6 Professional Only)", printed
      pp. 1-3 of 21: an account exists so a person can sign in, but "a user
      account alone isn't sufficient" - it needs module access and a security
      profile, login names are 1-255 characters, and "Only an Admin Superuser can
      add, edit, or delete Admin Superusers". G57535-02 ch.12 "Setting up user
      security", printed p. 25 of 49, and ch.14 "Login to Primavera P6
      Professional dialog box", printed p. 97 of 187, add the login behaviour
      itself: the login name and password are entered at every sign-in and are
      case-sensitive, up to 255 characters.
    * No v26 document names a database column, a session token, or a session
      expiry; the licensing manual (G57533-01, printed p. 1 of 1) is entitled
      identity only. So the *behaviour* - sign in with a case-sensitive login
      name, keep the sign-in durable, decide as Pro User / Global Admin / Free
      User - is the Help requirement, and the columns are the technical shape the
      product's own decision takes: the account-type decision in
      ``docs/audits/ACCOUNT_TYPES_PROJECT_COLLABORATION_2026-12-08.md`` ("Session
      و احراز هویت: ``SessionUser.account_type`` + ستون ``identity_sessions.account_type``")
      and ``docs/architecture/CUBI_CANONICAL_DATABASE.md`` ("The versioned
      registry in ``src/construction_pm/deployment/migrations.py`` is the
      application schema authority").

    Why it has to be a new step instead of a repaired one: ``identity_users`` and
    ``identity_sessions`` were created by ``PostgresIdentityStore.initialize()``
    before the registry existed, and step 44 only *classifies* behind
    ``if {"account_type", "roles_json"} <= columns:`` - on a database without the
    column it records success and changes nothing, and ``apply_migrations`` never
    replays a recorded version. ``identity_sessions`` was in that state on
    Production, so ``PostgresIdentityStore.load_session`` raised
    ``column "account_type" does not exist`` and every authenticated call -
    ``GET /api/session``, ``GET /api/projects`` - answered 500 while readiness
    reported ``ready``. Step 44's own comment defers exactly this: "Such a
    database is classified by the identity store that adds the column."

    Everything here is additive and idempotent, matching the shape of
    ``PostgresIdentityStore.initialize()`` column-for-column: no ``DROP``, no
    rewrite, and the classification sweeps only rows that carry no account type
    yet, so an owner's stated classification is never overwritten. A row that
    stays empty is also safe by construction: ``AuthorizationContext`` and
    ``ProjectContext`` both fall back to ``account_type_for_roles(roles)``, which
    is the same mapping this CASE implements.
    """

    connection.execute(
        "ALTER TABLE IF EXISTS identity_users ADD COLUMN IF NOT EXISTS "
        "account_type TEXT NOT NULL DEFAULT ''"
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS identity_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            tenant_id TEXT NOT NULL,
            roles_json TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            last_seen_at TIMESTAMPTZ NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            account_type TEXT NOT NULL DEFAULT ''
        )
        """
    )
    connection.execute(
        "ALTER TABLE IF EXISTS identity_sessions ADD COLUMN IF NOT EXISTS "
        "account_type TEXT NOT NULL DEFAULT ''"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS identity_sessions_user "
        "ON identity_sessions (user_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS identity_sessions_expiry "
        "ON identity_sessions (expires_at)"
    )
    # A session register created here is created after step 16 ran, so it needs
    # the same direct-API lock every later table gets.
    _harden_tables(connection, ("identity_sessions",))
    if _table_present(connection, "identity_users"):
        connection.execute(
            "UPDATE identity_users SET account_type = "
            + _IDENTITY_ACCOUNT_TYPE_CASE
            + " WHERE (account_type IS NULL OR account_type = '') AND "
            + _IDENTITY_HAS_ROLE_TOKEN
        )
    # ``identity_sessions`` cannot be missing here: this step just created it.
    connection.execute(
        "UPDATE identity_sessions SET account_type = "
        + _IDENTITY_ACCOUNT_TYPE_CASE
        + " WHERE (account_type IS NULL OR account_type = '') AND "
        + _IDENTITY_HAS_ROLE_TOKEN
    )


def _initialize_consent_notices(connection: Any) -> None:
    """Create the consent notice register and the acceptance rows above it.

    G57535-02 keeps both halves in one dialog box: the Consent Notice tab stores
    the message and the Enable Consent Notice flag of each type (ch.12 printed
    p.2, ch.14 printed p.38) and the Status of User Acceptance tab reads the
    answers back, per consent notice type (ch.12 printed p.3, ch.14 printed
    p.168). Their DDL is the administration store's idempotent ``initialize()``,
    which no recorded step has called since the acceptance register existed, so a
    deployed database would answer ``/administration/consent/notices`` with a
    missing-relation error instead of the five printed types.
    """

    from ..administration_persistence import PostgresAdministrationStore

    PostgresAdministrationStore(connection).initialize()


def _initialize_general_options(connection: Any) -> None:
    """Add the Admin Options General columns to a deployed preferences row.

    G57535-02 ch. 12 printed p. 5 lists the General tab fields ("Global Code
    Separator", "Starting Day of Week", "Activity Duration") and ch. 14 printed
    pp. 71-72 defines them. Their DDL sits in the administration store's
    ``initialize()``, which step 36 recorded before these columns existed, and a
    recorded step is never replayed, so a deployed database would answer
    ``/administration/preferences`` with a missing-column error. Same shape as the
    step-33 password-policy column: additive, idempotent, no data loss.
    """

    for column in ("code_separator", "week_start_day", "default_activity_duration"):
        try:
            connection.execute(
                "ALTER TABLE project_administration_preferences"
                f" ADD COLUMN IF NOT EXISTS {column} TEXT NOT NULL DEFAULT ''"
            )
        except Exception as error:
            if "already exists" not in str(error).lower():
                raise


def _initialize_document_security(connection: Any) -> None:
    """Add the Options-tab invalid document type list to a deployed preferences row.

    G57535-02 ch. 12 printed p. 3 tells the administrator to "type a comma-separated
    list of file types in the Invalid document types field" on the Options tab, and
    ch. 14 printed p. 108 defines the same field. The column is absent from every
    recorded step up to 37, and a recorded step is never replayed, so a deployed
    database would answer ``/administration/preferences`` with a missing-column
    error. Same shape as step 37: additive, idempotent, no data loss.
    """

    try:
        connection.execute(
            "ALTER TABLE project_administration_preferences"
            " ADD COLUMN IF NOT EXISTS invalid_document_types TEXT NOT NULL DEFAULT ''"
        )
    except Exception as error:
        if "already exists" not in str(error).lower():
            raise


def _initialize_exception_sites(connection: Any) -> None:
    """Add the Options-tab Exception Site List to a deployed preferences row.

    G57535-02 ch. 12 printed p. 4 gives the tab its list ("Marked websites are
    launchable by users"), and ch. 14 printed p. 62 repeats the same field
    definitions. The rows are a list of templates rather than one scalar, so the
    column holds the tab's order as a JSON array with "[]" for the administrator who
    has no list at all - the state that launches nothing. Every recorded step up to 38
    predates the column, and a recorded step is never replayed, so a deployed database
    would answer ``/administration/preferences`` with a missing-column error. Same
    shape as step 38: additive, idempotent, no data loss.
    """

    try:
        connection.execute(
            "ALTER TABLE project_administration_preferences"
            " ADD COLUMN IF NOT EXISTS exception_sites TEXT NOT NULL DEFAULT '[]'"
        )
    except Exception as error:
        if "already exists" not in str(error).lower():
            raise


def _set_password_policy_default(connection: Any) -> None:
    """Give the preferences row the printed default of the Password Policy checkbox.

    G57535-02 ch. 14 printed p. 72 is the only page that prints a starting value for a
    General/Options control: "The Enable password policy checkbox is marked by
    default… password limitations are not put into effect until this checkbox is
    marked." Step 33 created the column with DEFAULT 0, and a recorded step is never
    replayed, so this step moves the default only. It deliberately does not touch
    stored rows: a row already holding 0 is indistinguishable from an administrator
    who cleared the checkbox - which p. 72 makes an explicit act - and the page prints
    no rule for retro-fitting a decision nobody was asked to make. New projects have no
    preferences row at all until they are saved, so they already read the marked
    default from ``PREFERENCE_DEFAULTS``.
    """

    try:
        connection.execute(
            "ALTER TABLE project_administration_preferences"
            " ALTER COLUMN password_policy_enabled SET DEFAULT 1"
        )
    except Exception as error:
        text = str(error).lower()
        # SQLite has no ALTER COLUMN; its preferences rows always arrive with an
        # explicit value, so the column default there is only a seed for the converge
        # path in administration_persistence.py, which this step does not own.
        if "alter column" not in text and "unrecognized" not in text:
            raise


def _initialize_online_help(connection: Any) -> None:
    """Give a deployed preferences row the Options tab's Online Help pair.

    G57535-02 ch. 12 printed p. 8 tells the administrator what the field is for ("In the P6
    Professional Online Help URL field: Leave the default URL to launch the version of the
    Help hosted by Oracle… Remove the URL to disable the Online Help option from the Help
    menu for all users"), and ch. 14 printed p. 108 prints both the default value,
    http://docs.oracle.com/cd/E63417_01_01/client_help/, and the checkbox's opposite
    starting state ("not selected by default"). Neither column exists in any recorded step
    up to 40, and a recorded step is never replayed, so a deployed database would answer
    ``/administration/preferences`` with a missing-column error. Same shape as steps 37-39:
    additive, idempotent, no data loss, and the URL column arrives with the printed value so
    a project that never opened the tab still points at the hosted Help.
    """

    # Imported here for the same reason step 36 imports the store inside its body: the
    # registry is loaded by tooling that does not need the administration modules.
    from ..administration_persistence import ONLINE_HELP_DEFAULT_URL

    for clause in (
        "online_help_url TEXT NOT NULL DEFAULT"
        f" '{ONLINE_HELP_DEFAULT_URL}'",
        "online_help_f1_enabled INTEGER NOT NULL DEFAULT 0",
    ):
        try:
            connection.execute(
                "ALTER TABLE project_administration_preferences"
                f" ADD COLUMN IF NOT EXISTS {clause}"
            )
        except Exception as error:
            if "already exists" not in str(error).lower():
                raise


def _initialize_industry_type(connection: Any) -> None:
    """Give a deployed preferences row the Industry tab's stored choice.

    G57535-02 ch. 12 printed p. 9 (procedure) and ch. 14 printed p. 91 (field definition)
    give the Admin Preferences Industry tab its four choices. No recorded step up to 41
    creates a column for the choice, and a recorded step is never replayed, so a deployed
    database would answer ``/administration/preferences`` with a missing-column error. The
    step is additive and idempotent like steps 37-41; the column arrives empty because
    neither page prints a starting industry (D-612).
    """

    try:
        connection.execute(
            "ALTER TABLE project_administration_preferences"
            " ADD COLUMN IF NOT EXISTS industry_type TEXT NOT NULL DEFAULT ''"
        )
    except Exception as error:
        if "already exists" not in str(error).lower():
            raise


def _initialize_summarize_periods(connection: Any) -> None:
    """Give a deployed preferences row the Options tab's summarization section.

    G57535-02 ch. 11 printed p. 9 of 31 and ch. 14 printed p. 108 of 187 document the
    'Select summarization periods' section - the By calendar / By financial period checkboxes
    and the WBS Level / Resource/Role Assignment Level interval fields - and
    summarize.py's own catalogue stated that the section "is not stored by this build". No
    recorded step up to 52 creates a column for it, and a recorded step is never replayed, so
    a deployed database would answer ``/administration/preferences`` with a missing-column
    error. Same shape as steps 39-42: additive, idempotent, no data loss. The cell arrives
    empty because ``SummarizePeriods.from_json`` reads an empty cell as the printed starting
    state (By calendar marked, both intervals at month, By financial period cleared) rather
    than the step inventing a row.
    """

    try:
        connection.execute(
            "ALTER TABLE project_administration_preferences"
            " ADD COLUMN IF NOT EXISTS summarize_periods TEXT NOT NULL DEFAULT '{}'"
        )
    except Exception as error:
        if "already exists" not in str(error).lower():
            raise


def _initialize_earned_value_defaults(connection: Any) -> None:
    """Give a deployed preferences row the Earned Value tab's three sections.

    G57535-02 ch. 12 printed p. 7 of 49 tells the administrator to "Click the Earned
    Value tab" and choose the Technique for Computing Performance Percent Complete, the
    Technique for Computing ETC and the Earned Value Calculation, and ch. 14 printed
    p. 57 of 187 defines each option ("The Earned Value tab enables you to specify default
    settings for calculating earned value"). No recorded step creates a column for the tab,
    and a recorded step is never replayed, so a deployed database would answer
    ``/administration/preferences`` with a missing-column error. Same shape as step 53:
    additive, idempotent, no data loss. The cell arrives empty because
    ``EarnedValueDefaults.from_json`` reads an empty cell as the unset tab - Activity
    Percent Complete, ETC = remaining cost for activity, planned values with planned dates -
    which are the values the shipped read model already measured with, so the step itself
    moves no number.
    """

    try:
        connection.execute(
            "ALTER TABLE project_administration_preferences"
            " ADD COLUMN IF NOT EXISTS earned_value TEXT NOT NULL DEFAULT '{}'"
        )
    except Exception as error:
        if "already exists" not in str(error).lower():
            raise


def _initialize_notebook_notes(connection: Any) -> None:
    """Give a deployed database the table ch. 14 printed p. 67 of 68 reads and writes.

    ADM-005b stores the notebook note itself instead of leaving it in one browser's
    ``cubi:workspace-comments:v1``, and ``PostgresAdministrationStore.initialize``
    creates the table beside the other administration rows - but a database that was
    initialised before this unit has neither the table nor its index, and a recorded
    step is never replayed. Additive and idempotent, the same shape as step 53 and
    step 69: no existing row is read, rewritten or dropped.
    """

    connection.execute(
        """CREATE TABLE IF NOT EXISTS project_administration_notebook_note (
            tenant_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            note_id TEXT NOT NULL,
            entity_kind TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            topic_code TEXT NOT NULL,
            body TEXT NOT NULL,
            author TEXT NOT NULL,
            created_at TEXT NOT NULL,
            revision INTEGER NOT NULL,
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (tenant_id, project_id, note_id)
        )"""
    )
    connection.execute(
        """CREATE INDEX IF NOT EXISTS admin_notebook_note_subject
           ON project_administration_notebook_note
              (tenant_id, project_id, entity_kind, entity_id, created_at)"""
    )


def _initialize_knowledge(connection: Any) -> None:
    from ..knowledge.postgres_store import PostgresKnowledgeStore

    PostgresKnowledgeStore(connection, migrate=True)


def _initialize_ai_actions(connection: Any) -> None:
    from ..ai_action_activity_tools import AIActionExecutionIdempotencyStore
    from ..ai_action_runtime import PostgresAIActionRuntimeStore

    PostgresAIActionRuntimeStore(connection).initialize()
    AIActionExecutionIdempotencyStore(connection, placeholder="%s")


def _initialize_username_identity(connection: Any) -> None:
    """Add username login and single-use password-reset storage, without data loss."""
    connection.execute("ALTER TABLE identity_users ADD COLUMN IF NOT EXISTS username TEXT")
    connection.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS identity_users_username_unique "
        "ON identity_users (lower(username)) WHERE username IS NOT NULL"
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS identity_password_reset_tokens (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES identity_users(user_id) ON DELETE CASCADE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL,
            consumed_at TIMESTAMPTZ
        )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS identity_password_reset_expiry "
        "ON identity_password_reset_tokens (expires_at)"
    )


def _initialize_reference_engineering(connection: Any) -> None:
    from ..importing.reference_postgres import (
        initialize_reference_engineering_schema,
    )

    initialize_reference_engineering_schema(connection)


def _initialize_reference_enterprise(connection: Any) -> None:
    from ..importing.reference_postgres import (
        initialize_reference_enterprise_schema,
    )

    initialize_reference_enterprise_schema(connection)


def _harden_public_data_api(connection: Any) -> None:
    """Keep every public table behind the CUBI server boundary.

    The browser does not use Supabase's direct table API. Only the CUBI server
    connection (postgres/service_role) may access these tables. Restrictive
    policies prevent a future permissive policy from reopening direct access.
    """
    from ..importing.reference_enterprise import _ensure_state_table

    # The Enterprise import ledger is part of this new step, not the already
    # applied reference-enterprise step: changing an applied step would leave
    # existing databases without the table.
    _ensure_state_table(connection, dialect="postgres")
    existing_roles = {
        str(row[0])
        for row in connection.execute(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')"
        ).fetchall()
    }
    client_roles = tuple(role for role in ("anon", "authenticated") if role in existing_roles)
    for role in client_roles:
        connection.execute(
            f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {role}"
        )
        connection.execute(
            f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {role}"
        )

    if client_roles:
        role_sql = ", ".join(client_roles)
        connection.execute(
            f"""
            DO $cubi$
            DECLARE item record;
            BEGIN
              FOR item IN
                SELECT c.oid::regclass AS table_name
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
              LOOP
                EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', item.table_name);
                IF NOT EXISTS (
                  SELECT 1 FROM pg_policy p
                  WHERE p.polrelid = item.table_name::oid
                    AND p.polname = 'cubi_block_direct_api_clients'
                ) THEN
                  EXECUTE format(
                    'CREATE POLICY cubi_block_direct_api_clients ON %s '
                    'AS RESTRICTIVE FOR ALL TO %s USING (false) WITH CHECK (false)',
                    item.table_name,
                    '{role_sql}'
                  );
                END IF;
              END LOOP;
            END
            $cubi$;
            """
        )
        current = connection.execute("SELECT current_user").fetchone()
        if current and str(current[0]) == "postgres":
            for role in client_roles:
                connection.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public "
                    f"REVOKE ALL ON TABLES FROM {role}"
                )
                connection.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public "
                    f"REVOKE ALL ON SEQUENCES FROM {role}"
                )
                connection.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public "
                    f"REVOKE EXECUTE ON FUNCTIONS FROM {role}"
                )
            connection.execute(
                "ALTER DEFAULT PRIVILEGES FOR ROLE postgres "
                "REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC"
            )
    else:
        connection.execute(
            """
            DO $cubi$
            DECLARE item record;
            BEGIN
              FOR item IN
                SELECT c.oid::regclass AS table_name
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
              LOOP
                EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', item.table_name);
              END LOOP;
            END
            $cubi$;
            """
        )

# -- global change registers (step 48) -------------------------------------
def _initialize_global_change_registers(connection: Any) -> None:
    """Give a Postgres-backed deployment the six relations the Global Change window needs.

    Help v26 treats this feature as stored, not ephemeral. "Global change" (User Guide,
    printed pp. 44-45) says a specification is named, saved and re-opened -- "When you
    choose Tools, Global Change, the last set of conditions you specified are the only
    ones available" is a statement about persistence, and printed p. 46 requires that the
    changes "Commit Changes" applies be reversible to "its original state", which needs
    the before-values the run entries hold. "Rearrange Global change statements" (printed
    p. 49) fixes execution order, and that order is only meaningful once stored.

    Both stores already carried idempotent ``initialize()`` methods, and only the SQLite
    branch of route composition ever called them, so a Postgres-backed deployment had
    none of these relations -- the window was unmounted, and mounting it without this
    step would have made every preview fail on a missing table instead.
    """

    from ..global_change_definition_persistence import (
        PostgresGlobalChangeDefinitionStore,
    )
    from ..global_change_persistence import PostgresGlobalChangeStore

    PostgresGlobalChangeStore(connection).initialize()
    PostgresGlobalChangeDefinitionStore(connection).initialize()


def _initialize_oauth_authorization_server(connection: Any) -> None:
    """Give a Postgres-backed deployment the four grant relations of §9.

    The authorization server is the only way a connector reaches a CUBI account, so
    its state has to live in the same database as the identity it authenticates
    against: a restart must not hand out a second code for a spent one, and a revoke
    has to survive the process that issued it. ``oauth_clients`` and
    ``oauth_client_consent`` hold the administrator's registration and the account
    owner's recorded approval; ``oauth_authorization_code`` and ``oauth_token`` hold
    only hashes, never a presented secret.

    These relations carry credential material, so they get the step-16 direct-API
    lock that every table created after it receives. Without it the Supabase client
    roles could read a row and replay a token hash.
    """

    from ..oauth_store import PostgresOAuthStore

    PostgresOAuthStore(connection).initialize()
    _harden_tables(
        connection,
        (
            "oauth_clients",
            "oauth_authorization_code",
            "oauth_token",
            "oauth_client_consent",
        ),
    )


def _initialize_mcp_project_selection(connection: Any) -> None:
    """Give a deployed database the relation that remembers which project a connector chose.

    ``cubi/project_select`` is answered once and expected to hold, but the answer used to live in a
    dictionary on one ``MCPServer`` keyed by the presenting access token's hash. That key is designed
    to disappear — ``ACCESS_TOKEN_TTL`` is 15 minutes and a refresh rotates it — and in a serverless
    deployment the next request may not even reach the process that holds the dictionary. The result
    was a connector that had selected a project and still discovered one tool.

    The relation is the same shape the grant table is: keyed ``(tenant_id, user_id, grant_id)``, where
    ``grant_id`` is ``oauth_token.family_id`` — stable across rotation and refresh, minted per
    consent, and the unit ``revoke_family`` acts on. It stores no credential material, so it is not
    as sensitive as the four tables above; it still gets the step-16 lock, because it does say which
    project an account works in. Additive and idempotent, the same shape as step 49 and step 70.

    ``initialize_schema`` rather than ``initialize`` is the load-bearing choice. ``_step_scope`` runs
    this body inside a transaction the boot owns — a savepoint for a pool, psycopg's ``transaction()``
    block for the autocommit connections the integration suites use — and a ``commit()`` from inside
    either raises ``ProgrammingError`` and takes the whole step down with it. The hosted boot therefore
    failed here on a real server while every in-process leg stayed green, which is the CB-15 shape step
    63 documents and step 73's register leg now pins: schema text shared with the store, transaction
    ownership not.
    """

    from ..mcp_project_selection import PostgresMCPProjectSelectionStore

    PostgresMCPProjectSelectionStore(connection).initialize_schema()
    _harden_tables(connection, ("mcp_project_selection",))


# -- tracking and leveling document registers (steps 49, 50) --------------
def _initialize_tracking_layout_register(connection: Any) -> None:
    """Give a Postgres-backed deployment the two relations the Tracking window saves to.

    Help v26 makes a tracking layout a stored, named, shareable document, not a session
    setting: G57535-02 ch.8 "Tracking Projects" lists "Save a tracking layout", "Open a
    tracking layout", "Share a layout with other users", "Export a tracking layout",
    "Import a tracking layout" and "Delete a tracking layout" as procedures, and the
    clauses TRK-002 audits -- "Hide or show the top window in a tracking layout", "Hide
    or show the bottom window in a tracking layout", "Filter a tracking layout", "Group
    and sort a tracking layout using standard settings", "Change the display timeperiod
    for a timescaled tracking layout" (printed pp. 3-8 of the chapter) -- are all
    properties of the document those procedures save and re-open.

    ``SQLiteTrackingLayoutStore.initialize()`` existed and only the SQLite branch of
    route composition called it, so on the deployment the register was unmounted: every
    one of those procedures answered 404. The head relation is the current document;
    the revisions relation is the append-only history that makes "open an older layout"
    and a deleted register's audit trail possible, so both arrive together.
    """

    from ..tracking_layout_persistence import PostgresTrackingLayoutStore

    PostgresTrackingLayoutStore(connection).initialize()


def _initialize_leveling_log_register(connection: Any) -> None:
    """Give a Postgres-backed deployment the Leveling Log register (SCH-005).

    G57535-02 ch.6 makes leveling output something the product records rather than
    recomputes ("record your leveling results in a log file", index 301), and the window
    reads that record back after the schedule has been re-leveled. Without this relation
    the deployment had no place for the record, so ``_build_leveling_log_service``
    returned ``None`` and the leveling-log routes were absent.

    The register is append-only by construction -- the store exposes no update or delete
    -- so this step creates one relation and its three indexes, and never rewrites a row.
    """

    from ..leveling_log_persistence import PostgresLevelingLogStore

    PostgresLevelingLogStore(connection).initialize()


def _initialize_ai_action_idempotency_column(connection: Any) -> None:
    """Give a deployed proposals register the idempotency column the store binds to.

    ``ai_action_proposals`` is recorded from step 12, and a recorded step is never
    re-run: only pending versions execute (``:1770``). The store's own DDL later grew a
    twelfth column (``ai_action_runtime.py:227``) and a unique partial index over it
    (``:235-238``), so an already-migrated database kept the eleven-column shape while
    the code that writes and reads proposals assumed twelve. ``create()`` binds the
    column (``:265``), ``get()`` selects it (``:293``) and
    ``find_by_idempotency_key()`` filters on it (``:326-328``) -- the lookup the runtime
    uses to retire a repeated call (``:558-566``) -- so on that shape every proposal
    write or read answers ``UndefinedColumn:42703``. Production measured exactly that
    on 2026-12-14: eleven columns read, ``idempotency_key`` and
    ``idx_ai_action_idempotency`` absent, and both proposal tables holding zero rows
    (``ai-store-gap-scan-1797232961.json``, whose controls ran the store's own DDL on an
    empty database and then dropped the named column to prove the comparator notices).

    Rule 2 at the head of this module is why this is its own step rather than a revision
    bump on step 12: the change is something new code depends on, and rewriting the
    recorded body of a step that production already trusts is what took the deployment
    down earlier the same day. The ordering is not interchangeable either -- calling
    ``PostgresAIActionRuntimeStore.initialize()`` first would abort on its own
    ``CREATE UNIQUE INDEX`` because that statement names the missing column, so the
    ``ALTER`` has to converge the table before the index can be created.
    """

    connection.execute(
        "ALTER TABLE IF EXISTS ai_action_proposals "
        "ADD COLUMN IF NOT EXISTS idempotency_key TEXT"
    )

    from ..ai_action_runtime import PostgresAIActionRuntimeStore

    PostgresAIActionRuntimeStore(connection).initialize()


def _initialize_external_application_dictionary(connection: Any) -> None:
    """Give a Postgres-backed deployment the Tools dictionary (TOOLS-003).

    Help v26 Ch.11 turns Tools > Launching External Applications into a named dictionary
    ("Each node must have a unique name", corpus 22999) that Ch.14 splits across two
    administrators, and Ch.14's windows read and write rows rather than a workstation XML
    file. Without this relation the routes answer ROUTE_NOT_FOUND in a deployment while the
    preview runtime — which gets the table from the store's own ``initialize()`` — works, so
    the surface would be testable only locally.

    Two relations: the dictionary and its append-only trail. The store owns the DDL for both,
    including the scope index the menu query needs, so this step delegates instead of restating
    column types here; a deployed schema and the preview schema therefore cannot drift.
    """

    from ..external_application_persistence import PostgresExternalApplicationStore

    PostgresExternalApplicationStore(connection).initialize()


def _initialize_summary_register(connection: Any) -> None:
    """Give a Postgres-backed deployment the three relations Tools > Summarize writes to.

    Ch. 11's sentence for the command is that it "roll[s] up and save[s] resource quantity,
    cost, and/or custom user field information" and "saves the new summary values to the project
    database, overwriting any previously calculated summary values" (printed p. 7 of 31), and
    Project Details, Settings carries the two stored fields the same procedure names
    ("Summarize to WBS Level", "Last Summarized On"). ``summarize_persistence.SQLiteProjectSummaryStore``
    had all three relations since the register landed and ``_build_project_summary_store`` called
    ``initialize()`` -- but only on the SQLite branch, so on the deployment the composition mounted
    no store and every click answered ``503 SUMMARIZE_STORE_UNAVAILABLE``.

    The rollup relation is what "overwriting" applies to, the state relation carries the two
    Settings fields and the one-revision-per-click counter, and the periods relation stores the
    spreads the Admin, Preferences 'Select summarization periods' section marks (ch. 11 printed
    p. 9 of 31, ch. 14 printed p. 108 of 187). Money and units stay TEXT because P6 stores an
    assignment's cost as a string (``p6_resource_assignment_repository.py:231-232``) and the rollup
    adds it as ``Decimal``; a numeric column would round the values the register exists to keep
    exact. The DDL is the store's own ``_PG_SCHEMA``, so the two cannot drift.
    """

    from ..summarize_postgres import PostgresProjectSummaryStore

    PostgresProjectSummaryStore(connection).initialize()


def _initialize_baseline_current_project_source(connection: Any) -> None:
    """Widen the summary-role registers so the Project Baseline slot can name the live project.

    Ch. 11, "Select a baseline for summarization" (printed p. 11 of 31, register p. 434):
    "In the Project Baseline field, select the baseline you want to use to summarize baseline
    project data. If you want to use the current project to summarize baseline project data,
    select the current project." Help's second choice needs a register row with no snapshot to
    point at, and the table step 46 created declared ``baseline_id TEXT NOT NULL`` with no source
    column at all, so the only way to record the choice was to invent a baseline id.

    A database already recorded through step 46 never re-runs that step, which is why the widening
    arrives as a new version rather than as an edit to step 46's body -- rule 2 of the registry, and
    it keeps step 46's own statement census (schema only, no ``DROP`` of any kind) intact. The
    statements are the repository's own ``widen_current_project_source()``: ``ADD COLUMN IF NOT
    EXISTS`` for ``source_kind`` (default ``'BASELINE'``, so every carried row still means a stored
    snapshot) and ``previous_source_kind``, then ``ALTER COLUMN baseline_id DROP NOT NULL``. No row
    is rewritten, no object is dropped, and no baseline id is invented for a slot that never had one.
    """

    from ..p6_baseline_assignment import PostgresP6BaselineRoleAssignmentRepository

    PostgresP6BaselineRoleAssignmentRepository(connection).widen_current_project_source()


def _initialize_summary_baseline_register(connection: Any) -> None:
    """Give a Postgres-backed deployment the register the baseline half of Summarize writes to.

    Ch. 11, "Select a baseline for summarization" (printed p. 11 of 31, register p. 434;
    ``docs/reference/help/engineering-v26/pages.txt:23527-23532``): "In the Project Baseline field,
    select the baseline you want to use to summarize baseline project data. If you want to use the
    current project to summarize baseline project data, select the current project." Step 57 mounted
    the current-data register, so a deployment could roll and save activity and resource totals but
    had nowhere to save the baseline totals the same command computes — the dialog could show a
    baseline column that no database held, which is the same gap step 57 closed for the rollup.

    ``project_baseline_rollup`` carries ``source_kind``/``source_id`` on every row because the field
    accepts two different sources: a stored baseline snapshot, or the live project. A rolled budget is
    a different fact depending on which one produced it, and a register that stored only the number
    would leave a reader unable to tell a 2024 snapshot's cost from today's.

    A new version rather than an edit to step 57 (registry rule 2): a database recorded through step 57
    never re-runs it, so widening its body would leave every deployed database without this relation
    while the tests still went green. Schema-only and idempotent, and the DDL is the store's own
    ``_PG_BASELINE_SCHEMA``, so the step and the code that writes the table cannot drift.
    """

    from ..summarize_postgres import PostgresProjectSummaryStore

    PostgresProjectSummaryStore(connection).initialize_baseline_register()


def _initialize_coaching_session_store(connection: Any) -> None:
    """Give a Postgres-backed deployment the AI coaching session register (Roadmap P2).

    The Roadmap keeps the reference project immutable but lets the coach remember:
    "Read-only against reference data; session progress may be persisted separately"
    (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:44). SQLite gets that table from
    ``SQLiteCoachingSessionStore.initialize()`` in its constructor, so the preview runtime
    works without this step; a deployment would refuse every append on a missing relation for
    a capability the tests already prove.

    The store owns the DDL for the register and all three indexes, including the idempotency
    unique index that makes a replayed append land on the same row, so this step delegates
    rather than restating column types. Append-only by construction: the store exposes no
    update or delete, so the step never rewrites a row.

    A row names a tenant, an actor and a project, and carries what that person was taught and
    when, so the table receives the step-16 direct-API lock every later table gets; the
    Supabase client roles must not be able to read another tenant's coaching history.
    """

    from ..coaching_persistence import PostgresCoachingSessionStore

    PostgresCoachingSessionStore(connection).initialize()
    _harden_tables(connection, ("ai_coaching_session_records",))


def _initialize_summarize_store_registers(connection: Any) -> None:
    """Put the two out-of-registry summarize registers under a version.

    Production's public schema went from 154 to 156 tables at 02:25:53Z on
    2026-12-14, under the owner's Option A authorization, in six statements
    recorded by ``@migration-ddl-1797215148.json``: three additive ``ALTER``s on
    ``activity_master`` and two ``CREATE TABLE``s - ``project_summary_rollup``
    and ``project_summarize_state`` - followed by
    ``idx_project_summary_rollup_project``. The three columns arrive from this
    registry on a cold boot (step 6's own body names them), but nothing in the
    registry creates the two tables or their index. Their DDL lives in
    ``summarize_persistence.py:48-83`` and reaches a database only through
    ``SQLiteProjectSummaryStore.initialize()`` (``:177-181``), which the deployed
    composition calls only when it finds a sqlite connection
    (``http/production_composition.py:487-492``). So the deployed database holds
    two registers that no recorded version owns - the same condition that made
    the 2026-12-14 boot write against a shape the ledger did not describe.

    The DDL session named its own durable remedy in its artifact: "the durable
    fix is migrations.py rule 2 - a NEW migration step with the next free
    version - which is a repository write outside this task's scope". This is
    that step. It is a new version rather than a revision bump on any recorded
    step for the reason rule 2 gives, and its body is the store's three own
    statements executed unchanged, all three ``IF NOT EXISTS``, so the database
    that already carries the objects converges to the shape it has and nothing
    else is written. The rollup precedes its index because the index names the
    table, the same ordering constraint step 52 states for its column and index.

    Two things this does not claim. The Summarize run path still answers
    ``503 SUMMARIZE_STORE_UNAVAILABLE`` on the Postgres deployment, because
    ``_build_project_summary_store`` returns ``None`` for a non-sqlite connection
    (``http/production_composition.py:487-492``); this step converges the schema
    shape, not the store builder. And it hardens nothing: the applied DDL issued
    no ``ENABLE ROW LEVEL SECURITY``, so hardening these two tables would be a
    shape production does not have and a production write, which is an owner
    decision rather than a migration.
    """

    from ..summarize_persistence import (
        CREATE_PROJECT_SUMMARIZE_STATE,
        CREATE_PROJECT_SUMMARY_ROLLUP,
        CREATE_PROJECT_SUMMARY_ROLLUP_PROJECT_INDEX,
    )

    connection.execute(CREATE_PROJECT_SUMMARY_ROLLUP)
    connection.execute(CREATE_PROJECT_SUMMARIZE_STATE)
    connection.execute(CREATE_PROJECT_SUMMARY_ROLLUP_PROJECT_INDEX)


def _initialize_field_operation_register(connection: Any) -> None:
    """Give a deployed database the field-operation register ``log_field_event`` writes to.

    The roadmap capability is "prepare and record a field event" (daily log, issue,
    observation, inspection, quality, safety, punch, photo) and the tool that serves it is
    built over ``FieldOperationAPI`` (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md).
    Only ``InMemoryFieldOperationRepository`` and ``SQLiteFieldOperationRepository`` implement
    the repository protocol that service needs, so ``production_runtime`` passed
    ``field_operations=None`` and the deployed registry simply lacked the capability while
    preview and the stdio connector answered it. ``PostgresFieldOperationRepository`` now
    serves the same protocol on the same two relations, and this step puts that shape under a
    version: the repository issues nothing from its constructor, because on this runtime the
    connection is the request-scoped proxy and build-time DDL is the CB-15 failure shape.

    The body delegates to the store's own statements instead of restating column types, the
    way step 54 delegates the coaching journal. Both tables name a tenant, a project and an
    actor and carry what happened on site, so they receive the step-16 direct-API lock every
    later table gets; the ``UNIQUE (tenant_id, project_id, idempotency_key)`` constraint is
    created by the store as well, and it is what makes a replayed execution land on the same
    record rather than a second one.
    """

    from ..field_operations import PostgresFieldOperationRepository

    PostgresFieldOperationRepository(connection).initialize()
    _harden_tables(connection, ("field_operation", "field_operation_audit"))


def _initialize_change_claim_register(connection: Any) -> None:
    """Give a deployed database the change-claim register ``draft_change_request`` writes to.

    The roadmap capability drafts a typed claim -- change, variation, notice or claim -- with
    its reason, impact assumptions and source revision (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md),
    and the tool is built over ``ChangeClaimAPI``. Only ``InMemoryChangeClaimRepository`` and
    ``SQLiteChangeClaimRepository`` implement the repository protocol that service needs, and
    the SQLite one creates its tables inside ``__init__`` with ``?`` placeholders, so
    ``production_runtime`` passed ``change_claims=None`` and the deployed registry simply lacked
    the capability while preview and the stdio connector answered it. The step body delegates to
    ``PostgresChangeClaimRepository.initialize()`` the way step 60 delegates the field register
    and step 54 the coaching journal: on this runtime the connection is the request-scoped proxy,
    so build-time DDL is the CB-15 failure shape and the schema has to arrive under a version.

    A drafted claim names a tenant, a project and the actor who raised it and carries the
    evidence references behind a commercial position, so both relations receive the step-16
    direct-API lock. The audit table's ``UNIQUE (tenant_id, project_id, idempotency_key)`` is
    created by the store as well, and it is what makes a replayed execution land on the same
    draft instead of a second one.
    """

    from ..change_claims import PostgresChangeClaimRepository

    PostgresChangeClaimRepository(connection).initialize()
    _harden_tables(connection, ("change_claim", "change_claim_audit"))


def _initialize_procurement_register(connection: Any) -> None:
    """Give a deployed database the procurement register the bid tools read.

    ``procurement.bid_read``, ``procurement.bid_compare`` and ``procurement.bid_policy_read`` are
    built over ``BidToolDependencies.repository``, the canonical ``BackendP0Repository`` the P0 HTTP
    boundary serves too (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md). Only
    ``InMemoryBackendP0Repository`` and ``SQLiteBackendP0Repository`` implemented that protocol, and
    the SQLite one runs ``executescript`` plus a commit inside ``__init__`` -- mounted on the
    request-scoped proxy that is the CB-15 failure shape -- so ``production_runtime`` passed
    ``bids=None`` and the deployed registry simply lacked the three capabilities while preview and
    the stdio connector answered them.

    The body delegates to ``PostgresBackendP0Repository.initialize()`` the way step 61 delegates the
    change-claim register and step 54 the coaching journal, so ``backend_p0_records`` arrives under a
    version instead of having no owner at all. A row names a tenant, a project and a supplier's quote
    and carries the commercial figures behind a purchase decision, so both relations receive the
    step-16 direct-API lock. The four-part primary key and the project prefix index come from the
    store as well; that index is what stops a bid read from scanning every tenant's procurement rows.
    """

    from ..backend_p0.persistence import PostgresBackendP0Repository

    PostgresBackendP0Repository(connection).initialize()
    _harden_tables(connection, ("backend_p0_schema_version", "backend_p0_records"))


def _initialize_project_checker_register(connection: Any) -> None:
    """Give a deployed database the Project Checker register the compliance tools write.

    ``compliance.rule_set`` and ``compliance.run_checks`` are built over ``ProjectCheckerService``, whose
    register had one implementation: ``SQLiteProjectCheckerRunStore`` runs a ``PRAGMA`` from its
    constructor and DDL plus a commit from ``initialize`` -- on the request-scoped proxy that is the
    CB-15 failure shape -- so ``production_runtime`` passed ``compliance=None`` and the deployed
    registry simply lacked the capability while preview and the stdio connector answered it. The
    store is dialect-neutral now; what a deployed database was missing is this relation, so the
    schema arrives here rather than from a constructor.

    ``initialize()`` is the store's own schema, shared with SQLite so a run written by either engine
    reads back through the other. A row carries every finding of one report -- orphaned activities,
    mis-typed codes, the counts a project's data produced -- so both relations receive the step-16
    direct-API lock.
    """

    from ..project_checker_persistence import PostgresProjectCheckerRunStore

    PostgresProjectCheckerRunStore(connection).initialize()
    _harden_tables(
        connection, ("project_checker_runs", "project_checker_run_projects")
    )


def _initialize_job_service_register(connection: Any) -> None:
    """Give a deployed database the register ``Tools > Job Services`` writes to.

    Ch.14 treats a job service as a stored schedule, not a dialog state: the dialog exists "to
    automatically run any number of jobs on multiple projects/EPS nodes at a specified time", and
    its rows report "the last date and time that the job was run" and "the next scheduled date and
    time for the job" (G57535-02, printed "Page 93 of 187"). Only the SQLite register creates its
    table inside ``__init__``, so a deployed runtime had nowhere to keep an added job and every Add
    answered that the job was never created; this step delegates to
    ``PostgresJobServiceRegister.initialize()`` the way step 66 delegates the status-update register.

    A job row carries the assigned project/EPS list, the batch report and log destinations an
    operator chose, so the relation receives the step-16 direct-API lock.
    """

    from ..job_services_persistence import PostgresJobServiceRegister

    PostgresJobServiceRegister(connection).initialize()
    _harden_tables(connection, ("p6_job_service",))


def _initialize_project_website_register(connection: Any) -> None:
    """Give a deployed database the two relations Tools ▸ Publish ▸ Project Web Site writes to.

    Help Ch.10 treats a published site and its scheme as stored objects: publishing writes the
    site's HTML files into the publish directory ("Publish projects as Web sites", printed p.2-3 of
    5) and a scheme is reusable across publishes ("You can use the default Web site template, or
    'scheme'", printed p.1 of 5). Only the SQLite register creates its tables inside ``__init__``,
    so a deployed runtime had nowhere to keep either; this step delegates to
    ``PostgresProjectWebsiteRegister.initialize()`` the way step 67 delegates the Job Services
    register.

    A scheme row carries tenant-wide template settings and a publication row carries a whole
    rendered site (operator-written names, descriptions and project data in HTML), so both
    relations receive the step-16 direct-API lock.
    """

    from ..project_website_persistence import PostgresProjectWebsiteRegister

    PostgresProjectWebsiteRegister(connection).initialize()
    _harden_tables(connection, ("p6_project_website", "p6_project_website_scheme"))


def _initialize_website_graphics_columns(connection: Any) -> None:
    """Give the publication row the Graphics tab of Tools ▸ Publish ▸ Project Web Site.

    G57535-02 ch. 10 printed p. 3 of 5 makes the assignment part of the publication ("Click the
    Graphics tab and specify which activity or tracking layouts to include as graphical reports in the
    Web site"), and ch. 14 printed p. 85 of 187 stores the decision per layout as "Include in project
    web site". A re-publish therefore has to remember what the operator assigned even when the request
    names no layouts, which is three columns rather than a new relation: the assignment travels with
    the site it describes. Same shape as step 39's ``exception_sites`` - additive, idempotent, a JSON
    array that reads ``[]`` for a site with no graphics, so a row published before this step still
    loads and still renders the file set it was published with. Step 39 could write
    ``ADD COLUMN IF NOT EXISTS`` because that form is a skipped statement on Postgres, never an error; this
    step reads the catalog instead of relying on either form, because the columns already exist on a fresh
    deployment and an error inside the caller's transaction ends the bootstrap.
    """

    # Read first, then act — the shape this module already uses for a statement whose success depends on
    # catalog state (the ``identity_users`` classification above refuses to run when the columns it needs may
    # not exist). The caller owns the surrounding transaction, and on Postgres a statement that raises inside
    # it aborts everything after it, the ledger insert included: a deployed database creates
    # ``p6_project_website`` from ``_SITE_DDL``, which already carries these three columns, so a plain ALTER
    # reports ``duplicate_column`` here and takes the whole bootstrap down with ``InFailedSqlTransaction``.
    # A column that exists is skipped as a statement that never runs; a column that is missing is added.
    columns = {
        str(row[0])
        for row in connection.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'p6_project_website'"
        ).fetchall()
    }
    for column, default in (
        ("include_graphics", "INTEGER NOT NULL DEFAULT 0"),
        ("activity_layouts_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("tracking_layouts_json", "TEXT NOT NULL DEFAULT '[]'"),
    ):
        if column in columns:
            continue
        connection.execute(f"ALTER TABLE p6_project_website ADD COLUMN {column} {default}")


def _initialize_website_report_columns(connection: Any) -> None:
    """Give the publication row the Reports tab of Tools ▸ Publish ▸ Project Web Site.

    G57535-02 ch. 10 printed p. 3 of 5 continues the publication procedure one step past Graphics —
    "Click the Reports tab and specify which reports to include in the Web site" — and the section
    "Publish reports on a Project Website" (:22872) marks that checkbox (:22878) and assigns report
    names (:22879-22880) before its step 7 states "The reports are added to the project Web site's HTML
    folder." (:22892-22894, printed p. 4 of 5), and ch. 14 printed
    p. 129 of 187 (:34716-34718) documents the two controls as "Include in project web site: Mark to
    include reports on the project Web site." and "Report Name: Specify the reports you want to
    include on the project Web site." Two columns, additive and idempotent, in the shape step 71
    established: read ``information_schema.columns`` and skip what exists, because a fresh deployment
    creates ``p6_project_website`` from ``_SITE_DDL`` — which already carries them — and an ALTER that
    raises inside the caller's transaction would abort the rest of the bootstrap.
    """

    columns = {
        str(row[0])
        for row in connection.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'p6_project_website'"
        ).fetchall()
    }
    for column, default in (
        ("include_reports", "INTEGER NOT NULL DEFAULT 0"),
        ("report_ids_json", "TEXT NOT NULL DEFAULT '[]'"),
    ):
        if column in columns:
            continue
        connection.execute(f"ALTER TABLE p6_project_website ADD COLUMN {column} {default}")


def _initialize_website_scheme_elements(connection: Any) -> None:
    """Give the stored scheme the per-element settings of the Web Site Display Properties dialog.

    G57535-02 ch. 10 "Customize a Project Website" walks the operator through editing one element at a
    time and keeping the result ("Click Save As to save the modified scheme. Use the existing scheme name
    to replace the old scheme with the modified one", printed p.4 of 5, :22906-22908), and ch. 14 printed
    p.167 of 187 (:36582-36589) and printed p.97 of 187 (:33041-33049) print the fields per element. An
    edit that survives Save As but not a reload is not a saved scheme, so the settings live beside the
    splash text and colours the Save As path already stores. One TEXT column holding the element map,
    additive and idempotent in the shape step 72 established: read ``information_schema.columns`` and skip
    what exists, because a fresh deployment builds the table from ``_SCHEME_DDL`` - which already carries
    it - and an ALTER that raises inside the caller's transaction would abort the rest of the bootstrap. A
    row written before this step loads with no element styles, which is exactly what it meant then.
    """

    columns = {
        str(row[0])
        for row in connection.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'p6_project_website_scheme'"
        ).fetchall()
    }
    if "elements_json" in columns:
        return
    connection.execute(
        "ALTER TABLE p6_project_website_scheme ADD COLUMN elements_json TEXT NOT NULL DEFAULT '{}'"
    )


def _initialize_identity_self_registered_column(connection: Any) -> None:
    """Give a deployed database the ``self_registered`` column the creation rule reads.

    ``POST /api/signup`` is the only flow that creates an account for a person who
    arrives with no organization: it mints the user id and a personal tenant itself
    (``IdentityService.register``), and it records the least-privilege ``viewer``
    profile because that is what makes the personal space readable. The account-type
    decision in ``docs/audits/ACCOUNT_TYPES_PROJECT_COLLABORATION_2026-12-08.md``
    says such an account owns its personal space and may create its own project,
    while G57535-02 ch.12 printed p.25 of 49 and ch.8 printed pp.1-3 of 21 keep the
    "Add Projects" privilege as the answer for an account an administrator set up.
    Those two readings only separate if the provenance of the account is stored, so
    ``SQLiteIdentityStore.create_registered_user`` and
    ``PostgresIdentityStore.create_registered_user`` write the column and
    ``AuthorizationContext.personal_space`` reads it.

    Shape: additive and idempotent, column-for-column with
    ``PostgresIdentityStore.initialize()``, because ``apply_migrations`` never
    replays a recorded version and a deployed database that lacks the column would
    otherwise make every identity read raise. Nothing is dropped and no row that
    cannot be proven is touched.

    The backfill is narrow on purpose. A historical row is marked only when it
    carries the three facts that no other writer of ``identity_users`` produces
    together: the synthetic ``@accounts.cubi.invalid`` address that
    ``create_registered_user`` derives from the login name, a bare canonical
    uuid4 user id -- ``global_administration.py:558`` and ``user_directory.py:872``
    both mint a ``usr-`` prefixed id instead -- and a stored ``pro_user`` account
    type, which ``global_administration.py:371`` leaves at its column default. The
    ``user_directory`` writer does stamp ``pro_user`` and may use the synthetic
    address (``user_directory.py:582,875``), so the id shape is what keeps an
    administrator-provisioned row out; the account type is written to fail the same
    way for a row whose id shape was ever changed. A row that does not match keeps
    ``false`` and stays judged by its assigned profile, which is the pre-existing
    behavior; guessing provenance would hand out a creation right the operator never
    granted.
    """

    if not _table_present(connection, "identity_users"):
        return
    connection.execute(
        "ALTER TABLE identity_users ADD COLUMN IF NOT EXISTS self_registered "
        "BOOLEAN NOT NULL DEFAULT FALSE"
    )
    connection.execute(
        """
        UPDATE identity_users SET self_registered = TRUE
        WHERE NOT self_registered
          AND lower(email) LIKE '%@accounts.cubi.invalid'
          AND user_id ~ '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
          AND roles_json = '["viewer"]'
          AND account_type = 'pro_user'
        """
    )


def _initialize_portfolio_selection_table(connection: Any) -> None:
    """Give a deployed database the table that remembers a session's current portfolio.

    ``File > Select Project Portfolio`` (ENG-KEY-K013, G57535-02 pages.txt:2062, printed
    p. 14 of 93 -- the "Alt-F, L" row of the hot-key table -- and the action-toolbar row at
    :2853-2862, printed p. 28 of 93: "Opens the Select a Portfolio") narrows the project list
    to one portfolio, and the choice    is a persisted session preference: ``GET /api/session/portfolio`` reports
    ``persisted=false`` and ``PUT`` answers ``PORTFOLIO_STORE_UNAVAILABLE`` when there is no
    store behind it. The composition used to recognise only a SQLite connection there, so on
    the hosted PostgreSQL engine the command could list portfolios and never open one; this step
    creates the relation the PostgreSQL store now binds to, delegating to
    ``PostgresPortfolioSelectionStore.initialize_schema()`` the way step 73 delegates the MCP
    project selection.

    ``initialize_schema`` and not ``initialize`` is the load-bearing half: ``_step_scope`` runs
    this body inside a transaction the boot owns, and a ``commit()`` from inside it is a
    ``ProgrammingError`` that takes the whole step down - the CB-15 shape step 63 documents. The
    table keys on ``session_id`` alone, so it holds no tenant column, but a row still says which
    project set an account was looking at, so it receives the step-16 direct-API lock.
    """

    from ..portfolio_selection_persistence import PostgresPortfolioSelectionStore

    PostgresPortfolioSelectionStore(connection).initialize_schema()
    _harden_tables(connection, ("portfolio_selection",))


def _initialize_scenario_registers(connection: Any) -> None:
    """Give a deployed database the three relations the Scenario windows read and write.

    ``Compare Projects`` and the Scenario merge journal hold their state in
    ``scenario_reflection`` / ``scenario_run`` / ``scenario_merge``. ``PostgresScenarioRepository``
    has always been the dialect twin of ``SQLiteScenarioRepository``, but no step created its
    relations, so composition refused to mount the family on the hosted engine (``compose_`` +
    ``comparisons`` answered ``None`` and the namespace 404'd) rather than mounting a store whose
    first query would fail on a missing relation.

    ``initialize()`` here is the repository's own schema text and issues no commit -- its docstring
    says the caller owns PostgreSQL transactions -- so it is safe inside ``_step_scope``, the same
    way step 63 delegates to ``PostgresProjectCheckerRunStore``. A scenario row names the project a
    reflection was cut from and the run that produced a difference or a merge, so all three
    relations receive the step-16 direct-API lock.
    """

    from ..scenario_repository import PostgresScenarioRepository

    PostgresScenarioRepository(connection).initialize()
    _harden_tables(connection, ("scenario_reflection", "scenario_run", "scenario_merge"))


def _initialize_apply_actuals_registers(connection: Any) -> None:
    """Give a deployed database the register ``Apply Actuals`` records its runs in.

    ``apply_actuals_runs`` and ``apply_actuals_periods`` hold the plan a run applied and the periods
    it touched, hashed so a witness can dispute a row. ``PostgresApplyActualsRunStore`` was already
    the dialect twin of the SQLite store; the relations were what a deployed database lacked, so
    composition left the family unmounted on the hosted engine.

    ``initialize()`` runs the store's own portable SQL and commits nothing, so it belongs inside
    ``_step_scope``. Both relations carry the actor, the data date and the applied amounts, so both
    receive the step-16 direct-API lock.
    """

    from ..apply_actuals_persistence import PostgresApplyActualsRunStore

    PostgresApplyActualsRunStore(connection).initialize()
    _harden_tables(connection, ("apply_actuals_runs", "apply_actuals_periods"))


def _initialize_update_progress_register(connection: Any) -> None:
    """Give a deployed database the register ``Update Progress`` records its runs in.

    ``update_progress_runs`` is append-only and hashed: one row per Apply holding the plan the
    dialog showed, the activity ids it wrote, the progress-event ids those writes produced, and the
    hash that ties them together. The register had one implementation, ``SQLiteUpdateProgressRunStore``,
    so on the hosted engine composition built no service at all and the window's Apply could not
    record what it did.

    ``initialize_schema()`` rather than ``initialize()`` is the load-bearing half here: this store's
    ``initialize()`` commits for callers that own their connection, and a commit from inside
    ``_step_scope`` is the CB-15 failure shape step 63 documents. The row names the actor and the
    project it changed, so the relation receives the step-16 direct-API lock.
    """

    from ..update_progress_persistence import PostgresUpdateProgressRunStore

    PostgresUpdateProgressRunStore(connection).initialize_schema()
    _harden_tables(connection, ("update_progress_runs",))

def _initialize_status_update_register(connection: Any) -> None:
    """Give a deployed database the register ``Tools > Approvals > Status Updates`` writes to.

    Ch.14 makes the review queue a durable object rather than a screen state: "You can select one
    or more cards to approve, reject, hold, or override the status update", and every card carries
    its Submitted, Held and Rejected dates, its reviewers and its changed fields (G57535-02
    "Page 169 of 187", "Page 170 of 187"). Only the SQLite register creates its tables inside
    ``__init__``, so a deployed runtime had nowhere to keep a submitted update across a reload and
    a reviewer would have been approving work no longer recorded; this step delegates to
    ``PostgresStatusUpdateRegister.initialize()`` the way step 65 delegates the estimation register.

    A status update carries the submitter's own numbers, the reviewer's rejection reasons, and the
    Discussion thread that is "saved with the status update", so all three relations receive the
    step-16 direct-API lock.
    """

    from ..status_update_persistence import PostgresStatusUpdateRegister

    PostgresStatusUpdateRegister(connection).initialize()
    _harden_tables(
        connection,
        ("status_update_record", "status_update_review", "status_update_discussion"),
    )


def _initialize_top_down_estimation_register(connection: Any) -> None:
    """Give a deployed database the register ``Tools > Top Down Estimation`` writes to.

    Ch.11 requires two durable inputs the deployed schema did not have: the estimation
    weights ("To perform top-down estimations, you must first assign estimation weights to
    WBS elements and activities", printed "Page 27 of 31") and the saved estimate that
    "Save As" and "History" read back (printed "Page 28 of 31" and "Page 177 of 187"). Only
    the SQLite register creates its tables inside ``__init__``, so a deployed runtime had no
    place to keep either and the dialog could not survive a reload; this step delegates to
    ``PostgresTopDownEstimationRegister.initialize()`` the way step 61 delegates the
    change-claim register.

    A weight is a commercial-grade planning input and a saved estimate carries its
    assumptions and notes, so both relations receive the step-16 direct-API lock.
    """

    from ..top_down_estimation_persistence import PostgresTopDownEstimationRegister

    PostgresTopDownEstimationRegister(connection).initialize()
    _harden_tables(
        connection, ("top_down_estimation_weight", "top_down_estimation_record")
    )


def _initialize_drift_settlement_register(connection: Any) -> None:
    """Give a deployed database somewhere to record that a drift finding has been looked at.

    Production has been answering the same entry for days. Step 5 `project-lifecycle` sits in
    ``drift.revision`` with ``recorded_revision`` 1 against ``registry_revision`` 2 and ``recorded_checksum``
    ``fd930754ba53`` matching ``_step_checksum_at(step, 1)``, which is the benign shape: the step was not
    renamed or rewritten, an additive change rode onto it. The boot proves that and then reports the finding
    on every single start, because ``step_revision`` is written only in the INSERT and nothing anywhere
    updates it -- so the entry is permanent by construction, and four separate readiness reads today say so
    (07:20:15Z, 14:04:15Z, 14:48:22Z, 16:20:30Z). Row 66 made that permanent entry name its objects, and the
    live answer came back ``manifest_unrecorded`` with ``manifest_rows`` 2: correct, and now the reader has
    two unanswerable questions beside it. Is this finding the old one everybody gave up on, or a step that
    was bumped yesterday? And has anybody looked at it? Nothing in the served body can say, because there is
    nowhere to say it.

    This step puts that nowhere somewhere: one row per (version, kind) an operator has examined, bound to the
    exact registry revision and checksum the acknowledgement was made against. Binding is what keeps the
    mechanism honest -- a registry that moves again stops matching the stored row, and the finding reappears
    unaccompanied rather than being silenced forever. Nothing here edits the ledger, and nothing here decides
    a status: the buckets keep every entry they hold today, so ``CUBI_SCHEMA_DRIFT_POLICY=fail`` still fails
    on a settled finding exactly as it did before. A settlement is an annotation a witness can read, not a
    way to make a finding disappear.

    The table names who acknowledged and when, so it receives the step-16 direct-API lock every later table
    gets, and ``settled_by`` is validated on the way in and gated on the way out: the readiness route that
    echoes these rows is unauthenticated, and a free-text column would otherwise be a channel onto it.
    """

    connection.execute(
        f"""CREATE TABLE IF NOT EXISTS {SETTLEMENT_TABLE} (
            version INTEGER NOT NULL,
            kind TEXT NOT NULL,
            recorded_revision INTEGER,
            registry_revision INTEGER,
            registry_checksum TEXT,
            settled_by TEXT NOT NULL,
            settled_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            note TEXT,
            PRIMARY KEY (version, kind)
        )"""
    )
    _harden_tables(connection, (SETTLEMENT_TABLE,))


def _initialize_constraint_register(connection: Any) -> None:
    """Give a deployed database the table the activity Constraints section writes to.

    ``apps/web/src/workspace-constraints.ts`` posts to ``/api/projects/<id>/p6/constraints`` and
    ``P6ConstraintAPI`` keeps those rows in ``constraint_master``. The relation only existed where
    the SQLite repository creates it, so a hosted project could not hold a single constraint: the
    dialog showed an empty table because there was no table to read, and mounting the repository
    without this step would have turned that empty read into a failed one.

    ``initialize()`` is DDL-only, which is why the step calls it directly and why it must not
    commit -- a commit inside ``_step_scope`` is the CB-15 failure shape step 63 documents. A row
    names the tenant, the project, the activity and the date pinned to it, so the relation
    receives the step-16 direct-API lock every later table gets.
    """

    from ..constraint_master_repository import PostgresConstraintMasterRepository

    PostgresConstraintMasterRepository(connection).initialize()
    _harden_tables(connection, ("constraint_master",))


PRODUCTION_STEPS: tuple[MigrationStep, ...] = (
    MigrationStep(1, "identity", 1, _initialize_identity),
    MigrationStep(2, "global-administration", 1, _initialize_global_administration),
    MigrationStep(3, "enterprise-tasks", 1, _initialize_enterprise_tasks),
    MigrationStep(
        4, "enterprise-organization-access", 1,
        _initialize_enterprise_organization_access,
    ),
    MigrationStep(5, "project-lifecycle", 2, _initialize_project_lifecycle),
    MigrationStep(6, "engineering-masters", 1, _initialize_engineering_masters),
    MigrationStep(7, "presentation", 1, _initialize_presentation),
    MigrationStep(8, "scheduling-state", 1, _initialize_scheduling_state),
    MigrationStep(9, "risk-register", 1, _initialize_risk),
    MigrationStep(10, "forms-library", 1, _initialize_forms),
    MigrationStep(11, "knowledge-assistant", 1, _initialize_knowledge),
    MigrationStep(12, "ai-action-runtime", 1, _initialize_ai_actions),
    MigrationStep(13, "username-identity-and-password-reset", 1, _initialize_username_identity),
    MigrationStep(14, "reference-engineering", 1, _initialize_reference_engineering),
    MigrationStep(15, "reference-enterprise", 1, _initialize_reference_enterprise),
    MigrationStep(16, "post-reference-state-and-data-api-hardening", 1, _harden_public_data_api),
    MigrationStep(17, "threshold-register", 1, _initialize_thresholds),
    MigrationStep(18, "resource-spread-buckets", 1, _initialize_resource_spread),
    MigrationStep(19, "activity-progress-history", 1, _initialize_activity_progress),
    MigrationStep(20, "scheduling-jobs", 1, _initialize_scheduling_jobs),
    MigrationStep(21, "report-register-and-schedules", 1, _initialize_reports),
    MigrationStep(22, "project-closeout", 1, _initialize_project_closeout),
    MigrationStep(23, "activity-operations", 1, _initialize_activity_operations),
    MigrationStep(24, "cost-expense-register", 1, _initialize_cost_expense_register),
    MigrationStep(25, "cost-account-register", 1, _initialize_cost_account_register),
    MigrationStep(26, "p6-formula-columns", 1, _initialize_formula_columns),
    MigrationStep(
        27, "project-administration", 1, _initialize_project_administration
    ),
    MigrationStep(28, "project-documents", 1, _initialize_documents),
    MigrationStep(29, "project-exchange", 1, _initialize_exchange),
    MigrationStep(30, "central-audit-register", 1, _initialize_central_audit),
    MigrationStep(31, "security-profiles", 1, _initialize_security_profiles),
    MigrationStep(
        32,
        "project-administration-categories",
        1,
        _initialize_administration_categories,
    ),
    MigrationStep(33, "user-directory", 1, _initialize_user_directory),
    MigrationStep(
        34,
        "project-administration-currencies",
        1,
        _initialize_administration_currencies,
    ),
    MigrationStep(
        35,
        "project-administration-financial-periods",
        1,
        _initialize_financial_period_calendars,
    ),
    MigrationStep(
        36,
        "project-administration-consent-notices",
        1,
        _initialize_consent_notices,
    ),
    MigrationStep(
        37,
        "project-administration-general-options",
        1,
        _initialize_general_options,
    ),
    MigrationStep(
        38,
        "project-administration-document-security",
        1,
        _initialize_document_security,
    ),
    MigrationStep(
        39,
        "project-administration-exception-sites",
        1,
        _initialize_exception_sites,
    ),
    MigrationStep(
        40,
        "project-administration-password-policy-default",
        1,
        _set_password_policy_default,
    ),
    MigrationStep(
        41,
        "project-administration-online-help",
        1,
        _initialize_online_help,
    ),
    MigrationStep(
        42,
        "project-administration-industry-type",
        1,
        _initialize_industry_type,
    ),
    MigrationStep(
        43,
        "report-groups-and-batches",
        1,
        _initialize_report_organizations,
    ),
    MigrationStep(
        44,
        "account-types-and-project-collaboration",
        1,
        _apply_account_types_and_collaboration,
    ),
    MigrationStep(45, "universal-ai-gateway-registry", 1, _initialize_ai_gateway),
    MigrationStep(46, "baseline-registers", 1, _initialize_baseline_registers),
    MigrationStep(
        47,
        "identity-account-type-columns",
        1,
        _initialize_identity_account_columns,
    ),
    MigrationStep(48, "global-change-registers", 1, _initialize_global_change_registers),
    MigrationStep(49, "tracking-layout-register", 1, _initialize_tracking_layout_register),
    MigrationStep(50, "leveling-log-register", 1, _initialize_leveling_log_register),
    MigrationStep(
        51,
        "oauth-authorization-server",
        1,
        _initialize_oauth_authorization_server,
    ),
    MigrationStep(
        52,
        "ai-action-idempotency-column",
        1,
        _initialize_ai_action_idempotency_column,
    ),
    MigrationStep(
        53,
        "external-application-dictionary",
        1,
        _initialize_external_application_dictionary,
    ),
    MigrationStep(
        54,
        "ai-coaching-session-store",
        1,
        _initialize_coaching_session_store,
    ),
    MigrationStep(
        55,
        "summarize-store-registers",
        1,
        _initialize_summarize_store_registers,
    ),
    MigrationStep(
        56,
        "project-administration-summarize-periods",
        1,
        _initialize_summarize_periods,
    ),
    MigrationStep(57, "project-summary-register", 1, _initialize_summary_register),
    MigrationStep(
        58,
        "baseline-current-project-source",
        1,
        _initialize_baseline_current_project_source,
    ),
    MigrationStep(
        59,
        "summary-baseline-register",
        1,
        _initialize_summary_baseline_register,
    ),
    MigrationStep(
        60,
        "field-operation-register",
        1,
        _initialize_field_operation_register,
    ),
    MigrationStep(
        61,
        "change-claim-register",
        1,
        _initialize_change_claim_register,
    ),
    MigrationStep(
        62,
        "procurement-register",
        1,
        _initialize_procurement_register,
    ),
    MigrationStep(
        63,
        "project-checker-register",
        1,
        _initialize_project_checker_register,
    ),
    MigrationStep(
        64,
        "drift-settlement-register",
        1,
        _initialize_drift_settlement_register,
    ),
    MigrationStep(
        65,
        "top-down-estimation-register",
        1,
        _initialize_top_down_estimation_register,
    ),
    MigrationStep(
        66,
        "status-update-register",
        1,
        _initialize_status_update_register,
    ),
    MigrationStep(
        67,
        "job-service-register",
        1,
        _initialize_job_service_register,
    ),
    MigrationStep(
        68,
        "project-website-publisher",
        1,
        _initialize_project_website_register,
    ),
    MigrationStep(
        69,
        "admin-earned-value-defaults",
        1,
        _initialize_earned_value_defaults,
    ),
    MigrationStep(
        70,
        "notebook-note-store",
        1,
        _initialize_notebook_notes,
    ),
    MigrationStep(
        71,
        "project-website-graphics-columns",
        1,
        _initialize_website_graphics_columns,
    ),
    MigrationStep(
        72,
        "project-website-report-columns",
        1,
        _initialize_website_report_columns,
    ),
    MigrationStep(
        73,
        "mcp-project-selection-register",
        1,
        _initialize_mcp_project_selection,
    ),
    MigrationStep(
        74,
        "project-website-scheme-elements",
        1,
        _initialize_website_scheme_elements,
    ),
    MigrationStep(
        75,
        "identity-self-registered-account",
        1,
        _initialize_identity_self_registered_column,
    ),
    MigrationStep(
        76,
        "ai-usage-ledger",
        1,
        _initialize_ai_usage_ledger,
    ),
    MigrationStep(
        77,
        "ai-credit-pricing",
        1,
        _initialize_ai_credit_pricing,
    ),
    MigrationStep(
        78,
        "ai-credit-settlement",
        1,
        _initialize_ai_credit_settlement,
    ),
    MigrationStep(
        79,
        "ai-credit-sharing",
        1,
        _initialize_ai_credit_sharing,
    ),
    MigrationStep(
        80,
        "portfolio-selection-session-table",
        1,
        _initialize_portfolio_selection_table,
    ),
    MigrationStep(
        81,
        "scenario-reflection-registers",
        1,
        _initialize_scenario_registers,
    ),
    MigrationStep(
        82,
        "apply-actuals-registers",
        1,
        _initialize_apply_actuals_registers,
    ),
    MigrationStep(
        83,
        "update-progress-register",
        1,
        _initialize_update_progress_register,
    ),
    MigrationStep(
        84,
        "constraint-register",
        1,
        _initialize_constraint_register,
    ),
    MigrationStep(
        85,
        "resource-assignment-progress-columns",
        1,
        _initialize_resource_assignment_progress_columns,
    ),
    MigrationStep(
        86,
        "expense-register-cost-columns",
        1,
        _initialize_expense_register_cost_columns,
    ),
)


# -- structural fingerprint ----------------------------------------------
_FINGERPRINT_QUERY = (
    "SELECT table_name, column_name, data_type, is_nullable, "
    "COALESCE(column_default, '') "
    "FROM information_schema.columns WHERE table_schema = current_schema() "
    "ORDER BY table_name, ordinal_position"
)


def schema_structure(connection: Any) -> tuple[str, int, dict[str, str]]:
    """Return ``(sha256, table_count, per_table_digest)`` for the current schema.

    One read of ``information_schema.columns`` produces all three: the whole-schema hash the
    ledger stamps, and - new here - a digest per table. The per-table map exists because the hash
    alone cannot answer the only question an operator asks when ``drift.structural`` is non-empty,
    which is *which objects* moved. A row of the fingerprint is ``table.column:data_type:
    nullable:default``, so a table's digest changes if and only if one of its columns' shape
    changes, and a table appearing or disappearing changes the key set.

    Only the CUBI application owns the ``public`` schema of the reference database; Supabase
    system schemas live elsewhere, so the fingerprint covers every table the runtime can read or
    write.
    """

    rows = connection.execute(_FINGERPRINT_QUERY).fetchall()
    digest = hashlib.sha256()
    tables: dict[str, list[str]] = {}
    for row in rows:
        table, column, data_type, nullable, default = row[0], row[1], row[2], row[3], row[4]
        table = str(table)
        tables.setdefault(table, []).append(f"{column}:{data_type}:{nullable}:{default}")
        digest.update(f"{table}.{column}:{data_type}:{nullable}:{default}\n".encode("utf-8"))
    per_table = {
        table: hashlib.sha256("\n".join(columns).encode("utf-8")).hexdigest()[:16]
        for table, columns in tables.items()
    }
    return digest.hexdigest(), len(tables), per_table


def schema_fingerprint(connection: Any) -> tuple[str, int]:
    """The public two-value form of :func:`schema_structure`.

    Kept as its own function because every existing caller unpacks exactly this pair - the
    readiness body and the migration harnesses - and the per-table map is only needed where a
    divergence has to be explained.
    """

    schema_hash, table_count, _ = schema_structure(connection)
    return schema_hash, table_count


def _manifest_text(digests: Mapping[str, str]) -> str:
    """The ledger's storage form of a per-table digest map: sorted, compact, decode-tolerant."""

    return json.dumps(digests, sort_keys=True, separators=(",", ":"))


def _manifest_rows(raw: Any) -> dict[str, str] | None:
    """Decode a stored manifest, treating anything unreadable as simply not recorded.

    A ledger row written before the column existed holds NULL, and a truncated value from a
    half-applied manual edit must not turn a boot into an exception; both mean the same thing to
    the caller - the divergence will be reported without object names.
    """

    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or not data:
        return None
    return {str(table): str(digest) for table, digest in data.items()}


def _ledger_structure_manifest(connection: Any, version: int | None) -> dict[str, str] | None:
    """The per-table map recorded against one ledger row, or ``None``.

    Its own read, in the shape ``_ledger_body_hashes`` established: the five-column identity read
    that every harness and caller answers has to stay exactly that shape.
    """

    if version is None:
        return None
    row = connection.execute(
        f"SELECT structure_manifest FROM {LEDGER_TABLE} WHERE version=%s", (version,)
    ).fetchone()
    if row is None or len(row) < 1:
        return None
    return _manifest_rows(row[0])


def _structure_difference(
    previous: Mapping[str, str] | None, current: Mapping[str, str]
) -> dict[str, object]:
    """Name the objects that moved between a recorded manifest and the live schema."""

    if not previous:
        return {"status": "manifest_unrecorded", "added": [], "removed": [], "changed": []}
    added = sorted(table for table in current if table not in previous)
    removed = sorted(table for table in previous if table not in current)
    changed = sorted(
        table for table, digest in current.items() if table in previous and previous[table] != digest
    )
    return {"status": "named", "added": added, "removed": removed, "changed": changed}


def _ensure_ledger(connection: Any) -> None:
    connection.execute(
        f"""CREATE TABLE IF NOT EXISTS {LEDGER_TABLE} (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            checksum TEXT NOT NULL,
            step_revision INTEGER NOT NULL,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            duration_ms INTEGER NOT NULL DEFAULT 0,
            runtime_version INTEGER NOT NULL,
            structure_hash TEXT,
            body_hash TEXT,
            structure_manifest TEXT
        )"""
    )
    # A database whose ledger predates the revision column cannot be widened by the
    # CREATE above, which is a no-op once the table exists, so the read below would
    # raise UndefinedColumn on exactly the deployed databases this code has to boot.
    # Both columns are added idempotently and NULLable: NOT NULL cannot be applied to
    # a table that already holds rows, and a row written before the column existed
    # legitimately has no revision — such a row is never revision-explained.
    connection.execute(
        f"ALTER TABLE {LEDGER_TABLE} ADD COLUMN IF NOT EXISTS structure_hash TEXT"
    )
    connection.execute(
        f"ALTER TABLE {LEDGER_TABLE} ADD COLUMN IF NOT EXISTS step_revision INTEGER"
    )
    connection.execute(
        f"ALTER TABLE {LEDGER_TABLE} ADD COLUMN IF NOT EXISTS body_hash TEXT"
    )
    # The per-table digests that explain a structural finding. NULLable and added idempotently
    # for the same reason as the three above: a ledger that predates the column must still boot,
    # and a row written before it existed legitimately has no manifest to offer.
    connection.execute(
        f"ALTER TABLE {LEDGER_TABLE} ADD COLUMN IF NOT EXISTS structure_manifest TEXT"
    )


def _ledger_rows(connection: Any) -> list[_LedgerRow]:
    rows = connection.execute(
        f"SELECT version, name, checksum, structure_hash, step_revision "
        f"FROM {LEDGER_TABLE} ORDER BY version"
    ).fetchall()
    return [
        _LedgerRow(
            int(row[0]),
            str(row[1]),
            str(row[2]),
            None if row[3] is None else str(row[3]),
            None if row[4] is None else int(row[4]),
        )
        for row in rows
    ]


def _ledger_body_hashes(connection: Any) -> dict[int, str | None]:
    """What each recorded version's body hashed to when it ran.

    Kept as its own read so the five-column identity read above stays exactly the
    shape its callers and test harnesses answer; a row without a hash simply maps
    to ``None``, which ``apply_migrations`` reports as a baseline to record.
    """

    rows = connection.execute(
        f"SELECT version, body_hash FROM {LEDGER_TABLE} ORDER BY version"
    ).fetchall()
    return {int(row[0]): (None if row[1] is None else str(row[1])) for row in rows}


# The four diagnostic fields that name an object rather than describe a problem. ``context``,
# ``message_detail``, ``internal_query`` and ``statement_position`` are deliberately absent: they
# carry query text and server paths, which belong in a runtime log and not on an open route.
_FAILURE_DIAGNOSTIC_FIELDS: tuple[tuple[str, str], ...] = (
    ("column", "column_name"),
    ("relation", "table_name"),
    ("constraint", "constraint_name"),
    ("type", "datatype_name"),
)

# Postgres names an absent table, view or index under the generic word ``relation``, and older
# servers fill no diagnostic field at all for 42P01, so the message is scanned for the same four
# phrases. Only the quoted identifier is kept, and only if it is a plain folded name.
_FAILURE_MESSAGE_FIELDS = re.compile(
    r'\b(?P<kind>column|relation|constraint|type)\s+"(?P<name>[a-z_][a-z0-9_]{0,62})"'
    r'(?:\s+(?:of|on|for)\s+relation\s+"(?P<relation>[a-z_][a-z0-9_]{0,62})")?'
)

_FAILURE_COLUMNS_QUERY = (
    "SELECT table_name, column_name FROM information_schema.columns "
    "WHERE table_schema = current_schema() AND table_name = ANY(%s) "
    "ORDER BY table_name, ordinal_position"
)


def _diag_objects(exc: BaseException) -> list[dict[str, object]]:
    """The objects a psycopg error names in its structured fields.

    ``diag`` is a psycopg property that reads the server's error report, so it is absent on every
    other exception shape and can fail on a half-built one; both mean the same thing here - the
    error told us nothing it was willing to name.
    """

    try:
        diag = exc.diag
    except Exception:
        return []
    if diag is None:
        return []
    relation = ""
    try:
        relation = _plain_identifier(getattr(diag, "table_name", None))
    except Exception:
        relation = ""
    entries: list[dict[str, object]] = []
    for kind, attribute in _FAILURE_DIAGNOSTIC_FIELDS:
        try:
            name = _plain_identifier(getattr(diag, attribute, None))
        except Exception:
            continue
        if not name:
            continue
        entries.append(
            {
                "kind": kind,
                "name": name,
                "relation": name if kind == "relation" else relation,
            }
        )
    return entries


def _message_objects(text: str) -> list[dict[str, object]]:
    """The same four kinds, recovered from the message when the server sent no fields.

    A phrase match is the only way in: the surrounding word has to say ``column``, ``relation``,
    ``constraint`` or ``type`` immediately before a plain quoted name, so a host, a port or a role
    in the sentence around it has no way to be read as an object.
    """

    entries: list[dict[str, object]] = []
    for match in _FAILURE_MESSAGE_FIELDS.finditer(text):
        kind = match.group("kind")
        name = match.group("name")
        if kind == "relation":
            entries.append({"kind": "relation", "name": name, "relation": name})
        else:
            entries.append(
                {"kind": kind, "name": name, "relation": match.group("relation") or ""}
            )
    return entries


def _failure_objects(
    exc: BaseException, *, cap: int = FAILURE_OBJECT_CAP
) -> tuple[list[dict[str, object]], bool]:
    """What the failing statement complained about, fields before message, capped and deduped.

    A column or constraint that arrived with a relation is followed by that relation as its own
    finding: ``present: false`` on a column does not say whether the table above it survived, and
    the two readings lead an operator to different repairs.
    """

    entries = _diag_objects(exc)
    if not entries:
        try:
            text = str(exc)
        except Exception:
            text = ""
        entries = _message_objects(text)
    seen: set[tuple[str, str, str]] = set()
    ordered: list[dict[str, object]] = []

    def keep(entry: dict[str, object]) -> None:
        key = (str(entry["kind"]), str(entry["name"]), str(entry["relation"]))
        if key in seen:
            return
        seen.add(key)
        ordered.append(entry)

    for entry in entries:
        keep(entry)
        relation = str(entry["relation"])
        if relation and entry["kind"] != "relation":
            keep({"kind": "relation", "name": relation, "relation": relation})
    return ordered[:cap], len(ordered) > cap


def _live_relations(connection: Any, relations: Iterable[str]) -> dict[str, set[str]]:
    """The columns that exist right now for exactly the named relations.

    A relation appears in the result if and only if the catalog holds it, which is the presence
    answer for a relation name; its column names are the presence answer for a column name. A
    relation that does not exist contributes no rows, so one read covers both cases.
    """

    rows = connection.execute(_FAILURE_COLUMNS_QUERY, (sorted(relations),)).fetchall()
    found: dict[str, set[str]] = {}
    for row in rows:
        found.setdefault(str(row[0]), set()).add(str(row[1]))
    return found


def _ledger_manifests(connection: Any) -> dict[int, dict[str, str]]:
    """Every recorded per-table map, by version - the only provenance the ledger can offer.

    Rows written before the column existed, and rows whose step failed before the map was stamped,
    simply do not appear. That is the difference between ``recorded_by: null`` meaning "no step
    ever recorded this relation" and meaning "nothing has been recorded yet", and the caller reads
    it off ``manifest_rows`` beside the names.
    """

    rows = connection.execute(
        f"SELECT version, structure_manifest FROM {LEDGER_TABLE} ORDER BY version"
    ).fetchall()
    found: dict[int, dict[str, str]] = {}
    for row in rows:
        manifest = _manifest_rows(row[1])
        if manifest:
            found[int(row[0])] = manifest
    return found


def _object_present(entry: Mapping[str, object], live: Mapping[str, set[str]]) -> bool | None:
    """Whether the named object is in the schema now, or ``None`` when no read can say.

    Constraints and types have no inventory here: ``information_schema.columns`` answers tables,
    views and their columns, and guessing from anything else would report a verdict the reader
    cannot tell apart from a measurement.
    """

    kind = str(entry["kind"])
    relation = str(entry["relation"])
    if kind == "relation":
        return relation in live
    if kind == "column":
        if not relation:
            return None
        if relation not in live:
            return False
        return str(entry["name"]) in live[relation]
    return None


def _failure_facts(connection: Any, exc: BaseException, *, cap: int = FAILURE_OBJECT_CAP) -> dict[str, object]:
    """Turn one caught step exception into the object facts a witness can act on.

    A signature says a step died with ``UndefinedColumn:42703``. It does not say which column, that
    the table above it is there, or which recorded step was supposed to have widened it - and those
    three answers are the difference between "re-run the migration" and "step 12's column is gone
    although the ledger says 12 applied", which is what PR #2439 needed and nobody had.

    Everything here is read after :func:`_step_scope` has rolled the step back, so ``present``
    describes the state the surviving boot actually serves, and it is read only when the error named
    something: a step body that raises an ordinary Python error costs no queries at all.
    """

    entries, more = _failure_objects(exc, cap=cap)
    if not entries:
        return {
            "objects": [],
            "objects_more": False,
            "objects_status": "unqualified",
            "manifest_rows": 0,
        }
    relations = {str(entry["relation"]) for entry in entries if entry["relation"]}
    live: dict[str, set[str]] | None = {} if not relations else None
    if relations:
        try:
            live = _live_relations(connection, relations)
        except Exception:
            live = None
    manifests: dict[int, dict[str, str]] = {}
    try:
        manifests = _ledger_manifests(connection)
    except Exception:
        manifests = {}
    objects: list[dict[str, object]] = []
    for entry in entries:
        relation = str(entry["relation"])
        recorded_by = next(
            (
                version
                for version in sorted(manifests)
                if relation and relation in manifests[version]
            ),
            None,
        )
        objects.append(
            {
                "kind": str(entry["kind"]),
                "name": str(entry["name"]),
                "relation": relation or None,
                "present": None if live is None else _object_present(entry, live),
                "recorded_by": recorded_by,
            }
        )
    return {
        "objects": objects,
        "objects_more": more,
        "objects_status": "unreadable" if live is None else "named",
        "manifest_rows": len(manifests),
    }


def _manifest_span(manifests: Mapping[int, Mapping[str, str]]) -> dict[str, int | None]:
    """How far back attribution can reach: the oldest and newest ledger row that carries a map.

    ``manifest_rows`` alone invites the wrong reading. Production answers ``manifest_rows: 2`` for the step 5
    finding, which sounds like two relations were examined; what it means is that two of sixty-two rows carry
    a ``structure_manifest`` at all, so every step below the oldest of them is unnameable by construction and
    always will be. Beside ``manifest_first`` that number says the thing the reader actually needs: this
    finding sits outside the recorded history, and ``manifest_unrecorded`` is the correct answer rather than
    a shortfall. Both come out of the maps already in memory, so this costs no read.
    """

    if not manifests:
        return {"manifest_first": None, "manifest_last": None}
    return {"manifest_first": min(manifests), "manifest_last": max(manifests)}


def _drift_object_facts(
    manifests: Mapping[int, Mapping[str, str]],
    live: Mapping[str, str],
    version: int,
    *,
    cap: int = DRIFT_OBJECT_CAP,
) -> dict[str, object]:
    """What a drifting step's own ledger record says about the objects around it.

    A body-drift entry names a step and two hashes, which leaves the question an operator actually has
    unanswered: the step's source changed, but did the shape it owns change with it? Everything needed is
    already in memory - that row's ``structure_manifest`` (the schema as recorded when the step applied),
    the maps of the rows below it, and the live per-table digests this boot just took - so this issues no
    query and reads no connection. Three capped lists come out of the comparison:

      ``owned``    relations that appear for the first time in this row's map, which is as close as a
                   ledger of whole-schema snapshots gets to "the objects this step is responsible for";
      ``lost``     relations this row's map holds that the live schema no longer holds;
      ``changed``  relations present on both sides whose per-table digest moved.

    An empty list is a measurement rather than a shrug: it says the recorded map and the live shape agree
    on that set. When the row carries no map - recorded before the column existed, or a step that failed
    before it was stamped - nothing is invented: the status is ``manifest_unrecorded`` and no name list is
    attached beside it.

    Every name passes the plain-identifier gate that qualifies the rest of what this route echoes, and a
    name the gate refuses is counted in ``objects_withheld`` rather than vanishing from the list.
    """

    own = manifests.get(version)
    if not own:
        return {
            "objects_status": "manifest_unrecorded",
            "manifest_rows": len(manifests),
            **_manifest_span(manifests),
        }
    if not live:
        # Comparing a recorded map against an empty live shape would report every recorded relation as
        # lost, which is a verdict about the read rather than about the schema. The digests come from the
        # same ``schema_structure`` call that decides the structural bucket, so an empty map here means
        # the boot saw no columns: the names stay unspoken.
        return {
            "objects_status": "schema_unreadable",
            "manifest_rows": len(manifests),
            "manifest_tables": len(own),
            **_manifest_span(manifests),
        }
    below = [other for lower, other in manifests.items() if lower < version]
    owned = sorted(table for table in own if all(table not in other for other in below))
    lost = sorted(table for table in own if table not in live)
    changed = sorted(
        table for table, digest in own.items() if table in live and live[table] != digest
    )

    # The manifest keys came out of ``information_schema`` in a previous boot, so they are names the
    # database holds rather than names this code chose. The same plain-identifier gate that qualifies a
    # server-supplied failure name qualifies them here, and the refused names are counted - once each, even
    # when the same name fell into two of the three buckets - so an empty list beside a non-zero count reads
    # as a refusal rather than as agreement between the recorded map and the live schema.
    withheld: set[str] = set()

    def keep(names: list[str]) -> tuple[list[str], bool]:
        plain = [name for name in names if _PLAIN_IDENTIFIER.match(name)]
        withheld.update(name for name in names if name not in plain)
        return plain[:cap], len(plain) > cap

    owned_kept, owned_more = keep(owned)
    lost_kept, lost_more = keep(lost)
    changed_kept, changed_more = keep(changed)
    return {
        "objects_status": "named",
        "manifest_rows": len(manifests),
        "manifest_tables": len(own),
        **_manifest_span(manifests),
        "owned": owned_kept,
        "owned_more": owned_more,
        "lost": lost_kept,
        "lost_more": lost_more,
        "changed": changed_kept,
        "changed_more": changed_more,
        "objects_withheld": len(withheld),
    }


def _attribute_drift_steps(
    manifests: Mapping[int, Mapping[str, str]] | None,
    buckets: Iterable[list[dict[str, object]]],
    live: Mapping[str, str],
    *,
    cap: int = DRIFT_OBJECT_CAP,
    budget: int = DRIFT_ATTRIBUTION_CAP,
) -> int:
    """Stamp object facts onto the first ``budget`` entries of each drift bucket, and count what was stamped.

    ``manifests`` being ``None`` means the provenance read itself failed. That is reported per entry as
    ``unreadable`` rather than as a boot with no drift - the same rule the failure attribution of row 65
    follows - and an entry past the budget says ``budget`` so a reader can tell a bounded report apart
    from an attributed one.
    """

    stamped = 0
    for entries in buckets:
        for index, record in enumerate(entries):
            if index >= budget:
                record["objects_status"] = "budget"
                record["manifest_rows"] = len(manifests) if manifests is not None else 0
                continue
            if manifests is None:
                record["objects_status"] = "unreadable"
                record["manifest_rows"] = 0
                stamped += 1
                continue
            record.update(_drift_object_facts(manifests, live, int(record["version"]), cap=cap))
            stamped += 1
    return stamped


_SETTLED_BY = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._@+-]{0,63}\Z")
_TIMESTAMP_HEAD = re.compile(r"\A\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\Z")


def _settlement_stamp(value: Any) -> str:
    """``settled_at`` as a timestamp an unauthenticated body may carry, or ``"unknown"``.

    The column is filled by the server, so what comes back depends on the driver: a datetime in production,
    whatever a fixture chose to store. Anything that does not look like a timestamp is reported as unknown
    rather than echoed, because the alternative is letting a free-text column set the shape of a readiness
    field. The offset is dropped deliberately: the body needs to say when an ack was made, not to be a clock.
    """

    iso = value.isoformat() if hasattr(value, "isoformat") else str(value or "")
    head = iso.replace("T", " ")[:19]
    if _TIMESTAMP_HEAD.match(head):
        return head.replace(" ", "T") + "Z"
    return "unknown"


def _drift_settlements(connection: Any) -> dict[tuple[int, str], dict[str, object]]:
    """Every acknowledgement the register holds, keyed by ``(version, kind)``.

    A database that has not run step 64 raises on this read, and the caller treats that as "nothing has been
    acknowledged anywhere" rather than as a fault: the register arrives under a version, so on the boot that
    applies it there is genuinely no history to show.
    """

    rows = connection.execute(
        f"SELECT version, kind, recorded_revision, registry_revision, registry_checksum, "
        f"settled_by, settled_at FROM {SETTLEMENT_TABLE}"
    ).fetchall()
    found: dict[tuple[int, str], dict[str, object]] = {}
    for row in rows:
        try:
            key = (int(row[0]), str(row[1]))
        except (TypeError, ValueError):
            continue
        found[key] = {
            "recorded_revision": None if row[2] is None else int(row[2]),
            "registry_revision": None if row[3] is None else int(row[3]),
            "registry_checksum": "" if row[4] is None else str(row[4])[:12],
            "settled_by": str(row[5] or ""),
            "settled_at": _settlement_stamp(row[6]),
        }
    return found


def read_schema_catalog(connection: Any, *, cap: int = CATALOG_RELATION_CAP) -> dict[str, object]:
    """Every relation the schema holds or the ledger remembers, and what can be said about each one.

    Row 66 gave a *failing* step its object facts and row 65 gave a *drifting* step its owned, lost and changed
    lists. Neither answers the question a healthy boot leaves open, which is the one this line has carried since
    2026-12-14: ``recorded_hash`` and ``current_hash`` disagree and nothing outside a database session says which
    relations moved. The answers are already stored, in two shapes this module reads anyway - the per-table digest
    map :func:`schema_structure` takes from ``information_schema.columns``, and the ``structure_manifest`` of every
    ledger row that :func:`_ledger_manifests` collects. So this issues exactly those two reads and computes their
    join. No DDL, no third query, no new authority: the whole-schema hash stays the sole answer to *whether* there
    is drift, and this is only the naming of what that hash already summarised.

    Three facts per relation, and the third is deliberately three-valued. ``present`` is read off the live catalog
    rather than echoed from a manifest, which is what lets a relation the ledger remembers and the schema no longer
    holds appear at all (``absent_now``) beside one the schema holds and no manifest has ever named
    (``unmanifested``) - the two shapes of "ledger and database disagree" that a hash cannot separate.
    ``digest_moved`` is ``True`` or ``False`` only where a live digest and a recorded digest can be compared, and
    ``None`` where they cannot, because "this shape survived" and "this relation is not there to compare" are
    different facts to a caller deciding whether a step has to run again.

    A read that fails is reported rather than inferred from silence: ``catalog_readable: false`` with empty lists,
    in the shape :func:`read_drift_settlements` established for the same reason. Names pass the same plain-identifier
    gate as the drift buckets and each list is capped - at :data:`CATALOG_RELATION_CAP` unless the caller asks for
    another width - with the uncapped counts beside it, so a bounded answer never reads as a complete one.
    """

    try:
        schema_hash, table_count, live = schema_structure(connection)
        manifests = _ledger_manifests(connection)
    except Exception:  # noqa: BLE001 - an unreadable catalog is a named answer, not an empty schema
        return {
            "catalog_readable": False,
            "schema_hash": None,
            "table_count": None,
            "relations_total": 0,
            "relations_live": 0,
            "relations_recorded": 0,
            "relations": [],
            "relations_more": False,
            "unmanifested": [],
            "unmanifested_more": False,
            "absent_now": [],
            "absent_now_more": False,
            "relations_withheld": 0,
            "manifest_rows": 0,
            "manifest_first": None,
            "manifest_last": None,
        }

    # Provenance is only ever "the oldest and newest ledger row whose map names this relation". A manifest is a
    # whole-schema snapshot rather than a step declaring what it created, so a span is the strongest statement the
    # recorded history supports - and ``manifest_first`` rides the answer because below that row nothing can be
    # attributed at all, which is a fact about the ledger rather than about the schema.
    first: dict[str, int] = {}
    last: dict[str, int] = {}
    for version in sorted(manifests):
        for table in manifests[version]:
            name = str(table)
            first.setdefault(name, version)
            last[name] = version

    names = sorted(set(live) | set(first))
    plain = [name for name in names if _PLAIN_IDENTIFIER.match(name)]
    kept = set(plain)
    entries: list[dict[str, object]] = []
    for name in plain:
        recorded_at = last.get(name)
        digest = live.get(name)
        entries.append(
            {
                "name": name,
                "present": name in live,
                "first_version": first.get(name),
                "last_version": recorded_at,
                "digest_moved": (
                    None
                    if digest is None or recorded_at is None
                    else digest != str(manifests[recorded_at].get(name, ""))
                ),
            }
        )

    def bounded(values: list) -> tuple[list, bool]:
        return values[:cap], len(values) > cap

    relations, relations_more = bounded(entries)
    unmanifested, unmanifested_more = bounded([n for n in plain if n not in first])
    absent_now, absent_more = bounded([n for n in plain if n not in live])
    return {
        "catalog_readable": True,
        "schema_hash": schema_hash,
        "table_count": table_count,
        "relations_total": len(plain),
        "relations_live": len(kept & set(live)),
        "relations_recorded": len(kept & set(first)),
        "relations_withheld": len(names) - len(plain),
        "relations": relations,
        "relations_more": relations_more,
        "unmanifested": unmanifested,
        "unmanifested_more": unmanifested_more,
        "absent_now": absent_now,
        "absent_now_more": absent_more,
        "manifest_rows": len(manifests),
        **_manifest_span(manifests),
    }


def read_drift_settlements(connection: Any) -> dict[str, object]:
    """The settlement register as a caller outside the boot can be given it: rows, and whether there are any.

    :func:`_drift_settlements` is the boot's own read and it deliberately raises on a database that has not run
    step 64, because there the exception means "this build is creating the table right now". A caller that is not
    booting cannot tell that case from a broken connection unless the distinction is made here, so this wrapper
    reports ``register_readable: false`` with no rows instead of letting a missing relation become a 500. The
    register's emptiness is never inferred from silence: a readable-but-empty register answers
    ``register_readable: true`` with ``settlements: []``, which is the difference between "nobody has signed off a
    finding" and "this build cannot say".

    Only the fields the register defines come back. The actor gate is applied by the reader that serves an
    unauthenticated body (:func:`_annotate_drift_settlements`), not here, because this read is reachable only
    behind the authenticated operator surface.
    """

    try:
        found = _drift_settlements(connection)
    except Exception:  # noqa: BLE001 - a missing register is reported, not raised, to a non-boot caller
        return {"settlements": [], "register_readable": False}
    return {
        "settlements": [
            {"version": version, "kind": kind, **fact}
            for (version, kind), fact in sorted(found.items())
        ],
        "register_readable": True,
    }


def _annotate_drift_settlements(
    entries: list[dict[str, object]],
    settlements: Mapping[tuple[int, str], Mapping[str, object]] | None,
) -> int:
    """Say, for each revision finding, whether an operator has looked at it; return how many have not.

    Nothing is moved, dropped or renamed here: ``drift.revision`` keeps every entry the boot built, so the
    policy decision at the end of :func:`apply_migrations` reads exactly the list it reads today. What arrives
    beside an entry is the annotation, and it is worth three precision points.

    A settlement binds to the registry state it was made against, so a step whose revision or checksum moved
    again reports ``settled: false`` with ``settled_stale: true`` -- the acknowledgement stays visible as
    history while refusing to cover the new finding. ``settled_at`` is a timestamp or ``"unknown"``, never a
    stored string. And ``settled_by`` passes the actor gate on the way out as well as on the way in, because
    the column is writable by raw SQL and this body is served without authentication; a name the gate refuses
    leaves the fact of the acknowledgement and withholds only the name.
    """

    open_findings = 0
    for record in entries:
        try:
            version = int(record["version"])
        except (KeyError, TypeError, ValueError):
            continue
        fact = (settlements or {}).get((version, "revision"))
        if fact is None:
            record["settled"] = False
            open_findings += 1
            continue
        if fact.get("registry_revision") != record.get("registry_revision") or str(
            fact.get("registry_checksum") or ""
        ) != str(record.get("registry_checksum") or ""):
            record["settled"] = False
            record["settled_stale"] = True
            open_findings += 1
            continue
        record["settled"] = True
        record["settled_at"] = str(fact.get("settled_at") or "unknown")
        who = str(fact.get("settled_by") or "")
        if _SETTLED_BY.match(who):
            record["settled_by"] = who
        else:
            record["settlement_name_withheld"] = True
    return open_findings


def record_drift_settlement(
    connection: Any,
    *,
    version: int,
    kind: str,
    settled_by: str,
    note: str | None = None,
    steps: Iterable[MigrationStep] | None = None,
) -> dict[str, object]:
    """Write one operator's acknowledgement of a proven-benign drift finding, or refuse and say why.

    The refusal cases are the point of the function. It recomputes the finding from the ledger and the
    registry in front of it rather than trusting the caller's reading, and applies the same benign rule the
    boot uses: same name, a recorded revision strictly older than the registry's, and a recorded checksum
    equal to what this step's identity would carry at that revision. A renamed step, a step whose body moved,
    or a database recorded at a later revision than the code all fall outside that rule, and none of them is
    allowed to acquire a row that makes it look examined -- an acknowledgement is a witness statement, not a
    mute button. A kind outside ``SETTLEABLE_KINDS`` is refused before anything is read.
    """

    if kind not in SETTLEABLE_KINDS:
        raise MigrationError("DRIFT_KIND_NOT_SETTLEABLE", detail=str(kind)[:40])
    who = str(settled_by or "").strip()
    if not _SETTLED_BY.match(who):
        raise MigrationError("SETTLEMENT_ACTOR_INVALID")
    step = next((s for s in tuple(steps if steps is not None else PRODUCTION_STEPS)
                 if s.version == version), None)
    if step is None:
        raise MigrationError("DRIFT_NOT_SETTLEABLE", detail="step-unknown")
    row = next((r for r in _ledger_rows(connection) if r.version == version), None)
    if row is None:
        raise MigrationError("DRIFT_NOT_SETTLEABLE", detail="row-unrecorded")
    if row.name != step.name:
        raise MigrationError("DRIFT_NOT_SETTLEABLE", detail="step-renamed")
    if row.revision is None or step.revision <= row.revision:
        raise MigrationError("DRIFT_NOT_SETTLEABLE", detail="revision-not-older")
    if row.checksum != _step_checksum_at(step, row.revision):
        raise MigrationError("DRIFT_NOT_SETTLEABLE", detail="identity-changed")
    text = str(note).strip()[:140] if note is not None else None
    connection.execute(
        f"INSERT INTO {SETTLEMENT_TABLE} (version, kind, recorded_revision, registry_revision, "
        f"registry_checksum, settled_by, note) VALUES (%s, %s, %s, %s, %s, %s, %s) "
        f"ON CONFLICT (version, kind) DO UPDATE SET recorded_revision=EXCLUDED.recorded_revision, "
        f"registry_revision=EXCLUDED.registry_revision, registry_checksum=EXCLUDED.registry_checksum, "
        f"settled_by=EXCLUDED.settled_by, settled_at=now(), note=EXCLUDED.note",
        (version, kind, row.revision, step.revision, step.checksum, who, text),
    )
    return {
        "version": version,
        "kind": kind,
        "recorded_revision": row.revision,
        "registry_revision": step.revision,
        "registry_checksum": step.checksum[:12],
        "settled_by": who,
    }


def _drift_policy() -> str:
    value = (os.environ.get(DRIFT_POLICY_ENV, "") or "report").strip().lower()
    return value if value in DRIFT_POLICIES else "report"


def _validate_registry(steps: Iterable[MigrationStep]) -> tuple[MigrationStep, ...]:
    ordered = tuple(sorted(steps, key=lambda step: step.version))
    seen: set[int] = set()
    for index, step in enumerate(ordered):
        if isinstance(step.version, bool) or not isinstance(step.version, int) or step.version < 1:
            raise MigrationError("MIGRATION_VERSION_INVALID")
        if step.version in seen:
            raise MigrationError("MIGRATION_VERSION_DUPLICATE", detail=str(step.version))
        if step.version != index + 1:
            raise MigrationError("MIGRATION_VERSION_GAP", detail=str(step.version))
        if not step.name.strip():
            raise MigrationError("MIGRATION_NAME_INVALID")
        seen.add(step.version)
    return ordered


@contextmanager
def _step_scope(connection: Any, version: int) -> Iterator[None]:
    """Isolate one step so that its failure can never leak half-applied DDL.

    Which primitive provides that isolation depends on how the caller manages
    its connection, and both shapes are real:

    * A transaction-owning caller (the production pool, which connects with
      ``autocommit=False``) gets a savepoint inside the caller's transaction:
      the failing step rolls back, the rest of the bootstrap continues, and the
      caller still commits or rolls back the whole thing.
    * An autocommit caller gets psycopg's ``transaction()`` block. Postgres
      refuses a bare savepoint there - ``SAVEPOINT can only be used in
      transaction blocks``, SQLSTATE 25P01 - and that is exactly what the live
      integration suites use, so emitting only the raw statement made every
      step of a fresh boot report ``NoActiveSqlTransaction:25P01`` and left the
      database with no tables at all. The block opens a transaction for this
      step alone and commits it (step plus ledger row) on success.

    A connection object that reports neither (every unit-test double) keeps the
    savepoint path, which is what those harnesses record.
    """

    if getattr(connection, "autocommit", False):
        with connection.transaction():
            yield
        return

    savepoint = f"cubi_migration_step_{version}"
    connection.execute(f"SAVEPOINT {savepoint}")
    try:
        yield
    except BaseException:
        try:
            connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")
        except Exception:
            pass
        raise
    connection.execute(f"RELEASE SAVEPOINT {savepoint}")


def apply_migrations(
    connection: Any,
    *,
    steps: Iterable[MigrationStep] | None = None,
    drift_policy: str | None = None,
) -> MigrationReport:
    """Apply pending steps in order and record the outcome.

    Only pending steps execute: a version the ledger already holds is never
    re-run, and a recorded step whose body hash no longer matches the deployed
    body is reported as body drift for the operator to apply. Each step runs
    fail-isolated in its own scope (``_step_scope``) - a step whose body raises
    is rolled back, logged and reported in ``failed``, and the bootstrap
    continues, so one failing step can never take readiness down.

    A transaction-owning caller keeps ownership: this function never commits or
    rolls back the caller's transaction. An autocommit caller has no surrounding
    transaction to own, so each applied step is committed with its ledger row by
    its own scope.
    """

    registry = _validate_registry(PRODUCTION_STEPS if steps is None else steps)
    _ensure_ledger(connection)
    recorded = {row.version: row for row in _ledger_rows(connection)}

    known = {step.version for step in registry}
    unknown = sorted(version for version in recorded if version not in known)
    if unknown:
        # A database ahead of the code must never be "fixed" by re-running an
        # older registry: that would run old DDL over newer columns.
        raise MigrationError("MIGRATION_HISTORY_UNKNOWN", detail=",".join(map(str, unknown)))

    checksum_drift: list[dict[str, object]] = []
    revision_drift: list[dict[str, object]] = []
    for step in registry:
        row = recorded.get(step.version)
        if row is None:
            continue
        if row.name == step.name and row.checksum == step.checksum:
            continue
        record: dict[str, object] = {
            "version": step.version,
            "recorded_name": row.name,
            "registry_name": step.name,
            "recorded_checksum": row.checksum[:12],
            "registry_checksum": step.checksum[:12],
        }
        if (
            row.name == step.name
            and row.revision is not None
            and row.revision < step.revision
            and row.checksum == _step_checksum_at(step, row.revision)
        ):
            # The applied step was identical in every respect but its revision, and
            # the registry is the newer side — the documented way an additive
            # change rides onto a step older databases have already recorded. A
            # database recorded at a *later* revision than the code means the code
            # is behind, which stays an unexplained checksum divergence.
            record["recorded_revision"] = row.revision
            record["registry_revision"] = step.revision
            revision_drift.append(record)
        else:
            checksum_drift.append(record)

    body_hashes = _ledger_body_hashes(connection)
    body_drift: list[dict[str, object]] = []
    body_baseline: list[int] = []
    for step in registry:
        row = recorded.get(step.version)
        if row is None:
            continue
        recorded_body = body_hashes.get(step.version)
        if recorded_body is None:
            # A row written before body tracking carries no proof either way.
            # The current body becomes the baseline for future detection; the
            # step itself is not executed - only pending steps ever run.
            connection.execute(
                f"UPDATE {LEDGER_TABLE} SET body_hash=%s WHERE version=%s",
                (step.body_hash, step.version),
            )
            body_baseline.append(step.version)
        elif recorded_body != step.body_hash:
            body_drift.append(
                {
                    "version": step.version,
                    "name": step.name,
                    "recorded_hash": recorded_body[:12],
                    "registry_hash": step.body_hash[:12],
                }
            )

    applied: list[dict[str, object]] = []
    failed: list[dict[str, object]] = []
    runtime_version = registry[-1].version
    for step in registry:
        if step.version in recorded:
            continue
        started = time.monotonic()
        try:
            with _step_scope(connection, step.version):
                step.run(connection)
                duration_ms = int((time.monotonic() - started) * 1000)
                connection.execute(
                    f"INSERT INTO {LEDGER_TABLE} "
                    "(version, name, checksum, step_revision, body_hash, duration_ms, runtime_version) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (step.version, step.name, step.checksum, step.revision, step.body_hash,
                     duration_ms, runtime_version),
                )
        except Exception as exc:  # a step failure must never abort the bootstrap
            duration_ms = int((time.monotonic() - started) * 1000)
            signature = "%s:%s" % (
                type(exc).__name__,
                str(getattr(exc, "sqlstate", "") or getattr(exc, "pgcode", "") or "-"),
            )
            # Taken after the duration so the attribution reads below cannot inflate the step's own
            # number, and after ``_step_scope`` rolled back so the live schema is what survives.
            facts = _failure_facts(connection, exc)
            failed.append(
                {
                    "version": step.version,
                    "name": step.name,
                    "duration_ms": duration_ms,
                    "signature": signature,
                    **facts,
                }
            )
            print(
                "cubi: migration step failed version=%d name=%s signature=%s objects=%s"
                % (
                    step.version,
                    step.name,
                    signature,
                    ",".join(
                        "%s:%s" % (obj["kind"], obj["name"]) for obj in facts["objects"]
                    )
                    or "-",
                )
            )
            continue
        applied.append(
            {"version": step.version, "name": step.name, "duration_ms": duration_ms}
        )

    schema_hash, table_count, table_digests = schema_structure(connection)

    previous_hash: str | None = None
    previous_version: int | None = None
    ledger = _ledger_rows(connection)
    for row in reversed(ledger):
        if row.structure_hash:
            previous_hash = row.structure_hash
            previous_version = row.version
            break
    previous_manifest = _ledger_structure_manifest(connection, previous_version)

    structural_drift: list[str] = []
    if applied:
        # The fingerprint change is explained by this run; record it so the next
        # cold start compares against the migrated shape, not the old one. The
        # per-table map is stamped in the same statement because it is the record
        # of exactly the shape this hash describes.
        connection.execute(
            f"UPDATE {LEDGER_TABLE} SET structure_hash=%s, structure_manifest=%s WHERE version=%s",
            (schema_hash, _manifest_text(table_digests), applied[-1]["version"]),
        )
    elif previous_hash is not None and previous_hash != schema_hash:
        structural_drift.append("structure")
    elif previous_version is not None and previous_manifest is None:
        # Nothing moved and the baseline row carries no map yet, so today's shape IS the recorded
        # one and can be stored without claiming anything was migrated. This is the step that turns
        # the next divergence from two hashes into a list of objects.
        connection.execute(
            f"UPDATE {LEDGER_TABLE} SET structure_manifest=%s WHERE version=%s",
            (_manifest_text(table_digests), previous_version),
        )

    if checksum_drift or revision_drift or body_drift:
        # A boot that found no drift never pays for this read: the recorded maps are only useful for
        # naming what a drift entry concerns, and an empty bucket has nothing to name.
        try:
            drift_manifests: Mapping[int, Mapping[str, str]] | None = _ledger_manifests(connection)
        except Exception:
            drift_manifests = None
        _attribute_drift_steps(
            drift_manifests, (checksum_drift, revision_drift, body_drift), table_digests
        )

    revision_open = 0
    settlement_facts: Mapping[tuple[int, str], Mapping[str, object]] | None = None
    if revision_drift:
        # Read only when there is a revision finding to annotate, for the same reason the manifests are: a
        # healthy boot pays nothing for an explanation nobody needs. A database that has not reached step 64
        # raises here, and the annotation reads that as "nothing anywhere has been acknowledged" while the
        # flag says the absence came from the read. No entry moves between buckets, so the policy decision
        # below still reads the list it read before this unit existed.
        try:
            settlement_facts = _drift_settlements(connection)
        except Exception:
            settlement_facts = None
        revision_open = _annotate_drift_settlements(revision_drift, settlement_facts)

    policy = (drift_policy or _drift_policy()).strip().lower()
    if policy not in DRIFT_POLICIES:
        policy = "report"
    drift: Mapping[str, object] | None = None
    if checksum_drift or revision_drift or body_drift or structural_drift:
        finding: dict[str, object] = {
            "policy": policy,
            "checksum": checksum_drift,
            "revision": revision_drift,
            "body": body_drift,
            "structural": structural_drift,
            "revision_open": revision_open,
            "settlements_unreadable": bool(revision_drift) and settlement_facts is None,
            "recorded_hash": (previous_hash or "")[:16],
            "current_hash": schema_hash[:16],
        }
        if structural_drift:
            finding["structural_diff"] = _structure_difference(previous_manifest, table_digests)
        drift = finding

    final_rows = _ledger_rows(connection)
    report = MigrationReport(
        applied=tuple(applied),
        failed=tuple(failed),
        body_baseline=tuple(body_baseline),
        already_applied=tuple(
            sorted(version for version in recorded if version in known)
        ),
        drift=drift,
        schema_hash=schema_hash,
        table_count=table_count,
        ledger_version=max((row.version for row in final_rows), default=0),
        runtime_version=runtime_version,
    )
    if drift is not None and policy == "fail":
        raise MigrationError(
            "SCHEMA_DRIFT_DETECTED",
            detail=(
                "checksum"
                if checksum_drift
                else (
                    "revision"
                    if revision_drift
                    else ("body" if body_drift else "structure")
                )
            ),
        )
    return report


@dataclass(frozen=True)
class SchemaState:
    """Read-only view for readiness and evidence scripts."""

    ledger_version: int
    runtime_version: int
    schema_hash: str
    table_count: int
    steps: tuple[dict[str, object], ...] = field(default_factory=tuple)


def current_state(connection: Any) -> SchemaState:
    _ensure_ledger(connection)
    rows = connection.execute(
        f"SELECT version, name, checksum, step_revision, applied_at, duration_ms "
        f"FROM {LEDGER_TABLE} ORDER BY version"
    ).fetchall()
    schema_hash, table_count = schema_fingerprint(connection)
    steps = tuple(
        {
            "version": int(row[0]),
            "name": str(row[1]),
            "checksum": str(row[2]),
            "revision": int(row[3]),
            "applied_at": row[4].isoformat() if hasattr(row[4], "isoformat") else str(row[4]),
            "duration_ms": int(row[5]),
        }
        for row in rows
    )
    return SchemaState(
        ledger_version=max((step["version"] for step in steps), default=0),
        runtime_version=PRODUCTION_STEPS[-1].version,
        schema_hash=schema_hash,
        table_count=table_count,
        steps=steps,
    )


__all__ = [
    "LEDGER_TABLE",
    "MigrationError",
    "MigrationReport",
    "MigrationStep",
    "PRODUCTION_STEPS",
    "SchemaState",
    "apply_migrations",
    "current_state",
    "schema_fingerprint",
    "schema_structure",
]
