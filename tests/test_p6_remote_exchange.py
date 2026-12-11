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

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from construction_pm.http.project_remote_exchange_routes import REMOTE_EXCHANGE_NAMESPACE
from construction_pm.p6_remote_exchange import (
    CONTRACT_ID,
    DELETE_UNREFERENCED_SCOPE,
    GLOBAL_DATA_TYPES,
    HELP_HEADINGS,
    LOCAL_DATABASE_SUFFIX,
    STATUS_CHANGE_EXCHANGES_DATA,
    CheckOutConsequence,
    CheckInConsequence,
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
ROUTES_SOURCE = PACKAGE_DIR / "http" / "project_remote_exchange_routes.py"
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
        # Help p.4 step 1 of the local-database check-in reads, verbatim, "Log into the EPPM
        # database.", so this procedure is the one wizard that does not start at the project.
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


def _step_after(procedure: Procedure, window: str) -> int:
    """The walk position one window past the one that asks for this answer."""

    return WizardSteps(procedure=procedure).names.index(window) + 1


def test_an_answer_is_only_owed_after_the_window_that_asks_for_it() -> None:
    """The browser witness caught this: a rule that fires early refuses the wizard at step 1.

    p.3 step 4 is where the Import Action is chosen and p.2 step 5 is the Login name and Password, so a
    document still walking toward either window is legal. ``CHECK_IN_BODY`` in the route suite sets the
    action in its opening body, which is why no suite noticed that the deployed window never mounted.
    """

    checked_out = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    opened = ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"}))
    xml_names = WizardSteps(procedure=Procedure.CHECK_IN_XML).names
    for step in range(0, xml_names.index("import-action") + 1):
        _document(
            procedure=Procedure.CHECK_IN_XML, selection=checked_out, step_index=step
        ).validate()
    with pytest.raises(ExchangeError, match="IMPORT_ACTION_REQUIRED"):
        _document(
            procedure=Procedure.CHECK_IN_XML,
            selection=checked_out,
            step_index=_step_after(Procedure.CHECK_IN_XML, "import-action"),
        ).validate()

    db_names = WizardSteps(procedure=Procedure.CHECK_OUT_LOCAL_DATABASE).names
    for step in range(0, db_names.index("local-database-credentials") + 1):
        _document(
            procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
            selection=opened,
            target=Target.LOCAL_DATABASE,
            step_index=step,
        ).validate()
    with pytest.raises(ExchangeError, match="LOCAL_DATABASE_PASSWORD_REQUIRED"):
        _document(
            procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
            selection=opened,
            target=Target.LOCAL_DATABASE,
            step_index=_step_after(Procedure.CHECK_OUT_LOCAL_DATABASE, "local-database-credentials"),
        ).validate()


def test_document_carries_the_contract_id() -> None:
    document = _document()
    document.validate()
    assert document.contract == CONTRACT_ID


def test_check_out_wizard_refuses_the_other_target() -> None:
    with pytest.raises(ExchangeError, match="TARGET_MISMATCH"):
        _document(target=Target.LOCAL_DATABASE).validate()


def test_local_database_check_out_needs_a_confirmed_password() -> None:
    selection = ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"}))
    # The password is owed once the walk has left its own window (p.2 step 5).
    at_finish = _step_after(Procedure.CHECK_OUT_LOCAL_DATABASE, "local-database-credentials")
    with pytest.raises(ExchangeError, match="LOCAL_DATABASE_PASSWORD_REQUIRED"):
        _document(
            procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
            selection=selection,
            target=Target.LOCAL_DATABASE,
            step_index=at_finish,
        ).validate()
    with pytest.raises(ExchangeError, match="LOCAL_DATABASE_PASSWORD_MISMATCH"):
        _document(
            procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
            selection=selection,
            target=Target.LOCAL_DATABASE,
            credential=LocalDatabaseCredential(new_password="s3cret", confirm_password="s3cretx"),
            step_index=at_finish,
        ).validate()
    _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=selection,
        target=Target.LOCAL_DATABASE,
        credential=LocalDatabaseCredential(new_password="s3cret", confirm_password="s3cret"),
        source_database="EPPM_PROD",
        # Walked past the window, so the accepted password is actually being judged.
        step_index=at_finish,
    ).validate()


