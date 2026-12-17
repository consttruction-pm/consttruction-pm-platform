# Version 26 reference set (durable copies)

These are the authoritative documents for the CUBI v26 parity audit. Each one is
committed with a text layer and its bookmark tree so that a citation like
"Reporting Guide p.24" resolves to the same page in every session, on every
machine, without re-uploading a PDF.

`docs/workspace/reference/v26-source-register.md` records which document governs
which product area and the precedence rules. This file only covers how to read
the copies.

| Slug | Document | PDF pages | Bookmarks | Governed area |
|---|---|---:|---:|---|
| `engineering-v26` | P6 Professional Help (G57535-02) | 815 | 988 | Primary inventory: windows, menus, toolbars, dialogs, command enablement, layouts, shortcut menus |
| `user-guide-v26` | P6 Professional User Guide (G57529-01) | 266 | 558 | End-to-end workflows and examples behind a command |
| `administration-v26` | P6 Professional Administration Guide (G57530-01) | 84 | 132 | Administrative preferences, categories, currencies, financial periods, users, security and resource security |
| `reporting-guide-v26` | P6 Professional Reporting Guide (G57532-01) | 47 | 99 | Report authoring, data selection, layout, running, distribution |
| `visualizer-help-v26` | P6 Visualizer Help (G57536-01) | 77 | 49 | Advanced Gantt, time-scaled logic diagrams (TSLD), schedule comparison |
| `licensing-v26` | P6 Licensing Information User Manual | 16 | 15 | Entitlement identity only — never behavioral parity |

The set is complete for the Version 26 parity audit: six documents, 1,305 PDF
pages. The Administration Guide was added on 2026-12-04 from the official Oracle
PDF (`SHA-256 2d89d2f7…5465bac26`, 84 pages, 132 bookmarks); its closure record is
`docs/qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md`.

## Reading it

```bash
python tools/help_pdf_lookup.py docs
python tools/help_pdf_lookup.py page 271                  # defaults to the Help
python tools/help_pdf_lookup.py search "data date" --limit 5
python tools/help_pdf_lookup.py topic "Leveling Resources"
python tools/help_pdf_lookup.py chapters --doc reporting-guide-v26
python tools/help_pdf_lookup.py search "financial period" --all
```

`--doc` takes any slug above. `search --all` spans the whole set, which is how a
requirement living in a companion guide instead of the Help gets found rather than
assumed absent.

## Rebuilding after a PDF changes

```bash
python tools/index_v26_references.py --source "D:/کنترل پروژه"
```

The tool copies the PDF verbatim, runs `pdftotext -layout` into `pages.txt`, and
writes `outline.json` from the PDF's own bookmark tree. It never invents a title
or a page: an entry that cannot be resolved is recorded without a `page` key. The
parser was checked by reproducing the already-committed Help outline exactly
(988/988 titles, depths and pages) before any other document was indexed.

### Toolchain of these copies

These exact flags produced the committed files; changing them changes the bytes:

- **Extractor:** `pdftotext` from **xpdf 4.06** (the poppler build is not
  byte-identical — see below), run with `-layout`.
- **Encoding:** `-enc Latin1` for the five companion guides, `-enc UTF-8` for the
  Help (recorded per document in `DOCUMENTS`).
- **Line endings:** CRLF folded to LF. Extraction defaults to `--line-endings lf`
  and `-layout`; `--no-layout` and `--line-endings native` exist only for
  inspection.
- **Page/bookmark counts:** `pdfinfo` is not installed on the reference machine,
  so the page count is the form-feed count of `pages.txt` and bookmark counts come
  from the PDF's own outline tree (`outline.json`); `qpdf` was used to inspect the
  page tree where a count needed checking.

`python3 tests/test_v26_reference_reproduction.py` re-extracts all six documents
from the committed PDFs and compares their SHA-256 with the recorded values. A
mismatch under poppler is reported as an environment limitation; a mismatch under
xpdf 4.06 is a failure.

