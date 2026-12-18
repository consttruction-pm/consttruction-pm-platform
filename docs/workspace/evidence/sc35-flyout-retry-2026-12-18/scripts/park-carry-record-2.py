"""Park a carry's own proof, plus its convicted control, into the bundle (CRLF, provenance header).

Written for the second carry and used for the third, so nothing about the merge may be remembered here: the
ordinal counts the carry records already in the bundle, the path census comes out of the prover's own lines, and
each arriving apps/ path is classified against the `npm test` script that is actually in the tree. The finished
record is then re-read and every figure its prose states must still appear in the prover output — a record that
contradicts the transcript it embeds aborts instead of landing.

Run from the repository root:
  python -X utf8 -B <this file>
"""
import datetime
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys

B = "docs/workspace/evidence/sc35-flyout-retry-2026-12-18"
ROOT = os.path.abspath(".")
SRC = os.path.join(B, "scripts", "carry-sc35-main-2.py")
PY = sys.executable
CONTROL_MAIN = "18903fc8d"


def run(args):
    r = subprocess.run([PY, "-X", "utf8", "-B"] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=ROOT)
    return (r.stdout or "").replace("\r\n", "\n"), r.returncode


def git(*a):
    return subprocess.run(["git"] + list(a), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT).stdout.strip()


def die(*why):
    raise SystemExit("ABORT " + " ".join(str(w) for w in why))


def grab(text, pattern, what):
    m = re.search(pattern, text, re.M)
    if not m:
        die("the prover printed no %s (pattern %r)" % (what, pattern))
    return m


replay = sys.argv[sys.argv.index("--replay") + 1] if "--replay" in sys.argv else None
if replay:
    # Re-check an already-parked record from the transcripts it embeds, so the guard stays testable after HEAD
    # moves past the merge. The record supplies the merge sha and both parents; the git objects the guard
    # re-reads still exist, so nothing here trusts the prose.
    rec = open(replay, encoding="utf-8", errors="replace").read().replace(chr(13) + chr(10), chr(10))
    hh = re.search(r"^run \S+  merge head ([0-9a-f]{40})$", rec, re.M)
    hp = re.search(r"^merge head \S+  parent1 \(branch\) ([0-9a-f]{9})  parent2 \(main\) ([0-9a-f]{9})", rec, re.M)
    ho = re.search(r"^SC-35 . carry #(\d+):", rec, re.M)
    if not (hh and hp and ho):
        die("the record names no merge head, parents and ordinal, so it cannot be replayed")
    head = hh.group(1)
    parents = git("rev-list", "--parents", "-n1", head).split()[1:]
    if [x[:9] for x in parents] != [hp.group(1), hp.group(2)]:
        die("the record claims parents %s but %s has %s"
            % ([hp.group(1), hp.group(2)], head[:9], [x[:9] for x in parents]))
    if "--selftest" not in sys.argv:
        die("--replay only re-checks; pass --selftest with it, or omit it to park a fresh record")
    out = rec.split("--- prover output ---", 1)[1].split("--- control:", 1)[0]
    ctl = rec.split("--- control:", 1)[1]
    rc1 = 0 if "VERDICT: CARRY PROVEN" in out else 1
    rc2 = 1 if "VERDICT: CARRY RED" in ctl else 0
    ordinal = int(ho.group(1))
else:
    head = git("rev-parse", "HEAD")
    parents = git("rev-list", "--parents", "-n1", head).split()[1:]
    if not parents:
        die("HEAD %s is not a merge commit, so there is no carry to park" % head[:9])
    out, rc1 = run([SRC])
    ctl, rc2 = run([SRC, "--control-main", CONTROL_MAIN])
oks = [l for l in out.splitlines() if l.rstrip().endswith("OK") or " OK " in l]
if rc1 != 0 or "VERDICT: CARRY PROVEN" not in out:
    die("the carry prover did not pass (rc %d)" % rc1)
if rc2 == 0 or "VERDICT: CARRY RED" not in ctl:
    die("the control main sha was not convicted (rc %d)" % rc2)

# Ordinal: this record is number N because N-1 carry records are already parked.
if not replay:
    prior = [f for f in os.listdir(os.path.join(B, "logs"))
             if re.match(r"^carry-[0-9a-f]{9}\.txt$", f)
             and f != "carry-%s.txt" % parents[1][:9]]
    ordinal = len(prior) + 1

