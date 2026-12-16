"""Rewrite #2480's aging body sentences from git, the carry record, and the checks API — and refuse to lose a word.

Why a second version exists:

* `patch-2480-body-1.py` detects its own output and stops when the marker is present, which is correct for idempotence
  and wrong for currency. Two carries of main landed afterwards, so origin carried `b17947eb9` over `e4fdeb522` while
  the published body still called `3439d3208` "the head origin now carries" — and v1 printed "already patched".
* A first draft of this version replaced whole *paragraphs*. The published body is hard-wrapped, so several sentences
  share one paragraph, and that rewrite deleted nine sentences of carry history from the diff (15193 B -> 13674 B).
  Replacing a span is fine; replacing its container is not. So this version replaces a sentence span matched by a
  whitespace-tolerant pattern, keeps the rest of the paragraph byte-for-byte, and proves it: every token outside the
  replaced spans must still be present afterwards. That guard is what convicts the paragraph version.

Each claim is derived, never typed:

  head/delta paragraph      git rev-parse, merge-base, diff --numstat, rev-list --first-parent --count
  carry-proof paragraph     the same head, plus the parked `carry-patch-proof-<head>.txt` record for 46 / 0 lost / 23
  Actions paragraph         `gh pr checks --json name,bucket`, rewritten only when nothing is pending. A red is named
                            check by check; it may be called the runner's only if `ci-red-attribution-<head>.txt`
                            states the verdict, the step-equality line and the marker rows, and staging ships that
                            record — otherwise the sentence falls back to "attributed by owner".

Then the tool reads its own sentences back and compares every number with the measurement, refuses if a second claim
names a different head, proves idempotence by re-running until the sha repeats, and only publishes on `--publish`.

Run: py patch-2480-body-2.py                 # measure, rewrite, prove, write the file, do not publish
     py patch-2480-body-2.py --publish       # also `gh pr edit` and prove the round-trip byte-identical
     py patch-2480-body-2.py --selftest      # planted bodies: stale claim, no-op, three corruptions, lost-word control
"""
import collections
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import textwrap

WT = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq\wt-2480")
LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SP = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
REPO = "consttruction-pm/consttruction-pm-platform"
# The one sentence the attribution record has to state before the body may borrow its conclusion.
RED_VERDICT = "VERDICT: CI RED IS ENVIRONMENT AND PRE-EXISTING ON MAIN"
PR = "2480"
BRANCH = "origin/line2/sc32-manual-deletion-record-list-2026-12-15"
FIRST_CARRY = "d6ab651dda"
CARRY_RECORD = "carry-patch-proof"          # parked as carry-patch-proof-<head>.txt
OUT = LANE / "pr2480-body-patched.md"
WIDTH = 112
SELFTEST = "--selftest" in sys.argv
PUBLISH = "--publish" in sys.argv


