r"""Help v26 ch.13 printed pages, re-derived, and the four wizard procedures they document.

TRK-002's witness taught the lesson this file applies before writing any code: a Help citation is
only worth what its page number is worth. Chapter 13's printed pages come from the corpus chunk
index by ``printed = index - 502`` (chunk 503 ends with ``Page 1 of 18``), and that footer is *not*
a line of its own -- it sits inside the copyright line -- so a ``^Page \d+ of \d+$`` matcher finds
nothing and a hand-written page number cannot be trusted.

The clauses below are the ones that decide behaviour, each with the printed page as Help prints it:

* p.1  a checked-out project "can no longer be modified until it has been checked in", and other
  users may open it but "will not be able to modify them";
* p.2  "To check out a project, it must be open", plus the password pair and the ``_Local`` name;
* p.3  changing the General-tab status "does not export project information or import updated
  project information", and the two audit fields are blank while the status is Checked In;
* p.3  the Delete checkbox covers five named data types and "Global data types are not affected";
* p.4  a local-database check-in "uses Update Existing rules at the project level", existing global
  data used by the project "is not updated", new global data used by it "is added";
* p.3  the Currency Type window appears only when connected to a P6 EPPM database.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from construction_pm.p6_remote_exchange import (
    CONTRACT_ID,
    DELETE_UNREFERENCED_SCOPE,
    GLOBAL_DATA_TYPES,
    LOCAL_DATABASE_SUFFIX,
    STATUS_CHANGE_EXCHANGES_DATA,
    CheckOutConsequence,
    ExchangeError,
    ImportAction,
    LocalDatabaseCredential,
    Procedure,
    ProjectSelection,
    RemoteExchangeDocument,
    Target,
    WizardSteps,
    local_database_name,
)

import construction_pm  # noqa: E402  - anchored so the suite reads THIS checkout, not an editable install elsewhere

# `construction_pm` is a namespace package, so __file__ is None and __path__ is the anchor.
PACKAGE_DIR = Path(list(construction_pm.__path__)[0]).resolve()
CHECKOUT_ROOT = PACKAGE_DIR.parents[1]
assert PACKAGE_DIR.is_relative_to(CHECKOUT_ROOT / "src"), (
    f"loaded construction_pm from {PACKAGE_DIR}, expected {CHECKOUT_ROOT / 'src'}"
)

MODULE_SOURCE = PACKAGE_DIR / "p6_remote_exchange.py"
HELP_PAGES = CHECKOUT_ROOT / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"

#: printed page = chunk index - 502, per the chapter's own footers.
CH13_FIRST_CHUNK = 503
CH13_OFFSET = 502
CH13_PAGE_COUNT = 18


def _chunks() -> list[str]:
    return HELP_PAGES.read_text(encoding="utf-8", errors="replace").split("\f")


def _footer(chunk: str) -> tuple[int, int]:
    """The ``Page N of M`` pair inside a chunk's last line, not on a line of its own."""

    tail = [line for line in chunk.splitlines() if line.strip()][-1]
    match = re.search(r"Page (\d+) of (\d+)", tail)
    assert match, f"no footer in {tail[:80]!r}"
    return int(match.group(1)), int(match.group(2))


# ---------------------------------------------------------------- citation gate


def test_printed_page_rule_re_derives_from_the_corpus() -> None:
    chunks = _chunks()
    assert _footer(chunks[CH13_FIRST_CHUNK]) == (1, CH13_PAGE_COUNT)
    assert _footer(chunks[CH13_FIRST_CHUNK + 5]) == (6, CH13_PAGE_COUNT)
    assert _footer(chunks[520]) == (18, CH13_PAGE_COUNT), "chapter 13 ends at chunk 520"
    assert _footer(chunks[521]) == (1, 187), "chunk 521 opens the next chapter"
    for index in range(CH13_FIRST_CHUNK, 521):
        assert _footer(chunks[index])[0] == index - CH13_OFFSET


def test_module_cites_printed_pages_not_chunk_offsets() -> None:
    source = MODULE_SOURCE.read_text(encoding="utf-8")
    assert not re.search(r"\bp\.\d{3}\b", source), "a chunk offset was pasted as a page number"
    cited = {int(n) for n in re.findall(r"printed p+\.(\d+)", source)}
    assert cited <= set(range(1, CH13_PAGE_COUNT + 1)), sorted(cited - set(range(1, 19)))


def test_eppm_only_pages_are_stated_as_out_of_scope() -> None:
    """pp.7-15 carry "P6 EPPM" in their running titles, so the skip must be written down."""

    chunks = _chunks()
    for index in (7, 8, 12):
        title = chunks[CH13_FIRST_CHUNK + index - 1].splitlines()[1]
        assert "P6 EPPM" in title or "EPPM" in title, (index, title)
    source = MODULE_SOURCE.read_text(encoding="utf-8").lower()
    assert "pp.7-15" in source or "p.7" in source, "the scope-out sentence is missing"