def test_local_database_check_out_names_the_file_after_its_source_database() -> None:
    """p.2: "named as the database you are checking out from, with ... added to the end of the name"."""

    selection = ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"}))
    # The name is owed on the same window as the password, so it is judged from the same step.
    past_credentials = _step_after(Procedure.CHECK_OUT_LOCAL_DATABASE, "local-database-credentials")
    without_name = _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=selection,
        target=Target.LOCAL_DATABASE,
        credential=LocalDatabaseCredential(new_password="s3cret", confirm_password="s3cret"),
        step_index=past_credentials,
    )
    with pytest.raises(ExchangeError, match="SOURCE_DATABASE_REQUIRED"):
        without_name.validate()
    document = _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=selection,
        target=Target.LOCAL_DATABASE,
        credential=LocalDatabaseCredential(new_password="s3cret", confirm_password="s3cret"),
        source_database="EPPM_PROD",
        step_index=past_credentials,
    )
    document.validate()
    # The project id is not the database name, which is the mistake this rule exists to prevent.
    assert document.local_database() == "EPPM_PROD_Local"


def test_check_in_procedures_use_the_import_window_name() -> None:
    """p.4 step 7: "select the baselines to import", not the check-out window again."""

    for procedure in (Procedure.CHECK_IN_XML, Procedure.CHECK_IN_LOCAL_DATABASE):
        names = WizardSteps(procedure=procedure).names
        assert "baselines-to-import" in names
        assert "baselines-to-export" not in names
    for procedure in (Procedure.CHECK_OUT_XML, Procedure.CHECK_OUT_LOCAL_DATABASE):
        assert "baselines-to-export" in WizardSteps(procedure=procedure).names


def test_local_database_name_appends_the_help_suffix() -> None:
    assert local_database_name("EPPM_PROD") == f"EPPM_PROD{LOCAL_DATABASE_SUFFIX}"
    with pytest.raises(ExchangeError, match="SOURCE_DATABASE_REQUIRED"):
        local_database_name("   ")


def test_xml_check_in_must_pick_an_import_action() -> None:
    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    # p.3 step 4 collects the action, so the rule is judged one window past it.
    past_action = _step_after(Procedure.CHECK_IN_XML, "import-action")
    with pytest.raises(ExchangeError, match="IMPORT_ACTION_REQUIRED"):
        _document(
            procedure=Procedure.CHECK_IN_XML,
            selection=selection,
            target=Target.XML,
            step_index=past_action,
        ).validate()
    _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.REPLACE_EXISTING,
        step_index=past_action,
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
    assert consequence.local_database_export_bypasses_security_profile is True


def test_check_in_consequences_are_the_page_one_rules() -> None:
    """All five come from the bulleted list at the foot of p.1, not from the wizard steps."""

    consequence = CheckInConsequence()
    assert consequence.project_calendar_data_replaced_not_merged is True
    assert consequence.global_calendar_data_imported is False
    assert consequence.local_database_check_in_is_atomic is True
    assert consequence.local_database_resource_security_honored is False
    assert consequence.local_database_check_in_respects_admin_preferences is False


# ---------------------------------------------------------------- quote gate
#
# A citation is only as good as the sentence behind it, and one paraphrase dressed as a quote was
# caught in this chapter on 2026-12-10. So every span the module puts in double quotes is looked up
# in the corpus itself, whitespace-normalised because Help's lines wrap mid-sentence.

_QUOTED = re.compile(r'"([^"]{26,})"', re.S)
_TOKEN_PREFIX = re.compile(r'^[a-zA-Z]*("""|\'\'\'|"|\')')


