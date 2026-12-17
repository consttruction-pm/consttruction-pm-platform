"""SC-33 — regenerate the two body paragraphs that age, with nothing hardcoded about the measured head or about how main arrived.

`patch-pr-body-19.py` and `patch-pr-body-20.py` each pinned a literal (`MEASURED = "b06f2087a"`, a 170-path carry). Both were true
the hour they ran, and main has been carried in again since, so their own guards correctly refused to publish a stale sentence.
This version removes the literals and, unlike its predecessors, writes text that its own anchor still matches — the paragraph it
emits begins "The static half ran on" and ends "make the arm pass.", which is what the splice searches for. That is the bug class
that made 19 non-idempotent: it anchored on a heading its own output renamed.

Measurements, all re-derived from git on every run:

* the measured head comes from the unit's own `logs/static-gates-<sha>.txt` records. A file qualifies only if the sha in its name
  is an ancestor of HEAD, its provenance line repeats that sha, it reads 39 OK / 0 FAIL, and it carries a passing verdict. The
  winner is the qualifying record whose *commit* is newest — never mtime, because an annotated log is the newest file and the
  oldest run.
* main's arrival is attributed to the merge commits themselves: for each carry the paths it introduced must be a subset of what
  main's side owned since the merge base, and the merge's tree must equal `git merge-tree --write-tree`'s prediction. Anything
  not proven to have arrived that way must live in this unit's evidence folder, or the script aborts.

Run: py -X utf8 patch-pr-body-21.py            # rewrites pr-body-live.md in place, printing both new paragraphs
     py -X utf8 patch-pr-body-21.py --check    # measure only; exits 1 if the file no longer says what git says
"""
import datetime
import hashlib
import pathlib
import re
import subprocess
import sys

WT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
UNIT_DIR = "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/"
BRANCH = "line2/sc33-merge-warning-surface-2026-12-16"
UNIT_COMMIT = "7326d33dd"
CHECK = "--check" in sys.argv
START_MARK = "The static half ran on"
END_MARK = "make the arm pass."
PARK = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")


def _body_path():
    """The description lives parked, not in the checkout, so a committed instrument can be run from anywhere without ever
    putting a draft PR body next to the product sources."""
    if "--body" in sys.argv:
        p = pathlib.Path(sys.argv[sys.argv.index("--body") + 1]).resolve()
    else:
        here = pathlib.Path(__file__).resolve().parent
        p = next((d / "pr-body-live.md") for d in (here, PARK) if (d / "pr-body-live.md").is_file())
    try:
        if p.relative_to(WT):
            raise SystemExit("ABORT: refusing to write the body inside the checkout (%s)" % p)
    except ValueError:
        pass
    if not p.is_file():
        raise SystemExit("ABORT: no pr-body-live.md at %s" % p)
    return p


P = _body_path()


def git(*a):
    r = subprocess.run(["git", "-C", str(WT)] + list(a), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(a), (r.stderr or "").strip()[:200]))
    return r.stdout.strip()


def paths(*a):
    return sorted({l.strip() for l in git(*a).split("\n") if l.strip()})


def pl(n, word, plural=None):
    return "%d %s" % (n, word if n == 1 else (plural or word + "s"))


def first_parent(rng):
    """[(sha, [parents])] newest-last reversed order as git prints it."""
    out = []
    for line in git("log", "--first-parent", "--format=%h %p", rng).split("\n"):
        if line.strip():
            f = line.split()
            out.append((f[0], f[1:]))
    return out


def prove_carry(sha):
    """A merge counts as main's arrival only if it introduced nothing main did not own and its tree is the prediction."""
    introduced = set(paths("diff", "--name-only", "%s^1" % sha, sha))
    mb = git("merge-base", "%s^1" % sha, "%s^2" % sha)
    from_main = set(paths("diff", "--name-only", mb, "%s^2" % sha))
    tree = git("rev-parse", "%s^{tree}" % sha)
    pred = git("merge-tree", "--write-tree", "%s^1" % sha, "%s^2" % sha).splitlines()[0]
    if not introduced <= from_main:
        raise SystemExit("ABORT: the carry %s introduced paths main did not own: %s"
                         % (sha, sorted(introduced - from_main)[:4]))
    if tree != pred:
        raise SystemExit("ABORT: %s's tree %s is not the merge-tree prediction %s" % (sha, tree[:9], pred[:9]))
    return {"sha": sha, "n": len(introduced), "main": git("rev-parse", "--short", "%s^2" % sha),
            "subject": git("show", "-s", "--format=%s", sha)}