# ---------------------------------------------------------------- wizard shape


@pytest.mark.parametrize(
    ("procedure", "first_window", "expected_next"),
    [
        (Procedure.CHECK_OUT_XML, "open-projects", "file-check-out"),
        (Procedure.CHECK_OUT_LOCAL_DATABASE, "open-projects", "file-check-out"),
        # Help p.4 opens the local-database check-in with "Log in to the P6 EPPM database", so this
        # procedure is the one wizard that does not start at the project.
        (Procedure.CHECK_IN_XML, "open-projects", "file-check-in"),
        (Procedure.CHECK_IN_LOCAL_DATABASE, "login-eppm-database", "open-projects"),
    ],
)
def test_wizard_windows_are_ordered_and_navigable(
    procedure: Procedure, first_window: str, expected_next: str
) -> None:
    steps = WizardSteps(procedure=procedure)
    assert steps.current == first_window
    assert steps.next().current == expected_next
    assert steps.next().prev() == steps


def test_finish_is_the_last_window_and_has_no_next() -> None:
    for procedure in Procedure:
        steps = WizardSteps(procedure=procedure)
        while steps.can_advance:
            steps = steps.next()
        assert steps.at_finish and steps.current == "finish"
        with pytest.raises(ExchangeError, match="NO_NEXT_WINDOW"):
            steps.next()


def test_local_database_check_out_has_the_credential_window_xml_does_not() -> None:
    sqlite_steps = WizardSteps(procedure=Procedure.CHECK_OUT_LOCAL_DATABASE).names
    xml_steps = WizardSteps(procedure=Procedure.CHECK_OUT_XML).names
    assert "local-database-credentials" in sqlite_steps
    assert "local-database-credentials" not in xml_steps


# ---------------------------------------------------------------- selection


def test_a_project_must_be_open_to_be_checked_out() -> None:
    selection = ProjectSelection(project_ids=("p-1", "p-2"), open_project_ids=frozenset({"p-1"}))
    with pytest.raises(ExchangeError, match="PROJECT_NOT_OPEN:p-2"):
        selection.validate_for_check_out()
    ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"})).validate_for_check_out()


def test_check_in_only_accepts_a_project_that_is_actually_checked_out() -> None:
    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset())
    with pytest.raises(ExchangeError, match="PROJECT_NOT_CHECKED_OUT:p-1"):
        selection.validate_for_check_in()


def test_an_empty_selection_refuses_both_directions() -> None:
    for validate in (ProjectSelection().validate_for_check_out, ProjectSelection().validate_for_check_in):
        with pytest.raises(ExchangeError, match="NO_PROJECTS_SELECTED"):
            validate()


# ---------------------------------------------------------------- documents


def _document(**overrides) -> RemoteExchangeDocument:
    base = dict(
        procedure=Procedure.CHECK_OUT_XML,
        selection=ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"})),
        target=Target.XML,
    )
    base.update(overrides)
    return RemoteExchangeDocument(**base)


def test_document_carries_the_contract_id() -> None:
    document = _document()
    document.validate()
    assert document.contract == CONTRACT_ID


def test_check_out_wizard_refuses_the_other_target() -> None:
    with pytest.raises(ExchangeError, match="TARGET_MISMATCH"):
        _document(target=Target.LOCAL_DATABASE).validate()


def test_local_database_check_out_needs_a_confirmed_password() -> None:
    selection = ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"}))
    with pytest.raises(ExchangeError, match="LOCAL_DATABASE_PASSWORD_REQUIRED"):
        _document(
            procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
            selection=selection,
            target=Target.LOCAL_DATABASE,
        ).validate()
    with pytest.raises(ExchangeError, match="LOCAL_DATABASE_PASSWORD_MISMATCH"):
        _document(
            procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
            selection=selection,
            target=Target.LOCAL_DATABASE,
            credential=LocalDatabaseCredential(new_password="s3cret", confirm_password="s3cretx"),
        ).validate()
    _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=selection,
        target=Target.LOCAL_DATABASE,
        credential=LocalDatabaseCredential(new_password="s3cret", confirm_password="s3cret"),
        step_index=1,
    ).validate()


def test_local_database_name_appends_the_help_suffix() -> None:
    assert local_database_name("EPPM_PROD") == f"EPPM_PROD{LOCAL_DATABASE_SUFFIX}"
    with pytest.raises(ExchangeError, match="SOURCE_DATABASE_REQUIRED"):
        local_database_name("   ")


