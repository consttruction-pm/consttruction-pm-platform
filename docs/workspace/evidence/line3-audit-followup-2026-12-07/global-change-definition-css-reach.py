"""Global Change specifications register: does the register window's markup reach any CSS?

Run from the repository root:

  py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/global-change-definition-css-reach.py

The window is opened as a `<dialog>` appended to `document.body`
(`apps/web/src/workspace-global-changes.ts`, `mountWorkspaceGlobalChangesDialog`), while the
register classes it emits are styled by rules written under `.cp-p6` (which `apps/web/src/main.ts`
puts on the app shell, not on a modal). This script reads the two sources the shipped bundle
compiles - the window module and `apps/web/public/styles.css` - and reports, per class the window
emits, how many rules mention it and how many of those require a `.cp-p6` ancestor. It is the
evidence for the "styling gap" section of `global-change-definition-register.md`; the same query
run over the merged Comparisons window and line 2's scenario-merge dialog shows the gap is
app-wide, which is why this package reports it instead of inventing a fourth workaround.

SCOPE: read-only measurement, no assertions about correctness of appearance.
"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WHITESPACE = re.compile(r"\s+")
CSS_CANDIDATES = [
    REPO / "apps" / "web" / "public" / "styles.css",
    REPO / "apps" / "web" / "styles.css",
]
WINDOWS = {
    "global-change register (this package)": REPO / "apps" / "web" / "src" / "workspace-global-changes.ts",
    "comparisons window (merged 90033e9bc)": REPO / "apps" / "web" / "src" / "workspace-comparisons.ts",
    "scenario merge dialog (line 2)": REPO / "apps" / "web" / "src" / "scenario-merge-dialog.ts",
}


def classes_emitted(source: str) -> list[str]:
    found: set[str] = set()
    for match in re.finditer(r'class="([^"]+)"', source):
        for token in match.group(1).split():
            # A token with `${` anywhere in it is interpolated, not static evidence.
            if "${" not in token and not token.startswith("?"):
                found.add(token)
    return sorted(found)


def rule_blocks(css: str) -> list[tuple[str, str, int]]:
    out: list[tuple[str, str, int]] = []
    # Comments sit between rules and would otherwise be read as part of the selector. They are
    # blanked rather than removed so every reported line number still matches the real file.
    css = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        raw = match.group(1)
        selector = raw.strip()
        if selector.startswith("@"):
            continue
        # The line the selector really starts on: skip the whitespace between the
        # previous rule's brace and this one.
        start = match.start(1) + len(raw) - len(raw.lstrip())
        out.append((selector, match.group(2).strip(), css.count("\n", 0, start) + 1))
    return out


def main() -> int:
    css_paths = [p for p in CSS_CANDIDATES if p.is_file()]
    if not css_paths:
        print("no stylesheet found", file=sys.stderr)
        return 2
    copies = {}
    for path in css_paths:
        copies[path] = path.read_text(encoding="utf-8")
    identical = len({re.sub(r"\s+", " ", t) for t in copies.values()}) == 1
    css = copies[css_paths[0]]
    rules = rule_blocks(css)
    print(f"stylesheets: {', '.join(str(p.relative_to(REPO)) for p in css_paths)}"
          f"  identical={identical}  rules={len(rules)}")
    for label, path in WINDOWS.items():
        if not path.is_file():
            print(f"\n== {label}: source absent, skipped")
            continue
        classes = classes_emitted(path.read_text(encoding="utf-8"))
        print(f"\n== {label}  ({path.name}: {len(classes)} classes emitted)")
        total = 0
        stranded = 0
        for name in classes:
            hits = [sel for sel, _, _ in rules if re.search(r"\." + re.escape(name) + r"\b", sel)]
            needs_p6 = [sel for sel in hits if ".cp-p6" in sel]
            total += len(hits)
            stranded += len(needs_p6)
            state = "unreachable-as-modal" if hits and len(needs_p6) == len(hits) else (
                "no rule" if not hits else "partly reachable")
            print(f"   .{name:<22} rules {len(hits):>3}  behind .cp-p6 {len(needs_p6):>3}  {state}")
        print(f"   total rules for this window: {total}, of which {stranded} need a .cp-p6 ancestor")
    dialog_rule = [f"{sel} (line {line})" for sel, _, line in rules if "cp-gchange-dialog" in sel]
    print(f"\n== rules naming the modal frame itself (.cp-gchange-dialog): {len(dialog_rule)}")
    for entry in dialog_rule:
        print(f"   {entry}")
    bare = [
        f"line {line}: {{ {WHITESPACE.sub(' ', body).strip()} }}"
        for sel, body, line in rules
        if sel.strip() == ".cp-p6"
    ]
    print("== bare .cp-p6 rules — this is why the scope class cannot simply be added to a dialog:")
    for entry in bare:
        print(f"   {entry}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
