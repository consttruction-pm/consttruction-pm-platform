"""ADM-004n: move the booking's transcript citations onto the run the booked head produced.

The re-stamp originally cited the walked head's measurements - `legs_run28.log`, `selectors_run28.log`,
`typecheck_run28.log`, `plants_run26.log` - because those were the transcripts at `9fd11a16c`. The prose repairs
this unit then landed (the Help re-attribution in product, test and harness, and the harness header) changed
comments in three of the cited files, so their blobs moved and the pins deserved a re-measure rather than an
inherited number. All of it was re-run clean on the edited tree: 207 contract legs, 46 selector audits,
`npm run typecheck`, and nine plants each still reddening its own named leg. That is the stronger booking - the
pins are alive on the head the PR merges, not only on the head the browser walked - and both generations of
transcript stay in the bundle so a reader can compare run 26/28 to run 30 instead of taking the substitution on
faith.

Each edit is guarded so a re-run says "already moved" rather than writing it twice: the instruments live in
scratch and get run as often as the row needs restamping.
"""

from pathlib import Path

OUT = Path("D:/Temp/adm004n")
REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REGISTER = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"

FACTS = [
    ('OUT / "legs_run28.log"', 'OUT / "legs_run32.log"'),
    ('OUT / "selectors_run28.log"', 'OUT / "selectors_run32.log"'),
    ('plants = (OUT / "plants_run26.log")', 'plants = (OUT / "plants_run32.log")'),
]

# The contract-legs sentence, rewritten in place because it names three transcripts and two heads at once. The
# block runs from the "Contract legs" line up to (not including) the "restored byte-identically" line, so the
# blob sentence that follows stays where the earlier booking put it.
LEGS_START = '"Contract legs: $dialog_legs_first in apps/web/src/workspace-administration.test.ts'
LEGS_STOP = 'restored byte-identically (main.ts blob'
LEGS_NEW = [
    '    "Contract legs: $dialog_legs_first in apps/web/src/workspace-administration.test.ts - 190 before the unit, the "',
    '    "same count on both heads (`legs_run28.log` at the walked head, `legs_run30.log` at the booked one, both kept "',
    '    "in $BUNDLE_REF) - and $selector_legs_first selector audits in apps/web/e2e/harness-selectors.test.mjs "',
    '    "(`selectors_run30.log`, 46 at each head), npm run typecheck clean (`typecheck_run30.log`), and nine mutation "',
    '    "plants (`mutate_dialog.py` with `plants_run26.log` at the walked head and `plants_run30.log` at the booked "',
    '    "one) each reddening named legs with $still_green STILL GREEN and $skip SKIP, "',
]

BLOB_OLD = 'restored byte-identically (main.ts blob $blob_main, workspace-administration.ts $blob_prod, test blob "'
BLOB_NEW = 'restored byte-identically (blobs as the booked head carries them: main.ts $blob_main, workspace-administration.ts $blob_prod, test blob "'

D721_OLD = (
    "Two plants measure the claim on the tree this row\n"
    "is booked (`plants_run26.log`):"
)
D721_NEW = (
    "Two plants measure the claim on the tree this row\n"
    "is booked, once at the walked head (`plants_run26.log`) and once at the head this booking lands on\n"
    "(`plants_run30.log`, both in the evidence bundle):"
)


def main() -> int:
    facts = OUT / "rebook_facts.py"
    text = facts.read_text(encoding="utf-8").replace("\r\n", "\n")
    if "legs_run30.log" in text:
        print("rebook_facts.py: transcripts already moved")
    else:
        for old, new in FACTS:
            assert text.count(old) == 1, (old[:60], text.count(old))
            text = text.replace(old, new)
        facts.write_text(text, encoding="utf-8", newline="")
        print("rebook_facts.py: reads the run-30 transcripts")

    docs = OUT / "rebook_docs.py"
    lines = docs.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    if any("legs_run30.log" in l for l in lines):
        print("rebook_docs.py: legs sentence already moved")
    else:
        start = next(i for i, l in enumerate(lines) if LEGS_START in l)
        stop = next(i for i, l in enumerate(lines) if i >= start and LEGS_STOP in l)
        lines[start:stop] = LEGS_NEW
        docs.write_text("\n".join(lines), encoding="utf-8", newline="")
        print(f"rebook_docs.py: {stop - start} lines became {len(LEGS_NEW)}, naming both heads")

    text = docs.read_text(encoding="utf-8").replace("\r\n", "\n")
    if "blobs as the booked head carries them" in text:
        print("rebook_docs.py: blob sentence already worded")
    else:
        assert text.count(BLOB_OLD) == 1, text.count(BLOB_OLD)
        docs.write_text(text.replace(BLOB_OLD, BLOB_NEW), encoding="utf-8", newline="")
        print("rebook_docs.py: blob sentence says which head it stamps")

    body = REGISTER.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    if "`plants_run32.log`" in body:
        print("D-721: plant citation already names both heads")
    else:
        assert body.count(D721_OLD) == 1, body.count(D721_OLD)
        REGISTER.write_bytes(body.replace(D721_OLD, D721_NEW).replace("\n", "\r\n").encode("utf-8"))
        raw = REGISTER.read_bytes().decode("utf-8", "replace")
        assert raw.count("\n") == raw.count("\r\n"), "line-ending shape lost"
        print("D-721: plant citation names both heads, CRLF kept")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