def _prose_spans(source: str) -> list[str]:
    """Double-quoted spans inside docstrings and comments, and nowhere else.

    Three things this has to get right, each learned on this chapter. Tokenizing instead of grepping
    the file, because a bare regex pairs the closing delimiter of one docstring with the opening one
    of the next. Scanning each token on its own rather than one joined prose blob, for the same
    reason with quotes. And merging only *consecutive* comment lines, because Help's quotations are
    wrapped across a comment run and a quote opened on one line and closed on the next is invisible
    to a line-by-line scan.
    """

    import io
    import tokenize

    spans: list[str] = []
    comment_run: list[str] = []
    previous_line = 0

    def flush() -> None:
        if comment_run:
            spans.extend(_QUOTED.findall(" ".join(comment_run)))
            comment_run.clear()

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            if token.start[0] != previous_line + 1:
                flush()
            comment_run.append(token.string.lstrip("#:").strip())
            previous_line = token.end[0]
            continue
        flush()
        if token.type == tokenize.STRING:
            text = token.string
            opening = _TOKEN_PREFIX.match(text)
            if not opening:
                continue
            fence = opening.group(1)
            body = text[len(opening.group(0)) :]
            if body.endswith(fence):
                body = body[: -len(fence)]
            spans.extend(_QUOTED.findall(body))
    flush()
    return spans


def _normalise(text: str) -> str:
    """Whitespace is Help's line wrapping, not a difference; so are its quote glyphs."""

    return re.sub(r"[\u2018\u2019\u201c\u201d\"']+", "", re.sub(r"\s+", " ", text)).strip().lower()


def _chapter_text() -> str:
    joined = "\n".join(_chunks()[CH13_FIRST_CHUNK : CH13_FIRST_CHUNK + CH13_PAGE_COUNT])
    return _normalise(joined)


def test_every_quoted_span_in_the_module_is_verbatim_help_text() -> None:
    source = MODULE_SOURCE.read_text(encoding="utf-8")
    chapter = _chapter_text()
    checked = 0
    for span in _prose_spans(source):
        # An ellipsis claims no contiguity, and a brace means an f-string interpolation, not Help.
        # Constants drop out on the word count: no sentence fits in two words.
        if "..." in span or "…" in span or "{" in span:
            continue
        if len(span.split()) < 3:
            continue
        # Prose that sits *between* two citations, which is what an unbalanced pair of quotation
        # marks yields: Help's own sentences never begin or end with a space.
        if not span[0].strip() or not span[-1].strip():
            continue
        assert _normalise(span) in chapter, f"not Help's wording: {span!r}"
        checked += 1
    assert checked >= 8, f"only {checked} verbatim quotes left in the module"


def test_global_data_effect_matches_page_four() -> None:
    assert _document().global_data_effect() == {
        "existing_global_data_updated": False,
        "new_global_data_added": True,
    }


def test_the_currency_window_is_a_branch_of_the_register_not_a_refusal() -> None:
    """p.3 step 7: "If you are connected to a P6 EPPM database, select the currency for the projects in
    the Currency Type dialog box."

    The connection was gated by refusing the hop onto the window, while the only control that sets it
    sat on that window — so the XML check-in could not be walked to Finish by anyone. Help's sentence is
    about which windows exist, so the register carries it: no connection, no window.
    """

    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    plain = WizardSteps(procedure=Procedure.CHECK_IN_XML)
    connected = WizardSteps(procedure=Procedure.CHECK_IN_XML, connected_to_eppm=True)
    assert "currency-type" not in plain.names
    # The window is inserted between the declaration and Finish, so no window already walked shifts.
    assert connected.names.index("currency-type") == len(plain.names) - 1
    assert connected.names[-1] == plain.names[-1] == "finish"
    # Only this procedure has the conditional window; the other three registers are fixed.
    for procedure in (
        Procedure.CHECK_OUT_XML,
        Procedure.CHECK_OUT_LOCAL_DATABASE,
        Procedure.CHECK_IN_LOCAL_DATABASE,
    ):
        assert WizardSteps(procedure=procedure).names == WizardSteps(
            procedure=procedure, connected_to_eppm=True
        ).names
    # A disconnected document reaches Finish, which is the deployed preview's own state.
    disconnected = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        connected_to_eppm=False,
        step_index=len(plain.names) - 1,
    )
    disconnected.validate()
    assert disconnected.steps().at_finish is True
    assert disconnected.steps().can_advance is False
    # Connected, the same walk passes through the dialog the flag put there.
    joined = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        connected_to_eppm=True,
        step_index=connected.names.index("currency-type"),
    )
    joined.validate()
    assert joined.steps().current == "currency-type"
    assert joined.steps().at_finish is False
    # And a walk standing on the window loses it when the connection is taken back, landing on the last
    # window that still exists rather than past the end of the register.
    taken_back = WizardSteps(
        procedure=Procedure.CHECK_IN_XML, index=connected.names.index("currency-type")
    )
    assert taken_back.current == "finish"
    assert taken_back.at_finish is True
    over_claimed = WizardSteps(procedure=Procedure.CHECK_IN_XML, index=99)
    assert over_claimed.current == "finish"


