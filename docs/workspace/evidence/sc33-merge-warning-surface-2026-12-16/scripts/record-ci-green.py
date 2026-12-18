"""Read the green matrix off GitHub and pin it to the exact sha it measured, per Python version.

Why a tool and not a screenshot of the UI: the report has to say how many tests passed on 3.11, 3.12 and 3.13 *at the
repaired head*, and the only honest source is each job's own pytest summary line plus the run's `headSha`. So this tool
asks `gh run view --json headSha,jobs,workflowName,displayTitle,createdAt,updatedAt` for the run, then pulls each test
job's log with `gh run view --job <id> --log`, keeps the lines that look like a pytest tally, and prints one row per
version. Any job whose run head is not the sha passed to --head is reported and refused: a green on a different commit
is not this unit's green.

Usage: python record-ci-green.py --repo <owner/name> --run <runId> --head <sha> --out <record> [--pr <n>]
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

TALLY = re.compile(r"\b(\d+) passed\b(?:.*?\b(\d+) failed\b)?(?:.*?\b(\d+) skipped\b)?(?:.*?\b(\d+) warnings?\b)?"
                   r".*?in ([\d.]+)s")
PYVER = re.compile(r"^\s*::group::.*Set up Python (\d+\.\d+)", re.M)


def gh(*args, tries=6):
    last = ""
    for attempt in range(tries):
        run = subprocess.run(["gh"] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode == 0:
            return True, run.stdout
        last = (run.stderr or run.stdout or "").strip()
        time.sleep(8 + 7 * attempt)
    return False, last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pr", default="", help="open a PR number to also record every check on its head")
    a = ap.parse_args()
    ok, raw = gh("run", "view", a.run, "--repo", a.repo, "--json",
                 "headSha,workflowName,displayTitle,status,conclusion,createdAt,updatedAt,jobs,url")
    if not ok:
        raise SystemExit("ABORT could not read the run: %s" % raw[:300])
    data = json.loads(raw)
    want = a.head if len(a.head) == 40 else ""
    if not want:
        raise SystemExit("ABORT --head must be a full 40-char sha, otherwise the pin means nothing")
    if data.get("headSha") != want:
        raise SystemExit("ABORT run %s measured %s, not %s — refusing to credit another sha's green"
                         % (a.run, data.get("headSha"), want))
    lines = [
        "SC-33 CI matrix, read from GitHub at %s." % datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Run %s | workflow %s | status %s | conclusion %s | url %s"
        % (a.run, data.get("workflowName"), data.get("status"), data.get("conclusion"), data.get("url")),
        "headSha %s == the pushed repaired head %s (checked by this tool before it printed anything else)."
        % (data.get("headSha")[:9], want[:9]),
        "started %s | completed %s" % (data.get("createdAt"), data.get("updatedAt")),
        "",
    ]
    jobs = data.get("jobs") or []
    test_jobs = [j for j in jobs if (j.get("name") or "").startswith("test (")]
    if not test_jobs:
        raise SystemExit("ABORT the run has no test jobs, so there is nothing to record")
    bad_jobs = 0
    table_bad = 0
    lines.append("== per-version verdicts, taken from each job's own pytest summary line")
    for j in sorted(test_jobs, key=lambda x: x.get("name") or ""):
        name = j.get("name")
        jid = j.get("databaseId") or j.get("id")
        steps = j.get("steps") or []
        okstep = sum(1 for s in steps if (s.get("conclusion") or "") == "success")
        okl, log = gh("run", "view", "--job", str(jid), "--repo", a.repo, "--log")
        tallies = []
        if okl:
            for m in TALLY.finditer(log):
                tallies.append(m)
        if not tallies:
            bad_jobs += 1
            why = ("log unreadable after retries: " + (log or "").strip()[:120] if not okl
                   else "log read (%d B) but no pytest tally line in it" % len(log))
            lines.append("  %-14s job %s | %s | steps %d/%d success | %s — not a red, but no number is owed to this "
                         "row from a run I cannot read" % (name, jid, j.get("conclusion"), okstep, len(steps), why))
            continue
        m = tallies[-1]
        failed = int(m.group(2) or 0)
        errors = 0
        em = re.search(r"\b(\d+) errors?\b", m.group(0))
        if em:
            errors = int(em.group(1))
        skipped = int(m.group(3) or 0)
        warnings = int(m.group(4) or 0)
        subs = 0
        sm = re.search(r"\b(\d+) subtests passed\b", m.group(0))
        if sm:
            subs = int(sm.group(1))
        green = (j.get("conclusion") == "success") and failed == 0 and errors == 0
        if not green:
            bad_jobs += 1
        lines.append("  %-14s job %s | %s | steps %d/%d success | %s | passed %s failed %d errors %d skipped %d "
                     "warnings %d subtests %d in %ss"
                     % (name, jid, j.get("conclusion"), okstep, len(steps), m.group(0).strip()[:70],
                        m.group(1), failed, errors, skipped, warnings, subs, m.group(5)))
    other = [j for j in jobs if not (j.get("name") or "").startswith("test (")]
    lines.append("")
    lines.append("== the run's other jobs (same headSha)")
    if other:
        for j in sorted(other, key=lambda x: x.get("name") or ""):
            lines.append("  %-32s %s" % (j.get("name"), j.get("conclusion")))
    else:
        lines.append("  none — this workflow holds only the three matrix jobs; the rest of the head's checks are "
                     "other workflows and are listed in the table below.")
    table_note = "no --pr given, so only the run's jobs were read"
    if a.pr:
        okp, praw = gh("pr", "checks", a.pr, "--repo", a.repo, "--json", "name,bucket,link,state")
        lines.append("")
        lines.append("== every check on the PR head, read with gh pr checks --json (the full shape, not one workflow)")
        if not okp:
            lines.append("  UNREADABLE: %s" % praw.strip()[:160])
            table_bad += 1
            table_note = "the PR check table could not be read"
        else:
            rows = json.loads(praw)
            buckets = {}
            for r in rows:
                buckets[r.get("bucket")] = buckets.get(r.get("bucket"), 0) + 1
            for r in sorted(rows, key=lambda x: (x.get("bucket") or "", x.get("name") or "")):
                lines.append("  %-34s %-9s %s" % (r.get("name"), r.get("bucket"), r.get("link", "")[:78]))
            lines.append("  bucket tally: %s | total %d" % (", ".join("%s=%d" % kv for kv in sorted(buckets.items())), len(rows)))
            if buckets.get("fail") or buckets.get("pending"):
                table_bad += 1
                red_names = ", ".join(sorted(str(r.get("name")) for r in rows
                                             if r.get("bucket") in ("fail", "pending")))
                lines.append("  a failing or pending row exists, so this head is not fully green: %s" % red_names)
                table_note = "the PR check table has failing or pending rows: %s" % red_names
    steps_with = sum(1 for j in jobs if len(j.get("steps") or []) > 0)
    lines.append("")
    lines.append("== infrastructure census for this head (the shape that made earlier records say `census, not code`)")
    lines.append("  jobs %d | jobs_with_steps %d | jobs_zero_steps %d" % (len(jobs), steps_with, len(jobs) - steps_with))
    lines.append("")
    # Two different claims must not share one sentence: "the matrix jobs passed" is about jobs, "the head is green" is
    # about every check on the PR, which includes the deployment app's commit statuses. The first shipped version merged
    # them into one counter, so a head whose three matrix jobs were all green but whose Vercel rows were red printed
    # `NOT GREEN (1 job(s) unreadable or red)` and sent the reader hunting for a red job that did not exist.
    green_run = bad_jobs == 0 and data.get("conclusion") == "success"
    if green_run and not table_bad:
        lines.append("VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD")
    elif green_run:
        lines.append("VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD (%d test job(s), all success) | HEAD NOT FULLY "
                     "GREEN because %s" % (len(test_jobs), table_note))
    else:
        lines.append("VERDICT: CI MATRIX NOT GREEN (%d job(s) unreadable or red)" % bad_jobs)
    text = "\n".join(lines) + "\n"
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(text, end="")
    print("WROTE %s (%d B, CR %d)" % (os.path.basename(a.out), len(text.encode("utf-8")), text.count("\r")))
    return 0 if green_run and not table_bad else 1


if __name__ == "__main__":
    sys.exit(main())
