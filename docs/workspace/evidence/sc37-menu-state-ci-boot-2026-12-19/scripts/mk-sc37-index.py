"""Generate SC-37's evidence index in scope.md from the records themselves, or refuse and write nothing.

Why an instrument for a table of contents: the index is the file a reader trusts to find the evidence, so a row
that names a record which is absent, quotes a head that is not a commit, or claims a verdict line the transcript
never printed is worse than no index. This script reads each record's own head line and verdict line out of the
bundle, asks git whether that sha is a commit, and emits the section between two marker lines so re-running it
replaces what it generated rather than stacking a second copy.

Nothing here is copied by hand from a record: the head column is the sha the record states for itself, and the
marker column is the line the writing instrument printed.

Which head a record may name is the interesting question, and "today's HEAD" is the wrong answer. A record pins
the tree it measured, and the commit that carries it is necessarily one above that tree, so equality would make
this index refuse its own output forever - and every merge of main, which moves no measurement input, would force
a fresh copy of five transcripts. The rule is instead the one that actually protects a reader: the record's head
has to be an ancestor of HEAD, its file name has to carry the same head its text states, and every file its
instrument read has to hold the same blob at HEAD as it did there. A docs commit above a record is legitimate; a
commit that edited the harness, the ledger, the ceiling table or the corpus makes that record a claim about a tree
that no longer exists, and that is a refusal.

  py -3 -X utf8 -B mk-sc37-index.py --root <sc37 worktree> [--check] [--selftest]
"""
import argparse
import pathlib
import re
import subprocess

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
SCOPE = "scope.md"
MARK_A = "<!-- sc37-evidence-index begin (scripts/mk-sc37-index.py) -->"
HEADING = "## Evidence index (generated)"
MARK_B = "<!-- sc37-evidence-index end -->"

# (bundle-relative record, what it certifies, how its head is read out of it, a line it must contain)
ENTRIES = [
    ("ci-witness-run-50518435077-green.txt", "the shipped witness: runner gate lines, watch transcript, local "
     "re-judgement, report and screenshot digests", r"checkout the parker ran in \.+ (\w{40})",
     "WITNESS_ACCEPTABLE"),
    ("ci-witness-run-50510744604-green.txt", "the earlier green, annotated SUPERSEDED: the harness it ran "
     "predates main's boot contract", r"checkout the parker ran in \.+ (\w{40})", "SUPERSEDED"),
    ("artifacts/superseded-run-50510744604/projects-scenario-menu-state-evidence.json", "the first run's report, "
     "restored out of git by `scripts/mk-sc37-supersede.py` so a committed digest still resolves to bytes",
     r'"gitHead"\s*:\s*"(\w{40})"', '"status": "passed"'),
    ("logs/boot-guard-attribution-733047111.txt", "five boot-guard convictions separated into four of this unit's "
     "and one of the sibling harness plus this host's CRLF checkout, each answer re-read off the shipped file",
     r"head this record was written at \.+ (\w{40})", "normalise in main's guard"),
    ("logs/PATCH_SELFTEST", "the patch instrument's planted mutants, the scanner's controls, and the "
     "page-evaluation bodies judged identically before and after the edits", r"at head (\w{9})",
     "VERDICT: SC37 PATCH GUARDS SELFTEST PASS"),
    ("logs/CENSUS", "the citation census on this head: the harness rows against the pinned ceiling, and the "
     "ledger count as the tree holds it", r"at head (\w{9})",
     "holds a ceiling of 4 blind cite rows"),
    ("logs/RECORDS_CONTROLS", "the planted mutants that prove the records instrument's two-state selftest "
     "discriminates, driven against copies so the shipped file is never the mutant", r"head this record was written at \.+ (\w{40})",
     "RECORDS SELFTEST CONTROLS PASS"),
    ("logs/LEDGER_ROW_RECORD", "the ledger row re-measured in the tree that carries it: census, pairing gate, "
     "numstat, blob ids", r"head this record was written at \.+ (\w{40})",
     "Citation census on this tree, verbatim from"),
    ("logs/LEDGER_SELFTEST", "the planted rows that keep that re-measurement honest, including a mutant that must "
     "actually edit the text", r"head this record was written at \.+ (\w{40})", "VERDICT: LEDGER RECORD SELFTEST PASS"),
    ("logs/CARRY_RECORD", "current main carried into the branch: the merge-tree prediction, the introduced paths, "
     "and the seven files this bundle's instruments read proved byte-identical across the merge",
     r"at head (\w{9}), which is a merge", "VERDICT: SC37 CARRY RECORD WRITTEN, MEASUREMENT INPUTS INERT"),
    ("logs/INDEX_CONTROLS", "this index's mutants driven against copies: a marker test that stops anchoring at a "
     "line start, a head column rendered empty, duplicate records resolved alphabetically, and the halves of the "
     "rule that separates this unit's moved inputs from another line's merge",
     r"head this record was written at \.+ (\w{40})", "VERDICT: SC37 INDEX CONTROLS PASS"),
    ("logs/PR_BODY_SELFTEST", "the PR body regenerated from measurements, with a planted census figure proving "
     "the number is read rather than restated", r"head this record was written at \.+ (\w{40})",
     "VERDICT: SC37 PR BODY SELFTEST PASS"),
    ("logs/LANDING_RECORD", "that the squash really is main's: the merge-tree prediction equals the squash tree, "
     "the landed path set equals the gated delta, 0 blobs differ, and the three planted controls (mismatch, "
     "rewritten, dropped) were each convicted - written by `scripts/record-sc37-landing.py`, which shells out to "
     "the shared SC-35 prover rather than restating it", r"\n  squash \.{5,} (\w{40})",
     "VERDICT: SC-37 LANDING RECORD WRITTEN FROM THE PROVER"),
    ("logs/SCRATCH_INVENTORY", "what is still local-only: the unit's scratch folder walked entry by entry, each "
     "file sized, compared with `git show HEAD:` for the committed instrument of the same name, and matched to the "
     "committed records that cite it - written by `scripts/mk-sc37-scratch-list.py`, which measures the folder "
     "rather than recalling it", r"head this record was written at \.+ (\w{40})",
     "VERDICT: SC37 SCRATCH INVENTORY MEASURED"),
    ("logs/RUN_GATES", "the runner's own gate lines for the shipped witness", None, "WITNESS_ACCEPTABLE"),
    ("logs/HARNESS_LOG", "the harness output inside that run: five scenarios, the report status line", None,
     "ALL SCENARIOS PASSED"),
    ("logs/PREVIEW_LOG", "the preview server output inside that run, including the health calls the harness made",
     None, "preview/health"),
]
# The three run logs are named after the Actions run, and that run has to be the one the shipped witness record
# describes - not either superseded twin, whose records say so in their own text.
RUN_SHIPPED = "50518435077"
RUN_LOGS = {"logs/RUN_GATES": "logs/run-%s-gates.txt", "logs/HARNESS_LOG": "logs/harness-%s.log",
            "logs/PREVIEW_LOG": "logs/preview-server-%s.log"}
