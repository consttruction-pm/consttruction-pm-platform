"""HS-031: the register's decision numbers get a gate, and the gate is proved able to refuse.

Three collisions this week (`D-730` twice on main, `D-731` yielded twice, `D-728`/`D-731` claimed by two lines at
once) all happened because nothing in the tree read the register: `git grep` over `tests/`, `tools/` and `.github/`
for the heading shape returned nothing before this file existed. Each line censused by hand at booking time, and a
hand census is only as good as the last time someone ran it.

Eleven legs. The tool must pass the register as landed, fail a planted twin, pass a renumber (this line's own
`D-730 -> D-733` move is legal and must stay legal), refuse a row a merge ate, eat its own dog food on the line
regime HS-030 found, and - when the base ref is not readable in a shallow checkout - say which claim it could not
re-measure instead of silently scoring it as clean.

The last three legs are HS-034: a row heading glued under the row above it, which is what two bookings this week
actually shipped and what the lead-in claim cannot see. They prove the new claim refuses, prove the named exception
list shelters exactly the one heading it names and no more, and prove that a sheltered heading which stops being
glued turns the carve-out itself into a failure.

Nothing here pins the row count. The register grows on every landing, and a pinned ceiling would make future units
re-pin a baseline instead of booking a row, which is how `register-evidence-kinds.json` behaves and why its legs
carry a staleness claim.
"""

import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "docs/qa/tools/v26-help-parity-audit/register-decision-numbers.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
HEADING = re.compile(r"^### D-(\d+) ", re.M)

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None, reason="node is needed to run the register gate"
)


