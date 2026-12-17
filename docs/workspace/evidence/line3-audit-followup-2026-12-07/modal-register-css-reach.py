"""Modal-register CSS reach: can a `<dialog>` appended to body see the rules it depends on?

Run from the repository root:

  # the shipped stylesheet
  py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/modal-register-css-reach.py

  # any other copy, to compare two trees with one metric
  py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/modal-register-css-reach.py --css "C:/path/to/styles.css"

`global-change-definition-css-reach.py` (the Comparisons-era measurement) has two weaknesses
this one fixes, which matters now that the numbers decide whether the owner's option ب worked:

  * it matches a class with `\\.NAME\\b`, and in CSS `\\b` also matches in front of a hyphen, so
    `.cp-register-table` is credited with the rules of `.cp-register-table-wrap`; here a class
    name must be followed by something that is not a class-name character, which is the
    boundary a browser uses;
  * it classifies a whole *rule* as stranded when the rule text contains `.cp-p6`, but a rule
    is a comma-separated selector list, and after the migration one rule carries both the
    `.cp-p6` item and its modal alias. This script therefore walks the alternatives and calls a
    rule reachable when at least one alternative can match inside the dialog.

An alternative can match when it names no standalone `.cp-p6` (the modal is not inside the app
shell) and every other class and `data-*` token in its chain is a token the window's own module
mentions. That is the same satisfiability test `modal-register-css-migrate.py` uses to decide
which aliases to write, so the two scripts cannot disagree about what "reachable" means.

SCOPE: read-only measurement, no assertions about correctness of appearance.
"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
DEFAULT_CSS = [
    REPO / "apps" / "web" / "public" / "styles.css",
    REPO / "apps" / "web" / "styles.css",
]
SRC = REPO / "apps" / "web" / "src"
WINDOWS = {
    "global-change register": (SRC / "workspace-global-changes.ts", ".cp-modal-register"),
    "comparisons window": (SRC / "workspace-comparisons.ts", ".cp-modal-register"),
    "apply-actuals window": (SRC / "workspace-apply-actuals.ts", ".cp-modal-register"),
    "scenario merge dialog (line 2, byte-identical)": (SRC / "scenario-merge-dialog.ts", ".cp-scenario-dialog"),
}
# A CSS identifier ends at anything that is not a letter, digit, dash, underscore or %.
NOT_CLASS_CHAR = re.compile(r"(?![\w-])")
P6_STANDALONE = re.compile(r"\.cp-p6" + NOT_CLASS_CHAR.pattern)
CLASS_TOKEN = re.compile(r"\.([a-zA-Z][\w-]*)")
DATA_TOKEN = re.compile(r"\[([a-zA-Z-]+)")


def mentioned_tokens(source: str) -> set[str]:
    """Class and `data-*` names the module's markup can put on an element (see the migrate script)."""
    return set(re.findall(r"\bcp-[a-z][\w-]*\b", source)) | set(
        re.findall(r"\bdata-[a-z][\w-]*\b", source)
    )


def classes_emitted(source: str) -> list[str]:
    """Only the classes the markup writes out, so the report lists what a dialog really shows."""
    found: set[str] = set()
    for match in re.finditer(r'class(?:Name)?\s*=\s*"([^"]*)"', source):
        for token in match.group(1).split():
            if "${" not in token and not token.startswith("?") and token.startswith("cp-"):
                found.add(token)
    for match in re.finditer(r'class="([^"]+)"', source):
        for token in match.group(1).split():
            if "${" not in token and not token.startswith("?") and token.startswith("cp-"):
                found.add(token)
    return sorted(found)


def rule_blocks(css: str) -> list[tuple[list[str], str, int]]:
    out: list[tuple[list[str], str, int]] = []
    css = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        raw = match.group(1)
        if " ".join(raw.split()).startswith("@"):
            continue
        alternatives = [" ".join(part.split()) for part in raw.split(",") if part.strip()]
        start = match.start(1) + len(raw) - len(raw.lstrip())
        out.append((alternatives, match.group(2).strip(), css.count("\n", 0, start) + 1))
    return out


