"""Prove every assistant handler reaches a method its injected service actually defines.

A tool contract is only worth advertising if the code behind it can run. One id shipped an
``execute`` that called ``calendar_api.update_definition`` - a name ``P6CalendarAPI`` does not
define - and nothing noticed, because no test had ever invoked that handler, so the tool sat in
``tools/list`` with ``side_effect = write`` and ``approval_mode = human`` and its only possible
answer was ``AttributeError``.

Reading that one case as a class of defect, this instrument walks every ``ai_action_*tools*.py``
module, collects each ``<something>_api.<method>(`` the handlers reach through an injected service,
resolves the service's class from its annotation or the module's imports, and asks whether that
class defines the name. It resolves through the real ``__mro__``, so a method inherited from a
mixin counts, and it never runs a handler.

    py -3 -X utf8 tools/assistant_api_reachability.py            # table, exit 1 on a miss
    py -3 -X utf8 tools/assistant_api_reachability.py --json     # records for the evidence file

Two limits are worth stating rather than hiding. An alias annotated ``Any`` cannot be resolved, and
a service injected as a duck-typed helper is reported as unresolved instead of guessed: an
unresolved alias is a gap in this instrument, not a pass for the tool.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Iterator, NamedTuple

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
TOOLS_DIR = SRC / "construction_pm"

#: ``<alias>.<method>(`` where the alias is the service a tool is handed.
CALL = re.compile(r"\b(\w*api)\.([a-z_][a-z0-9_]*)\(")
#: The declared type of that alias, from a dataclass field or a parameter annotation.
ANNOTATION = re.compile(r"\b(\w*api)\s*:\s*([A-Za-z_][\w.]*)")
IMPORT_ONE_LINE = re.compile(r"from (\.|construction_pm\.|)([\w.]*) import ([^\n(]*)", re.M)
IMPORT_PARENTHISED = re.compile(r"from (\.|construction_pm\.|)([\w.]*) import \(([^)]*)\)", re.M)
SKIP_CLASSES = {"Any", "object", "Callable"}


class Finding(NamedTuple):
    module: str
    alias: str
    service: str | None
    reached: tuple[str, ...]
    missing: tuple[str, ...]
    resolved: bool


def _imported_as(text: str, name: str) -> str | None:
    """The module that supplies ``name`` to this file, as an importable path."""
    for pattern in (IMPORT_ONE_LINE, IMPORT_PARENTHISED):
        for match in pattern.finditer(text):
            _, tail, imported = match.groups()
            if not re.search(rf"\b{re.escape(name)}\b", imported):
                continue
            package = "construction_pm" if not tail else f"construction_pm.{tail}"
            return package
    return None


def _methods_of(module_path: str, class_name: str) -> set[str]:
    if module_path not in sys.modules:
        __import__(module_path, fromlist=[class_name])
    module = sys.modules[module_path]
    cls = getattr(module, class_name)
    defined: set[str] = set()
    for base in getattr(cls, "__mro__", (cls,)):
        defined.update(vars(base))
        defined.update(getattr(base, "__annotations__", {}))
        defined.update(getattr(base, "__slots__", ()))
    return defined


def findings() -> Iterator[Finding]:
    for path in sorted(TOOLS_DIR.glob("ai_action_*tools*.py")):
        text = path.read_text(encoding="utf-8")
        annotations = dict(ANNOTATION.findall(text))
        reached: dict[str, set[str]] = {}
        for alias, method in CALL.findall(text):
            reached.setdefault(alias, set()).add(method)
        for alias, used in sorted(reached.items()):
            kind = annotations.get(alias)
            if not kind or kind in SKIP_CLASSES:
                yield Finding(path.name, alias, kind, tuple(sorted(used)), (), False)
                continue
            if "." in kind:
                head, class_name = kind.rsplit(".", 1)
                module_path = f"construction_pm.{head}"
            else:
                class_name = kind
                module_path = _imported_as(text, kind) or "construction_pm"
            try:
                defined = _methods_of(module_path, class_name)
            except Exception:  # noqa: BLE001 - an unimportable service is reported, not guessed
                yield Finding(path.name, alias, kind, tuple(sorted(used)), (), False)
                continue
            # Dunder plumbing and attributes read without parentheses are not the contract at issue;
            # only a name called like a method on the injected service is.
            missing = tuple(sorted(used - defined))
            yield Finding(path.name, alias, f"{module_path}.{class_name}", tuple(sorted(used)), missing, True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit the records instead of a table")
    parser.add_argument(
        "--out", type=Path, default=None, help="write the JSON records here instead of stdout"
    )
    args = parser.parse_args(argv)

    rows = list(findings())
    broken = [row for row in rows if row.missing]
    unresolved = [row for row in rows if not row.resolved]

    if args.json:
        payload = {
            "checked": len(rows),
            "aliases_reached": sum(len(row.reached) for row in rows),
            "missing": [
                {"module": r.module, "alias": r.alias, "service": r.service, "methods": list(r.missing)}
                for r in broken
            ],
            "unresolved": [
                {"module": r.module, "alias": r.alias, "annotated_as": r.service} for r in unresolved
            ],
        }
        text = json.dumps(payload, indent=1, sort_keys=True)
        if args.out:
            args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
            print(f"-> {args.out}")
        else:
            print(text)
    else:
        for row in rows:
            state = "ok" if not row.missing and row.resolved else ("MISSING" if row.missing else "?")
            print(
                f"{state:>8}  {row.module}:{row.alias} -> {row.service}"
                f"  reaches {len(row.reached)}"
                + (f"  MISSING {list(row.missing)}" if row.missing else "")
            )
        print(
            f"aliases: {len(rows)}  methods reached: {sum(len(r.reached) for r in rows)}  "
            f"missing: {len(broken)}  unresolved: {len(unresolved)}"
        )

    for row in broken:
        print(f"MISSING {row.module}: {row.alias}.{list(row.missing)}", file=sys.stderr)
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