def gate(*args, cwd=REPO):
    proc = subprocess.run(
        ["node", str(TOOL), *args],
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc


def register_text():
    return REGISTER.read_bytes().decode("utf-8")


def numbers(text):
    return [m.group(1) for m in HEADING.finditer(text)]


def copy_of_register(tmp_path):
    text = register_text()
    path = tmp_path / "register.md"
    path.write_bytes(text.encode("utf-8"))
    return path, text


def eol_of(text):
    return "\r\n" if "\r\n" in text else "\n"


def test_the_gate_passes_the_register_as_landed():
    proc = gate("--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "0 duplicated, 0 malformed" in proc.stdout, proc.stdout
    assert "refusing" in proc.stdout


def test_the_gate_can_refuse_every_claim_it_makes():
    """--control plants one falsification per claim and exits non-zero if any plant cannot bite."""
    proc = gate("--control")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "not biting" in proc.stdout
    assert "0 not biting" in proc.stdout, proc.stdout


def test_a_planted_twin_on_a_taken_number_refuses(tmp_path):
    path, text = copy_of_register(tmp_path)
    first = numbers(text)[0]
    eol = eol_of(text)
    at = HEADING.search(text)
    twin = "### D-%s %s planted twin claiming the same number" % (first, "\u2014")
    mutated = text[:at.start()] + twin + eol + eol + text[at.start():]
    assert mutated != text
    path.write_bytes(mutated.encode("utf-8"))
    proc = gate("--check", "--register=%s" % path)
    assert proc.returncode == 1, "a second row on a booked number must refuse: " + proc.stdout
    assert "DUPLICATE D-%s" % first in proc.stdout, proc.stdout


def test_a_renumber_is_not_a_collision(tmp_path):
    """The shape this line actually shipped: D-730 became D-733, one row, number vacated upward."""
    path, text = copy_of_register(tmp_path)
    nums = numbers(text)
    free = str(max(int(x) for x in nums) + 1)
    moved = text.replace("### D-%s " % nums[0], "### D-%s " % free, 1)
    assert moved != text and nums[0] not in numbers(moved)
    assert len(numbers(moved)) == len(nums)
    path.write_bytes(moved.encode("utf-8"))
    proc = gate("--check", "--register=%s" % path)
    assert proc.returncode == 0, "a row moving to a free number is legal: " + proc.stdout


def test_a_row_a_merge_ate_refuses_when_the_base_is_readable(tmp_path):
    base, text = copy_of_register(tmp_path)
    eol = eol_of(text)
    first = numbers(text)[0]
    lines = text.split(eol)
    at = [n for n, x in enumerate(lines) if HEADING.match(x)][0]
    nxt = [n for n, x in enumerate(lines) if n > at and HEADING.match(x)][0]
    stripped = eol.join(lines[:at] + lines[nxt:])
    path = tmp_path / "stripped.md"
    path.write_bytes(stripped.encode("utf-8"))
    proc = gate("--check", "--register=%s" % path, "--base=%s" % base)
    assert proc.returncode == 1, "a vanished row is the collision's worse twin: " + proc.stdout
    assert "LOST D-%s" % first in proc.stdout, proc.stdout


def test_an_unreadable_base_names_the_claim_it_could_not_re_measure(tmp_path):
    bogus = "0000000000000000000000000000000000000000"
    proc = gate("--check", "--base=%s" % bogus)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "NOT RE-MEASURED: decision-row-lost-from-base" in proc.stdout, proc.stdout
    assert "unreadable in this checkout" in proc.stdout, proc.stdout
    assert "environment fact, not a verified claim" in proc.stdout, proc.stdout


def test_an_eaten_divider_seam_refuses(tmp_path):
    path, text = copy_of_register(tmp_path)
    eol = eol_of(text)
    lines = text.split(eol)
    at = [n for n, x in enumerate(lines)
          if x == "---" and n + 2 < len(lines)
          and lines[n + 2].startswith("## Rules this register")][0]
    assert lines[at - 1] == "", "the shipped seam already lost its blank line"
    del lines[at - 1]
    path.write_bytes(eol.join(lines).encode("utf-8"))
    proc = gate("--check", "--register=%s" % path)
    assert proc.returncode == 1, "a flush divider must refuse: " + proc.stdout
    assert "DIVIDER" in proc.stdout, proc.stdout


def test_the_gate_reads_this_checkout_the_way_this_checkout_looks(tmp_path):
    """HS-030's class, aimed at this gate: a CRLF worktree must not quietly defeat a needle.

    The register here is 3,000+ CRLF lines because this repo books `core.autocrlf`, while the blob git stores is LF.
    A reader that split on "\\n" alone would still find the headings, and one that demanded "\\r\\n" would find them
    only here. This leg pins the two readings against each other so the gate cannot pass on one host and read zero
    rows on another.
    """
    text = register_text()
    counted = len(numbers(text))
    assert counted > 60, "the python-side census itself found too little: %d" % counted
    proc = gate("--check", "--json=%s" % (tmp_path / "out.json"))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = (tmp_path / "out.json").read_text(encoding="utf-8")
    assert '"headings": %d' % counted in payload, payload[:400]
    assert '"distinct": %d' % counted in payload, payload[:400]


# --- HS-034: a row heading's separation is a claim, and the one sheltered case is a named list --------------------
# The three legs are the claim, the ceiling on the carve-out, and the carve-out's own expiry date.

ANY_HEADING = re.compile(r"^### D(?:-(\d+))?")


def flush_headings(text):
    """Every `### D` heading whose preceding line is not blank, as (line, number) - the tool's own shape."""
    lines = text.split(eol_of(text))
    out = []
    for n, x in enumerate(lines):
        m = ANY_HEADING.match(x)
        if m and n > 0 and lines[n - 1] != "":
            out.append((n + 1, m.group(1)))
    return out


def exceptions_file():
    return TOOL.parent / "register-decision-numbers.exceptions"


def sheltered_numbers():
    entry = re.compile(r"^row-heading-blank:\s*D-(\d+)\s*$")
    found = set()
    for line in exceptions_file().read_text(encoding="utf-8").splitlines():
        m = entry.match(line.strip())
        if m:
            found.add(m.group(1))
    return found


def test_a_glued_row_heading_refuses(tmp_path):
    """The shape a booking leaves behind: the heading is intact, the blank above it is not."""
    path, text = copy_of_register(tmp_path)
    eol = eol_of(text)
    lines = text.split(eol)
    sheltered = sheltered_numbers()
    at = [n for n, x in enumerate(lines) if ANY_HEADING.match(x) and n > 0 and lines[n - 1] == ""
          and ANY_HEADING.match(x).group(1) not in sheltered][0]
    del lines[at - 1]
    path.write_bytes(eol.join(lines).encode("utf-8"))
    proc = gate("--check", "--register=%s" % path)
    assert proc.returncode == 1, "a heading glued under the row above must refuse: " + proc.stdout
    assert "FLUSH HEADING" in proc.stdout, proc.stdout
    assert "0 stale" in proc.stdout, proc.stdout


def test_the_exception_list_shelters_exactly_the_headings_that_are_glued():
    """The carve-out cannot be wider than the defect it names, and the count is printed, not assumed."""
    text = register_text()
    glued = flush_headings(text)
    sheltered = sheltered_numbers()
    proc = gate("--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    total = len([x for x in text.split(eol_of(text)) if ANY_HEADING.match(x)])
    assert "%d/%d headings separated, %d flush (%d sheltered, 0 stale)" % (
        total - len(glued), total, len(glued), len({n for _, n in glued})) in proc.stdout, proc.stdout
    assert {n for _, n in glued} == sheltered, (
        "the exceptions file shelters %s but the register is glued at %s"
        % (sorted(sheltered), sorted(str(n) for _, n in glued)))
    for _, number in glued:
        assert "sheltered: D-%s" % number in proc.stdout, proc.stdout


def test_a_repaired_row_makes_its_own_exception_refuse(tmp_path):
    """A carve-out that outlives its cause is a hole, so the tool refuses the stale entry, not the repair."""
    path, text = copy_of_register(tmp_path)
    sheltered = sheltered_numbers()
    glued = [(n, num) for n, num in flush_headings(text) if num in sheltered]
    if not glued:
        pytest.skip("no entry in register-decision-numbers.exceptions shelters anything; delete the entries")
    eol = eol_of(text)
    lines = text.split(eol)
    lines.insert(glued[0][0] - 1, "")
    path.write_bytes(eol.join(lines).encode("utf-8"))
    proc = gate("--check", "--register=%s" % path)
    assert proc.returncode == 1, "a sheltered heading that stopped being glued must be reported: " + proc.stdout
    assert "STALE EXCEPTION D-%s is not glued here" % glued[0][1] in proc.stdout, proc.stdout
    assert "0 flush" in proc.stdout, proc.stdout