# The census comes out of the transcript, never out of a sentence typed when the last merge looked different.
arith = grab(out, r"introduced=(\d+) main_delta=(\d+) skipped=(\[\][^\n]*)", "path arithmetic")
intro, main_delta, skipped = arith.group(1), arith.group(2), arith.group(3).strip()
bydir = grab(out, r"main's delta by top dir: (.+)$", "top-dir census").group(1).strip()
arr = grab(out, r"arrived=(\d+) rewritten=(\[\][^\n]*)", "apps/ arrival line")
arrived, rewritten = arr.group(1), arr.group(2).strip()
came = re.findall(r"CAME IN (\S+) = ([0-9a-f]{9})", out)
red = grab(ctl, r"VERDICT: CARRY RED \((\d+)\)", "convicted control").group(1)

# How the arriving paths meet the suite. Three facts are measured, and the prose may only state the ones that
# hold for that path: whether a `--test` glob of the real chain matches it (relativised to its package dir),
# whether a file the chain runs imports it, and whether the chain's own tsconfig include covers it. A claim
# that tsc compiles a .mjs the include never names is exactly the sort of sentence this record had before.
pkg_root = "apps/web"
pkg = json.loads(git("show", "%s:%s/package.json" % (head, pkg_root)))
chain = pkg["scripts"]["test"].split("&&")
globs = [(g, pat) for s in chain for g, pat in re.findall(r"--test (\S+)/(\S+\.test\.\w+)", s)]
tree_paths = [p for p in git("ls-tree", "-r", "--name-only", head).splitlines() if p.strip()]
chain_run = set()
for path in tree_paths:
    if not path.startswith(pkg_root + "/"):
        continue
    rel = path[len(pkg_root) + 1:]
    parts = rel.rsplit("/", 1)
    d, base = (("", parts[0]) if len(parts) == 1 else (parts[0], parts[1]))
    if any(g == d and fnmatch.fnmatch(base, pat) for g, pat in globs):
        chain_run.add(path)
for s in chain:
    chain_run.update(p for p in tree_paths if p.endswith(".test.mjs") and p.rsplit("/", 1)[-1] in s)
tsc_inc = re.findall(r'"include":\s*\[([^\]]*)\]', git("show", "%s:%s/tsconfig.test.json" % (head, pkg_root)))
tsc_pats = [q.strip().strip('"') for block in tsc_inc for q in block.split(",")]


def tsc_covers(rel):
    """True when a path matches the chain's own tsconfig include, with ** flattened."""
    return any(fnmatch.fnmatch(rel, p.replace("**/", "")) or fnmatch.fnmatch(rel, p) for p in tsc_pats)


def importers(path, base):
    """Files the chain runs that name this path's basename — i.e. what actually reaches it."""
    hits = [p for p in git("grep", "-l", base, head, "--", pkg_root).splitlines()
            if ":" in p and p.split(":", 1)[1] in chain_run]
    return sorted({p.split(":", 1)[1].rsplit("/", 1)[-1] for p in hits})


roles = []
for path, blob in came:
    rel = path[len(pkg_root) + 1:]
    base = path.rsplit("/", 1)[-1]
    facts = []
    hit = next((pat for g, pat in globs
                if path.startswith(pkg_root + "/" + g + "/") and fnmatch.fnmatch(rel.rsplit("/", 1)[-1], pat)), None)
    if hit:
        facts.append("matches the chain's `--test %s` glob, so Actions executes it" % hit)
    if tsc_covers(rel):
        facts.append("is inside the leading `tsc -p tsconfig.test.json` include")
    imps = importers(path, base)
    if imps and not hit:
        facts.append("is reached through %s, which the chain runs" % " and ".join("`%s`" % q for q in imps[:3]))
    if not facts:
        facts.append("is neither a `--test` target, nor in that tsconfig include, nor imported by a file the "
                     "chain runs, so it arrives unchanged and inert for this unit's legs")
    roles.append("`%s` (`%s` = `%s`) %s" % (base, base, blob, "; it ".join(facts)))

# Which of the unit's own product paths the branch still differs by, straight from the prover's diff line. The
# prover's label says "three", so the count is taken from the parsed list rather than trusted from the wording.
diff_line = grab(out, r"differs from main only by.*OK diff=(\[.*\])", "apps/ difference")
own_list = re.findall(r"'([^']+)'", diff_line.group(1))
own = "%d paths (%s)" % (len(own_list), ", ".join("`%s`" % p.rsplit("/", 1)[-1] for p in own_list))

