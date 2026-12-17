"""Attribute the red `web` check on the carried head, from git, the Actions API, and the downloaded transcript.

Why this instrument exists: the merge gate cannot quote "it's a flake" as a sentence. The head `43a556b5a` reported nine
checks, eight green and `web` red at step "Browser E2E for rendered assistant avatars". Four minutes earlier the *same
branch* ran the same workflow green on `43f6dd3e1`, and the two heads differ only in documentation. That is a claim about
two trees and two runs, so it is measured rather than asserted, in four parts:

  1. git answers the tree question — no path outside `docs/` differs, and the subtrees the browser E2E reads are
     byte-identical between the green head and the red head;
  2. the transcript of the red attempt answers the reason question, and its `##[group]Run` line answers "which step",
     because a saved log has to be tied to the step it describes before it can be cited;
  3. each run's own job list answers whether the sibling's green attempt executed the same step (a path-filtered job
     that skipped it would prove nothing);
  4. the re-run of the failed job answers the reproducibility question: the identical tree either goes green, which is
     what a timeout looks like, or goes red again at the same step, which is what a product defect looks like.

A first draft of this tool demanded a failed step in the run's *current* attempt, so it refused its own proof after the
rerun went green — the guard was written for the state before the retry, which is exactly the kind of instrument that
silently becomes unusable. It now reads the attempt number and says what each attempt shows.

Nothing here starts a RAM gate, kills a process, or pushes. `gh` reads are retried, and an unreadable read is fatal
rather than quietly omitted.

Run: py -X utf8 prove-web-red-43a556b5a.py
"""
import json
import pathlib
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
WT = LANE / "wt-2480"
REPO = "consttruction-pm/consttruction-pm-platform"
RED, GREEN = "43a556b5affdbbe5ec3af00224b9d7c6728a6f61", "43f6dd3e1"
RED_RUN, GREEN_RUN = "49838341157", "49837460513"
RED_LOG, SIB_LOG = LANE / "ci-43a556b5a-webci-failed.log", LANE / "fl-49803049344.log"
STEP = "Browser E2E for rendered assistant avatars"
OUT = LANE / "web-red-attribution-43a556b5a.txt"
fails, lines = [], []


def say(s=""):
    lines.append(s)
    print(s, flush=True)


def gh(path):
    for _ in range(3):
        r = subprocess.run(["gh", "api", path], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=240)
        if r.returncode == 0 and (r.stdout or "").strip():
            try:
                return json.loads(r.stdout), None
            except ValueError as e:
                return None, "unparsable: %s" % e
        time.sleep(4)
    return None, "unreadable after 3 attempts"


