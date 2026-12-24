r"""``help-icon-first-run.mjs`` must derive the first-run icons from Help and never write what it audits.

Why this file exists: CB-62c replaces a typed default with a derived one. Eleven rail icons are now off a first
workspace because Help v26 Ch.2 prints "No" beside them in the "Displays by default?" column, and
``apps/web/src/workspace-toolbar-registry.ts`` reads that list from
``apps/web/src/toolbar-icon-first-run.generated.ts`` inside ``cmd()``. The moment a default lives in a generated file,
the failure mode stops being "someone forgot to hide it" and becomes "the generated file no longer matches the text
layer it claims to come from" - which a checkout cannot notice by looking at itself. So the gate is what has to be
pinned, in both directions.

Nine things are pinned:

- ``--check`` is GREEN on this head and leaves both outputs byte-identical, whatever it concludes;
- ``--check --emit`` is refused before anything is read, because a gate that can write is the bug CB-65a exists to
  prevent (``build-key-matrix.mjs`` had exactly that shape until it was fixed);
- an argument the tool does not know exits 2 rather than falling through to a mode;
- ``ICON_FIRST_RUN_CONTROL=1`` refuses all four planted falsifications and still exits 0 - a blanked Help cell, a
  register row past the end of the corpus, a parity row that invents a command, and a registry rename must each
  change the output instead of being swallowed into the shipped default;
- one planted character in the derived TSV reddens ``--check``, so a green gate means agreement rather than "the tool
  ran" - and the plant has to find its row whatever the checkout's line endings are. The first version searched for
  ``hide\\r\\n``, which exists only in a Windows worktree: on an LF checkout the replace was a no-op, so the test that
  is supposed to prove the gate bites was instead reporting that the fixture had no row to falsify, and CI - not this
  machine - is where that showed;
- the committed generated list and the committed derived table name the same commands, so the file the product reads
  is the file the audit produced;
- every hidden id occurs exactly once in the registry, which is what makes the derivation appliable at all;
- the registry consumes the derived list inside ``cmd()`` and types a hidden default for exactly one button, so none of
  the eleven can be re-typed later without this file saying which mechanism moved;
- the derived table books every row it could not join as a named disposition, and the only disposition that is empty
  on this head (``ambiguous``) is empty because every row that carries the column yielded one reading - the controls
  are what prove it is reachable.
"""

import io
import pathlib
import re
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "docs" / "qa" / "tools" / "v26-help-parity-audit"
TOOL = str(TOOLS / "help-icon-first-run.mjs")
DERIVED = TOOLS / "icon-first-run.tsv"
GENERATED = REPO / "apps" / "web" / "src" / "toolbar-icon-first-run.generated.ts"
REGISTRY = REPO / "apps" / "web" / "src" / "workspace-toolbar-registry.ts"
PAGES = REPO / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"


