"""Rebuild the "Checks on this head" section of PR #2529 from the records, so no number in it is hand-typed.

Why a tool: the paragraph that reports a head's checks is the paragraph that goes stale first. Written by hand, it keeps
the previous head's counts long after that head has been superseded, which is exactly the claim the unit forbids
("green is attributed to a sha, never inherited"). So this script reads the three records that own the claims — the
matrix record, the watcher close transcript, the Vercel attribution — pulls their own lines out verbatim, and assembles
the section from them. If a line is not there, it refuses instead of restating from memory.

Three rules are enforced in code rather than asserted in prose:

  - every multi-digit number in the generated section must appear in the records it was built from (`scan_orphans`), so a
    figure remembered from an earlier head aborts the run instead of shipping;
  - the head the records measured and the PR's live head are different facts (`is_ancestor`), and the section names both.
    Once the commit that adds these records is pushed, the tip moves past the measured sha; claiming the new tip was
    measured would be the inheritance this unit exists to prevent;
  - headings stay atomic. The first hand-written draft of this section merged its paragraph into the heading, which
    renders the whole paragraph as a heading, so the generated text is required to start with the heading, a blank line,
    and then prose.

`--selftest` drives the assembler over planted worlds: the real records against the real head (must release, and must
release twice identically), a record whose `Head` line names another sha (must refuse), a record with its VERDICT line
deleted (must refuse), a record with no `Head` line at all (must refuse), a body whose heading is missing or duplicated
(must refuse rather than append or guess), the orphan scan handed the previous head's 9885 against a corpus that says
9895 (must convict) and then handed the unmodified section (must release), and the ancestry rule over two commits read
from the checkout — parent-inside-tip answers yes, tip-inside-parent answers no, and no checkout refuses.

Usage: python patch-pr-body-checks.py --bundle <bundle dir> [--wt <checkout>] [--head <full40>] [--pr 2529]
                                      [--repo o/r] [--out <file>] [--check] [--publish] [--selftest]
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

MATRIX = "ci-head-%s.txt"
CLOSE = "logs/watch-close-%s.txt"
ATTRIB = "logs/vercel-attribution-%s.txt"
HEADING = "## Checks on this head"


def read_record(bundle, rel, head):
    """Return the record text. The head binding is checked, not assumed, and a record without one is refused."""
    p = os.path.join(bundle, rel)
    if not os.path.isfile(p):
        return None
    t = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r"Head ([0-9a-f]{7,40})", t)
    if not m:
        raise SystemExit("ABORT %s carries no `Head <sha>` line, so it cannot be quoted for a head" % rel)
    if not head.lower().startswith(m.group(1).lower()):
        raise SystemExit("ABORT %s measured %s, not the head %s being quoted" % (rel, m.group(1), head[:9]))
    return t


def line_starting(text, prefix, rel, why):
    for l in text.splitlines():
        if l.strip().startswith(prefix):
            return l.strip()
    raise SystemExit("ABORT %s has no line starting %r — %s, so this section cannot be written" % (rel, prefix, why))


def scan_orphans(text, joined):
    """Convict a section that carries a number no record mentions."""
    orphan = sorted({t for t in re.findall(r"\d{2,}", text) if t not in joined})
    if orphan:
        raise SystemExit("ABORT the generated section carries numbers no record mentions: %s — that is a hand-typed "
                         "figure, which is what this tool exists to prevent" % ", ".join(orphan))
    return orphan


def build_section(bundle, head, live=None, pr="2529"):
    """Compose the section from lines the records print. Returns (text, corpus used for the number rule)."""
    live = (live or head).lower()
    s9 = head[:9]
    mrel, crel, arel = MATRIX % s9, CLOSE % s9, ATTRIB % s9
    corpus = {}
    for rel in (mrel, crel, arel):
        t = read_record(bundle, rel, head)
        if t is None:
            raise SystemExit("ABORT %s is not in the bundle, and a head whose records were never parked has no checks "
                             "section that can be written honestly" % rel)
        corpus[rel] = t
    joined = "\n".join(corpus.values())

    verdict = line_starting(corpus[mrel], "VERDICT:", mrel, "the matrix verdict is the headline of this section")
    tally = line_starting(corpus[mrel], "bucket tally:", mrel, "the pass/fail split is read from the check table")
    census = line_starting(corpus[mrel], "jobs ", mrel, "the step census separates a real run from the zero-step shape")
    runline = line_starting(corpus[mrel], "Run ", mrel, "the Actions link has to be quoted, not paraphrased")
    timing = line_starting(corpus[mrel], "started ", mrel, "the run window belongs beside its numbers")
    rows = [l.strip() for l in corpus[mrel].splitlines() if re.match(r"^test \(3\.\d+\)\s+job ", l.strip())]
    if len(rows) != 3:
        raise SystemExit("ABORT %s carries %d per-version rows, expected 3 — refusing to describe a matrix that is not "
                         "fully recorded" % (mrel, len(rows)))
    close_verdict = line_starting(corpus[crel], "VERDICT:", crel, "the wait's own verdict is what proves nothing was left outstanding")
    discovered = line_starting(corpus[crel], "== runs discovered", crel, "the run ids polled must be the ones on this sha")
    attribution = line_starting(corpus[arel], "reds ", arel, "the count of attributed reds is this section's claim about them")
    attrib_verdict = line_starting(corpus[arel], "VERDICT:", arel, "the attribution verdict closes the section")

    per = []
    for r in rows:
        w = r.split()
        name = w[0] + " " + w[1]
        jid = re.search(r"job (\d+)", r).group(1)
        nums = re.search(r"passed (\d+) failed (\d+) errors (\d+) skipped (\d+) warnings (\d+) subtests (\d+) in ([\d.]+)s", r)
        if not nums:
            raise SystemExit("ABORT the row for %s does not carry the full tally, so its counts cannot be quoted" % name)
        per.append((name, jid, nums.groups()))

    parts = [HEADING, ""]
    if live == head:
        parts.append("Read on `%s`, which is this branch's live head as this paragraph was written. Nothing here is "
                     "inherited from an earlier head: the three records quoted were each written against this sha, "
                     "`scripts/watch-ci.py` drops any run whose `headSha` differs from the sha it was given, and "
                     "`scripts/record-ci-green.py` refuses a run whose `headSha` is not the head it was asked about." % s9)
    else:
        parts.append("The records quoted below were each read against `%s`, which was this branch's head when they were "
                     "written. PR #%s is at `%s` now — the commit that adds those records — and that tip has not been "
                     "measured, so no green is claimed for it in this paragraph. Nothing is inherited: "
                     "`scripts/watch-ci.py` drops any run whose `headSha` differs from the sha it was given, and "
                     "`scripts/record-ci-green.py` refuses a run whose `headSha` is not the head it was asked about."
                     % (s9, pr, live[:9]))
    parts.append("")
    parts.append("**Matrix.** " + verdict + ". " + runline + ", " + timing + ". Each row below is that job's own pytest "
                 "summary line, read from `%s`:" % mrel)
    for name, jid, g in per:
        parts.append("  - `%s` job %s: %s passed, failed %s, errors %s, skipped %s, warnings %s, %s subtests, %ss"
                     % (name, jid, g[0], g[1], g[2], g[3], g[4], g[5], g[6]))
    parts.append("")
    parts.append("**Every check on the head.** %s; infrastructure census %s. The wait closed as recorded in `%s`: %s, "
                 "having discovered %s." % (tally, census, crel, close_verdict,
                                            discovered.split(":", 1)[1].strip()))
    parts.append("")
    parts.append("**The three reds.** %s. %s. `%s` is that record: the same contexts fail on commits this branch did not "
                 "author, and the projects they name are deploying, so the reds belong to the deployment app rather than "
                 "to this unit." % (attribution, attrib_verdict, arel))
    parts.append("")
    parts.append("A bundle still cannot park the verdict of the commit that carries it: the records above were read while "
                 "`%s` was the tip, and any later commit needs its own read on GitHub before a check is quoted for it."
                 % s9)
    text = "\n".join(parts)
    # The number rule. The live sha joins the corpus because this run read it off the PR, which is the standard the
    # records meet; nothing else is exempted.
    scan_orphans(text, joined + "\n" + live)
    if not text.startswith(HEADING + "\n\n"):
        raise SystemExit("ABORT the generated heading is not atomic, so the paragraph under it would render as a heading")
    return text, joined + "\n" + live


def replace_section(body, section):
    """Swap the section between its heading and the next `## `. Refuses rather than appending a duplicate heading."""
    if body.count(HEADING) != 1:
        raise SystemExit("ABORT the published body has %d occurrences of %r — refusing to guess which one to rewrite"
                         % (body.count(HEADING), HEADING))
    i = body.index(HEADING)
    j = body.find("\n## ", i + len(HEADING))
    if j == -1:
        j = len(body)
    return body[:i] + section.rstrip("\n") + "\n" + body[j:].lstrip("\n")


def current_body(repo, pr):
    program = shutil.which("gh") or "gh"
    run = subprocess.run([program, "pr", "view", str(pr), "--repo", repo, "--json", "body,headRefOid"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode != 0:
        raise SystemExit("ABORT could not read PR #%s: %s" % (pr, (run.stderr or run.stdout).strip()[:200]))
    data = json.loads(run.stdout)
    return (data.get("body") or "").rstrip("\n"), (data.get("headRefOid") or "").lower()


def is_ancestor(wt, anc, desc):
    """git's own answer, or a refusal. An ancestry question that cannot be measured must not default to True."""
    if not wt:
        raise SystemExit("ABORT no checkout was given, so nothing can decide whether %s is inside %s"
                         % ((anc or "?")[:9], (desc or "?")[:9]))
    r = subprocess.run(["git", "-C", wt, "merge-base", "--is-ancestor", anc, desc], capture_output=True)
    if r.returncode not in (0, 1):
        raise SystemExit("ABORT git could not answer the ancestry question: %s"
                         % (r.stderr or r.stdout).decode("utf-8", "replace").strip()[:160])
    return r.returncode == 0


