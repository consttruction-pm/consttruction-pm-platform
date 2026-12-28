"""The instrument behind ``docs/integrations/qoder-plugin/CAPABILITY-AUDIT-MATRIX.md``.

Three things can quietly rot in an audit matrix, and this file fails on each of them:

* a row loses or invents a status word, so the rollup no longer counts §3's eight statuses;
* a domain stops carrying the number of items §4 named for it, which is how an audit "completes"
  by dropping rows;
* an id is cited that no booted composition registers, or a ``module.py:NN`` coordinate stops
  pointing at a line that exists -- the two ways a document keeps asserting after the code moved.

Run from the repository root:

    PYTHONPATH=src py -3 tools/assistant_audit_matrix.py            # structure + rollup check
    PYTHONPATH=src py -3 tools/assistant_audit_matrix.py --ids      # also boot both catalogs
    PYTHONPATH=src py -3 tools/assistant_audit_matrix.py --cites    # also resolve every coordinate
    PYTHONPATH=src py -3 tools/assistant_audit_matrix.py --write    # rewrite the rollup block

``--ids`` boots the stdio connector's composition and a preview runtime, so it writes a throwaway
SQLite file and needs ``CUBI_AI_ACTIONS_ENABLED=1`` for the preview leg (which it sets itself).
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "integrations" / "qoder-plugin" / "CAPABILITY-AUDIT-MATRIX.md"
SRC = REPO / "src" / "construction_pm"

STATUSES = (
    "VERIFIED",
    "WIRED_READ",
    "WIRED_WRITE",
    "GATED_WRITE",
    "PARTIAL",
    "NOT_WIRED",
    "NOT_IMPLEMENTED",
    "NOT_AUDITED",
)

# Section 4 of the mission, item by item. These counts are the point of the file: a sweep that
# quietly stops auditing a domain has to fail rather than print a smaller table.
EXPECTED_ITEMS = {
    "A": 11,
    "B": 13,
    "C": 11,
    "D": 19,
    "E": 10,
    "F": 15,
    "G": 16,
    "H": 15,
    "I": 13,
    "J": 10,
    "K": 12,
    "L": 11,
    "M": 9,
    "N": 12,
    "O": 11,
}
TOTAL_ITEMS = sum(EXPECTED_ITEMS.values())

# Section 4's domain titles, taken from the mission so the rollup names what it counts.
DOMAIN_TITLES = {
    "A": "پروژه‌مدیری",
    "B": "فرم‌ساز",
    "C": "گزارش‌ها",
    "D": "WBS و فعالیت‌ها",
    "E": "کنترل زمان",
    "F": "منابع و هزینه",
    "G": "ریسک و سناریو",
    "H": "تغییر، مسئله، تصمیم",
    "I": "اسناد و سوابق",
    "J": "مهندسی و تعداد",
    "K": "تأمین و پیمان",
    "L": "کیفیت و صحنه",
    "M": "تیم و وظایف",
    "N": "سازمان و حاکمیت",
    "O": "سطوح مشترک",
}

BEGIN = "<!-- ROLLUP-BEGIN -->"
END = "<!-- ROLLUP-END -->"

# Not AI-action capabilities: the transport layer's own JSON-RPC/tool names, which the connector's
# catalog does not carry and the matrix cites them for exactly that reason.
TRANSPORT_IDS = {"cubi/project_context", "cubi/project_select", "cubi/workspace"}
ID_TOKEN = re.compile(r"`([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+|form_[a-z0-9_]+|cubi/[a-z_]+)`")
CITE = re.compile(r"\b([a-z0-9_]+(?:/[a-z0-9_]+)*\.py):(\d+)")
HEADER = re.compile(r"^## ([A-O]) — .*?\((\d+) items?\)", re.M)
# A cell may name a search pattern or a route family containing a pipe. Such a pipe is written ``\|``
# so the row renders; splitting on every pipe would drop the row, which is the silent failure this
# instrument exists to prevent, so the escape has to mean something here too.
CELL_SPLIT = re.compile(r"(?<!\\)\|")


def unescape(cell: str) -> str:
    return cell.replace(r"\|", "|")


def rows() -> list[tuple[str, str, str, str]]:
    """(domain, mission item, status, ids cell) for every matrix row.

    Only the fifteen domain tables are data. The rollup block this file generates is a table too, so
    a section header that is not a domain header closes the parse — otherwise the instrument starts
    reading its own output as verdicts, which is how a rollup of 188 items quietly becomes 205.
    """

    text = DOC.read_text(encoding="utf-8")
    out: list[tuple[str, str, str, str]] = []
    domain = ""
    for line in text.splitlines():
        if line.startswith("## "):
            header = re.match(r"^## ([A-O]) — ", line)
            domain = header.group(1) if header else ""
            continue
        if domain and line.startswith("|") and "| Mission item |" not in line:
            cells = [unescape(c.strip()) for c in CELL_SPLIT.split(line.strip().strip("|"))]
            if len(cells) != 5 or cells[1].startswith("---"):
                continue
            out.append((domain, cells[0], cells[1], cells[2]))
    return out


def structure() -> list[str]:
    parsed = rows()
    problems: list[str] = []
    counts: Counter[str] = Counter()
    for domain, item, status, _ids in parsed:
        counts[domain] += 1
        if status not in STATUSES:
            problems.append(f"status {status!r} is not one of the eight, on row {item!r}")
    for domain, expected in EXPECTED_ITEMS.items():
        if counts[domain] != expected:
            problems.append(f"domain {domain} carries {counts[domain]} rows, §4 names {expected}")
    if len(parsed) != TOTAL_ITEMS:
        problems.append(f"{len(parsed)} rows parsed, §4 names {TOTAL_ITEMS}")
    if not HEADER.search(DOC.read_text(encoding="utf-8")):
        problems.append("no domain header matched, so the parse is reading nothing")
    return problems


def rollup() -> str:
    parsed = rows()
    per_domain: dict[str, Counter[str]] = {}
    totals: Counter[str] = Counter()
    for domain, _item, status, _ids in parsed:
        per_domain.setdefault(domain, Counter())[status] += 1
        totals[status] += 1
    lines = [
        f"| Domain | Items | " + " | ".join(s for s in STATUSES if any(c[s] for c in per_domain.values())) + " |",
        "|---|" + "---|" * (2 + len([s for s in STATUSES if any(c[s] for c in per_domain.values())])),
    ]
    for domain in sorted(per_domain):
        cells = per_domain[domain]
        present = [s for s in STATUSES if any(c[s] for c in per_domain.values())]
        lines.append(
            f"| {domain} — {DOMAIN_TITLES[domain]} | {sum(cells.values())} | "
            + " | ".join(str(cells[s]) if cells[s] else "—" for s in present)
            + " |"
        )
    present = [s for s in STATUSES if any(c[s] for c in per_domain.values())]
    lines.append(
        f"| **All domains** | **{len(parsed)}** | "
        + " | ".join(f"**{totals[s]}**" if totals[s] else "—" for s in present)
        + " |"
    )
    lines.append("")
    lines.append(
        f"{len(parsed)} of {TOTAL_ITEMS} §4 items carry a verdict; "
        + ", ".join(f"{totals[s]} {s}" for s in present)
        + "."
    )
    return "\n".join(lines)


def check_or_write_rollup(write: bool) -> list[str]:
    text = DOC.read_text(encoding="utf-8")
    body = rollup()
    if BEGIN not in text or END not in text:
        return ["the rollup markers are missing from the document"]
    head, tail = text.split(BEGIN, 1)
    old, rest = tail.split(END, 1)
    if write:
        DOC.write_text(head + BEGIN + "\n" + body + "\n" + END + rest, encoding="utf-8")
        return []
    if old.strip() != body.strip():
        return ["the embedded rollup block does not match the tables (run with --write)"]
    return []


def cited_ids() -> set[str]:
    found: set[str] = set()
    for _domain, _item, status, ids_cell in rows():
        if status in {"NOT_IMPLEMENTED"}:
            continue
        for token in ID_TOKEN.findall(ids_cell):
            if token.endswith(".py") or token in TRANSPORT_IDS:
                continue
            found.add(token)
    return found


def booted_catalogs() -> tuple[set[str], set[str]]:
    sys.path.insert(0, str(REPO / "src"))
    directory = tempfile.mkdtemp(prefix="cubi-matrix-")

    from construction_pm import mcp_server_cli

    os.environ["CUBI_MCP_DB"] = str(Path(directory) / "cubi-matrix.db")
    bundle = mcp_server_cli._compose(mcp_server_cli._compose_identity())
    connector = {c.capability_id for c in bundle["gateway"].registry.snapshot()}

    from construction_pm.preview.runtime import open_preview_runtime

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(Path(directory) / "cubi-matrix-preview.sqlite3"), reset=True)
    try:
        preview = {tool.tool_name for tool in runtime.ai_action_tools}
    finally:
        runtime.close()
    return connector, preview


# The mirror of the six-id table in the document: ids the matrix cites that only the deployed
# composition can mount, because their builder keyword is passed at that call site alone. The deployed
# runtime needs a Postgres DSN and cannot be booted here, so ``deployed_only`` re-derives the claim
# from the three calls instead of trusting the row. Add an entry only with the keyword that gates it.
# The two job reads ride ``schedule_calculate`` deliberately: a surface that cannot queue a run has no
# run to read, so the family is mounted whole or not at all, and one keyword carries all three ids.
DEPLOYED_ONLY = {
    "schedule.calculate": "schedule_calculate",
    "schedule.job_status": "schedule_calculate",
    "schedule.job_result": "schedule_calculate",
}

BUILD_SITES = {
    "connector": SRC / "mcp_server_cli.py",
    "preview": SRC / "preview" / "runtime.py",
    "deployed": SRC / "deployment" / "production_runtime.py",
}
BUILDER = SRC / "ai_action_tool_registry.py"


def builder_kwargs(path: Path) -> set[str]:
    """The keyword names of the file's single ``build_ai_action_tools(` call, read off the AST."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "build_ai_action_tools"
    ]
    if len(calls) != 1:
        raise SystemExit(f"{path.name}: expected one builder call, found {len(calls)}")
    return {kw.arg for kw in calls[0].keywords if kw.arg}


