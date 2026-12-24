"""ADM-004n: book the harness header on claims a rerun cannot falsify.

Two rules, both learned the expensive way on this unit.

1. **No head sha in a tracked comment under `apps/web/`.** A sha written into the harness is invalidated by the very
   pass that measures it and by every later rebase, so the artifact (`witness.json`, shipped in the evidence
   directory) is the single home for head identity.
2. **No run-dependent tally in a tracked comment either.** The pass on the current head recorded a different
   paint/mark pair and a different `paintGapReads` than the pass it replaced, on identical product code, which
   falsified a sentence the previous revision of this header had just written. Only figures the scenarios *assert*
   to a constant survive a rerun, so this instrument keeps those and names the harness line that asserts each one;
   the rest (tab count, key count, the paint/mark pair, the gap count, the wire census) stays in the artifact that
   prints it, and `read_marks.py` in the evidence directory reads it back into `marks-census.log`; the
   patcher that made the harness report it is `count_marks.py`, which is a different instrument.

Every `:NNNN` anchor in the new prose is derived rather than typed: `code_line()` finds the unique line carrying the
assertion's own text, and because every span this script rewrites sits above the code, those numbers are corrected by
the single line-count delta the rewrite introduces, iterated to a fixed point. Afterwards the script re-reads the
file and fails if a cited anchor no longer holds its assertion, if a claim's backing assertion has left the source,
or if any diff line is not a comment line. That last check is what makes a header edit pass-stable: the bytes the
walk executed are provably unchanged, so the booked walk still describes this tree.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
SRC = Path("D:/Temp/adm004n")
HARNESS = REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs"
REL = str(HARNESS.relative_to(REPO)).replace("\\", "/")
BUNDLE_DIR = "docs/workspace/evidence/adm004n-app-wide-window-2026-12-23"
P = " * "
CONT = " *     "
WIDTH = 118

# every figure the rewritten header is allowed to state, and the assertion in this file that backs it
BACKING = {
    "no-row": 'appBefore.scope === "defaults" && appBefore.revision === 0',
    "one-tab": 'entry.key === "application-preferences").length === 1',
    "own-form": "the organization's form did not paint",
    "not-project-form": "the project's form painted inside the organization's tab",
    "twelve-months": "fiscal?.options?.length === 12",
    "three-chars": 'currency?.maxlength === "3"',
    "one-put": 'appWrites.filter((entry) => entry.scenario === "02"',
    "no-project-write": "the organization's Save reached the project route",
    "project-write": "the project tab wrote the reserved path",
    "app-count-held": "the project's Save also wrote the organization's row",
    "one-409": "the stale write did not reach the wire as one conflict",
    "three-writes": "the conflict scenario did not produce its three writes",
    "no-menu": "!shell.trigger && !shell.command",
    "write-refused": "a viewer's write was not refused",
    "row-unmoved": "the refused write moved the row",
    "five-puts": "expected five writes on the reserved path",
    "no-exceptions": "`page exceptions:",
    "no-console": "`console errors:",
    "tally-covers": "saved.paintedPaints >= saved.paintedBodies.length",
    "every-mount": "saved.paintedBodies.every((entry) =>",
}

WORDS = {0: "zero", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}


def word(n) -> str:
    # spell the small counts, because "1 409 on the wire" is not English
    return WORDS.get(int(n), str(n))


def wrap(first: str, sentences: list[str], lead: str = P + "  ") -> list[str]:
    """Flow prose into comment lines: `first` leads the span, continuations indent under it.

    A sentence of `"\\n"` starts a new bullet instead of continuing the paragraph, because these spans hold several
    bullets and `wrap` would otherwise run them together.
    """
    out, cur, col = [], "", lead

    def flush(newline: bool = False):
        nonlocal cur, col
        if cur:
            out.append((col + cur).rstrip())
        cur = ""
        col = lead if newline else CONT

    for token in [first] + sentences:
        if token == "\n":
            flush(newline=True)
            continue
        for w in token.split():
            if len(col) + len(cur) + len(w) + (1 if cur else 0) > WIDTH:
                flush()
            cur = f"{cur} {w}" if cur else w
    flush()
    return out


def gap_census(booked_log: Path, booked_art: Path) -> tuple[list[int], list[int], int, list[int]]:
    """Which kept walks needed the settled read, counted from their own transcripts.

    Every served walk prints `post-write reads that landed in a repaint gap: N`, and every run named here is a
    transcript the bundle carries, so the split is a census a reviewer can repeat rather than a recollection.
    The booked transcript is whichever served walk the row books (`rebook_facts.py` chooses it and prints it into
    `rebook_facts.json`), and it is counted apart from the earlier ones. A witness transcript from the Actions lane is
    counted apart too when it is not the booking: the header's sentence enumerates runs, and a workflow id is not a
    run number a reader can place in the sequence.
    """
    need, clean, booked, ci = [], [], None, []
    # a numbered run is the same generation as the booking when its artifact is byte-identical to the booked one,
    # which is what `final_pass.sh` leaves behind when it copies the artifact out of the walk's own directory;
    # counting that transcript in the census would credit the booked pass with being an earlier one
    fin = booked_art.read_bytes() if booked_art.exists() else None
    twin = next((int(re.search(r"\d+", p.name).group()) for p in sorted(SRC.glob("witness_run*.json"))
                 if fin and p.read_bytes() == fin), None)
    for path in SRC.glob("witness_*.log"):
        m = re.search(r"^post-write reads that landed in a repaint gap: (\d+)$",
                      path.read_text(encoding="utf-8", errors="replace"), re.M)
        if not m:
            continue
        n = int(m.group(1))
        if path.name == booked_log.name:
            booked = n
            continue
        if not re.fullmatch(r"witness_run\d+\.log", path.name):
            if path.name.startswith("witness_ci"):
                ci.append(n)
            continue
        num = int(re.search(r"run(\d+)$", path.stem).group(1))
        if num == twin:
            continue
        (need if n else clean).append(num)
    assert booked is not None, "the booked transcript prints no gap census"
    assert need and clean, (need, clean)
    return sorted(need), sorted(clean), booked, sorted(ci)


def join_nums(ns: list[int]) -> str:
    return ", ".join(str(n) for n in ns[:-1]) + (f" and {ns[-1]}" if len(ns) > 1 else str(ns[0]))


def span(lines: list[str], start_re: str, end_re: str, label: str) -> tuple[int, int]:
    """Half-open line range of one comment span, checked to be comment lines only."""
    start = next(i for i, l in enumerate(lines) if re.match(start_re, l))
    stop = next(i for i in range(start + 1, len(lines)) if re.match(end_re, lines[i]))
    bad = [l for l in lines[start:stop] if not (l.startswith(P) or l == " *")]
    assert not bad, f"{label}: the span holds non-comment lines: {bad[:2]}"
    return start, stop


def code_line(lines: list[str], needle: str, label: str) -> int:
    """The 1-based line number of the unique line carrying an assertion's own text."""
    hits = [i for i, l in enumerate(lines) if needle in l]
    assert len(hits) == 1, (label, needle, [h + 1 for h in hits][:3])
    return hits[0] + 1