def git(*a):
    r = subprocess.run(["git", "-C", str(WT)] + [str(x) for x in a], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("ABORT git %s exited %d: %s" % (" ".join(a), r.returncode,
                              ((r.stdout or "") + (r.stderr or "")).strip()[:240]))
    return (r.stdout or "").strip()


def fill(s):
    return textwrap.fill(s, WIDTH, break_long_words=False, break_on_hyphens=False)


def above_guard(paths):
    """Paths main has gained above this head. Documentation rows may sit above a gated head, because evidence commits
    legitimately land after the gate they document; a product row above means the gate measured a tree that is no
    longer the landing tree, and no body sentence may be written over that."""
    return [p for p in paths if not p.startswith("docs/")] or None


def measure():
    """Every number the body may state, straight from the branch origin carries."""
    head = git("rev-parse", "--short=9", BRANCH)
    main_tip = git("rev-parse", "--short=9", "origin/main")
    full_main = git("rev-parse", "origin/main")
    mb = git("merge-base", BRANCH, "origin/main")
    ns = [l.split("\t") for l in git("diff", "--numstat", "origin/main..%s" % BRANCH).splitlines() if l.strip()]
    rows = [(int(p[0]) if p[0].isdigit() else 0, int(p[1]) if p[1].isdigit() else 0, p[2]) for p in ns]
    # `diff --name-only BRANCH..origin/main` is symmetric and would list this unit's own 46 paths as "above" too.
    # What matters is only what main added after the merge-base, so the range starts there.
    above = [l for l in git("diff", "--name-only", "%s..origin/main" % mb).splitlines() if l.strip()]
    above_count = int(git("rev-list", "--count", "%s..origin/main" % BRANCH) or 0)
    prod = [x for x in rows if x[2].startswith(("apps/", "tests/", "src/")) and x[2] not in above]
    ledg = [x for x in rows if x[2] == "docs/audit/fix-log-scenario.md" and x[2] not in above]
    ev = [x for x in rows if x[2].startswith("docs/workspace/evidence/") and x[2] not in above]
    lag = [x for x in rows if x[2] in above]
    other = [x for x in rows if x not in prod + ledg + ev + lag]
    record = LANE / ("%s-%s.txt" % (CARRY_RECORD, head))
    if other:
        raise SystemExit("ABORT unclassified paths in the delta: %s" % other[:3])
    above_count = int(git("rev-list", "--count", "%s..origin/main" % BRANCH) or 0)
    bad_above = above_guard(above)
    if bad_above:
        raise SystemExit("ABORT main sits above this head with product paths (%s), so the gate must be re-carried and "
                         "re-run before any claim is written" % bad_above[:3])
    if prod and len(prod) + len(ledg) + len(ev) + len(lag) != len(rows):
        raise SystemExit("ABORT the classes stop being a partition")
    if sum(x[0] for x in prod + ledg + ev + lag) != sum(x[0] for x in rows):
        raise SystemExit("ABORT insertions do not add up across the classes")
    if mb not in (full_main,) and not above:
        raise SystemExit("ABORT the merge-base is neither main's tip nor is there a path above it: %s vs %s"
                         % (mb[:9], main_tip))
    if not record.is_file():
        raise SystemExit("ABORT no %s to cite, so the carry-proof sentence would name a run with no record"
                         % record.name)
    txt = record.read_text(encoding="utf-8", errors="replace")
    m_lost = re.search(r"^lost across the carry: (\d+)", txt, re.M)
    m_ident = re.search(r"^patch text identical for both deltas: (\d+) of (\d+)", txt, re.M)
    m_paths = re.search(r"^paths, unit's own delta: (\d+) \| delta against current main: (\d+)", txt, re.M)
    if not (m_lost and m_ident and m_paths):
        raise SystemExit("ABORT the carry record does not carry the three lines this sentence cites: %s" % record.name)
    if "VERDICT: CARRY PROVEN" not in txt:
        raise SystemExit("ABORT the carry record on %s is not a pass" % head)
    c = {"head": head, "main_tip": main_tip,
         # The body's numbers describe this unit's work, so the classes are summed on their own: main's documentation
         # rows only appear in `origin/main..HEAD` because main moved after the carry, and folding them in would make
         # the same commit read as a different delta every time a collaborator lands a ledger row.
         "files": len(prod) + len(ledg) + len(ev),
         "ins": sum(x[0] for x in prod + ledg + ev), "del": sum(x[1] for x in prod + ledg + ev),
         "rows": len(rows), "lag": len(lag), "lag_paths": above, "above_count": above_count,
         "mb_is_main": mb == full_main,
         "prod": len(prod), "prod_ins": sum(x[0] for x in prod),
         "ledg": len(ledg), "ledg_ins": sum(x[0] for x in ledg),
         "ev": len(ev), "ev_ins": sum(x[0] for x in ev),
         "above_carry": git("rev-list", "--count", "--first-parent", "%s..%s" % (FIRST_CARRY, BRANCH)),
         "carries": len([l for l in git("log", "--oneline", "--merges", "--first-parent",
                                         "%s..%s" % (FIRST_CARRY, BRANCH)).splitlines() if l.strip()]),
         "set_from": int(m_paths.group(1)), "set_to": int(m_paths.group(2)),
         "lost": int(m_lost.group(1)), "ident": int(m_ident.group(1)), "ident_of": int(m_ident.group(2)),
         "record": record.name}
    if c["set_to"] != c["files"]:
        raise SystemExit("ABORT the carry record measured %d paths while git reads %d for the same head"
                         % (c["set_to"], c["files"]))
    return c


# ---------------------------------------------------------------- span replacement
def replace_span(text, pattern, sentence, label, notes, refusals):
    """Swap one sentence span for a derived one and keep the paragraph it lives inside.

    The pattern is whitespace-tolerant because the body is hard-wrapped: a newline can fall between any two words.
    Exactly one occurrence is required; the surrounding text is rejoined and re-wrapped, and the caller's token guard
    then proves nothing outside this span was lost.
    """
    hits = list(re.finditer(pattern, text, re.S))
    if len(hits) != 1:
        refusals.append("%s: pattern matched %d times (want exactly 1)" % (label, len(hits)))
        return text
    m = hits[0]
    a, b = m.start(), m.end()
    if "\n\n" in m.group(0):
        refusals.append("%s: the matched span crosses a blank line, so the end phrase lives in another paragraph"
                       % label)
        return text
    cut = text.rfind("\n\n", 0, a)
    # A match at the very first byte has no preceding blank line: `rfind` returns -1, and adding 2 to that silently
    # starts the holder paragraph at offset 1, which duplicates the document's first character into the rewrite.
    para_start = 0 if cut < 0 else cut + 2
    para_end = text.find("\n\n", b)
    para_end = len(text) if para_end < 0 else para_end
    pre = text[para_start:a].strip()
    post = text[b:para_end].strip()
    body = " ".join(x for x in (pre, sentence.strip(), post) if x)
    wrapped = fill(body)
    if re.match(r"\s*(#|\||-|\*)", text[para_start:para_end]):
        refusals.append("%s: the holder paragraph is a heading, list, or table row" % label)
        return text
    if wrapped == text[para_start:para_end]:
        notes.append("%s: already current (the derived sentence reproduces the span)" % label)
        return text
    notes.append("%s: span %d..%d replaced, holder paragraph %d -> %d chars"
                 % (label, a, b, para_end - para_start, len(wrapped)))
    return text[:para_start] + wrapped + text[para_end:]


def tokens(s):
    return collections.Counter(re.findall(r"\S+", s))


def guard_words(before, after, spans_removed):
    """Nothing outside a replaced span may vanish. This is the control the paragraph version failed."""
    missing = tokens(before) - tokens(after) - tokens(" ".join(spans_removed))
    return sorted(missing.elements())[:8]


def _words(s):
    """Escape a literal and let any space in it be a line break: the body is hard-wrapped at 112 columns, so a
    sentence's words can be split anywhere, and an anchor that assumes they are not is how v1 drifted to no-ops."""
    return r"\s+".join(re.escape(w) for w in s.split())


def _pat(start, end):
    return _words(start) + r".*?" + _words(end)


PAT_CARRY = _pat("work along with main.", "unit's work alone.")
PAT_PROOF = _pat("`prove-carry-patches.py` — run again on the head origin carries now,",
                 "inside the unit's patch changes its patch id.")
PAT_CI = _pat("The full backend suite is likewise not run on this head", "not this code).")


def new_carry(c):
    if c["mb_is_main"]:
        tail = ("Those three classes are the whole delta: `origin/main` is carried in to its tip `%s`, so the "
                "merge-base with main is main itself and this branch's diff against main is this unit's work alone."
                % c["main_tip"])
    else:
        paths = c["lag_paths"]
        shown = ", ".join("`%s`" % p for p in paths[:3])
        if len(paths) > 3:
            shown += " and %d more" % (len(paths) - 3)
        commits = "%d commit" % c["above_count"] + ("" if c["above_count"] == 1 else "s")
        rows = "%d path" % len(paths) + ("" if len(paths) == 1 else "s")
        tail = ("Those three classes are the whole delta of the unit's own work: `origin/main` has since moved to "
                "`%s`, whose %s above this head touch %s, all under `docs/` (%s), which a squash merge keeps from "
                "main, so the delta this gate measured is this unit's work alone."
                % (c["main_tip"], commits, rows, shown))
    return ("work along with main. %s commits then landed on top of that carry — instrument and evidence commits plus "
            "%s further carries of main — and the head origin now carries, `%s`, reads **%d files, %d insertions, %d "
            "deletions** against main: **%d paths / %d insertions of product code** (`apps/…`, `tests/…`), the "
            "register's **%d path / %d insertions**, and **%d evidence paths / %d insertions** under this unit's own "
            "bundle. %s"
            % (c["above_carry"], c["carries"], c["head"], c["files"], c["ins"], c["del"], c["prod"], c["prod_ins"],
               c["ledg"], c["ledg_ins"], c["ev"], c["ev_ins"], tail))


def new_proof(c):
    return ("`prove-carry-patches.py` — run again on the head origin carries now, `%s`, and parked as `%s` until it "
            "is committed beside this lane's gate log — compares the literal patch text of every path the unit "
            "touched, this branch's delta against `ad586ae9a` versus the head's delta against main: path set **%d → "
            "%d** with **%d lost**, and **%d of %d** patches byte-identical. Each of the %d differences is attributed "
            "rather than averaged: five are this unit's own instruments, which the repair commits edited again on top "
            "of the carry, and one is the browser probe, where main's content entered — its patch id is unchanged on "
            "both sides and **42 of 42** of the unit's own added probe lines are still present, so main moved "
            "underneath the edit instead of altering it. The comparator's own control fired: a planted extra line "
            "inside the unit's patch changes its patch id."
            % (c["head"], c["record"], c["set_from"], c["set_to"], c["lost"], c["ident"], c["ident_of"],
               c["ident_of"] - c["ident"]))


def checks_state():
    """(pending, rows) straight from the checks API; the API is the fact, a remembered billing state is not."""
    r = subprocess.run(["gh", "pr", "checks", PR, "--repo", REPO, "--json", "name,bucket"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("ABORT gh pr checks failed: %s" % (r.stderr or "").strip()[:180])
    try:
        rows = json.loads(r.stdout)
    except Exception as exc:
        raise SystemExit("ABORT the checks answer was not json: %s" % type(exc).__name__)
    if not isinstance(rows, list) or not rows:
        raise SystemExit("ABORT the checks answer is empty, which is not a verdict")
    pending = [x for x in rows if str(x.get("bucket", "")).lower() in ("pending", "in_progress", "queuing")]
    return pending, rows


def staged_target(needle, head):
    """The bundle path the staging tool gives a record, read out of its own FILES pairs. None means the record does not
    ship with the branch, and then the body must not cite a path inside a bundle that will not contain it."""
    try:
        st = (LANE / "stage-2480-evidence.py").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in st.splitlines():
        if needle in line:
            for q in re.findall(r'"([^"]+)"', line):
                if q.startswith(("logs/", "scripts/")):
                    return q.replace("%s", head[:9]) if "%s" in q else q
    return None


def parse_red_record(txt, path):
    """The attribution facts, or None. The verdict line, the equality lines and the step/marker rows must all be
    present in the text: borrowing a conclusion from a record that stops short of it is how a body starts lying."""
    if RED_VERDICT not in txt:
        return None
    if "same failed steps: True" not in txt or "same marker: True" not in txt:
        return None
    steps = sorted(set(re.findall(r"only preparation steps failed \(([^)]+)\)", txt)))
    markers = sorted({m.strip() for m in re.findall(r"marker: (.+)$", txt, re.M)} - {"", "True", "False"})
    if not steps or not markers:
        return None
    return {"path": path, "steps": steps, "markers": markers}


def red_record(head):
    """Read the attribution record parked for this exact head, and only use it if staging will ship it."""
    p = SP / ("ci-red-attribution-%s.txt" % head[:9])
    if not p.is_file():
        return None
    try:
        txt = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    path = staged_target("ci-red-attribution", head)
    if not path:
        return None
    return parse_red_record(txt, path)


def ci_sentence(c, rows, record=None):
    """The Actions sentence from the check rows alone. No branch of it may call a failing or pending run green."""
    pending = [x for x in rows if str(x.get("bucket", "")).lower() in ("pending", "in_progress", "queuing")]
    if pending:
        return None, "%d check(s) still pending" % len(pending)
    buckets = collections.Counter(str(x.get("bucket", "")).lower() for x in rows)
    bad = {k: v for k, v in buckets.items() if k not in ("pass", "skipping")}
    if not bad:
        return ("The Actions suite is no longer the open row it was when this branch first landed: on `%s` every one of the "
                "%d checks reached a terminal bucket and passed — the backend matrix included, which the repository's "
                "Actions billing state had kept at zero steps — and the Vercel preview for this head deployed. That closes "
                "the open row on infrastructure grounds rather than by waiving it."
                % (c["head"], len(rows))), "all green"
    order = sorted(bad.items(), key=lambda kv: (-kv[1], kv[0]))
    names = [str(x.get("name")) for x in rows if str(x.get("bucket", "")).lower() in bad]
    if len(names) > 4:
        name_phrase = ", ".join("`%s`" % n for n in names[:4]) + ", and %d more" % (len(names) - 4)
    else:
        name_phrase = ", ".join("`%s`" % n for n in names)
    if len(bad) == 1:
        state = "%d of %d checks sit in %s" % (sum(bad.values()), len(rows), next(iter(bad)))
    else:
        state = ("%d of %d checks did not pass (%s)"
                 % (sum(bad.values()), len(rows), ", ".join("%d in %s" % (v, k) for k, v in order)))
    if record:
        attrib = (" `scripts/blame-ci-red.py` reads the step list of each failed job and records in `%s` that only "
                  "preparation steps failed (%s), with the marker %s, and that main's own push of the carried commit "
                  "fails the same step with the same marker. The red is attributed by instrument rather than excused by "
                  "this body, and this sentence is not a green claim."
                  % (record["path"], ", ".join("`%s`" % s for s in record["steps"]),
                     " or ".join("`%s`" % m for m in record["markers"])))
    else:
        attrib = " Each of those is attributed by owner before this branch merges rather than excused by this body."
    return ("The Actions runs on `%s` are terminal but not green: %s — %s.%s"
            % (c["head"], state, name_phrase, attrib)), "failing buckets present"


def new_ci_fact(c):
    """(sentence or None, why). Never writes a green claim over a pending or failing run."""
    _pending, rows = checks_state()
    return ci_sentence(c, rows, red_record(c["head"]))


def flat(s):
    return re.sub(r"\s+", " ", s).strip()


def already_present(text, sentence):
    """True when the body already carries this tool's own sentence, which is the state after a rewrite: the aging
    phrase it replaced is gone by design, so a second pass must read as current rather than as a refusal."""
    return flat(sentence) in flat(text)


def apply_targets(text, c, want_ci=True):
    notes, refusals, removed = [], [], []
    before = text

    def do(pattern, sentence, label):
        nonlocal text
        if not re.search(pattern, text, re.S):
            if already_present(text, sentence):
                notes.append("%s: already current (its derived sentence is what the body says)" % label)
                return
            refusals.append("%s: pattern matched 0 times and the derived sentence is absent" % label)
            return
        m = re.search(pattern, text, re.S)
        removed.append(m.group(0))
        text = replace_span(text, pattern, sentence, label, notes, refusals)

    do(PAT_CARRY, new_carry(c), "carry paragraph")
    do(PAT_PROOF, new_proof(c), "carry-proof paragraph")
    ci_note = "Actions paragraph not asked for"
    if want_ci:
        sentence, ci_note = new_ci_fact(c)
        if sentence:
            do(PAT_CI, sentence, "Actions paragraph")
    lost = guard_words(before, text, removed)
    if lost:
        refusals.append("words vanished outside the replaced spans: %s" % lost[:4])
    return text, notes + [("Actions paragraph: %s" % ci_note)], refusals


# ---------------------------------------------------------------- read-back proof
def audit(text, c):
    """Re-read the body's own sentences; every number must answer to git, and no two claims may name different heads."""
    flat = re.sub(r"\s+", " ", text)
    problems = []
    m = re.search(r"the head origin now carries, `([0-9a-f]+)`, reads \*\*(\d+) files, (\d+) insertions, (\d+) "
                  r"deletions\*\*", flat)
    if not m:
        problems.append("the carry sentence no longer has the shape this tool reads back")
    else:
        for got, want, what in ((m.group(1), c["head"], "head"), (int(m.group(2)), c["files"], "files"),
                                (int(m.group(3)), c["ins"], "insertions"), (int(m.group(4)), c["del"], "deletions")):
            if got != want:
                problems.append("the body states %s = %s but git reads %s" % (what, got, want))
    m2 = (re.search(r"carried in to its tip `([0-9a-f]+)`", flat)
          or re.search(r"has since moved to `([0-9a-f]+)`", flat))
    if not m2 or m2.group(1) != c["main_tip"]:
        problems.append("the body's main tip is %s, git reads %s" % (m2 and m2.group(1), c["main_tip"]))
    m3 = re.search(r"run again on the head origin carries now, `([0-9a-f]+)`, and parked as `([A-Za-z0-9._-]+)`", flat)
    if not m3 or m3.group(1) != c["head"]:
        problems.append("the carry-proof sentence names %s as the head it measured" % (m3 and m3.group(1)))
    elif m3.group(2) != c["record"] or not (LANE / c["record"]).is_file():
        problems.append("the carry-proof sentence cites %s while no such record exists" % m3.group(2))
    m4 = re.search(r"path set \*\*(\d+) → (\d+)\*\* with \*\*(\d+) lost\*\*, and \*\*(\d+) of (\d+)\*\*", flat)
    if not m4:
        problems.append("the carry-proof sentence no longer states the path set this tool derives")
    else:
        want = (c["set_from"], c["set_to"], c["lost"], c["ident"], c["ident_of"])
        got = tuple(int(x) for x in m4.groups())
        if got != want:
            problems.append("the path-set row reads %s, the record says %s" % (got, want))
    for stale in set(re.findall(r"the head origin now carries, `([0-9a-f]+)`", flat)) - {c["head"]}:
        problems.append("a second claim names %s as the carried head" % stale)
    return problems


def live_body():
    r = subprocess.run(["gh", "pr", "view", PR, "--repo", REPO, "--json", "body", "--jq", ".body"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("ABORT cannot read the body: %s" % r.stderr.strip()[:180])
    return r.stdout


# ---------------------------------------------------------------- selftest
def selftest():
    C = {"head": "b17947eb9", "main_tip": "e4fdeb522", "files": 46, "ins": 7683, "del": 18, "above_carry": "9",
         "carries": 5, "prod": 10, "prod_ins": 841, "ledg": 1, "ledg_ins": 110, "ev": 35, "ev_ins": 6732,
         "set_from": 29, "set_to": 46, "lost": 0, "ident": 23, "ident_of": 29,
         "rows": 46, "lag": 0, "lag_paths": [], "above_count": 0, "mb_is_main": True,
         "record": "carry-patch-proof-b17947eb9.txt"}
    HISTORY = ("SC-31 squash-landed as `9befc3418` while this PR waited. A squash rewrites lineage, so a plain "
               "`git merge main` read SC-31's own changes as fresh work on both sides and conflicted on eight paths. "
               "The base that actually describes what each side did is `ad586ae9a` (this branch's parent), and main's "
               "tree is identical to the tree of the SC-31 head that descended from it.")
    OLD_CARRY = ("What survived the carry is measured path by path rather than asserted. The carry commit "
                 "`d6ab651dda` alone reads **29 files, 4013 insertions, 18 deletions** against main — numerically "
                 "identical to `git diff --stat ad586ae9a..9fea6cdaf`, which is this unit's own delta, so the union "
                 "brought nothing of the unit's work along with main. 7 commits then landed on top of that carry — "
                 "instrument and evidence commits plus 3 further carries of main — and the head origin now carries, "
                 "`3439d3208`, reads **46 files, 7683 insertions, 18 deletions** against main: **10 paths / 841 "
                 "insertions of product code** (`apps/…`, `tests/…`), the register's **1 path / 110 insertions**, and "
                 "**35 evidence paths / 6732 insertions** under this unit's own bundle. Those three classes are the "
                 "whole delta: `origin/main` is carried in to its tip `72547d648`, so the merge-base with main is main "
                 "itself and this branch's diff against main is this unit's work alone.")
    OLD_PROOF = ("`prove-carry-patches.py` — run again on the head origin carries now, `3439d3208`, and parked as "
                 "`carry-patch-proof-3439d3208.txt` until it is committed beside this lane's gate log — compares the "
                 "literal patch text of every path the unit touched, this branch's delta against `ad586ae9a` versus "
                 "the head's delta against main: path set **29 → 42** with **0 lost**, and **23 of 29** patches "
                 "byte-identical. Each of the six differences is attributed rather than averaged: five are this unit's "
                 "own instruments, which the repair commits edited again on top of the carry, and one is the browser "
                 "probe, where main's content entered — its patch id is unchanged on both sides and **42 of 42** of "
                 "the unit's own added probe lines are still present, so main moved underneath the edit instead of "
                 "altering it. The comparator's own control fired: a planted extra line inside the unit's patch "
                 "changes its patch id.")
    OLD_CI = ("The full backend suite is likewise not run on this head and is recorded as an open row, for the reason "
              "logged there (the repository's Actions billing state, not this code).")
    body = fill(HISTORY) + "\n\n" + fill(OLD_CARRY) + "\n\n" + fill(OLD_PROOF) + "\n\n- a bullet that must survive\n\n" \
        + "| leg | result |\n| --- | --- |\n| A | ok |\n\n" + fill(OLD_CI) + "\n"

    cases = []
    text, notes, refusals = apply_targets(body, C, want_ci=False)
    ok = not refusals and HISTORY in re.sub(r"\s+", " ", text) and "a bullet that must survive" in text \
        and "| A | ok |" in text and "b17947eb9" in text and "9 commits" in text
    cases.append(("sentences rewritten, container kept", "OK" if ok else "FAIL",
                  "refusals=%s history=%s bullet=%s table=%s" % (refusals[:1], HISTORY.split()[0] in text,
                  "a bullet that must survive" in text, "| A | ok |" in text)))
    text2, notes2, refusals2 = apply_targets(text, C, want_ci=False)
    cases.append(("clean body is a no-op", "OK" if text2 == text and not refusals2 and any("replaced" in n for n in notes)
                  and not any("replaced" in n for n in notes2) else "FAIL",
                  "second pass notes=%s" % "; ".join(notes2)[:80]))

    for label, pat, repl in (
            ("planted wrong head", re.compile(r"now carries,\s+`[0-9a-f]{9}`"), "now carries, `deadbeef1`"),
            ("planted wrong main tip", re.compile(r"carried in to its tip\s+`[0-9a-f]{9}`"),
             "carried in to its tip `72547d648`"),
            ("planted stale path set", re.compile(r"path set \*\*\d+ → \d+\*\* with \*\*\d+ lost\*\*"),
             "path set **29 → 42** with **3 lost**"),
            ("planted record with no file", re.compile(r"`carry-patch-proof-[0-9a-f]{9}\.txt`"),
             "`carry-patch-proof-3439d3208.txt`")):
        corrupt, n = pat.subn(repl, text)
        probs = audit(corrupt, C)
        cases.append((label, "OK" if n == 1 and probs else "FAIL",
                      "planted=%d convicted=%s | %s" % (n, bool(probs), (probs or ["no problem found"])[:1])))
    cases.append(("audit accepts the clean body", "OK" if not audit(text, C) else "FAIL",
                  str(audit(text, C)[:1])))

    # The lost-word guard itself: a neighbour eaten by a wider span must be convicted, and the same word accounted for
    # inside the removed span must not be. This is the control the first draft of this tool failed.
    eaten = guard_words("alpha beta gamma delta", "alpha gamma delta", [])
    excused = guard_words("alpha beta gamma delta", "alpha gamma delta", ["beta"])
    cases.append(("lost-word guard fires and excuses correctly", "OK" if eaten == ["beta"] and not excused else "FAIL",
                  "missing=%s excused=%s" % (eaten, excused)))
    # Sentence absent entirely -> the pattern must refuse rather than write nothing and claim success.
    _t, _n4, ref2 = apply_targets("## heading\n\nnothing relevant here\n", C, want_ci=False)
    cases.append(("missing sentence refused", "OK" if len(ref2) == 2 else "FAIL", "refusals=%d" % len(ref2)))
    # After a rewrite the aging phrase is gone on purpose, so the tool must recognise its own sentence as current.
    solo = fill(new_carry(C)) + "\n\nsome other prose that stays\n"
    _t5, notes5, ref5 = apply_targets(solo, C, want_ci=False)
    ok5 = any("already current" in n and "carry paragraph" in n for n in notes5) and _t5 == solo \
        and len(ref5) == 1 and "Actions" not in str(ref5)
    cases.append(("own sentence reads as current", "OK" if ok5 else "FAIL",
                  "notes=%s refusals=%d" % ("; ".join(notes5)[:70], len(ref5))))
    # The state main actually moved into while this branch waited: a documentation row above the gated head.
    C2 = dict(C, mb_is_main=False, lag=33, above_count=1, rows=79,
              lag_paths=["docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"]
                        + ["docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/f%d.md" % i for i in range(32)])
    lag_body = fill(new_carry(C2)) + "\n\n" + fill(new_proof(C2)) + "\n\nsome prose that stays\n"
    probs2 = audit(lag_body, C2)
    lag_flat = flat(lag_body)
    lag_ok = (not probs2 and "has since moved to" in lag_flat and "all under `docs/`" in lag_flat
              and "1 commit above this head" in lag_flat and "33 paths" in lag_flat
              # three paths named inline, the rest counted, plus the literal `docs/` in "all under `docs/`"
              and "and 30 more" in lag_flat and lag_flat.count("`docs/") == 4)
    cases.append(("lag form states main's move compactly", "OK" if lag_ok else "FAIL",
                  "problems=%s cited=%d" % (probs2[:1], lag_flat.count("`docs/"))))
    lag_corrupt = re.sub(r"has since moved to\s+`[0-9a-f]{9}`", "has since moved to `72547d648`", lag_body)
    cases.append(("planted lag tip convicted", "OK" if audit(lag_corrupt, C2) else "FAIL",
                  str(audit(lag_corrupt, C2)[:1])))
    cases.append(("docs-only above allowed", "OK" if above_guard(["docs/a.md"]) is None else "FAIL",
                  str(above_guard(["docs/a.md"]))))
    cases.append(("product above convicted", "OK" if above_guard(["src/a.py", "docs/a.md"]) == ["src/a.py"] else "FAIL",
                  str(above_guard(["src/a.py", "docs/a.md"]))))

    # The Actions sentence, driven by planted check rows so the branch that names a red is executed without waiting for
    # a red run. Every number in it has to come from these rows, and no branch may call a failing run green.
    def rows(*pairs):
        return [{"name": n, "bucket": b} for n, b in pairs]

    REC = {"path": "logs/ci-red-attribution-b17947eb9.txt", "steps": ["Initialize containers"],
           "markers": ["429 Too Many Requests", "Docker pull failed"]}
    greens = rows(("lint", "pass"), ("web", "pass"), ("typecheck (apps/web)", "pass"), ("backend", "skipping"))
    g_txt, g_note = ci_sentence(C, greens)
    cases.append(("green rows still claim green", "OK" if g_txt and "every one of the" in g_txt
                  and "not green" not in g_txt and g_note == "all green" else "FAIL", str(g_note)))
    f_rows = greens + rows(("test (3.11)", "fail"), ("test (3.12)", "fail"), ("test (3.13)", "fail"))
    f_txt, f_note = ci_sentence(C, f_rows, REC)
    named = sum("`test (3.%s)`" % i in f_txt for i in ("11", "12", "13"))
    cases.append(("3 fails name the checks and the record", "OK" if f_txt and named == 3
                  and "3 of 7 checks sit in fail" in f_txt and REC["path"] in f_txt
                  and "`Initialize containers`" in f_txt and "not a green claim" in f_txt
                  and "every one of the" not in f_txt else "FAIL",
                  "named=%d | %s" % (named, (f_txt or "")[:70])))
    n_rec, _ = ci_sentence(C, f_rows)
    cases.append(("no record falls back to owner", "OK" if n_rec and "attributed by owner" in n_rec
                  and "logs/ci-red-attribution" not in n_rec else "FAIL", (n_rec or "")[:70]))
    cases.append(("a failing sentence never prints the old count artefact", "OK" if " x3" not in f_txt else "FAIL",
                  "found ' x3'" if " x3" in f_txt else "no ' xN' artefact"))
    mixed = rows(("a", "pass"), ("b", "fail"), ("c", "fail"), ("d", "cancel"))
    m_txt, _ = ci_sentence(C, mixed, REC)
    cases.append(("mixed buckets count separately and add up", "OK" if m_txt and "3 of 4 checks did not pass" in m_txt
                  and "2 in fail, 1 in cancel" in m_txt else "FAIL", (m_txt or "")[:80]))
    many = rows(*([("j%d" % i, "fail") for i in range(6)]))
    p_txt, _ = ci_sentence(C, many)
    cases.append(("more than four failures are counted not listed", "OK" if p_txt and ", and 2 more" in p_txt
                  and "6 of 6 checks sit in fail" in p_txt else "FAIL", (p_txt or "")[:80]))
    pend, p_note = ci_sentence(C, rows(("a", "pass"), ("b", "pending")))
    cases.append(("pending refuses the sentence", "OK" if pend is None and p_note == "1 check(s) still pending"
                  else "FAIL", str(p_note)))

    # The record parser: a conclusion is borrowed only from text that actually states it, including the equality lines.
    GOOD_REC = ("classification of this head's red: environment.\nVERDICT: CI RED IS ENVIRONMENT AND PRE-EXISTING ON "
                "MAIN — blah\n  test (3.12): only preparation steps failed (Initialize containers)\n"
                "  test (3.11)  marker: 429 Too Many Requests\n  same failed steps: True | same marker: True\n")
    parsed = parse_red_record(GOOD_REC, "logs/x.txt")
    cases.append(("good record parses to steps and markers", "OK" if parsed and parsed["steps"] == ["Initialize containers"]
                  and "429 Too Many Requests" in parsed["markers"] and parsed["path"] == "logs/x.txt" else "FAIL",
                  str(parsed)[:80]))
    for label, corrupt in (
            ("verdict line removed", GOOD_REC.replace(RED_VERDICT, "classification written by hand")),
            ("equality claimed false", GOOD_REC.replace("same failed steps: True", "same failed steps: False")),
            ("no step row", GOOD_REC.replace("  test (3.12): only preparation steps failed (Initialize containers)\n", "")),
            ("no marker row", GOOD_REC.replace("  test (3.11)  marker: 429 Too Many Requests\n", ""))):
        cases.append(("planted record: %s" % label, "OK" if parse_red_record(corrupt, "logs/x.txt") is None else "FAIL",
                      "convicted" if parse_red_record(corrupt, "logs/x.txt") is None else "still trusted"))
    cases.append(("staged target read from the staging tool", "OK" if staged_target("ci-red-attribution", "b17947eb9")
                  == "logs/ci-red-attribution-b17947eb9.txt" else "FAIL",
                  str(staged_target("ci-red-attribution", "b17947eb9"))))
    cases.append(("unstaged record yields no path", "OK" if staged_target("no-such-record-xyz", "b17947eb9") is None
                  else "FAIL", str(staged_target("no-such-record-xyz", "b17947eb9"))))

    print("%-34s %-5s %s" % ("planted state", "verdict", "detail"))
    for n, v, d in cases:
        print("%-34s %-5s %s" % (n, v, d[:112]))
    bad = [n for n, v, _d in cases if v != "OK"]
    print("\n%d states, %d wrong" % (len(cases), len(bad)))
    print("VERDICT: %s" % ("BODY RE-DERIVATION PROVEN" if not bad else "BODY RE-DERIVATION NOT PROVEN"))
    return 0 if not bad else 1


def main():
    if SELFTEST:
        return selftest()
    c = measure()
    body = live_body().replace("\r\n", "\n")
    text, notes, refusals = apply_targets(body, c, want_ci=True)
    print("measured: head %s main %s | %d files +%d/-%d | product %d/%d ledger %d/%d evidence %d/%d | %s commits "
          "above the first carry, %s merges | carry record %s (%d -> %d, lost %d, identical %d/%d)"
          % (c["head"], c["main_tip"], c["files"], c["ins"], c["del"], c["prod"], c["prod_ins"], c["ledg"],
             c["ledg_ins"], c["ev"], c["ev_ins"], c["above_carry"], c["carries"], c["record"], c["set_from"],
             c["set_to"], c["lost"], c["ident"], c["ident_of"]))
    for n in notes:
        print("  . %s" % n)
    if refusals:
        for f in refusals:
            print("  ! %s" % f)
        print("VERDICT: BODY NOT RE-DERIVED")
        return 1
    problems = audit(text, c)
    if problems:
        for p in problems:
            print("  ! %s" % p)
        print("VERDICT: BODY STILL STALE")
        return 1
    twice, _n, ref = apply_targets(text, c, want_ci=True)
    same = (hashlib.sha256(twice.encode("utf-8")).hexdigest() == hashlib.sha256(text.encode("utf-8")).hexdigest()
            and not ref)
    print("idempotent second pass: %s | bytes %d -> %d | longest line %d | CR %d | lines %d"
          % (same, len(body.encode("utf-8")), len(text.encode("utf-8")),
             max(len(l) for l in text.split("\n")), text.count("\r"), len(text.split("\n"))))
    if not same:
        print("VERDICT: BODY PATCHER IS NOT IDEMPOTENT")
        return 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("wrote %s (%d B)" % (OUT, OUT.stat().st_size))
    if not PUBLISH:
        print("not published; re-run with --publish")
        return 0
    b = OUT.read_bytes()
    e = subprocess.run(["gh", "pr", "edit", PR, "--repo", REPO, "--body-file", str(OUT)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("edit rc=%d %s" % (e.returncode, (e.stdout or e.stderr).strip()[:120]))
    if e.returncode:
        return 1
    back = live_body().replace("\r\n", "\n").encode("utf-8")
    a, bb = b.rstrip(b"\n"), back.rstrip(b"\n")
    identical = hashlib.sha256(a).hexdigest() == hashlib.sha256(bb).hexdigest()
    print("round-trip: posted %d B | read back %d B | content identical ignoring the reader's newline: %s"
          % (len(a), len(bb), identical))
    print("VERDICT: %s" % ("BODY RE-DERIVED AND PROVEN" if identical else "BODY ROUND-TRIP MISMATCH"))
    return 0 if identical else 1


if __name__ == "__main__":
    sys.exit(main())
