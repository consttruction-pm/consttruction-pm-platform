"""EXPENSE-HELP-BASIS - every expense cite in the write envelope resolves to one page of one corpus.

Why this file exists: ``ai_action_expense_tools`` publishes a ``help_basis`` that makes two claims at
once -- that Version 26 Help prints the expense write path, and that four of the inputs the tools
demand are CUBI's own. Both are the kind of sentence that goes stale silently, and this family has a
precedent for it: the risk envelope used to quote bare ``p.189``/``p.191`` numbers taken from the
companion guide while presenting them as "v26" (see ``tests/test_risk_help_basis_v26.py``). So each leg
here re-derives one row from the committed archive: the printed footer and the document code from the
cited chunk of ``pages.txt``, the chapter and the span from ``outline.json``, the quoted sentence from
the page itself, and each ``documented``/``extension`` verdict from the probe tokens it claims.

Two rows are deliberately outside the ordinary legs, and this file proves the exception rather than
smoothing it over. ``expenses_tab_activity_details`` (chunk 760) is a page of a document whose outline
the archive does not carry -- no entry in ``outline.json`` reaches page 520 -- so its heading is printed
on the chunk before it and its ``chapter`` is the surface name, not an outline parent.
``project_default_cost_account`` (chunk 256) carries a title the outline uses twice, and its printed
running head belongs to the *next* chapter, so the chapter is read from the outline entry that owns the
cited page instead of from the head.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from construction_pm.ai_action_expense_tools import (
    EXPENSE_CREATE_FIELDS,
    EXPENSE_DELETE_FIELDS,
    EXPENSE_DELETE_FIELD_AUDIT,
    EXPENSE_DELETE_UNDOCUMENTED,
    EXPENSE_HELP_FIELD_AUDIT,
    EXPENSE_HELP_TOPICS,
    EXPENSE_HELP_UNDOCUMENTED,
)

ROOT = Path(__file__).resolve().parents[1]
HELP = ROOT / "docs" / "reference" / "help"

#: The document code each archived corpus prints in its own footer, measured from the pages below.
CORPUS_BY_DOCUMENT = {"G57535-02": "engineering-v26", "G57529-01": "user-guide-v26"}
PRINTED = re.compile(r"^Page \d+ of \d+$")

#: The rows whose outline chain the archive cannot supply, each with the leg that replaces it.
UNOUTLINED = ("expenses_tab_activity_details",)
#: The row whose printed chunk carries a different chapter's running head.
HEAD_EXEMPT = ("project_default_cost_account",)

TAB_PAGE = 760
TAB_TITLE = "Expenses tab - Activity Details"
CHAPTER = "Adding Expenses and Entering Cost Information for Activities"

#: ``create`` is the chapter's create pages (the overview, both Add procedures, and the tab pages the
#: create procedure defers its field list to); ``chapter`` adds the Delete procedures; ``tab`` is the
#: Expenses-tab reference page, which is where the cost identities are printed; ``user`` is the
#: companion guide's own Add procedure.
SCOPE_PAGES = {"create": range(250, 254), "chapter": range(250, 255), "tab": range(760, 761)}


def _pages(slug: str) -> list[str]:
    """The document's pages, whitespace-normalised so a wrapped sentence compares whole."""

    return [
        " ".join(chunk.split())
        for chunk in (HELP / slug / "pages.txt").read_bytes().decode("utf-8", errors="replace").split("\f")
    ]


def _outline(slug: str) -> list[dict]:
    return json.loads((HELP / slug / "outline.json").read_text(encoding="utf-8"))["entries"]


def _slug(entry: dict) -> str:
    slug = CORPUS_BY_DOCUMENT.get(str(entry["document"]))
    assert slug is not None, "cite names a document no archived corpus prints: %r" % entry["document"]
    return slug


def _chunk(entry: dict) -> str:
    return _pages(_slug(entry))[int(entry["page_index"]) - 1]


def _scope(text_key: str) -> str:
    if text_key == "user":
        return _pages("user-guide-v26")[122]
    indices = SCOPE_PAGES[text_key]
    pages = _pages("engineering-v26")
    return " ".join(pages[i - 1] for i in indices)