SPANS = [
    ("run18", r"^ \*     mount spends `pendingAdminTab`", r"^ \*     `renderAppPreservingDrafts` asks"),
    ("run19", r"^ \*   - what the walk can see is the window node", r"^ \*   - run 25 reddened"),
    ("tail", r"^ \*     `paintGapReads` so the gap stays", r"^ \*   - "),
    ("bullet", r"^ \*   - (?:run 28, the booked|the booked green walk is)", r"^ \* *$"),
]


def render(base: list[str], delta: int, need: list[int], clean: list[int], ci: list[int]) -> list[list[str]]:
    """The four replacement spans, with every anchor computed from the file as it will read afterwards."""
    a = {k: code_line(base, v, k) + delta for k, v in BACKING.items()}

    run18 = wrap(
        "mount spends `pendingAdminTab` and clears it (:8268). Which tab a repaint carries is therefore a DOM fact "
        "with a DOM check, and scenario 02 asserts the whole observed sequence rather than only the end state: every "
        f"window the save mounted has to name the organization's tab (:{a['every-mount']}), and the tally of "
        f"tab-carrying nodes has to cover the marks that sequence collapses (:{a['tally-covers']}), because a "
        "final-state read cannot tell a repaint that dropped the tab from a rebuild that never carried it. The answer "
        "the tree carries is now one carrier:",
        [],
        lead=CONT,
    )
    run19 = wrap(
        "- what the walk can see is the window node's own `data-admin-tab` (workspace-administration.ts:7471), "
        "mirrored by `render()` before its loading branch. The body carries `data-admin-active-tab` only once "
        "administration has answered, and during the remount there is no `.cp-admin-body` in the document to read a "
        "tab off.",
        [
            "\n",
            "- the mark the observer files for a window node whose own `data-admin-tab` is unset is the literal "
            "`window-without-tab`, built in the same expression that prefixes the host marks - which is why the "
            "sample is taken off the node that exists in every state: module memory is not a DOM fact, and a "
            "witness cannot read it.",
        ],
    )
    ci_clause = ("the Actions lane's own witness of this harness printed its count beside them, and it is not the "
                 "booked one" if ci else "no CI witness transcript is carried beside them")
    tail = wrap(
        "`paintGapReads` so the gap stays a measurement rather than becoming something the instrument hides. Runs "
        f"{join_nums(need)} each needed the settled read once and runs {join_nums(clean)} not at all, and the booked "
        f"run's own count is the artifact's `paintGapReads` printed beside those transcripts - {ci_clause} - every "
        "one of them is in "
        "this unit's evidence bundle, so the census is repeatable - which is the shape of an intermittent repaint "
        "rather than a fixed sequence: the walk asserts the tab the product carries, not the timing of its reads.",
        [
            "The reruns made a second blindness visible in the marks themselves. They collapse consecutive identical "
            'values, which is right for "which tabs did the window hold, in order" and blind for "how many paints '
            'said so": a save that never remounted the window and one that remounted it twice and carried the tab '
            "both times print the same sequence. So the observer reports the tally of tab-carrying nodes it saw "
            f"added (`paintedPaints`, emitted as `paintsAfterSave` and asserted against the length of the sequence it "
            f"collapses at :{a['tally-covers']}) beside the sequence. Which pair a run recorded is left to the "
            "artifact, and `read_marks.py` in the evidence directory prints it out of there into "
            "`marks-census.log`: the tally is the measurement, the collapsed sequence is its shadow, and neither "
            "belongs in a comment that has to outlive the run which wrote it.",
        ],
        lead=CONT,
    )
    bullet = wrap(
        f"- the booked green walk is {BOOKED_WITNESS} in `{BUNDLE_DIR}`, beside its artifact "
        f"`{BOOKED_ART}` (the lane runs `npm run build` before the harness because `witness-boot.mjs` does not build, "
        "so the report's gitHead and testedCodeSha are the same commit). The served walk this unit found its three "
        "defects on ships beside it as `witness_final.log` with `witness_final.json`, counted among the earlier passes "
        "rather than as the booking. Neither the head sha nor the run's own tallies are copied into this comment: the "
        "sha is the first field of that artifact and the tallies are printed into it by the pass, so quoting either "
        "here would give a moving fact a second home that no gate keeps honest",
        [
            "\n",
            "- what the scenarios assert, and therefore what a rerun cannot move: the reserved route answers the "
            f"first read with no row (:{a['no-row']}), exactly one organization tab is offered (:{a['one-tab']}) and "
            f"it paints its own form and not the project's (:{a['own-form']}, :{a['not-project-form']}), the fiscal "
            f"month offers twelve options and the currency box takes three characters (:{a['twelve-months']}, "
            f":{a['three-chars']}), the organization's Save spends exactly one reserved PUT and never reaches the "
            f"project route (:{a['one-put']}, :{a['no-project-write']}), the project's Save spends its own single "
            f"write and leaves the organization's count where it was (:{a['project-write']}, :{a['app-count-held']}), "
            f"one stale Save reaches the wire as exactly one 409 and the conflict scenario spends three writes on the "
            f"reserved path (:{a['one-409']}, :{a['three-writes']}), a viewer sees neither the Administration trigger "
            f"nor the command and its write is refused with the row left where it was (:{a['no-menu']}, "
            f":{a['write-refused']}, :{a['row-unmoved']}), five PUTs cross the reserved path in all "
            f"(:{a['five-puts']}), and the run records no page exception and no console error (:{a['no-exceptions']}, "
            f":{a['no-console']}).",
            "\n",
            "- what a rerun is free to change stays in the artifact and is read back from it: the head sha, the tab "
            "and key counts of the first paint, `paintsAfterSave` and `bodiesAfterSave`, `paintGapReads`, the "
            "per-path wire census and `noiseAttribution` are all printed into `witness.json`, and `read_marks.py` "
            "beside it prints the pair the two repaint instruments were written to separate, into "
            "`marks-census.log`. This header once named two of those pairs; a later pass moved both on byte-identical "
            "product - the bundle carries a served-browser witness of this harness on one product recording one pair "
            "and another recording another, which is the defect this rule exists to close.",
        ],
    )
    return [run18, run19, tail, bullet]


