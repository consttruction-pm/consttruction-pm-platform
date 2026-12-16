#!/usr/bin/env python3
"""Prove the citation-range repair of 2026-12-15 changed no behaviour.

The same instrument as tools003-citation-fix-ast-proof.py, pointed at the seven files whose
Help line ranges were made exact: "Possible values are Y and N." sits whole on corpus 23093
and is cut across 23044-23045, and the <EnableIfNoProjects> sentence runs 23048-23049, so the
earlier cites named only the first line of a wrapped sentence.

Three committed files carry a wrong corpus line number in a comment or a docstring. Repairing a
citation must not be paid for with a full re-gate, but "it is only a comment" has to be demonstrated,
not asserted. For every touched file this prints two mechanical facts:

  ast_equal  — the two ASTs are identical once each docstring is blanked, so no statement, name,
               call, default or annotation moved and no error code or literal was edited; and
  code_equal — the compiled module's bytecode — each code object's name and co_code, in the order
               the nested objects are reached — is identical between the committed and the working
               copy. Line numbers are deliberately not compared: a repaired comment can add a
               physical line and shift every lineno below it, which is not a behaviour change.

Both legs are narrow by construction, and that narrowness is proved below by planted controls: an
edited error literal and an appended statement are both caught, while a docstring reword and a
shifted comment line are both ignored.

Usage: py -3 tools003-citation-fix-ast-proof.py [--repo <path>]
"""

from __future__ import annotations

import argparse
import ast
import difflib
import subprocess
import sys
from pathlib import Path

FILES = [
    "src/construction_pm/external_application_api.py",
    "src/construction_pm/external_application_persistence.py",
    "src/construction_pm/http/wsgi.py",
    "apps/web/src/workspace-external-applications.ts",
    "apps/web/src/main.ts",
    "apps/web/src/workspace-desktop-shell.ts",
    "apps/web/src/workspace-desktop-shell.test.ts",
    "tests/test_external_application_api.py",
    "apps/web/e2e/external-applications-v26.mjs",
]


def blank_docstrings(node: ast.AST) -> ast.AST:
    """Blank only the docstring of each module/class/function.

    Every other string constant — an error code, a SQL fragment, a message — stays in the
    comparison, so a repaired citation cannot smuggle a changed literal past this tool.
    """
    for holder in ast.walk(node):
        if not isinstance(holder, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(holder, "body", None)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            body[0].value.value = ""
    return node


def bytecode(module: ast.Module) -> str:
    code = compile(module, "<probe>", "exec")
    parts: list[str] = []

    def walk(object_) -> None:
        # co_firstlineno is deliberately absent. A repaired comment can add or remove a physical
        # line, which shifts every code object below it; that shift is not a behaviour change and
        # comparing it made this instrument report a false red on an honest comment fix. What is
        # compared is the ordered (name, constants-not-serialized, instruction bytes) triple, and a
        # planted-statement control below proves the sequence still catches real movement.
        parts.append(f"{object_.co_name}:{object_.co_code.hex()}")
        for const in object_.co_consts:
            if hasattr(const, "co_code"):
                walk(const)

    walk(code)
    return "|".join(parts)


def differs(before: str, after: str) -> bool:
    """True when the docstring-blanked ASTs of the two texts disagree."""
    return ast.dump(blank_docstrings(ast.parse(before))) != ast.dump(blank_docstrings(ast.parse(after)))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[4]))
    args = parser.parse_args()
    repo = Path(args.repo)
    control_text = subprocess.run(
        ["git", "show", "HEAD:src/construction_pm/external_application_api.py"],
        cwd=repo, capture_output=True, check=True,
    ).stdout.decode("utf-8")
    literal_control = differs(control_text, control_text.replace('"EXTERNAL_APPLICATION_NOT_VISIBLE"', '"MUTATED"'))
    docstring_control = differs(control_text, control_text.replace("Help's entry describes", "Help entry describes"))
    # Dropping co_firstlineno must not make the bytecode leg vacuous, so a planted statement is
    # checked against it twice: an inserted line of real code has to change the sequence, and an
    # inserted line of comment (which shifts every lineno below it) must not.
    statement_control = bytecode(ast.parse(control_text)) != bytecode(
        ast.parse(control_text + "\nTOOLS003_PLANTED_STATEMENT = 1\n"))
    shift_control = bytecode(ast.parse(control_text)) == bytecode(
        ast.parse("# planted comment line\n" + control_text))
    print(
        f"controls: planted_literal_caught={literal_control} docstring_only_ignored={not docstring_control} "
        f"planted_statement_caught={statement_control} comment_shift_ignored={shift_control}"
    )
    if not (literal_control and not docstring_control and statement_control and shift_control):
        print("CONTROL_FAILED: the comparator is not the narrow instrument this proof relies on")
        return 1
    failures = 0
    for path in FILES:
        before = subprocess.run(
            ["git", "show", f"HEAD:{path}"], cwd=repo, capture_output=True, check=True
        ).stdout.decode("utf-8")
        after = (repo / path).read_text(encoding="utf-8")
        if before == after:
            print(f"{path}: IDENTICAL (already committed)")
            continue
        if not path.endswith(".py"):
            lines_before, lines_after = before.splitlines(), after.splitlines()
            moved = []
            for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, lines_before, lines_after).get_opcodes():
                if tag == "equal":
                    continue
                moved.extend(lines_before[i1:i2])
                moved.extend(lines_after[j1:j2])
            comment_only = bool(moved) and all(
                line.strip().startswith(("*", "//", "/*")) for line in moved
            )
            print(
                f"{path}: comment_only_lines={comment_only} differing={len(moved)} "
                f"(parses under tsc; the client suite is its gate)"
            )
            if not comment_only:
                failures += 1
            continue
        ast_equal = ast.dump(blank_docstrings(ast.parse(before))) == ast.dump(blank_docstrings(ast.parse(after)))
        code_before = bytecode(ast.parse(before))
        code_after = bytecode(ast.parse(after))
        code_equal = code_before == code_after
        if not (ast_equal and code_equal):
            failures += 1
        # Aligned difference, so a line-count change inside a comment cannot be read as the whole
        # file having changed: SequenceMatcher walks the hunks instead of zipping by index.
        changed = 0
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
                None, before.splitlines(), after.splitlines()).get_opcodes():
            if tag != "equal":
                changed += max(i2 - i1, j2 - j1)
        print(
            f"{path}: ast_equal={ast_equal} code_equal={code_equal} "
            f"lines_different={changed} bytes={len(before)}->{len(after)}"
        )
        if not ast_equal:
            for line_a, line_b in zip(before.splitlines(), after.splitlines()):
                if line_a != line_b:
                    print(f"  BEFORE {line_a.strip()[:120]}")
                    print(f"  AFTER  {line_b.strip()[:120]}")
    print(f"CITATION_SWEEP files={len(FILES)} behaviour_changes={failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
