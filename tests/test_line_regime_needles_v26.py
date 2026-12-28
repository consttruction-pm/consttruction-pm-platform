"""HS-032: an instrument whose verdict moves with the host's line regime is refused, and the fence is proved able to bite.

HS-030 is the reason this file exists. `tests/test_user_preference_register_v26.py` read a product file with
`path.read_bytes().decode("utf-8")` into `_source()`, then four lines later searched it with
`dialogs.index("\n}\n", start)`. On a Linux checkout that needle matched; on this host's CRLF worktree it did not,
so the leg answered differently depending on where it ran. The fix (`50d8bfb45`) appends
`.replace("\r\n", "\n")` at the read. What mattered for the fence is that the read and the needle sit in different
scopes: the line-shaped census that booked "seven files read sources without normalising" cannot see the hazard, and
so cannot score it away either. Only an AST resolves the hop from read to needle.

Two things came out of the first run of `lf-needle-audit.py` over `tests/` (1045 files, 3 claims), and both are
legs here rather than prose:

* of its 6 first-pass findings, 4 were the *probe* shape - `raw.split("\r\n" if "\r\n" in raw else "\n")`, at
  `tests/test_matrix_row_shape.py:97`, `tests/test_register_decision_numbers.py:59` and
  `tests/test_key_matrix_chord_guard.py:197` and `:358` - which asks the host and therefore stops depending on it,
  and 1 was a membership needle whose only newline starts the needle
  (`tests/test_key_matrix_print_family.py:153`, which line 5's #2878 moved to :171 on main), so CRLF cannot
  break because the CR sits before the LF. A fence
  that refuses those is over-claiming, so `is_regime_probe` and `demands_a_line_end` clear them, and the probe leg
  and the boundary leg plant the pinned forms to prove they still bite.
* the taint list was incomplete on the day it shipped. `read_bytes().decode()` is not the only regime-preserving
  read: counted structurally over `tests/`, 30 open-family calls pass an explicit `newline=` to a read (28
  `newline=""`, 2 `newline="\n"`; 2 more sit on write modes and cannot move a verdict), against 36
  `read_bytes().decode()` sites - and an explicit newline string disables universal-newline translation just as
  surely. The newline-kwarg leg plants that shape so the second source cannot rot back in.

That leaves exactly one genuine finding in the tree, `tests/test_project_website_reports_v26.py:880`, in a file
this line does not own (last touched by #2855 and #2853). It is recorded in `lf-needle-audit.exceptions` rather
than rewritten, and the ratchet leg refuses an exception that no longer suppresses a real finding.

The dual-regime leg is the fence's own HS-030: the same source bytes, written with LF and with CRLF endings, must
give the same findings, or the instrument is the very defect it reports.

HS-036 closed two seams this fence carried. A flagless walk printed its finding and exited 0, so the run the usage
line invites answered green on a hazard it had just named; it refuses now, with `--report-only` as the explicit
opt-out and `--check` accepted and meaningless. And an `--except` entry whose file the walk covered but produced no
finding was a carve-out that outlived its defect, visible only to the leg below - the tool states it now and refuses
on it. That leg also stopped quoting `1 findings, 1 suppressed` as a literal and derives both numbers from the list.

"""

import importlib.util
import pathlib
import re
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py"

# Byte-exact pre-fix shape from `git show 50d8bfb45^:tests/test_user_preference_register_v26.py`, trimmed to the
# two scopes the hazard lives across. Kept inline instead of read from git history so a shallow CI checkout
# (fetch-depth: 1) runs this leg with the same force it has at full depth.
HS030_PREFIX = '''\
def _source(name):
    path = WS / name
    return path.read_bytes().decode("utf-8")


def test_dialog_renders():
    dialogs = _source("workspace-dialogs.ts")
    start = dialogs.index("ProjectDeleteDialog")
    panel = dialogs[start:dialogs.index("\\n}\\n", start) + 3]
    assert "confirm" in panel
'''

# The one-line change that landed in 50d8bfb45, applied to the same fixture.
HS030_FIXED = HS030_PREFIX.replace(
    'return path.read_bytes().decode("utf-8")',
    'return path.read_bytes().decode("utf-8").replace("\\r\\n", "\\n")',
)

PROBE = '''\
def _lines():
    raw = MATRIX.read_bytes().decode("utf-8")
    return raw.split("\\r\\n" if "\\r\\n" in raw else "\\n")
'''

PINNED = '''\
def _lines():
    raw = MATRIX.read_bytes().decode("utf-8")
    return raw.split("\\r\\n")
'''