def apply_spans(base: list[str], repls: list[list[str]]) -> list[str]:
    parts = sorted((span(base, s, e, n) for n, s, e in SPANS))
    out, pos = [], 0
    for (start, stop), repl in zip(parts, repls):
        out += base[pos:start] + repl
        pos = stop
    return out + base[pos:]


def comments(text: str) -> set[int]:
    return {i for i, l in enumerate(text.split("\n"), 1) if l.startswith(" *") or l.strip() in {"/*", "*/"} or re.match(r"^ */\*", l)}


def strip_comments(text: str) -> str:
    """The bytes the walk executed: every line of the file that is not part of a comment block."""
    drop = comments(text)
    return "\n".join(l for i, l in enumerate(text.split("\n"), 1) if i not in drop)


def booking() -> tuple[Path, Path, str]:
    """Which served walk the row books, taken from the instrument that chose it.

    `rebook_facts.py` selects the booking among every artifact in the scratch directory by the rule the row claims -
    nothing under `apps/web/` differing between the served head and HEAD but this harness's comment block - so the
    header must not pick its own favourite by filename or it would verify its sentences against a different walk than
    the one the register cites.
    """
    f = SRC / "rebook_facts.json"
    if f.is_file():
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("booked_artifact"):
            return SRC / d["booked_artifact"], SRC / d["booked_log"], d.get("booked_from", "")
    return SRC / "witness_final.json", SRC / "witness_final.log", "the local walk in the scratch directory"


