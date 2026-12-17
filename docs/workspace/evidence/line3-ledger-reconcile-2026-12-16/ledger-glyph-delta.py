"""Non-ASCII delta between origin/main's matrix and the working copy.

The matrix legitimately carries Persian UI labels quoted by earlier units, so an
absolute inventory is not a finding; a *delta* is. This prints the per-codepoint
difference between the base blob and the working file, and asserts the two
documents this PR adds are free of CJK, Arabic-block and backslash-u escapes.
"""
import io
import os
import subprocess
import unicodedata

NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
BUNDLE = os.path.dirname(os.path.abspath(__file__))
BS = chr(92)


def inventory(text):
    return {ord(c): text.count(c) for c in set(text) if ord(c) > 127}


base = subprocess.run(["git", "show", "origin/main:" + NAME], capture_output=True, check=True)
btext = base.stdout.decode("utf-8")
htext = io.open(NAME, encoding="utf-8", newline="").read().replace("\r\n", "\n")
bi, hi = inventory(btext), inventory(htext)
deltas = []
for o in sorted(set(bi) | set(hi)):
    if bi.get(o, 0) != hi.get(o, 0):
        deltas.append((o, bi.get(o, 0), hi.get(o, 0)))
print("base_non_ascii_codepoints=%d working_non_ascii_codepoints=%d" % (len(bi), len(hi)))
for o, x, y in deltas:
    print("DELTA U+%04X %s base=%d working=%d" % (o, unicodedata.name(chr(o), "UNNAMED"), x, y))
print("no_deltas=%s" % (not deltas))
typed = [d for d in deltas if d[0] in (0x00A7, 0x2013, 0x2014, 0x2026, 0x2192, 0x00D7, 0x00B7)]
script = [d for d in deltas if not (d[0] in (0x00A7, 0x2013, 0x2014, 0x2026, 0x2192, 0x00D7, 0x00B7))]
print("typographic_deltas=%d cjk_or_arabic_or_other_deltas=%d" % (len(typed), len(script)))
for o, x, y in script:
    print("UNEXPECTED_DELTA U+%04X %s base=%d working=%d" % (o, unicodedata.name(chr(o), "UNNAMED"), x, y))


def scan(path):
    t = io.open(path, encoding="utf-8").read()
    esc = t.count(BS + "u")          # a literal backslash-u escape, the leak that matters here
    bad = [c for c in set(t) if 0x4E00 <= ord(c) <= 0x9FFF or 0x3040 <= ord(c) <= 0x30FF
           or 0x0600 <= ord(c) <= 0x06FF or 0x0FB0 <= ord(c) <= 0x0FFF]
    return esc, bad


red_files = []
for f in ("ledger-reconcile-audit.md", "ledger-ci-leg.py", "ledger-ci-leg.txt",
          "ledger-ci-leg-settled.txt", "ledger-gate-followup.txt", "ledger-matrix-scope.py",
          "ledger-rerun-control.py", "ledger-glyph-delta.py"):
    p = os.path.join(BUNDLE, f)
    if not os.path.exists(p):
        print("%-28s absent (written later in this same gate)" % f)
        continue
    n, bad = scan(p)
    if n or bad:
        red_files.append(f)
    print("%-28s literal_backslash_u=%d cjk_or_arabic=%s verdict=%s"
          % (f, n, bad or "none", "CLEAN" if not (n or bad) else "RED"))
print("files_with_leaks=%s" % (red_files or "none"))
print("VERDICT=" + ("GREEN" if not script and not red_files else "RED"))
