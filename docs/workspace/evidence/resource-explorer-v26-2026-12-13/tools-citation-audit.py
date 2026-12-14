# TRK-003 Help-citation pass (2026-12-13). Every clause quoted in the four
# help-topic-verdicts.tsv rows and in summary.md is searched in the committed
# corpus (docs/reference/help/engineering-v26/pages.txt) with whitespace and line
# breaks normalised, and each hit is attributed to the printed page whose footer
# line closes it. Expectation: 23 needles, 0 missing, 0 wrong-page, CITATION-AUDIT-OK.
# Run: py -3 tools-citation-audit.py  (from this folder the corpus path is absolute in REPO)
import io, re, os

REPO = r"C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
PAGES = os.path.join(REPO, "docs", "reference", "help", "engineering-v26", "pages.txt")
lines = io.open(PAGES, encoding="utf-8", errors="replace").read().split("\n")

# Build one normalized string (newlines and runs of whitespace -> single space) plus an
# offset -> source-line map, so a needle that wraps across printed lines still matches.
parts, offsets = [], []
cursor = 0
for n, line in enumerate(lines, 1):
    chunk = re.sub(r"\s+", " ", line).strip()
    if not chunk:
        continue
    if parts:
        cursor += 1  # the joining space
    offsets.append((cursor, n))
    parts.append(chunk)
    cursor += len(chunk)
flat = " ".join(parts)
flat_low = flat.lower()


def line_at(pos):
    lo, hi = 0, len(offsets) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if offsets[mid][0] <= pos:
            lo = mid
        else:
            hi = mid - 1
    return offsets[lo][1] if offsets else 1


def pages_of(lineno):  # fast: bisect over footer lines instead of scanning them
    return page_of(lineno)


bounds = [(i, re.search(r"Page ([0-9]+) of 31", l).group(1))
          for i, l in enumerate(lines) if re.search(r"Page [0-9]+ of 31", l)]


def page_of(lineno):
    for i, label in bounds:
        if i >= lineno - 1:
            return label
    return "?"


# Footers of the chapter-8 pages around this unit (the corpus is a bound print of several
# manuals, so "Page N of 31" only means anything inside chapter 8's footer run).
NEEDLES = [
    ("a", "left pane of the Tracking Bottom Layout window when a Resource Analysis layout is open"),
    ("a", "arrange the resource information in this window according to resource or role"),
    ("a", "To change the display options in the Resource Explorer window, click the Display Options bar."),
    ("a", "to display data in the current layout for a resource element, click the element"),
    ("a", "The All Resources and All Active Resources options display all (active) resources"),
    ("a", "select another project, its current project resources are added to the resource list"),
    ("a", "list gets cleared only when you exit P6 Professional"),
    ("b", "Open a Resource Analysis layout."),
    ("b", "Click the Display Options bar in the Resource Explorer window, then choose Select View"),
    ("b", "By Resource: Displays resources by resource ID."),
    ("b", "By Role: Displays all resources by role."),
    ("c", "choose Group and Sort By and choose Default to show resources by level"),
    ("c", "List to show resources in a flat list"),
    ("c", "Primary Role to show resources grouped by their primary role"),
    ("c", "Customize to specify more detailed group and sort options"),
    ("c", "When you group resources by resource code or primary role, the resource profile displays a total"),
    ("d", "choose Filter By and one of the options listed below"),
    ("d", "All Active Resources: Displays all resources assigned in the enterprise"),
    ("d", "All Resources: Displays all resources defined for the enterprise"),
    ("d", "Current Project's Resources: Displays resources assigned to the project currently selected"),
    ("d", "Customize: Enables you to specify how you want to filter resources"),
    ("d", "All Roles: Displays all roles defined for the enterprise"),
    ("d", "Customize: Enables you to specify how you want to filter roles"),
]

EXPECT = {"a": {"12", "13"}, "b": {"13"}, "c": {"16", "17"}, "d": {"17"}}

print("needle -> (source line, footer that closes that page), occurrences")
miss = wrong_page = 0
for row, needle in NEEDLES:
    hits = []
    start = 0
    while True:
        pos = flat_low.find(needle.lower(), start)
        if pos < 0:
            break
        ln = line_at(pos)
        hits.append((ln, page_of(ln)))
        start = pos + 1
    in_ch8 = [h for h in hits if 20890 <= h[0] <= 21200]
    pages = {p for _, p in in_ch8}
    if not in_ch8:
        miss += 1
        print(f"MISSING {row} | {needle[:66]}")
        continue
    if not pages <= EXPECT[row]:
        wrong_page += 1
        print(f"WRONG-PAGE {row} | pages {sorted(pages)} != {sorted(EXPECT[row])} | {needle[:56]}")
        continue
    print(f"ok {row} | {in_ch8[:3]} | {needle[:58]}")

print()
print("range pages (footer that closes the page each boundary line sits on):")
for label, (s, e) in [("window", (20896, 20924)), ("listed", (20927, 20931)),
                     ("group/sort", (21124, 21145)), ("filter", (21150, 21165))]:
    print(f"  {label}: {s} -> p.{page_of(s)} | {e} -> p.{page_of(e)}")
print()
print(f"needles {len(NEEDLES)}, missing {miss}, wrong-page {wrong_page}")
print("CITATION-AUDIT-" + ("OK" if miss == 0 and wrong_page == 0 else "FAILED"))
