"""RISK-HELP-BASIS - every risk help cite in the write envelope resolves to one page of one corpus.

Why this file exists: ``risk.create`` and ``risk.update`` answered with
``"documented_in_v26": "Creating Risks p.189 / Responding to a risk p.191"``. Those two numbers are
outline positions in the *companion user guide* (G57529-01), presented as if they were page numbers of
"v26" with no document named, and the note above the constant asserted Help has no "Modifying a risk"
topic. Re-reading both corpora on 2026-12-22 with ``tools/help_pdf_lookup.py`` found the opposite: the
primary Help (G57535-02) prints *Modifying a risk*, *Deleting a risk* and *Responding to a risk* on one
page - its own footer says ``Page 53 of 61`` - and the companion guide genuinely has no Modifying
topic, which is exactly the mix-up the bare ``p.`` produced. The same procedure page also names
Category and Probability as inputs, so two of the four fields the module called ``cubi_extension``
contradicted the corpus's own sentences.

``risk.delete``, mounted on the same day the owner approved it, publishes the same derivation over the
*Deleting a risk* procedure: the page it cites is the page this file already proved carries three
topics, and the two inputs the delete path demands are read off what that procedure does not name.

The envelope now carries structured ``topics`` and ``fields`` in the shape the house already uses
(``comparisons_api.HELP_BASIS``, ``leveling_log_api``): document code, chapter, Help title, outline
page index, and the printed footer. Each leg below re-derives one of those from the committed
archive - the footer and the document code from the cited chunk of ``pages.txt``, the span from
``outline.json`` - so a cite that drifts, or a verdict flipped to flatter the tuple, turns red here
rather than in the assistant's answer.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from construction_pm.ai_action_risk_tools import (
    RISK_DELETE_FIELDS,
    RISK_DELETE_FIELD_AUDIT,
    RISK_DELETE_UNDOCUMENTED,
    RISK_HELP_FIELD_AUDIT,
    RISK_HELP_TOPICS,
    RISK_HELP_UNDOCUMENTED,
)

ROOT = Path(__file__).resolve().parents[1]
HELP = ROOT / "docs" / "reference" / "help"

#: The document code each archived corpus prints in its own footer, measured from the pages below.
CORPUS_BY_DOCUMENT = {"G57535-02": "engineering-v26", "G57529-01": "user-guide-v26"}
PRINTED = re.compile(r"^Page \d+ of \d+$")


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


def test_the_cited_page_prints_the_footer_and_the_document_it_claims() -> None:
    """No cite borrows another page's number: each chunk carries its own footer and its own doc code."""

    for name, entry in RISK_HELP_TOPICS.items():
        slug = _slug(entry)
        pages = _pages(slug)
        index = int(entry["page_index"])
        assert 1 <= index < len(pages), "%s cites page %d of a %d-page archive" % (name, index, len(pages))
        chunk = pages[index - 1]
        assert chunk, "%s cites an empty chunk" % name
        assert entry["printed"] in chunk, "%s cites %s but %s prints no such footer" % (
            name, entry["printed"], slug)
        assert entry["document"] in chunk, "%s claims %s, which page %d does not print" % (
            name, entry["document"], index)
        assert PRINTED.match(str(entry["printed"])), "%s footer is not an address: %r" % (
            name, entry["printed"])


def test_the_quoted_wording_is_on_the_page_that_is_cited() -> None:
    """Each ``help_wording`` was read off this page, so a page that moves takes its quote with it."""

    for name, entry in RISK_HELP_TOPICS.items():
        chunk = _pages(_slug(entry))[int(entry["page_index"]) - 1]
        assert entry["help_wording"] in chunk, "%s quotes %r, which page %s does not print" % (
            name, entry["help_wording"], entry["page_index"])


def test_a_cited_page_sits_inside_its_help_titles_own_span() -> None:
    """The title is a real outline entry and the cited page belongs to that topic, not its neighbour.

    ``creating_risks_procedure`` is the case this leg exists for: the *Creating Risks* heading lands at
    the foot of printed p.50 and its field list runs on p.51, so the cite must be inside the topic's
    span without pretending the outline has a second entry for it.
    """

    spans: dict[str, dict[str, tuple[int, int]]] = {}
    for slug in sorted(set(CORPUS_BY_DOCUMENT.values())):
        entries = _outline(slug)
        spans[slug] = {}
        for position, item in enumerate(entries):
            title = str(item.get("title", ""))
            page = int(item.get("page", 0))
            following = [int(nxt["page"]) for nxt in entries[position + 1:] if int(nxt.get("page", 0)) >= page]
            stop = following[0] if following else page
            if title not in spans[slug]:
                spans[slug][title] = (page, stop)
    for name, entry in RISK_HELP_TOPICS.items():
        title = str(entry["title"])
        assert title in spans[_slug(entry)], "%s names a title absent from %s: %r" % (
            name, _slug(entry), title)
        start, stop = spans[_slug(entry)][title]
        index = int(entry["page_index"])
        assert start <= index <= stop, "%s cites page %d, outside %r (outline %d..%d)" % (
            name, index, title, start, stop)


