"""Every row of the v26 traceability matrix must carry its table's own cell count.

The matrix is machine-read: `ledger-verify-matrix.py` in the line-3 ledger-reconcile evidence bundle
splits its rows on unescaped separators. That instrument reads 305 rows across the two tables it names,
and each scan stops at the first non-row line, so the other six tables are never looked at. On the base
head `a2ed959c8` it prints `VERDICT=GREEN` while the 2026-12-20 ADM-004d row in section 2.1 - line 185
there, 186 once this unit's own row is prepended - carries four unescaped pipes where a closed row of
that table carries five, i.e. its Evidence cell was never terminated. Measured, so the claim stays
proportionate: that instrument's own split (`strip("|")`, then split on unescaped pipes) still returns
four cells for the row with the 3,256 character Evidence text intact, so nothing in the repo lost a
column today. What is true is that a reader written to the closed-row convention - dropping the outer
empty fields of `line.split("|")` - would drop it, that no committed test read this matrix before this
file, and that a whole-file census is the only thing that sees the shape.

The expected count is derived from the file rather than hardcoded: the nearest preceding separator row
fixes the cell count for every row until a blank line ends the table. That gives the requirement table
six cells, a section 2.1 evidence row four cells, and the generated witness-reach table seven cells,
across all eight tables, with no exception list and no row-count constant in this instrument.

Four of the six tests are controls on the instrument itself, because a gate that cannot fail is worse
than no gate: a planted unclosed row must be reported, an escaped pipe inside a cell must not be, the
repair path must close an unclosed row while leaving a genuinely too-wide row alone, and a well-shaped
row planted above its own separator must be caught by the placement check rather than the cell count.
"""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[1]
MATRIX = REPO / "docs" / "workspace" / "architecture" / "v26-window-traceability-and-acceptance-matrix.md"
SEPARATOR = re.compile(r"^\|(\s*:?-{3,}:?\s*\|)+$")


def eff_pipes(line: str) -> int:
    """Separators a reader would split on; an escaped ``\\|`` inside a cell is not one."""
    return line.replace("\\|", "").count("|")


def census(lines):
    """Return (tables, violations); a violation is (line_number, expected, actual, text)."""
    expected = None
    tables = 0
    violations: list[tuple[int, int, int, str]] = []
    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if SEPARATOR.match(stripped):
            tables += 1
            expected = stripped.count("|") - 1
            continue
        if not stripped.startswith("|"):
            if not stripped:
                expected = None
            continue
        if expected is None:
            continue
        cells = eff_pipes(line) - 1
        if cells != expected:
            violations.append((number, expected, cells, line))
    return tables, violations


def _matrix_lines() -> list[str]:
    assert MATRIX.is_file(), (
        "the matrix under test was not found at %s - this checkout at %s does not carry it, so a"
        " green run here would prove nothing about the published matrix" % (MATRIX, REPO)
    )
    raw = MATRIX.read_bytes().decode("utf-8")
    return raw.split("\r\n" if "\r\n" in raw else "\n")


def test_matrix_row_shape_census() -> None:
    lines = _matrix_lines()
    tables, violations = census(lines)
    assert tables >= 8, "the instrument found %d tables; the matrix has more, so the scan is broken" % tables
    detail = "; ".join(
        "line %d carries %d cells, its table wants %d: %s" % (n, got, want, text[:70])
        for n, want, got, text in violations[:6]
    )
    assert not violations, "%d row(s) disagree with their table separator - %s" % (len(violations), detail)


def test_instrument_reports_a_planted_short_row() -> None:
    """Negative control: the gate must be able to fail on the defect it exists to catch."""
    planted = [
        "| Date | ID | New status | Evidence |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-001 | WIRED_WRITE | closed cell |",
        "| 2026-12-21 | X-002 | WIRED_WRITE | never closed",
    ]
    tables, violations = census(planted)
    assert tables == 1 and len(violations) == 1, (tables, violations)
    number, expected, actual, _ = violations[0]
    assert (number, expected, actual) == (4, 4, 3), violations


def tables(lines):
    """Each maximal run of pipe-initial lines, as (start_line_number, rows)."""
    found: list[tuple[int, list[str]]] = []
    run: list[str] = []
    for number, line in enumerate(lines, start=1):
        if line.strip().startswith("|"):
            if not run:
                found.append((number, run))
            run.append(line)
        elif run:
            run = []
    return found


def header_positions(lines):
    """Tables whose separator is not the line under their header.

    Markdown renders no row that sits between a header and its separator, and a reader that counts
    rows from `header + 2` silently skips it - the exact shape defect the 2026-12-22 THR-001a row
    landed with in section 2.1. Cell counts alone cannot see it, because the row is well-shaped.
    """
    misplaced = []
    for number, rows in tables(lines):
        if len(rows) < 2 or SEPARATOR.match(rows[0].strip()):
            continue  # a separator-first table is the rendered form; nothing to check
        if not SEPARATOR.match(rows[1].strip()):
            misplaced.append((number + 1, rows[1]))
    return misplaced


def test_matrix_tables_put_their_separator_under_their_header() -> None:
    misplaced = header_positions(_matrix_lines())
    detail = "; ".join("line %d is %s" % (n, text[:60]) for n, text in misplaced[:4])
    assert not misplaced, "%d table row(s) sit above their own separator - %s" % (len(misplaced), detail)


def test_header_check_reports_a_row_inserted_above_the_separator() -> None:
    """Negative control for the placement check: the landed defect must be named, not passed."""
    planted = [
        "| Date | ID | New status | Evidence |",
        "| 2026-12-22 | X-006 | WIRED_WRITE | inserted above the separator |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-007 | WIRED_WRITE | a row in its place |",
    ]
    hits = header_positions(planted)
    assert len(hits) == 1, hits
    number, _ = hits[0]
    assert number == 2, hits
    _, violations = census(planted)
    assert violations == [], "the planted row is well-shaped, so only the placement check can see it"


def test_escaped_pipe_inside_a_cell_is_not_a_boundary() -> None:
    """Precision control: a row that quotes a pipe must not be counted as too wide."""
    planted = [
        "| Date | ID | New status | Evidence |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-003 | WIRED_WRITE | the gate splits on unescaped \\| only |",
    ]
    tables, violations = census(planted)
    assert tables == 1 and violations == [], violations


def test_repair_only_closes_an_unclosed_last_cell() -> None:
    """The repair path is bounded: it appends one pipe and rewrites nothing else."""
    lines = [
        "| Date | ID | New status | Evidence |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-004 | WIRED_WRITE | never closed",
        "| 2026-12-21 | X-005 | WIRED_WRITE | genuinely too wide | extra |",
    ]
    tables, violations = census(lines)
    assert tables == 1 and len(violations) == 2, violations
    fixed = 0
    for number, expected, actual, text in violations:
        if actual == expected - 1 and not text.rstrip().endswith("|"):
            lines[number - 1] = text.rstrip() + " |"
            fixed += 1
    assert fixed == 1, fixed
    _, remaining = census(lines)
    assert len(remaining) == 1 and remaining[0][0] == 4, remaining
