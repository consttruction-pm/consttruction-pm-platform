"""Prove the CI census tool's new sentences and its new exit code, against planted API shapes.

Why this instrument exists: the census record is the evidence a merge gate quotes for "CI ran" or "CI never ran", and the
tool used to end with `return 0 if nonzero == 0 else 0` (always 0) plus a fixed closing paragraph about jobs with no steps.
On a head where every job *has* steps that paragraph justified nothing, and on a head where the API 404s the record still
printed `CENSUS rc=0`. Both directions now have to be shown: the wording follows the counts, and an unreadable read is
paid for with a non-zero exit code rather than a quieter sentence.

It imports the shipped tool and replaces only its `api()` function, so no network call is made and no gh token is needed.
`gh pr checks` is not exercised: that branch copies the command's own table into the record verbatim, and it is the
derived sentences and the exit code that were broken.

Run: py -X utf8 probe-census-shapes-sc33.py
"""
import importlib
import pathlib
import sys

SP = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
REC = SP / "census-shape-probe.txt"
sys.path.insert(0, str(SP))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(newline="\n")   # the parked record is staged as evidence and must be LF

C = importlib.import_module("ci-census-sc33")

CHECKRUNS = {"check_runs": [
    {"name": "test (3.12)", "status": "completed", "conclusion": "success",
     "started_at": "t", "completed_at": "t", "details_url": "https://x/actions/runs/111/job/1"},
    {"name": "typecheck (apps/web)", "status": "completed", "conclusion": "success",
     "started_at": "t", "completed_at": "t", "details_url": "https://x/actions/runs/222/job/2"},
]}
RUNMETA = lambda n: {"name": "CI"}
STATUSES = {"statuses": [{"context": "Vercel", "state": "success", "description": "ready"}]}


def jobs(steps_per_job):
    return {"jobs": [{"name": "job %d" % i, "steps": [{}] * s, "conclusion": "success",
                      "started_at": "t", "completed_at": "t"} for i, s in enumerate(steps_per_job)]}


# Keys are built from the tool's own REPO constant, not typed: the first draft of this probe used a placeholder repo and
# every case silently matched nothing, which is a red probe rather than a green one.
J1 = "repos/%s/actions/runs/111/jobs" % C.REPO
J2 = "repos/%s/actions/runs/222/jobs" % C.REPO
R1 = "repos/%s/actions/runs/111" % C.REPO
R2 = "repos/%s/actions/runs/222" % C.REPO

CASES = [
    ("every job has steps (today's shape)", {J1: jobs([3, 4]), J2: jobs([2])}, True, 0,
     "Every job of this workflow has steps", None),
    ("no job got a step (the old blocker)", {J1: jobs([0, 0]), J2: jobs([0])}, True, 0,
     "Not one job got a step", None),
    ("mixed shapes on one head", {J1: jobs([0, 3]), J2: jobs([1])}, True, 0,
     "Both shapes appear on this head", None),
    # The check-runs read must succeed here, otherwise the case proves nothing about the job-list path: the first draft
    # passed cr_ok=False, so the record named `check-runs` instead of the 404 it was meant to plant.
    ("a job list that 404s", {J1: jobs([3]), J2: None}, True, 1,
     "cannot be cited as a complete census", "jobs of run 222"),
    ("check-runs unreadable at all", None, False, 1,
     "no job rows were read", "check-runs"),
    # An empty run set is the vacuous-pass shape: 0 and 0 used to fall into "both shapes appear", a sentence about rows
    # that were never read. It has to cost the census its clean verdict.
    ("runs present but zero job rows", {J1: jobs([]), J2: jobs([])}, True, 1,
     "no job rows were read", "no job rows were read"),
]

out = ["CI census shape probe: six planted API responses through the shipped tool, read-only, no network.", ""]
fails = []
for label, jobmap, cr_ok, want_rc, want_sentence, want_err in CASES:
    def fake_api(path, _jm=jobmap, _cr=cr_ok):
        if path.startswith("repos/") and "/commits/" in path and path.endswith("/check-runs"):
            return (CHECKRUNS if _cr else None, ["404"])
        if path.endswith("/status"):
            return STATUSES, None
        if path in (R1, R2):
            return {"name": "CI"}, None
        if _jm is None:
            return None, ["404"]
        for k, v in _jm.items():
            if path == k:
                return (v, None) if v is not None else (None, ["404"])
        return None, ["unplanted path %s" % path]

    C.api = fake_api
    rec = SP / "scratch-census-record.txt"
    if rec.exists():
        rec.unlink()
    argv = ["ci-census-sc33.py", "deadbeef", str(rec)]
    old = sys.argv
    sys.argv = argv
    try:
        rc = C.main()
    finally:
        sys.argv = old
    text = rec.read_text(encoding="utf-8") if rec.exists() else ""
    ok_rc = rc == want_rc
    ok_line = want_sentence in text
    ok_verdict = ("CENSUS rc=%d " % want_rc) in text
    ok_err = want_err is None or want_err in text
    # The negative control: a record paid for by a failed read must never be able to print the clean verdict.
    no_clean = ("CENSUS rc=0" not in text) if want_rc else True
    out.append("%-34s rc=%s(want %d) sentence: %s verdict-line: %s error-named: %s no-false-rc0: %s  %s"
               % (label, rc, want_rc, "yes" if ok_line else "NO", "yes" if ok_verdict else "NO",
                  "n/a" if want_err is None else ("yes" if ok_err else "NO"), "yes" if no_clean else "NO",
                  "OK" if (ok_rc and ok_line and ok_verdict and ok_err and no_clean) else "FAIL"))
    if not (ok_rc and ok_line and ok_verdict and ok_err and no_clean):
        fails.append(label)
        # A FAIL line that only says "NO" cannot be debugged without the record, and the record is deleted below.
        out.append("    record for the failed case:")
        out += ["    | " + l for l in text.splitlines() if l.strip()][-8:]
    if rec.exists():
        rec.unlink()

# The credential guard, which is the reason this tool refused one run today.
old = sys.argv
for bad in ["gho_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345", "GITHUB_TOKEN.txt", "ci-head-deadbeef.txt"]:
    sys.argv = ["ci-census-sc33.py", "deadbeef", str(SP / bad)]
    try:
        C.main()
        refused = False
    except SystemExit as e:
        refused = "looks like a credential" in str(e) or "usage is" in str(e)
    finally:
        sys.argv = old
    want = bad.startswith("gh") or "TOKEN" in bad
    stray = (SP / bad)
    if stray.exists():
        stray.unlink()
    out.append("output-path guard %-28s refused=%s want refused=%s  %s"
               % (bad, refused, want, "OK" if refused == want else "FAIL"))
    if refused != want:
        fails.append("guard " + bad)

out.append("")
out.append("failures: %d %s" % (len(fails), fails if fails else ""))
out.append("VERDICT: %s" % ("CENSUS WORDING AND EXIT CODE FOLLOW THE READS" if not fails else "CENSUS SHAPES UNPROVEN"))
text = "\n".join(out) + "\n"
REC.write_text(text, encoding="utf-8", newline="\n")
print(text, end="")
print("WROTE %s (%d B, CR %d)" % (REC, len(REC.read_bytes()), REC.read_bytes().count(b"\r")))
sys.exit(0 if not fails else 1)