def deployed_only(unmatched: set[str]) -> tuple[set[str], list[str]]:
    """Accept an unmatched id only while the source still shows it mounted on deployed alone.

    The deployed composition needs a Postgres DSN, so it cannot be booted here -- which is also why the
    six-id table above is derived from its builder call rather than from a catalog. An id exempted on
    that basis has to keep four facts true: the keyword gating it appears in the deployed call, and in
    neither of the two calls that do boot; the registry opens a block on ``if <keyword> is not None``;
    and the id is still declared as ``tool_name="<id>"`` under the package. Mount the family on preview
    and the second fact stops holding, so the exemption has to be deleted rather than widened.
    """

    wanted = {i: kw for i, kw in DEPLOYED_ONLY.items() if i in unmatched}
    if not wanted:
        return set(), []
    per_site = {name: builder_kwargs(path) for name, path in BUILD_SITES.items()}
    registry = BUILDER.read_text(encoding="utf-8")
    accepted: set[str] = set()
    problems: list[str] = []
    for tool_id, kw in sorted(wanted.items()):
        local: list[str] = []
        if kw not in per_site["deployed"]:
            local.append(f"deployed passes no {kw}= keyword")
        if kw in per_site["connector"] | per_site["preview"]:
            local.append(f"{kw}= is now passed off deployed too, so the id boots")
        if f"if {kw} is not None:" not in registry:
            local.append(f"the registry has no 'if {kw} is not None' gate")
        if not any(
            f'tool_name="{tool_id}"' in p.read_text(encoding="utf-8", errors="ignore")
            for p in SRC.rglob("*.py")
        ):
            local.append('no tool_name="..." declaration for it under src/construction_pm')
        if local:
            problems.extend(f"{tool_id}: {line}" for line in local)
        else:
            accepted.add(tool_id)
    return accepted, problems