def run(*args, env=None):
    import os
    e = dict(list(os.environ.items()) + list((env or {}).items()))
    return subprocess.run(["node", TOOL, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=str(REPO), env=e)


def read(path):
    return io.open(str(path), encoding="utf-8", newline="").read()


def hidden_ids():
    body = read(GENERATED)
    return re.findall(r'\{ command: "([^"]+)", toolbar: "([^"]+)", menuPath: "([^"]+)", page: (\d+), line: (\d+) \}', body)


def test_check_is_green_and_writes_nothing():
    before = (read(DERIVED), read(GENERATED))
    proc = run("--check")
    assert proc.returncode == 0, (proc.stdout + proc.stderr)[-1200:]
    assert "icon first-run CHECK GREEN" in proc.stdout
    assert (read(DERIVED), read(GENERATED)) == before, "--check took the write path"


def test_check_and_emit_are_mutually_exclusive():
    before = (read(DERIVED), read(GENERATED))
    proc = run("--check", "--emit")
    assert proc.returncode == 2
    assert "must not be able to write" in (proc.stdout + proc.stderr)
    assert (read(DERIVED), read(GENERATED)) == before, "a refused invocation still wrote"


def test_an_unknown_argument_exits_two():
    proc = run("--emit-only")
    assert proc.returncode == 2
    assert "unknown arguments" in (proc.stdout + proc.stderr)


def test_controls_refuse_every_planted_falsification():
    proc = run(env={"ICON_FIRST_RUN_CONTROL": "1"})
    body = proc.stdout + proc.stderr
    assert proc.returncode == 0, body[-1200:]
    assert "CONTROL PASS: all 4 planted falsifications were refused" in body, body[-1200:]


def test_a_planted_character_in_the_derived_table_reddens_the_gate():
    original = read(DERIVED)
    # Actions checks the tree out with LF and a Windows worktree has CRLF, so the plant matches the newline instead
    # of assuming which one the file was born with. The falsification is unchanged: a derived row that claims a button
    # is kept where the text layer says it is hidden has to redden --check, on either checkout.
    planted = re.sub(r"hide(\r?\n)", r"keep\1", original, count=1)
    assert planted != original, "the plant found no derived row to falsify"
    try:
        io.open(str(DERIVED), "w", encoding="utf-8", newline="").write(planted)
        proc = run("--check")
        assert proc.returncode == 1
        assert "is not what the text layer produces" in (proc.stdout + proc.stderr)
    finally:
        io.open(str(DERIVED), "w", encoding="utf-8", newline="").write(original)
    assert run("--check").returncode == 0, "the gate did not return to green once the plant was removed"


def test_generated_list_is_the_derived_table_and_nothing_more():
    rows = [l.split("\t") for l in read(DERIVED).replace("\r\n", "\n").split("\n")[1:] if l.strip()]
    head = [l.split("\t") for l in read(DERIVED).replace("\r\n", "\n").split("\n")[0:1]][0]
    want = {r[head.index("command")] for r in rows if r[head.index("action")] == "hide" and r[head.index("help_read")] == "No"}
    got = {cite[0] for cite in hidden_ids()}
    assert got == want, f"generated {sorted(got)} vs derived {sorted(want)}"
    assert len(got) >= 11, f"the derivation narrowed to {len(got)} icons"


def test_every_hidden_id_is_a_single_rail_command():
    body = read(REGISTRY)
    for (command, _toolbar, _menu, _page, _line) in hidden_ids():
        assert body.count('cmd("%s"' % command) == 1, f"{command} is not a single registry command"


def test_the_registry_reads_the_derivation_rather_than_a_typed_value():
    registry = read(REGISTRY)
    assert 'from "./toolbar-icon-first-run.generated.js"' in registry
    assert re.search(r"defaultVisible:\s*!ICON_FIRST_RUN_HIDDEN_IDS\.includes\(id\)", registry), \
        "cmd() no longer derives the default from Help's column"
    lines = [l for l in registry.replace("\r\n", "\n").split("\n") if l.strip()]
    typed = [l.split('"')[1] for l in lines if l.lstrip().startswith("cmd(") and "defaultVisible: false" in l]
    assert typed == ["top.usage-spreadsheet"], \
        f"buttons typed hidden as well as derived: {typed}; only the derivation may hide the eleven"
    for (command, _toolbar, _menu, _page, _line) in hidden_ids():
        site = [l for l in lines if 'cmd("%s"' % command in l]
        assert len(site) == 1, f"{command} is declared {len(site)} times"
        assert "defaultVisible" not in site[0], f"{command} is typed as well as derived"
    families = [l.split('"')[1] for l in lines
                if l.lstrip().startswith('{ id: "') and "defaultVisible: false" in l]
    assert families == ["administrator", "find", "dictionaries", "publish", "standard-reports"], \
        f"the toolbar-level defaults moved: {families}"


def test_the_unreadable_rows_are_booked_rather_than_dropped():
    rows = [l.split("\t") for l in read(DERIVED).replace("\r\n", "\n").split("\n")[1:] if l.strip()]
    dispositions = [r[6] for r in rows]
    named = {d.split(":")[0] for d in dispositions}
    # `ambiguous` is a live disposition but an empty one on this head: every row that carries the column yielded one
    # Yes/No token at the header's offset. It is kept in the allowed set because the control plants produce it, and a
    # future Help edit must book it rather than lose the row.
    assert named <= {"agrees", "disagrees", "unjoinable", "ambiguous"}, named
    assert {"agrees", "disagrees", "unjoinable"} <= named, named
    unjoinable = [r for r in rows if r[6].startswith("unjoinable")]
    assert all(r[7].strip() or r[6] != "unjoinable:command-absent-from-the-catalogue" for r in unjoinable)
    lines = read(PAGES).replace("\r\n", "\n").split("\n")
    for r in rows:
        ln = int(r[3]) if r[3].strip().isdigit() else 0
        assert 1 <= ln <= len(lines), f"derived row {r[1]} cites line {ln} outside the corpus"
        assert r[5] in ("Yes", "No") or r[6].startswith(("ambiguous", "unjoinable")), \
            f"derived row {r[1]} has no reading and no named failure"