# Two records are named after the head they measured, which only exists once the row is committed.
PREFIXED = {"logs/LEDGER_ROW_RECORD": "ledger-row-", "logs/LEDGER_SELFTEST": "ledger-record-selftest-",
            "logs/PATCH_SELFTEST": "patch-selftest-", "logs/CENSUS": "cite-census-",
            "logs/RECORDS_CONTROLS": "records-selftest-controls-", "logs/CARRY_RECORD": "carry-main-",
            "logs/INDEX_CONTROLS": "index-controls-", "logs/PR_BODY_SELFTEST": "pr-body-selftest-",
            "logs/LANDING_RECORD": "landing-squash-", "logs/SCRATCH_INVENTORY": "scratch-inventory-"}
# Two records exist to say they are stale: the superseded run and the report it left behind. Their text carries the
# word SUPERSEDED, and their heads are deliberately not the shipped tree, so the ancestor rule below would convict
# the very thing they record. Everything else in this table has to still describe what ships.
STALE = {"ci-witness-run-50510744604-green.txt",
         "artifacts/superseded-run-50510744604/projects-scenario-menu-state-evidence.json"}
# The files the bundle's instruments read. A record head whose entry in this list still matches HEAD is a head the
# index may still quote; a record whose harness moved underneath it is a claim about a tree nobody runs.
MEASURED = {"harness": ["apps/web/e2e/projects-scenario-menu-state-e2e.mjs", "apps/web/e2e/witness-boot.mjs",
                       "tests/test_help_quote_pairing.py",
                       "docs/reference/help/engineering-v26/pages.txt"],
            "ledger": ["docs/audit/fix-log-scenario.md", "docs/reference/help/engineering-v26/pages.txt",
                       "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py",
                       "docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19/scripts/dump-cites.py",
                       "tests/test_help_quote_pairing.py"],
            "records": ["docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19/scripts/mk-sc37-records.py"],
            "index": ["docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19/scripts/mk-sc37-index.py",
                      "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19/scripts/mutant-sc37-index.py"],
            "body": ["docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19/scripts/mk-sc37-pr-body.py",
                     "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19/scripts/mk-sc37-records.py",
                     "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19/scripts/patch-sc37-harness.py",
                     "docs/audit/fix-log-scenario.md", "tests/test_help_quote_pairing.py"],
            "splice": ["docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19/scripts/splice-sc37-ledger.py",
                       "docs/audit/fix-log-scenario.md", "docs/reference/help/engineering-v26/pages.txt"],
            # The landing record reads the shared prover, and nothing else that could have moved since. Its own
            # recorder is deliberately absent from this list: the recorder was written after the squash it
            # certifies, so it has no blob at that head and any diff from there would report it as an added
            # file - the instrument would convict the record for being newer than the event it describes, which is
            # the definition of a landing record. The prover is the measurement; the recorder only refuses bad
            # transcripts of it, and that refusal is judged by the recorder's own `--selftest`.
            "landing": ["docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/prove-sc35-squash-landing.py"],
            # The scratch inventory's claims are all about this bundle's instruments: it compares each local draft
            # with `git show HEAD:` for the committed file of the same name, and greps the bundle's records for the
            # path. So the folder of scripts is its input, and a later edit there really does stale the record.
            "scratch": ["%s/scripts" % BUNDLE],
            "all": None}
# Which measurement input set each record's instrument actually read. The first version of this rule applied the
# union to every entry, and it convicted the CI witness for a file it never opened: the ledger row landed above
# the witnessed head, which is the intended order of this unit, not a stale witness.
ENTRY_INPUTS = {"ci-witness-run-50518435077-green.txt": "harness",
                "logs/boot-guard-attribution-733047111.txt": "harness",
                "logs/PATCH_SELFTEST": "harness", "logs/CENSUS": "ledger",
                "logs/LEDGER_ROW_RECORD": "ledger", "logs/LEDGER_SELFTEST": "splice",
                "logs/RECORDS_CONTROLS": "records", "logs/CARRY_RECORD": "all",
                "logs/INDEX_CONTROLS": "index", "logs/PR_BODY_SELFTEST": "body",
                "logs/LANDING_RECORD": "landing",
                "logs/SCRATCH_INVENTORY": "scratch",
                "logs/RUN_GATES": "harness", "logs/HARNESS_LOG": "harness", "logs/PREVIEW_LOG": "harness"}


def measured_paths(rel):
    key = ENTRY_INPUTS.get(rel, "all")
    return MEASURED["harness"] + MEASURED["ledger"] if key == "all" else MEASURED[key]





def holds(text, marker):
    """Whether a record really prints its marker.

    A line that starts with the verdict is the instrument's own output; a verdict inside a sentence is somebody
    talking about one. The first selftest run proved the difference: the transcript of a red run quotes the PASS
    string it refused, and a plain substring test read that as the record certifying itself.
    """
    if marker.startswith("VERDICT"):
        return any(l.strip().startswith(marker) for l in text.splitlines())
    return marker.lower() in text.lower()


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def candidates(root, rel):
    """Every file this entry could be reading, chosen by exact name.

    Nothing is picked by modification time, which is the failure this instrument has already made once: a control
    meant to break the newest head-keyed record picked `patch-selftest-f17d187d0.txt` off the folder because that
    was last in the alphabet, and reported a conviction about a file the index never reads. Where several records
    share a prefix, each is judged on its own claim below and the survivor is chosen by commit ancestry.
    """
    base = pathlib.Path(root) / BUNDLE
    if rel in RUN_LOGS:
        q = base / (RUN_LOGS[rel] % RUN_SHIPPED)
        return [q] if q.is_file() else []
    if rel in PREFIXED:
        return sorted(q for q in (base / "logs").glob("%s*.txt" % PREFIXED[rel]) if q.is_file())
    q = base / rel
    return [q] if q.is_file() else []


def head_is_a_commit(root, sha):
    rc, out = sh("git", "cat-file", "-t", sha, cwd=str(root))
    return rc == 0 and out.strip() == "commit"


def is_ancestor(root, a, b):
    """`git merge-base --is-ancestor` answers with its exit code and prints nothing either way."""
    return sh("git", "merge-base", "--is-ancestor", a, b, cwd=str(root))[0] == 0


def name_carries_head(p, rel):
    m = re.match(r"^%s(\w{9})\.txt$" % re.escape(PREFIXED[rel]), p.name)
    return m.group(1) if m else ""


def input_moves(root, head, rel):
    """Each measured input that differs between a record's head and the tree being indexed, with what moved it.

    This is the question a reader actually asks of a pinned record: not "is this today's commit" (it can never be,
    because the commit that carries a record is above the tree it measured) but "has anything the record read moved
    since". A docs commit above a record answers no; a commit that edited the harness, the ledger, the ceiling
    table or the corpus answers yes.

    The path alone cannot be the verdict, because two different events produce the same path. This unit editing a
    file under its own transcript makes that transcript a claim about a tree that no longer ships, and the row has
    to go. Another line landing a change to a shared file after this unit's squash makes the transcript history,
    which is what a transcript is: the same refusal would delete a bundle's whole evidence table every time anyone
    else merged, and would say the unit's proof had expired rather than whose file moved. So each move carries its
    commits, and `classify_moves` below decides with git's own reachability, not with a name list.
    """
    rc, out = sh("git", "diff", "--name-only", "%s..HEAD" % head, "--", *measured_paths(rel), cwd=str(root))
    if rc != 0:
        return [("(git diff failed for %s)" % head[:9], [])]
    moves = []
    for path in [l.strip() for l in out.splitlines() if l.strip()]:
        rc2, log = sh("git", "log", "--format=%H %s", "%s..HEAD" % head, "--", path, cwd=str(root))
        if rc2 != 0:
            moves.append((path, []))
            continue
        seen = []
        for line in log.splitlines():
            line = line.strip()
            if not line:
                continue
            sha, _sep, subject = line.partition(" ")
            if len(sha) == 40:
                seen.append((sha, subject))
        moves.append((path, seen))
    return moves


