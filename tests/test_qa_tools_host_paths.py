"""No live line-3 tool may name one machine's user-profile path.

Measured on `855ed2fdd` with this file's own detector: 24 occurrences in 22 of the 280 code-suffixed files under the
roots below - 15 of them the audit's serial drivers (`docs/qa/tools/v26-help-parity-audit/run-*.sh`), whose `REPO`
or `cd` pointed at one session-scratch checkout (`…/Documents/Qoder/2026-12-01/23d99f44/repo`) that exists on no
other host, so re-running a recorded sweep anywhere else fails at the first path it dereferences
(`run-probe-serial.sh` at its `cd`, on line 6); 2 the CB-39 monitors, whose
`ses` named one remote-control session's scratch directory; 4 the visual-QA tools, which wrote their Chrome profile
to one box's short-name temp; and 1 in `ci-gate-reading.mjs`, which HS-014 converts in #2779. Counting archived
transcripts too (`*.log`, `*.out`) the same grep reports 518 occurrences in 174 files - those are records of runs
that really happened on that machine, and the suffix rule keeps them that way.

Those paths are not cosmetic and not merely historical: a driver that cannot run off the machine that wrote it
cannot re-attest the row it produced, which is exactly what a witness register is for. The fix is to resolve the
same values from where the file itself sits (`HERE`, then the checkout above it), with the environment still
winning (`CUBI_REPO`, `CUBI_WORK`, `CB39_SESSION_DIR`).

Archived evidence is deliberately out of scope and stays untouched: `docs/**/evidence/**` holds transcripts of runs
that really happened on that host, and rewriting one would forge the record. The scan therefore covers four tool
roots and only code suffixes, which leaves those bundles and their `.log` / `.out` transcripts alone by construction.
Its own non-vacuity is pinned three ways: the detector must find a planted path inside a live root, must not find a
planted path in an evidence-style tree outside the roots, and must walk enough files on this repository that a typo
in the directory list cannot pass as "nothing to check".
"""

import pathlib
import re
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[1]

# Directories holding tools that are meant to run again. Evidence bundles and logs are excluded by construction:
# they are not scanned, so nothing here can rewrite an attestation.
LIVE_TOOL_DIRS = (
    "docs/qa/tools",
    "docs/workspace/qa",
    "apps/web/e2e",
    "scripts",
)
LIVE_SUFFIXES = (".mjs", ".cjs", ".js", ".sh", ".py", ".ts")

HOST_PATH = re.compile(r"[A-Za-z]:[/\\]+Users[/\\]")


def offenders(root: pathlib.Path) -> list[str]:
    """Every `file:line` under `root` whose live tool text names a user-profile path."""
    found: list[str] = []
    for base in LIVE_TOOL_DIRS:
        d = root / base
        if not d.is_dir():
            continue
        for path in sorted(d.rglob("*")):
            if not path.is_file() or path.suffix not in LIVE_SUFFIXES:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
                if HOST_PATH.search(line):
                    found.append("%s:%d" % (path.relative_to(root).as_posix(), number))
    return found


def scanned_files(root: pathlib.Path) -> int:
    n = 0
    for base in LIVE_TOOL_DIRS:
        d = root / base
        if not d.is_dir():
            continue
        n += sum(1 for p in d.rglob("*") if p.is_file() and p.suffix in LIVE_SUFFIXES)
    return n


# Ratcheted by name, in both directions, the way the harness census pins its baseline. HS-014 (#2779) converts
# `ci-gate-reading.mjs`; the moment that lands, this set has to shrink to empty or the gate goes red and says so.
PINNED_OFFENDERS = {"docs/qa/tools/v26-help-parity-audit/ci-gate-reading.mjs"}


def test_live_tools_name_only_the_pinned_host_path():
    hits = offenders(REPO)
    files = {h.split(":")[0] for h in hits}
    assert files == PINNED_OFFENDERS, (
        "live tools name a machine-specific user-profile path; resolve it from the file's own location "
        "instead (and if %s has landed, empty PINNED_OFFENDERS in this file):\n  %s"
        % ("ci-gate-reading.mjs", "\n  ".join(hits))
    )


def test_the_detector_finds_a_planted_path_and_leaves_the_archive_alone(tmp_path):
    for base in LIVE_TOOL_DIRS:
        (tmp_path / base).mkdir(parents=True)
    live = tmp_path / "docs/qa/tools/planted.sh"
    live.write_text('#!/usr/bin/env bash\nREPO="C:/Users/someone/Documents/checkout"\n', encoding="utf-8")
    # An archived evidence bundle sits outside every scanned root, which is what protects a transcript that
    # legitimately records the machine a run happened on. The rule is about tools that must run again.
    evidence_dir = tmp_path / "docs/workspace/evidence/planted-unit"
    evidence_dir.mkdir(parents=True)
    archived = evidence_dir / "driver.sh"
    archived.write_text('REPO="C:/Users/someone/Documents/checkout"\n', encoding="utf-8")
    ok = tmp_path / "docs/qa/tools/clean.sh"
    ok.write_text('HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n', encoding="utf-8")

    hits = offenders(tmp_path)
    assert hits == ["docs/qa/tools/planted.sh:2"], hits
    # the evidence file is skipped because its tree is not a scanned root, not because the pattern missed it
    assert HOST_PATH.search(archived.read_text(encoding="utf-8"))


def test_the_scan_actually_walks_the_live_tree():
    n = scanned_files(REPO)
    assert n > 200, "only %d files scanned; LIVE_TOOL_DIRS has stopped pointing at the tools" % n


def test_the_converted_drivers_resolve_the_real_checkout_root():
    """`$HERE/../../..` vs `../../../..` is invisible to every other assertion here, so it is executed.

    Each driver's assignments are replayed up to its `REPO=` line, from a copy that sits at the same depth as the
    original, and the copy is asked whether `$REPO` is the root of this checkout - by git, in bash, so the answer
    does not depend on how this host mounts its drives.
    """
    tools = REPO / "docs" / "qa" / "tools" / "v26-help-parity-audit"
    checked = 0
    for script in sorted(tools.glob("run-*.sh")):
        lines = script.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
        cut = next((i for i, l in enumerate(lines) if l.startswith("REPO=") and "CUBI_REPO" in l), None)
        if cut is None:
            continue
        probe = tools / ("hs015-probe-%s.sh" % script.stem)
        probe.write_text(
            "\n".join(lines[: cut + 1])
            + '\ntop="$(git -C "$REPO" rev-parse --show-toplevel 2>/dev/null)"\n'
            'here="$(cd "$REPO" && (pwd -W 2>/dev/null || pwd))"\n'
            'top="${top//\\\\/}"; here="${here//\\\\/}"\n'
            '[ -n "$REPO" ] && [ "$top" = "$here" ] && [ -d "$REPO/apps/web/e2e" ] '
            '&& echo ROOT_OK || echo "ROOT_BAD repo=$REPO top=$top here=$here"\n',
            encoding="utf-8",
            newline="\n",
        )
        try:
            out = subprocess.run(["bash", probe.name], cwd=str(tools), capture_output=True, text=True)
        finally:
            probe.unlink()
        checked += 1
        assert out.stdout.strip() == "ROOT_OK", "%s: %s" % (script.name, out.stdout.strip() or out.stderr[-200:])
    assert checked == 15, "expected the 15 converted drivers, saw %d" % checked