BOOKED_ART_PATH, BOOKED_LOG_PATH, BOOKED_FROM = booking()
BOOKED_ART = BOOKED_ART_PATH.name
BOOKED_WITNESS = f"`{BOOKED_LOG_PATH.name}`"


def main() -> int:
    art = json.loads(BOOKED_ART_PATH.read_text(encoding="utf-8"))
    assert art["status"] == "passed" and art["failed"] == 0, art["status"]
    assert art["gitHead"] == art["testedCodeSha"], "the booked artifact was not rebuilt at the walked head"
    s = {x["id"]: x for x in art["scenarios"]}
    one, two, five, six = s["01"], s["02"], s["05"], s["06"]
    # the artifact proves the claims stay true without being quoted: an asserted figure equals the sample, and every
    # sampled figure named as deferred really exists in it
    assert one["readTier"] == "defaults" and one["readRevision"] == 0, one
    assert two["carriedTabAfterRebuild"] == "application-preferences", two
    assert two["paintsAfterSave"] >= len(two["bodiesAfterSave"]) >= 1, two
    assert all(e.split(":")[1] == "application-preferences" for e in two["bodiesAfterSave"]), two["bodiesAfterSave"]
    assert five["conflictsOnTheWire"] == 1 and len(art["appWrites"]) == 5, (five["conflictsOnTheWire"], len(art["appWrites"]))
    assert six["menuForViewer"] == {"trigger": False, "command": False}, six["menuForViewer"]
    assert len(art["exceptions"]) == 0 and len(art["consoleErrors"]) == 0, art["exceptions"]
    for key in ("tabCount", "readKeys", "paintsAfterSave", "bodiesAfterSave"):
        assert key in json.dumps(art), key
    assert "paintGapReads" in art and "noiseAttribution" in art
    need, clean, booked_gap, ci_gaps = gap_census(BOOKED_LOG_PATH, BOOKED_ART_PATH)
    assert booked_gap == art["paintGapReads"], (booked_gap, art["paintGapReads"])

    raw = HARNESS.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    base = raw.split("\n")
    before = strip_comments(raw)

    delta = 0
    for _ in range(8):
        new = apply_spans(base, render(base, delta, need, clean, ci_gaps))
        grown = len(new) - len(base)
        if grown == delta:
            break
        delta = grown
    changed = new != base
    if changed:
        HARNESS.write_bytes("\n".join(new).replace("\n", "\r\n").encode("utf-8"))
    text = HARNESS.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    body = text.split("\n")

    assert strip_comments("\n".join(body)) == before, "the header edit moved executable bytes, not just comments"
    a = {k: code_line(body, v, k) for k, v in BACKING.items()}
    header = "\n".join(body[: body.index(" */")])
    # every figure the header states is backed by an assertion in this file, and every such anchor it prints is the
    # line that assertion now sits on - a drift of one line fails here rather than in a reviewer's editor
    for k, n in a.items():
        assert f":{n}" in header, (k, n, BACKING[k])
    shown = sorted({int(x) for x in re.findall(r"\:(\d{2,4})[,)]", header)})
    print(f"anchors re-read after the write: {len(a)} assertions found in the source, header cites {shown}")
    assert set(a.values()) <= set(shown), sorted(set(a.values()) - set(shown))
    for stale in ("run 28", "run 26 recorded", "run 19 measured", "Measured on run 18", "9fd11a16c", "d7a3ea9da",
                  "seventy-seven", "sixteen reserved", "19 tabs painted", "reply of 32 keys", "6 tab-carrying",
                  "collapsed them into", "recovering to revision 3", "admin-decimals=1", "host:application-preferences"):
        assert stale not in text, stale
    assert text.count(" *   - ") >= 6, "the header's bullet structure moved"
    norm = " ".join(re.sub(r"^ \*+", " ", line).strip() for line in body[: body.index(" */")]).split()
    norm = " ".join(norm)
    for token in (f"the booked green walk is {BOOKED_WITNESS}", f"`{BUNDLE_DIR}`",
                  "Neither the head sha nor the run's own tallies", "what the scenarios assert, and therefore what a",
                  "and the conflict scenario spends three writes on the", f"Runs {join_nums(need)} each needed the settled read once",
                  f"runs {join_nums(clean)} not at all", "the tally is the", "measurement"):
        assert " ".join(token.split()) in norm, token
    non_comment = [l for l in subprocess.run(["git", "diff", "-U0", "--", REL], cwd=REPO, capture_output=True,
                                             encoding="utf-8", errors="replace").stdout.splitlines()
                   if l[:1] in "+-" and not l[1:].startswith(" *") and not l.startswith(("+++", "---"))]
    print(f"diff lines that are not comment lines: {non_comment or 'none'}")
    assert not non_comment, non_comment[:4]
    print(f"header {'rewritten' if changed else 'ALREADY-TRUE against the booked artifact'}: spans "
          f"{'+'.join(str(len(r)) for r in render(body, 0, need, clean, ci_gaps))} lines, growth {delta}")
    head_now = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True,
                              text=True).stdout.strip()[:9]
    print(f"booked walk: {BOOKED_LOG_PATH.name} ({BOOKED_FROM}), artifact {BOOKED_ART} head "
          f"{art['gitHead'][:9]} == testedCodeSha; HEAD is {head_now}, and the two trees agree under apps/web/ "
          f"except: {subprocess.run(['git', 'diff', '--name-only', art['gitHead'], 'HEAD', '--', 'apps/web/'], cwd=REPO, capture_output=True, text=True).stdout.split() or 'nothing'}")
    print(f"gap census from the kept transcripts: needed {need}, clean {clean}, booked {booked_gap}")
    print(f"sampled and deliberately not quoted: tabs {one['tabCount']}, keys {one['readKeys']}, "
          f"paints {two['paintsAfterSave']}, marks {len(two['bodiesAfterSave'])}")
    print("HEADER-BOOK ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
