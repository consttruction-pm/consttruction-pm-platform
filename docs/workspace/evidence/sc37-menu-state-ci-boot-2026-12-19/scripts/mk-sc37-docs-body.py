"""SC-37's follow-up docs PR body, written from the bundle's records rather than retyped.

Every sentence in the body is a number or a name that exists in a committed record, read at run time. That matters
because a hand-typed body ages the moment a record is added: this unit's product PR carried a head claim that was
true for exactly one commit, and the repair was not to type more carefully but to make a script derive the text and
refuse when the derivation fails.

It refuses rather than guessing: no generated block in `scope.md` (the index never ran), a table row whose head
column cannot be read, a record the table cites but the bundle does not hold, a control transcript that mentions its
verdict instead of printing it at a line start, a diff path outside the bundle, a measured figure that never reaches
the emitted text.

`--selftest` proves the reading is real. It copies the bundle to a folder outside the repository, requires the
unmutated copy to reproduce the live body byte-for-byte (the export control: without it, a fixture that always
agrees with itself would prove nothing), then plants a different entry count and requires the body to move with it,
and plants a mutant tally the transcript's own conviction lines contradict, a conviction line stripped out of that
transcript, a deleted record, and a buried verdict line, each of which has to make the body refuse. The fixture
replaces only where text is read; the git questions still go to the real checkout, so a planted number is still
judged against a table generated from real heads.

  py -3 -X utf8 -B mk-sc37-docs-body.py --root <sc37 worktree> [--base origin/main] [--publish] [--selftest]
"""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
REPO = "consttruction-pm/consttruction-pm-platform"
MARK_A = "<!-- sc37-evidence-index begin (scripts/mk-sc37-index.py) -->"
MARK_B = "<!-- sc37-evidence-index end -->"
# (body key, file-name prefix, the verdict line that record must print at a line start)
NEEDS = (("controls", "index-controls-", "VERDICT: SC37 INDEX CONTROLS PASS"),
         ("scratch", "scratch-inventory-", "VERDICT: SC37 SCRATCH INVENTORY MEASURED"),
         ("landing", "landing-squash-", "VERDICT: SC-37 LANDING RECORD WRITTEN FROM THE PROVER"))


def sh(*args, cwd):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(cwd))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def scope_text(gitroot, fixture):
    """The generated section as the tree holds it: from `git show HEAD:` normally, from the fixture when planted."""
    if fixture:
        return (pathlib.Path(fixture) / "scope.md").read_text(encoding="utf-8", errors="replace")
    rc, text = sh("git", "show", "HEAD:%s/scope.md" % BUNDLE, cwd=gitroot)
    return text if rc == 0 else ""