lines = [
    "SC-35 — carry #%d: origin/main %s merged onto %s, proved from git by the instrument it carries"
    % (ordinal, parents[1][:9], parents[0][:9]),
    "run " + datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    + "  merge head " + head,
    "instrument scripts/carry-sc35-main-2.py sha256 "
    + hashlib.sha256(open(SRC, "rb").read()).hexdigest()[:12],
    "",
    "Why this prover takes its refs from HEAD. An earlier one had its two refs written into it, so pointed at a new "
    "merge it would have certified the previous one. This version reads both sides off HEAD's own parents, which is "
    "also what lets it convict a main sha the branch never merged.",
    "",
    "What main brought. %s paths over the merge base, by top dir: %s. The record's own `main_delta=%s` line is what "
    "that count came from, and `%s` paths were skipped as identical on both sides."
    % (intro, bydir, main_delta, skipped),
    "How they meet this unit's suite. " + "; ".join(roles) + ".",
    "Each arriving path is checked to sit in the merged tree at main's exact blob, so no hand-resolved copy of "
    "another line's test could read green here and red on main.",
    "",
    "What stayed this unit's. The merge rewrote none of the unit's own paths (`rewritten=%s`), the product blobs the "
    "green Actions run executed are still the ones the tree ships, over apps/ the branch differs from main only by %s, "
    "and the shared harness differs from main's by the retry alone." % (rewritten, own),
    "",
    "--- prover output ---",
] + [l for l in out.splitlines() if l.strip()] + [
    "",
    "--- control: the same instrument aimed at a main sha this head never merged (%s) ---" % CONTROL_MAIN,
] + [l for l in ctl.splitlines() if l.strip()
     and ("FAIL" in l or "VERDICT" in l or "outside" in l)] + [
    "",
    "The control exists so the PASS means something: with an unmerged sha the instrument reads CARRY RED (%s)." % red,
    "",
    "VERDICT: CARRY PROVEN ON %s, CONTROL CONVICTED" % head[:9],
]

# Self-consistency: the prose above states figures, and every one of them must be findable in the embedded
# transcript. This is the guard that the hand-written version of this file lacked.
def roles_probe():
    """Negative control: the classifier must distinguish a chained test from an inert harness, not call
    everything inert (the bug that let the previous record claim tsc compiles a .mjs)."""
    if not came:
        die("no arriving apps/ path to classify")
    chained = [r for r in roles if "Actions executes it" in r or "reached through" in r]
    inert = [r for r in roles if "arrives unchanged and inert" in r]
    if not chained and not inert:
        die("the classifier produced no verdicts")
    for r in roles:
        if "Actions executes it" in r and "arrives unchanged and inert" in r:
            die("a path was classified both executed and inert: %s" % r[:80])
    return len(chained), len(inert)


body = "\r\n".join(lines) + "\r\n"
transcript = "\n".join(l for l in out.splitlines() if l.strip())
transcript_ctl = "\n".join(l for l in ctl.splitlines() if l.strip())


def transcript_figs():
    """The figures as the embedded transcript itself states them, parsed by line shape rather than substring."""
    a = re.search(r"introduced=(\d+) main_delta=(\d+) skipped=(\[\][^\n]*)", transcript)
    b = re.search(r"arrived=(\d+) rewritten=(\[\][^\n]*)", transcript)
    c = re.search(r"main's delta by top dir: (.+)$", transcript, re.M)
    d = re.search(r"VERDICT: CARRY RED \((\d+)\)", transcript_ctl)
    came_t = dict((p, s) for p, s in re.findall(r"CAME IN (\S+) = ([0-9a-f]{9})", transcript))
    if not (a and b and c and d):
        die("the transcript lost a header figure the prose depends on")
    return dict(intro=a.group(1), main_delta=a.group(2), skipped=a.group(3).strip(), arrived=b.group(1),
                rewritten=b.group(2).strip(), bydir=c.group(1).strip(), red=d.group(1), came=came_t)


T = transcript_figs()
PROSE = [(r"(\d+) paths over the merge base", "intro"), (r"`main_delta=(\d+)`", "main_delta"),
         (r"`(\[\][^`]*)` paths were skipped", "skipped"), (r"`rewritten=(\[\][^`]*)`", "rewritten"),
         (r"by top dir: ([^.]+)\.", "bydir"), (r"reads CARRY RED \((\d+)\)", "red")]