def classify_moves(moves, gates, main_sha, gitroot):
    """Split the moves into this unit's own work and changes that arrived from main.

    A mover belongs to this unit when it is one of the squashes the landing records certify, when it is an ancestor
    of a gated branch those records prove landed byte-for-byte, or when git cannot reach it from `origin/main` at
    all - a commit that exists only on this branch is this branch's work whoever wrote it. Everything else is
    main's. With no resolvable `origin/main` nothing can be attributed, so everything counts as the unit's own and
    the row is refused: the rule fails closed rather than releasing a record because a lookup broke.
    """
    squashes = {sq for sq, _g in gates}
    owned = []
    foreign = []
    for path, coms in moves:
        mine = [(c, s) for c, s in coms if c in squashes or any(is_ancestor(gitroot, c, g) for _s, g in gates)
                or (main_sha and not is_ancestor(gitroot, c, main_sha))]
        if mine or not main_sha or not coms:
            owned.append((path, mine or coms))
        else:
            foreign.append((path, coms))
    return owned, foreign


LANDING_VERDICTS = ("VERDICT: SC-37 LANDING RECORD WRITTEN FROM THE PROVER",
                    "VERDICT: SC37 LANDING PROOF PASS (real)")


def landing_proof(root, gitroot):
    """The bundle's own proof that a squash-merged branch's commits still describe what ships.

    Squash-merging is the case the ancestry rule cannot speak about: `1803d2042` carries this unit's bytes, and
    none of the branch commits the records are pinned to is its ancestor, so a plain ancestor test would convict
    every transcript in the bundle for the shape of the merge rather than for anything wrong with the evidence.
    The relation that actually protects a reader is the one the landing prover establishes: the gated tip's tree
    equals what `git merge-tree` predicts, the landed path set equals the branch's delta, and zero blobs arrived
    with different bytes than the branch carried. A record head sitting on that gated branch therefore measures
    content that is in main, and the moved-input test below still has to agree.

    Returns ([(squash9, gated tip sha), ...], "") for each record that proves its gated branch landed intact, or
    ([], why none do). Several records are the normal shape once a unit's proofs themselves land: the product
    branch is vouched for by one squash, the docs branch by the next, and each record covers only the commits on
    the branch it measured. Absent, unsigned, or with a rewritten blob, the exemption does not exist and the
    ancestry rule stands.
    """
    base = pathlib.Path(root) / BUNDLE / "logs"
    found = sorted(base.glob("landing-squash-*.txt"))
    if not found:
        return [], "the bundle holds no landing-squash-*.txt record"
    usable = []
    reasons = []
    for p in found:
        t = p.read_text(encoding="utf-8", errors="replace")
        for v in LANDING_VERDICTS:
            if not any(l.strip().startswith(v) for l in t.splitlines()):
                reasons.append("%s does not print %r at a line start" % (p.name, v[:46]))
                break
        else:
            sq = re.search(r"\n  squash \.{5,} (\w{40})", t)
            gt = re.search(r"the gated branch tip \.{5,} (\w{9})", t)
            eq = re.search(r"merge-tree prediction (\w{12,40}) vs squash tree \1 -> equal True", t)
            rw = re.search(r"paths whose blob on main differs from the branch's blob: (\d+)", t)
            if not (sq and gt and eq):
                reasons.append("%s states no squash, gated tip, and equal merge-tree prediction" % p.name)
            elif not rw or rw.group(1) != "0":
                reasons.append("%s reports %s path(s) landing with different bytes than the branch carried"
                               % (p.name, rw.group(1) if rw else "no count of"))
            elif not is_ancestor(gitroot, sq.group(1), "HEAD"):
                reasons.append("%s certifies %s, which is not on the tree being indexed" % (p.name, sq.group(1)[:9]))
            else:
                usable.append((p, sq.group(1), gt.group(1)))
    if not usable:
        return [], "; ".join(reasons) or "no landing record qualifies"
    out = []
    for p, sq, gated9 in usable:
        full = sh("git", "rev-parse", gated9, cwd=str(gitroot))[1].strip()
        if not head_is_a_commit(gitroot, full):
            reasons.append("%s names gated tip %s, which git does not know as a commit" % (p.name, gated9))
            continue
        out.append((sq, full))
    if not out:
        return [], "; ".join(reasons) or "no landing record resolves its gated tip"
    return out, ""