def _candidates(slug: str, title: str) -> list[dict]:
    """Every outline entry that carries ``title``, with the span and the chain it sits in.

    A title can appear twice in this corpus -- *Set the project default cost account* is both a
    Chapter-4 heading and a Cost Accounts procedure inside the expenses chapter -- so the cite is
    matched against each candidate rather than against the first one.
    """

    entries = _outline(slug)
    found: list[dict] = []
    for position, item in enumerate(entries):
        if str(item.get("title", "")) != title:
            continue
        page = int(item.get("page", 0))
        following = [int(nxt.get("page", 0)) for nxt in entries[position + 1:]
                     if int(nxt.get("page", 0)) >= page]
        chain: dict[int, str] = {}
        for back in entries[: position + 1]:
            chain[int(back.get("depth", 0))] = str(back.get("title", ""))
        depth = int(item.get("depth", 0))
        found.append({
            "page": page,
            "depth": depth,
            "span": (page, following[0] if following else page),
            "chapter": chain.get(1, ""),
            "parent": chain.get(depth - 1, ""),
        })
    return found


def test_the_cited_page_prints_the_footer_and_the_document_it_claims() -> None:
    """No cite borrows another page's number: each chunk carries its own footer and its own doc code."""

    for name, entry in EXPENSE_HELP_TOPICS.items():
        slug = _slug(entry)
        pages = _pages(slug)
        index = int(entry["page_index"])
        assert 1 <= index < len(pages), "%s cites page %d of a %d-page archive" % (
            name, index, len(pages))
        chunk = pages[index - 1]
        assert chunk, "%s cites an empty chunk" % name
        assert PRINTED.match(str(entry["printed"])), "%s footer is not an address: %r" % (
            name, entry["printed"])
        assert entry["printed"] in chunk, "%s cites %s, which %s page %d does not print" % (
            name, entry["printed"], slug, index)
        assert entry["document"] in chunk, "%s claims %s, which page %d does not print" % (
            name, entry["document"], index)
        assert "Copyright" in chunk and "2026" in chunk, (
            "%s cites a chunk with no Help footer block, so its page number is unanchored" % name)
        assert set(entry) == {"document", "chapter", "title", "page_index", "printed", "help_wording"}, name


def test_the_quoted_wording_is_on_the_page_that_is_cited() -> None:
    """Each ``help_wording`` was read off this page, so a page that moves takes its quote with it."""

    for name, entry in EXPENSE_HELP_TOPICS.items():
        assert entry["help_wording"] in _chunk(entry), "%s quotes %r, which page %s does not print" % (
            name, entry["help_wording"], entry["page_index"])
    for audit, label in ((EXPENSE_HELP_FIELD_AUDIT, "field"), (EXPENSE_DELETE_FIELD_AUDIT, "delete")):
        for name, entry in audit.items():
            for topic_key, fragment in entry["help_wording"]:
                assert str(topic_key) in EXPENSE_HELP_TOPICS, "%s %s cites an unknown topic" % (
                    label, name)
                assert fragment in _chunk(EXPENSE_HELP_TOPICS[str(topic_key)]), (
                    "%s %s quotes %r, which its topic page does not print" % (label, name, fragment))


def test_a_cited_page_sits_inside_its_help_titles_own_span() -> None:
    """The title is a real outline entry and the cited page belongs to that topic, not its neighbour.

    ``enter_cost_information`` is the case this leg exists for: the heading is entered on printed p.58
    and its steps run on p.59, so the cite must be inside the topic's span without pretending the
    outline has a second entry for it. ``delete_expenses`` is the mirror image -- its heading sits at
    the foot of p.59 while the three steps are printed on p.60.
    """

    for name, entry in EXPENSE_HELP_TOPICS.items():
        if name in UNOUTLINED:
            continue
        title = str(entry["title"])
        index = int(entry["page_index"])
        candidates = _candidates(_slug(entry), title)
        assert candidates, "%s names a title absent from %s: %r" % (name, _slug(entry), title)
        inside = [item for item in candidates if item["span"][0] <= index <= item["span"][1]]
        assert inside, "%s cites page %d, outside every span of %r %s" % (
            name, index, title, [item["span"] for item in candidates])
        matched = [item for item in inside if item["chapter"] == entry["chapter"]]
        assert matched, "%s cites %r under %r, but every outline entry for that page sits under %s" % (
            name, title, entry["chapter"], sorted({item["chapter"] for item in inside}))


