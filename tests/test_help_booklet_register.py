"""The booklet register: which Help document a `G#####-##` id names, and which sheet a page number belongs to.

SC-28 closed 18 plural citations and left one row unresolved, `G57530-01 §5 pp.43-51` in
``src/construction_pm/scenario_api.py``. That row is not an unsupported claim; it is a citation the judge could not
place, because the committed checker scores every page number against the Engineering sheet. The Administration Guide
restarts its ``Page N of M`` footers every few booklet pages — its largest printed page is 25 — while carrying 84 PDF
pages, so `pp.43-51` cannot be a footer there and is a position in the file instead.

These tests hold the three things that distinguish the readings, all of them measured from the committed bytes rather
than from a remembered page count:

1. the document register (six corpora, the id each prints in its own running foot, the PDF page count its ``\\f``
   boundaries derive, and the footer series it actually prints);
2. the two readings of a bare number — footer versus PDF position — including the case the audit needed, that a page
   the footers never reach can still be read out of the sheet;
3. the identification rules: a page pair that only one booklet can hold names that booklet, a pair several booklets
   can hold names none, and a citation whose line does not repeat the document inherits the id its own file declares.

Named this way to stay outside the checker's citation scope (`scenario|e2e|reflection`), so the page numbers written
below cannot enter the census they are used to verify.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELP = ROOT / "docs" / "reference" / "help"
CHECKER = ROOT / "docs" / "workspace" / "evidence" / "sc22-citation-pairing-2026-12-13" / "enumerate-cites3.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    # registered before exec: `@dataclass` resolves its own module through sys.modules on 3.13, and a module loaded
    # purely by path is not there yet, which fails the class body rather than the import
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def hb():
    return load_module("help_booklets", ROOT / "tools" / "help_booklets.py")


@pytest.fixture(scope="module")
def docs(hb):
    return hb.booklets()


# ---------------------------------------------------------------- the register itself

def test_register_lists_the_committed_corpora_and_one_identity_each(docs):
    assert sorted(docs) == ["administration-v26", "engineering-v26", "licensing-v26", "reporting-guide-v26",
                            "user-guide-v26", "visualizer-help-v26"]
    for slug, bk in docs.items():
        assert bk.doc_ids, f"{slug} prints no Oracle document id in its own text"
        assert (HELP / slug / "pages.txt").is_file()
        # an id is identity only when the document repeats it; a companion mention must not outrank the running foot
        text = (HELP / slug / "pages.txt").read_bytes().decode("utf-8", "replace")
        counts = {i: text.count(i) for i in bk.doc_ids}
        assert counts[bk.doc_id] == max(counts.values()), f"{slug}: {counts}"


def test_each_id_names_exactly_one_corpus(docs):
    seen: dict[str, list[str]] = {}
    for slug, bk in docs.items():
        for doc_id in bk.doc_ids:
            seen.setdefault(doc_id, []).append(slug)
    primary = {bk.doc_id: slugs for bk in docs.values() for slugs in [seen[bk.doc_id]]}
    assert primary == {"G57530-01": ["administration-v26"], "G57535-02": ["engineering-v26"],
                       "G57533-01": ["licensing-v26"], "G57532-01": ["reporting-guide-v26"],
                       "G57529-01": ["user-guide-v26"], "G57536-01": ["visualizer-help-v26"]}
    assert all(len(v) >= 1 for v in primary.values())


def test_resolve_accepts_slug_and_id_and_refuses_an_unregistered_id(hb, docs):
    assert hb.slug_for("G57530-01") == "administration-v26"
    assert hb.resolve("administration-v26").doc_id == "G57530-01"
    # the negative control: a well-formed id that no corpus prints must resolve to nothing, not to a default sheet
    assert hb.resolve("G99999-99") is None
    assert hb.slug_for("G99999-99") is None


def test_pdf_page_counts_agree_with_the_source_register_where_it_makes_a_claim(hb, docs):
    register = (ROOT / "docs" / "workspace" / "reference" / "v26-source-register.md").read_text(
        encoding="utf-8", errors="replace")
    declared = dict((m.group(1), int(m.group(2))) for m in
                    re.finditer(r"(G\d{5}-\d{2})[^|\n]*\|\s*(\d{2,3}) PDF pages", register))
    assert declared, "the source register no longer states page counts in the form this test reads"
    for doc_id, pages in declared.items():
        slug = hb.slug_for(doc_id)
        assert slug is not None, f"{doc_id} declared but not indexed"
        assert docs[slug].pdf_pages == pages, f"{slug}: sheet derives {docs[slug].pdf_pages}, register says {pages}"
    # licensing is indexed from its bytes and is not in that table; say so rather than let the loop above look total
    assert "G57533-01" not in declared


def test_footer_series_are_measured_not_assumed(docs):
    eng = docs["engineering-v26"]
    assert 61 in eng.series and 187 in eng.series
    assert eng.max_footer_page() == 187
    adm = docs["administration-v26"]
    # the fact SC-28 needed: the administration sheet never prints a footer above 25, though its file has 84 pages
    assert adm.max_footer_page() == 25
    assert adm.pdf_pages == 84
    assert 43 not in set().union(*adm.series.values())


# ---------------------------------------------------------------- two readings of one number

def test_a_bare_page_number_resolves_either_as_a_footer_or_as_a_pdf_position(hb, docs):
    adm, eng, viz = docs["administration-v26"], docs["engineering-v26"], docs["visualizer-help-v26"]
    assert hb.reading(adm, 25) == ("footer", [25])
    assert hb.reading(adm, 43) == ("pdf-position", [])
    assert hb.reading(eng, 112) == ("footer", [187])
    assert hb.reading(viz, 30)[0] == "footer"
    assert hb.reading(viz, 70) == ("pdf-position", [])
    # and a number the document cannot mean either way is reported as such
    assert hb.reading(adm, 900) == ("unresolvable", [])
    assert hb.reading(eng, 999) == ("unresolvable", [])


def test_the_pdf_position_reading_answers_the_citation_the_footer_reading_cannot(hb, docs):
    """`G57530-01 §5 pp.43-51` must be checkable, and checkable against the administration guide.

    The claim is not that the tools prefer one reading: it is that the sheet can be read at that address at all, that
    the address falls inside chapter 5's own bookmarks, and that the same numbers in the Engineering sheet would land
    on different text — which is why scoring a cross-document cite as an Engineering footer is a wrong verdict rather
    than an unresolved one.
    """
    claim = "G57530-01 §5 pp.43-51"
    got = hb.check_claim(claim)
    assert got["slug"] == "administration-v26"
    assert got["lo"] == ("pdf-position", []) and got["hi"] == ("pdf-position", [])
    assert got["section_span"] == (43, 51)
    assert got["section_matches"] is True
    body = docs["administration-v26"].text_of_pdf_page(43)
    assert body and re.search(r"\b5\b", body)


@pytest.mark.parametrize("claim", ["G57530-01 §5 pp.44-52", "G57530-01 §5 pp.42-44"])
def test_a_range_that_leaves_the_chapter_is_rejected_even_though_the_pages_exist(hb, claim):
    """Off-by-one in either direction, against pages the file really has.

    A sub-range such as `pp.43-50` is *not* in this list on purpose: quoting part of a chapter is normal, and a
    checker that rejected it would be scoring the citation's style rather than its address.
    """
    got = hb.check_claim(claim)
    assert got["lo"][0] == "pdf-position", "the pages must be inside the file, or this proves nothing"
    assert got["section_matches"] is False


def test_a_subrange_of_the_chapter_is_accepted(hb):
    assert hb.check_claim("G57530-01 §5 pp.43-50")["section_matches"] is True


def test_a_claim_outside_every_reading_is_reported_as_unplaceable(hb):
    got = hb.check_claim("G57530-01 §5 pp.90-95")
    assert got["known_document"] is True
    assert got["lo"][0] == "unresolvable"
    assert got["section_matches"] is False


def test_the_section_span_comes_from_bookmarks_and_no_chapter_invents_one(hb, docs):
    adm = docs["administration-v26"]
    assert adm.chapter_span(5) == (43, 51)
    assert adm.chapter_span(6) is not None and adm.chapter_span(6)[0] == 52
    assert adm.chapter_span(99) is None
    assert docs["engineering-v26"].chapter_span(8) is not None


def test_a_phrase_only_the_cited_document_prints_is_found_at_the_cited_position(docs):
    """The administration guide's `Add Projects` preference, at the page the audit cites for it.

    A register that can only echo numbers back would pass every test above and still be useless for reading a
    citation, so this checks that the resolved address carries the text the citation is about — and that the same
    address in the Engineering sheet does not, which is the confusion the register exists to prevent.
    """
    admin_68 = docs["administration-v26"].text_of_pdf_page(68)
    eng_68 = docs["engineering-v26"].text_of_pdf_page(68)
    assert admin_68 and "Add Projects" in admin_68
    assert eng_68 is not None
    assert "Add Projects" not in eng_68


# ---------------------------------------------------------------- identification rules

def test_a_page_pair_names_one_booklet_only_when_no_other_can_hold_it(hb, docs):
    eng = docs["engineering-v26"]
    assert hb.pair_booklet(eng, 112, 114) == 187  # only the reference region prints those footers
    assert hb.pair_booklet(eng, 113, 113) == 187
    assert hb.pair_booklet(eng, 19, 20) is None   # four booklets reach p.19; naming one would be a guess
    assert hb.pair_booklet(eng, 900, 901) is None  # nothing reaches them at all
    # a synthetic sheet proves the refusal is about ambiguity, not about this corpus's particular numbers
    fake = hb.Booklet(slug="synthetic", doc_ids=["G00000-00"], pdf_pages=50, line_count=50,
                      series={60: {5, 6}, 90: {5, 6, 7}})
    assert hb.pair_booklet(fake, 5, 6) is None
    assert hb.pair_booklet(fake, 7, 7) == 90


def test_the_fourteen_ranges_beyond_the_scenario_booklet_all_name_the_reference_region(hb, docs):
    """SC-28's plural-cite population, re-derived from the sheet instead of carried forward as a count.

    Thirty-seven in-scope code lines cite a page range. Fourteen of them start above page 61, which is the length of
    the scenario booklet, and exactly those fourteen are the ranges whose footers only the 187-page reference region
    prints. The equality of those two sets is the finding: the singular-range form is not ambiguous noise, it is one
    booklet speaking, and the twenty-three ranges several booklets could hold stay unnamed rather than guessed.
    """
    eng = docs["engineering-v26"]
    assert 61 in eng.series, "the scenario booklet's footer series is no longer measurable"
    code = [c for c in hb.citations(ROOT) if not c.rel.endswith(".md") and c.plural]
    beyond = {(c.rel, c.line, c.page, c.page_to) for c in code if c.page > 61}
    unique = {(c.rel, c.line, c.page, c.page_to) for c in code if hb.pair_booklet(eng, c.page, c.page_to) == 187}
    ambiguous = [c for c in code if hb.pair_booklet(eng, c.page, c.page_to) is None
                 and set(eng.footer_series(c.page)) & set(eng.footer_series(c.page_to))]
    assert len(code) == 37
    assert beyond == unique
    assert len(beyond) == 14
    assert len(ambiguous) == 23
    # the refusal must be measurable, not rhetorical: a page the whole sheet agrees on is still no identification
    assert hb.pair_booklet(eng, 19, 20) is None and len(eng.footer_series(19)) > 1


def test_a_citation_inherits_the_document_its_file_declares(hb, docs):
    """`§8 p.61` in the baseline-inactivation witness is an Administration cite, because the file says so.

    Lines 12 and 189 of that witness give a section and a page but no id; line 11 declares `G57530-01` for the whole
    probe. Against the default Engineering sheet the same numbers look like a broken citation (Engineering's chapter 8
    spans PDF pp.372-402), so the declaration has to be part of the citation, not something a reader supplies.
    """
    hits = [c for c in hb.citations(ROOT) if c.rel.endswith("e2e_baseline_inactivation_witness.py") and c.section == 8]
    assert hits, "the witness lines this rule exists for are no longer in scope"
    for cit in hits:
        info = hb.classify(cit, docs)
        assert cit.file_default == "G57530-01"
        assert info["scope"] == "file"
        assert info["sheet"] == "administration-v26"
        assert info["status"] == "pdf-position"
        assert info["section_span"] == (58, 78)
        assert info["section_matches"] is True


def test_a_section_without_a_claimed_document_is_not_scored_against_a_default(hb, docs):
    """The guard the rule above needs, and the negative control that proves the guard does work.

    `CMP-01 §29` cites an internal register section, not a Help chapter. With no document on the line and no
    declaration in its file, the citation is placed on the Engineering sheet for its page number but its section is
    left unjudged; were the default treated as a claim, the tool would report a disagreement it invented.
    """
    bare = hb.Citation(rel="synthetic.py", line=1, page=61, page_to=61, doc_ids=[], hint=None,
                       text="see §8 p.61", section=8, file_default=None)
    info = hb.classify(bare, docs)
    assert info["scope"] == "default"
    assert info["section_span"] is None and info["section_matches"] is None
    declared = hb.Citation(rel="synthetic.py", line=1, page=61, page_to=61, doc_ids=[], hint=None,
                           text="see §8 p.61", section=8, file_default="G57530-01")
    assert hb.classify(declared, docs)["section_span"] == (58, 78)
    # and a real line-level id still outranks the file's declaration
    both = hb.Citation(rel="synthetic.py", line=1, page=112, page_to=113, doc_ids=["G57535-02"], hint=None,
                       text="G57535-02 p.112-113", file_default="G57530-01")
    scoped = hb.classify(both, docs)
    assert scoped["scope"] == "line" and scoped["sheet"] == "engineering-v26"


def test_named_cross_document_citations_are_found_and_placeable(hb, docs):
    """The whole cross-document population, named file by file rather than counted only by page.

    A cross-document citation is the awkward case: it is written inside one booklet's own scope but prints a page
    another booklet's sheet holds, so the audit has to place it on the *other* sheet and prove that sheet really
    prints it. Five rows do that today, from three files. `src/construction_pm/scenario_api.py` carries two: p.68 for
    the Add Projects privilege the scenario fork needs, and p.39 for the Administration §4 clause that bounds the
    Copy Baselines count (added by SC-36). `tests/test_scenario_service.py` restates p.68 beside its own rule.
    `tests/e2e_baseline_inactivation_witness.py` carries both p.61 rows, which resolve through the file-level
    `G57530-01` declaration the two tests above pin rather than from anything on their lines.

    The page set alone was the pin until SC-36, and it is too weak: a sixth cite could arrive in a fourth file, or a
    row could move out of the witness that gives p.61 its meaning, and the set would not notice. So the files, the
    count and the pages are pinned together. Extending this census is a legitimate act for a unit that adds a
    deliberate cross-document cite, which is exactly what SC-36 did, and this row is where that decision has to be
    written down; it is not a place where an accidental cite may pass unnoticed.
    """
    cross = []
    for cit in hb.citations(ROOT):
        info = hb.classify(cit, docs)
        if info["cross_document"]:
            cross.append((cit, info))
    assert cross, "no cross-document citation resolves any more"
    assert all(info["status"] != "unresolvable" for _cit, info in cross)
    assert all(info["sheet"] == "administration-v26" for _cit, info in cross), \
        "a cross-document cite now places on a sheet other than the administration one"
    assert sorted((cit.rel, cit.page) for cit, _i in cross) == [
        ("src/construction_pm/scenario_api.py", 39),
        ("src/construction_pm/scenario_api.py", 68),
        ("tests/e2e_baseline_inactivation_witness.py", 61),
        ("tests/e2e_baseline_inactivation_witness.py", 61),
        ("tests/test_scenario_service.py", 68),
    ], "the cross-document cites moved files: %s" % sorted((c.rel, c.line, c.page) for c, _i in cross)
    assert {cit.page for cit, _i in cross} == {39, 61, 68}, "the administration cites moved"


# ---------------------------------------------------------------- whole-tree invariants

def test_the_lookup_tool_accepts_the_id_a_citation_writes(hb):
    """`tools/help_pdf_lookup.py --doc G57530-01` reads the administration sheet, not the default one.

    The register is only useful if the existing reader can be pointed at a document the way an audit row names it, so
    this drives the real command. The refusal case is part of the claim: an id no corpus prints must not silently fall
    back to Engineering, which is the failure mode SC-28's unresolved row came from.
    """
    def run(*args):
        return subprocess.run([sys.executable, str(ROOT / "tools" / "help_pdf_lookup.py"), *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT))
    admin = run("page", "68", "--doc", "G57530-01")
    assert admin.returncode == 0, admin.stderr[:300]
    assert "Add Projects" in admin.stdout
    eng = run("page", "68", "--doc", "G57535-02")
    assert eng.returncode == 0 and "Add Projects" not in eng.stdout
    assert run("page", "68", "--doc", "G57530-01").stdout.splitlines()[0].startswith("===== G57530-01")
    chapters = run("chapters", "--doc", "G57530-01")
    assert "5 Defining Administrative Categories" in chapters.stdout
    unknown = run("page", "5", "--doc", "G99999-99")
    assert unknown.returncode == 2 and "unknown document" in unknown.stderr


def test_every_citation_in_scope_lands_on_a_committed_sheet(hb, docs):
    stats: dict[str, int] = {}
    scopes: dict[str, int] = {}
    for cit in hb.citations(ROOT):
        info = hb.classify(cit, docs)
        stats[info["status"]] = stats.get(info["status"], 0) + 1
        scopes[info["scope"]] = scopes.get(info["scope"], 0) + 1
        assert info["sheet"] in docs
        assert info["status"] != "unresolvable", f"{cit.rel}:{cit.line} p.{cit.page}-{cit.page_to}"
        assert info["status"] != "hint-not-in-document", f"{cit.rel}:{cit.line} writes its own booklet wrongly"
        assert info["status"] != "no-sheet"
    assert sum(stats.values()) > 500, "the census collapsed; the scope selection is broken"
    assert scopes["line"] >= 80, f"the id-carrying lines this register is measured on: {scopes}"
    assert stats["pdf-position"] >= 2, "the cross-document reading is not reachable any more"


def test_the_register_and_the_committed_checker_count_the_same_population(hb):
    """The two readers agree, exactly, without either one being told the other's answer.

    SC-22's checker reports its census as files / rows / skipped mentions; this register derives its own from the
    bytes of the corpora and the same directory and name rule. Equality of all three numbers is the claim that the
    booklet rule is being applied to the citation population the audit actually ships — and it is measured on the
    tree under test, so appending a register row that quotes citations in code spans cannot inflate either side.
    """
    ck = load_module("enumerate_cites3_census", CHECKER)
    corpus = ck.Corpus(str(HELP / "engineering-v26" / "pages.txt"))
    files, rows, skipped = ck.scan(corpus, str(ROOT), "v3")
    every = hb.citations(ROOT, mentions=True)
    cites = [c for c in every if not c.is_mention]
    assert len(rows) == len(cites), f"checker {len(rows)} rows vs register {len(cites)} citations"
    assert skipped == len(every) - len(cites), f"checker skips {skipped}, register skips {len(every) - len(cites)}"
    root = ROOT.resolve()
    walked = {Path(p).resolve().relative_to(root).as_posix() for p in files}
    mine = {p.resolve().relative_to(root).as_posix() for p in hb.scope_files(ROOT)}
    assert walked == mine, f"selection differs: checker-only {sorted(walked - mine)}, register-only {sorted(mine - walked)}"
    assert len(rows) > 400, "an empty comparison would pass all three asserts above"


def test_a_backticked_page_token_is_a_mention_not_a_citation(hb, tmp_path):
    """The register's selection has to skip markdown code spans the way the committed checker does.

    Without this, every audit row that *quotes* a citation would add itself to the census it is used to verify, and
    the number the fix-log reports would move each time the fix-log was written.
    """
    d = tmp_path / "docs" / "audit"
    d.mkdir(parents=True)
    (d / "fix-log-scenario.md").write_text(
        "# title\n\n## second\n\nThe row cites `p.21-22` and also p.23-24 in prose.\n", encoding="utf-8")
    cites = hb.citations(tmp_path)
    assert [(c.page, c.page_to) for c in cites] == [(23, 24)], cites
    every = hb.citations(tmp_path, mentions=True)
    assert [(c.page, c.page_to, c.is_mention) for c in every] == [(21, 22, True), (23, 24, False)]


def test_the_committed_checker_skips_code_spans_the_same_way(hb):
    """The parity claim, taken off the checker's own predicate rather than restated from memory."""
    ck = load_module("enumerate_cites3_parity", CHECKER)
    line = "the row cites `p.21-22` and also p.23-24 in prose."
    hits = list(ck.CITE.finditer(line))
    inside = [m.group(0) for m in hits if ck.in_code_span(line, m.start())]
    outside = [m.group(0) for m in hits if not ck.in_code_span(line, m.start())]
    assert inside == ["p.21-22"] and outside == ["p.23-24"]
    assert len(hits) == 2, "the two tools are reading different citation shapes"