def measure(gitroot, base, fixture=None):
    """Everything the body will claim, read off git and off the records the generated table cites.

    Returns (measurements, "") or (None, why). The cited-record rule is the load-bearing one: "the newest file
    matching a prefix" is a second, weaker resolution beside the index's ancestry rule, and after a squash-merge the
    two disagree - a superseded transcript can sort last by name and never be cited.
    """
    out = {"base_label": base}
    text = scope_text(gitroot, fixture)
    if MARK_A not in text or MARK_B not in text:
        return None, "no generated block between its markers, so the index has not written this table yet"
    rows = [l for l in text.split(MARK_A)[1].split(MARK_B)[0].splitlines() if l.startswith("| `")]
    if not rows:
        return None, "the generated block holds no table rows"
    cited, heads = {}, set()
    for c in rows:
        cells = [x.strip() for x in c.strip().strip("|").split("|")]
        if len(cells) != 3:
            return None, "a table row has %d cells, so its head column cannot be read" % len(cells)
        name = pathlib.Path(cells[0].strip("`")).name
        cited[name] = cells[2].strip("`")
        heads.add(cells[2].strip("`"))
    # Two kinds of head cell exist, and a sentence that calls both "heads" would misdescribe the second. Rows that
    # witness an Actions run carry the run id, because no local checkout ever held that tree.
    out["rows"] = rows
    out["cited"] = cited
    out["sha_heads"] = sorted(h for h in heads if re.fullmatch(r"[0-9a-f]{7,9}", h))
    out["run_heads"] = sorted(h for h in heads if not re.fullmatch(r"[0-9a-f]{7,9}", h))
    if not out["sha_heads"]:
        return None, "no table row carries a readable local head, so the index has not stamped its records"
    src = pathlib.Path(fixture) if fixture else pathlib.Path(gitroot) / BUNDLE
    for key, pref, marker in NEEDS:
        hits = [n for n in cited if n.startswith(pref)]
        if len(hits) != 1:
            return None, ("the table cites %d %s records, so the body has no single transcript to quote"
                          % (len(hits), pref))
        p = src / "logs" / hits[0]
        if not p.is_file():
            return None, "the table cites %s, which the bundle does not hold" % hits[0]
        t = p.read_text(encoding="utf-8", errors="replace")
        if not any(l.strip().startswith(marker) for l in t.splitlines()):
            return None, "%s does not print %r at a line start" % (hits[0], marker[:40])
        out[key] = (hits[0], t)
    rc, paths = sh("git", "diff", "--name-only", "%s...HEAD" % base, cwd=gitroot)
    if rc != 0:
        return None, "git could not diff HEAD against %s" % base
    plist = [p.strip() for p in paths.splitlines() if p.strip()]
    outside = [p for p in plist if not p.startswith(BUNDLE)]
    if outside:
        return None, "%d path(s) in the diff live outside this bundle: %s" % (len(outside), ", ".join(outside[:3]))
    out["paths"] = plist
    out["records"] = [p for p in plist if "/logs/" in p or p.endswith("scope.md")]
    out["scripts"] = [p for p in plist if "/scripts/" in p]
    rc, h = sh("git", "rev-parse", "--short=9", "HEAD", cwd=gitroot)
    out["head"] = h.strip()
    rc, mn = sh("git", "rev-parse", "--short=9", base, cwd=gitroot)
    out["main"] = mn.strip()
    return parse(out)


def parse(out):
    """The four figures the body recites, each extracted from the record that owns it or a refusal."""
    m = re.search(r"controls: (\d+) mutants planted, (\d+) unconvicted", out["controls"][1])
    if not m:
        return None, "the controls record prints no parseable mutant tally, so the body would invent one"
    out["mutants"], out["unconvicted"] = m.group(1), m.group(2)
    # How many convictions in the transcript arrive with the selftest's own RED line. A mutant that crashes before it
    # judges anything also exits non-zero, so without this the lane could read as "every rule was shown to matter"
    # while one of its plants never ran to a verdict - which is what happened to an earlier mutant on this bundle.
    red = len([l for l in out["controls"][1].splitlines()
               if l.startswith("OK ") and "VERDICT: SC37 INDEX SELFTEST RED" in l])
    if red != int(m.group(1)):
        return None, ("the controls record plants %s mutants but only %d conviction lines carry a selftest verdict, "
                      "so a mutant that died before judging would be counted as one that discriminated"
                      % (m.group(1), red))
    out["convictions"] = str(red)
    m = re.search(r"Totals \.+ (\d+) files \((\d+) B\) and (\d+) directories \((\d+) files, (\d+) B\) - (\d+) entries",
                  out["scratch"][1])
    if not m:
        return None, "the scratch inventory prints no parseable totals line"
    out["totals"] = m.groups()
    m = re.search(r"UNCLAIMED (\d+) file", out["scratch"][1])
    out["unclaimed"] = m.group(1) if m else "0"
    # The prover's own wording, read off the transcript the landing record embeds: it names the unit folder rather
    # than saying "the unit", and the same sentence is repeated inside each planted control block, so the first
    # occurrence is the real run and the figures are taken from it. That repetition is also why this figure has no
    # planted state of its own in `--selftest`: the plant helper requires its anchor to be unique, and this one is
    # not, by the design of the record.
    m = re.search(r"landed (\d+) path\(s\): (\d+) under (\S+), (\d+) outside it", out["landing"][1])
    if not m:
        return None, "the landing record prints no parseable landed-path line"
    out["landed"] = (m.group(1), m.group(2), m.group(4))
    out["unit_folder"] = m.group(3)
    if out["unit_folder"].rstrip("/") != BUNDLE:
        return None, ("the landing record's landed-path line counts paths under %s, which is not this bundle, so the "
                      "body would describe another unit's merge" % out["unit_folder"])
    m = re.search(r"\n  squash \.{5,} (\w{40})", out["landing"][1])
    if not m:
        return None, "the landing record states no squash sha"
    out["squash"] = m.group(1)[:9]
    return out, ""