def test_the_currency_window_selects_a_currency_the_dictionary_offers() -> None:
    """Step 7 of p.3 asks for a selection: "select the currency for the projects in the Currency
    Type dialog box". A window with a heading and no control is the decorative shape this unit is not
    allowed to ship, so the dialog collects a code and the contract owes it once the walk is past it.
    """

    names = WizardSteps(procedure=Procedure.CHECK_IN_XML, connected_to_eppm=True).names
    on_window = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"})),
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        connected_to_eppm=True,
        available_currencies=("USD", "IRR"),
        step_index=names.index("currency-type"),
    )
    # Standing on the window is legal: the answer belongs to it, not to the walk before it.
    on_window.validate()
    assert on_window.check_in_summary()["currency_type"] is None
    owed = replace(on_window, step_index=len(names) - 1)
    with pytest.raises(ExchangeError, match="CURRENCY_TYPE_REQUIRED"):
        owed.validate()
    with pytest.raises(ExchangeError, match="CURRENCY_TYPE_NOT_OFFERED:EUR"):
        replace(owed, currency_type="EUR").validate()
    chosen = replace(owed, currency_type="IRR")
    chosen.validate()
    summary = chosen.check_in_summary()
    assert summary["currency_type"] == "IRR"
    assert summary["currency_type_offered"] is True
    # An unreadable dictionary strands nobody: with nothing to select, Finish is not gated on an
    # answer the wizard never offered, and the summary records that no list reached the window.
    blind = replace(on_window, available_currencies=(), step_index=len(names) - 1)
    blind.validate()
    assert blind.check_in_summary()["currency_type_offered"] is False
    # The obligation is the XML check-in's own: a checked-out walk never owes a currency, and neither
    # does the disconnected XML check-in, whose register has no such window.
    check_out = _document(step_index=len(WizardSteps(procedure=Procedure.CHECK_OUT_XML).names) - 1)
    check_out.validate()
    assert check_out.check_out_summary()["exchanges_data"] is True
    disconnected = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"})),
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        connected_to_eppm=False,
        available_currencies=("USD", "IRR"),
        step_index=len(WizardSteps(procedure=Procedure.CHECK_IN_XML).names) - 1,
    )
    disconnected.validate()
    assert disconnected.check_in_summary()["currency_type"] is None


def test_next_and_prev_keep_the_windows_the_connection_granted() -> None:
    """The connection belongs to the road, not to the window it opens.

    Rebuilding the register without it at the hop is the shape that made the connected check-in return
    a successful Next which never moved: the short register ends one window earlier, so the clamp
    silently put the walk back on Currency Type and Finish became unreachable.
    """

    connected = WizardSteps(
        procedure=Procedure.CHECK_IN_XML,
        index=WizardSteps(procedure=Procedure.CHECK_IN_XML, connected_to_eppm=True).names.index(
            "currency-type"
        ),
        connected_to_eppm=True,
    )
    assert connected.names.index("currency-type") == len(connected.names) - 2
    forward = connected.next()
    assert forward.connected_to_eppm is True
    assert forward.names == connected.names
    assert forward.current == "finish" and forward.at_finish is True
    with pytest.raises(ExchangeError, match="NO_NEXT_WINDOW"):
        forward.next()
    back = forward.prev()
    assert back.names == connected.names
    assert back.current == "currency-type"
    # The short register still ends where it did, and Prev off the first window is still a refusal.
    plain = WizardSteps(procedure=Procedure.CHECK_IN_XML)
    assert plain.next().names == plain.names
    assert plain.next().current == plain.names[1]
    with pytest.raises(ExchangeError, match="NO_PREVIOUS_WINDOW"):
        plain.prev()