tip = git("rev-parse", "HEAD")
tip_short = tip[:9]
remote = git("rev-parse", "origin/%s" % BRANCH)
main_tip = git("rev-parse", "--short", "origin/main")
lacks_main = int(git("rev-list", "--count", "HEAD..origin/main"))

# --- the measured head, from the branch's own records --------------------------------
LOGS = WT / UNIT_DIR / "logs"
cands, corrobs = [], []
for f in sorted(LOGS.glob("static-gates-*.txt")):
    sha = f.stem.split("-", 2)[-1]
    if not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        continue
    if subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", sha, tip]).returncode:
        print("  skip %s: its head is not an ancestor of the tip" % f.name)
        continue
    raw = f.read_text(encoding="utf-8", errors="replace")
    ok = len(re.findall(r"(?<![A-Za-z])OK(?![A-Za-z])", raw))
    fail = len(re.findall(r"(?<![A-Za-z])FAIL(?![A-Za-z])", raw))
    claim = re.search(r"recorded on the worktree at ([0-9a-f]{7,40})", raw)
    cen = re.search(r"working tree rows (\d+) files (\d+) \{([^}]*)\} blind (\d+)", raw)
    why = []
    if not cen:
        why.append("no census line")
    if "VERDICT: SC33 STATIC GATES PASS" not in raw:
        why.append("no passing verdict")
    if fail or ok != 39:
        why.append("%d OK / %d FAIL" % (ok, fail))
    if why:
        print("  skip %s: %s" % (f.name, "; ".join(why)))
        continue
    # A record parked before the provenance-header convention still proves the numbers repeated; it just cannot be the head
    # this branch names, because nothing inside it says which tree it ran on.
    entry = (int(git("show", "-s", "--format=%ct", sha)), sha, f, cen, ok)
    if claim and claim.group(1) == sha:
        cands.append(entry)
    elif claim:
        print("  cite %s: its provenance line names %s, not its own head" % (f.name, claim.group(1)))
    else:
        corrobs.append(entry)
        print("  cite %s: no provenance header, so it corroborates numbers only and cannot name a head" % f.name)
if not cands:
    raise SystemExit("ABORT: no static-gates record in the branch qualifies, so there is no measured head to name")
cands.sort()
_measured_ct, measured, mfile, mcen, mok = cands[-1]
prev_hed = len(cands) > 1
prev = None
if prev_hed:
    prev = cands[-2]
else:
    corrobs.sort()
    if corrobs and not subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor",
                                       corrobs[-1][1], measured]).returncode:
        prev = corrobs[-1]
print("measured head %s from %s (%d OK, 0 FAIL, census rows %s blind %s)%s"
      % (measured, mfile.name, mok, mcen.group(1), mcen.group(4),
         "" if not prev else ", %s against %s" % ("compared" if prev_hed else "corroborated", prev[1]))
      )

# --- what sits above the measured head ----------------------------------------------
above = first_parent("%s..HEAD" % measured)
above_shas = [s for s, _p in above]
above_paths = paths("diff", "--name-only", "%s..HEAD" % measured)
own_paths, merges_above = [], []
for sha, parents in above:
    if len(parents) < 2:
        own_paths += paths("show", "--name-only", "--format=", sha)
        continue
    merges_above.append(prove_carry(sha))
own_paths = sorted(set(own_paths))
strays = [x for x in own_paths if not x.startswith(UNIT_DIR)]
nondocs_above = [x for x in above_paths if not x.startswith("docs/")]

# --- main's arrivals, over the whole span after the unit commit ---------------------
after = first_parent("%s..HEAD" % UNIT_COMMIT)
shas_after = [s for s, _p in after]
carries = [prove_carry(s) for s, p in after if len(p) >= 2]
diff_after = paths("diff", "--name-only", "%s..HEAD" % UNIT_COMMIT)
carried_paths = set()
for c in carries:
    carried_paths |= set(paths("diff", "--name-only", "%s^1" % c["sha"], c["sha"]))
carried_total = sum(c["n"] for c in carries)
owned_after = sorted(set(diff_after) - carried_paths)
unit_nondocs = [x for x in paths("diff", "--name-only", "%s^" % UNIT_COMMIT, UNIT_COMMIT) if not x.startswith("docs/")]

