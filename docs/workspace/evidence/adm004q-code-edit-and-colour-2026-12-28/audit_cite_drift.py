"""Do the line cites ADM-004q's booking rests on still land where the booking says they land?

Six ledger surfaces carry this unit's legs: the nine Help-topic verdict rows it rewrote, the ADM-004q row it
prepended to `v26-window-traceability-and-acceptance-matrix.md` section 2.1, the D-745 entry of
`CUBI_V26_HELP_DECISION_REGISTER.md`, and two older surfaces it corrected rather than rewrote - ADM-004p's row
and D-731's row, including the carried-forward paragraph this unit appended there.

A single base comparison cannot judge all six honestly. Half of these legs were pinned against a head that is
not this one and are only legal against that head; the other half were read off this tree, and a file that
gained 196 lines moves its own lines - that is what the unit was for. So each leg is classified from the text
rather than from a table, and the two classes get the verdict that fits them:

* **carried** - the same `path:lines` string is present in the base copy of the same surface. Legal when the
  base file's text at the cited line is still the text at that line here. A moved leg is reported with where
  its text went; a vanished one is reported as gone and needs a human. This is ADM-004p's instrument
  (`docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/audit_cite_drift.py`) with its rule kept
  intact and its targets widened.
* **new** - the string is absent from the base copy, so this unit wrote or re-pinned it. Legal when the file
  resolves in the tree, both endpoints sit inside it, and neither endpoint is a blank line. A leg onto a blank
  line is a retyped citation, and it is exactly the shape D-731's `p6_code_repository.py:74-78` had taken by
  the time this unit found it: the record it names is four fields now, and those four lines are elsewhere.

A leg present in both copies but re-pinned (`:23-24` to `:24-25`) is reported as **re-pinned** with both
numbers, so the correction is auditable rather than invisible. A range that runs backwards (`:260-259`) is
drift even when both endpoints land on text: an inverted range names no block, and it is exactly what a
mechanical endpoint rewrite of a moved `:256-259` leaves behind, since the closing `)` of such a block is
found all over the file.

`--plant` is the negative control on both halves. Plant 1 shifts one new leg onto a blank line in this tree and
requires the new-leg verdict to fire. Plant 2 judges the *base* copies of the carried surfaces against this
tree, which must report drift - and the count it reports is the falsification this unit booked, so the control
doubles as the census of what moved.

Usage: py -3 -I -X utf8 audit_cite_drift.py [--apply|--plant|--selftest]
Exit: 0 = every leg resolves; 1 = at least one does not (or a control failed to fire).
"""
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
MD = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
REG = "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
VER = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv"
# The heads the carried text was booked against, read off the ledgers themselves rather than remembered:
# run 52060071694 booted 5e4693039 and both older surfaces cite that walk; the verdict rows were last
# re-pinned against 6bc586e7e, which is the base `tests/test_help_quote_pairing.py` and the coverage ledger use.
BASE_CARRIED = "5e469303980f5ddd7a6c82ad9bdbf6e1cf98d9b5"
BASE_VERDICTS = "6bc586e7ea0a6999d65361f0a3eeba4b8b054761"
for _a in sys.argv[1:]:
    if _a.startswith("--carried="):
        BASE_CARRIED = _a.split("=", 1)[1]
    if _a.startswith("--verdict-base="):
        BASE_VERDICTS = _a.split("=", 1)[1]
APPLY = "--apply" in sys.argv
PLANT = "--plant" in sys.argv or "--selftest" in sys.argv
IDNORM = re.compile(r"D-\d+")
norm = lambda s: IDNORM.sub("D-nnn", s)
LEG = re.compile(r"\b((?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_.\-]+\.(?:py|ts|tsx|js|mjs|cjs|txt|md|tsv|html|css|json))"
                 r":(\d+)(?:-(\d+))?")
key = lambda m: "%s:%s-%s" % (m.group(1), m.group(2), m.group(3) or "")