def build(root, problems, gitroot=None, entries=None):
    """The section text, or None plus the reasons it could not be written.

    `entries` exists for one reason: the selftest cannot require the record that the run being tested is about to
    write. The planted states are judged against every other row, and the shipped build - the one that writes
    scope.md and the one `--check` runs afterwards - demands all of them, including its own controls. Nothing else
    may pass a shortened table.
    """
    entries = ENTRIES if entries is None else entries
    gitroot = gitroot or root
    head9 = sh("git", "rev-parse", "HEAD", cwd=str(gitroot))[1].strip()[:9]
    if len(head9) != 9:
        problems.append("git rev-parse HEAD returned nothing, so the head-keyed records cannot be named")
        return None
    rows = []
    gates, gated_reason = landing_proof(root, gitroot)
    carried = []
    attributed = []
    main_sha = sh("git", "rev-parse", "origin/main", cwd=str(gitroot))[1].strip()
    for rel, what, pattern, marker in entries:
        picks = []
        rejects = []
        att_local = {}
        for p in candidates(root, rel):
            text = p.read_text(encoding="utf-8", errors="replace")
            if not holds(text, marker):
                rejects.append("%s does not print %r, so the index would certify a verdict it never saw"
                               % (p.name, marker[:44]))
                continue
            m = re.search(pattern, text) if pattern else None
            if pattern and not m:
                rejects.append("%s states no head for the pattern this index reads" % p.name)
                continue
            head = m.group(1) if m else ""
            if rel in PREFIXED:
                nh = name_carries_head(p, rel)
                if not nh:
                    rejects.append("%s is keyed by head in its name, but the name carries no 9-character head"
                                   % p.name)
                    continue
                if head and nh != head[:9]:
                    rejects.append("%s is named for head %s while its own text states %s"
                                   % (p.name, nh, head[:9]))
                    continue
                head = head or nh
            if head and rel not in STALE:
                if not head_is_a_commit(gitroot, head):
                    rejects.append("%s claims head %s, which git does not know as a commit" % (p.name, head[:9]))
                    continue
                moves = input_moves(gitroot, head, rel)
                if moves:
                    owned, foreign = classify_moves(moves, gates, main_sha, gitroot)
                    if owned:
                        movers = owned[0][1] if owned else []
                        who = (" by %s" % movers[0][0][:9]) if movers else ""
                        rejects.append("%s pins %s, and %s it read changed after that%s: %s"
                                       % (p.name, head[:9],
                                          "a file" if len(owned) == 1 else "%d files" % len(owned),
                                          who, ", ".join(x[0].split("/")[-1] for x in owned[:3])))
                        continue
                    for path, coms in foreign:
                        att_local.setdefault(p.name, []).append((path, coms[0][0][:9], coms[0][1]))
                if not is_ancestor(gitroot, head, "HEAD"):
                    # A head off the shipped chain is only indexable when this bundle proves its bytes landed
                    # intact, and even then only if it sits on a gated branch that proof covers.
                    if not any(is_ancestor(gitroot, head, g) for _sq, g in gates):
                        why = (", and the landing record cannot vouch for it (%s)" % gated_reason if not gates
                               else "; the landing records vouch for %s"
                               % ", ".join("gated %s landed as %s" % (g[:9], sq[:9]) for sq, g in gates))
                        rejects.append("%s pins %s, which is not an ancestor of the tree being indexed%s"
                                       % (p.name, head[:9], why))
                        continue
                    carried.append(p.name)
            picks.append((p, head[:9]))
        # Two records for one prefix are settled by commit ancestry, never by which file the folder offers last:
        # the one closest to the shipped tree wins. Two on side branches is a question for the author, so this
        # refuses rather than choosing.
        # Keep a record unless another qualifying one measures a tree *above* it; the newest measurement wins and
        # the older stays in the bundle as history. Written the other way round first, this chose the stale twin.
        best = [c for c in picks if not any(o is not c and c[1] and o[1] and is_ancestor(gitroot, c[1], o[1])
                                            for o in picks)]
        if not best:
            # Every candidate's reason, not the first one alphabetically. Printing only `rejects[0]` let an entry
            # refuse for a stale twin while a freshly planted row sat silently rejected underneath it, and a control
            # that reads the printed reason could not tell the two apart: the message was true about one file and
            # mute about the one that mattered. Capping the reasons at four reintroduced that bug by another door:
            # each re-stamp leaves a SUPERSEDED twin behind, so on the fifth the sentence said "(+1 more rejected)"
            # about exactly the record a selftest state had planted, and the conviction case read as an unrelated
            # refusal. So the reasons stay capped for length and the names never are - a record this index judged is
            # a record this index can point at.
            why = " | ".join(rejects[:4]) if rejects else "no file under this prefix exists"
            if len(rejects) > 4:
                why += " (also rejected: %s)" % ", ".join(r.split(" ", 1)[0] for r in rejects[4:])
            problems.append("no record for %s: %s" % (rel, why))
            continue
        if len(best) > 1:
            problems.append("%d records for %s qualify and neither is a descendant of the other (%s), so the "
                            "index refuses to choose" % (len(best), rel, ", ".join(x[0].name for x in best)))
            continue
        p, head = best[0]
        # An attribution line belongs to the record the table actually cites. Every superseded twin also read the
        # moved file, and printing its line too would claim a row that does not exist - the count in the heading
        # says "records in this table", so it has to be the winner's moves or nothing.
        for path, c9, subj in att_local.get(p.name, []):
            attributed.append((p.name, path, c9, subj))
        if not head and rel in RUN_LOGS:
            head = "(Actions run %s)" % RUN_SHIPPED
        rows.append((str(p.relative_to(pathlib.Path(root) / BUNDLE)).replace("\\", "/"), what, head or "(unread)"))
    for rel, what, _pat, _mk in ENTRIES:
        for tool in re.findall(r"`(scripts/[A-Za-z0-9_.-]+\.py)`", what):
            if not (pathlib.Path(root) / BUNDLE / tool).is_file():
                problems.append("the index names %s, which is not in the bundle" % tool)
    # The run logs are keyed to RUN_SHIPPED, so the shipped witness record has to name that same run; otherwise a
    # superseded run's transcript could be indexed as the one that certifies the tree.
    g = pathlib.Path(root) / BUNDLE / ("ci-witness-run-%s-green.txt" % RUN_SHIPPED)
    if g.is_file() and ("Actions run %s" % RUN_SHIPPED) not in g.read_text(encoding="utf-8", errors="replace"):
        problems.append("%s does not name the run in its own title, so the run id cannot be trusted" % g.name)
    # Every row has to print a head the reader can go and look up. A blank or invented column would make the table
    # look more verified than it is, which is the failure mode this whole instrument exists to close - so the shape
    # is checked after the rows are built, not only in the selftest.
    for path, _what, hv in rows:
        if not (re.fullmatch(r"\w{9}", hv) or hv.startswith("(Actions run")):
            problems.append("the row for %s would print %r in the head column, which is neither a 9-character sha "
                            "nor the Actions-run label this table falls back to" % (path, hv[:22]))
            continue
        m = re.search(r"-(\w{9})\.txt$", path)
        if m and re.fullmatch(r"\w{9}", hv) and m.group(1) != hv:
            problems.append("the row for %s prints head %s, which is not the head its own file name carries"
                            % (path, hv))
    if problems:
        return None
    if len(rows) != len(entries):
        problems.append("only %d of %d records resolved" % (len(rows), len(entries)))
        return None
    lines = ["", HEADING, "", MARK_A, "",
             "This table is written by `scripts/mk-sc37-index.py`, which reads each record's head out of the",
             "record itself, asks git whether that sha is a commit, and requires the verdict line the writing",
             "instrument printed to be present - so a record that moved, vanished or never finished is a refusal",
             "here rather than a stale line in the index. Re-running the script replaces this block; its",
             "`--selftest` judges planted bundles - a record gone, a verdict line gone, a verdict buried in",
             "prose, a head git does not know, a record pinned to another head, a report no longer passing, two",
             "records for one prefix, a landing record deleted, a landing record whose prover reports a rewritten",
             "blob, a shared input moved under a record by another line's merge from main, and the same input moved",
             "by this unit's own squash - and only the untouched ones may release, plus a placement control that a",
             "second write replaces the block instead of stacking it. The fixture cannot require the record the",
             "run is about to write, so this table's own controls row is demanded by the shipped build only.", ""]
    lines += ["| record | what it certifies | head it measured |", "| --- | --- | --- |"]
    lines += ["| `%s` | %s | `%s` |" % (a, b, c) for a, b, c in rows]
    if carried:
        lines += ["", "Heads off main's chain: %d record%s are pinned to commits on the gated branch%s %s, which"
                  % (len(carried), "s" if len(carried) > 1 else "", "es" if len(gates) > 1 else "",
                     ", ".join("`%s` (landed as `%s`)" % (g[:9], sq[:9]) for sq, g in gates)),
                  "this bundle's landing record%s prove%s arrived in main byte-for-byte (the squash tree equals"
                  % ("" if len(gates) == 1 else "s", "s" if len(gates) > 1 else ""),
                  "the merge-tree prediction, the landed set equals the branch delta, 0 blobs differ). Squash-",
                  "merging leaves those commits unreachable from HEAD, so ancestry alone would convict them for",
                  "the shape of the merge; each still had to pass the moved-input test against the tree being",
                  "indexed. Without a landing record covering its branch this table refuses the row instead - the",
                  "exemption is earned by the proof, and `--selftest` plants its removal and its rewrite."]
    if attributed:
        lines += ["", "Moved by someone else's merge, and said so: %d record%s in this table read a file that"
                  % (len(attributed), "s" if len(attributed) > 1 else ""),
                  "changed after the head they are pinned to, and git answers that the commit which moved it came",
                  "from main rather than from this unit's branch or its landing squash:"]
        for name, path, c9, subj in attributed:
            lines.append("  - `%s` read `%s`, moved by `%s` (%s)." % (name, path.split("/")[-1], c9, subj[:74]))
        lines += ["The transcripts still describe the trees they measured, which is the claim a record makes; the",
                  "shared file moved under them afterwards, through another line's work, and re-witnessing that",
                  "combination is that line's obligation, not evidence that this unit's proof expired. A move this",
                  "unit made under its own transcript is the other case, and `--selftest` plants both: the",
                  "unit-side move refuses the row, the main-side move releases it with the commit named here."]
    block = NL.join(lines)
    # Assert on the rendered output, not on the tuples that produced it. The first version of this guard checked
    # the rows list, so a mutant that emptied the table's third column while leaving the data intact sailed
    # through - the control driver convicted it, and the guard moved here to earn that conviction permanently.
    rendered = [l for l in block.splitlines() if l.startswith("| `")]
    if len(rendered) != len(rows):
        problems.append("the block renders %d table rows for %d records, so a row is missing or doubled"
                        % (len(rendered), len(rows)))
        return None
    for (path, _what, hv), line in zip(rows, rendered):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or cells[2] != "`%s`" % hv:
            problems.append("the rendered head cell for %s reads %r, not the measured %r"
                            % (path, cells[2:3] or ["(no cell)"], hv))
            return None
    for name, path, c9, _subj in attributed:
        if c9 not in block:
            problems.append("%s is released on a move attributed to %s, which the written block never names, so the "
                            "table would carry a row whose staleness is hidden" % (name, c9))
            return None
    lines += ["", "Screenshots are not committed, following SC-36's row: the five PNGs stay in each run's artifact,",
              "and both witness records digest them. They came back byte-identical between the two runs, which is",
              "the reproducibility the deterministic fixture is meant to give.", MARK_B, ""]
    return NL.join(lines)


