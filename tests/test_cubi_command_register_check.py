r"""The command register's `--check` must be able to fail.

Why this file exists: five passages in two ledger files report the output of a command the tool did not implement -
`docs/governance/PROJECT_STATE_LEDGER.md:2374, 2386, 2389` and
`docs/workspace/evidence/activity-suspend-resume-v26-2026-12-12/summary.md:246, 285` each record an
"`extract-cubi-commands.mjs --check` - 125 commands in 23 families" line as a gate the unit ran. Measured on
`c2667181f`, the script read no arguments at all, so every one of those runs was a write-path run: `--check`
regenerated the register, overwrote the committed file, and printed the write-path line. An accepted-and-ignored
flag is worse than a missing one, because the run looks like a gate and reports nothing - the same class of finding
HS-001 caught when a register citation pointed at a row that named a different harness.

HS-004 gave the tool a real `--check` (compare over newline-normalised bytes, write nothing) and made it refuse
arguments it does not know. These legs are the controls that prove both halves, because a check that cannot fail
is the defect, not the fix:

- the committed tree passes, and passing leaves the file byte-identical (a check that "verifies" by rewriting is
  the bug this unit closes);
- an invented flag exits 2 rather than running the write path;
- a registry that gains a command reddens the check, and regenerating greens it - so the check really reads the
  registry and not its own output;
- a register with one row planted in it reddens too, which is the file-side direction of the same drift.

The instrument is exercised in a throwaway tree rather than against the working copy: legs 3 and 4 would
otherwise edit a committed file, and a test that dirties the tree it is measuring cannot be trusted to report on
it. Node is required, and the version has to be able to import a `.ts` module (the registry is TypeScript and the
tool imports it directly), so the fixture skips with the runner's own error instead of failing a leg that has
nothing to do with CUBI. The fixture probes with `--check` and not with the bare tool, because the write path
emits LF into a checkout that is CRLF and the probe would then look like drift; the probe passing on those CRLF
bytes is itself the evidence that the comparison is newline-normalised, since a check that only passed on LF
would redden every Windows checkout for the wrong reason.
"""

import json
import pathlib
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "extract-cubi-commands.mjs"
REGISTER_REL = TOOL_REL.parent / "cubi-command-register.tsv"
REGISTRY_REL = pathlib.Path("apps") / "web" / "src" / "workspace-toolbar-registry.ts"

PLANTED_COMMAND = (
    '  { id: "planted.check-only", label: { en: "Planted", fa: "کاشته‌شده" }, '
    'families: ["planted"], target: { kind: "command", command: "planted.noop" } },\n'
)


def _run(tool: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["node", str(tool), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(REPO)
    )


@pytest.fixture()
def tree(tmp_path):
    """The tool, its register and the registry, copied into a throwaway tree at the same relative depths."""
    root = tmp_path
    for rel in (TOOL_REL, REGISTER_REL, REGISTRY_REL):
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, dst)
    tool = root / TOOL_REL
    probe = _run(tool, "--check")
    if probe.returncode != 0:
        pytest.skip("node cannot import the TypeScript registry here: %s" % (probe.stderr or probe.stdout)[:300])
    assert (root / REGISTER_REL).read_bytes() == (REPO / REGISTER_REL).read_bytes(), (
        "the read-only mode wrote to its own input, so no leg of this file can distinguish check from rewrite"
    )
    return root


def _rows(register: pathlib.Path):
    text = register.read_bytes().decode("utf-8").replace("\r\n", "\n")
    lines = [l for l in text.split("\n") if l.strip()]
    return lines[1:]


def test_check_mode_passes_on_the_committed_register(tree) -> None:
    tool = tree / TOOL_REL
    register = tree / REGISTER_REL
    before = register.read_bytes()
    out = _run(tool, "--check")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "CHECK OK" in out.stdout, out.stdout
    assert register.read_bytes() == before, "--check wrote the file; verification and regeneration are different modes"
    rows = _rows(register)
    assert len(rows) > 100, "the committed register is nearly empty, so a passing check would certify nothing"
    assert sum(1 for r in rows if r.startswith("#family")) >= 20, rows[:2]


def test_an_invented_flag_is_refused_instead_of_running_the_write_path(tree) -> None:
    tool = tree / TOOL_REL
    register = tree / REGISTER_REL
    before = register.read_bytes()
    out = _run(tool, "--verify-everything")
    assert out.returncode == 2, "an unknown argument fell through to the write path: %s" % (out.stdout + out.stderr)
    assert "usage:" in out.stderr and "--verify-everything" in out.stderr, out.stderr
    assert register.read_bytes() == before, "the refused invocation still rewrote the register"


def test_a_registry_that_gains_a_command_reddens_the_check(tree) -> None:
    tool = tree / TOOL_REL
    registry = tree / REGISTRY_REL
    register = tree / REGISTER_REL
    text = registry.read_text(encoding="utf-8")
    anchor = "export const TOOLBAR_COMMANDS"
    assert anchor in text, "the registry no longer declares TOOLBAR_COMMANDS, so this control plants nothing"
    # "= [" and not the first "[": the declaration is typed `readonly ToolbarCommandDefinition[] = [`, and
    # planting inside the annotation parses as a syntax error instead of adding a command.
    open_bracket = text.index("= [", text.index(anchor)) + 2
    registry.write_text(text[: open_bracket + 1] + "\n" + PLANTED_COMMAND + text[open_bracket + 1 :], encoding="utf-8")

    refused = _run(tool, "--check")
    assert refused.returncode == 1, "the check passed while the registry carried a command the register does not"
    assert "CHECK FAILED" in refused.stderr, refused.stderr
    assert "planted.check-only" in refused.stderr, (
        "the refusal does not name the drifting row, so a reviewer cannot see what moved: %s" % refused.stderr
    )
    assert register.read_bytes() == (REPO / REGISTER_REL).read_bytes(), "the failed check still rewrote the file"

    rewritten = _run(tool)
    assert rewritten.returncode == 0, rewritten.stdout + rewritten.stderr
    assert "planted.check-only" in register.read_text(encoding="utf-8"), "regenerating did not pick the command up"
    again = _run(tool, "--check")
    assert again.returncode == 0 and "CHECK OK" in again.stdout, again.stdout + again.stderr


def test_a_row_planted_in_the_register_reddens_the_check(tree) -> None:
    tool = tree / TOOL_REL
    register = tree / REGISTER_REL
    lines = register.read_text(encoding="utf-8").split("\n")
    lines.insert(1, "planted\trow\tin\tthe\tfile")
    register.write_text("\n".join(lines), encoding="utf-8")
    out = _run(tool, "--check")
    assert out.returncode == 1, "a row that exists only in the register passed as a match"
    assert "planted" in out.stderr, out.stderr