def test_the_two_corpora_stay_named_apart_and_the_extension_key_is_not_bare() -> None:
    """The defect in one assertion: only the primary Help documents *Modifying a risk*.

    The companion guide is not wrong for lacking it - it is a different document - but a note that
    says "Help" without naming which one reads as a claim about both, and that is how the tuple came
    to call a documented field an extension.
    """

    assert CORPUS_BY_DOCUMENT["G57535-02"] == "engineering-v26"
    assert [n for n, e in RISK_HELP_TOPICS.items() if e["document"] == "G57535-02"], (
        "the primary Help backs no risk cite")
    modifying = RISK_HELP_TOPICS["modifying_a_risk"]
    assert modifying["document"] == "G57535-02", modifying
    assert not [e for e in _outline("user-guide-v26") if "Modifying a risk" in str(e.get("title", ""))], (
        "the companion guide now prints a Modifying topic; the split this file records moved")
    assert RISK_HELP_TOPICS["user_guide_creating_risks"]["document"] == "G57529-01"
    assert RISK_HELP_TOPICS["user_guide_creating_risks"]["page_index"] == 189, (
        "189 is the outline position the old envelope quoted; it must survive as a named cite")
    assert RISK_HELP_TOPICS["user_guide_responding_to_a_risk"]["page_index"] == 191
    for name, entry in RISK_HELP_TOPICS.items():
        assert set(entry) >= {"document", "chapter", "title", "page_index", "printed", "help_wording"}, name


#: The pages the *Creating Risks* topic occupies in the primary Help: the heading on printed p.50 and
#: the field list on p.51, plus the scoring prose one page earlier that explains where impact comes from.
CREATE_PATH = ("risks_overview", "creating_risks", "creating_risks_procedure")


def test_the_field_audit_and_the_extension_tuple_cannot_drift_apart() -> None:
    """``RISK_HELP_UNDOCUMENTED`` is derived, and each verdict is the biconditional the corpus supports.

    The second half is the leg that indicts the old tuple. An input label is derived from the field's
    own name - ``In the <Field> field`` or ``In the <Field> list`` - and a field is documented exactly
    when one of those two appears somewhere in the create path. Category and Probability satisfy it, so
    listing them as CUBI Extension was a false statement about the corpus; title (Help: Name) and
    impact (Help: an overall impact value the application plots) do not, and stay.
    """

    verdicts = {name: str(entry["verdict"]) for name, entry in RISK_HELP_FIELD_AUDIT.items()}
    assert RISK_HELP_UNDOCUMENTED == tuple(
        name for name, verdict in verdicts.items() if verdict == "extension"), RISK_HELP_UNDOCUMENTED
    assert sorted(RISK_HELP_UNDOCUMENTED) == ["impact", "title"], (
        "the tuple is the extension view of the audit; a field the procedure names as an input does "
        "not belong in it: %s" % verdicts)

    create_path = " ".join(
        _pages(_slug(RISK_HELP_TOPICS[key]))[int(RISK_HELP_TOPICS[key]["page_index"]) - 1]
        for key in CREATE_PATH
    )
    for name, verdict in verdicts.items():
        labels = ("In the %s field" % name.capitalize(), "In the %s list" % name.capitalize())
        named = any(label in create_path for label in labels)
        assert named == (verdict == "documented"), (
            "%s is marked %r, but the create path %s it by an input label %s" % (
                name, verdict, "names" if named else "never names", list(labels)))

    for name, entry in RISK_HELP_FIELD_AUDIT.items():
        for topic_key, fragment in entry["help_wording"]:
            topic = RISK_HELP_TOPICS[str(topic_key)]
            chunk = _pages(_slug(topic))[int(topic["page_index"]) - 1]
            assert fragment in chunk, "%s quotes %r, which %s p.%s does not print" % (
                name, fragment, topic["document"], topic["page_index"])
        assert str(entry["topic"]) in RISK_HELP_TOPICS, "%s cites an unknown topic" % name
        if entry["verdict"] == "extension":
            assert str(entry.get("reason", "")).strip(), "%s is an extension with no reason" % name


