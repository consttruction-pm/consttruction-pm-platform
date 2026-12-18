"""Attribute a red commit status on this head to the thing that actually causes it, and refuse to guess.

Why this exists: #2529's head has seven GitHub Actions checks that all pass and three Vercel commit statuses that all
fail. A report that says "green" would be false, and a report that says "this PR is red" would be equally false — the
statuses belong to a deployment app, not to a workflow in this repository. The difference between those two claims is
evidence, so this tool gathers it in one pass and prints only what it read:

  1. the head's own commit statuses (REST `commits/<sha>/status`), with each description kept verbatim;
  2. the head's PR check table, parsed by column because `gh pr checks` exits non-zero when a row fails and because a
     link can contain the word "failure" without the row being red;
  3. the same status read for every `--compare` ref — commits this branch did not author (main's own tip, other lines'
     PR heads) — so a context that is red there too is account-wide rather than caused by this unit;
  4. a read-only `vercel ls <project>` on the same project, because a GitHub status saying "Deployment rate limited"
     beside an account that deployed minutes ago is a stale status rather than a refusal. If that read fails, the tool
     says the question is unresolved instead of picking the friendlier answer.

Exit 0 means every red context on the head got an attribution with a named record behind it. Exit 1 means at least one
context is unattributed, which is a blocker to report, not a thing to write around.

Usage: python record-vercel-attribution.py --repo o/r --head <full40> --pr 2529 --compare <ref> [<ref>...]
           --vercel-project cubi-web-preview --out <record> [--selftest]
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

OUT = None
STATUSES = []


def emit(line=""):
    print(line, flush=True)
    if OUT:
        with open(OUT, "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")


def sh(argv, tries=3):
    """No shell: an argv list, so a branch name or a description with metacharacters cannot become a command.

    The program is resolved with `shutil.which` first because `vercel` is a `.CMD` shim on this host and CreateProcess
    appends only `.exe`, so a bare name raises WinError 2 and reads like a missing tool."""
    program = shutil.which(argv[0]) or argv[0]
    last = ""
    run = None
    for attempt in range(tries):
        run = subprocess.run([program] + list(argv[1:]), capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        if run.returncode == 0:
            return True, (run.stdout or ""), run.returncode
        last = (run.stderr or run.stdout or "").strip()
        if attempt + 1 < tries:
            time.sleep(5 + 4 * attempt)
    return False, last, run.returncode


def read_pr_checks(pr, repo, tries=2):
    """Rows plus the exit code kept separate: gh returns 1 when any row is red, which is an answer, not a flap.

    A row is only a row if it has a tab. The first version parsed whatever arrived on stdout, so a transport error
    printed there became a one-row table whose bucket column was empty, and the record printed `rows=1`."""
    program = shutil.which("gh") or "gh"
    for attempt in range(tries):
        run = subprocess.run([program, "pr", "checks", str(pr), "--repo", repo],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        lines = [l for l in (run.stdout or "").splitlines() if "\t" in l.strip()]
        if lines:
            parsed = []
            for l in lines:
                c = l.split("\t")
                parsed.append((c[0], c[1] if len(c) > 1 else "", c[2] if len(c) > 2 else "",
                               c[3] if len(c) > 3 else "", c[4] if len(c) > 4 else ""))
            return parsed, run.returncode, True
        time.sleep(6 + 4 * attempt)
    return [], run.returncode, False


def resolve_sha(repo, ref):
    if re.fullmatch(r"[0-9a-f]{40}", ref or ""):
        return ref
    ok, out, _ = sh(["gh", "api", "repos/%s/commits/%s" % (repo, ref), "--jq", ".sha"])
    return (out or "").strip() if ok and re.fullmatch(r"[0-9a-f]{40}", (out or "").strip()) else None


def read_statuses(repo, sha):
    ok, out, _ = sh(["gh", "api", "repos/%s/commits/%s/status" % (repo, sha)])
    if not ok:
        return None
    try:
        data = json.loads(out or "{}")
    except ValueError:
        return None
    return data


def read_vercel(project):
    """`vercel ls <project>` read-only. A Ready deployment row proves the platform is deploying; no rows and a non-zero
    exit means the question stays open, which the classifier is required to report instead of choosing an answer.

    Two host facts shape this: the bare name is a `.CMD` shim, so CreateProcess needs the resolved path, and the CLI
    prints the bare URLs on stdout while the table with the status column goes to stderr. Parsing only stdout sees
    twenty deployments and zero statuses, so both streams are joined before a row is counted."""
    program = shutil.which("vercel") or "vercel"
    run = subprocess.run([program, "ls", project], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    blob = (run.stdout or "") + "\n" + (run.stderr or "")
    urls = [l for l in blob.splitlines() if ".vercel.app" in l]
    ready = [l for l in urls if "Ready" in l]
    if not urls:
        return None
    preview = [l for l in ready if "Preview" in l]
    production = [l for l in ready if "Production" in l]
    newest = (ready[0].split() + ["?"])[0] if ready else "none"
    return {"ready": len(ready), "preview": len(preview), "production": len(production),
            "newest_age": newest, "rows": len(urls), "ok": run.returncode == 0, "rc": run.returncode,
            "raw_first": " ".join(ready[0].split())[:150] if ready else ""}


def classify(reds, head, compares, vc):
    """reds: [(context, state, description)] on the head. vc is {project: read} or None.

    Returns [(context, verdict, because)] and an unattributed count. Only positive evidence attributes a red: the same
    context failing on a commit this branch did not author, or that project deploying successfully right now. A wording
    like "rate limited" is a note, never a verdict, because it is exactly what a genuine refusal also says. A deployment
    read only speaks for its own project, so a Ready row under `cubi-web-preview` never excuses a red elsewhere.
    """
    out = []
    unattributed = 0
    for ctx, state, desc in reds:
        proj = re.sub(r"^Vercel\s*[–-]\s*", "", ctx or "").strip()
        carried = []
        notes = []
        shared = [c for c in compares if c["sha"] != head and any(
            (s.get("context") or "") == ctx and (s.get("state") or "").lower() == "failure"
            for s in c["statuses"])]
        if shared:
            carried.append("the same context is failure on %d commit(s) this branch did not author: %s"
                           % (len(shared), ", ".join("%s (%s)" % (c["sha"][:9], c["label"]) for c in shared[:4])))
        v = (vc or {}).get(proj)
        if v and v.get("ready"):
            carried.append("that project shows %d Ready deployment(s) (%d preview, %d production), newest %s old"
                           % (v["ready"], v["preview"], v["production"], v["newest_age"]))
        if re.search(r"rate.limit", desc or "", re.I):
            notes.append("description says rate limited: %s" % (desc or "")[:80])
        if vc is None:
            notes.append("no deployment read ran, so stale-versus-genuine stays open")
        elif v is None:
            notes.append("the deployment read covers %s, not %s" % ("/".join(sorted(vc)) or "nothing", proj or ctx))
        if not carried:
            unattributed += 1
            out.append((ctx, "UNATTRIBUTED", "; ".join(notes) or "no compare commit carries it and no read explains it"))
        else:
            out.append((ctx, "PRE-EXISTING OR STALE, NOT THIS UNIT", "; ".join(carried + notes)))
    return out, unattributed


def selftest():
    """Drive classify() over planted worlds. A classifier that has only ever said one thing is not a classifier."""
    head = "a" * 40
    ctx = "Vercel – cubi-web-preview"
    red = [(ctx, "failure", "Deployment rate limited — retry in 24 hours.")]
    ready = {"ready": 20, "preview": 14, "production": 6, "newest_age": "4m"}
    cases = [
        ("red context also failing on a commit this branch did not author",
         red, [{"sha": "b" * 40, "label": "main tip", "statuses": [{"context": ctx, "state": "failure"}]}],
         {ctx[9:]: ready}, "PRE-EXISTING OR STALE, NOT THIS UNIT"),
        ("context green everywhere else, but this project deployed minutes ago",
         red, [{"sha": "b" * 40, "label": "main tip", "statuses": [{"context": ctx, "state": "success"}]}],
         {"cubi-web-preview": ready}, "PRE-EXISTING OR STALE, NOT THIS UNIT"),
        ("no deployment read ran and no compare carries the context",
         red, [{"sha": "b" * 40, "label": "main tip", "statuses": [{"context": "other", "state": "success"}]}],
         None, "UNATTRIBUTED"),
        ("deployment read covers another project only",
         [("Vercel – other-project", "failure", "Deployment failed.")],
         [{"sha": "b" * 40, "label": "main tip", "statuses": [{"context": ctx, "state": "success"}]}],
         {"cubi-web-preview": ready}, "UNATTRIBUTED"),
        ("nothing red on the head",
         [], [{"sha": "b" * 40, "label": "main tip", "statuses": []}], {"cubi-web-preview": ready}, "no reds"),
        ("rate-limit wording alone, with neither a shared red nor a Ready deployment",
         red, [], {}, "UNATTRIBUTED"),
    ]
    bad = 0
    for label, reds, comps, vc, want in cases:
        got, unatt = classify(reds, head, comps, vc)
        verdict = (got[0][1] if got else "no reds")
        ok = verdict == want
        if want == "UNATTRIBUTED" and unatt != 1:
            ok = False
        if not ok:
            bad += 1
        emit("  %-62s want %-38s got %-38s unattributed=%d -> %s"
             % (label, want, verdict, unatt, "ok" if ok else "MISJUDGED"))
    emit("states %d | misjudged %d" % (len(cases), bad))
    emit("VERDICT: %s" % ("ATTRIBUTER JUDGES EVERY PLANTED WORLD" if bad == 0
                          else "ATTRIBUTER MISJUDGED %d WORLD(S)" % bad))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="consttruction-pm/consttruction-pm-platform")
    ap.add_argument("--head", required=True)
    ap.add_argument("--pr", required=True)
    ap.add_argument("--compare", nargs="*", default=[])
    ap.add_argument("--vercel-project", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    global OUT
    OUT = a.out
    open(OUT, "w", encoding="utf-8", newline="\n").close()
    emit("Head %s" % a.head)
    emit("Read at %s by scripts/%s." % (datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                        os.path.basename(sys.argv[0])))
    emit("")
    if a.selftest:
        emit("== selftest: planted worlds through the shipped classifier")
        return selftest()
    if not re.fullmatch(r"[0-9a-f]{40}", a.head):
        raise SystemExit("ABORT --head must be a full 40-char sha; a short sha pins nothing")
    hd = read_statuses(a.repo, a.head)
    if hd is None:
        raise SystemExit("ABORT could not read the head's own commit status, so nothing below could be attributed")
    reds = [((s.get("context") or ""), (s.get("state") or ""), (s.get("description") or ""))
            for s in hd.get("statuses", []) if (s.get("state") or "").lower() not in ("success", "pending", "")]
    emit("== the head's own commit statuses (%d read, %d not success)" % (len(hd.get("statuses", [])), len(reds)))
    for ctx, st, desc in [(s.get("context") or "", s.get("state") or "", s.get("description") or "")
                          for s in hd.get("statuses", [])]:
        emit("    %-46s %-8s %s" % (ctx, st, desc[:96]))
    rows, prc, have = read_pr_checks(a.pr, a.repo)
    if not have:
        raise SystemExit("ABORT the PR check table arrived with no tab-delimited rows (rc %s), so the "
                         "pass/fail split is unknown" % prc)
    buckets = {}
    for n, b, d, link, desc in rows:
        buckets[b] = buckets.get(b, 0) + 1
    emit("== gh pr checks %s: rc=%d, rows=%d, %s" % (a.pr, prc, len(rows),
                                                    " ".join("%s=%d" % kv for kv in sorted(buckets.items()))))
    for n, b, d, link, desc in rows:
        emit("    %-34s %-7s %-8s %s" % (n[:34], b, d, (desc or "")[:70]))
    vc = None
    projects = []
    for p in [x.strip() for x in (a.vercel_project or "").split(",") if x.strip()] + \
             sorted({re.sub(r"^Vercel\s*[–-]\s*", "", c[0]).strip() for c in reds}):
        if p and p not in projects:
            projects.append(p)
    if projects:
        vc = {}
        emit("== deployment reads, one per project named by a failing context")
        for p in projects:
            r = read_vercel(p)
            if r is None:
                emit("    %-42s no Ready row read — stale-versus-genuine stays open for this project" % p)
                continue
            vc[p] = r
            emit("    %-42s Ready %d of %d rows (preview %d, production %d), newest age %s, exit %d"
                 % (p, r["ready"], r["rows"], r["preview"], r["production"], r["newest_age"], r["rc"]))
            emit("      first Ready row: %s" % r["raw_first"])
        if not vc:
            emit("    every project read came back empty, so no context can be called stale from this record")
    compares = []
    emit("== the same context on commits this branch did not author")
    for ref in a.compare:
        sha = resolve_sha(a.repo, ref)
        if not sha:
            emit("    %-22s could not be resolved to a sha — reported, not skipped silently" % ref)
            compares.append({"sha": ref, "label": ref, "statuses": [], "unresolved": True})
            continue
        sd = read_statuses(a.repo, sha) or {}
        sts = sd.get("statuses", [])
        compares.append({"sha": sha, "label": ref, "statuses": sts})
        emit("    %-22s state=%-8s %s" % (sha[:9], sd.get("state") or "?",
                                          ", ".join("%s=%s" % (s.get("context"), s.get("state")) for s in sts) or "none"))
    emit("== attribution")
    if not reds:
        emit("    no commit status on this head is failing, so there is nothing to attribute")
        emit("VERDICT: NOTHING TO ATTRIBUTE")
        return 0
    verdicts, unatt = classify(reds, a.head, compares, vc)
    for ctx, v, because in verdicts:
        emit("    %s -> %s" % (ctx, v))
        emit("      because %s" % because)
    emit("reds %d | attributed %d | unattributed %d" % (len(reds), len(reds) - unatt, unatt))
    emit("VERDICT: %s" % ("REDS ATTRIBUTED TO THE PLATFORM, NOT THIS UNIT" if unatt == 0
                          else "%d RED(S) UNATTRIBUTED — A BLOCKER, NOT A FOOTNOTE" % unatt))
    return 1 if unatt else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