def test_an_un_offered_currency_is_refused_at_the_window_that_offers_it() -> None:
    """The edit route carries the selection, so a code outside the dictionary is a defect in flight.

    ``past()`` decides when an answer is owed; a value submitted while the user stands on the window
    that would show it is already in scope, and storing it to refuse at the next hop would let the
    draft carry a currency the dictionary never named.
    """

    names = WizardSteps(procedure=Procedure.CHECK_IN_XML, connected_to_eppm=True).names
    on_window = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"})),
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        connected_to_eppm=True,
        available_currencies=("USD", "IRR"),
        step_index=names.index("currency-type"),
    )
    with pytest.raises(ExchangeError, match="CURRENCY_TYPE_NOT_OFFERED:EUR"):
        replace(on_window, currency_type="EUR").validate()
    on_window.validate()
    replace(on_window, currency_type="IRR").validate()
    # Back on the previous window the draft may still hold the code it carried there, because the walk
    # is being navigated, not answered; the obligation resumes the moment the window is left.
    before = replace(on_window, step_index=names.index("currency-type") - 1)
    before.validate()


def test_unsupported_contract_id_is_refused() -> None:
    with pytest.raises(ExchangeError, match="UNSUPPORTED_CONTRACT"):
        _document(contract="p6-remote-exchange.v0").validate()


# ---------------------------------------------------------------- amendments
#
# These four rules arrived after the chapter was re-read line by line, and each one is a place where
# a plausible-looking wizard would have been wrong in a way the earlier tests could not see.


def test_a_local_database_check_out_has_to_name_the_database_it_came_from() -> None:
    """p.2 names the file after "the database you are checking out from", not after the project."""

    selection = ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"}))
    credential = LocalDatabaseCredential(new_password="s3cret", confirm_password="s3cret")
    past_credentials = _step_after(Procedure.CHECK_OUT_LOCAL_DATABASE, "local-database-credentials")
    unnamed = _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=selection,
        target=Target.LOCAL_DATABASE,
        credential=credential,
        step_index=past_credentials,
    )
    with pytest.raises(ExchangeError, match="SOURCE_DATABASE_REQUIRED"):
        unnamed.validate()
    named = _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=selection,
        target=Target.LOCAL_DATABASE,
        credential=credential,
        source_database="EPPM_PROD",
        step_index=past_credentials,
    )
    named.validate()
    assert named.local_database() == "EPPM_PROD_Local"
    # And on the window that collects it the wizard is still allowed to be blank.
    _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=selection,
        target=Target.LOCAL_DATABASE,
        step_index=WizardSteps(procedure=Procedure.CHECK_OUT_LOCAL_DATABASE).names.index(
            "local-database-credentials"
        ),
    ).validate()


def test_the_baselines_window_is_named_for_its_direction() -> None:
    """p.2 exports baselines, p.4 imports them; one window name for both would be a fiction."""

    check_in = WizardSteps(procedure=Procedure.CHECK_IN_LOCAL_DATABASE).names
    check_out = WizardSteps(procedure=Procedure.CHECK_OUT_XML).names
    assert "baselines-to-export" in check_out and "baselines-to-import" not in check_out
    assert "baselines-to-import" in check_in and "baselines-to-export" not in check_in


def test_a_check_in_carries_the_p_one_consequences() -> None:
    """Four of the p.1 bullets describe the check-in, and no wizard step reveals any of them."""

    consequence = CheckInConsequence()
    assert consequence.project_calendar_data_replaced_not_merged is True
    assert consequence.global_calendar_data_imported is False
    assert consequence.local_database_check_in_is_atomic is True
    assert consequence.local_database_resource_security_honored is False
    assert consequence.local_database_check_in_respects_admin_preferences is False
    assert _document(
        procedure=Procedure.CHECK_OUT_LOCAL_DATABASE,
        selection=ProjectSelection(project_ids=("p-1",), open_project_ids=frozenset({"p-1"})),
        target=Target.LOCAL_DATABASE,
        credential=LocalDatabaseCredential(new_password="a1", confirm_password="a1"),
        source_database="EPPM_PROD",
    ).check_out_summary()["local_databases"] == ["EPPM_PROD_Local"]