def place(text, block):
    """Put the block where the previous one was, or at the end. Never stack a second copy.

    The heading travels inside the block, so a hand-written one left above the markers would otherwise survive
    every rewrite forever - scope.md carried four of them before this rule existed. They are removed only when
    the generated block is already in the file, so a document with no block keeps its own prose untouched.
    """
    if MARK_A in text and MARK_B in text:
        # Every copy of the heading above the markers is an orphan of a hand-written section or of an older block
        # whose heading sat outside the markers; the live one travels inside `block`, so filtering the head region
        # and appending the block leaves exactly one. A regex anchored at the end would only ever remove the last.
        head = NL.join(l for l in text.split(MARK_A)[0].split(NL) if l.strip() != HEADING)
        return head + block.strip(NL) + text.split(MARK_B)[1], "replaced"
    return text.rstrip(NL) + NL + block, "appended"


# Bootstrap for the self-reference: the controls row of this very table is written by the run that would have to
# find it, so the fixture states judge the other rows and `--check` / the shipped write demand all of them. A row
# added to ENTRIES and forgotten in the bundle is therefore still a refusal outside the selftest.
SELFTEST_ENTRIES = [e for e in ENTRIES if e[0] != "logs/INDEX_CONTROLS"]
# The two attribution states, named once so the plant, the state list, and the assertion after the build cannot
# drift into three different spellings of one control.
MAIN_MOVE = "a shared input moved under the record, but through main's merge"
OWN_MOVE = "the same input moved under the record by this unit's own landing"
# The naming of a *rejected* candidate, tested with a count the bundle cannot fall below. Each re-stamp leaves a
# superseded twin behind, so the rejected list only ever grows - and a printed cap of four muted the newest record,
# which is the one an attribution state plants. This state guarantees five so the cap cannot return unnoticed.
FIVE_TWIN = "five rejected records for one prefix, and the refusal has to name every one"
# What the duplicate-record plant actually planted, so the assertion after the build judges the same pair rather
# than guessing at file names from today's HEAD.
PLANTED = {}


