"""SC-28: adjudicate the one plural cite that does not belong to the Engineering sheet.

`tests/e2e_baseline_inactivation_witness.py:11` cites `G57530-01 §5 pp.43-51` and asserts three things about a
*different* document: that the baseline-type section lists Create, Edit and Delete commands, that no Inactivate
button is named, and that §8 p.61 carries the write privilege. The committed judge only ever loads
engineering-v26, so the Engineering sheet cannot answer any of that — which is why the row reads NOT-IN-CORPUS
forever. This script answers the claim from the administration corpus with the same `Corpus` class, so the
disposition SC-28 records is measured rather than assumed.

Usage: py -3 check-admin-cite.py <checkout> <out.txt>
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = sys.argv[1]
OUT = sys.argv[2]
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "administration-v26", "pages.txt")
if not os.path.isfile(CORPUS):
    raise SystemExit("ABORT no administration corpus at %s" % CORPUS)
spec = importlib.util.spec_from_file_location("ck", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
c = ck.Corpus(CORPUS)

o = []
w = o.append
w("administration corpus lines: %d | booklet sizes in footers: %s" % (len(c.lines), sorted(c.sizes)))
foot = [(i + 1, m.group(1), m.group(2)) for i, l in enumerate(c.lines) for m in [ck.FOOT.search(l)] if m]
w("footer lines: %d" % len(foot))

# which booklet holds the cited pages? the witness line names §5 and §8 p.61, so list every booklet that reaches 51
sizes = {}
for ln, pg, sz in foot:
    sizes.setdefault(int(sz), set()).add(int(pg))
for sz in sorted(sizes):
    if max(sizes[sz]) >= 61:
        w("  booklet of %s pages: printed pages %d..%d (%d footers)" % (sz, min(sizes[sz]), max(sizes[sz]), len(sizes[sz])))
w("")

# the 93-page booklet is the guide; index the cited range by printed page
TARGET = 93
pages = {}
for i, line in enumerate(c.lines):
    got = c.page_of_line(i + 1)
    if got and got[1] == TARGET:
        pages.setdefault(got[0], []).append((i + 1, line))
w("pages present in the %d-page booklet: %s" % (TARGET, sorted(pages)[:8] + ["..."] + sorted(pages)[-4:] if pages else "NONE"))
w("")

CLAIM = re.compile(r"baseline.?type|create a baseline type|edit a baseline type|delete a baseline type|"
                   r"inactivat|activat|dictionary|global.add_edit_delete_categories|privileg", re.I)
for pg in range(43, 52):
    rows = pages.get(pg, [])
    hits = [(ln, t) for ln, t in rows if CLAIM.search(t)]
    w("=== printed page %d of %d: %d lines (%s..%s) | %d claim lines"
      % (pg, TARGET, len(rows), rows[0][0] if rows else "-", rows[-1][0] if rows else "-", len(hits)))
    for ln, t in hits[:12]:
        w("   %-6d %s" % (ln, t.strip()[:165]))
    w("")

# "never names an Inactivate button" is a negative claim: it needs a whole-corpus search, not a page glance
inact = [(i + 1, l.strip()) for i, l in enumerate(c.lines) if re.search(r"inactivat", l, re.I)]
w("corpus lines mentioning inactivate/activation: %d" % len(inact))
for ln, t in inact[:25]:
    got = c.page_of_line(ln)
    w("   %-6d %s | %s" % (ln, (t[:120]), got))
w("")
p61 = pages.get(61, [])
w("=== printed page 61 of %d: %d lines (%s..%s)"
  % (TARGET, len(p61), p61[0][0] if p61 else "-", p61[-1][0] if p61 else "-"))
for ln, t in p61:
    if re.search(r"privileg|categor|write|add_edit_delete", t, re.I):
        w("   %-6d %s" % (ln, t.strip()[:165]))

# --- the whole-corpus keyword map, which is where the witness's substance actually lives ---
#
# The page-range search above can only answer for pages the extraction prints. The claim itself is about commands,
# so the same lines are located by text and their real (page, size) pair is reported beside them: that is what makes
# "the substance is there, the numbering is not" a measured statement rather than an impression.
KEYMAP = [
    ("baseline types heading", r"^\s*Baseline Types"),
    ("create a baseline type", r"create a baseline type"),
    ("edit a baseline type", r"edit a baseline type"),
    ("delete a baseline type", r"delete a baseline type"),
    ("admin categories step", r"choose admin,? admin categories"),
    ("contents entry with a page", r"^\s*(Baseline Types|(Create|Edit|Delete) a baseline type)\b.*\d\s*$"),
    ("write privilege wording", r"add_edit_delete_categories|privileg"),
]
w("=== whole-corpus keyword map (administration extraction)")
for label, rx in KEYMAP:
    pat = re.compile(rx, re.I)
    hits = [(i + 1, l.strip()) for i, l in enumerate(c.lines) if pat.search(l)]
    w("  %-26s %3d lines: %s" % (label, len(hits), [h[0] for h in hits][:14]))
    for ln, t in hits[:8]:
        w("      %-6d %-20s %s" % (ln, c.page_of_line(ln), t[:118]))
nine = [(i + 1, l.strip()) for i, l in enumerate(c.lines)
        if (c.page_of_line(i + 1) or (0, 0))[1] == 9 and re.search(r"baseline", l, re.I)]
w("lines about baselines inside the 9-page booklet: %d, on printed pages %s"
  % (len(nine), sorted({c.page_of_line(ln)[0] for ln, _ in nine})))
w("")

txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
print("wrote %s" % OUT)