def test_the_chapter_key_is_the_outlines_own_parent_of_the_title() -> None:
    """``chapter`` is derived from each corpus's outline chain, not from a printed running head.

    That distinction matters for the companion guide: its printed p.50 chunk carries the *next*
    chapter's running head while the outline keeps the topic under Chapter 7's risk chapter, so a head
    match would fail a correct cite.
    """

    parents: dict[str, dict[str, str]] = {}
    for slug in sorted(set(CORPUS_BY_DOCUMENT.values())):
        chain: dict[int, str] = {}
        parents[slug] = {}
        for item in _outline(slug):
            depth = int(item.get("depth", 0))
            chain[depth] = str(item.get("title", ""))
            parents[slug].setdefault(str(item.get("title", "")), chain.get(depth - 1, ""))
    for name, entry in RISK_HELP_TOPICS.items():
        assert parents[_slug(entry)].get(str(entry["title"])) == entry["chapter"], (
            "%s: %r is not the outline parent of %r in %s" % (
                name, entry["chapter"], entry["title"], _slug(entry)))


def test_the_delete_verdicts_are_read_off_the_printed_procedure() -> None:
    """Each delete verdict is a biconditional on the steps the Deleting procedure prints.

    The claim being tested is not "Help has no revision field" -- it is that the *cited page's own
    steps* for deleting name neither input, while the register refuses a write that omits them
    (``RISK_REVISION_CONFLICT``, risk_persistence.py:454-455; the audit reason, :458-460). If the
    corpus ever names one, this leg flips the verdict rather than letting the module keep it.
    """

    entry = RISK_HELP_TOPICS["deleting_a_risk"]
    chunk = _pages(_slug(entry))[int(entry["page_index"]) - 1]
    assert "Deleting a risk" in chunk and chunk.count("Deleting a risk") == 1, chunk[:200]
    procedure = chunk.split("Deleting a risk", 1)[1].split("Modifying a risk", 1)[0]
    # The procedure is three steps and ends in a confirmation click, which is the sentence the
    # tool's own description quotes as Help's human gate.
    assert "Click Yes." in procedure, procedure
    probes = {"expected_revision": ("revision", "version"), "reason": ("reason", "note", "comment")}
    for name, audit in RISK_DELETE_FIELD_AUDIT.items():
        printed = any(token in procedure.lower() for token in probes[name])
        assert printed == (audit["verdict"] == "documented"), (name, printed, audit["verdict"])
        for topic_key, fragment in audit["help_wording"]:
            assert topic_key == "deleting_a_risk", (name, topic_key)
            assert fragment in procedure, (name, fragment)
        if audit["verdict"] == "extension":
            assert str(audit.get("reason", "")).strip(), "%s is an extension with no reason" % name
    assert sorted(RISK_DELETE_FIELD_AUDIT) == sorted(RISK_DELETE_UNDOCUMENTED), (
        "the delete answer's cubi_extension list stops being the whole delete audit: a documented "
        "input would have to appear in one and not the other")
    assert set(RISK_DELETE_FIELD_AUDIT) | {"risk_id"} == set(RISK_DELETE_FIELDS), (
        "the delete audit no longer covers exactly the inputs the tool accepts")


def test_the_primary_help_pages_are_ordered_and_the_chapters_agree() -> None:
    """The engineering cites are one chapter read in sequence, so a shuffled cite shows up here."""

    engineering = {n: e for n, e in RISK_HELP_TOPICS.items() if e["document"] == "G57535-02"}
    assert {str(e["chapter"]) for e in engineering.values()} == {
        "Adding and Assigning Risks (P6 Professional Only)"}, engineering
    ordered = sorted(int(e["page_index"]) for e in engineering.values())
    assert ordered == [311, 312, 313, 315, 315, 315], ordered
    assert sum(1 for page in ordered if page == 315) == 3, (
        "Responding, Modifying and Deleting share one printed page (p.53 of 61) - that page is the "
        "whole reason the bare p.189/p.191 were wrong; a fourth topic there means the chapter moved")
    assert sorted(n for n, e in engineering.items() if int(e["page_index"]) == 315) == [
        "deleting_a_risk", "modifying_a_risk", "responding_to_a_risk"], engineering
    for name, entry in RISK_HELP_TOPICS.items():
        chunk = _pages(_slug(entry))[int(entry["page_index"]) - 1]
        assert "Copyright" in chunk and "2026" in chunk, (
            "%s cites a chunk carrying no Help footer block, so its page number is unanchored" % name)
    for name, entry in engineering.items():
        chunk = _pages("engineering-v26")[int(entry["page_index"]) - 1]
        assert entry["chapter"] in chunk, "%s cites a page not headed %r" % (name, entry["chapter"])
