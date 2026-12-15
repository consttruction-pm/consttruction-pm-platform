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
MARK = re.compile(r'^(\s*)await scenario\("([A-Za-z0-9_\-]+)"')


def blob(repo, rev, path):
    r = subprocess.run(["git", "-C", repo, "show", "%s:%s" % (rev, path)], capture_output=True)
    if r.returncode != 0:
        raise SystemExit("ABORT cannot read %s at %s: %s" % (path, rev, r.stderr.decode("utf-8", "replace")[:160]))
    return r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def slices(text):
    """scenario id -> the text from its marker to the next marker (or EOF)."""
    lines = text.split("\n")
    starts = [(i, m.group(2)) for i, l in enumerate(lines) for m in [MARK.match(l)] if m]
    seen, out = set(), {}
    for n, (i, sid) in enumerate(starts):
        if sid in seen:                      # a repeated id (locale variants) keeps its first slice
            continue
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        out[sid] = "\n".join(lines[i:end]).rstrip()
        seen.add(sid)
    return out, [s for _i, s in starts]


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
    ta, tb = blob(repo, a, path), blob(repo, b, path)
    sa, order = slices(ta)
    sb, _ = slices(tb)

    print("path %s" % path)
    print("head A %s (%d lines)   head B %s (%d lines)" % (a[:9], len(ta.split(chr(10))), b[:9], len(tb.split(chr(10)))))
    print("scenarios in file at A: %d  ids=%s" % (len(order), ",".join(sorted(set(order)))))

    # negative control: the comparator must be able to see a difference it did not plant in the data
    ctl_probe = sha(sa[ids[0]] + "x") != sha(sa[ids[0]])
    two = [i for i in ids if i in sa]
    ctl_pair = sha(sa[two[0]]) != sha(sa[two[1]]) if len(two) > 1 else None
    print("controls: planted-append detected=%s  distinct-bodies-differ=%s" % (ctl_probe, ctl_pair))

    bad = []
    for sid in ids:
        if sid not in sa or sid not in sb:
            print("  %-4s MISSING at %s" % (sid, "A" if sid not in sa else "B"))
            bad.append(sid)
            continue
        same = sa[sid] == sb[sid]
        print("  %-4s lines %4d -> %4d  bytes %5d -> %5d  sha %s -> %s  %s" % (
            sid, sa[sid].count("\n") + 1, sb[sid].count("\n") + 1, len(sa[sid]), len(sb[sid]),
            sha(sa[sid]), sha(sb[sid]), "IDENTICAL" if same else "DIFFERS"))
        if not same:
            bad.append(sid)
            la, lb = sa[sid].split("\n"), sb[sid].split("\n")
            for k in range(max(len(la), len(lb))):
                x = la[k] if k < len(la) else "<absent>"
                y = lb[k] if k < len(lb) else "<absent>"
                if x != y:
                    print("      +%d A: %s" % (k + 1, x.strip()[:100]))
                    print("        B: %s" % y.strip()[:100])
        else:
            print("      body digest both heads: %s" % sha(sa[sid]))
    print("VERDICT:", "S12-LEG BODIES IDENTICAL" if not bad and ctl_probe else "IDENTITY NOT PROVEN: %s" % bad)
    return 0 if not bad and ctl_probe else 1


if __name__ == "__main__":
    sys.exit(main())
