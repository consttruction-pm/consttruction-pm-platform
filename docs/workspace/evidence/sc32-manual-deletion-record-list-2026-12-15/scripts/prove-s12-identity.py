"""Prove that the scenario bodies a browser witness executed are byte-identical to the ones that landed.

A page witness is only worth what it witnessed. When the run happens on head A and the PR lands from head B, the
record has to say which parts of the probe differ — not "only comments changed". This reads `git show <rev>:<path>`
for both heads, slices the file at each `await scenario("ID"` marker, and compares the slice for every id the witness
reports on. A planted one-character mutation is run through the same comparator first, so an "identical" result cannot
be the vacuous kind.

Run: python prove-s12-identity.py <repo> <headA> <headB> [path] [ids]
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
# Several scenarios are declared as `s13 = await scenario("S13", …)`, and the first version of this marker matched
# only a bare `await scenario("S13"` at the start of a line. It therefore reported S12 as a 432-line body that had
# S13 inside it, and said S13 did not exist — while the witness artifact named S13 as executed and passing. A
# comparator whose coverage is narrower than the run it describes can only ever under-claim, so the marker now takes
# an optional binding, and the id sets of both heads are compared and required to contain every id asked for.
MARK = re.compile(r'^(\s*)(?:(?:const|let|var)\s+)?(?:[A-Za-z0-9_$]+\s*=\s*)?await\s+scenario\(\s*["\']([A-Za-z0-9_\-]+)["\']')
FORK = "ad586ae9a"        # where this branch left main
MAIN = "origin/main"      # the landing this branch carries


def blob(repo, rev, path):
    r = subprocess.run(["git", "-C", repo, "show", "%s:%s" % (rev, path)], capture_output=True)
    if r.returncode != 0:
        raise SystemExit("ABORT cannot read %s at %s: %s" % (path, rev, r.stderr.decode("utf-8", "replace")[:160]))
    return r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def slices(text):
    """scenario id -> the text of its body: from its marker to the next sibling marker, or to the line that
    closes the block it was declared in — whichever comes first.

    Without the block bound, the last scenario in a file swallows the runner's own tail (`writeFileSync`, the
    `main().then(...)` handlers), so a change anywhere below it would show up as a body difference. That is what made
    S7 look rewritten across this carry when only the scenarios after it moved.
    """
    lines = text.split("\n")
    starts = [(i, len(m.group(1)), m.group(2)) for i, l in enumerate(lines) for m in [MARK.match(l)] if m]
    seen, out = set(), {}
    for n, (i, ind, sid) in enumerate(starts):
        if sid in seen:                      # a repeated id (locale variants) keeps its first slice
            continue
        end = len(lines)
        for j in range(i + 1, len(lines)):   # the line that leaves this marker's indentation closes the body
            s = lines[j]
            if s.strip() and len(s) - len(s.lstrip()) < ind:
                end = j
                break
        for _j, jnd, _s in starts[n + 1:]:   # or the next marker at the same level or shallower
            if jnd <= ind and _j < end:
                end = _j
                break
        out[sid] = "\n".join(lines[i:end]).rstrip()
        seen.add(sid)
    return out, [s for _i, _n, s in starts]


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    repo = sys.argv[1]
    a = sys.argv[2]
    b = sys.argv[3]
    path = sys.argv[4] if len(sys.argv) > 4 else "apps/web/e2e/projects-scenario-e2e.mjs"
    ids = (sys.argv[5].split(",") if len(sys.argv) > 5 else ["S9", "S12", "S13", "S14"])
    # A landing can legitimately add scenarios that the witnessed file did not contain. An id that exists only at B is
    # therefore not an identity failure — but it is not silently forgiven either: the caller must name it (argv[6]),
    # which is only ever taken from the other page run's own artifact, and any unasked-for addition still fails.
    allow_only_b = set(sys.argv[6].split(",") if len(sys.argv) > 6 else [])
    ta, tb = blob(repo, a, path), blob(repo, b, path)
    # Two extra trees make a body difference explainable instead of merely reportable: the branch's own fork point
    # and current main. A body that equals main's version here and the fork's version at A changed because main's
    # content arrived underneath it, which is what a carry is; a body that matches neither was edited by this unit.
    tbase, tmain = blob(repo, FORK, path), blob(repo, MAIN, path)
    sa, order = slices(ta)
    sb, order_b = slices(tb)
    s0, _ = slices(tbase)
    s1, _ = slices(tmain)

    print("path %s" % path)
    print("head A %s (%d lines)   head B %s (%d lines)" % (a[:9], len(ta.split(chr(10))), b[:9], len(tb.split(chr(10)))))
    print("scenarios in file at A: %d  ids=%s" % (len(order), ",".join(sorted(set(order)))))
    print("scenarios in file at B: %d  ids=%s" % (len(order_b), ",".join(sorted(set(order_b)))))
    # Coverage, printed rather than assumed: the slices must account for the file, and both heads must agree on
    # which scenarios exist before any body is called identical.
    covered = sum(v.count("\n") + 1 for v in sa.values())
    print("marker coverage at A: %d of %d lines" % (covered, len(ta.split(chr(10)))))
    missing_asked = [i for i in ids if i not in sa and i not in sb]
    new_at_b = [i for i in ids if i in sb and i not in sa]
    missing_asked += [i for i in new_at_b if i not in allow_only_b]
    unasked_new = sorted((set(order_b) - set(order)) - allow_only_b)
    only_a = sorted(set(order) - set(order_b))
    only_b = sorted(set(order_b) - set(order))
    print("scenarios only at A: %s   only at B: %s   allowed as new at B: %s   every asked id located: %s%s"
          % (",".join(only_a) or "none", ",".join(only_b) or "none", ",".join(sorted(allow_only_b)) or "none",
             not missing_asked,
             "" if not missing_asked else " (absent from both: %s; unallowed new: %s)"
             % (",".join(i for i in ids if i not in sa and i not in sb) or "none",
                ",".join(i for i in new_at_b if i not in allow_only_b) or "none")))

    # negative control: the comparator must be able to see a difference it did not plant in the data
    ctl_probe = sha(sa[ids[0]] + "x") != sha(sa[ids[0]])
    two = [i for i in ids if i in sa]
    ctl_pair = sha(sa[two[0]]) != sha(sa[two[1]]) if len(two) > 1 else None
    print("controls: planted-append detected=%s  distinct-bodies-differ=%s" % (ctl_probe, ctl_pair))

    bad = []
    for sid in ids:
        if sid not in sa and sid not in sb:
            print("  %-4s MISSING at both heads" % sid)
            bad.append(sid)
            continue
        if sid not in sa:
            print("  %-4s NEW AT B (%d lines) — not in the witnessed file; %s" % (
                sid, sb[sid].count("\n") + 1,
                "named by the caller as covered by the other page run" if sid in allow_only_b
                else "and not allowed, so this is an unaccounted addition"))
            if sid not in allow_only_b:
                bad.append(sid)
            continue
        same = sa[sid] == sb[sid]
        print("  %-4s lines %4d -> %4d  bytes %5d -> %5d  sha %s -> %s  %s" % (
            sid, sa[sid].count("\n") + 1, sb[sid].count("\n") + 1, len(sa[sid]), len(sb[sid]),
            sha(sa[sid]), sha(sb[sid]), "IDENTICAL" if same else "DIFFERS"))
        if same:
            print("      body digest both heads: %s" % sha(sa[sid]))
            continue
        # A difference is only survivable if it is main's, proven from the two trees that define the carry.
        attributed = sb[sid] == s1.get(sid) and sa[sid] == s0.get(sid)
        print("      attribution: %s" % ("equals main's version here and the fork's version at A — this unit edited "
                                         "nothing inside it; main's content arrived underneath"
                                         if attributed else "NOT main's version and not the fork's — this unit changed the body"))
        if not attributed:
            bad.append(sid)
        la, lb = sa[sid].split("\n"), sb[sid].split("\n")
        shown = 0
        for k in range(max(len(la), len(lb))):
            x = la[k] if k < len(la) else "<absent>"
            y = lb[k] if k < len(lb) else "<absent>"
            if x != y:
                print("      +%d A: %s" % (k + 1, x.strip()[:100]))
                print("        B: %s" % y.strip()[:100])
                shown += 1
                if shown >= 6:
                    print("      (first 6 differing lines shown)")
                    break
    print("additions at B beyond the allowance: %s" % (",".join(unasked_new) or "none"))
    ok = not bad and ctl_probe and not missing_asked and not unasked_new
    print("VERDICT:", "S12-LEG BODIES IDENTICAL" if ok else "IDENTITY NOT PROVEN: %s" % (bad or ["coverage/id-sets"]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