# the two runs 19 and 20 each asserted one thing this one must too: the prior record's delta is documentation only
prev_clause = ""
if prev:
    pp = paths("diff", "--name-only", prev[1], measured)
    pn = [x for x in pp if not x.startswith("docs/")]
    if pn:
        raise SystemExit("ABORT: %d non-docs paths sit between the two static runs: %s" % (len(pn), pn[:4]))
    same = prev[3].group(0) == mcen.group(0)
    if not same:
        raise SystemExit("ABORT: the two static records disagree (%s vs %s), so neither sentence can be written"
                         % (prev[3].group(0)[:60], mcen.group(0)[:60]))
    prev_clause = (" The earlier run on `%s` reads the identical 39 / 0 and the identical census line, and the %s between that "
                   "run and this one are all under `docs/`, so documenting a run cannot change it%s."
                   % (prev[1], pl(len(pp), "path"),
                      "" if prev_hed else "; that record predates the provenance-header convention, so it is cited for its "
                                          "numbers only and never as the head this branch names"))

problems = []
if remote != tip:
    problems.append("origin carries %s, not the tip %s" % (remote[:9], tip[:9]))
if lacks_main:
    problems.append("main is %d commits above this head, so no gate result here describes the merged tree" % lacks_main)
if strays:
    problems.append("%d paths above the measured head are not evidence: %s" % (len(strays), strays[:4]))
if nondocs_above:
    problems.append("%d non-docs paths moved above the measured head: %s" % (len(nondocs_above), nondocs_above[:4]))
if not carries:
    problems.append("no merge after the unit commit carries main, so the combined-tree claim is unsupported")
if any(not x.startswith(UNIT_DIR) for x in owned_after):
    problems.append("%d owned paths are outside the unit folder: %s"
                    % (len([x for x in owned_after if not x.startswith(UNIT_DIR)]),
                       [x for x in owned_after if not x.startswith(UNIT_DIR)][:4]))
if len(carried_paths) + len(owned_after) < len(set(diff_after)):
    problems.append("the partition of %s..HEAD is not exhaustive: %d paths in the diff, %d carried + %d owned accounted for"
                    % (UNIT_COMMIT, len(set(diff_after)), len(carried_paths & set(diff_after)), len(owned_after)))
if problems:
    print("ABORT: %s" % problems)
    sys.exit(1)

agree = dict(re.findall(r"'([A-Z-]+)': (\d+)", mcen.group(3)))
carries.sort(key=lambda c: int(git("show", "-s", "--format=%ct", c["sha"])))
newest_carry = carries[-1]
above_carry = int(git("rev-list", "--count", "--first-parent", "%s..%s" % (newest_carry["sha"], measured)))
above_unit = int(git("rev-list", "--count", "--first-parent", "%s..%s" % (UNIT_COMMIT, measured)))
per_carry = {c["sha"]: set(paths("diff", "--name-only", "%s^1" % c["sha"], c["sha"])) for c in carries}
seen = {}
for s in per_carry.values():
    for x in s:
        seen[x] = seen.get(x, 0) + 1
dupes = sorted(x for x, k in seen.items() if k > 1)
carried_in_diff = sorted(set(seen) & set(diff_after))
carry_named = ", ".join("`%s` (%d paths from main's `%s`)" % (c["sha"], c["n"], c["main"]) for c in carries)
if len(carried_in_diff) + len(owned_after) != len(set(diff_after)):
    raise SystemExit("ABORT: %s..HEAD does not partition: %d carried + %d owned against %d in the diff (leftover %s)"
                     % (UNIT_COMMIT, len(carried_in_diff), len(owned_after), len(set(diff_after)),
                        sorted(set(diff_after) - carried_paths - set(owned_after))[:4]))