def test_the_chapter_key_is_the_outlines_own_chapter_of_the_cited_page() -> None:
    """``chapter`` is derived from the corpus outline, never from a printed running head.

    That distinction is what makes the default-account row honest: the create chapter's pages print the
    chapter title as a head, chunk 256 prints the *next* chapter's head instead, and the outline keeps
    the procedure under the expenses chapter in both cases.
    """

    for name, entry in EXPENSE_HELP_TOPICS.items():
        if name in UNOUTLINED:
            continue
        index = int(entry["page_index"])
        inside = [item for item in _candidates(_slug(entry), str(entry["title"]))
                  if item["span"][0] <= index <= item["span"][1]]
        assert entry["chapter"] in {item["chapter"] for item in inside}, (
            "%s: %r is not the outline chapter of %r at page %d: %s" % (
                name, entry["chapter"], entry["title"], index,
                [(item["chapter"], item["parent"]) for item in inside]))


def test_the_create_pages_print_the_chapter_they_are_cited_under() -> None:
    """Excepting the one row this file names, a cited chunk carries its chapter as a running head."""

    for name, entry in EXPENSE_HELP_TOPICS.items():
        if name in UNOUTLINED or name in HEAD_EXEMPT:
            continue
        assert entry["chapter"] in _chunk(entry), "%s cites a page not headed %r" % (
            name, entry["chapter"])
    default = EXPENSE_HELP_TOPICS["project_default_cost_account"]
    chunk = _chunk(default)
    assert CHAPTER not in chunk, "the default-account page now prints its chapter; this exemption moved"
    assert "Adding Activity Steps" in chunk, chunk[:160]
    assert "Cost Account field" in chunk and default["help_wording"] in chunk


def test_the_expenses_tab_page_lies_outside_the_archives_outline_and_says_so() -> None:
    """The one cite the outline cannot corroborate, proved from both directions.

    The module's topic note claims the archive's outline stops before this document's pages. That is
    checked here, along with the heading sitting on the previous chunk and the cost identities on the
    cited one -- so if a future corpus export does outline this document, this leg fails and the row
    has to be rewritten rather than quietly agreeing with itself.
    """

    entries = _outline("engineering-v26")
    pages = _pages("engineering-v26")
    assert max(int(item.get("page", 0)) for item in entries) < TAB_PAGE, (
        "the outline now reaches the tab page; the row's chapter is derivable and this exemption ends")
    row = EXPENSE_HELP_TOPICS["expenses_tab_activity_details"]
    assert not [item for item in entries if int(item.get("page", 0)) == TAB_PAGE]
    assert not [item for item in entries if TAB_TITLE in str(item.get("title", ""))]
    assert row["chapter"] == row["title"] == TAB_TITLE, row
    assert TAB_TITLE in pages[TAB_PAGE - 2] and pages[TAB_PAGE - 2].count(TAB_TITLE) == 1
    assert "Page 23 of 79" in pages[TAB_PAGE - 2]
    assert TAB_TITLE not in pages[TAB_PAGE - 1]
    assert "Page 24 of 79" in pages[TAB_PAGE - 1] and "G57535-02" in pages[TAB_PAGE - 1]


