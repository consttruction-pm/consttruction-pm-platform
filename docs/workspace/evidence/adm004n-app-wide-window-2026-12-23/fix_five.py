"""ADM-004n: the harness doc block counted its own list wrong.

`fix_cites.py` re-attributed the Help claim — printed p. 5 of 49 names three of the dialog's eight General
settings, not all eight — and in the harness's `GENERAL_CONTROLS` block it wrote that "the four above it are
settings the dialog carried before this tab existed". Counted against the list the block sits above, that is five:
currency, unit, date-display, decimals and fiscal-month stand above code-separator and week-start, and the
duration is the eighth the block already compares apart. The product comment and D-721 both say five, so this is
the block disagreeing with its own file, and a reader of the instrument would take the wrong number from it.

Prose only: one exact string, counted once, restored to the file's CRLF.
"""

from pathlib import Path

HARNESS = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001/apps/web/e2e/adm004n-application-wide-prefs-v26.mjs")

OLD = (" * and the four above it are settings the dialog carried before this tab existed.\n")
NEW = (" * and the five above them in this list are settings the dialog carried before this tab existed.\n")


def main() -> int:
    text = HARNESS.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    hits = text.count(OLD)
    assert hits == 1, hits
    text = text.replace(OLD, NEW)
    assert "four above it" not in text
    HARNESS.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    raw = HARNESS.read_bytes().decode("utf-8", "replace")
    assert raw.count("\n") == raw.count("\r\n"), "line-ending shape lost"
    list_block = raw.replace("\r\n", "\n").split("const GENERAL_CONTROLS = [")[1].split("];")[0]
    rows = [l for l in list_block.split("\n") if l.strip().startswith('["')]
    print(f"GENERAL_CONTROLS pairs: {len(rows)}; named by p. 5: 2; carried before this tab: {len(rows) - 2}")
    print("harness doc block counts its own list")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