NEWLINE_KWARG = '''\
def rules_part(text):
    with open(REGISTER, encoding="utf-8", newline="") as fh:
        text = fh.read()
    return text.split("\\n---\\n\\n## Rules this register keeps")[1]
'''

# The membership rule read from both sides. CRLF is "\r" *before* the "\n", so a needle that only starts a line
# matches on either host; a needle that pins what sits immediately before a newline does not.
LINE_START_NEEDLE = '''\
carried = io.open(CARRY, encoding="utf-8", newline="").read()
assert f"\\n{rid}" not in carried
'''
LINE_END_NEEDLE = '''\
carried = io.open(CARRY, encoding="utf-8", newline="").read()
assert "keeps\\n\\n1." in carried
'''


BARE_SPLIT = '''\
src = (R / "m.tsv").read_bytes().decode("utf-8")
rows = src.split("\\n")
assert rows[2] == "a|b"
'''


def load_tool():
    spec = importlib.util.spec_from_file_location("lf_needle_audit", TOOL)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    # registered before exec: a module loaded purely by path is not in sys.modules yet, and 3.13 resolves
    # dataclass-style module lookups through it
    sys.modules["lf_needle_audit"] = module
    spec.loader.exec_module(module)
    return module


def run_tool(*args, cwd=REPO):
    proc = subprocess.run(
        [sys.executable, str(TOOL), *args],
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc


def audit_src(tmp_path, code, name="fixture_under_test.py"):
    """Audit a planted snippet on disk, which is the only way to prove the reader reads files, not hopes."""
    tool = load_tool()
    path = tmp_path / name
    path.write_text(code, encoding="utf-8", newline="\n")
    return tool.audit_file(str(path))


def claims(hits):
    return sorted({h["claim"] for h in hits})


def test_the_tool_is_where_the_register_row_says_it_is():
    assert TOOL.is_file(), "%s missing" % TOOL


def test_the_gate_passes_its_own_control():
    """--control plants one falsification per claim; a plant that cannot bite exits non-zero."""
    proc = run_tool("--control")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "3 plants, 0 not biting" in proc.stdout, proc.stdout
    for claim in ("lf-needle-on-raw-read", "bare-lf-split-on-raw-read", "crlf-needle-on-read"):
        assert "%s: bites" % claim in proc.stdout, proc.stdout


def test_the_detector_bites_on_hs030s_own_defect(tmp_path):
    """The pre-fix blob is the fixture. If this returns clean, the fence does not catch the bug it ships for."""
    hits = audit_src(tmp_path, HS030_PREFIX)
    assert "lf-needle-on-raw-read" in claims(hits), hits
    hit = [h for h in hits if h["claim"] == "lf-needle-on-raw-read"][0]
    assert "\\n}\\n" in hit["detail"], hit
    assert hit["line"] == 9, "the needle line moved: %d" % hit["line"]


def test_the_normalised_read_clears_it(tmp_path):
    """50d8bfb45's one-line fix, applied to the same bytes, must clear the finding - or the fence wants a rewrite."""
    assert audit_src(tmp_path, HS030_FIXED) == [], audit_src(tmp_path, HS030_FIXED)


def test_a_regime_probe_clears_and_a_pinned_needle_still_bites(tmp_path):
    """Both halves: the probe is not a dependency, and dropping the probe must not be quietly legal."""
    assert audit_src(tmp_path, PROBE, "probe.py") == [], audit_src(tmp_path, PROBE, "probe.py")
    hits = audit_src(tmp_path, PINNED, "pinned.py")
    assert claims(hits) == ["crlf-needle-on-read"], hits


def test_an_explicit_newline_read_is_a_taint_source(tmp_path):
    """`open(..., newline="")` preserves the host's endings exactly like read_bytes().decode()."""
    hits = audit_src(tmp_path, NEWLINE_KWARG, "nl.py")
    assert "lf-needle-on-raw-read" in claims(hits), hits
    assert "text.split" in hits[0]["detail"], hits


def test_only_a_needle_that_pins_a_line_boundary_is_h1(tmp_path):
    """Both sides of the membership rule, so the refinement is proved and not just asserted.

    `tests/test_key_matrix_print_family.py:153` (:171 on main after #2878) writes `f"\\n{rid}\\t" not in carried` against a `newline=""`
    read. CRLF puts the CR *before* that LF, so the needle matches on this host exactly as it does on Linux: the
    verdict does not move, and a fence that refused it would be refusing a shape the tree uses on purpose. The
    twin plant pins a character before its newline, which CRLF does break, and must still be caught.
    """
    assert audit_src(tmp_path, LINE_START_NEEDLE, "line_start.py") == [], audit_src(tmp_path, LINE_START_NEEDLE,
                                                                                      "line_start.py")
    hits = audit_src(tmp_path, LINE_END_NEEDLE, "line_end.py")
    assert claims(hits) == ["lf-needle-on-raw-read"], hits


def test_a_bare_lf_split_is_its_own_claim(tmp_path):
    """Pieces that keep a trailing CR are a different hazard from a needle that fails to match."""
    hits = audit_src(tmp_path, BARE_SPLIT, "bs.py")
    assert claims(hits) == ["bare-lf-split-on-raw-read"], hits


def test_the_verdict_does_not_move_with_the_host_line_regime(tmp_path):
    """The fence's HS-030: audit the same source with LF endings and with CRLF endings. Two answers means the
    instrument itself reads through the host's regime, which is the thing this row exists to refuse."""
    tool = load_tool()
    code = HS030_PREFIX + PROBE
    lf = tmp_path / "lf_shape.py"
    crlf = tmp_path / "crlf_shape.py"
    lf.write_text(code, encoding="utf-8", newline="\n")
    crlf.write_text(code, encoding="utf-8", newline="\r\n")
    assert lf.read_bytes().count(b"\r") == 0 and crlf.read_bytes().count(b"\r\n") > 0
    a, b = tool.audit_file(str(lf)), tool.audit_file(str(crlf))
    assert [h["claim"] for h in a] == [h["claim"] for h in b], (a, b)
    assert [h["line"] for h in a] == [h["line"] for h in b], (a, b)
    assert claims(a) == ["lf-needle-on-raw-read"], a


def test_the_detector_is_clean_on_itself(tmp_path):
    """An instrument that reports its own hazard cannot be trusted to report anyone else's."""
    assert load_tool().audit_file(str(TOOL)) == []


EXCEPTIONS = TOOL.with_suffix(".exceptions")


def test_the_tree_carries_none_of_the_three_claims_outside_named_exceptions(tmp_path):
    """Scores `tests/` as CI will. A new refusal here means someone added a regime-dependent leg after this row.

    HS-036 de-brittled this leg. It used to quote the walk as a literal - `before exceptions: 1 findings, 1
    suppressed` - which was true the day it shipped and wrong the moment anyone repaired or added a finding, in
    either direction, and a red CI leg is a bad way to discover a bookkeeping change. Both numbers are now derived:
    the suppressed count has to equal the number of listed exception files that produce a finding when audited
    directly, and the raw count has to equal it too, which is the same thing as saying nothing survives.
    """
    proc = run_tool("--check", "--repo=%s" % str(REPO), "--except=%s" % str(EXCEPTIONS))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "0 refusing" in proc.stdout, proc.stdout
    assert "listed exceptions sheltering nothing: none" in proc.stdout, proc.stdout
    listed = [ln.strip() for ln in EXCEPTIONS.read_text(encoding="utf-8").splitlines()
              if ln.strip() and not ln.startswith("#")]
    assert listed, "exception list is empty, so the suppressed count proves nothing"
    tool = load_tool()
    owed = sorted(rel for rel in listed if tool.audit_file(str(REPO / rel)))
    m = re.search(r"before exceptions: (\d+) findings, (\d+) suppressed by (\S+)", proc.stdout)
    assert m, proc.stdout
    raw, suppressed, named = int(m.group(1)), int(m.group(2)), m.group(3)
    assert named == "lf-needle-audit.exceptions", named
    assert suppressed == len(owed), (suppressed, owed)
    assert raw == suppressed, "a finding survives the named exceptions: %s" % proc.stdout
    assert raw > 0, "the exception list shelters nothing at all, so this leg is vacuous"


def test_an_exception_that_stops_biting_is_itself_a_refusal():
    """The ratchet on the ratchet: every listed file has to still produce a finding, or the exception is a
    shelter for whatever comes next. Re-pinning an exception to a file that no longer needs it is how a named
    budget turns into a permanent exemption."""
    listed = [ln.strip() for ln in EXCEPTIONS.read_text(encoding="utf-8").splitlines()
              if ln.strip() and not ln.startswith("#")]
    assert listed, "exception list is empty; drop the file and the leg that reads it"
    for rel in listed:
        assert (REPO / rel).is_file(), "exception names a file that is not in the tree: %s" % rel
        hits = load_tool().audit_file(str(REPO / rel))
        assert hits, "%s no longer carries a finding, so its exception must go" % rel


def test_a_flagless_walk_refuses_on_a_finding(tmp_path):
    """HS-036's seam, planted rather than asserted from the diff.

    The usage line invites a bare run, and a bare run of the fence as shipped by HS-032 printed its finding and
    exited 0: the verdict depended on an argument, which is the same defect the fence exists to refuse.
    """
    audit_src(tmp_path, HS030_PREFIX)
    proc = run_tool("--repo=%s" % str(tmp_path), "--file=fixture_under_test.py")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "refusing: 1 instrument(s) can answer differently on a different host" in proc.stdout, proc.stdout
    assert proc.stdout.rstrip().endswith("3 claims, 1 refusing"), proc.stdout


def test_report_only_is_the_explicit_opt_out_and_says_so(tmp_path):
    """The audit use stays available - a walk that is not a gate - but only when asked for, on its own line."""
    audit_src(tmp_path, HS030_PREFIX)
    proc = run_tool("--repo=%s" % str(tmp_path), "--file=fixture_under_test.py", "--report-only")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "fixture_under_test.py:9 lf-needle-on-raw-read" in proc.stdout, proc.stdout
    assert proc.stdout.rstrip().endswith("3 claims, 0 refusing (report-only)"), proc.stdout


def test_check_is_still_accepted_and_changes_nothing(tmp_path):
    """CI's leg spells the gate `--check`; keeping that spelling alive is what stops the repair being a rename."""
    audit_src(tmp_path, HS030_PREFIX)
    bare = run_tool("--repo=%s" % str(tmp_path), "--file=fixture_under_test.py")
    flagged = run_tool("--repo=%s" % str(tmp_path), "--file=fixture_under_test.py", "--check")
    assert (bare.returncode, flagged.returncode) == (1, 1), (bare.returncode, flagged.returncode)
    assert bare.stdout == flagged.stdout, (bare.stdout, flagged.stdout)


def test_a_listed_exception_that_shelters_nothing_refuses_the_walk(tmp_path):
    """The ratchet that lived only in one leg now lives in the tool, so it bites wherever the fence runs."""
    (tmp_path / "clean.py").write_text('src = (R / "a.ts").read_text(encoding="utf-8")\n',
                                       encoding="utf-8", newline="\n")
    exc = tmp_path / "stale.exceptions"
    exc.write_text("clean.py\n", encoding="utf-8", newline="\n")
    proc = run_tool("--repo=%s" % str(tmp_path), "--file=clean.py", "--except=%s" % str(exc))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "listed exceptions sheltering nothing: clean.py" in proc.stdout, proc.stdout
    assert "refusing: 1 listed exception(s) the walk covered and sheltered nothing" in proc.stdout, proc.stdout
    assert "can answer differently" not in proc.stdout, proc.stdout
    assert proc.stdout.rstrip().endswith("3 claims, 1 refusing"), proc.stdout


def test_an_exception_outside_the_walked_set_is_not_read_as_stale(tmp_path):
    """Naming a file this walk does not cover is a narrower question than naming one it covered and cleared."""
    (tmp_path / "clean.py").write_text('src = (R / "a.ts").read_text(encoding="utf-8")\n',
                                       encoding="utf-8", newline="\n")
    exc = tmp_path / "elsewhere.exceptions"
    exc.write_text("not_in_this_walk.py\n", encoding="utf-8", newline="\n")
    proc = run_tool("--repo=%s" % str(tmp_path), "--file=clean.py", "--except=%s" % str(exc))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "listed exceptions sheltering nothing: none" in proc.stdout, proc.stdout


def test_the_two_refusal_reasons_are_counted_separately(tmp_path):
    """A surviving finding and an exception that shelters nothing in one walk add up rather than mask each other."""
    (tmp_path / "clean.py").write_text('src = (R / "a.ts").read_text(encoding="utf-8")\n',
                                       encoding="utf-8", newline="\n")
    exc = tmp_path / "both.exceptions"
    exc.write_text("clean.py\n", encoding="utf-8", newline="\n")
    audit_src(tmp_path, HS030_PREFIX)
    proc = run_tool("--repo=%s" % str(tmp_path), "--file=clean.py", "--file=fixture_under_test.py",
                    "--except=%s" % str(exc))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "refusing: 1 instrument(s)" in proc.stdout and "sheltered nothing" in proc.stdout, proc.stdout
    assert proc.stdout.rstrip().endswith("3 claims, 2 refusing"), proc.stdout