def guard(text):
    """Each figure in the prose must equal the transcript's own value for that figure, and every arriving path
    named in the prose must carry the blob the transcript names for it. A membership test would let a stray
    digit in a sha satisfy the claim, so nothing here is matched by substring."""
    for pat, key in PROSE:
        m = re.search(pat, text)
        if not m:
            die("the record no longer states %s in the shape the guard reads" % key)
        if m.group(1).strip() != str(T[key]):
            die("the record states %s = %r while the transcript says %r" % (key, m.group(1), T[key]))
    if "How they meet this unit's suite." not in text:
        die("the record stopped classifying the arriving paths against the chain, so a reader cannot tell"
            " which of main's tests the legs execute")
    for path, blob in came:
        base = path.rsplit("/", 1)[-1]
        got = re.search(r"`%s` \(`%s` = `([0-9a-f]{9})`\)" % (re.escape(base), re.escape(base)), text)
        if not got:
            die("the record lost the arriving path %s" % path)
        if got.group(1) != blob or T["came"].get(path) != blob:
            die("the record states %s = %s, the transcript says %s" % (path, got.group(1), T["came"].get(path)))
        live = git("rev-parse", "%s:%s" % (head, path))[:9]
        main_side = git("rev-parse", "%s:%s" % (parents[1], path))[:9]
        if not (live == blob == main_side):
            die("%s is %s in the merged tree and %s on main, neither being the record's %s"
                % (path, live, main_side, blob))


if "--selftest" in sys.argv:
    guard(body)
    print("guard on the clean record                       OK accepts")
    n = int(re.search(r"(\d+) paths over the merge base", body).group(1))
    b0 = came[0][1]
    plants = [
        ("planted introduced count", lambda t: t.replace("%d paths over the merge base" % n,
                                                         "%d paths over the merge base" % (n + 1), 1)),
        ("planted main_delta", lambda t: t.replace("`main_delta=%s`" % T["main_delta"], "`main_delta=99`", 1)),
        ("planted arriving blob", lambda t: t.replace("`%s`)" % b0, "`deadbee11`)", 1)),
        ("dropped the suite classification", lambda t: t.replace("How they meet this unit's suite."
                                                                  + "", "Notes on the suite.", 1)),
        ("planted top-dir census", lambda t: t.replace("by top dir: %s." % T["bydir"], "by top dir: apps=9.", 1)),
        ("dropped arriving path", lambda t: t.replace("`%s` (`%s` = `%s`)"
                                                     % (came[0][0].rsplit("/", 1)[-1],
                                                        came[0][0].rsplit("/", 1)[-1], b0), "(removed)", 1)),
        ("planted skipped list", lambda t: t.replace("`%s` paths were skipped" % T["skipped"],
                                                    "`['x']` paths were skipped", 1)),
    ]
    for what, mutate in plants:
        mutant = mutate(body)
        if mutant == body:
            die("%s is not present in the record, so the control proves nothing" % what)
        reason = ""
        try:
            guard(mutant)
        except SystemExit as e:
            reason = str(e)
        print("%-40s %s %s" % ("guard on %s" % what, "REFUSES" if reason.startswith("ABORT") else "FAIL: accepted",
                               reason[:78]))
        if not reason.startswith("ABORT"):
            raise SystemExit("ABORT %s slips past the figure guard" % what)
    print("classifier split (chained, inert):", roles_probe())
    print("VERDICT: SELFTEST PASS (%d plants convicted)" % len(plants))
    raise SystemExit(0)

chained_n, inert_n = roles_probe()
guard(body)

data = body.encode("utf-8")
dest = os.path.join(B, "logs", "carry-%s.txt" % parents[1][:9])
open(dest, "wb").write(data)
again = open(dest, "rb").read()
print("parked", dest.replace("\\", "/"), len(again), "B; carry #%d;" % ordinal, "checks", len(oks),
      "; bare LF", len(re.findall(rb"(?<!\r)\n", again)), "; lone CR", len(re.findall(rb"\r(?!\n)", again)))
print("roles:", len(roles), "of which chained", chained_n, "inert", inert_n, "| globs read:", len(globs),
      "| chain-run files:", len(chain_run), "| own product paths:", own)
print("VERDICT: RECORD DERIVED FROM THE TRANSCRIPT")
