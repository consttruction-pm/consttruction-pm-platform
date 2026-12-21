"""The industry terminology the Admin Preferences Industry tab decides, end to end.

G57535-02 ch. 12 printed p. 9 (`docs/reference/help/engineering-v26/pages.txt:25486-25497`) prints one
table whose middle column is the whole mandate: "Engineering and Construction  Budgeted Units Budgeted
Cost Original Duration  Activities window" and "Government, Aerospace, and Defense  Planned Units Planned
Cost Planned Duration  Projects window", repeated for "High-Technology, Manufacturing" and for
"Utilities, Oil, and Gas". The Administration Guide prints the same procedure and table at G57530-01 s3
printed p. 17 (`docs/reference/help/administration-v26/pages.txt:1508-1520`, register page 463) and ch. 14
printed p. 91 (`…/pages.txt:33345-33358`) gives the tab's own field definition.

The stored half of that row predates this unit (D-612). What this unit adds is the consequence: the
server derives the printed spellings into the preferences read (`industry_labels`) and the client prints
them, so the defaults the row ties to the choice move with it. Nothing here renames a stored field, and
no printed page spells a calculation default for any industry, so no calculation setting is derived
(D-615).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from construction_pm.administration_persistence import (
    INDUSTRY_EFFECTS,
    INDUSTRY_TERMINOLOGY_LABELS,
    INDUSTRY_TYPES,
    AdministrationPreferences,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from tests.test_admin_currencies_v26 import _request
from tests.test_admin_general_options_v26 import _body, _entity, _put
from tests.test_administration_api import BASE

CHECKOUT_ROOT = Path(__file__).resolve().parents[1]
TERMINOLOGY_MODULE = CHECKOUT_ROOT / "apps" / "web" / "src" / "workspace-terminology.ts"

# The middle column of p. 9, in the order the page prints it.
BUDGETED_ROW = {"units": "Budgeted Units", "cost": "Budgeted Cost", "duration": "Original Duration"}
PLANNED_ROW = {"units": "Planned Units", "cost": "Planned Cost", "duration": "Planned Duration"}


def test_the_label_table_is_the_printed_middle_column() -> None:
    assert INDUSTRY_TERMINOLOGY_LABELS == {"budgeted": BUDGETED_ROW, "planned": PLANNED_ROW}
    # Two industries read the budgeted row and two the planned one, so nothing else may appear.
    assert set(INDUSTRY_EFFECTS) == set(INDUSTRY_TYPES)
    assert {terminology for terminology, _ in INDUSTRY_EFFECTS.values()} == set(
        INDUSTRY_TERMINOLOGY_LABELS
    )


@pytest.mark.parametrize(
    "industry,expected",
    [
        ("engineering_construction", BUDGETED_ROW),
        ("government_aerospace_defense", PLANNED_ROW),
        ("high_technology_manufacturing_others", PLANNED_ROW),
        # The fourth row is the one that proves the labels key on the derived terminology and not on the
        # industry: it is budgeted although its window is the Projects one.
        ("utilities_oil_gas", BUDGETED_ROW),
    ],
)
def test_each_printed_row_derives_its_own_spelling(industry: str, expected: dict) -> None:
    entity = _entity(industry_type=industry)
    entity.validate()
    saved = entity.as_dict()
    assert saved["industry_labels"] == expected
    assert saved["industry_terminology"] == INDUSTRY_EFFECTS[industry][0]
    assert saved["industry_startup_window"] == INDUSTRY_EFFECTS[industry][1]


def test_an_unset_industry_carries_no_spelling_at_all() -> None:
    """p. 9 prints no starting industry, so an unset row prints no vocabulary either."""

    entity = _entity()
    entity.validate()
    saved = entity.as_dict()
    assert saved["industry_type"] == ""
    assert saved["industry_labels"] is None
    assert saved["industry_terminology"] is None


def test_the_spelling_is_derived_and_never_stored() -> None:
    # The row stores one enum column; the spellings are read out of it, so an old database needs no
    # migration for the captions to follow the choice.
    assert "industry_labels" not in AdministrationPreferences.__dataclass_fields__
    assert "industry_labels" not in {
        name for name in AdministrationPreferences.__dataclass_fields__ if "industry" in name
    }


def test_the_route_hands_the_spelling_to_the_preferences_read(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, industry_type="utilities_oil_gas"),
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["industry_labels"] == BUDGETED_ROW

        # The same row read back over GET is the surface the shell paints from.
        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert status == 200, body[:400]
        assert json.loads(body)["industry_labels"] == BUDGETED_ROW

        # Switching the industry is the change p. 9's Note describes, and the read follows it at once.
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=1, industry_type="government_aerospace_defense"),
        )
        assert status == 200, body[:400]
        switched = json.loads(body)
        assert switched["industry_labels"] == PLANNED_ROW
        assert switched["industry_startup_window"] == "projects"
    finally:
        runtime.close()


def test_a_preferences_row_written_without_the_industry_key_keeps_its_spelling(
    tmp_path: Path,
) -> None:
    """A General-tab write never mentions the Industry tab, so its vocabulary must not fall out."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, industry_type="engineering_construction"),
        )
        assert status == 200, body[:400]
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=1, code_separator="/"),
        )
        assert status == 200, body[:400]
        assert json.loads(body)["industry_labels"] == BUDGETED_ROW
    finally:
        runtime.close()