def test_a_check_in_summary_declares_the_login_window_xml_does_not_have() -> None:
    selection = ProjectSelection(project_ids=("p-1",), checked_out_ids=frozenset({"p-1"}))
    local = _document(
        procedure=Procedure.CHECK_IN_LOCAL_DATABASE,
        selection=selection,
        step_index=1,
        import_action=ImportAction.UPDATE_EXISTING,
    )
    xml = _document(
        procedure=Procedure.CHECK_IN_XML,
        selection=selection,
        target=Target.XML,
        import_action=ImportAction.UPDATE_EXISTING,
        step_index=1,
    )
    assert local.check_in_summary()["local_database_login_required"] is True
    assert xml.check_in_summary()["local_database_login_required"] is False
    assert xml.check_in_summary()["global_data_effect"] == {
        "existing_global_data_updated": False,
        "new_global_data_added": True,
    }


# ---------------------------------------------------------------- architecture
#
# The chapter is only worth its citations if the route family that serves them cannot contradict
# them. These four gates are what TRK-002 left behind as policy, applied before the first handler ran.


def test_each_procedure_heading_is_grepped_from_the_page_that_carries_it() -> None:
    """The catalogue publishes these strings, so the corpus must carry each one on that page."""

    chunks = _chunks()
    for procedure, (heading, page) in HELP_HEADINGS.items():
        assert 1 <= page <= CH13_PAGE_COUNT, (procedure, page)
        chunk = chunks[CH13_FIRST_CHUNK + page - 1]
        assert _footer(chunk)[0] == page, (procedure, page)
        assert _normalise(heading) in _normalise(chunk), (procedure, page, heading)


def test_transport_decides_nothing_in_the_exchange_family() -> None:
    """The routes module moves bytes; the contract, the gate registry and the services decide.

    It fails for the reason TRK-002 learned: a family that opens its own SQL, or invents its own
    privilege name, is a second implementation nobody audits.
    """

    routes = ROUTES_SOURCE.read_text(encoding="utf-8")
    assert not re.search(r"\bINSERT INTO\b|\bUPDATE \w+ SET\b|\bCOMMIT\b", routes)
    assert "sqlite3" not in routes and "psycopg" not in routes
    assert not re.search(r"^\s+_[A-Z]+_DENIED\s*=", routes, re.M), "a transport-invented error code"
    assert "set_project_checkout(" in routes, "Finish has to move the lease through the lifecycle API"
    assert "P6MappingFormat.PRIMAVERA_XML" in routes, "the payload comes from the interchange API"
    assert "ExchangeError" in routes


def test_the_gate_rule_for_remote_exchange_is_honest() -> None:
    """A rule pointing at the wrong box silently widens every account that hits the route."""

    from construction_pm.privilege_gates import GATE_RULES, PRIVILEGE_BY_KEY, route_privilege

    rule = next(item for item in GATE_RULES if item.namespace == REMOTE_EXCHANGE_NAMESPACE)
    assert rule.key in PRIVILEGE_BY_KEY
    base = "/api/projects/p-1/p6/remote-exchange/sessions"

    def resolved(body: dict) -> object:
        return route_privilege("POST", base, json.dumps(body).encode(), project_id="p-1")

    assert resolved({"procedure": "check-out-xml"}).key == rule.key
    assert resolved({"procedure": "check-in-xml", "import_action": "update-existing"}).key == (
        "project.add_edit_activities_except_relationships"
    )
    # p.3 gives Replace an existence that Update Existing does not: it deletes rows first.
    assert resolved({"procedure": "check-in-xml", "import_action": "replace-existing"}).key == (
        "project.delete_activities"
    )
    # An unreadable body is not a request to move project data, so it keeps the rule's own box and
    # the wizard refuses it for its own reasons.
    assert route_privilege("POST", base, b"{", project_id="p-1").key == rule.key


def test_the_routes_module_quotes_help_only_where_the_contract_already_did() -> None:
    """No second copy of a citation, because a second copy is a second thing to get wrong."""

    routes = ROUTES_SOURCE.read_text(encoding="utf-8")
    quoted = {
        _normalise(span)
        for span in _prose_spans(routes)
        if len(span.split()) >= 3 and span[0].strip() and span[-1].strip()
    }
    chapter = _chapter_text()
    for span in quoted:
        assert span in chapter, f"not Help's wording: {span[:70]!r}"