def ids_leg() -> list[str]:
    cited = cited_ids()
    connector, preview = booted_catalogs()
    known = connector | preview
    exempt, problems = deployed_only(cited - known)
    missing = sorted(c for c in cited - known if c not in exempt)
    if missing:
        problems.append(f"ids cited by the matrix that neither booted surface registers: {missing}")
    print(
        f"connector {len(connector)} preview {len(preview)} union {len(known)}; "
        f"{len(cited)} ids cited, {len(cited) - len(missing)} found"
        + (f", {sorted(exempt)} exempt as deployed-only" if exempt else "")
    )
    return problems


def resolve(name: str, files: dict[str, Path], bodies: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    """Find the file a coordinate names, and read it once.

    A bare ``production_runtime.py`` is legal shorthand here -- the document states its coordinate
    convention as paths under ``src/construction_pm`` -- but that package has subdirectories, so the
    instrument searches it for the basename rather than only its top level. A name matching two files
    is reported rather than guessed at, because guessing is how a coordinate keeps passing after the
    module it meant was renamed.
    """

    if name in bodies:
        return bodies[name], []
    direct = SRC / name
    if not direct.exists():
        direct = REPO / name
    found = [direct] if direct.exists() else list(SRC.rglob(Path(name).name))
    if not found:
        return [], [f"{name} — no such file under src/construction_pm"]
    if len(found) > 1:
        return [], [f"{name} — matches {len(found)} files, so the coordinate is ambiguous"]
    files[name] = found[0]
    bodies[name] = found[0].read_text(encoding="utf-8", errors="ignore").splitlines()
    return bodies[name], []


def coordinate(body: list[str], line: str, label: str) -> list[str]:
    index = int(line) - 1
    if not 0 <= index < len(body):
        return [f"{label} — the file has {len(body)} lines"]
    if not body[index].strip():
        return [f"{label} — blank line"]
    return []


def cites_leg() -> list[str]:
    text = DOC.read_text(encoding="utf-8")
    files: dict[str, Path] = {}
    bodies: dict[str, list[str]] = {}
    problems: list[str] = []
    checked = 0
    for name, line in CITE.findall(text):
        body, missing = resolve(name, files, bodies)
        if not body:
            problems.extend(f"{name}:{line} — {m}" for m in missing)
            continue
        checked += 1
        problems.extend(coordinate(body, line, f"{name}:{line}"))
    bare = 0
    for number, line in enumerate(text.splitlines(), 1):
        # A cell often cites several coordinates in one file: the first names it and the rest are
        # written ``:NNN``. That continuation is the shape nothing checks unless this loop does, and
        # the shape most likely to outlive its file -- so it resolves against the name that precedes
        # it on the line and fails if that file has no such line.
        last_file: str | None = None
        for token in re.finditer(r"([a-z0-9_]+(?:/[a-z0-9_]+)*\.py):(\d+)|:(\d+)", line):
            if token.group(1):
                last_file = token.group(1)
                continue
            if last_file is None or token.group(3) is None:
                continue
            body, _missing = resolve(last_file, files, bodies)
            if not body:
                continue
            bare += 1
            checked += 1
            problems.extend(
                coordinate(body, token.group(3), f"line {number}: :{token.group(3)} after {last_file}")
            )
    print(f"resolved {checked} coordinates, {bare} of them bare continuations, across {len(files)} files")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", action="store_true", help="check ids against the booted catalogs")
    ap.add_argument("--cites", action="store_true", help="resolve every module.py:NN coordinate")
    ap.add_argument("--write", action="store_true", help="rewrite the rollup block from the tables")
    ap.add_argument("--rows", action="store_true", help="print the rollup instead of checking it")
    args = ap.parse_args()

    if args.rows:
        print(rollup())
        return 0

    problems = structure()
    # A write over a broken parse would be the instrument agreeing with itself about nothing, so the
    # tables have to be well-formed before the rollup is regenerated from them.
    if not problems:
        problems += check_or_write_rollup(args.write)
    if not problems and args.ids:
        problems += ids_leg()
    if not problems and args.cites:
        problems += cites_leg()
    for line in problems:
        print("FAIL", line)
    if not problems:
        print(f"ok — {len(rows())} rows, rollup matches")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
