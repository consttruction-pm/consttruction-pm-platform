"""ADM-004n: move the booking's generation references onto the head this pass measured.

Three things go stale when a pass is re-run rather than re-used, and each is a citation the row makes:

- the carrier commit's short hash. `4c7481937` was the fourth rebase's hash for *one carrier answers which
  Administration tab is open*; after the rebase onto `073fad7ce` that commit is `fb264fcfc`, so the hash in D-722
  names an object the branch no longer has. It is a real hash pointing at nothing rather than a wrong number,
  which is the worse failure, because it looks verified.
- the transcript generation. Every figure now comes from the run-32 gate pass and the run-30 walk at `463e93c5f`,
  the head whose source the walk served; the run-26 plants stay cited beside them as the first head's measurement.
- the numbers the walk itself produced. Run 30 tallied two tab-carrying paints and collapsed them to one mark
  where run 28 tallied six into three, and it needed the settled post-repaint read once where run 28 needed it not
  at all, so the lesson's sentence has to describe the run this row books rather than the previous one.

The table is applied to `rebook_docs.py` and `move_cites.py` as well as to the two documents, on purpose: those
instruments carry the same sentences as templates, and a landing that only fixes the documents would be undone by
the next re-run. Line folds are part of the match, which is why the pairs read like the file.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004n")
REGISTER = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MATRIX = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
FILES = [REGISTER, MATRIX, OUT / "rebook_docs.py", OUT / "move_cites.py"]

PAIRS = [
    ("(`4c7481937`)", "(`fb264fcfc`)"),
    ("`plants_run26.log` measures that on", "`plants_run32.log` measures that on"),
    ("the rebased tree: P1 deletes the key", "the head this booking books: P1 deletes the key"),
    (
        "is booked, once at the walked head (`plants_run26.log`) and once at the head this booking lands on\n"
        "(`plants_run30.log`, both in the evidence bundle):",
        "is booked, once at the head the first walk served (`plants_run26.log`) and once at the head this\n"
        "booking books (`plants_run32.log`, both in the evidence bundle):",
    ),
    (
        "so run 26 recorded one body mark where run 28\nrecorded three, and a save",
        "so run 26 recorded one body mark where run 28\nrecorded three and the booked run 30 records one again, and a save",
    ),
    (
        "The tally `paintedPaints` is what separates them — run 28 saw six tab-carrying nodes\nand recorded three marks —",
        "The tally `paintedPaints` is what separates them — the booked run 30 tallied two tab-carrying\npaints and collapsed them into one mark, where run 28 tallied six into three —",
    ),
    (
        "runs 26 and 27 each needed it once, the booked run 28 not at all.",
        "runs 26 and 27 each needed it once and the booked run 30 needed it once too.",
    ),
    ("(`9fd11a16c`, 6/6 scenarios", "(`463e93c5f`, 6/6 scenarios"),
]
# move_cites.py rewired the instruments from run 28 to run 30; the same rewiring now runs to run 32, and these
# strings appear as ordinary citations in rebook_docs.py, so they move in that one file only.
ONE_FILE = {
    OUT / "move_cites.py": [
        ('OUT / "legs_run30.log"', 'OUT / "legs_run32.log"'),
        ('OUT / "selectors_run30.log"', 'OUT / "selectors_run32.log"'),
        ('plants = (OUT / "plants_run30.log")', 'plants = (OUT / "plants_run32.log")'),
        ('if "`plants_run30.log`" in body:', 'if "`plants_run32.log`" in body:'),
    ]
}

# what must not survive the move anywhere in this unit's own text
GONE = ["4c7481937", "plants_run30.log", "`legs_run30.log` at the booked", "the booked run 28 not at all",
        "run 28 saw six tab-carrying nodes", "9fd11a16c`, 6/6"]


def main() -> int:
    for path in FILES:
        text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
        done = []
        for old, new in PAIRS + ONE_FILE.get(path, []):
            if old in text:
                text = text.replace(old, new)
                done.append(old[:34].replace("\n", "\\n"))
        path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        raw = path.read_bytes().decode("utf-8", "replace")
        assert raw.count("\n") == raw.count("\r\n"), path.name
        print(f"{path.name}: {len(done)} moved" + (f" — {'; '.join(done)}" if done else ""))

    reg = REGISTER.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    start = next(n for n, l in enumerate(reg.split("\n")) if l.startswith("### D-721"))
    body = "\n".join(reg.split("\n")[start:])
    for stale in GONE:
        assert stale not in body, stale
    print(f"D-721/D-722 carry none of the {len(GONE)} superseded references")
    for line in body.split("\n"):
        if "run 2" in line or "run 3" in line:
            print("  kept:", line.strip()[:96])
    print("SYNC-DONE ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