def run_selftest(root, gitroot):
    """Each state is a copied bundle with one thing broken. The copy lives outside the repository so the shipped
    bundle's bytes are never the mutant, and the git questions still go to the real checkout."""
    import shutil
    import tempfile
    print("note: the fixture judges %d of %d rows; the controls row this run writes is required by the shipped "
          "build, the one that writes or checks scope.md."
          % (len(SELFTEST_ENTRIES), len(ENTRIES)))
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="sc37-index-selftest-"))
    bad = []
    states = [("the bundle as it stands", True), ("a record deleted", False),
              ("a verdict line removed from a record", False), ("a verdict mentioned rather than printed", False), ("a head that is not a commit", False),
              ("a record pinned to another head", False),
              ("a restored report no longer passing", False),
              ("two records qualify for one prefix, and the descendant has to win", True),
              ("the landing record is gone, so off-chain heads have no voucher", False),
              ("the landing record reports a blob that landed rewritten", False),
              (MAIN_MOVE, True), (OWN_MOVE, False), (FIVE_TWIN, False)]
    # Two of these refusals have to come from the rule they test, not from the row the plant also breaks. The
    # deleted landing record is itself a missing row, so the state is only a control if an off-chain record is
    # convicted for the absence of the voucher too.
    CITE = {"the landing record is gone, so off-chain heads have no voucher": "cannot vouch",
            "the landing record reports a blob that landed rewritten": "cannot vouch"}
    head9 = sh("git", "rev-parse", "HEAD", cwd=str(gitroot))[1].strip()[:9]
    prior9 = sh("git", "rev-parse", "HEAD^1", cwd=str(gitroot))[1].strip()[:9]
    for name, want in states:
        if scratch.exists():
            shutil.rmtree(str(scratch))
        dst = scratch / BUNDLE
        if dst.exists():
            shutil.rmtree(str(dst))
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(str(pathlib.Path(root) / BUNDLE), str(dst))
        PLANTED.clear()
        plant = plant_state(dst, name, head9, str(gitroot), prior9,
                              sh("git", "rev-parse", "HEAD^1", cwd=str(gitroot))[1].strip())
        if plant:
            bad.append("%s -> %s" % (name, plant))
            print("BAD %s -> %s" % (name, plant))
            continue
        problems = []
        block = build(str(scratch), problems, gitroot=gitroot, entries=SELFTEST_ENTRIES)
        released = block is not None
        if released and name.startswith("two records qualify"):
            # A release is not enough here: the state exists to show *which* of the two twins the index chose, and
            # that the other one was a candidate at all. Deleting the descendant and re-building has to make the
            # ancestor appear, otherwise the "descendant wins" result is just the index having one file to read.
            desc9, anc9 = PLANTED.get("pair") or (head9, prior9)
            desc = "ledger-record-selftest-%s.txt" % desc9
            anc = "ledger-record-selftest-%s.txt" % anc9
            if desc not in block:
                released, _ = False, problems.append("the descendant record is absent from the block")
            elif anc in block:
                released, _ = False, problems.append("the ancestor record was chosen over the descendant")
            else:
                twin = scratch / BUNDLE / "logs" / desc
                twin.unlink()
                again = build(str(scratch), [], gitroot=gitroot, entries=SELFTEST_ENTRIES)
                if again is None or anc not in again:
                    released = False
                    problems.append("with the descendant removed the ancestor is still absent, so it was never a "
                                    "qualifying candidate and the comparison proved nothing")
                else:
                    print("    the planted ancestor does qualify on its own, so the choice above was a choice")
        # A release that does not say who moved the file hides the staleness, and a refusal that does not name the
        # unit's own commit could have come from any other rule. So the state is judged by the thing it tests, in
        # both directions. The first version of this block ran only `if released`, which made the conviction case
        # unjudgeable: it wants released=False, so its own assertion was skipped, and any unrelated record in the
        # folder could satisfy the state - a mutant that stops "this unit's own move" from being recognised still
        # looked convicted. Checking the planted record's *name* as well as the commit closes that second escape:
        # text about some other file is not proof about the row this state planted.
        judged = None
        if name == FIVE_TWIN:
            twins = PLANTED.get("twins") or []
            hay = " | ".join(problems)
            hidden = [t for t in twins if t not in hay]
            if not twins:
                judged = "the state planted no twins, so no cap was ever reached"
            elif released:
                judged = "the prefix released a row although every candidate pins a head git does not know"
            elif hidden:
                judged = ("the refusal hides %d of the %d planted records, so a cap is muting them again: %s"
                          % (len(hidden), len(twins), ", ".join(hidden[:2])))
        elif name in (MAIN_MOVE, OWN_MOVE) and released == want:
            cite = PLANTED.get("cite", "")
            rec = pathlib.Path(PLANTED.get("file", "")).name
            hay = (block or "") if name == MAIN_MOVE else " | ".join(problems)
            if not cite or not rec:
                judged = "the state planted no commit and no record name to look for"
            elif cite not in hay:
                judged = ("the %s case never named %r"
                          % ("attribution" if name == MAIN_MOVE else "conviction", cite))
            elif rec not in hay:
                judged = ("the %s names no planted record, so the sentence speaks about some other file: %r absent"
                          % ("block" if name == MAIN_MOVE else "refusal", rec))
        if judged:
            bad.append(name)
            print("BAD %s -> %s" % (name, judged[:150]))
        elif released != want:
            bad.append(name)
            print("BAD %s -> released=%s (want %s) %s" % (name, released, want, (problems or [""])[:1][0][:80]))
        elif CITE.get(name) and not any(CITE[name] in x for x in problems):
            bad.append(name)
            print("BAD %s -> refused for the wrong reason: %s" % (name, " | ".join(x[:48] for x in problems[:2])))
        else:
            print("OK  %s -> released=%s%s" % (name, released,
                  ("" if want else " (%s)" % (problems[0][:74] if problems else ""))
                  + (" | named %s for %s" % (PLANTED.get("cite", "")[-30:], pathlib.Path(PLANTED.get("file", "")).name)
                     if name in (MAIN_MOVE, OWN_MOVE) else "")
                  + (" | named all %d planted twins" % len(PLANTED.get("twins") or []) if name == FIVE_TWIN else "")))
        shutil.rmtree(str(scratch))
    # Placement must be idempotent: writing the block twice leaves one block.
    problems = []
    block = build(str(root), problems, gitroot=gitroot, entries=SELFTEST_ENTRIES)
    if block is None:
        bad.append("idempotence control could not build a block: %s" % (problems[:1] or [""]))
        print("BAD the idempotence control cannot build a block from the real bundle")
    else:
        once, _how = place("head\n", block)
        twice, how2 = place(once, block)
        if twice.count(MARK_A) != 1 or twice.count(MARK_B) != 1 or how2 != "replaced":
            bad.append("the block stacks instead of replacing")
            print("BAD a second placement stacks (%d markers)" % twice.count(MARK_A))
        elif twice.count(HEADING) != 1:
            bad.append("a replacement leaves %d headings" % twice.count(HEADING))
            print("BAD a second placement leaves %d headings" % twice.count(HEADING))
        else:
            print("OK  a second placement replaces the block rather than stacking it")
        # Two hand-written headings above the markers is the shape scope.md actually had; the rule has to remove
        # them, and a file with no generated block yet must still come out with exactly one heading of its own.
        stray = "prose\n\n" + HEADING + "\n\n" + HEADING + "\n\n" + once
        cleaned, how3 = place(stray, block)
        if how3 != "replaced" or cleaned.count(HEADING) != 1:
            bad.append("stray headings above the markers survive the rewrite (%d)" % cleaned.count(HEADING))
            print("BAD stray headings above the markers survive (%d)" % cleaned.count(HEADING))
        elif place("plain prose with no block\n", block)[0].count(HEADING) != 1:
            bad.append("the append path invented or lost a heading")
            print("BAD the append path does not carry exactly one heading")
        else:
            print("OK  hand-written headings above the block are removed, and a file with no block gets one")
    # The first version of this control judged `classify_moves` only through the planted attribution states, and a
    # mutant that deletes the squash clause escaped them: the mover there is a docs commit main cannot reach, so the
    # unreachable-commit clause owned it and the squash clause was never needed. This state asks the one question
    # where only that clause can answer - a mover that IS the certified squash, which main reaches (so the
    # unreachable clause is silent) and which is not an ancestor of its own gated tip (so the branch clause is
    # silent). The two facts are asserted before the call, because a control whose preconditions have quietly gone
    # is worse than no control: it prints OK about nothing.
    gates, gwhy = landing_proof(str(root), gitroot)
    if not gates:
        bad.append("the squash-ownership control has no qualifying landing record: %s" % (gwhy or "")[:110])
        print("BAD the squash-ownership control cannot run, so the squash clause goes unjudged")
    else:
        main_sha = sh("git", "rev-parse", "origin/main", cwd=str(gitroot))[1].strip()
        # Several landing records are the normal shape once a unit's own proofs land, so the control takes the first
        # squash whose two preconditions hold on this tree rather than assuming the alphabetically-first file is the
        # one main already carries. If none qualifies, the bundle has no landed squash to judge and the lane says so.
        plant = [(s, g) for s, g in gates if len(s) == 40 and main_sha
                 and is_ancestor(gitroot, s, main_sha) and not is_ancestor(gitroot, s, g)]
        if not plant:
            bad.append("no certified squash in this bundle is both reachable from origin/main and not an ancestor of "
                       "its own gated tip (%d record(s)), so the squash clause cannot be exercised" % len(gates))
            print("BAD the squash-ownership control -> its two preconditions hold for none of the %d squash(es), so "
                  "it would judge the wrong clause" % len(gates))
        else:
            sq = plant[0][0]
            own, fore = classify_moves([("apps/web/e2e/witness-boot.mjs", [(sq, "the squash that landed it")])],
                                       gates, main_sha, gitroot)
            if not own or fore:
                bad.append("the squash %s went to `foreign` (owned %d, foreign %d)" % (sq[:9], len(own), len(fore)))
                print("BAD the squash-ownership control -> the unit's own squash is not recognised as its work")
            elif own[0][1][0][0] != sq:
                bad.append("the squash clause kept a different mover than the planted one (%s)" % own[0][1][0][0][:9])
                print("BAD the squash-ownership control -> the answer does not name the squash it was given")
            else:
                print("OK  the squash-ownership control -> %s is owned by the squash clause alone (main reaches it, "
                      "and it is not an ancestor of its own gated tip)" % sq[:9])
    n = len(states) + 2
    print("selftest: %d states judged, %d misjudged" % (n, len(bad)))
    if bad:
        print("VERDICT: SC37 INDEX SELFTEST RED (%d misjudged)" % len(bad))
        return 1
    print("VERDICT: SC37 INDEX SELFTEST PASS")
    return 0


