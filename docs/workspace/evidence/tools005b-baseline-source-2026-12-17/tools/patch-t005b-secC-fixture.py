# -*- coding: utf-8 -*-
r"""Add Section C's route tests to ``tests/test_summarize.py``.

Every insertion is an exact-match anchor: each block must occur exactly once, or the script refuses and
leaves the file untouched, so a file that moved under the patch cannot be silently rewritten. The file is
CRLF on this host, so each block is converted before it is spliced in.

``encoding="utf-8"`` is passed explicitly on both sides. Reading without it decodes the block's em dashes
through the ANSI locale codepage on this machine, and the anchor then "matches 0 times" for a reason that
has nothing to do with the text.
"""

import pathlib
import sys

PATH = pathlib.Path("tests/test_summarize.py")
text = PATH.read_text(encoding="utf-8", newline="")


def crlf(block: str) -> str:
    return block.replace("\n", "\r\n")


def splice(old: str, new: str, label: str) -> None:
    global text
    # The file is CRLF, so both sides of every anchor go through the same conversion; an anchor written
    # with bare newlines would match 0 times for a reason that has nothing to do with the text.
    old_a = crlf(old)
    new_a = crlf(new)
    hits = text.count(old_a)
    if hits != 1:
        print(f"REFUSED [{label}]: anchor found {hits}, expected 1")
        sys.exit(1)
    text = text.replace(old_a, new_a)


# --- imports -----------------------------------------------------------------------------------------

IMPORTS = """from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster
from construction_pm.p6_baseline_activity_api import P6BaselineActivityAPI
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_assignment import (
    BASELINE_ROLE_PRIMARY,
    BASELINE_SOURCE_BASELINE,
    BASELINE_SOURCE_CURRENT_PROJECT,
    P6BaselineAssignmentService,
    SQLiteP6BaselineRoleAssignmentRepository,
)
from construction_pm.p6_baseline_assignment_api import P6BaselineAssignmentAPI
from construction_pm.p6_baseline_repository import P6Baseline, SQLiteP6BaselineRepository
from construction_pm.p6_current_activity_value_repository import (
    P6CurrentActivityApplicationService,
    P6CurrentActivityValue,
    SQLiteP6CurrentActivityRepository,
)
"""
splice(
    "from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster\n",
    IMPORTS,
    "imports",
)

NOTE_IMPORTS = """    SUMMARIZE_CATALOGUE_KIND,
    SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS,
    SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED,
"""
splice("    SUMMARIZE_CATALOGUE_KIND,\n", NOTE_IMPORTS, "note imports")

# --- fixture -----------------------------------------------------------------------------------------

splice(
    "def _fixture(*, administration: bool = False, financial: bool = False):\n"
    "    connection = sqlite3.connect(\":memory:\")\n",
    "def _fixture(\n"
    "    *,\n"
    "    administration: bool = False,\n"
    "    financial: bool = False,\n"
    "    baseline: bool = False,\n"
    "    assignment_read: bool = True,\n"
    "    connection: sqlite3.Connection | None = None,\n"
    "):\n"
    "    if connection is None:\n"
    "        # A second app has to be able to sit on one database: the claim that an unread Project\n"
    "        # Baseline slot leaves the stored roll standing is only testable against a register that an\n"
    "        # earlier run filled.\n"
    "        connection = sqlite3.connect(\":memory:\")\n",
    "fixture signature",
)

BASELINE_COMPOSITION = """    assignment_service = None
    baseline_store = None
    baseline_activity_store = None
    current_store = None
    if baseline:
        # Ch. 11 printed p. 11 of 31 (register p. 433) makes the Project Baseline field an input to this
        # same command, so the route test mounts the three reads the deployed composition gives it — the
        # role-assignment register, the snapshot activity read, and the current-project source — each over
        # the same SQLite connection that already holds the WBS. Nothing below is a stand-in that only
        # answers what the test pre-ordains: the roll's numbers come out of these repositories.
        baseline_store = SQLiteP6BaselineRepository(connection)
        baseline_activity_store = SQLiteP6BaselineActivityRepository(connection)
        current_store = SQLiteP6CurrentActivityRepository(connection)
        assignment_service = P6BaselineAssignmentService(
            repository=SQLiteP6BaselineRoleAssignmentRepository(connection),
            baseline_repository=baseline_store,
            baseline_activity_repository=baseline_activity_store,
            transaction_manager=SQLiteTransactionManager(connection),
            clock=lambda: STAMP,
        )
        extra["p6_baseline_activity_api"] = P6BaselineActivityAPI(
            baseline_activity_store, baseline_store, policy
        )
        if not assignment_read:
            # The refusal has to come from the API's own guard, not from a stubbed method, so that the
            # route's unread branch is exercised by the exception a real denial raises.
            policy_for_assignment = type(
                "DenyAll", (), {"is_allowed": lambda self, context, permission: False}
            )()
        else:
            policy_for_assignment = policy
        extra["p6_baseline_assignment_api"] = P6BaselineAssignmentAPI(
            assignment_service, policy_for_assignment
        )
        extra["p6_baseline_current_source"] = P6CurrentActivityApplicationService(
            current_store, SQLiteTransactionManager(connection)
        )
    app = build_project_lifecycle_wsgi_app(
"""
splice("    app = build_project_lifecycle_wsgi_app(\n", BASELINE_COMPOSITION, "composition")

splice(
    '        "financial": extra.get("p6_financial_period_api"),\n',
    '        "financial": extra.get("p6_financial_period_api"),\n'
    '        "baselines": baseline_store,\n'
    '        "baseline_activities": baseline_activity_store,\n'
    '        "current_activities": current_store,\n'
    '        "assignment": assignment_service,\n',
    "fixture returns",
)

splice(
    'SUMMARIZE = f"/api/projects/{PROJECT}/p6/summarize"\n',
    'SUMMARIZE = f"/api/projects/{PROJECT}/p6/summarize"\n'
    'STAMP = NOW.isoformat().replace("+00:00", "Z")\n',
    "stamp constant",
)

PATH.write_text(text, encoding="utf-8", newline="")
print("OK: fixture wired for the Project Baseline field")
print("bare LF lines now:", PATH.read_bytes().count(b"\n") - PATH.read_bytes().count(b"\r\n"))
