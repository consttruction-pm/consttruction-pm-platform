"""Owner decision (ب): migrate the four register windows onto one shared modal scope.

Run from the repository root:

  # measure only, writes nothing
  py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/modal-register-css-migrate.py

  # apply the same plan to both stylesheet copies
  py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/modal-register-css-migrate.py --write

Four windows open as a `<dialog>` appended to `document.body`: the Global Change specification
register (apps/web/src/workspace-global-changes.ts), the Comparisons window
(workspace-comparisons.ts), the Apply Actuals window (workspace-apply-actuals.ts) and line 2's
scenario merge dialog (scenario-merge-dialog.ts). Their markup is styled by rules written under
`.cp-p6`, which sits on the app shell, so as modals those rules never match (see
`modal-register-css-reach.py` for the measurement). The bare `.cp-p6` block cannot be copied onto
a dialog frame - it sets `height: 100vh; overflow: hidden`, which would size a modal to the
viewport - which is why the windows carry their own scope class: `.cp-modal-register` on the three
register frames, and the scenario dialog's existing `.cp-scenario-dialog` frame class, so line 2's
byte-identical file is aliased purely in CSS.

The transformation is deliberately narrow:

  * an alternative is aliased only when it *starts* with the standalone `.cp-p6` token (so
    `.cp-p6-network`, `.cp-p6.cp-x` and `body:has(.cp-app-shell.cp-p6)` are left alone),
  * and only when every class and every `data-*` name later in that chain is a token one of the
    four modules actually mentions - otherwise the alias could never match inside a dialog and
    would only pad the migration count, so the rule is reported as window-nested instead,
  * and when the class right after the scope is one the `<dialog>` frame itself carries
    (`.cp-desktop-dialog`, `.cp-gchange-dialog`, `.cp-comparisons-dialog`,
    `.cp-apply-actuals-dialog`), the alias folds it into a compound (`.cp-modal-register.cp-desktop-dialog`)
    because a descendant selector could never match the element that carries both classes.

An alias is the original alternative with the leading token swapped and nothing else changed
(asserted per alias below), so this is a widening of selectors, not a restyling: every declaration
body, the rule count and the brace balance are asserted unchanged, the two stylesheet copies are
written from one string so they stay byte-identical, and CRLF line endings are preserved.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
CSS_PATHS = [
    REPO / "apps" / "web" / "styles.css",
    REPO / "apps" / "web" / "public" / "styles.css",
]
SRC = REPO / "apps" / "web" / "src"
REGISTER_WINDOWS = [
    SRC / "workspace-global-changes.ts",
    SRC / "workspace-comparisons.ts",
    SRC / "workspace-apply-actuals.ts",
]
SCENARIO_WINDOWS = [SRC / "scenario-merge-dialog.ts"]
ALL_SOURCES = REGISTER_WINDOWS + SCENARIO_WINDOWS
REGISTER_SCOPE = ".cp-modal-register"
SCENARIO_SCOPE = ".cp-scenario-dialog"
SCOPE_TOKEN = re.compile(r"^(\s*)\.cp-p6(?![\w-])")
SCOPE_LEAD = re.compile(r"^(\s*)(?:\.cp-p6|\.cp-modal-register|\.cp-scenario-dialog)(?![\w-])")
CLASS_TOKEN = re.compile(r"\.([a-zA-Z][\w-]*)")
DATA_TOKEN = re.compile(r"\[([a-zA-Z-]+)")

BASE_BLOCK = f"""
/* ---------------------------------------------------------------------------
   The shared modal scope (line 3 audit, owner decision ب).

   The Global Change specification register, the Comparisons window and the Apply Actuals
   window each open as a `<dialog>` appended to `document.body`, and line 2's scenario merge
   dialog uses its own frame class; none of them is a descendant of `.cp-p6`. The register
   rules in this file therefore carry an alias selector naming the scope below: without it
   the three windows render as unstyled markup. Only the one inherited token the app shell
   supplied is restated here - `.cp-p6` also sets `height: 100vh` and `overflow: hidden`,
   which belong to a window and would size a dialog to the viewport - so the scope
   deliberately stays small.
--------------------------------------------------------------------------- */
{REGISTER_SCOPE} {{
  font-size: 11px;
}}
"""


def mentioned_tokens(source: str) -> set[str]:
    """Every class or data attribute name the module's markup can put on an element.

    Extraction is by token, not by `class="..."`: these modules also compose classes through
    template interpolation (`class="cp-x ${cond}"`) and through `classList.toggle`, and an
    interpolated class is still a class the rendered dialog carries.
    """
    return set(re.findall(r"\bcp-[a-z][\w-]*\b", source)) | set(
        re.findall(r"\bdata-[a-z][\w-]*\b", source)
    )


def tokens_by_scope() -> dict[str, set[str]]:
    """Which class and data-attribute names each scope class can actually be seen carrying.

    `.cp-modal-register` is on the three register frames, `.cp-scenario-dialog` on line 2's
    dialog, so a chain is only worth aliasing under a scope if that window's own markup names
    every token in it.
    """
    out: dict[str, set[str]] = {REGISTER_SCOPE: set(), SCENARIO_SCOPE: set()}
    for window in REGISTER_WINDOWS:
        out[REGISTER_SCOPE] |= mentioned_tokens(window.read_text(encoding="utf-8"))
    for window in SCENARIO_WINDOWS:
        out[SCENARIO_SCOPE] |= mentioned_tokens(window.read_text(encoding="utf-8"))
    return out


def frame_classes_by_scope() -> dict[str, set[str]]:
    """The classes that sit on the `<dialog>` frame itself, read from the mount code.

    A rule like `.cp-p6 .cp-desktop-dialog` styles the frame element. Its alias must therefore
    be the compound `.cp-modal-register.cp-desktop-dialog`, not the descendant
    `.cp-modal-register .cp-desktop-dialog`, which could never match: the scope class and the
    frame class are on the same element. The frame classes are exactly the classes the modules
    put on the same `className` literal as the scope itself.
    """
    out: dict[str, set[str]] = {}
    literals = re.compile(r'class(?:Name)?\s*=\s*"([^"]*)"')
    for scope in (REGISTER_SCOPE, SCENARIO_SCOPE):
        names: set[str] = set()
        for window in ALL_SOURCES:
            text = window.read_text(encoding="utf-8")
            for match in literals.finditer(text):
                tokens = match.group(1).split()
                if scope.lstrip(".") in tokens:
                    names |= {token for token in tokens if token.startswith("cp-")}
        out[scope] = names - {scope.lstrip(".")}
    return out


def merge_frame(scope: str, alias: str, frames: dict[str, set[str]]) -> str:
    """Fold a frame-class compound onto the scope: `.scope .frame` becomes `.scope.frame`."""
    pattern = re.compile(re.escape(scope) + r"\s+(?=\.([a-zA-Z][\w-]*))")
    match = pattern.search(alias)
    if match is None:
        return alias
    token = match.group(1)
    if token not in frames.get(scope, set()):
        return alias
    return alias[: match.start()] + scope + alias[match.end():]


def split_selectors(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    current = ""
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return parts


def chain_scopes(part: str, tokens: dict[str, set[str]]) -> list[str]:
    """The scopes under which every later token of `part` can appear inside a dialog."""
    if SCOPE_TOKEN.match(part) is None:
        return []
    remainder = SCOPE_TOKEN.sub("", part, count=1)
    class_tokens = {name for name in CLASS_TOKEN.findall(remainder) if name.startswith("cp-")}
    data_tokens = {name for name in DATA_TOKEN.findall(remainder) if name.startswith("data-")}
    if not class_tokens and not data_tokens:
        # `.cp-p6 { }` and `.cp-p6 > table` style rules are shell geometry, not register markup.
        return []
    needed = class_tokens | data_tokens
    return sorted(scope for scope, seen in tokens.items() if needed <= seen)


def plan(css: str, tokens: dict[str, set[str]], frames: dict[str, set[str]]):
    """Return (migrated_text, added_alias_count, per_rule_report, skipped_window_nested)."""
    newline = "\r\n" if "\r\n" in css else "\n"
    masked = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)
    out: list[str] = []
    cursor = 0
    added = 0
    touched: list[str] = []
    skipped: dict[str, int] = {}
    for match in re.finditer(r"([^{}]+)\{", masked):
        raw = match.group(1)
        if raw.strip().startswith("@"):
            continue
        start, brace_at = match.start(1), match.end(1)
        parts = split_selectors(raw)
        existing = {part.strip() for part in parts}
        extra: list[str] = []
        for part in parts:
            stripped = part.strip()
            scopes = chain_scopes(stripped, tokens)
            for scope in scopes:
                lead = SCOPE_LEAD.match(stripped)
                tail = stripped[lead.end():]
                alias = merge_frame(scope, scope + tail, frames)
                # The only permitted differences are the leading token and, for a frame rule,
                # the one space that folds the frame class into the scope compound.
                assert alias in (scope + tail, scope + tail.lstrip(" ")), (stripped, alias)
                if alias == scope + tail.lstrip(" ") and alias != scope + tail:
                    assert re.match(r"\.([a-zA-Z][\w-]*)", tail.lstrip(" ")).group(1) in frames[scope]
                if alias not in existing:
                    existing.add(alias)
                    extra.append(alias)
            if ".cp-p6" in stripped and not scopes:
                skipped[" ".join(stripped.split())] = skipped.get(" ".join(stripped.split()), 0) + 1
        if not extra:
            continue
        out.append(css[cursor:start])
        out.append(raw.rstrip("\r\n").rstrip() + "," + ("," + newline + "  ").join(extra))
        cursor = brace_at
        added += len(extra)
        touched.append(f"{' '.join(parts[0].split())}  +{len(extra)}")
    out.append(css[cursor:])
    return "".join(out), added, touched, skipped


def insert_base(css: str) -> str:
    match = re.search(r"\n\.cp-p6\s*\{[^{}]*\}", css)
    if match is None:
        raise SystemExit("the bare .cp-p6 block was not found; refusing to guess where the scope goes")
    newline = "\r\n" if "\r\n" in css else "\n"
    return css[: match.end()] + newline + BASE_BLOCK.strip("\n").replace("\n", newline) + newline + css[match.end():]


def main() -> int:
    write = "--write" in sys.argv
    originals = [path.read_bytes() for path in CSS_PATHS]
    if len(set(originals)) != 1:
        print("the two stylesheet copies already differ; refusing to rewrite either", file=sys.stderr)
        return 2
    text = originals[0].decode("utf-8")
    tokens = tokens_by_scope()
    frames = frame_classes_by_scope()
    migrated, added, touched, skipped = plan(text, tokens, frames)
    if REGISTER_SCOPE not in migrated:
        print("no alias was produced; the measurement must run before the windows change", file=sys.stderr)
        return 1
    if migrated.count("{") != text.count("{") or migrated.count("}") != text.count("}"):
        print("brace balance changed while aliasing; aborting", file=sys.stderr)
        return 1
    rule_count = len(re.findall(r"\{", text))
    print(f"tokens each scope can carry: {REGISTER_SCOPE} {len(tokens[REGISTER_SCOPE])},"
          f" {SCENARIO_SCOPE} {len(tokens[SCENARIO_SCOPE])}")
    print(f"frame classes folded into the scope compound: {REGISTER_SCOPE}"
          f" {sorted(frames[REGISTER_SCOPE])}, {SCENARIO_SCOPE} {sorted(frames[SCENARIO_SCOPE])}")
    print(f"rules in the stylesheet: {rule_count}; rules widened: {len(touched)};"
          f" alias selectors added: {added}; p6 alternatives left alone (window-nested): {len(skipped)}")
    for entry in touched:
        print(f"   widened  {entry}")
    print("\n-- alternatives kept under .cp-p6 because a dialog cannot carry their chain --")
    for key in sorted(skipped, key=lambda k: -skipped[k])[:12]:
        print(f"   {skipped[key]}x  {key}")
    if not write:
        print("\ndry run; nothing written. pass --write to apply.")
        return 0
    migrated = insert_base(migrated)
    before = sorted(body.replace("\r\n", "\n") for body in re.findall(r"\{[^{}]*\}", text, flags=re.S))
    after = sorted(body.replace("\r\n", "\n") for body in re.findall(r"\{[^{}]*\}", migrated, flags=re.S))
    base_body = "{\n  font-size: 11px;\n}"
    for _ in range(after.count(base_body)):
        after.remove(base_body)
    if after != before:
        print(f"declaration bodies differ ({len(after)} vs {len(before)}); aborting", file=sys.stderr)
        return 1
    for path in CSS_PATHS:
        path.write_bytes(migrated.encode("utf-8"))
    print(f"\nwritten: {', '.join(str(p.relative_to(REPO)) for p in CSS_PATHS)}"
          f"  bytes {len(originals[0])} -> {len(migrated.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