# -- the client half: the module is the single home, and the surfaces use it --

PAINT_SURFACES = (
    "apps/web/src/workspace-assignments.ts",
    "apps/web/src/workspace-activity-details.ts",
    "apps/web/src/workspace-resources.ts",
    "apps/web/src/workspace-expenses.ts",
    "apps/web/src/workspace-tracking.ts",
    "apps/web/src/workspace-dialogs.ts",
    "apps/web/src/workspace-usage-spreadsheet-options.ts",
    "apps/web/src/resource-explorer.ts",
)


def test_the_client_module_spells_the_printed_captions() -> None:
    """The client table mirrors the server's; a wording change must land in both or fail here."""

    assert TERMINOLOGY_MODULE.is_relative_to(CHECKOUT_ROOT / "apps" / "web" / "src")
    source = TERMINOLOGY_MODULE.read_bytes().decode("utf-8")
    for row in (BUDGETED_ROW, PLANNED_ROW):
        for spelling in row.values():
            assert f'"{spelling}"' in source, spelling
    assert '"Budgeted or Planned"' in source
    assert '"Budgeted or Planned Units"' in source
    assert '"Budgeted or Planned Cost"' in source
    assert '"Budgeted or Planned Duration"' in source
    # No other English vocabulary belongs to this module.
    assert "In Progress" not in source


@pytest.mark.parametrize("relative", PAINT_SURFACES)
def test_every_printed_caption_surface_reads_the_module(relative: str) -> None:
    path = CHECKOUT_ROOT / relative
    source = path.read_bytes().decode("utf-8")
    assert './workspace-terminology.js' in source, relative
    assert "industrySayArgs(" in source, relative


# Three real paint sites spell the printed caption in a lowercase casing. They resolve through the same
# table, so the industry moves them too, and no bare literal may come back behind this test (D-615).
LOWERCASE_SITES = (
    ("apps/web/src/workspace-activity-details.ts", "Budgeted units", "واحد بودجه‌ای"),
    ("apps/web/src/workspace-activity-details.ts", "Planned cost", "هزینهٔ برنامه‌ای"),
    ("apps/web/src/workspace-dialogs.ts", "Budgeted cost", "هزینهٔ بودجه‌شده"),
)


@pytest.mark.parametrize("relative,english,persian", LOWERCASE_SITES)
def test_a_lowercase_caption_variant_is_painted_through_the_module(
    relative: str, english: str, persian: str
) -> None:
    source = (CHECKOUT_ROOT / relative).read_bytes().decode("utf-8")
    bare = 't(locale, "%s", "%s")' % (english, persian)
    wrapped = 't(locale, ...industrySayArgs("%s", "%s"))' % (english, persian)
    assert bare not in source, (relative, english)
    assert wrapped in source, (relative, english)
    module = TERMINOLOGY_MODULE.read_bytes().decode("utf-8")
    assert '"%s": ' % english in module, english


def test_the_shell_reads_the_snapshot_and_applies_the_startup_window() -> None:
    source = (CHECKOUT_ROOT / "apps" / "web" / "src" / "main.ts").read_bytes().decode("utf-8")
    for symbol in (
        "industrySnapshotFromPreferences(projectId, result.data)",
        "setIndustryTerminologySnapshot(nextIndustry)",
        "clearIndustryTerminologySnapshot()",
        "industryStartupMenuWhenUnremembered(",
        "&& !industryChanged",
    ):
        assert symbol in source, symbol


def test_a_project_switch_forgets_the_industry_before_it_rereads() -> None:
    """D-615: a second project must not inherit the first one's captions."""

    source = (CHECKOUT_ROOT / "apps" / "web" / "src" / "main.ts").read_bytes().decode("utf-8")
    reset = "activeCodeLimits = {};"
    clear = "clearIndustryTerminologySnapshot();"
    reread = "void loadActiveOnlineHelpPreference("
    assert source.count(reset) == 1, source.count(reset)
    assert source.count(clear) == 1, source.count(clear)
    at_reset = source.index(reset)
    at_clear = source.index(clear, at_reset)
    at_reread = source.index(reread, at_clear)
    # The clear has to sit inside this one block: after the caches are dropped, before the row that
    # carries the new industry is read again.
    assert at_reread - at_clear <= 120, at_reread - at_clear


def test_the_columns_dialog_keeps_an_operators_own_title() -> None:
    """D-615: the dialog's default name follows the industry, a retyped title stays as written."""

    source = (CHECKOUT_ROOT / "apps" / "web" / "src" / "p6-columns-dialog.ts").read_bytes().decode(
        "utf-8"
    )
    assert "if (column.label) return column.label;" in source
    assert "activeIndustryLabel(field?.display_name ?? column.field_id)" in source
    assert "columnHasCustomTitle" in source
