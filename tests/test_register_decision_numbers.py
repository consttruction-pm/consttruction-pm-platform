"""HS-031: the register's decision numbers get a gate, and the gate is proved able to refuse.

Three collisions this week (`D-730` twice on main, `D-731` yielded twice, `D-728`/`D-731` claimed by two lines at
once) all happened because nothing in the tree read the register: `git grep` over `tests/`, `tools/` and `.github/`
for the heading shape returned nothing before this file existed. Each line censused by hand at booking time, and a
hand census is only as good as the last time someone ran it.

Eight legs. The tool must pass the register as landed, fail a planted twin, pass a renumber (this line's own
`D-730 -> D-733` move is legal and must stay legal), refuse a row a merge ate, eat its own dog food on the line
regime HS-030 found, and - when the base ref is not readable in a shallow checkout - say which claim it could not
re-measure instead of silently scoring it as clean.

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