def test_the_two_corpora_stay_named_apart() -> None:
    """Only the primary Help carries the chapter; the companion guide is one named cite, not a blend."""

    engineering = {n: e for n, e in EXPENSE_HELP_TOPICS.items() if e["document"] == "G57535-02"}
    guide = {n: e for n, e in EXPENSE_HELP_TOPICS.items() if e["document"] == "G57529-01"}
    assert len(engineering) == 12 and len(guide) == 1, (sorted(engineering), sorted(guide))
    assert set(guide) == {"user_guide_add_expenses"}
    assert guide["user_guide_add_expenses"]["page_index"] == 123
    assert guide["user_guide_add_expenses"]["printed"] == "Page 32 of 50"
    assert all(str(entry["chapter"]) == CHAPTER for name, entry in engineering.items()
               if name != "expenses_tab_activity_details"), sorted(
                   {str(e["chapter"]) for e in engineering.values()})
    ordered = sorted(int(e["page_index"]) for e in engineering.values())
    assert ordered == [250, 250, 251, 252, 252, 253, 253, 253, 254, 254, 256, 760], ordered
    assert [n for n, e in EXPENSE_HELP_TOPICS.items() if int(e["page_index"]) == 254] == [
        "delete_expenses", "delete_expenses_activities_window"], (
        "both printed delete procedures share p.60 of 68; a fourth row there means the chapter moved")


def test_the_field_audit_and_the_extension_tuple_cannot_drift_apart() -> None:
    """``documented`` means the probe is in the cited scope; ``extension`` means the label is nowhere."""

    verdicts = {name: str(entry["verdict"]) for name, entry in EXPENSE_HELP_FIELD_AUDIT.items()}
    assert EXPENSE_HELP_UNDOCUMENTED == tuple(
        name for name, verdict in verdicts.items() if verdict == "extension"), EXPENSE_HELP_UNDOCUMENTED
    assert set(EXPENSE_HELP_FIELD_AUDIT) == set(EXPENSE_CREATE_FIELDS), sorted(EXPENSE_HELP_FIELD_AUDIT)
    assert sorted(EXPENSE_HELP_UNDOCUMENTED) == ["currency", "expense_date", "expense_id", "wbs_id"]
    scopes = {key: _scope(key) for key in ("create", "chapter", "tab", "user")}
    for name, entry in EXPENSE_HELP_FIELD_AUDIT.items():
        scope = str(entry["scope"])
        assert scope in scopes, (name, scope)
        text = scopes[scope]
        probes = tuple(entry.get("probe", ()))
        absent = tuple(entry.get("absent", ()))
        if entry["verdict"] == "documented":
            assert probes and all(token in text for token in probes), (
                "%s is documented without its input sentence in %r" % (name, scope))
            assert not absent, "%s is documented yet carries absent tokens: %s" % (name, absent)
            assert "reason" not in entry, name
        else:
            assert absent and not [token for token in absent if token in scopes["create"]
                                   or token in scopes["chapter"] or token in scopes["tab"]
                                   or token in scopes["user"]], (
                "%s is an extension whose label Help does print somewhere in the four scopes" % name)
            assert str(entry.get("reason", "")).strip(), "%s is an extension with no reason" % name
            assert str(entry["topic"]) in EXPENSE_HELP_TOPICS, name
    assert sum(1 for verdict in verdicts.values() if verdict == "documented") == 11, verdicts


def test_the_remaining_cost_equation_is_printed_only_on_the_tab_page() -> None:
    """The one documented field whose sentence is not in the create chapter, which is why it is scoped
    to the tab page instead of being quoted from a chapter that does not print it."""

    equation = (
        "(Remaining Cost = Budgeted or Planned Cost - Actual Cost) To change an expense's remaining "
        "cost, double-click it."
    )
    at_completion = (
        "At Completion Cost: Lists the at completion cost for each of the selected activity's "
        "expenses. (At Completion Cost = Remaining Cost + Actual Cost) To change an expense's at "
        "complete cost, double-click it."
    )
    tab = _scope("tab")
    assert equation in tab and at_completion in tab
    assert equation not in _scope("chapter"), (
        "the create chapter now prints the remaining equation; the tab cite stops being load-bearing")
    assert EXPENSE_HELP_FIELD_AUDIT["remaining_amount"]["scope"] == "tab"
    assert EXPENSE_HELP_FIELD_AUDIT["remaining_amount"]["probe"] == (equation,)
    overview = EXPENSE_HELP_TOPICS["expenses_overview"]
    assert overview["help_wording"] in _scope("create"), overview["help_wording"]


