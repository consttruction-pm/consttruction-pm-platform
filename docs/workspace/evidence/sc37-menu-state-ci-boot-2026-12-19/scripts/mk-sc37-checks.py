"""SC-37: read the CI shape of the merged docs-only comparators from GitHub, so the PR body quotes a measurement.

Why this exists: the body instrument's Limits bullet claimed that two named Vercel checks "fail identically on the
merged docs-only PRs #2599 and #2602 while every test and typecheck job passes on both". That sentence was typed. It
was also incomplete - those PRs actually carry three failing deployment checks, and only two of them are
consttruction-pm-platform-*. A claim about what the account's CI does to somebody else's docs-only diff has to come
from the API, on the same footing as every other figure this bundle publishes.

What it measures, per PR:
  - the PR is MERGED, its head sha, its merge time, and how many changed paths fall outside docs/ (the reason it is a
    fair comparator: a docs-only PR that still turns the same checks red cannot be blamed on a docs-only diff);
  - every check roll-up row: name, bucket (pass/fail/pending/skipping), whether it is a GitHub Actions job (the
    workflow field is set only for Actions), and the check description for the red ones.

What it refuses, rather than printing a misleading tally:
  - a gh call that still fails after retries - a network flap cannot be allowed to become "0 checks read";
  - a PR that is not MERGED, or that has any changed path outside docs/ (then it proves nothing about docs-only reds);
  - a file list that came back exactly at GraphQL's page size, because then "0 outside docs/" would be an artefact;
  - any PR with no checks at all, or a pending/skipping bucket (an unfinished roll-up is not a measurement).

Nothing here writes to the repository; the headstamp wrapper owns the record file.

  py -3 -X utf8 -B mk-sc37-checks.py --prs 2599 2602 [--selftest]
"""
import json
import subprocess
import sys
import time

PAGE_SIZE = 100  # gh pr view --json files returns at most this many paths; a full page is a truncated list.
RETRIES = 4
DOC = ("SC-37 - the CI shape of the merged docs-only comparators, read from GitHub rather than recalled from a "
       "previous run")