def git(*a):
    return subprocess.run(["git", *a], cwd=str(REPO), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def blob(ref_path):
    p = git("show", ref_path)
    return None if p.returncode else p.stdout.replace("\r\n", "\n")


def disk_lines(rel):
    p = REPO / rel
    return None if not p.is_file() else p.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n").split("\n")


_paths = None
# Six help corpora ship a file named `pages.txt`, so a bare basename is not uniquely placeable by `git ls-tree`.
# The corpus this unit's rows quote is named here rather than guessed at, and the alias is printed on use.
ALIAS = {"pages.txt": "docs/reference/help/engineering-v26/pages.txt"}
_touched = {}


def branch_touched(path, base_ref):
    """Files this unit's own branch edited between `base_ref` and HEAD - the rewritten-comment case below."""
    if base_ref not in _touched:
        _touched[base_ref] = {l for l in git("diff", "--name-only", base_ref, "HEAD").stdout.replace("\r\n", "\n")
                              .split("\n") if l.strip()}
    return path in _touched[base_ref]


def resolve(path):
    """A leg may name a bare basename (help-icon-first-run.mjs:178); git knows where it lives."""
    global _paths
    if blob("HEAD:" + path) is not None:
        return path
    if path in ALIAS and blob("HEAD:" + ALIAS[path]) is not None:
        return ALIAS[path]
    if _paths is None:
        _paths = [l for l in git("ls-tree", "-r", "--name-only", "HEAD").stdout.replace("\r\n", "\n").split("\n")
                  if l.strip()]
    hits = [p for p in _paths if p == path or p.endswith("/" + path)]
    if len(hits) > 1 and path in ALIAS:
        hits = [ALIAS[path]]
    return hits[0] if len(hits) == 1 else None


def row(md, probe):
    return next(l for l in md.split("\n") if l.startswith(probe))


def entry(lines, probe):
    a = next(n for n, l in enumerate(lines) if l.startswith(probe))
    b = next((n for n in range(a + 1, len(lines)) if lines[n].startswith("### D-")), len(lines))
    return "\n".join(lines[a:b])


def surfaces(base_md, base_reg, base_ver):
    """(label, text_now, base_text_or_None, base_ref) - `base_text` decides which legs count as carried."""
    md = (REPO / MD).read_bytes().decode("utf-8").replace("\r\n", "\n")
    reg = (REPO / REG).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
    lead = "**Carried forward by ADM-004q.**"
    d731 = entry(reg, "### D-731 ")
    out = [
        ("ADM-004q matrix row cell 3", row(md, "| 2026-12-28 | ADM-004q (").split("|")[3], None, "HEAD"),
        ("ADM-004q matrix row cell 4", row(md, "| 2026-12-28 | ADM-004q (").split("|")[4], None, "HEAD"),
        ("ADM-004p matrix row cell 3", row(md, "| 2026-12-26 | ADM-004p (").split("|")[3],
         row(base_md, "| 2026-12-26 | ADM-004p (").split("|")[3], BASE_CARRIED),
        ("ADM-004p matrix row cell 4", row(md, "| 2026-12-26 | ADM-004p (").split("|")[4],
         row(base_md, "| 2026-12-26 | ADM-004p (").split("|")[4], BASE_CARRIED),
        ("D-745 entry", entry(reg, "### D-745 "), None, "HEAD"),
        ("D-731 entry as booked", d731[:d731.index(lead)],
         entry(base_reg.split("\n"), "### D-731 "), BASE_CARRIED),
        ("D-731 carried-forward paragraph", d731[d731.index(lead):], None, "HEAD"),
    ]
    ver = (REPO / VER).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
    base_rows = {l.split("\t")[3]: l.split("\t")[5] for l in base_ver.split("\n")
                 if len(l.split("\t")) == 6 and l.split("\t")[3] in ("145", "146", "147", "148")}
    for l in ver:
        f = l.split("\t")
        # The nine Chapter-3 activity-code rows are this unit's rewrite; the rows around them are other units'.
        if len(f) == 6 and f[3] in ("145", "146", "147", "148"):
            out.append(("verdict row %s (%s)" % (f[3], f[2][:26]), f[5], base_rows.get(f[3]), BASE_VERDICTS))
    return out


def judge(out, label, text, base_text, base_ref, plants=()):
    base_keys = {key(m) for m in LEG.finditer(base_text)} if base_text is not None else set()
    now = [m for m in LEG.finditer(text)]
    counts = {"carried": 0, "new": 0, "repinned": 0}
    cache = {}
    for m in now:
        path, s, e = m.group(1), int(m.group(2)), m.group(3)
        rp = resolve(path)
        if rp is None:
            out["unplaced"].append((label, path))
            continue
        if rp not in cache:
            cache[rp] = (blob(base_ref + ":" + rp) if base_ref != "HEAD" else None)
        old_txt, new = cache[rp], disk_lines(rp)
        old = old_txt.split("\n") if old_txt else None
        if new is None:
            out["missing_file"].append((label, rp))
            continue
        carried = key(m) in base_keys
        if base_text is not None and not carried:
            same_path = [mm for mm in LEG.finditer(base_text) if mm.group(1) == m.group(1)]
            if same_path:
                counts["repinned"] += 1
                out["repinned"].append((label, rp, sorted({key(x) for x in same_path}), key(m)))
        counts["carried" if carried else "new"] += 1
        if e and int(e) < s:
            # `--apply` rewrites each drifted endpoint to the first place its text turned up, and a bare `)`
            # turns up everywhere; that is how a legal `256-259` can be edited into an inverted `260-259` that
            # every endpoint check still passes. An inverted range names no block, so it is drift, not a leg.
            out["drift"].append((label, rp, "%d-%s" % (s, e), "reversed range", [], base_ref, ""))
            continue
        for n in [s] + ([int(e)] if e else []):
            shifted = (rp, n) in plants
            probe = n + 3 if shifted else n
            if probe > len(new) or probe < 1:
                out["drift"].append((label, rp, probe, "out of range", [], base_ref, "planted" if shifted else ""))
                continue
            if carried:
                if old is None or n > len(old):
                    out["drift"].append((label, rp, n, "no base line", [], base_ref, ""))
                    continue
                line = old[n - 1].strip()
                if not line or new[n - 1].strip() == line:
                    out["ok"] += 1
                    continue
                if norm(new[n - 1].strip()) == norm(line):
                    out["renum"].append((label, rp, n))
                    continue
                where = [i + 1 for i, l in enumerate(new) if norm(l.strip()) == norm(line)]
                if not where and base_ref != "HEAD" and branch_touched(rp, base_ref):
                    # The sentence at this leg was rewritten by this unit, not moved by a merge. The leg is only
                    # legal if it lands on real text here, so it is checked the way a new leg is.
                    if new[n - 1].strip():
                        out["rewritten"].append((label, rp, n))
                        continue
                out["drift"].append((label, rp, n, "moved" if where else "gone", where[:3], base_ref, ""))
            else:
                if not new[probe - 1].strip():
                    out["drift"].append((label, rp, probe, "blank line", [], "HEAD",
                                         "planted" if shifted else ""))
                    continue
                out["ok"] += 1
    return counts


def audit(plants=(), surfaces_list=None):
    base_md = blob(BASE_CARRIED + ":" + MD) or ""
    base_reg = blob(BASE_CARRIED + ":" + REG) or ""
    base_ver = blob(BASE_VERDICTS + ":" + VER) or ""
    out = {"ok": 0, "drift": [], "renum": [], "repinned": [], "rewritten": [], "unplaced": [], "missing_file": []}
    tot = {"carried": 0, "new": 0, "repinned": 0}
    for label, text, bt, bref in (surfaces_list or surfaces(base_md, base_reg, base_ver)):
        before = len(out["drift"])
        c = judge(out, label, text, bt, bref, plants)
        for k in tot:
            tot[k] += c[k]
        print("%-42s carried %3d  new %3d  re-pinned %2d  %s"
              % (label, c["carried"], c["new"], c["repinned"],
                 "clean" if len(out["drift"]) == before else "DRIFT %d" % (len(out["drift"]) - before)))
    out["tot"] = tot
    return out


def planted():
    """Both halves must be able to fail; the second plant is also the census of what this unit moved."""
    out = audit()
    # find a real new leg whose file has a blank line three below it
    target = None
    for label, text, bt, bref in surfaces(blob(BASE_CARRIED + ":" + MD) or "", blob(BASE_CARRIED + ":" + REG) or "",
                                          blob(BASE_VERDICTS + ":" + VER) or ""):
        if bt is not None:
            continue
        for m in LEG.finditer(text):
            rp = resolve(m.group(1))
            ls = disk_lines(rp) if rp else None
            if not ls:
                continue
            n = int(m.group(2))
            blank = next((x for x in range(n + 1, min(n + 40, len(ls))) if not ls[x - 1].strip()), None)
            if blank:
                target = (label, rp, n, blank)
                break
        if target:
            break
    if not target:
        print("REFUSE: no new leg with a blank line nearby to plant against")
        return 1
    label, rp, n, blank = target
    print("plant 1: new leg in %s, %s:%d judged three lines down (a blank line at %d)" % (label, rp, n, blank))
    out1 = audit(plants=((rp, n),))
    fired = [d for d in out1["drift"] if d[6] == "planted" or (d[1] == rp and d[2] == blank)]
    print("   convicted: %s" % bool(fired))
    base_md = blob(BASE_CARRIED + ":" + MD) or ""
    base_reg = blob(BASE_CARRIED + ":" + REG) or ""
    old_surfaces = [("BASE ADM-004p cell 4", row(base_md, "| 2026-12-26 | ADM-004p (").split("|")[4],
                     row(base_md, "| 2026-12-26 | ADM-004p (").split("|")[4], BASE_CARRIED),
                    ("BASE D-731 entry", entry(base_reg.split("\n"), "### D-731 "),
                     entry(base_reg.split("\n"), "### D-731 "), BASE_CARRIED)]
    print("plant 2: the base copies of the carried surfaces judged against this tree must report drift")
    out2 = audit(surfaces_list=old_surfaces)
    drift2 = [d for d in out2["drift"] if d[3] in ("moved", "gone", "out of range")]
    print("   convicted: %s (%d legs of the booked text no longer land where they were written)" % (bool(drift2),
                                                                                                    len(drift2)))
    for d in drift2[:8]:
        print("      %s:%s -> %s %s" % (d[1], d[2], d[3], d[4]))
    if fired and drift2:
        print("CONTROL PASS: both halves of the instrument can fail")
        return 0
    print("REFUSE: a control did not fire (plant 1 %s, plant 2 %s)" % (bool(fired), bool(drift2)))
    return 1


def report(out):
    print("\nlegs resolved: %d | drifted %d | renumber-only %d | rewritten in place by this branch %d | "
          "re-pinned by this unit %d | unplaceable names %d | files missing %d"
          % (out["ok"], len(out["drift"]), len(out["renum"]), len(out["rewritten"]), len(out["repinned"]),
             len(out["unplaced"]), len(out["missing_file"]))
          )
    for d in out["drift"][:40]:
        print("   %-34s %s:%s -> %s %s (base %s)%s" % (d[0], d[1], d[2], d[3], d[4], str(d[5])[:9],
                                                       " " + d[6] if d[6] else ""))
    for r in out["repinned"][:20]:
        print("   re-pinned in %-30s %s: %s -> %s" % (r[0], r[1], ",".join(x.split(":")[1] for x in r[2]),
                                                      r[3].split(":")[1]))
    for u in sorted({x[1] for x in out["unplaced"]}):
        print("   ? unplaceable name: %s" % u)
    for f in out["missing_file"][:10]:
        print("   ! file absent from the tree: %s (%s)" % (f[1], f[0]))
    moved = [d for d in out["drift"] if d[3] == "moved"]
    print("summary: carried %d, new %d; moved %d, gone/out-of-range/blank/reversed %d"
          % (out["tot"]["carried"], out["tot"]["new"], len(moved), len(out["drift"]) - len(moved)))
    return moved


def main():
    if PLANT:
        return planted()
    out = audit()
    moved = report(out)
    if not APPLY:
        print("audit pass: nothing written (%d carried legs would need re-pinning)" % len(moved))
        return 1 if out["drift"] else 0
    per_file = {}
    for d in moved:
        per_file.setdefault(d[1], []).append((d[2], d[4][0]))
    for label, cells in (("matrix", MD), ("register", REG), ("verdicts", VER)):
        p = REPO / cells
        raw = p.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        body = raw.replace("\r\n", "\n") if crlf else raw
        n = 0
        for path, pairs in per_file.items():
            for old, new in pairs:
                if old == new:
                    continue
                body, k = re.subn(r"%s:%d\b" % (re.escape(path), old), "%s:%d" % (path, new), body)
                n += k
        p.write_bytes((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))
        print("%s: %d leg numbers rewritten" % (label, n))
    out2 = audit()
    print("re-audit: %d resolved, %d still drifted" % (out2["ok"], len(out2["drift"])))
    return 1 if out2["drift"] else 0


if __name__ == "__main__":
    sys.exit(main())