def test_the_delete_verdicts_are_read_off_the_printed_procedures() -> None:
    """Neither delete procedure names a revision or a reason, which is the whole extension claim.

    The claim tested is not "Help has no revision field" in the abstract -- it is that the create and
    delete chapter, read whole, never prints either label, while the register refuses a write that
    omits the revision it was read at (COST_REVISION_CONFLICT) and journals the reason on the audit
    event that survives the row.
    """

    chapter = _scope("chapter")
    assert sorted(EXPENSE_DELETE_FIELD_AUDIT) == sorted(EXPENSE_DELETE_UNDOCUMENTED), (
        "the delete answer's cubi_extension list stops being the whole delete audit: a documented "
        "input would have to appear in one and not the other")
    assert set(EXPENSE_DELETE_FIELD_AUDIT) | {"expense_id"} == set(EXPENSE_DELETE_FIELDS)
    for name, audit in EXPENSE_DELETE_FIELD_AUDIT.items():
        assert str(audit["verdict"]) == "extension", (name, audit["verdict"])
        assert str(audit["scope"]) == "chapter", name
        absent = tuple(audit["absent"])
        assert absent and not [token for token in absent if token in chapter], (name, absent)
        assert str(audit["reason"]).strip(), name
        for topic_key, fragment in audit["help_wording"]:
            assert str(topic_key) in ("delete_expenses", "delete_expenses_activities_window"), name
            assert fragment in chapter, (name, fragment)
    assert "Click Yes." in chapter, "Help's own confirmation step moved off the delete page"
    for topic_key in ("delete_expenses", "delete_expenses_activities_window"):
        assert int(EXPENSE_HELP_TOPICS[topic_key]["page_index"]) == 254


def test_the_write_procedures_are_one_contiguous_read_of_the_chapter() -> None:
    """The create, accrual, category, cost and delete cites are chunks 250..254 of one document."""

    pages = _pages("engineering-v26")
    for index, footer in ((250, "Page 56 of 68"), (251, "Page 57 of 68"), (252, "Page 58 of 68"),
                          (253, "Page 59 of 68"), (254, "Page 60 of 68"), (256, "Page 62 of 68")):
        assert footer in pages[index - 1], (index, footer)
        assert "G57535-02" in pages[index - 1], index
    assert {str(EXPENSE_HELP_TOPICS[n]["printed"]) for n in EXPENSE_HELP_TOPICS
            if int(EXPENSE_HELP_TOPICS[n]["page_index"]) in range(250, 257)} == {
                "Page 56 of 68", "Page 57 of 68", "Page 58 of 68", "Page 59 of 68", "Page 60 of 68",
                "Page 62 of 68"}
    assert "Add: Adds an expense to the selected activity." in pages[TAB_PAGE - 1]
    assert "Delete: Deletes the selected expense." in pages[TAB_PAGE - 1]


def test_no_cite_relies_on_a_page_number_without_its_document() -> None:
    """The defect the risk family already had: a bare ``p.189`` with no document named beside it.

    Every expense cite carries a real Oracle document code and the whole footer its own page prints,
    so a reader of the envelope knows which archive to open, and each footer's total agrees with that
    archive: 68 pages for the engineering guide, 79 for the reference document the Expenses tab belongs
    to, 50 for the companion user guide.
    """

    for name, entry in EXPENSE_HELP_TOPICS.items():
        assert re.match(r"^G\d{5}-\d{2}$", str(entry["document"])), (name, entry["document"])
        assert CORPUS_BY_DOCUMENT[str(entry["document"])] == _slug(entry)
        footer = str(entry["printed"])
        assert re.match(r"^Page \d+ of \d+$", footer), (name, footer)
        printed_page, printed_total = (int(x) for x in re.findall(r"\d+", footer))
        assert printed_page <= printed_total, (name, footer)
        if entry["document"] == "G57529-01":
            assert printed_total == 50, (name, footer)
        elif name == "expenses_tab_activity_details":
            assert printed_total == 79, (name, footer)
        else:
            assert printed_total == 68, (name, footer)