def plant_state(bundle, name, head9, gitroot=None, prior9="", prior_full=""):
    """Edit one copied record. Returns a reason when the state could not be planted, because a control that was
    never planted proves nothing when it releases. The head-pinned files are chosen by their exact name: picking
    "the last one in the folder" once planted a superseded transcript and reported a conviction that had nothing to
    do with the record the index reads."""
    if name == "the bundle as it stands":
        return ""
    if name == "a record deleted":
        f = bundle / "logs" / ("run-%s-gates.txt" % RUN_SHIPPED)
        if not f.is_file():
            return "the control file is not in the copy"
        f.unlink()
        return ""
    if name == "a verdict mentioned rather than printed":
        # Every candidate for the prefix, not the one the folder happens to offer last: the index would otherwise
        # convict nothing by burying a verdict in a transcript it never reads.
        hits = 0
        for f in sorted((bundle / "logs").glob("patch-selftest-*.txt")):
            lines = f.read_text(encoding="utf-8", errors="replace").split(NL)
            found = [n for n, l in enumerate(lines)
                     if l.strip().startswith("VERDICT: SC37 PATCH GUARDS SELFTEST PASS")]
            if not found:
                continue
            for n in found:
                lines[n] = ("the parker noted that VERDICT: SC37 PATCH GUARDS SELFTEST PASS would have been the "
                            "line, had it printed")
            f.write_text(NL.join(lines), encoding="utf-8", newline="")
            hits += 1
        if not hits:
            return "no patch selftest transcript in the copy prints a verdict line to bury in prose"
        return ""
    f = bundle / "logs" / "boot-guard-attribution-733047111.txt"
    t = f.read_text(encoding="utf-8", errors="replace")
    if name == "a verdict line removed from a record":
        if "normalise in main's guard" not in t:
            return "the control record does not hold the marker"
        f.write_text(t.replace("normalise in main's guard", "the guard line is gone here", 1),
                     encoding="utf-8", newline="")
        return ""
    if name == "a head that is not a commit":
        m = re.search(r"(head this record was written at \.+ )(\w{40})", t)
        if not m:
            return "the control record states no 40-character head"
        new = t[:m.start(2)] + "0" * 40 + t[m.end(2):]
        if new == t:
            return "the planted sha did not change the record"
        f.write_text(new, encoding="utf-8", newline="")
        return ""
    if name == "a record pinned to another head":
        f = bundle / "logs" / ("ledger-row-%s.txt" % head9)
        if not f.is_file():
            f = sorted((bundle / "logs").glob("ledger-row-*.txt"))
            if not f:
                return "the copy holds no ledger row record to repin"
            f = f[-1]
        other = re.search(r"head this record was written at \.+ (\w{40})",
                          (bundle / "logs" / "boot-guard-attribution-733047111.txt")
                          .read_text(encoding="utf-8", errors="replace"))
        if not other:
            return "the boot-guard record states no head to plant the other one with"
        t = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(head this record was written at \.+ )(\w{40})", t)
        if not m or m.group(2) == other.group(1):
            return "the planted head is already the one in the record"
        f.write_text(t[:m.start(2)] + other.group(1) + t[m.end(2):], encoding="utf-8", newline="")
        return ""
    if name in (OWN_MOVE, MAIN_MOVE):
        # Both states plant at one real head - the gated tip the bundle's landing record names - and differ only in
        # which measured input moved above it. Main's later merge moved `apps/web/e2e/witness-boot.mjs`, which the
        # patch selftest read: that pair is the attribution case, and the row has to release with the commit named.
        # This branch's own docs commits moved the bundle's `scripts/` folder, which the scratch inventory read: that
        # pair is the conviction case, and the row has to refuse. Nothing is hardcoded: the head comes out of the
        # landing record, and the commit each state expects is read back from git for the same path the index asks.
        if not gitroot:
            return "the attribution states need the real checkout to ask git who moved each file"
        lrs = sorted((bundle / "logs").glob("landing-squash-*.txt"))
        if not lrs:
            return "the copy holds no landing record to read a gated tip from"
        d0 = lrs[-1].read_text(encoding="utf-8", errors="replace")
        gt = re.search(r"the gated branch tip \.{5,} (\w{9})", d0)
        sq = re.search(r"\n  squash \.{5,} (\w{40})", d0)
        if not (gt and sq):
            return "the landing record states no gated tip and squash to plant an attribution case with"
        gated = sh("git", "rev-parse", gt.group(1), cwd=str(gitroot))[1].strip()
        main_sha = sh("git", "rev-parse", "origin/main", cwd=str(gitroot))[1].strip()
        if len(gated) != 40 or len(main_sha) != 40:
            return "git resolved neither the gated tip nor origin/main to a sha"
        rel = "logs/PATCH_SELFTEST" if name == MAIN_MOVE else "logs/SCRATCH_INVENTORY"
        moves = input_moves(gitroot, gated, rel)
        if not moves:
            return ("no measured input of %s moved between the planted head and HEAD, so this tree holds nothing for "
                    "the attribution rule to judge" % rel)
        owned, foreign = classify_moves(moves, [(sq.group(1), gated)], main_sha, gitroot)
        if name == MAIN_MOVE:
            if owned:
                return ("the input a patch-selftest head reads moved by this unit's own commit %s, so the copy has no "
                        "purely main-side attribution case to plant" % owned[0][1][0][0][:9])
            path, coms = foreign[0]
            cite = "`patch-selftest-%s.txt` read `%s`, moved by `%s`" % (gated[:9], path.split("/")[-1], coms[0][0][:9])
        else:
            if not owned:
                return ("no measured input of the scratch inventory moved by this unit's own commit, so the "
                        "conviction case does not exist in this tree")
            path, coms = owned[0]
            cite = "changed after that by %s" % coms[0][0][:9]
        # The donor is the transcript the index itself picks for that prefix before the plant, judged by the same
        # rules: a name-carried head git knows, the verdict line the entry demands, and a stated head that agrees
        # with the name. Planting on a superseded twin would test the ancestry rule and report it as attribution.
        pat = [e[2] for e in ENTRIES if e[0] == rel][0]
        mk = [e[3] for e in ENTRIES if e[0] == rel][0]
        donors = []
        for q in sorted((bundle / "logs").glob("%s*.txt" % PREFIXED[rel])):
            nh = name_carries_head(q, rel)
            if not nh or not head_is_a_commit(gitroot, nh):
                continue
            tq = q.read_text(encoding="utf-8", errors="replace")
            if not holds(tq, mk):
                continue
            mf = re.search(pat, tq) if pat else None
            if not mf or mf.group(1)[:9] != nh:
                continue
            donors.append((q, nh, tq))
        live = [c for c in donors if not any(o is not c and is_ancestor(gitroot, c[1], o[1]) for o in donors)]
        if len(live) != 1:
            return ("the copy holds %d candidate %s records, so there is no single live one to replant"
                    % (len(live), PREFIXED[rel]))
        src, _nh, d = live[0]
        nname = "%s%s.txt" % (PREFIXED[rel], gated[:9])
        if src.name == nname:
            return "the live record is already pinned at the planted head, so the state was not planted"
        m = re.search(r"(at head )(\w{9})" if name == MAIN_MOVE
                      else r"(head this record was written at \.+ )(\w{40})", d)
        if not m:
            return "the donor record states no head in the shape this index reads"
        value = gated[:9] if name == MAIN_MOVE else gated
        new = d[:m.start(2)] + value + d[m.end(2):]
        if new == d:
            return "the planted head did not change the donor's text"
        (bundle / "logs" / nname).write_text(new, encoding="utf-8", newline="")
        if name != MAIN_MOVE:
            # The planted head sits on the gated branch, which the donor's head is not descended from, so both would
            # qualify and the pair would be convicted by the ambiguity rule rather than by the attribution one. A
            # real re-run at that head replaces the record instead of keeping a twin, so the plant removes the donor.
            src.unlink()
        PLANTED["cite"] = cite
        PLANTED["head"] = gated[:9]
        PLANTED["file"] = nname
        return ""
    if name == FIVE_TWIN:
        # Five records the index has to reject, planted rather than waited for. Every re-stamp leaves a superseded
        # twin behind, so a state that relied on the folder having grown past the printed cap would stop testing the
        # cap the day the folder is tidied - and would look like a pass while doing it. Each twin pins a sha git has
        # never seen, so the rejection is the unknown-head rule and the record's prose stays readable: what is under
        # test here is whether the refusal can still be *pointed at* each file it judged.
        pref = PREFIXED["logs/SCRATCH_INVENTORY"]
        donor = sorted((bundle / "logs").glob("%s*.txt" % pref))
        if not donor:
            return "the copy holds no scratch inventory to copy the twins from"
        d = donor[-1].read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(head this record was written at \.+ )(\w{40})", d)
        if not m:
            return "the donor record states no head in the shape this index reads"
        for q in donor:
            q.unlink()
        PLANTED["twins"] = []
        for k in range(5):
            sha = ("deadbee%02d" % k).ljust(40, "0")
            nm = "%s%s.txt" % (pref, sha[:9])
            (bundle / "logs" / nm).write_text(d[:m.start(2)] + sha + d[m.end(2):], encoding="utf-8", newline="")
            PLANTED["twins"].append(nm)
        if len(set(PLANTED["twins"])) != 5:
            return "the five planted heads collapse to %d file names, so the cap is not being tested" % len(set(PLANTED["twins"]))
        return ""
    if name.startswith("two records qualify"):
        if not gitroot:
            return "the duplicate-record state needs the real checkout to ask git about ancestry"
        picks = []
        # A stamped record qualifies the way the index qualifies it, which after a squash-merge includes the heads
        # the landing record vouches for. Requiring HEAD-ancestry here made the state unplantable on the first run
        # above the merge: 0 candidates, so nothing was compared.
        gates, _gr = landing_proof(str(pathlib.Path(bundle).parents[len(BUNDLE.split("/")) - 1]), gitroot)
        for q in sorted((bundle / "logs").glob("ledger-record-selftest-*.txt")):
            m = re.search(r"head this record was written at \.+ (\w{40})",
                          q.read_text(encoding="utf-8", errors="replace"))
            h = m.group(1) if m else ""
            if len(h) == 40 and head_is_a_commit(gitroot, h) and (
                    is_ancestor(gitroot, h, "HEAD")
                    or any(is_ancestor(gitroot, h, g) for _s, g in gates)):
                picks.append((q, h))
        # The descendant is the stamped record this index already picks for the prefix, whatever head it pins.
        # Requiring it to be named after today's HEAD made the state rot on the next commit, because a record is
        # always written below the commit that carries it - which is the very thing the ancestry rule exists for.
        live = [c for c in picks if not any(o is not c and is_ancestor(gitroot, c[1], o[1]) for o in picks)]
        if len(live) != 1:
            return ("the copy holds %d qualifying stamped records, so there is no single descendant to duplicate"
                    % len(live))
        src, desc_head = live[0]
        anc_full = sh("git", "rev-parse", "%s^1" % desc_head, cwd=str(gitroot))[1].strip()
        if len(anc_full) != 40:
            return "git gave no usable ancestor head to plant the twin at"
        desc9 = src.stem.rsplit("-", 1)[-1]
        d = src.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(head this record was written at \.+ )(\w{40})", d)
        if not m:
            return "the stamped record states no head, so a twin of it would certify nothing"
        twin = d[:m.start(2)] + anc_full + d[m.end(2):]
        if twin == d:
            return "the planted twin does not state a different head"
        (bundle / "logs" / ("ledger-record-selftest-%s.txt" % anc_full[:9])).write_text(twin, encoding="utf-8",
                                                                                        newline="")
        PLANTED["pair"] = (desc9, anc_full[:9])
        return ""
    if name == "a restored report no longer passing":
        j = bundle / "artifacts" / "superseded-run-50510744604" / "projects-scenario-menu-state-evidence.json"
        d = j.read_text(encoding="utf-8", errors="replace")
        if '"status": "passed"' not in d:
            return "the restored report does not read passed, so the state is already broken"
        j.write_text(d.replace('"status": "passed"', '"status": "failed"', 1), encoding="utf-8", newline="")
        return ""
    if name == "the landing record is gone, so off-chain heads have no voucher":
        hits = sorted((bundle / "logs").glob("landing-squash-*.txt"))
        if not hits:
            return "the copy holds no landing record to remove"
        for f in hits:
            f.unlink()
        return ""
    if name == "the landing record reports a blob that landed rewritten":
        hits = sorted((bundle / "logs").glob("landing-squash-*.txt"))
        if not hits:
            return "the copy holds no landing record to edit"
        n = 0
        for f in hits:
            d = f.read_text(encoding="utf-8", errors="replace")
            if "differs from the branch's blob: 0" not in d:
                continue
            new = d.replace("differs from the branch's blob: 0",
                            "differs from the branch's blob: 1 -> docs/audit/fix-log-scenario.md", 1)
            if new == d:
                return "the planted edit did not change the record"
            f.write_text(new, encoding="utf-8", newline="")
            n += 1
        if not n:
            return "no landing record in the copy states a rewritten-blob count"
        return ""
    return "unknown control %r" % name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--check", action="store_true", help="measure and print, write nothing")
    ap.add_argument("--selftest", action="store_true", help="judge planted bundles, write nothing")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.selftest:
        return run_selftest(root, str(root))
    problems = []
    block = build(str(root), problems)
    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 EVIDENCE INDEX NOT WRITTEN")
        return 1
    if a.check:
        print(block)
        print("VERDICT: SC37 EVIDENCE INDEX MEASURED (--check, nothing written)")
        return 0
    f = root / BUNDLE / SCOPE
    before = f.read_bytes()
    new, how = place(f.read_text(encoding="utf-8", errors="replace"), block)
    f.write_text(new, encoding="utf-8", newline="")
    back = f.read_text(encoding="utf-8", errors="replace")
    if back != new:
        raise SystemExit("ABORT the scope.md on disk is not the text written")
    if back.count(MARK_A) != 1 or back.count(MARK_B) != 1:
        raise SystemExit("ABORT the markers are not unique, so the next run cannot find its own section")
    if back.count(HEADING) != 1:
        raise SystemExit("ABORT the file holds %d copies of the section heading, so a reader cannot tell which"
                         " block is live" % back.count(HEADING))
    if len(block.splitlines()) > len(back.splitlines()):
        raise SystemExit("ABORT the written file is shorter than the block, so the head was lost")
    print("wrote %s (%s the block, %d records, %d B -> %d B)"
          % (f.relative_to(root), how, len(ENTRIES), len(before), len(f.read_bytes())))
    print("VERDICT: SC37 EVIDENCE INDEX WRITTEN FROM RECORDS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