gates_head = "## Gates on `%s`, the head this branch proposes, and what sits above it" % measured
gates = (
    "%s `%s` — %s above the carry `%s`, which brings main's `%s` in with %s and a tree equal to what "
    "`git merge-tree --write-tree` predicts, and %s above the unit commit on this branch's own first-parent line. So the "
    "combined tree is a fact rather than a plan: `origin/main` is %s ahead of this head, and none of the paths that carry "
    "introduced belongs to this unit. The run is parked as `logs/%s`: %d legs OK, 0 fail, census rows %s / files %s / "
    "`AGREE` %s / `ANCHOR-AGREE` %s / blind %s.%s Everything between `%s` and the tip (`%s` as `origin/%s` carries it now) is "
    "documentation — %s and %s, every path under this unit's evidence folder and not one of them a product file, so `%s`'s "
    "gate result is still the result of the tree this PR merges. This paragraph and the commit list below are written by "
    "`scripts/patch-pr-body-21.py` and `scripts/refresh-2487-body.py`, which read the branch's own `logs/static-gates-*.txt` "
    "records and re-run `scripts/count-leg-floors.py` and `scripts/ci-census-sc33.py`, so a number that has aged aborts the "
    "regeneration instead of being republished. What waits for a RAM window is the heavy half — "
    "pytest, the client suites, `npm run typecheck` — plus the S15 witness, and they run against whatever head is pushed when "
    "the window opens: `arm-sc33.ps1` takes that SHA as a mandatory `$Pin` instead of a constant, because a pinned head goes "
    "stale the moment main is carried in, and a stale pin either aborts a good window or gets deleted to %s"
    % (START_MARK, measured, pl(above_carry, "commit"), newest_carry["sha"], newest_carry["main"],
       pl(newest_carry["n"], "of main's own path", "of main's own paths"), pl(above_unit, "commit"),
       "0 commits" if not lacks_main else pl(lacks_main, "commit"), mfile.name, mok, mcen.group(1), mcen.group(2),
       agree.get("AGREE", "?"), agree.get("ANCHOR-AGREE", "?"), mcen.group(4), prev_clause, measured, tip_short, BRANCH,
       pl(len(above_shas), "commit"), pl(len(above_paths), "path"), measured, END_MARK))

join_and = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
dup_clause = ("" if not dupes else
              " (%d file%s land%s in more than one merge, so main's share is the union of %s rather than the sum of the two "
              "merge counts, %d)"
              % (len(dupes), "" if len(dupes) == 1 else "s", "s" if len(dupes) == 1 else "",
                 pl(len(carried_in_diff), "path"), carried_total))
list_body = ("The %s after the unit commit `%s` — %s — move nothing but evidence once main's %s are counted for what they "
             "are: `git diff --name-only %s..HEAD` reports %s, of which %s are main's own files arriving through %s%s, and "
             "the remaining %s all sit under `%s`. This unit's %s outside `docs/` are the commit `%s` itself, so no product "
             "path above it belongs to this branch. That is the form this record has to take, since a log that documents a run "
             "can only be committed after it."
             % (pl(len(shas_after), "first-parent commit"), UNIT_COMMIT, ", ".join("`%s`" % s for s in shas_after),
                pl(len(carries), "arrival"), UNIT_COMMIT, pl(len(set(diff_after)), "path"),
                pl(len(carried_in_diff), "path"), join_and(["`%s` (main's `%s`, %s)" % (c["sha"], c["main"], pl(c["n"], "path")) for c in carries]),
                dup_clause, pl(len(owned_after), "path"),
                UNIT_DIR.rstrip("/"), pl(len(unit_nondocs), "path"), UNIT_COMMIT))


def wrap(body, width=118):
    out, cur = [], ""
    for tok in body.split(" "):
        if len(cur) + len(tok) + 1 > width and cur:
            out.append(cur)
            cur = tok
        else:
            cur = (cur + " " + tok).strip()
    if cur:
        out.append(cur)
    return "\n".join(out)


# the emitted text must still answer the anchors this script searches for, or the next run is blind
for name, para in (("gates", wrap(gates)), ("commit list", wrap(list_body))):
    want = START_MARK if name == "gates" else re.compile(r"The \d+ first-parent commits? after the unit")
    if name == "gates" and not para.startswith(want):
        raise SystemExit("ABORT: the generated %s does not start with its own anchor" % name)
    if name != "gates" and not want.match(para):
        raise SystemExit("ABORT: the generated %s does not start with its own anchor" % name)
    if name == "gates" and not para.rstrip().endswith(END_MARK.rstrip()):
        raise SystemExit("ABORT: the generated gates paragraph does not end with its own anchor")

txt = P.read_text(encoding="utf-8")
heads_before = len(re.findall(r"^#{1,3} ", txt, re.M))
old_head_claim = re.search(r"^## Gates on (?:the carried head )?\(`([0-9a-f]{7,40})`\)", txt, re.M)
predecessor = old_head_claim.group(1) if old_head_claim else None
if predecessor and predecessor != measured:
    if subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", predecessor, measured]).returncode:
        raise SystemExit("ABORT: the body names %s as the measured head but the branch's own records now read %s, which does "
                         "not descend from it — the record set is inconsistent, not merely aged" % (predecessor, measured))
