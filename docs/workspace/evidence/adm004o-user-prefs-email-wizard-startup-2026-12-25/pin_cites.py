"""ADM-004o: re-pin every tracked cite in the files this unit ships, and refuse the shapes that cannot outlive a run.

`header_walk.py` here arrived as a copy of ADM-004n's instrument and did a different unit's job: it rewrote that
harness's header from figures only its artifacts hold (a repaint-gap census, a body-mark tally) and closed on an
assertion this unit can never satisfy, because ADM-004o's two artifacts sit on two different products - the red walk
served the head before the live-sync fix, the next one serves the head after it. Running it here would have booked
another unit's claims under this unit's name, the same fault `fetch_ci.py` had when it arrived. So this instrument
does only what ADM-004o's own records need, on the tree they are written against:

  1. every code cite (`file.ts:12-34`, and a bare `:12-34` that continues one) inside the comments of the files this
     unit touches resolves inside a file this checkout holds, in the right order, with real code in the span. This
     is what caught the drift after this unit's own product fix: inserting lines above the shell's submit handler
     moved the anchor the harness header quoted;
  2. no head sha appears in those comments (a 9-40 character hex token containing a letter), because a rebased
     branch makes the sentence false while the code stays correct;
  3. no run-dependent tally appears in them either - pass/fail figures, leg counts, wire-census numbers - for the
     same reason. Those live in `witness.json`, and `read_marks.py` prints them from there.

Two matching faults were found in this script's own first version, both of the same kind - a lookup that is quiet
about what it failed to see, and one whose answer depends on the order the walk happened to visit files:

  a. the cite pattern admitted no `/`, so every path-qualified cite was invisible. Nine of them sat in the tracked
     files uncounted and unchecked, including `src/construction_pm/http/wsgi.py:163-171` in the shell and
     `.github/workflows/line5-browser-witness.yml:291-305` in the harness: the instrument printed "ok" about cites
     it had never read. The pattern now takes a path, and a path is resolved against the repository root;
  b. a bare basename was looked up in an index built with `setdefault`, so `pages.txt` - which this checkout holds
     six times, once per Help corpus - resolved to whichever copy `os.walk` reached first. A span check against the
     wrong copy is a verdict about nothing. A cite that names a directory (`engineering-v26/pages.txt`) is now
     matched by suffix, and a code basename that matches more than one file is reported as CONTESTED and refused
     rather than guessed, because the only sound repair is to qualify the cite in the comment. A *corpus* basename
     that is contested is still counted and reported, not refused: re-qualifying the transcription cites other
     units wrote into the shell and the dialogs is a bulk edit outside this unit's diff, and refusing here would
     only teach the next reader to run the script with the check switched off.

The shape scan carried a third fault of its own, found on the merged tree. A word boundary before a number does not
exclude a number glued to a word by a hyphen, so `workspace-desktop-shell.ts:1514` - another unit's sentence, "the
row-96 walk pressed this row", where 96 is a register row label - was reported as a scenario or leg count. The
instrument was demanding an edit to prose this unit does not own, which is the blame-scope fault in reverse. The
leading boundary is now a lookbehind that also rejects a preceding word character, dot or hyphen, and the selftest
plants both the tallies that must still fire and the labels that must stay quiet.

Corpus cites into the Help PDFs' transcriptions (`engineering:30948`, `docs/reference/help/engineering-v26/pages.txt:2119-2126`)
are located when the cite names the corpus and counted when it does not; neither kind is span-asserted, because
those files are line-stable references rather than code this unit moves.

The script writes nothing. Exit codes so a caller can chain it: 0 clean, 1 a cite or a forbidden shape was found,
2 the instrument could not read one of its own inputs, 3 the selftest disagreed with the resolver.

Used by: `py -3 pin_cites.py` from D:/Temp/adm004o, and `py -3 pin_cites.py --selftest` to prove the resolver
still refuses the shapes it was rewritten to refuse.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
WEB = REPO / "apps" / "web"
FILES = [
    WEB / "e2e" / "adm004o-user-prefs-email-wizard-startup-v26.mjs",
    WEB / "src" / "workspace-preference-live-wiring.test.ts",
    WEB / "src" / "workspace-desktop-shell.ts",
    WEB / "src" / "workspace-dialogs.ts",
    WEB / "src" / "workspace-user-preferences.ts",
]
CODE_EXT = ("ts", "mjs", "json", "py", "yml")
DOC_EXT = ("md", "tsv", "txt")
EXT = "|".join(CODE_EXT + DOC_EXT)
# An optional directory prefix first, and only then a basename. The longest form is what a cite is written in
# when the author knew which file they meant, so it must win: matching the basename half of
# `docs/reference/help/engineering-v26/pages.txt:2119` and resolving it by index would answer a different
# question than the one the sentence asks.
CITE = re.compile(
    r"(?:^|[\s(`,;])(?P<file>(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.(?:" + EXT + r")):(?P<a>\d{1,5})(?:-(?P<b>\d{1,5}))?(?![0-9])"
)
# A bare ":12-34" continues the nearest preceding file mention. The lookbehind is what keeps an IP port
# (127.0.0.1:4193) and a corpus name (engineering:30948) out of the census - both have a word character
# or a dot before the colon, so neither reads as a citation of a file this unit can move.
BARE = re.compile(r"(?<![\w.]):(?P<a>\d{1,5})(?:-(?P<b>\d{1,5}))?(?![0-9])")
SHA_SHAPE = re.compile(r"\b[0-9a-f]{9,40}\b")
# NOT_STUCK is a lookbehind rather than a word boundary because the shape sought is a tally, not a label:
# `row-96 walk` names a register row, and the noun after the number happens to be on the list. The narrower test
# still reads "6 legs" and "2 + 4 of 6" as the run-dependent figures they are, which the selftest plants both ways.
NOT_STUCK = r"(?<![\w.-])"
TALLY_SHAPES = [
    (re.compile(NOT_STUCK + r"\d+\s*\+\s*\d+\s*(?:-|of)?\s*\d*\b"), "pass/fail tally"),
    (re.compile(NOT_STUCK + r"\d+\s+(?:of\s+)?(?:scenarios?|legs?|suites?|screenshots?|walks?)\b", re.I), "scenario or leg count"),
    (re.compile(NOT_STUCK + r"\d+\s+(?:pass|passed|fail|failed|green|red)\b", re.I), "pass/fail figure"),
]
SKIP_DIRS = {"node_modules", ".git", "dist", "artifacts", ".next", "build", "__pycache__", ".venv"}

BY_NAME: dict[str, list[Path]] = {}
BY_PATH: set[str] = set()


def build_index() -> None:
    """Every source file in the checkout, by basename and by repo-relative path, so a server-Python cite is checkable too."""
    for dirpath, dirnames, filenames in os.walk(REPO):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            ext = name.rsplit(".", 1)[-1] if "." in name else ""
            if ext in CODE_EXT + DOC_EXT:
                full = Path(dirpath) / name
                rel = full.as_posix()[len(REPO.as_posix()) + 1:]
                BY_NAME.setdefault(name, []).append(full)
                BY_PATH.add(rel.lower())


def resolve(cited: str) -> tuple[Path | None, str]:
    """The file a cite means, or why it cannot be answered. Never a guess from walk order."""
    if "/" in cited:
        if cited.lower() in BY_PATH:
            return REPO / cited, "path"
        # A shortened path (`engineering-v26/pages.txt`) still names a directory, so match it as a suffix.
        # Longest first: `help/engineering-v26/pages.txt` and `engineering-v26/pages.txt` can both reach one file,
        # and the more specific spelling must be the one trusted.
        tail = cited.lower()
        hits = sorted((r for r in BY_PATH if r == tail or r.endswith("/" + tail)), key=len)
        real = {REPO / r for r in hits}
        if len(real) == 1:
            return next(iter(real), None), "suffix"
        if len(real) > 1:
            return None, f"contest({len(real)})"
        return None, "absent"
    cands = BY_NAME.get(cited, [])
    if len(cands) == 1:
        return cands[0], "basename"
    if not cands:
        return None, "absent"
    return None, f"contest({len(cands)})"


def comment_lines(lines: list[str]) -> list[tuple[int, str]]:
    """The lines that are comment or docblock text, which is where a tracked claim lives."""
    out: list[tuple[int, str]] = []
    in_block = False
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("/*"):
            in_block = True
        if in_block or stripped.startswith("*") or stripped.startswith("//") or stripped.startswith("#"):
            out.append((i, line))
        if "*/" in stripped:
            in_block = False
    return out


def check_span(label: str, path: Path, a: int, b: int, problems: list[str]) -> None:
    lines = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
    if b < a:
        problems.append(f"{label} runs backwards ({a}-{b})")
        return
    if a < 1 or b > len(lines):
        problems.append(f"{label} falls outside a {len(lines)}-line {path.name}")
        return
    body = " ".join(lines[i - 1].strip() for i in range(a, b + 1))
    if not body or set(body) <= set("*/ "):
        problems.append(f"{label} is an empty or comment-only span in {path.name}")


def selftest() -> int:
    """Prove the resolver refuses the shapes it was rewritten to refuse.

    Each case states the cite, the answer wanted, and why a wrong answer would have been silent: a mis-resolved
    basename used to print nothing at all, and a path-qualified cite used to be skipped as though absent.
    """
    cases = [
        # A cite into the shell: one copy in the checkout, reachable by basename. The resolver answers about the
        # file, not the span, so the line number stays out of the case.
        ("workspace-desktop-shell.ts", "basename", "a unique basename must resolve"),
        # The fault this rewrite exists for: six pages.txt, one per corpus, and no directory named.
        ("pages.txt", "contest", "a basename the walk would answer by visit order must be refused"),
        # The same file, qualified: now there is exactly one answer, and the cite is worth locating.
        ("docs/reference/help/engineering-v26/pages.txt", "path", "a repo-rooted path is the author's own answer"),
        ("engineering-v26/pages.txt", "suffix", "a shortened path still names the corpus"),
        # The other fault: a real cite the old pattern could not see at all.
        ("src/construction_pm/http/wsgi.py", "path", "server Python cites are checkable and were invisible"),
        ("no-such-line/nothing.ts", "absent", "a path this checkout lacks must be named, not skipped"),
        ("no-such-file-anywhere.ts", "absent", "a basename this checkout lacks must be named, not skipped"),
    ]
    failures: list[str] = []
    for cited, want, why in cases:
        got, how = resolve(cited)
        got_kind = how.split("(")[0]
        if got_kind != want:
            failures.append(f"{cited}: resolver said {got_kind}, wanted {want} ({why})")
    # And the pairing fault: a contested basename must stay a refusal for code, because a span read from the wrong
    # copy would certify a claim that was never looked at. Corpus files keep their older contract (counted, not
    # located) because re-qualifying other units' transcription cites is not this unit's edit to make.
    if resolve("workspace-desktop-shell.ts")[1].startswith("contest"):
        failures.append("a unique code basename was reported contested, so every code cite would be refused")
    if not resolve("pages.txt")[1].startswith("contest"):
        failures.append("pages.txt resolved to one copy by walk order; the mis-book this rewrite removed is back")
    # Three primitive-level negatives, so a green selftest means the checks exist and not merely that the
    # resolver was called. Each one plants its own input; none of them reads a tracked file's prose.
    probe = "see src/construction_pm/http/wsgi.py:163-171 and pages.txt:2119 for the served routes."
    OLD = re.compile(r"(?:^|[\s(`,;])(?P<file>[A-Za-z0-9_.-]+\.(?:ts|mjs|json|py|yml|md|tsv|txt)):(?P<a>\d{1,5})(?:-(?P<b>\d{1,5}))?(?![0-9])")
    seen = {m["file"] for m in CITE.finditer(probe)}
    blind = {m["file"] for m in OLD.finditer(probe)}
    if "src/construction_pm/http/wsgi.py" not in seen:
        failures.append(f"the shipped pattern still cannot see a path-qualified cite: {sorted(seen)}")
    if "src/construction_pm/http/wsgi.py" in blind:
        failures.append("the pre-rewrite pattern is recorded as seeing what it never saw, so this case proves nothing")
    if not resolve("index.ts")[1].startswith("contest"):
        failures.append("index.ts is not contested in this checkout, so the code-refusal branch went untested")
    real = resolve("workspace-desktop-shell.ts")[0]
    span_lines = real.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").count("\n") + 1
    out_of_range: list[str] = []
    check_span("selftest beyond-end", real, span_lines + 500, span_lines + 501, out_of_range)
    if len(out_of_range) != 1 or "falls outside" not in out_of_range[0]:
        failures.append(f"an out-of-range span did not produce the one problem it must: {out_of_range}")
    empty_span: list[str] = []
    check_span("selftest backwards", real, 40, 30, empty_span)
    if len(empty_span) != 1 or "runs backwards" not in empty_span[0]:
        failures.append(f"a backwards span did not produce the one problem it must: {empty_span}")
    # The shape scan, both directions. The lookbehind was added to stop one false report, so this is the case that
    # proves it stopped only that one: a planted tally must still fire, a planted hyphenated label must not. The
    # boundary is checked per sentence rather than by counting, so adding a pattern cannot quietly pass.
    must_fire = [
        "the walk booked 6 legs green.",
        "rollup said 12 pass and 3 fail.",
        "the run printed 2 + 4 of 6 before it threw.",
        "collected nine of them: 9 screenshots in the bundle.",
    ]
    must_stay_quiet = [
        "the row-96 walk pressed this row as the served Viewer.",
        "scene-08 opened the dialog the table-layout harness names.",
        "chapter 3 lists codes such as 12-34 for the activity.",
    ]
    for sentence in must_fire:
        if not any(rx.search(sentence) for rx, _ in TALLY_SHAPES):
            failures.append(f"a planted tally no longer fires the shape scan: {sentence}")
    for sentence in must_stay_quiet:
        hit = next((what for rx, what in TALLY_SHAPES if rx.search(sentence)), "")
        if hit:
            failures.append(f"a hyphenated label is still read as {hit}: {sentence}")
    if failures:
        for f in failures:
            print("SELFTEST " + f)
        print("PIN-CITES SELFTEST RED")
        return 3
    print(f"selftest: {len(cases)} resolver cases behaved as written; 5 primitive negatives fired (invisible path "
          f"cite, contested code basename, out-of-range span, backwards span, blanket refusal); "
          f"{len(must_fire)} planted tallies fired and {len(must_stay_quiet)} planted labels stayed quiet")
    return 0


def main() -> int:
    build_index()
    if "--selftest" in sys.argv:
        return selftest()
    for path in FILES:
        if not path.is_file():
            print(f"MISSING {path}", file=sys.stderr)
            return 2
    problems: list[str] = []
    shapes: list[str] = []
    code_cites = 0
    corpus_cites = 0
    corpus_contested = 0
    bare_unchecked = 0
    bare_continued = 0
    by_path = by_suffix = by_basename = 0
    LIST = "--list" in sys.argv
    for path in FILES:
        lines = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
        last: Path | None = None
        last_cited = ""
        for number, raw in comment_lines(lines):
            # An ISO date is not a line span: "the owner's 2026-12-18 directive" would otherwise read as :2026-12.
            text = re.sub(r"\b20\d{2}-\d{2}-\d{2}\b", "DATE", raw)
            matched = []
            for match in CITE.finditer(text):
                name, a, b = match.group("file"), int(match.group("a")), match.group("b")
                matched.append(match.span())
                ext = name.rsplit(".", 1)[1]
                label = f"{path.name}:{number} -> {name}:{a}{'' if b is None else f'-{b}'}"
                target, how = resolve(name)
                if how.startswith("contest"):
                    copies = re.match(r"contest\((\d+)\)", how)[1]
                    if ext in DOC_EXT:
                        corpus_cites += 1
                        corpus_contested += 1
                        if LIST:
                            print(f"CORPUS {label} [contested x{copies}] not located, counted")
                        last = None
                        continue
                    cands = BY_NAME.get(name, []) if "/" not in name else []
                    where = ("  ".join(c.as_posix()[len(REPO.as_posix()) + 1:] for c in cands[:4])
                             if cands else "several files sit under the directories that suffix names")
                    problems.append(f"{label}: {name} matches {copies} files ({where}); qualify the cite with its directory")
                    last = None
                    continue
                if target is None:
                    problems.append(f"{label}: this checkout holds no {name}")
                    last = None
                    continue
                if ext in DOC_EXT:
                    corpus_cites += 1
                    if LIST:
                        print(f"CORPUS {label} [{how}] {target.name}")
                    last = None           # a corpus mention cannot anchor a following bare cite
                    continue
                code_cites += 1
                by_path += how == "path"
                by_suffix += how == "suffix"
                by_basename += how == "basename"
                last = target
                last_cited = name
                if LIST:
                    print(f"CHECK {label} [{how}]")
                check_span(label, target, a, int(b) if b else a, problems)
            for match in BARE.finditer(text):
                if any(s <= match.start() < e for s, e in matched):
                    continue
                a, b = int(match.group("a")), match.group("b")
                if last is None:
                    bare_unchecked += 1   # no code file named before it (a corpus mention, or the block's start)
                    continue
                label = f"{path.name}:{number} -> {last_cited}:{a}{'' if b is None else f'-{b}'} (bare)"
                code_cites += 1
                bare_continued += 1
                if LIST:
                    print("CHECK " + label)
                check_span(label, last, a, int(b) if b else a, problems)
            for rx, what in TALLY_SHAPES:
                if rx.search(text):
                    shapes.append(f"{path.name}:{number} {what}: {raw.strip()[:120]}")
            for token in SHA_SHAPE.findall(text):
                if any(ch.isalpha() for ch in token):
                    shapes.append(f"{path.name}:{number} sha-shaped token {token}: {raw.strip()[:120]}")
    print(f"scanned {len(FILES)} tracked files: {code_cites} code cite(s) checked "
          f"({by_path} by repo path, {by_suffix} by directory suffix, {by_basename} by unique basename, "
          f"{bare_continued} continuing an earlier cite), "
          f"{corpus_cites} corpus cite(s) counted but not span-asserted "
          f"({corpus_cites - corpus_contested} located, {corpus_contested} naming a basename this checkout holds "
          f"more than one copy of), "
          f"{bare_unchecked} bare number(s) left unchecked because no code file is named before them")
    for p in problems:
        print("CITE  " + p)
    for s in shapes:
        print("SHAPE " + s)
    if problems or shapes:
        print(f"PIN-CITES RED: {len(problems)} cite problem(s), {len(shapes)} run-dependent shape(s)")
        return 1
    print("PIN-CITES ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
