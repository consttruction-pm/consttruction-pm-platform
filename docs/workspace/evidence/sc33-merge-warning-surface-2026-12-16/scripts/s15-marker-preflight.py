"""Pre-flight the S15 leg's Persian markers against the dialog's own strings, byte for byte.

The witness costs a RAM window, and this check costs two file reads. A marker in the probe that the dialog cannot
actually produce — one ZWNJ, one thin space, one Persian digit written as an ASCII one — would only be discovered
inside the window, where the failure is paid twice: once for the leg and once for the wait.

Method: take each id's fa text out of `scenario-merge-dialog.ts` by concatenating the string literals inside that
entry's arrow function (the `${…}` branches contribute their literal halves), then require every marker the probe
lists for that id to be a substring. Planted controls first: a marker with the ZWNJ removed and one with an ASCII
digit must both be convicted, or the comparison proves nothing.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1])
DIALOG = (ROOT / "apps" / "web" / "src" / "scenario-merge-dialog.ts").read_text(encoding="utf-8")
PROBE = (ROOT / "apps" / "web" / "e2e" / "projects-scenario-e2e.mjs").read_text(encoding="utf-8")

start = DIALOG.index("const warningSentences")
end = DIALOG.index("\n};", start)
block = DIALOG[start:end]

ids = ["relationship_removal_needs_baseline", "manual_deletion_required", "no_prior_merge_baseline",
       "scheduling_fields_updated"]


def entry_text(key):
    """String literals belonging to this id's entry, joined in source order."""
    i = block.index(key + ":")
    tail = block[i:]
    stop = len(tail)
    for k in ids:
        j = tail.find("\n  " + k + ":", 1)
        if 0 < j < stop:
            stop = j
    body = tail[:stop]
    lits = re.findall(r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'|`([^`\\]*)`', body)
    out = "".join(a or b or c for a, b, c in lits)
    return out.replace("\\n", "\n")


def probe_markers():
    i = PROBE.index("const WARNING_FA_MARKERS")
    j = PROBE.index("\n    };", i)
    body = PROBE[i:j]
    table = {}
    for key in ids:
        m = re.search(re.escape(key) + r":\s*\[(.*?)\]", body, re.S)
        if not m:
            table[key] = []
            continue
        table[key] = re.findall(r'"([^"]*)"', m.group(1))
    return table


markers = probe_markers()
bad = 0
for key in ids:
    text = entry_text(key)
    print("== %s — dialog text %d chars, probe markers %d" % (key, len(text), len(markers[key])))
    if not markers[key]:
        print("   FAIL the probe lists no marker for this id")
        bad += 1
    for m in markers[key]:
        hit = m in text
        print("   %s %r" % ("ok   " if hit else "MISS", m))
        if not hit:
            # Show the nearest thing the dialog does say, so a one-character drift is visible.
            probe = m[:6]
            near = [seg for seg in re.split(r'[(),؛.؛]', text) if probe in seg]
            print("        nearest dialog fragment: %r" % (near[:1] or [None]))
            bad += 1

# Negative controls: the comparison must be able to fail. One twist drops the ZWNJ, one writes the Persian digits as
# ASCII — the two ways a marker actually drifts in practice, and both have to be visible to the check.
sample = entry_text(ids[1])
pool = markers[ids[1]] + markers[ids[0]] + markers[ids[2]] + markers[ids[3]]
zwnj_truth = next((m for m in pool if "‌" in m), None)
digit_truth = next((m for m in pool if re.search(r"[۰-۹]", m)), None)
twists = []
if zwnj_truth:
    twists.append(("zwnj", zwnj_truth.replace("‌", "")))
if digit_truth:
    twists.append(("ascii-digits", re.sub(r"[۰-۹]", lambda d: str("۰۱۲۳۴۵۶۷۸۹".index(d.group(0))), digit_truth)))
convicted = 0
for kind, w in twists:
    in_any = any(w in entry_text(k) for k in ids)
    if not in_any:
        convicted += 1
        print("control convicted (%s): %r" % (kind, w[:40]))
    else:
        print("control SURVIVED (the check is too loose): %s %r" % (kind, w[:40]))
print("controls: %d drifts convicted, %d planted" % (convicted, len(twists)))
if convicted < len(twists) or len(twists) < 2:
    print("FAIL the marker comparison cannot detect both drift kinds")
    bad += 1

print("VERDICT: %s" % ("S15 MARKERS AGREE WITH THE DIALOG" if bad == 0 else "S15 MARKER DRIFT (%d)" % bad))
sys.exit(0 if bad == 0 else 1)