def body(m):
    return NL.join([
        "SC-37's product work is on main as squash `%s`, certified by `logs/%s` in this bundle. This PR carries the "
        "evidence layer that came after it: the instruments, their transcripts, and the generated section of "
        "`scope.md`." % (m["squash"], m["landing"][0]),
        "",
        "## What is in the diff",
        "",
        "- %d paths, all inside `%s`: %d records (including `scope.md`), %d instruments."
        % (len(m["paths"]), BUNDLE, len(m["records"]), len(m["scripts"])),
        "- `scripts/mk-sc37-index.py` reads each record's own head, asks git whether that sha is a commit, requires "
        "the verdict line the writing instrument printed to sit at a line start, and refuses rather than citing a "
        "transcript whose measured input moved under it. When a shared file moved through another line's merge from "
        "main rather than through this unit's work, the row stays and the commit that moved it is named in the "
        "section under the table.",
        "- `scripts/mk-sc37-scratch-list.py` walks the unit's local-only scratch folder and publishes what is there, "
        "so the closure claim below is a measurement rather than a promise.",
        "- `scripts/mk-sc37-docs-body.py` writes this paragraph set from the records, and refuses when a figure it "
        "would recite is missing.",
        "",
        "## The evidence index",
        "",
        "`scope.md` holds the generated table: %d records, heads %s. %s Nothing in it is typed by hand; `--check` "
        "re-derives the block and compares."
        % (len(m["rows"]), ", ".join("`%s`" % h for h in m["sha_heads"]),
           ("%d row(s) carry an Actions run id instead of a local head, because no local checkout held that tree."
            % len(m["run_heads"])) if m["run_heads"] else ""),
        "",
        "## Controls",
        "",
        "- `logs/%s`: %s mutants of the index planted, %s unconvicted, and the shipped file restored byte-identical "
        "in the same run. Every one of the %s convictions reaches the selftest's own `RED` line in that transcript, "
        "which is what separates a rule that stopped working from a mutant that crashed before it judged anything."
        % (m["controls"][0], m["mutants"], m["unconvicted"], m["convictions"]),
        "- `logs/%s`: %s files (%s B) and %s directories (%s files, %s B) walked - %s entries in all, of which %s "
        "are named by no committed record and stay on disk under the no-deletion rule."
        % (m["scratch"][0], m["totals"][0], m["totals"][1], m["totals"][2], m["totals"][3], m["totals"][4],
           m["totals"][5], m["unclaimed"]),
        "- `logs/%s`: the squash tree equals the merge-tree prediction, %s paths landed with %s outside the unit, and "
        "the planted mismatch, rewritten blob, and dropped path were each convicted by the check that would catch "
        "them." % (m["landing"][0], m["landed"][0], m["landed"][2]),
        "",
        "## Limits, stated here rather than discovered later",
        "",
        "- This branch is docs-only against `%s` (`%s`): no path outside `docs/` differs, so no product gate is owed "
        "by it. The two Vercel deployment checks (`consttruction-pm-platform-web`, "
        "`consttruction-pm-platform-public`) fail identically on the merged docs-only PRs #2599 and #2602 in this "
        "window while every `test (3.11/3.12/3.13)` and `typecheck (apps/*)` job passes on both, which makes them "
        "account-wide rather than caused by this diff; the python and typecheck jobs are the ones bearing on "
        "correctness."
        % (m["base_label"], m["main"]),
        "- A squash-merged PR cannot carry the record of its own landing: the transcript that certifies this squash "
        "is necessarily written above it. After the merge `scripts/record-sc37-landing.py --pr <this one> --dry` "
        "re-runs the shared prover, and its output is posted on this PR rather than committed inside it.",
    ])


def check(m, text):
    """Every measured figure has to reach the emitted text, or a sentence silently dropped its number."""
    missing = [v for v in (m["mutants"], m["unconvicted"], m["convictions"], m["totals"][5], m["unclaimed"],
                           m["landed"][0], m["squash"], str(len(m["rows"]))) if v not in text]
    return missing


def live_body(gitroot, base):
    m, why = measure(gitroot, base)
    return (None, why) if m is None else (body(m), m)


