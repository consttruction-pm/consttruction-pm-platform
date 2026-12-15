# -*- coding: utf-8 -*-
"""Locate the Help statement that WS-009 cites, with its corpus page index and printed footer.

The engineering v26 corpus separates pages with a form feed. For each hit this prints the 1-based
page index (the `index` the register keys on), the printed footer "p.N of M" on that page, and the
surrounding lines, so the citation in the matrix row is a grep result rather than a recollection.
"""
import io, re, sys

PATH = r"C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/reference/help/engineering-v26/pages.txt"
raw = io.open(PATH, encoding="utf-8", errors="replace", newline="").read()
pages = raw.split("\f")
print("corpus pages:", len(pages))

NEEDLE = sys.argv[1] if len(sys.argv) > 1 else "Select the language in which to display"
for i, page in enumerate(pages, 1):
    if NEEDLE.lower() in page.lower():
        footer = re.findall(r"p\.\s*(\d+)\s*of\s*(\d+)", page)
        lines = [l.strip() for l in page.splitlines() if l.strip()]
        hits = [n for n, l in enumerate(lines) if NEEDLE.lower() in l.lower()]
        print("\n== corpus page index %d | printed footer %s ==" % (i, footer))
        for h in hits:
            for l in lines[max(0, h - 6):h + 8]:
                print("   |", l[:150])
        print("   head:", lines[0][:110] if lines else "", "| tail:", lines[-1][:110] if lines else "")