h0 = re.search(r"^## Gates on[^\n]*$", txt, re.M)
if not h0:
    raise SystemExit("ABORT: the gates heading is not where this instrument expects it")
txt = txt[:h0.start()] + gates_head + "\n" + txt[h0.end() + 1:]
m1 = re.search(re.escape(START_MARK) + r".*?" + re.escape(END_MARK), txt, re.S)
if not m1:
    raise SystemExit("ABORT: the gates paragraph no longer matches its anchor")
txt = txt[:m1.start()] + wrap(gates) + txt[m1.end():]
m2 = re.search(r"The \d+ first-parent commits? after the unit.*?committed after it\.", txt, re.S)
if not m2:
    raise SystemExit("ABORT: the commit-list paragraph no longer matches its anchor")
txt = txt[:m2.start()] + wrap(list_body) + txt[m2.end():]
if len(re.findall(r"^#{1,3} ", txt, re.M)) != heads_before:
    raise SystemExit("ABORT: a heading was lost — this splice replaces prose only")
if txt.count("first-parent commits after the unit") != 1:
    raise SystemExit("ABORT: the splice left more than one copy of the commit-list paragraph")
for lit in (measured, tip_short, str(len(above_shas)), mcen.group(1), mcen.group(4), str(len(carried_in_diff)),
            str(len(owned_after)), str(len(set(diff_after)))):
    if lit not in txt:
        raise SystemExit("ABORT: the regenerated body does not actually contain the number %r it measured" % lit)
# The previous instrument's head may survive only where a survival is a fact: a gate-table row that records what that run
# measured, the CI sentence that names the parked log it wrote, or the commit list that enumerates every first-parent commit
# above the unit (the superseded head is one of them). Anywhere else, an aged head would read as a present claim.
list_span = re.search(r"The \d+ first-parent commits after the unit.*?committed after it\.", txt, re.S)
outside = txt[:list_span.start()] + txt[list_span.end():] if list_span else txt
survivors = []
for ln in outside.split("\n"):
    if predecessor and predecessor in ln and not (ln.startswith("|") or "parked" in ln
                                                  or "ci-census-sc33.py" in ln):
        survivors.append(ln[:90])
kept = [ln[:70] for ln in outside.split("\n")
        if predecessor and predecessor in ln and (ln.startswith("|") or "parked" in ln or "ci-census-sc33.py" in ln)]
for k in kept:
    print("  exempt %s…" % k)
if survivors:
    raise SystemExit("ABORT: the superseded head %s still speaks in the present tense: %s" % (predecessor, survivors[:3]))
for stale in ("## Gates on the carried head", "The branch now sits at", "the head that carries main into this branch",
              "are main's own arrival through the carry"):
    if stale in txt:
        raise SystemExit("ABORT: the aged sentence %r survived the rewrite" % stale)
print("superseded head %s survives only in %d citation line(s): gate-table rows and parked-log references"
      % (predecessor, len(kept)))
b = txt.encode("utf-8")
if b"\r" in b:
    raise SystemExit("ABORT: carriage returns introduced")
sha_now = hashlib.sha256(b).hexdigest()
if CHECK:
    was = P.read_bytes()
    print("check mode: body sha256 %s (%d B); on disk %s — identical means the paragraph already says what git says"
          % (sha_now[:16], len(b), hashlib.sha256(was).hexdigest()[:16]))
    sys.exit(0 if was == b else 1)
p_before = P.read_bytes()
P.write_bytes(b)
back = P.read_bytes()
if hashlib.sha256(back).hexdigest() != sha_now:
    raise SystemExit("ABORT: the file does not read back byte-identical")
print("body %d -> %d B | CR %d | headings %d | sha256 %s | run %s | tip %s measured %s carries %s"
      % (len(p_before), len(back), back.count(b"\r"), len(re.findall(r"^#{1,3} ", txt, re.M)), sha_now[:16],
         datetime.datetime.now(datetime.timezone.utc).strftime("%H:%MZ"), tip_short, measured,
         ",".join(c["sha"] for c in carries)))
print("--- gates paragraph ---\n%s\n\n%s\n\n--- commit list ---\n%s" % (gates_head, wrap(gates), wrap(list_body)))