def test_scope_selection_matches_the_committed_checker_and_ignores_unrelated_files(hb, tmp_path):
    ck = load_module("enumerate_cites3", CHECKER)
    assert hb.SCOPE_SUBS == tuple(ck.SUBS)
    for sub in hb.SCOPE_SUBS:
        for path in hb.scope_files(ROOT):
            if path.relative_to(ROOT).as_posix().startswith(sub):
                assert any(k in path.name for k in hb.SCOPE_NAMES), path
                if sub == "docs/audit":
                    assert path.name == "fix-log-scenario.md", path
    # planted tree: the name rule and the extension filter have to both bite
    for rel in ("tests/scenario_keep.py", "tests/other_drop.py", "tests/notes.md",
                "src/construction_pm/reflection_keep.ts", "src/construction_pm/random_skip.py"):
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("p.43\n", encoding="utf-8")
    picked = {p.relative_to(tmp_path).as_posix() for p in hb.scope_files(tmp_path)}
    assert picked == {"tests/scenario_keep.py", "src/construction_pm/reflection_keep.ts"}


def test_the_committed_checker_was_not_touched_to_get_this_register():
    """The register is a second reader over SC-22's checker, never an edit of it.

    `git hash-object` against the recorded blob is the claim; the planted byte proves the comparison can fail, so a
    silently unread path could not report equality.
    """
    rel = CHECKER.relative_to(ROOT).as_posix()
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", f"HEAD:{rel}"],
                          capture_output=True, text=True).stdout.strip()
    on_disk = subprocess.run(["git", "-C", str(ROOT), "hash-object", rel],
                             capture_output=True, text=True).stdout.strip()
    if not head:
        pytest.skip("no git metadata for the checker in this checkout")
    assert on_disk == head
    with tempfile.TemporaryDirectory() as td:
        planted = Path(td) / "enumerate-cites3.py"
        planted.write_bytes(CHECKER.read_bytes() + b"\n# planted\n")
        moved = subprocess.run(["git", "-C", str(ROOT), "hash-object", str(planted)],
                               capture_output=True, text=True).stdout.strip()
        assert moved != on_disk, "the comparison is not reading the file"


def test_booklets_are_cached_per_slug_and_the_cache_is_keyed_by_them(hb, docs):
    """`booklets()` reuses the parsed sheets, so a test that mutates one must not poison the census."""
    again = hb.booklets()
    assert again["engineering-v26"].pdf_pages == docs["engineering-v26"].pdf_pages
    assert again["engineering-v26"].series is docs["engineering-v26"].series