def matches_inside_modal(alt: str, scope: str, tokens: set[str]) -> bool:
    if P6_STANDALONE.search(alt):
        return False
    needed = {name for name in CLASS_TOKEN.findall(alt) if name.startswith("cp-")} | {
        name for name in DATA_TOKEN.findall(alt) if name.startswith("data-")
    }
    needed.discard(scope.lstrip("."))
    return needed <= tokens


def reach(rules, name: str, scope: str, tokens: set[str]) -> tuple[int, int, list[str]]:
    """(rules naming the class, rules with a reachable alternative, the reachable alternatives)."""
    mentions = [(alts, line) for alts, _, line in rules if any(
        re.search(r"\." + re.escape(name) + NOT_CLASS_CHAR.pattern, alt) for alt in alts)]
    reachable: list[str] = []
    widened = 0
    for alts, _line in mentions:
        seen = [alt for alt in alts if matches_inside_modal(alt, scope, tokens)]
        if seen:
            widened += 1
            reachable.extend(seen)
    return len(mentions), widened, reachable


def main() -> int:
    args = sys.argv[1:]
    if "--css" in args:
        path = Path(args[args.index("--css") + 1])
        css_paths = [path]
    else:
        css_paths = [p for p in DEFAULT_CSS if p.is_file()]
    if not css_paths:
        print("no stylesheet found", file=sys.stderr)
        return 2
    copies = {path: path.read_text(encoding="utf-8") for path in css_paths}
    identical = len({re.sub(r"\s+", " ", t) for t in copies.values()}) == 1
    css = copies[css_paths[0]]
    rules = rule_blocks(css)
    print(f"stylesheet: {css_paths[0]}")
    print(f"copies checked: {', '.join(str(p.relative_to(REPO)) if p.is_relative_to(REPO) else str(p) for p in css_paths)}"
          f"  identical={identical}  rules={len(rules)}")
    for label, (path, scope) in WINDOWS.items():
        if not path.is_file():
            print(f"\n== {label}: source absent, skipped")
            continue
        source = path.read_text(encoding="utf-8")
        classes = classes_emitted(source)
        tokens = mentioned_tokens(source)
        total = widened = 0
        stranded_classes: list[str] = []
        print(f"\n== {label}  ({path.name}: {len(classes)} classes emitted, scope {scope})")
        for name in classes:
            hits, seen, reachable = reach(rules, name, scope, tokens)
            total += hits
            widened += seen
            state = ("no rule" if not hits else "reachable" if hits == seen else (
                "partly reachable" if seen else "unreachable-as-modal"))
            if hits and not seen:
                stranded_classes.append(name)
            elif hits and seen < hits:
                stranded_classes.append(name + " (partial)")
            print(f"   .{name:<26} rules {hits:>3}  reachable-as-modal {seen:>3}  {state}")
        print(f"   rules naming these classes: {total}  reachable as a modal: {widened}"
              f"  classes with no reachable rule: {len([n for n in stranded_classes if not n.endswith(')')])}")
        print(f"   still without modal styling: {', '.join('.' + n for n in stranded_classes) or 'none'}")
    scope_rules = {
        scope: [line for alts, _body, line in rules if any(scope in alt for alt in alts)]
        for scope in (".cp-modal-register", ".cp-scenario-dialog")
    }
    for scope, lines in scope_rules.items():
        print(f"\n== rules carrying {scope}: {len(lines)}")
        for line in lines[:12]:
            print(f"   line {line}")
    bare = [
        f"line {line}: {{ {' '.join(body.split())} }}"
        for alts, body, line in rules
        if [alt for alt in alts if alt.strip() == ".cp-p6"]
    ]
    print(f"\n== bare .cp-p6 rules (why the scope class is not simply added to a dialog): {len(bare)}")
    for entry in bare:
        print(f"   {entry}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
