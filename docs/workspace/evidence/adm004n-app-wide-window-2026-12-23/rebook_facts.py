"""ADM-004n: collect the numbers the documentary booking is allowed to state.

Every figure is read from the artifact or the transcript that produced it - the served walk's
``witness.json``, the two tsx logs, ``plants_run26.log``, and the documentary files themselves for their own
row censuses - because the previous booking was written from a transcript read in a terminal, and three of its
citations had moved by the time the row landed. This script changes nothing: it prints the fact table, saves it
to ``D:/Temp/adm004n/rebook_facts.json`` for the re-stamp script, and asserts the shapes a booking must not get
wrong (nine plants with none still green, origin/main an ancestor of the head, the walk's own head equal to the
tested code sha, nothing under ``apps/web/`` moved between the walked head and the booked head but this harness's
comment block, the register's last row being this unit's, and the Help-topic ledger still holding the buckets and
the row verdicts the row restates).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004n")
MATRIX = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
DECISIONS = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
ARTIFACT = REPO / "apps/web/e2e/artifacts/adm004n-application-wide-prefs-v26/witness.json"
STEM = "adm004n-application-wide-prefs-v26"


def git(*args: str) -> subprocess.CompletedProcess:
    # the harness and the docs carry em-dashes and arrows, so the diff text is read as utf-8 rather than as the
    # console's cp1252; a decode failure here would surface as `stdout is None` several lines later, far from the cause
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def counts(path: Path) -> tuple[int, int, int]:
    text = path.read_text(encoding="utf-8", errors="replace")
    grab = lambda key: int(re.search(rf"^ℹ {key} (\d+)$", text, re.M).group(1))  # noqa: E731
    return grab("tests"), grab("pass"), grab("fail")


def static_legs(ref: str, rel: str) -> int:
    """How many legs the file itself declares at `ref`, counted from the git object rather than from memory.

    The row's "190 before the unit" is the one figure about this unit's size that the transcripts cannot print,
    so it is read out of the base tree here; it also cross-checks the runner, because a file whose `test(` count
    disagrees with the `ℹ tests` line means the suite nests and the booked sentence needs rethinking.
    """
    out = git("show", f"{ref}:{rel}").stdout
    return out.count("\ntest(") + (1 if out.startswith("test(") else 0)


def main() -> int:
    def apps_web_gap(head: str) -> list[str]:
        """Files under `apps/web/` whose bytes differ between `head` and HEAD.

        This is the whole of what a booked served walk needs to still describe the tree it is booked on: nothing the
        browser executed may differ. A rebase moves the branch's own shas, so the walk that is honest at the new head
        is the one that ran at it, and the count below is what says so.
        """
        return [m for m in git("diff", "--name-only", head, "HEAD", "--", "apps/web/").stdout.splitlines() if m]

    sys.path.insert(0, str(OUT))
    from header_walk import strip_comments
    harness_rel = f"apps/web/e2e/{STEM}.mjs"

    def witness_ok(head: str) -> bool:
        """Whether a walk served at `head` still describes this tree.

        Ancestry is not the test - a rebase rewrites the branch's own shas, and the walk that found the defects is
        then unreachable while its bytes are untouched. The test is that nothing under `apps/web/` the browser
        executed differs from HEAD, save this harness's comment block, which cannot change what ran.
        """
        gap = apps_web_gap(head)
        if any(m != harness_rel for m in gap):
            print(f"candidate refused (head {head[:9]}): {len(gap)} file(s) under apps/web/ differ from HEAD: {', '.join(gap[:4])}")
            return False
        if gap and strip_comments(git("show", f"{head}:{harness_rel}").stdout) != strip_comments(git("show", f"HEAD:{harness_rel}").stdout):
            print(f"candidate refused (head {head[:9]}): the harness moved executed bytes, not just its header")
            return False
        return True

    candidates = [("the tracked tree's own artifact", ARTIFACT), ("the local walk in the scratch directory", OUT / "witness_final.json")]
    candidates += [(f"the Actions witness of run {p.stem[len('witness_ci'):]}", p) for p in sorted(OUT.glob("witness_ci*.json"))]
    scored = []
    for label, path in candidates:
        if not path.is_file():
            continue
        d = json.loads(path.read_text(encoding="utf-8"))
        if d.get("status") != "passed" or d.get("failed"):
            print(f"candidate refused ({label}): {d.get('status')}, failed={d.get('failed')}")
            continue
        if d["gitHead"] != d["testedCodeSha"]:
            print(f"candidate refused ({label}): gitHead != testedCodeSha")
            continue
        if not witness_ok(d["gitHead"]):
            continue
        scored.append((len(apps_web_gap(d["gitHead"])), d["capturedAt"], label, path, d))
    assert scored, "no served-walk artifact here both passed and describes this tree under apps/web/"
    # fewest files between the walked tree and this one, and among equals the newest run
    scored.sort(key=lambda t: t[1], reverse=True)
    scored.sort(key=lambda t: t[0])
    for g, at, label, path, d in scored:
        print(f"candidate ({label}): head {d['gitHead'][:9]} at {at}, {g} file(s) under apps/web/ differ from HEAD [{path.name}]")
    gap_files, _, booked_from, booked_artifact, report = scored[0]
    # the booking names the transcript that pairs with the artifact it chose, because the row quotes the harness's own
    # output lines (the gap census, the per-scenario PASS lines) and those live in the log rather than the JSON
    booked_ci = booked_from.rsplit("run ", 1)[1] if booked_from.startswith("the Actions witness") else ""
    if booked_ci:
        booked_log = OUT / f"witness_ci{booked_ci}.log"
    elif booked_artifact == ARTIFACT:
        booked_log = REPO / f"apps/web/e2e/artifacts/{STEM}.mjs.log"
    else:
        booked_log = OUT / "witness_final.log"
    assert booked_log.is_file() and booked_log.stat().st_size > 200, f"no transcript beside the booking witness: {booked_log}"
    print(f"booking witness: {booked_from}, artifact {booked_artifact.name}, transcript {booked_log.name}")
    scen = {s["id"]: s for s in report["scenarios"]}
    assert report["status"] == "passed" and report["failed"] == 0, report["status"]
    assert report["gitHead"] == report["testedCodeSha"], "the bundle was not rebuilt at the walked head"
    log = git("log", "--format=%h %s", "origin/main..HEAD").stdout.strip().splitlines()
    commits = dict(reversed([l.split(" ", 1) for l in log]))
    roles = {
        "dto": next(s for s in commits.values() if s.startswith("feat(web): the Admin Preferences client learns")),
        "dialog": next(s for s in commits.values() if s.startswith("feat(web): the Admin Preferences dialog reaches")),
        "fix": next(s for s in commits.values() if s.startswith("fix(web): the rebuilt Administration window")),
        "harness": next(s for s in commits.values() if s.startswith("test(e2e): witness the organization")),
        "booking": next(s for s in commits.values() if s.startswith("docs(qa): book ADM-004n")),
        "carrier": next(s for s in commits.values() if s.startswith("refactor(web): one carrier")),
        "gap": next(s for s in commits.values() if "read the Administration window only after" in s),
        "tally": next(s for s in commits.values() if "tally the paints the observer collapses" in s),
        "sync": next(s for s in commits.values() if s.startswith("test(e2e): name the carrier")),
        "recite": next(s for s in commits.values() if s.startswith("docs(web): re-point ADM-004n's citations")),
        "anchors": next(s for s in commits.values() if s.startswith("docs(web): re-point ADM-004n's anchors")),
        "cites": next(s for s in commits.values() if s.startswith("test(e2e): point ADM-004n's harness citations")),
        "header": next(s for s in commits.values() if s.startswith("test(e2e): book ADM-004n's harness header")),
        "header_rules": next(s for s in commits.values()
                             if s.startswith("test(e2e): keep ADM-004n's harness header on figures")),
        "header_ci": next(s for s in commits.values()
                          if s.startswith("test(e2e): put the CI witness inside")),
        "marks_reporter": next(s for s in commits.values()
                               if s.startswith("test(e2e): name the instrument that prints ADM-004n's marks")),
    }
    assert git("merge-base", "--is-ancestor", "origin/main", "HEAD").returncode == 0, "head is not on main"
    # the row distinguishes the commits that carry code from the ones that only re-book prose, and counts them
    # from the same `git log` it names the commits by rather than from a memory of how many there were. A commit
    # under `apps/web/` that moves comment lines only is counted apart from the ones that move executable bytes,
    # because the harness header was restamped after the walk and the row has to say which of the two happened.
    names = git("log", "--format=%x1e%h", "--name-only", "origin/main..HEAD").stdout.split(chr(30))
    src, only_comments, prose, prose_shas = 0, 0, 0, []
    for chunk in names:
        fields = [l.strip() for l in chunk.splitlines() if l.strip()]
        if not fields:
            continue
        touched = fields[1:]
        if not any(t.startswith("apps/web/") for t in touched):
            prose += 1
            prose_shas.append(fields[0])
            continue
        short = fields[0]
        stray = [l for l in git("show", "--format=", "-U0", short, "--", "apps/web/").stdout.splitlines()
                 if l[:1] in "+-" and not l[1:].startswith(" *") and not l.startswith(("+++", "---"))]
        if stray:
            src += 1
        else:
            only_comments += 1
    assert src + only_comments + prose == len(commits), (src, only_comments, prose, len(commits))
    # what stands between the head the walk served and the head the row books: the walk's artifact prints one sha,
    # the PR merges another, and the row is only honest if the gap is prose plus this harness's comment block - or,
    # when the witness ran on the head the register is booked on, no gap at all. The comment definition comes from
    # the instrument that edits that header, so both scripts mean the same thing.
    sys.path.insert(0, str(OUT))
    from header_walk import strip_comments
    harness_rel = f"apps/web/e2e/{STEM}.mjs"
    gap = apps_web_gap(report["gitHead"])
    assert len(gap) == gap_files, (len(gap), gap_files)
    assert all(m == harness_rel for m in gap), gap
    harness_walked = git("rev-parse", f"{report['gitHead']}:{harness_rel}").stdout.strip()[:9]
    harness_head = git("rev-parse", f"HEAD:{harness_rel}").stdout.strip()[:9]
    executable_held = (strip_comments(git("show", f"{report['gitHead']}:{harness_rel}").stdout)
                       == strip_comments(git("show", f"HEAD:{harness_rel}").stdout))
    assert executable_held, "the harness moved executable bytes after the walk, so the booked walk is not this tree's"
    walked_is_ancestor = git("merge-base", "--is-ancestor", report["gitHead"], "HEAD").returncode == 0
    print(f"the walked head is an ancestor of HEAD: {walked_is_ancestor}")
    assert git("cat-file", "-e", f"{report['gitHead']}^{{commit}}").returncode == 0, "the walked head is not a commit this repo has"
    # the product half of the same proof. The harness is compared comment-stripped because a comment cannot change what
    # ran; the three files under apps/web/src are compared whole, because those bytes are the unit's subject and a walk
    # that served different product would be a witness of some other tree. Printed per blob rather than as a directory
    # hash so a reader can run `git rev-parse <head>:<path>` on the line they are checking.
    SRC_PATHS = ["apps/web/src/main.ts", "apps/web/src/workspace-administration.ts",
                 "apps/web/src/workspace-administration.test.ts"]
    walk_blobs = {p.rsplit("/", 1)[-1]: git("rev-parse", f"{report['gitHead']}:{p}").stdout.strip()[:9] for p in SRC_PATHS}
    head_blobs = {p.rsplit("/", 1)[-1]: git("rev-parse", f"HEAD:{p}").stdout.strip()[:9] for p in SRC_PATHS}
    assert walk_blobs == head_blobs, (walk_blobs, head_blobs)
    print("product blobs identical at the walked head and at HEAD:", " ".join(walk_blobs.values()))
    # how the pair the header used to quote moved, read out of the commit that removed the quote: the artifact of the
    # earlier pass does not survive, so the sentence's witness is that message rather than a second JSON, and the
    # booking has to say which of the two it is leaning on.
    sha_of = {subject: sha for sha, subject in commits.items()}
    rules_msg = " ".join(git("log", "-1", "--format=%B", sha_of[roles["header_rules"]]).stdout.split())
    now_pair = re.search(r"recorded (\d+) tab-carrying paints collapsing to (\d+) mark", rules_msg)
    was_pair = re.search(r"the pass it replaced recorded (\d+) paints, (\d+) marks and (no gap read|[\w-]+ gap read)",
                         rules_msg)
    assert now_pair and was_pair, rules_msg[:200]
    print(f"{roles['header_rules']} books the pair move: {was_pair.group(0)} -> {now_pair.group(0)}")
    plants = (OUT / "plants_final.log").read_text(encoding="utf-8", errors="replace")
    # `tsc --noEmit` prints one line when it is clean, so the size gate is per file: what a typecheck transcript has
    # to carry is the command's own banner, while the walk and the legs have to carry their scenario and count lines
    for name, minimum in (("typecheck_final.log", 20), ("witness_final.log", 200), (booked_log.name, 200),
                          ("legs_run28.log", 200), ("legs_run30.log", 200), ("plants_run26.log", 200)):
        assert (OUT / name).is_file() and (OUT / name).stat().st_size > minimum, name
    assert re.search(rf"^{report['passed']}/{report['passed']} scenarios passed$",
                     booked_log.read_text(encoding="utf-8", errors="replace"), re.M), "the booking transcript does not print its own pass count"
    assert plants.count("RED: ") == 9 and "STILL GREEN" not in plants and "SKIP " not in plants
    assert "restored byte-identically" in plants
    # which head each local transcript measured, because a rebase moves the head a run was taken at. The two
    # light legs write their own record; the plant and typecheck transcripts carry no head line, so what the row
    # can lean on is what they print: the plant transcript names the three blobs it reddened, and the archive
    # copies taken before the rebase are byte-identical to them.
    m_legs = re.search(r"^head=(\w{9})", (OUT / "legs_head.log").read_text(encoding="utf-8", errors="replace"), re.M)
    assert m_legs, "legs_head.log prints no head"
    legs_run_head = m_legs.group(1)
    # The selector audit is static, so rebase #16 re-took it on the tip this row rides instead of citing the copy
    # measured at `3cab9f6da`, which line 3's #2779 had already overtaken by four audit legs. Two heads therefore
    # belong to two transcripts, and the booked sentence has to say so: `selectors_head16.log` carries the audit's
    # own head, and the claim is only honest while the audit file itself is unchanged between that head and HEAD.
    selectors_run_head = ""
    sel_rec = OUT / "selectors_head16.log"
    if sel_rec.is_file():
        m_sel = re.search(r"^head=(\w{9})", sel_rec.read_text(encoding="utf-8", errors="replace"), re.M)
        assert m_sel, "selectors_head16.log prints no head"
        selectors_run_head = m_sel.group(1)
        assert git("merge-base", "--is-ancestor", selectors_run_head, "HEAD").returncode == 0, selectors_run_head
        assert not git("diff", "--name-only", selectors_run_head, "HEAD",
                       "--", "apps/web/e2e/harness-selectors.test.mjs").stdout.strip(), \
            "the booked selector transcript was taken on a tree whose audit file HEAD no longer carries"
        assert re.search(r"^selectors exit=0 pass \d+ fail 0$",
                         sel_rec.read_text(encoding="utf-8", errors="replace"), re.M), "the selector re-run is not green"
    plant_blobs = dict(re.findall(r"(main\.ts|workspace-administration(?:\.test)?\.ts) sha (\w{9})", plants))
    assert len(plant_blobs) == 3, plant_blobs
    for rel, sha in sorted(plant_blobs.items()):
        at_head = git("rev-parse", f"HEAD:apps/web/src/{rel}").stdout.strip()[:9]
        assert at_head == sha, (rel, sha, at_head)
    pb = (OUT / "plants_final.log").read_bytes()
    plants_prior = next((re.search(r"_(\w{9})\.log$", p.name).group(1)
                         for p in sorted(OUT.glob("plants_final_*.log")) if p.read_bytes() == pb), "")
    assert plants_prior and plants_prior not in commits, ("the plant archive names no lost head", plants_prior)
    tc = (OUT / "typecheck_final.log").read_bytes()
    typecheck_twins = sum(1 for p in OUT.glob("typecheck_run*.log") if p.read_bytes() == tc)
    print(f"legs measured at {legs_run_head}; selector audit measured at "
          f"{selectors_run_head or legs_run_head}; plants/typecheck byte-identical to the copies taken at "
          f"{plants_prior}, a head this branch no longer carries, on three product blobs HEAD still carries; "
          f"typecheck clean with {typecheck_twins} identical earlier transcripts")
    dialog_legs = counts(OUT / "legs_final.log")
    selector_legs = counts(OUT / "selectors_final.log")
    assert dialog_legs[1:] == (dialog_legs[0], 0) and selector_legs[1:] == (selector_legs[0], 0)
    matrix_lines = MATRIX.read_text(encoding="utf-8", newline="").replace("\r\n", "\n").split("\n")
    start = next(i for i, l in enumerate(matrix_lines) if l.startswith("### 2.1 "))
    end = next(i for i, l in enumerate(matrix_lines) if i > start and l.startswith("### 2.2 "))
    matrix_rows = [l for l in matrix_lines[start:end] if re.match(r"^\| 2026-\d\d-\d\d ", l)]
    # the two "before the unit" figures, read out of the base tree: the dialog suite's own leg count and the
    # selector audit's, the latter expected to be unchanged because this unit adds no selector audit
    legs_before = static_legs("origin/main", "apps/web/src/workspace-administration.test.ts")
    legs_here = static_legs("HEAD", "apps/web/src/workspace-administration.test.ts")
    sel_before = static_legs("origin/main", "apps/web/e2e/harness-selectors.test.mjs")
    sel_here = static_legs("HEAD", "apps/web/e2e/harness-selectors.test.mjs")
    assert legs_here == dialog_legs[0], (legs_here, dialog_legs[0])
    assert sel_here == selector_legs[0] == sel_before, (sel_here, sel_before, selector_legs[0])
    assert legs_before < legs_here, (legs_before, legs_here)
    # the row names two earlier legs transcripts and the first plant transcript as agreeing with the booked ones, so
    # the agreement is read out of those files rather than remembered: a restamp that moves a count has to move the
    # sentence with it, and this is the check that tells it to
    for name in ("legs_run28.log", "legs_run30.log"):
        assert counts(OUT / name)[0] == dialog_legs[0], (name, counts(OUT / name), dialog_legs)
    early = (OUT / "plants_run26.log").read_text(encoding="utf-8", errors="replace")
    assert early.count("RED: ") == plants.count("RED: ") and "STILL GREEN" not in early and "SKIP " not in early, \
        (early.count("RED: "), plants.count("RED: "))
    register_lines = [l for l in REGISTER.read_text(encoding="utf-8", newline="").replace("\r\n", "\n").split("\n") if l.strip()]
    assert register_lines[-1].split("\t")[0] == STEM, register_lines[-1][:60]

    # the Help-topic census the row restates, read out of the ledger at this head rather than copied from D-720's
    # booking, and the family the row names derived from the section column instead of typed as row numbers: the
    # section is what the sentence is about, and a rebase that inserts a row above would otherwise leave the numbers
    # pointing at somebody else's topic while every word still read true
    from ledgercensus import LEDGER as LED, blob as ledger_blob, buckets as ledger_split
    SECTION = "Defining Administrative Preferences"
    raw = ledger_blob("HEAD")
    verdicts, scored, vcol = ledger_split(raw)
    body = [l for l in raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n") if l.strip()]
    header, lines_at_head = body[0].split("\t"), body[1:]
    scol = next(i for i, name in enumerate(header) if name.strip() == "help_section")
    row_verdicts, row_family = {}, []
    for n, line in enumerate(lines_at_head, 1):
        cells = line.split("\t")
        if len(cells) > max(vcol, scol):
            row_verdicts[n] = cells[vcol].strip()
            if cells[scol].strip().startswith(SECTION):
                row_family.append(n)
    assert len(row_family) >= 10, row_family
    matches = [n for n in row_family if row_verdicts[n] == "MATCH"]
    partials = [n for n in row_family if row_verdicts[n] == "PARTIAL"]
    others = [n for n in row_family if row_verdicts[n] not in ("MATCH", "PARTIAL")]
    assert not others and len(partials) == 1, (partials, others)

    def runs(nums: list[int]) -> str:
        """Consecutive row numbers as the row prints them: [3,5,6,7,9] -> "3, 5-7 and 9"."""
        out, start, prev = [], nums[0], nums[0]
        for n in nums[1:] + [None]:
            if n != prev + 1:
                out.append(str(start) if start == prev else f"{start}-{prev}")
                start = n
            prev = n
        return ", ".join(out[:-1]) + f" and {out[-1]}" if len(out) > 2 else " and ".join(out)

    ledger_phrase = ", ".join(f"{k} {verdicts[k]}" for k in
                              ("GAP", "PARTIAL", "MATCH", "DOCUMENTED_DIVERGENCE") if verdicts.get(k))
    assert sum(verdicts.values()) == scored == len(row_verdicts), (sum(verdicts.values()), scored, len(row_verdicts))
    print(f"ledger at HEAD: blob {git('rev-parse', f'HEAD:{LED}').stdout.strip()[:9]}, {scored} scored rows, buckets {ledger_phrase}; "
          f"{SECTION} is rows {runs(row_family)}: {runs(matches)} MATCH, {runs(partials)} PARTIAL")

    # what the row may actually claim is narrower than "the buckets held": no commit of this unit touches the ledger,
    # which is read out of the log rather than asserted from the file list. A bucket another line moved between the
    # two bookings is not this unit's doing, and the sentence has to say which of the two happened instead of copying
    # D-720's numbers and hoping they still add up.
    assert not git("log", "--format=%h", "origin/main..HEAD", "--", LED).stdout.split(), \
        "a commit of this unit touched the Help-topic ledger"
    dec = DECISIONS.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    d720 = re.search(r"^### D-720\b.*?(?=^### D-|\Z)", dec, re.S | re.M).group(0)
    census = re.search(r"ledger census against this head reads (.+? of \d+ scored rows)", " ".join(d720.split()))
    assert census, "D-720 does not book a ledger census"
    prior = {k: int(v) for k, v in re.findall(r"\b(GAP|PARTIAL|MATCH|DOCUMENTED_DIVERGENCE) (\d+)", census.group(1))}
    prior_rows = int(re.search(r"of (\d+) scored rows", census.group(1)).group(1))
    assert len(prior) == 4, prior
    delta = {k: (prior[k], verdicts.get(k, 0)) for k in prior if prior[k] != verdicts.get(k, 0)}
    ledger_phrase_prior = ", ".join(f"{k} {prior[k]}" for k in ("GAP", "PARTIAL", "MATCH", "DOCUMENTED_DIVERGENCE"))
    ledger_last = git("log", "-1", "--format=%h %s", "HEAD", "--", LED).stdout.split("\n", 1)[0]
    print(f"this unit's commits touching the ledger: none; D-720 booked {ledger_phrase_prior} of {prior_rows}, "
          f"moved since: {delta or 'nothing'}; last writer of the file: {ledger_last}")
    phrase_ledger = (
        f"the census D-720 booked is the census this row restates" if not delta and prior_rows == scored else
        f"the census has moved since D-720 booked {ledger_phrase_prior} of {prior_rows} rows by "
        + ", ".join(f"{k} {a} to {b}" for k, (a, b) in sorted(delta.items()))
        + f" - on rows no commit of this unit writes, the file's last writer being `{ledger_last}`"
    )

    # the repaint-gap census, read out of every transcript in the scratch directory rather than out of memory: the
    # line `post-write reads that landed in a repaint gap: N` is what each run printed, and the earlier booking
    # named a run as needing the settled read that its own transcript says needed it not at all.
    # every transcript of this harness that the scratch directory keeps, local or Actions: the line
    # `post-write reads that landed in a repaint gap: N` is what each one printed, and the earlier booking named a run
    # as needing the settled read that its own transcript says needed it not at all
    gaps = {}
    for path in sorted(list(OUT.glob("witness_run*.log")) + list(OUT.glob("witness_ci*.log"))):
        m = re.search(r"post-write reads that landed in a repaint gap: (\d+)",
                      path.read_text(encoding="utf-8", errors="replace"))
        if m:
            kind = "ci run " if path.name.startswith("witness_ci") else "run "
            gaps[kind + re.search(r"\d+", path.name).group()] = int(m.group(1))
    # the booked local walk is also a numbered transcript, because `final_pass.sh` copies the artifact out of the
    # walk's own directory: the row's sentence counts the *earlier* runs, so the twin of a kept artifact is not one of
    # them, and the twin is found by bytes rather than by name because the copy and the original are the same pass
    fin_bytes = booked_artifact.read_bytes()
    twin = next((p.name for p in sorted(OUT.glob("witness_run*.json")) if p.read_bytes() == fin_bytes), None)
    twin_log = twin.replace(".json", ".log") if twin else None
    needed = sorted((k for k, v in gaps.items() if v and k != (twin_log or "")),
                    key=lambda k: int(re.search(r"\d+", k).group()))
    assert gaps, "no witness transcript prints the gap census"
    # Invariant 2 says a tracked comment carries no run-dependent tally, and the figure it names has to be shown to be
    # run-dependent first. The transcripts are the evidence: they are kept, they print the same line, and the line
    # moves between them while the product they served does not.
    gap_nums = dict(gaps)
    assert len(set(gap_nums.values())) > 1, \
        f"the gap figure never moved across the kept transcripts ({gap_nums}), so the invariant's witness is absent"

    def listing(pairs: dict) -> str:
        s = [f"{k} read {v}" for k, v in sorted(pairs.items(), key=lambda kv: (kv[0].startswith("ci"), int(re.search(r"\d+", kv[0]).group())))]
        return ", ".join(s[:-1]) + " and " + s[-1] if len(s) > 1 else s[0]

    phrase_gapcensus = (
        f"{listing(gap_nums)}: {len(set(gap_nums.values()))} distinct values for one line the same harness prints, "
        f"which is what keeps a tally of that line out of the header it ships in"
    )
    # Invariant 2's witness, read out of the census the reporter prints rather than retold from memory. Three
    # artifacts - the CI witness and the two local copies - sit on byte-identical product blobs and on harness bytes
    # that are equal once their comments are stripped, and they hold two different triples. That is the fact the
    # header rule rests on; `{header_rules}`'s message only records the sentence it had to remove.
    census = (OUT / "marks-census.log").read_text(encoding="utf-8", errors="replace")
    verdict = re.search(r"^verdict: (.+)$", census, re.M)
    assert verdict and "identical source blobs, identical executed harness bytes" in verdict.group(1), \
        census[-700:]
    rows_at = {}
    for name, head, p, m, g, same in re.findall(
            r"^\s+(\S+\.json) head (\S+)\s+triple (\d+)/(\d+)/(\d+)\s+harness bytes as HEAD's (\S+)$", census, re.M):
        rows_at[name] = (head, p, m, g, same)
    assert rows_at, "the census prints no artifact rows, so nothing here can tie the header's rule to a measurement"
    tc_line = re.search(r"^transcript census of the repaint-gap line: (.+)$", census, re.M)
    tc_nums = re.search(r"^\s+(\d+) distinct value\(s\) \[([\d, ]+)\] over (\d+) transcripts", census, re.M)
    assert tc_line and tc_nums, census[-700:]
    assert int(tc_nums.group(3)) == len(gap_nums), (tc_nums.group(3), gap_nums)

    def triple(p: str, m: str, g: str) -> str:
        return f"{p} paint{'s' if p != '1' else ''}, {m} mark{'s' if m != '1' else ''} and {g} gap read{'s' if g != '1' else ''}"

    # the booking is the artifact the row cites, so the census line for it has to agree with the JSON the row reads its
    # other figures from; the *witness* of the invariant is any other artifact on the same product that disagrees
    assert booked_artifact.name in rows_at, (booked_artifact.name, sorted(rows_at))
    b_head, b_p, b_m, b_g, b_same = rows_at[booked_artifact.name]
    paints, marks = scen["02"]["paintsAfterSave"], len(scen["02"]["bodiesAfterSave"])
    assert (int(b_p), int(b_m), int(b_g)) == (paints, marks, report["paintGapReads"]), \
        f"the census reads {b_p}/{b_m}/{b_g} where the booking artifact holds {(paints, marks, report['paintGapReads'])}"
    assert b_same == "True" and all(v[4] == "True" for v in rows_at.values()), \
        "an artifact in the census served harness bytes that differ from HEAD's once comments are stripped"
    others = {k: v for k, v in rows_at.items() if (v[1], v[2], v[3]) != (b_p, b_m, b_g)}
    assert others, "no surviving artifact disagrees with the booking's tally, so invariant 2 would be asserted, not evidenced"
    o_name, (o_head, o_p, o_m, o_g, _) = sorted(others.items())[0]
    pairs_at = {(int(v[1]), int(v[2])) for v in rows_at.values()}
    now_t = (int(now_pair.group(1)), int(now_pair.group(2)))
    was_t = (int(was_pair.group(1)), int(was_pair.group(2)))
    # the commit message that records the pair move is a witness only if the artifacts here carry both halves of it
    assert now_t in pairs_at and was_t in pairs_at, (now_t, was_t, sorted(pairs_at))
    ci_rows = [k for k in rows_at if k.startswith("witness_ci")]
    ci_run_id = booked_ci or re.search(r"\d+", ci_rows[0]).group()
    ci_head = rows_at[booked_artifact.name][0] if booked_ci else rows_at[sorted(ci_rows)[0]][0]
    phrase_pairmove = (
        f"`read_marks.py` prints the pair the header used to quote straight out of the artifacts that hold it: the "
        f"booked witness `{booked_artifact.name}` (head {b_head}) recorded {triple(b_p, b_m, b_g)} where `{o_name}` "
        f"(head {o_head}) recorded {triple(o_p, o_m, o_g)}, on identical source blobs and on harness bytes that are "
        f"equal once their comments are stripped - so one instrument on one product gave two answers, which is the "
        f"shape of the sentence `{roles['header_rules']}` had to take out of the file"
    )
    print(phrase_pairmove)

    # the booked sentence describes what the sequence looks like, and a sequence is exactly what a rerun is free to
    # change: an earlier walk carried a `host:` mark between two bodies, this one may collapse to a single mark, and
    # the clause has to say which of the two the artifact recorded rather than keep the older wording
    host_marks = [b for b in scen["02"]["bodiesAfterSave"] if str(b).startswith("host:")]

    facts = {
        "head": report["gitHead"], "short": report["gitHead"][:9], "tested": report["testedCodeSha"][:9],
        "base": git("rev-parse", "origin/main").stdout.strip()[:9],
        "commits": commits, "roles": roles, "src_commits": src, "prose_commits": prose, "prose_shas": ", ".join(reversed(prose_shas)),
        "comment_commits": only_comments, "harness_walked": harness_walked, "harness_head": harness_head,
        "web_gap": gap, "booked_from": booked_from, "booked_artifact": booked_artifact.name,
        "booked_log": booked_log.name, "booked_ci": booked_ci,
        "booked_run_url": (f"https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/{booked_ci}"
                           if booked_ci else ""),
        # the sentence the row books about what sits between the walked head and the merged head, worded out of the
        # diff rather than typed: prose-only if nothing under apps/web/ moved, harness-comment-only if that is all
        "phrase_after_walk": (
            f"the merged head differing from {report['gitHead'][:9]} only in documentary files" if not gap else
            f"the merged head differing from {report['gitHead'][:9]} only in documentary files and in the header "
            f"comment of `{Path(gap[0]).name}` ({harness_walked} there against {harness_head} here, with every "
            f"executed byte of the file the same)"
        ),
        "blobs": {
            "main.ts": git("hash-object", "apps/web/src/main.ts").stdout.strip()[:9],
            "workspace-administration.ts": git("hash-object", "apps/web/src/workspace-administration.ts").stdout.strip()[:9],
            "workspace-administration.test.ts": git("hash-object", "apps/web/src/workspace-administration.test.ts").stdout.strip()[:9],
            f"{STEM}.mjs": git("hash-object", f"apps/web/e2e/{STEM}.mjs").stdout.strip()[:9],
        },
        "dialog_legs": dialog_legs, "selector_legs": selector_legs,
        "legs_before": legs_before, "legs_here": legs_here, "legs_added": legs_here - legs_before,
        "selector_legs_base": sel_before, "selector_legs_here": sel_here,
        "plants": {"red": plants.count("RED: "), "still_green": plants.count("STILL GREEN"), "skip": plants.count("SKIP ")},
        "legs_run_head": legs_run_head, "selectors_run_head": selectors_run_head, "plants_prior_head": plants_prior, "typecheck_twins": typecheck_twins,
        "plant_blob_line": " ".join(plant_blobs[k] for k in sorted(plant_blobs)),
        "tabs": scen["01"]["tabCount"], "read_keys": scen["01"]["readKeys"],
        "controls": len(scen["01"]["paintedControls"]), "tier01": scen["01"]["readTier"],
        "revision01": scen["01"]["readRevision"], "writes01": scen["01"]["applicationPuts"] + scen["01"]["preferencesPuts"],
        "puts": scen["02"]["applicationPuts"], "tier": scen["02"]["tierAfterWrite"],
        "rev_after": scen["02"]["revisionAfterWrite"], "author": scen["02"]["updatedBy"],
        "project_held": scen["02"]["projectRevisionHeld"], "carried": scen["02"]["carriedTabAfterRebuild"],
        "bodies": scen["02"]["bodiesAfterSave"], "paints": scen["02"]["paintsAfterSave"],
        "reload_meta": scen["02"]["metaAfterReload"],
        "tier03": scen["03"]["tier"], "banner03": scen["03"]["banner"][:60],
        "project_tier": scen["04"]["projectTier"], "project_rev": scen["04"]["projectRevision"],
        "side": scen["04"]["sideBySide"], "app_rev04": scen["04"]["applicationRevision"],
        "conflicts": scen["05"]["conflictsOnTheWire"], "final_rev": scen["05"]["finalRevision"],
        "refusal": scen["05"]["refusal"][:70], "retry": scen["05"]["retry"][:40],
        "viewer_menu": scen["06"]["menuForViewer"], "viewer_read": scen["06"]["viewerRead"],
        "viewer_write": scen["06"]["viewerWrite"], "viewer_row": scen["06"]["rowAfterRefusal"],
        "app_reads": len(report["appReads"]), "app_writes": len(report["appWrites"]),
        "project_writes": len(report["projectWrites"]), "project_reads": len(report["projectReads"]),
        "other_writes": len(report["otherWrites"]), "session_writes": len(report["sessionWrites"]),
        "exceptions": len(report["exceptions"]), "console_errors": len(report["consoleErrors"]),
        "noise": report["noiseAttribution"], "gap_reads": report["paintGapReads"],
        "api_failures": len(report["apiFailures"]), "screenshots": len(report["screenshots"]),
        "passed": report["passed"], "failed": report["failed"],
        "register_rows": len(register_lines) - 1, "matrix_rows": len(matrix_rows),
        # the buckets and the scored-row census, so the row's ledger sentence is printed by this instrument and a
        # rebase that moves the ledger moves the sentence with it (or fails the family/row-4 asserts above)
        "ledger_buckets": ledger_phrase, "ledger_rows": scored,
        "ledger_prior": ledger_phrase_prior, "ledger_prior_rows": prior_rows,
        "ledger_delta": "; ".join(f"{k} {a} to {b}" for k, (a, b) in sorted(delta.items())) or "none",
        "ledger_last": ledger_last,
        "phrase_ledger": phrase_ledger,
        "ledger_family": runs(row_family), "ledger_matches": runs(matches), "ledger_partials": runs(partials),
        "ledger_section": SECTION,
        "ledger_blob": git("rev-parse", f"HEAD:{LED}").stdout.strip()[:9],
        "matrix_top": matrix_rows[0][:70], "started": report["capturedAt"], "finished": report["finishedAt"],
        "gap_runs": ", ".join(f"`{n}`" for n in needed), "gap_runs_word": len(needed),
        "gap_census": json.dumps({k: v for k, v in sorted(gaps.items())}, sort_keys=True),
        "gap_listing": tc_line.group(1), "phrase_gapcensus": phrase_gapcensus,
        "gap_distinct": int(tc_nums.group(1)), "gap_transcripts": int(tc_nums.group(3)),
        "gap_local_listing": listing(gap_nums), "gap_local_runs": len(gap_nums),
        # the two things the invariant-2 sentence rests on, each named by the file a reviewer can open: the product
        # blobs the walk served (identical here, so the walk measures this tree), and the commit whose message is the
        # only surviving witness of the pair the header dropped
        "walk_blobs": walk_blobs, "pair_commit": roles["header_rules"],
        "ci_run": ci_run_id, "ci_head": ci_head, "booked_head": b_head, "other_artifact": o_name,
        "other_head": o_head, "booked_is_ci": bool(booked_ci),
        "pair_before": triple(o_p, o_m, o_g), "pair_now": triple(b_p, b_m, b_g),
        "phrase_src": "the three product blobs at the head the walk served are byte-identical to the three this tree "
                      f"carries ({' '.join(walk_blobs.values())}), so the booked pass measured this branch's code",
        "phrase_pairmove": phrase_pairmove,

        "marks": marks, "paints_after_save": paints,
        "phrase_gap": (
            f"the settled read having been needed on {len(needed)} of the earlier runs and not at all on this one"
            if not report["paintGapReads"] else
            f"the settled read landing in the gap {report['paintGapReads']} time(s) here as it did on "
            f"{len(needed)} of the earlier runs"
        ),
        "phrase_marks": (
            f"this walk tallied {paints} tab-carrying paints and collapsed them into {marks} mark"
            f"{'s' if marks != 1 else ''}"
        ),
        "phrase_hostmark": (
            "the host: mark between the bodies is the loading gap where only the window node knows the tab"
            if host_marks else
            f"no host: mark fell in this walk's sequence, so what the save did is carried by the tally rather than by "
            f"the marks: {paints} tab-carrying paints collapsing to {marks} mark"
        ),
    }
    OUT.joinpath("rebook_facts.json").write_text(json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in facts.items() if k != "commits"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
