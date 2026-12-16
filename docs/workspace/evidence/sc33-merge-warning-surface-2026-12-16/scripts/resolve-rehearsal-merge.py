"""SC-33 — rehearse the merge of #2480's tip into this branch and resolve the three conflicts by rule, not by hand.

The rule, per the line's standing guidance: at a conflict between two *additive* units, take the superset — keep both
units' behavior — and say which hunk got which shape. Running this now, outside a RAM window, is the point: the merge
itself is cheap, and an ad-hoc edit made while a window is open is where a unit's assertion gets lost.

Hunks and resolutions (as of the rehearsal against `fa4d020d4`):
  * `scenario-api.ts` interface: SC-33's `warning_keys` and SC-32's `manual_deletion_required` are both fields — union.
  * `scenario-api.ts` parser: both guards and SC-32's record mapping — union, in the order each unit wrote them.
  * `scenario-merge-dialog.ts`: SC-32 replaced the inline manual-deletion `<p>` with `manualDeletionBlock(...)`
    (a superset: it emits the same `data-scenario-manual-deletion` wrapper plus the record list), so take the helper
    call and keep SC-33's warnings `<ul>` after it.
  * `scenario-api.test.ts`: two units' tests, but the region ends *inside* SC-33's last test — its closing `});` is the
    shared line after the marker, so the union re-closes SC-33's test before SC-32's two begin.
"""
import pathlib
import re
import sys

SRC = pathlib.Path("apps/web/src")


def regions(text):
    """Yield (start_line_idx, end_line_idx, ours_lines, theirs_lines) for each conflict block."""
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        if lines[i].startswith("<<<<<<<"):
            j = i + 1
            ours = []
            while not lines[j].startswith("======="):
                ours.append(lines[j])
                j += 1
            k = j + 1
            theirs = []
            while not lines[k].startswith(">>>>>>>"):
                theirs.append(lines[k])
                k += 1
            yield i, k, ours, theirs
            i = k + 1
        else:
            i += 1


def union_keep_both(path):
    p = SRC / path
    text = p.read_text(encoding="utf-8")
    blocks = list(regions(text))
    out = text.split("\n")
    for start, end, ours, theirs in reversed(blocks):
        out[start:end + 1] = ours + [""] + theirs
    p.write_text("\n".join(out), encoding="utf-8", newline="")
    print("%s: %d hunk(s) -> union of both sides" % (path, len(blocks)))
    return 0


def resolve_api_ts():
    return union_keep_both("scenario-api.ts")


def template_groups(lines):
    """Split the ours-side hunk into the `${…}` template expressions it is built from.

    Needed because each expression spans several lines: filtering the manual-deletion paragraph by substring leaves
    its condition line and its `: ""}` tail orphaned, which is exactly the shape that "no markers, braces balanced"
    hides and only a parser convicts.
    """
    groups = []
    for l in lines:
        if re.match(r"^\s*\$\{", l) or not groups:
            groups.append([l])
        else:
            groups[-1].append(l)
    return groups


def resolve_dialog():
    p = SRC / "scenario-merge-dialog.ts"
    text = p.read_text(encoding="utf-8")
    blocks = list(regions(text))
    if len(blocks) != 1:
        print("dialog has %d hunks, expected 1" % len(blocks))
        return 1
    start, end, ours, theirs = blocks[0]
    out = text.split("\n")
    groups = template_groups(ours)
    deletion = [g for g in groups if "cp-scenario-manual-deletion" in " ".join(g)]
    warnings = [g for g in groups if "data-scenario-warnings" in " ".join(g)]
    other = [g for g in groups if g not in deletion and g not in warnings]
    if len(deletion) != 1 or len(warnings) != 1 or other:
        print("dialog hunk is not one deletion block plus one warnings block (%d/%d/%d groups)"
              % (len(deletion), len(warnings), len(other)))
        return 1
    # `theirs` is the helper call, which renders the deletion markup *and* the record list, so that whole expression
    # goes; SC-33's warnings expression is untouched by SC-32 and stays after it.
    out[start:end + 1] = theirs + warnings[0]
    p.write_text("\n".join(out), encoding="utf-8", newline="")
    print("scenario-merge-dialog.ts: helper call kept, SC-33 warnings expression kept (%d line(s)), SC-33's inline "
          "deletion expression dropped whole (%d line(s)) because manualDeletionBlock renders that markup and more"
          % (len(warnings[0]), len(deletion[0])))
    return 0


def resolve_test():
    p = SRC / "scenario-api.test.ts"
    text = p.read_text(encoding="utf-8")
    blocks = list(regions(text))
    if len(blocks) != 1:
        print("test file has %d hunks, expected 1" % len(blocks))
        return 1
    start, end, ours, theirs = blocks[0]
    out = text.split("\n")
    tail = out[end + 1] if end + 1 < len(out) else ""
    if tail.strip() != "});":
        print("unexpected shape after the marker: %r" % tail)
        return 1
    # SC-33's last test is closed by the shared `});` below the region; when SC-32's tests follow it, that line would
    # close *their* last test instead, so the union has to write SC-33's closer explicitly.
    out[start:end + 1] = ours + ["});", ""] + theirs
    p.write_text("\n".join(out), encoding="utf-8", newline="")
    print("scenario-api.test.ts: %d SC-33 lines + an explicit closer + %d SC-32 lines, shared `});` left for the last "
          "SC-32 test" % (len(ours), len(theirs)))
    return 0


def main():
    rc = 0
    rc |= resolve_api_ts()
    rc |= resolve_dialog()
    rc |= resolve_test()
    for f in ("scenario-api.ts", "scenario-api.test.ts", "scenario-merge-dialog.ts"):
        raw = (SRC / f).read_bytes()
        text = raw.decode("utf-8")
        markers = [m for m in ("<<<<<<<", "=======", ">>>>>>>") if m in text]
        print("%-26s markers left: %s | braces %d/%d | CR %d | NUL %d"
              % (f, markers or "none", text.count("{"), text.count("}"), raw.count(b"\r"), raw.count(b"\0")))
        if markers:
            rc |= 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