def gh(args):
    """Run one gh command, retrying the transient TLS/dial failures this host throws at random."""
    last = ""
    for i in range(RETRIES):
        p = subprocess.run(["gh"] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode == 0 and p.stdout.strip():
            return json.loads(p.stdout)
        last = (p.stderr or p.stdout or "").strip().replace("\n", " ")[:200]
        if i < RETRIES - 1:
            time.sleep(3 * (i + 1))
    raise RuntimeError("gh %s failed after %d attempts: %s" % (" ".join(args[:3]), RETRIES, last))


def one_pr(num):
    """Return (row_lines, facts) for one PR, or raise with the reason it cannot serve as a comparator."""
    view = gh(["pr", "view", str(num), "--json", "number,state,mergedAt,headRefOid,baseRefName,files"])
    st = view.get("state")
    if st != "MERGED":
        raise RuntimeError("PR #%s state is %s, so it is not a landed comparator" % (num, st))
    files = view.get("files") or []
    if len(files) >= PAGE_SIZE:
        raise RuntimeError("PR #%s returned %d changed paths, which is the page limit, so the docs-only count below "
                           "would be an artefact of truncation" % (num, len(files)))
    outside = sorted(f["path"] for f in files if not f["path"].startswith("docs/"))
    checks = gh(["pr", "checks", str(num), "--json", "name,bucket,state,workflow,description"])
    if not checks:
        raise RuntimeError("PR #%s came back with no checks at all, which is a read failure, not a green run" % num)
    rows = []
    for c in checks:
        name = c.get("name") or "(unnamed)"
        bucket = (c.get("bucket") or "").lower()
        if bucket in ("pending", "skipping", ""):
            raise RuntimeError("PR #%s check %r has bucket %r, so its roll-up is unfinished and cannot be quoted"
                               % (num, name, bucket))
        rows.append((name, bucket, bool(c.get("workflow")), (c.get("description") or "").strip()))
    rows.sort()
    lines = ["pr %s merged %s base %s head %s paths %d outside-docs %d"
             % (num, view.get("mergedAt"), view.get("baseRefName"), (view.get("headRefOid") or "")[:9],
                len(files), len(outside))]
    for name, bucket, is_wf, desc in rows:
        lines.append("  %s %s workflow=%s%s" % (bucket, name, "yes" if is_wf else "no",
                                                (" | " + desc.replace("\n", " ")) if desc else ""))
    for p in outside[:5]:
        lines.append("  outside-docs-path %s" % p)
    facts = {"pr": num, "outside": len(outside), "rows": rows, "lines": lines}
    return facts


def reds_of(p, name):
    """The red rows one comparator carries for one check name: [(actions_job, description), ...]."""
    return [(w, d) for (n, b, w, d) in p["rows"] if n == name and b != "pass"]


def render(prs):
    """Return (lines, refusal_reason, facts): the record text, why it may not be quoted, and the sets behind it."""
    out = [DOC, "prs: %s" % " ".join(str(p["pr"]) for p in prs)]
    for p in prs:
        out += p["lines"]
    names = sorted(set(n for p in prs for (n, b, w, d) in p["rows"]))
    red_names = [n for n in names if any(reds_of(p, n) for p in prs)]
    shared_red = []
    red_lines = []
    for n in red_names:
        hit = [p for p in prs if reds_of(p, n)]
        descs = sorted(set(d for p in hit for (w, d) in reds_of(p, n) if d))
        if len(hit) == len(prs):
            shared_red.append(n)
        line = ("red %s on %d of %d prs%s%s"
                % (n, len(hit), len(prs), "" if len(hit) == len(prs) else " (not on every comparator)",
                   (" | " + " / ".join(descs)) if descs else ""))
        red_lines.append(line)
        out.append(line)
    solo = [n for n in red_names if n not in shared_red]
    for n in solo:
        seen = ", ".join("#%s=%s%s" % (p["pr"], b, (' ("%s")' % d) if d else "")
                         for p in prs for (x, b, w, d) in p["rows"] if x == n)
        out.append("moved %s: %s" % (n, seen))
    out.append("red-on-one-pr-only: %s" % (", ".join(solo) if solo
                                           else "none, so every red name is red on every comparator"))
    only_some = [n for n in names if len([p for p in prs if any(x == n for (x, b, w, d) in p["rows"])]) != len(prs)]
    out.append("present-on-some-only: %s" % (", ".join(only_some) if only_some else "none"))
    jobs = {}
    for p in prs:
        for (n, b, w, d) in p["rows"]:
            if w:
                jobs.setdefault(n, {})[p["pr"]] = b
    job_pass = sorted(n for n, seen in jobs.items() if len(seen) == len(prs) and set(seen.values()) == {"pass"})
    job_red = sorted(n for n, seen in jobs.items() if set(seen.values()) != {"pass"})
    job_missing = sorted(n for n, seen in jobs.items() if len(seen) != len(prs))
    out.append("actions-jobs: %d passing on every pr, %d red on any (%s)"
               % (len(job_pass), len(job_red), ", ".join(job_red) if job_red else "none"))
    out.append("job-present-on-some-only: %s" % (", ".join(job_missing) if job_missing else "none"))
    for n in job_pass:
        out.append("  job %s = pass" % n)
    # A red is quotable as a deployment red only where no comparator ran it as an Actions job.
    red_is_actions = {n: any(w for p in prs for (w, d) in reds_of(p, n)) for n in shared_red}
    shared_non_wf = [n for n in shared_red if not red_is_actions[n]]
    docs_only = len([p for p in prs if p["outside"] == 0])
    out.append("attribution: prs=%d shared-red=%d shared-red-not-actions=%d actions-jobs=%d actions-red=%d "
               "docs-only=%d"
               % (len(prs), len(shared_red), len(shared_non_wf), len(job_pass), len(job_red), docs_only))
    out.append("shared-red-names: %s" % (", ".join(shared_non_wf) if shared_non_wf else "(none)"))
    facts = {"prs": prs, "red_names": red_names, "red_lines": red_lines, "shared_red": shared_red, "solo": solo,
             "only_some": only_some, "job_pass": job_pass, "job_red": job_red, "shared_non_wf": shared_non_wf}
    bad = consistency(out)
    for b in bad:
        out.append("INCONSISTENT %s" % b)
    if bad:
        return out, "the record contradicts its own lines: %s" % "; ".join(bad), facts
    if docs_only != len(prs):
        return (out, "a cited comparator changed a path outside docs/, so it is not a docs-only comparator", facts)
    if job_red:
        return (out, ("an Actions job is red on a docs-only comparator (%s), so the deployment reds are not the whole "
                      "story and the body may not quote them as such" % ", ".join(job_red)), facts)
    if not shared_non_wf:
        return (out, ("no deployment-shaped check fails on every comparator (%d shared red, %d of them Actions jobs), "
                      "so nothing here separates account state from diff state"
                      % (len(shared_red), len(shared_red) - len(shared_non_wf))), facts)
    return out, "", facts


def consistency(lines):
    """Re-count the record's own prose, because the attribution line is what the PR body parses.

    If that line were computed along a different path than the rows printed above it, the body would publish a figure
    no transcript shows - so the summary is checked against the rows here, and a disagreement is a refusal.
    """
    import re
    problems = []
    m = [l for l in lines if l.startswith("attribution: ")]
    if len(m) != 1:
        return ["the record prints %d attribution lines" % len(m)]
    f = dict(kv.split("=") for kv in m[0].split()[1:])
    red_lines = [l for l in lines if l.startswith("red ")
                 and not l.startswith("red-on-one-pr-only") and not l.startswith("shared-red")]
    not_shared = [l for l in red_lines if "(not on every comparator)" in l]
    if len(red_lines) != int(f["shared-red"]) + len(not_shared):
        problems.append("%d red lines for %s shared plus %d solo" % (len(red_lines), f["shared-red"], len(not_shared)))
    sl = [l for l in lines if l.startswith("red-on-one-pr-only: ")][0]
    named_solo = 0 if sl.split(": ", 1)[1].startswith("none") else len(sl.split(": ", 1)[1].split(", "))
    if named_solo != len(not_shared):
        problems.append("the solo list names %d for %d lines marked not-shared" % (named_solo, len(not_shared)))
    moved_lines = len([l for l in lines if l.startswith("moved ")])
    if moved_lines != len(not_shared):
        problems.append("%d moved lines for %d names marked not-shared" % (moved_lines, len(not_shared)))
    nl = [l for l in lines if l.startswith("shared-red-names: ")][0]
    printed = 0 if nl.endswith("(none)") else len(nl.split(": ", 1)[1].split(", "))
    if printed != int(f["shared-red-not-actions"]):
        problems.append("shared-red-names lists %d for a stated count of %s" % (printed, f["shared-red-not-actions"]))
    job_lines = len([l for l in lines if l.startswith("  job ")])
    jm = [l for l in lines if l.startswith("actions-jobs: ")][0]
    g = re.match(r"actions-jobs: (\d+) passing on every pr, (\d+) red on any", jm)
    if job_lines != int(f["actions-jobs"]):
        problems.append("%d job lines for a stated count of %s" % (job_lines, f["actions-jobs"]))
    if not g or int(g.group(1)) != int(f["actions-jobs"]) or int(g.group(2)) != int(f["actions-red"]):
        problems.append("the actions-jobs sentence and the attribution line count different jobs")
    pl = [l for l in lines if l.startswith("prs: ")][0]
    if int(f["prs"]) != len(pl.split()[1:]):
        problems.append("prs=%s for %d pr rows" % (f["prs"], len(pl.split()[1:])))
    zero = len([l for l in lines if re.match(r"^pr \d+ merged .* outside-docs 0$", l)])
    if int(f["docs-only"]) != zero:
        problems.append("docs-only=%s for the %d pr rows reporting 0 outside docs/" % (f["docs-only"], zero))
    ps = len([l for l in lines if l.startswith("present-on-some-only: ")])
    if ps != 1:
        problems.append("%d present-on-some-only lines" % ps)
    return problems


def selftest():
    """Prove the refusals fire: the guards above are claims about bad inputs until one is driven through them."""
    bad = 0
    judged = [0]

    def row(num, outside, rows):
        # The header line is what the arithmetic control re-counts, so the fixture has to print the same shape the
        # live read prints rather than an empty list.
        lines = ["pr %s merged 2026-12-19T00:00:00Z base main head %s paths %d outside-docs %d"
                 % (num, "%09d" % num, len(rows) + outside, outside)]
        return {"pr": num, "outside": outside, "rows": rows, "lines": lines}

    good_rows = [("test (3.11)", "pass", True, ""), ("typecheck (apps/web)", "pass", True, ""),
                 ("Vercel – cubi-web-preview", "fail", False, "Deployment rate limited."),
                 ("Vercel – platform-web", "fail", False, "Deployment failed.")]
    cases = [
        ("the shape the record has to print", [row(1, 0, good_rows), row(2, 0, good_rows)], False,
         ["red-on-one-pr-only: none", "present-on-some-only: none",
          "attribution: prs=2 shared-red=2 shared-red-not-actions=2 actions-jobs=2 actions-red=0 docs-only=2"]),
        ("an Actions job red on a comparator",
         [row(1, 0, good_rows + [("lint", "fail", True, "style")]),
          row(2, 0, good_rows + [("lint", "fail", True, "style")])], True, ["an Actions job is red"]),
        ("a comparator carrying product paths", [row(1, 3, good_rows), row(2, 0, good_rows)], True,
         ["outside docs/"]),
        # Both of the next two are shapes the account really produced between #2599 and #2602, so the record has to
        # report them rather than refuse: a deployment red that moved, and a check the other run never carried.
        ("a red on one comparator and a pass on the other",
         [row(1, 0, good_rows + [("Vercel – half", "fail", False, "")]),
          row(2, 0, good_rows + [("Vercel – half", "pass", False, "")])], False,
         ["red-on-one-pr-only: Vercel – half"]),
        ("a check name the other comparator never ran",
         [row(1, 0, good_rows + [("pages-build", "pass", True, "")]), row(2, 0, good_rows)], False,
         ["present-on-some-only: pages-build"]),
        ("no red at all", [row(1, 0, [r for r in good_rows if r[1] == "pass"]),
                           row(2, 0, [r for r in good_rows if r[1] == "pass"])], True,
         ["no deployment-shaped check fails"]),
        ("a shared red that IS an Actions job",
         [row(1, 0, good_rows + [("deploy", "fail", True, "")]),
          row(2, 0, good_rows + [("deploy", "fail", True, "")])], True, ["an Actions job is red"]),
    ]
    for label, prs, want_refusal, wants in cases:
        judged[0] += 1
        lines, why, f = render(prs)
        got = bool(why)
        text = "\n".join(lines)
        hay = why if want_refusal else text  # a refusal states its reason, a release states its figures
        hole = [w for w in wants if w not in hay]
        if got != want_refusal or hole:
            bad += 1
            print("BAD %s: wanted refusal=%s, got %s%s"
                  % (label, want_refusal, got, "" if not hole else "; the record omits %s" % hole))
        else:
            print("OK  %s -> %s" % (label, "refused: %s" % why if got else "released with its figures printed"))
    # The quotable names are the whole point of the record: the body prints exactly them, and exactly the shared
    # non-Actions ones, so both are asserted here against the shape the live comparators came back with.
    judged[0] += 1
    good, why, f = render([row(1, 0, good_rows), row(2, 0, good_rows)])
    want = ["Vercel – cubi-web-preview", "Vercel – platform-web"]
    t1 = "\n".join(good)
    missing = [n for n in want if not any(l.startswith("red %s on 2 of 2 prs" % n) for l in f["red_lines"])]
    if why or f["shared_non_wf"] != want or f["shared_red"] != want or f["solo"] or missing:
        bad += 1
        print("BAD the quotable-name set is wrong: shared=%s non-actions=%s solo=%s no-line=%s (%s)"
              % (f["shared_red"], f["shared_non_wf"], f["solo"], missing, why or "released"))
    elif ("shared-red-names: %s" % ", ".join(want)) not in t1:
        bad += 1
        print("BAD the record does not print the names the sentence will use")
    else:
        print("OK  the quotable set is exactly the two deployment reds on both comparators")
    judged[0] += 1
    moved, why2, f2 = render([row(1, 0, good_rows + [("Vercel – half", "fail", False, "Deployment rate limited.")]),
                              row(2, 0, good_rows + [("Vercel – half", "pass", False, "Deployment has completed")])])
    t2 = "\n".join(moved)
    if why2 or f2["solo"] != ["Vercel – half"] or "Deployment has completed" not in t2:
        bad += 1
        print("BAD a red that moved between comparators is not recorded with both of its descriptions (%s)"
              % (why2 or "released"))
    elif ("red Vercel – half on 1 of 2 prs (not on every comparator)" not in t2
          or "moved Vercel – half: #1=fail" not in t2 or "#2=pass" not in t2):
        bad += 1
        print("BAD the moved red's line does not say it moved")
    else:
        print("OK  a moved red is printed with both states and marked not-shared")
    # The arithmetic control is driven against the printed text, not the objects it came from, so a lying summary
    # line is convicted the same way the body instrument would meet it.
    honest, _, _ = render([row(1, 0, good_rows), row(2, 0, good_rows)])
    for label, mutate in [
        ("a shared-red count raised by one",
         lambda L: [l.replace("shared-red=2", "shared-red=3") if l.startswith("attribution:") else l for l in L]),
        ("a job row deleted under a stated count", lambda L: [l for l in L if not l.startswith("  job test (3.11)")]),
        ("a pr row that stops reporting zero product paths",
         lambda L: [l.replace("outside-docs 0", "outside-docs 1") if l.startswith("pr 1 ") else l for l in L]),
        ("a moved-red observation dropped while its line stays marked not-shared",
         lambda L: [l for l in moved if not l.startswith("moved ")]
         + ["red phantom on 1 of 2 prs (not on every comparator)"]),
    ]:
        judged[0] += 1
        probs = consistency(mutate(list(honest)))
        if not probs:
            bad += 1
            print("BAD the arithmetic control releases %s" % label)
        else:
            print("OK  %s -> convicted (%s)" % (label, probs[0]))
    expected = len(cases) + 2 + 4  # the shapes above, the two named-set controls, the four arithmetic mutants
    if judged[0] != expected:
        bad += 1
        print("BAD only %d of %d states ran" % (judged[0], expected))
    print("selftest: %d states judged, %d misjudged" % (judged[0], bad))
    print("VERDICT: SC37 CHECKS SELFTEST PASS" if not bad else "VERDICT: SC37 CHECKS SELFTEST RED (%d misjudged)" % bad)
    return 0 if not bad else 1


def main():
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    prs = []
    if "--prs" in argv:
        i = argv.index("--prs") + 1
        while i < len(argv) and argv[i].isdigit():
            prs.append(int(argv[i]))
            i += 1
    if not prs:
        print("ABORT no --prs list")
        return 2
    out = []
    for n in prs:
        try:
            out.append(one_pr(n))
        except RuntimeError as e:
            print("ABORT %s" % e)
            print("VERDICT: SC37 CHECKS ATTRIBUTION NOT MEASURED")
            return 4
    lines, why, f = render(out)
    for l in lines:
        print(l)
    if why:
        print("VERDICT: SC37 CHECKS ATTRIBUTION REFUSED")
        return 3
    print("VERDICT: SC37 CHECKS ATTRIBUTION MEASURED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