def git(*a):
    r = subprocess.run(["git", "-C", str(WT)] + list(a), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip(), r.returncode


def steps_of(run_id, label):
    """(job, step-row for STEP) from the run's own job list, or (None, None) with the reason."""
    jobs, err = gh("repos/%s/actions/runs/%s/jobs" % (REPO, run_id))
    if jobs is None:
        say("   %-14s run %s -> job list unreadable: %s" % (label, run_id, err))
        return None, None, err
    for j in jobs.get("jobs", []):
        hit = [s for s in j.get("steps", []) if (s.get("name") or "").strip() == STEP]
        return j, (hit[0] if hit else None), None
    say("   %-14s run %s -> no jobs" % (label, run_id))
    return None, None, "no jobs"


def utc_of(p):
    return datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


say("Attribution of the red `web` check on the carried head %s, measured %s."
    % (RED[:9], datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
say("The claim under test: the red at the browser E2E step is not a verdict about this branch's code. Four independent")
say("readings have to agree before the record says so; if any refuses, this instrument prints what it read instead.")
say("")

# 1. The tree question.
names, _ = git("diff", "--name-only", GREEN, RED)
paths = [p for p in names.splitlines() if p.strip()]
docs = [p for p in paths if p.startswith("docs/")]
prod = [p for p in paths if not p.startswith("docs/")]
say("== 1. git diff --name-only %s..%s : %d path(s), %d under docs/, %d outside it"
    % (GREEN[:9], RED[:9], len(paths), len(docs), len(prod)))
for p in prod[:10]:
    say("   PRODUCT PATH: %s" % p)
if prod:
    fails.append("the two heads differ outside docs/, so the red cannot be called unrelated to the delta")
for sub in ("apps/web", "apps/web/e2e", "src", "tests"):
    a, _ = git("rev-parse", "%s:%s" % (GREEN, sub))
    b, _ = git("rev-parse", "%s:%s" % (RED, sub))
    say("   subtree %-16s %s == %s : %s" % (sub, a[:12], b[:12], "IDENTICAL" if a == b else "DIFFERS"))
    if a != b:
        fails.append("subtree %s differs between the green and the red head" % sub)
ma, _ = git("ls-tree", "-r", "--name-only", GREEN)
mb, _ = git("ls-tree", "-r", "--name-only", RED)
na = [p for p in ma.splitlines() if not p.startswith("docs/")]
nb = [p for p in mb.splitlines() if not p.startswith("docs/")]
say("   non-docs file list: %d paths on the green head, %d on the red head, equal as ordered lists: %s"
    % (len(na), len(nb), na == nb))
if na != nb:
    fails.append("the non-docs path lists differ")

# 2. The reason question, from the transcript, tied to its step by the transcript's own group header.
say("")
say("== 2. the red attempt's transcript (downloaded %s, while the run was still at its first attempt)" % utc_of(RED_LOG))
if not RED_LOG.exists():
    fails.append("transcript %s is missing" % RED_LOG.name)
    say("   MISSING %s" % RED_LOG)
else:
    txt = RED_LOG.read_text(encoding="utf-8", errors="replace")
    grouped = STEP in txt
    reasons = re.findall(r"E2E FAILED:[^\r\n]*", txt)
    say("   the transcript names the step %r: %s" % (STEP, "yes" if grouped else "NO"))
    say("   failure line: %s" % (reasons[-1][:120] if reasons else "no E2E FAILED line"))
    if not grouped:
        fails.append("the transcript does not name the step, so it cannot be cited as that step's log")
    if not reasons:
        fails.append("the transcript carries no E2E FAILED line")
# The sibling branch's reason, for the shape of the day: a different browser timeout on a different unit's head.
extract = LANE / "sc33-webci-failed-line.txt"
if SIB_LOG.exists():
    stxt = SIB_LOG.read_text(encoding="utf-8", errors="replace")
    shits = re.findall(r"E2E FAILED:[^\r\n]*", stxt)
    if shits:
        extract.write_text(
            "One line copied verbatim from %s (%d B), the failed-step transcript of run 49803049344 on "
            "line2/sc33-merge-warning-surface-2026-12-16 at head 70c152184, read %s. The full transcript is not staged: "
            "it is 1.2 MB of another branch's log, and this bundle only needs the reason that run stopped.\n\n%s\n"
            % (SIB_LOG.name, len(SIB_LOG.read_bytes()),
               datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), shits[-1]),
            encoding="utf-8", newline="\n")
        say("   SC-33's head stopped at the same job for a different reason: %s (%d B extract staged)"
            % (shits[-1][:70], len(extract.read_bytes())))

# 3. Both runs' own step tables.
say("")
say("== 3. the step, read from each run's job list")
gj, gs, gerr = steps_of(GREEN_RUN, "sibling head")
if gs is None:
    fails.append("the sibling run has no %r step row: %s" % (STEP, gerr or "missing"))
else:
    say("   %-14s head %s job %s: %s, %d steps, step %d %s"
        % ("sibling head", GREEN[:9], gj["name"], gj.get("conclusion"), len(gj.get("steps", [])),
           gs["number"], gs.get("conclusion")))
    if gs.get("conclusion") != "success":
        fails.append("the sibling's step did not succeed, so it is not a green witness for the identical tree")
rj, rs, rerr = steps_of(RED_RUN, "this head")
attempt_run, _ = gh("repos/%s/actions/runs/%s" % (REPO, RED_RUN))
attempt = (attempt_run or {}).get("run_attempt")
if rs is None:
    fails.append("this head's run has no %r step row: %s" % (STEP, rerr or "missing"))
else:
    say("   %-14s head %s job %s: %s, %d steps, step %d %s (run attempt %s)"
        % ("this head", RED[:9], rj["name"], rj.get("conclusion"), len(rj.get("steps", [])),
           rs["number"], rs.get("conclusion"), attempt))

# 4. Reproducibility: what the re-run of the failed job says on the identical tree.
say("")
say("== 4. the re-run of this head's failed job")
if attempt_run is None:
    fails.append("the run object is unreadable, so no reproducibility claim is made")
    say("   unreadable")
else:
    say("   attempt %s: %s / %s, updated %s" % (attempt, attempt_run.get("status"),
                                                attempt_run.get("conclusion"), attempt_run.get("updated_at")))
    if attempt == 1:
        fails.append("the job has not been re-run, so reproducibility is unmeasured")
        say("   still only its first attempt: no reproducibility claim is owed or possible")
    elif str(attempt_run.get("conclusion")) != "success":
        fails.append("the re-run did not go green (%s), so the timeout excuse is not supported"
                     % attempt_run.get("conclusion"))
    else:
        say("   The identical tree went green on attempt %s at the same step. A red that does not reproduce on a tree"
            % attempt)
        say("   that was already green minutes earlier on a sibling head is a runner timing out, not a product verdict.")

say("")
if not na or not nb:
    fails.append("one of the two trees listed no non-docs paths at all")
say("VERDICT: %s" % ("WEB RED DOES NOT REPRODUCE ON THIS BRANCH'S CODE" if not fails
                     else "WEB RED NOT YET ATTRIBUTED"))
for f in fails:
    say("  ! %s" % f)
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
raw = OUT.read_bytes()
print("WROTE %s (%d B, CR %d)" % (OUT, len(raw), raw.count(b"\r")))
sys.exit(0 if not fails else 1)