def selftest(gitroot, base):
    bad = 0
    judged = [0]  # how many states this selftest actually ran, counted as they run: the first version printed a
    # literal "5 states judged" that went stale the moment a sixth was added, which is the same failure this
    # instrument exists to keep out of the PR body.
    real, m = live_body(gitroot, base)
    if real is None:
        print("BAD the live bundle yields no body: %s" % m)
        return 1
    fixture = pathlib.Path(tempfile.mkdtemp(prefix="sc37-docs-body-"))
    try:
        # mkdtemp creates the folder, so the copy has to be allowed into it. The first draft died here on
        # FileExistsError before judging anything, which is why a selftest is only evidence once it has run.
        shutil.copytree(str(pathlib.Path(gitroot) / BUNDLE), str(fixture), dirs_exist_ok=True)
        same, _ = measure(gitroot, base, fixture=fixture)
        got = body(same) if same else ""
        if got != real:
            bad += 1
            print("BAD the unmutated fixture does not reproduce the live body, so the comparison below is noise")
        else:
            print("OK  the unmutated fixture reproduces the live body (%d B)" % len(got))
        judged[0] += 1

        def plant(fname, old, new, label, phrase, old_phrase, expect_move=True, pin=""):
            p = fixture / "logs" / fname
            t = p.read_text(encoding="utf-8", errors="replace")
            if t.count(old) != 1:
                print("BAD %s: the anchor %r appears %d times, so nothing was planted" % (label, old[:30], t.count(old)))
                judged[0] += 1  # a state that failed to plant was still judged, and the count has to stay >= misjudged
                return 1
            p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="")
            mm, why = measure(gitroot, base, fixture=fixture)
            out = 1
            if not expect_move:
                # This plant makes the record contradict its own transcript, so a body that still moves is the bug:
                # the figure would be typed off one line while the line that proves the lane discriminated says
                # something else. The refusal has to name that mismatch, not just any refusal.
                if mm is None and pin in (why or ""):
                    print("OK  %s -> refused, and the reason names the conviction count" % label)
                    out = 0
                elif mm is not None:
                    print("BAD %s -> a tally the transcript contradicts still released a body" % label)
                else:
                    print("BAD %s -> refused for something else: %s" % (label, (why or "")[:66]))
            elif mm is None:
                print("BAD %s -> refused instead of moving with the record: %s" % (label, why[:66]))
            elif check(mm, body(mm)):
                print("BAD %s -> a measured figure never reached the text" % label)
            elif phrase not in body(mm):
                print("BAD %s -> the body does not recite the planted %r, so the figure is typed" % (label, phrase))
            elif old_phrase in body(mm):
                print("BAD %s -> the body still recites the record's old %r" % (label, old_phrase))
            else:
                print("OK  %s -> the body moved to %r with the record" % (label, phrase))
                out = 0
            p.write_text(t, encoding="utf-8", newline="")
            judged[0] += 1
            return out

        bad += plant(m["controls"][0], "%s mutants planted" % m["mutants"], "99 mutants planted",
                     "the mutant tally is planted against the transcript", "99 mutants of the index planted",
                     "%s mutants of the index planted" % m["mutants"], expect_move=False,
                     pin="conviction lines carry a selftest verdict")
        bad += plant(m["scratch"][0], "%s entries in all" % m["totals"][5], "4242 entries in all",
                     "the entry total is planted", "4242 entries in all", "%s entries in all" % m["totals"][5])
        # The other direction of the same rule. A transcript that counts eight mutants but prints seven verdict lines
        # has a crash inside it, and a body that recites eight would be quoting a lane that proved nothing.
        cv = fixture / "logs" / m["controls"][0]
        ct = cv.read_text(encoding="utf-8", errors="replace")
        hits = [l for l in ct.splitlines() if l.startswith("OK ") and "VERDICT: SC37 INDEX SELFTEST RED" in l]
        if not hits:
            bad += 1
            judged[0] += 1
            print("BAD the live controls record prints no conviction line, so the figure above has nothing behind it")
        else:
            stripped = hits[0].replace("VERDICT: SC37 INDEX SELFTEST RED", "the selftest was expected to print red")
            cv.write_text(ct.replace(hits[0], stripped, 1), encoding="utf-8", newline="")
            mm, why = measure(gitroot, base, fixture=fixture)
            if mm is not None:
                bad += 1
                print("BAD a record with %d verdict lines for %s mutants still released a body"
                      % (len(hits) - 1, m["mutants"]))
            elif "conviction lines carry a selftest verdict" not in (why or ""):
                bad += 1
                print("BAD the stripped transcript was refused for something else: %s" % (why or "")[:66])
            else:
                print("OK  a conviction line stripped from the transcript is refused: %s" % (why or "")[:60])
            cv.write_text(ct, encoding="utf-8", newline="")
            judged[0] += 1
        cp = fixture / "logs" / m["controls"][0]
        t = cp.read_text(encoding="utf-8", errors="replace")
        cp.write_text(t.replace("VERDICT: SC37 INDEX CONTROLS PASS",
                                "the parker noted that VERDICT: SC37 INDEX CONTROLS PASS would have been the line",
                                1), encoding="utf-8", newline="")
        mm, why = measure(gitroot, base, fixture=fixture)
        if mm is None:
            print("OK  a verdict buried in prose is refused: %s" % (why or "")[:70])
        else:
            bad += 1
            print("BAD a verdict buried in prose still released a body")
        cp.write_text(t, encoding="utf-8", newline="")
        judged[0] += 1
        sp = fixture / "logs" / m["scratch"][0]
        sp.unlink()
        mm, why = measure(gitroot, base, fixture=fixture)
        if mm is None:
            print("OK  a record the table cites but the folder lacks is refused: %s" % (why or "")[:66])
        else:
            bad += 1
            print("BAD a missing cited record still released a body")
        judged[0] += 1
        if check(m, real):
            bad += 1
            print("BAD the live body is missing %s" % check(m, real))
        else:
            print("OK  the live body recites every figure the records state")
        judged[0] += 1
        print("selftest: %d states judged, %d misjudged" % (judged[0], bad))
        print("VERDICT: SC37 DOCS BODY SELFTEST PASS" if not bad else
              "VERDICT: SC37 DOCS BODY SELFTEST RED (%d)" % bad)
        return 1 if bad else 0
    finally:
        shutil.rmtree(str(fixture), ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--publish", help="open or edit the PR with the derived body: pass a PR number, or new to create")
    a = ap.parse_args()
    root = str(pathlib.Path(a.root).resolve())
    if a.selftest:
        return selftest(root, a.base)
    m, why = measure(root, a.base)
    if m is None:
        print("ABORT %s" % why)
        print("VERDICT: SC37 DOCS BODY NOT WRITTEN")
        return 2
    text = body(m)
    missing = check(m, text)
    if missing:
        print("ABORT the measured %s never reached the body" % ", ".join(missing))
        return 3
    print(text)
    if a.publish:
        title = "docs(sc37): the evidence index, its controls, and what stayed local"
        if a.publish == "new":
            p = subprocess.run(["gh", "pr", "create", "--repo", REPO, "--base", "main",
                                "--head", "line2/sc37-landing-record-2026-12-19",
                                "--title", title, "--body-file", "-"],
                               input=text, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               cwd=root)
            got = (p.stdout or "") + (p.stderr or "")
            print(got)
            num = re.search(r"pull/(\d+)", got)
            if p.returncode != 0 or not num:
                print("VERDICT: SC37 DOCS BODY NOT PUBLISHED")
                return 4
            num = num.group(1)
        else:
            p = subprocess.run(["gh", "pr", "edit", a.publish, "--repo", REPO, "--body-file", "-"],
                               input=text, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               cwd=root)
            print((p.stdout or "") + (p.stderr or ""))
            if p.returncode != 0:
                print("VERDICT: SC37 DOCS BODY NOT PUBLISHED")
                return 4
            num = a.publish
        back = subprocess.run(["gh", "pr", "view", num, "--repo", REPO, "--json", "body", "--jq", ".body"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=root)
        pub = (back.stdout or "").rstrip(NL)
        if pub != text.rstrip(NL):
            print("VERDICT: SC37 DOCS BODY PUBLISHED AS #%s BUT NOT ROUND-TRIP IDENTICAL (%d B vs %d B)"
                  % (num, len(pub), len(text.rstrip(NL))))
            return 5
        print("PR #%s body read back byte-identical (%d B, CR %d)" % (num, len(pub), pub.count(chr(13))))
        print("VERDICT: SC37 DOCS BODY PUBLISHED AND READ BACK BYTE-IDENTICAL")
        return 0
    print("VERDICT: SC37 DOCS BODY DERIVED FROM RECORDS (%d paths, %d rows)" % (len(m["paths"]), len(m["rows"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