def selftest(bundle_dir, head, wt=""):
    """Drive the assembler over planted worlds. A tool that has only ever said OK is not a gate."""
    bad = 0
    s9 = head[:9]
    rels = (MATRIX % s9, CLOSE % s9, ATTRIB % s9)

    def fresh_tree(mut=None):
        d = os.path.join(os.environ.get("TEMP", "."), "pbody-selftest-%s" % os.getpid())
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(os.path.join(d, "logs"))
        for rel in rels:
            src = os.path.join(bundle_dir, rel)
            txt = open(src, encoding="utf-8", errors="replace").read() if os.path.isfile(src) else "no head line here\n"
            if mut and rel in mut:
                txt = mut[rel](txt)
            with open(os.path.join(d, rel.replace("/", os.sep)), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(txt)
        return d

    def drive(label, want, want_note, fn):
        got, note = "release", ""
        seen.append(label)
        try:
            fn()
        except SystemExit as e:
            got, note = "refuse", str(e)
        ok = got == want and (not want_note or want_note in note)
        if not ok:
            bad_ref.append(1)
        print("  %-58s want %-8s got %-8s %s -> %s"
              % (label, want, got, note[:70].replace("\n", " "), "ok" if ok else "MISJUDGED"), flush=True)

    bad_ref = []
    seen = []
    drive("real records against the real head", "release", "",
          lambda: build_section(fresh_tree(), head))
    drive("matrix record bound to another sha", "refuse", "measured",
          lambda: build_section(fresh_tree({rels[0]: lambda t: t.replace("Head " + head, "Head " + "b" * 40)}), head))
    drive("matrix verdict line deleted", "refuse", "no line starting 'VERDICT:'",
          lambda: build_section(fresh_tree({rels[0]: lambda t: "\n".join(
              l for l in t.splitlines() if not l.startswith("VERDICT:"))}), head))
    drive("close transcript with no Head line", "refuse", "no `Head <sha>` line",
          lambda: build_section(fresh_tree({rels[1]: lambda t: "SC-33 CI watch, no provenance line.\n"}), head))

    text, corpus = build_section(fresh_tree(), head)
    again, _ = build_section(fresh_tree(), head)
    seen.append("the same inputs assemble identically")
    if text != again:
        bad_ref.append(1)
    print("  %-58s want %-8s | the assembler is byte-identical across runs: %s"
          % ("the same inputs assemble identically", "yes", text == again), flush=True)

    drive("body whose heading is absent", "refuse", "occurrences of",
          lambda: replace_section("## Something else\n\ntext\n", text))
    seeded = replace_section("## Other\n\n" + HEADING + "\n\na\n\n## More\n", text)
    drive("body with the heading twice", "refuse", "occurrences of",
          lambda: replace_section(seeded + "\n" + HEADING + "\n\nb\n", text))

    drive("section carrying the previous head's 9885", "refuse", "numbers no record mentions",
          lambda: scan_orphans(text.replace("9895", "9885"), corpus))
    drive("the same section unmodified", "release", "",
          lambda: scan_orphans(text, corpus))

    tip = ""
    par = ""
    if wt:
        tip = subprocess.run(["git", "-C", wt, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        par = subprocess.run(["git", "-C", wt, "rev-parse", "HEAD^"], capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", tip or "") or not re.fullmatch(r"[0-9a-f]{40}", par or ""):
        bad_ref.append(1)
        seen.append("checkout can answer the ancestry question")
        print("  %-58s want commits  got unreadable  no HEAD/HEAD^ from %s -> MISJUDGED"
              % ("checkout can answer the ancestry question", wt), flush=True)
    else:
        for label, a_, b_, want in (("parent read as inside the tip", par, tip, True),
                                    ("tip read as inside its own parent", tip, par, False)):
            seen.append(label)
            got = is_ancestor(wt, a_, b_)
            ok = got == want
            if not ok:
                bad_ref.append(1)
            print("  %-58s want %-8s got %-8s -> %s"
                  % (label, want, got, "ok" if ok else "MISJUDGED"), flush=True)
        drive("no checkout to ask", "refuse", "no checkout was given",
              lambda: is_ancestor("", par, tip))

    states = len(seen)
    print("states %d | misjudged %d" % (states, len(bad_ref)))
    print("VERDICT: %s" % ("BODY ASSEMBLER JUDGES EVERY PLANTED WORLD" if not bad_ref
                           else "BODY ASSEMBLER MISJUDGED %d WORLD(S)" % len(bad_ref)))
    return 1 if bad_ref else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--repo", default="consttruction-pm/consttruction-pm-platform")
    ap.add_argument("--pr", default="2529")
    ap.add_argument("--wt", default="", help="checkout used to prove a stale record head is inside the live head")
    ap.add_argument("--head", default="", help="the sha the records measured; defaults to the PR's live head")
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true", help="build and diff against the published body, write nothing")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    body, live_head = current_body(a.repo, a.pr)
    if not re.fullmatch(r"[0-9a-f]{40}", live_head or ""):
        raise SystemExit("ABORT the PR's headRefOid did not read back as a 40-char sha (got %r)" % live_head)
    if a.selftest:
        head = (a.head or live_head).lower()
        return selftest(a.bundle, head, a.wt)
    head = (a.head or live_head).lower()
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise SystemExit("ABORT no 40-char head to bind the section to (got %r)" % head)
    if head != live_head and not is_ancestor(a.wt, head, live_head):
        raise SystemExit("ABORT the records measure %s, which is not inside PR #%s's live head %s — the section would "
                         "quote a read for a branch that does not carry it" % (head[:9], a.pr, live_head[:9]))
    text, _ = build_section(a.bundle, head, live_head, a.pr)
    again, _ = build_section(a.bundle, head, live_head, a.pr)
    if text != again:
        raise SystemExit("ABORT the assembler is not idempotent, so its output is not a measurement")
    new = replace_section(body, text)
    print("-- generated section: %d B, sha %s | records head %s | live head %s"
          % (len(text.encode("utf-8")), hashlib.sha256(text.encode("utf-8")).hexdigest()[:12], head[:9], live_head[:9]))
    print(text)
    print("-- new full body: %d B, CR %d, sha %s | changed from published: %s"
          % (len(new.encode("utf-8")), new.count("\r"), hashlib.sha256(new.encode("utf-8")).hexdigest()[:12],
             "yes" if new != body else "no"))
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new + "\n")
        print("WROTE %s" % a.out)
    if a.check:
        return 0
    if a.publish:
        program = shutil.which("gh") or "gh"
        tmp = a.out or os.path.join(os.environ.get("TEMP", "."), "pr-%s-body.md" % a.pr)
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new + "\n")
        run = subprocess.run([program, "pr", "edit", str(a.pr), "--repo", a.repo, "--body-file", tmp],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode != 0:
            raise SystemExit("ABORT gh pr edit failed: %s" % (run.stderr or run.stdout).strip()[:200])
        back, back_head = current_body(a.repo, a.pr)
        if back.rstrip("\n") != new.rstrip("\n"):
            raise SystemExit("ABORT round trip differs: published %d B vs local %d B"
                             % (len(back.encode("utf-8")), len(new.encode("utf-8"))))
        print("PUBLISHED and round-tripped byte-identical at %s (headRefOid still %s)"
              % (datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), back_head[:9]))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