def test_xml_check_in_must_pick_an_import_action() -> None:
    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    with pytest.raises(ExchangeError, match="IMPORT_ACTION_REQUIRED"):
        _document(
            procedure=Procedure.CHECK_IN_XML, selection=selection, target=Target.XML, step_index=2
        ).validate()
    _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.REPLACE_EXISTING,
        step_index=2,
    ).validate()


def test_local_database_check_in_is_update_existing_only() -> None:
    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    for action in (ImportAction.REPLACE_EXISTING, ImportAction.IGNORE):
        with pytest.raises(ExchangeError, match="LOCAL_DATABASE_CHECK_IN_IS_UPDATE_EXISTING"):
            _document(
                procedure=Procedure.CHECK_IN_LOCAL_DATABASE,
                selection=selection,
                import_action=action,
                step_index=1,
            ).validate()
    _document(
        procedure=Procedure.CHECK_IN_LOCAL_DATABASE,
        selection=selection,
        import_action=ImportAction.UPDATE_EXISTING,
        step_index=1,
    ).validate()


# ---------------------------------------------------------------- p.3 and p.4 rules


def test_delete_unreferenced_stays_inside_helps_five_types() -> None:
    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    document = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        delete_unreferenced=True,
        delete_data_types=("activities", "thresholds"),
        step_index=2,
    )
    document.validate()
    assert set(document.delete_data_types) <= set(DELETE_UNREFERENCED_SCOPE)

    for bad_type in GLOBAL_DATA_TYPES:
        with pytest.raises(ExchangeError, match="DELETE_MUST_NOT_TOUCH_GLOBAL_DATA"):
            _document(
                procedure=Procedure.CHECK_IN_XML,
                selection=selection,
                target=Target.XML,
                import_action=ImportAction.UPDATE_EXISTING,
                delete_unreferenced=True,
                delete_data_types=(bad_type,),
                step_index=2,
            ).validate()

    with pytest.raises(ExchangeError, match="DELETE_OUTSIDE_HELP_SCOPE"):
        _document(
            procedure=Procedure.CHECK_IN_XML,
            selection=selection,
            target=Target.XML,
            import_action=ImportAction.UPDATE_EXISTING,
            delete_unreferenced=True,
            delete_data_types=("eps_nodes",),
            step_index=2,
        ).validate()


def test_status_field_alone_never_exchanges_data() -> None:
    """Help p.3, the sentence the UI has to say out loud next to the General-tab toggle."""

    assert STATUS_CHANGE_EXCHANGES_DATA is False
    fields = _document().status_fields(checked_out_by="hasan", date_checked_out="2026-12-10")
    assert fields["exchanges_data"] == "false"


def test_audit_fields_are_blank_while_the_status_is_checked_in() -> None:
    check_in = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"})),
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
    )
    fields = check_in.status_fields(checked_out_by="hasan", date_checked_out="2026-12-10")
    assert fields["check_out_status"] == "Checked In"
    assert fields["checked_out_by"] == "" and fields["date_checked_out"] == ""


def test_check_out_consequences_are_the_page_one_rules() -> None:
    consequence = CheckOutConsequence()
    assert consequence.project_modifiable_by_owner is False
    assert consequence.project_readable_by_others is True
    assert consequence.project_modifiable_by_others is False
    assert consequence.local_database_overwritten_each_check_out is True
    assert consequence.separate_local_database_per_eppm_database is True


def test_global_data_effect_matches_page_four() -> None:
    assert _document().global_data_effect() == {
        "existing_global_data_updated": False,
        "new_global_data_added": True,
    }


def test_currency_window_only_exists_on_an_eppm_connection() -> None:
    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    currency_step = WizardSteps(procedure=Procedure.CHECK_IN_XML).names.index("currency-type")
    with pytest.raises(ExchangeError, match="CURRENCY_WINDOW_REQUIRES_EPPM_CONNECTION"):
        _document(
            procedure=Procedure.CHECK_IN_XML,
            selection=selection,
            target=Target.XML,
            import_action=ImportAction.UPDATE_EXISTING,
            connected_to_eppm=False,
            step_index=currency_step,
        ).validate()
    # Standing on an earlier window is legal without the connection; Help only opens the dialog
    # "if you are connected to a P6 EPPM database".
    _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        connected_to_eppm=False,
        step_index=1,
    ).validate()
    _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        connected_to_eppm=True,
        step_index=currency_step,
    ).validate()


def test_unsupported_contract_id_is_refused() -> None:
    with pytest.raises(ExchangeError, match="UNSUPPORTED_CONTRACT"):
        _document(contract="p6-remote-exchange.v0").validate()
