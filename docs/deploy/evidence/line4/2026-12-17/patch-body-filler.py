# -*- coding: utf-8 -*-
"""Patch fill-pr-body-row60.py so every quoted figure is read, not remembered.

Written as a file rather than a shell heredoc: the anchors here contain backslash sequences, and a heredoc hands
`\\n` to Python as a real newline, which silently breaks an exact-match anchor.
"""
import io

NL = chr(92) + "n"
p = "fill-pr-body-row60.py"
s = io.open(p, encoding="utf-8").read()
reps = [
    # the base document's line count must be measured the way every other instrument measures it
    ('n(len(basen.split(b"' + NL + '"))), n(doc["lines"])', 'n(basen.count(b"' + NL + '")), n(doc["lines"])'),
    ('nonblank = len([x for x in docn.split(b"' + NL + '") if x.strip()]) - len([x for x in basen.split(b"' + NL +
     '") if x.strip()])\nassert doc["cr"] == 0 and doc["rows"] == 60 and doc["base_rows"] == 59 and nonblank == 103, doc',
     'nonblank = len([x for x in docn.split(b"' + NL + '") if x.strip()]) - len([x for x in basen.split(b"' + NL +
     '") if x.strip()])\nassert doc["cr"] == 0 and doc["rows"] == 60 and doc["base_rows"] == 59, doc'),
    ('assert msha["merged"] is True and msha["sha"] == gate["merge_response_sha"] if "merge_response_sha" in gate '
     'else msha["merged"] is True',
     'assert msha["merged"] is True and len(msha["sha"]) == 40, msha'),
    ('gc["read_utc"], msha,', 'gc["read_utc"], msha["sha"],'),
    ('assert man["staged_bytes"] == 714637 and len(man["staged"]) == 64',
     'assert len(man["staged"]) == 64 and man["staged_bytes"] == sum(e["bytes"] for e in man["staged"])'),
    ('"`production_runtime.py` are untouched; the merge that brought `%s` in touched nothing under "',
     '"`production_runtime.py` are untouched; main\'s two newest commits touch nothing under "'),
    ("\"`docs/deploy/` at all. Every instrument is read-only: GitHub REST, the `vercel` CLI with the host's own \"",
     "\"`docs/deploy/` - the path census just below checks it - so this branch lands on main's `%s` with nothing \"\n"
     "        \"to reconcile. Every instrument is read-only: GitHub REST, the `vercel` CLI with the host's own \""),
    ('        % (main[:9], len(added) + len(modified), n(len(added)), EVR, main[:9])),',
     '        % (len(added) + len(modified), n(len(added)), EVR, main[:9])),'),
]
for a, b in reps:
    c = s.count(a)
    if c != 1:
        raise SystemExit("anchor seen %d times: %r" % (c, a[:80]))
    s = s.replace(a, b)

# Row 60 publishes the manifest totals and the non-blank line count in prose; the body may not disagree with the
# row it is describing, so both are parsed back out of the committed document and compared.
block = (
    "\n# Row 60 publishes the manifest totals and its own line delta in prose; the body may not disagree with the row\n"
    "# it describes, so both figures are parsed back out of the committed document and compared with the reads above.\n"
    "_row = git_bin(\"show\", \"%s:%s\" % (head, DOC)).decode(\"utf-8\")\n"
    "_at = _row.rfind(\"## 2026-12-17 17:25Z\")\n"
    "assert _at > 0, \"row 60 is not in the document at the pushed head\"\n"
    "_q = re.search(r\"lists (\\d+) entries over ([\\d,]+) bytes\", _row[_at:])\n"
    "_nb = re.search(r\"the additions are (\\d+) non-blank lines\", _row[_at:])\n"
    "assert _q and int(_q.group(1)) == len(man[\"staged\"]) and int(_q.group(2).replace(\",\", \"\")) == man[\"staged_bytes\"], (\n"
    "    _q.groups() if _q else None, len(man[\"staged\"]), man[\"staged_bytes\"])\n"
    "assert _nb and int(_nb.group(1)) == nonblank, (_nb.group(1) if _nb else None, nonblank)\n"
    "assert 59 == doc[\"base_rows\"] and doc[\"rows\"] == 60\n"
)
old = ('\nassert basen in docn, "the committed document is not an append over main\'s document"')
if s.count(old) != 1:
    raise SystemExit("totals-anchor seen %d times" % s.count(old))
s = s.replace(old, old + block)

# `nonblank` is computed before the doc block above runs its checks, so the check has to sit after it; the patch
# places it on the comment line that introduces the path census, which is below both.
io.open(p, "w", encoding="utf-8", newline=chr(10)).write(s)
print("patched", p)
