"""SC-33 — the cheap, static half of this unit's gates, recomputed in one pass on the tree.

Run as:  python -B sc33-final-gates.py <worktree-root>

The unit puts an id beside every warning the merge service says, and teaches the dialog to translate
from that id while keeping the served sentence as the fallback (DEC-008, DEC-014). Nothing in that
design survives on words: it survives only while the server's sentence still has the shape the
client's parse depends on. So the legs here are:

* controls first — the removal scanner, the body parser, and the coupling probe each have to convict a
  planted defect before their own clean reading is worth anything;
* every Python file the unit touched compiles, and the browser probe plus each injected `evaluate`
  body parse as text the page can actually run;
* the client's warning table covers exactly the ids the server can send, and the *live* sentences are
  read back through the same parse the dialog runs: the count the Persian line quotes is the plan's
  own relationship total, the field list is the plan's own scheduling list, the tense marker says
  preview in the preview answer and not-preview in the applied one, and the Help citation stays on
  the near side of the `): ` the client splits on;
* no id is orphaned and no served sentence is unreachable: the pairing comes from one pass in
  `_warning_pairs`, so a second list built from a second set of conditions is the bug this prevents;
* the fix-log and every touched path keep the working copy's line endings, with no NULs;
* the citation census of the tree, read through the committed checker, quoted as measured.

Heavy legs (backend suite, client suite, typecheck, the S15 page witness) are armed separately; this
script never asks for the RAM window those need.
"""
import inspect
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
PY = sys.executable
NODE = os.environ.get("CUBI_NODE", "node")
CENSUS = os.path.join(ROOT, "docs", "workspace", "evidence", "sc30-blind-cite-quotations-2026-12-15",
                      "scripts", "sc30-tree-census.py")
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13",
                       "enumerate-cites3.py")
BODY_CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-evaluate-bodies.py")
PROBE = "apps/web/e2e/projects-scenario-e2e.mjs"
DIALOG = "apps/web/src/scenario-merge-dialog.ts"
API = "apps/web/src/scenario-api.ts"
PYTHON_TOUCHED = ["src/construction_pm/scenario_merge.py", "tests/test_scenario_merge.py"]
TOUCHED = PYTHON_TOUCHED + [
    DIALOG,
    API,
    "apps/web/src/scenario-merge-dialog.test.ts",
    "apps/web/src/scenario-api.test.ts",
    "apps/web/src/scenario-difference-report.test.ts",
    PROBE,
]
REMOVAL = re.compile(r"(assert|pytest\.raises|\braise\b|\bdef test_|\bit\(|\btest\()")
FAILURES = []


def verdict(name, ok, detail=""):
    print("%-46s %s %s" % (name, "OK" if ok else "FAIL", detail))
    if not ok:
        FAILURES.append(name)


def git(*args):
    return subprocess.run(("git",) + args, cwd=ROOT, capture_output=True).stdout.decode("utf-8", "replace")


def read(rel):
    with open(os.path.join(ROOT, *rel.split("/")), encoding="utf-8", errors="replace") as handle:
        return handle.read()


def run(argv, cwd=None):
    return subprocess.run(argv, cwd=cwd or ROOT, capture_output=True)


# ------------------------------------------------------------------ control: removal scanner
def flags(line):
    """The exact predicate the diff leg below runs, so the control tests the filter and not a copy."""
    return line.startswith("-") and not line.startswith("---") and REMOVAL.search(line[1:])


planted = ["+ assert kept == True", "- assert removed == False", "-def test_gone():",
           "-    pytest.raises(ValueError)", "--- a/tests/test_scenario_merge.py"]
verdict("control: scanner sees each removal", [l for l in planted if flags(l)] == planted[1:4],
        str([l for l in planted if flags(l)]))
verdict("control: scanner ignores an addition and a header",
        not any(flags(l) for l in (planted[0], planted[4])), "%r %r" % (planted[0], planted[4]))

diff = git("diff", "-U0", "HEAD", "--", "tests", "src", "apps/web", "docs")
removed = [line for line in diff.splitlines() if flags(line)]
verdict("no assertion removed in the diff", not removed, "%d lines" % len(removed))
for line in removed[:12]:
    print("    removed:", line[:160])

# ------------------------------------------------------------------ compile / parse sweep
for rel in PYTHON_TOUCHED:
    path = os.path.join(ROOT, *rel.split("/"))
    try:
        compile(read(rel), path, "exec")
        verdict("compile %s" % os.path.basename(rel), True)
    except (OSError, SyntaxError) as error:
        verdict("compile %s" % os.path.basename(rel), False, repr(error))

check = run((NODE, "--check", os.path.join(ROOT, *PROBE.split("/"))))
verdict("node --check e2e probe", check.returncode == 0,
        check.stderr.decode("utf-8", "replace").strip()[:200])

if not os.path.exists(BODY_CHECK):
    verdict("evaluate-body parser present", False, BODY_CHECK)
else:
    bodies = run((PY, "-B", BODY_CHECK, os.path.join(ROOT, *PROBE.split("/"))))
    text = bodies.stdout.decode("utf-8", "replace")
    clean = re.search(r"clean=(\d+) parseBad=(\d+) literalBad=(\d+)", text)
    verdict("every injected evaluate body parses", bodies.returncode == 0 and bool(clean),
            clean.group(0) if clean else text.strip()[:200])
    verdict("control: body parser convicts a dropped backslash",
            "VERDICT: PROBE BODIES PARSE" in text and "control victim" in text,
            (clean.group(0) if clean else "") + " | " + " ".join(
                l for l in text.splitlines() if l.startswith("control output"))[:110])

# ------------------------------------------------------------------ cross-language coupling
sys.path.insert(0, os.path.join(ROOT, "src"))
from construction_pm import scenario_merge as merge_mod  # noqa: E402
from construction_pm.scenario_merge import MergeOperation, MergePlan, ScenarioMergeService  # noqa: E402

verdict("module read from this checkout",
        os.path.realpath(merge_mod.__file__).startswith(os.path.realpath(ROOT) + os.sep), merge_mod.__file__)

REL = merge_mod.RELATIONSHIP_REMOVAL_WARNING
MANUAL = merge_mod.MANUAL_DELETION_WARNING
NO_PRIOR = merge_mod.NO_PRIOR_BASELINE_WARNING
SCHED = merge_mod.SCHEDULING_FIELDS_WARNING
server_ids = [REL, MANUAL, NO_PRIOR, SCHED]
CITATIONS = {REL: "(DEC-001)", MANUAL: "(G57535-02 p.113)", NO_PRIOR: "(G57535-02 p.22)",
             SCHED: "(G57535-02 p.25)"}

dialog = read(DIALOG)
start = dialog.find("warningSentences: Record")
table = dialog[start:]
table = table[:table.find("\n};")]
client_ids = re.findall(r'^\s{2}([a-z_]+): \(locale', table, re.M)
verdict("client table has four ids", len(client_ids) == 4, str(client_ids))
verdict("client ids are exactly the server's", sorted(client_ids) == sorted(server_ids),
        "server %s / client %s" % (server_ids, client_ids))

# A plan that earns all four notes: two relationship removals, one surviving deletion, an unmarked
# baseline, and two hidden scheduling dates.
PLAN = MergePlan(operations=[
    MergeOperation(kind="relationship.delete", domain="activities", entity_id="REL-1",
                   activity_id="A110", fields=(), payload=None, expected_revision=None, scope=None),
    MergeOperation(kind="relationship.delete", domain="activities", entity_id="REL-2",
                   activity_id="A120", fields=(), payload=None, expected_revision=None, scope=None),
], manual_deletions=[{"entity_id": "A110"}],
    scheduling_fields=["A100.planned_finish", "A101.planned_start"])
DELETED = len([op for op in PLAN.operations if op.kind == "relationship.delete"])
FIELD_LIST = ", ".join(PLAN.scheduling_fields)


# --- the dialog's own parse, transcribed. `scenario-merge-dialog.ts` derives three values from the
# served text: a count (regex `^(\d+) source relationship\(s\)`), a field list (slice after the
# first `): `), and two tense flags (`includes("would be removed")`, `includes("is marked")`,
# `includes("would be updated")`). Reading the live sentences back through that transcription is what
# makes a server-side reword land here instead of on the operator's screen.
def parse(sentence):
    count = (re.match(r"^(\d+) source relationship\(s\)", sentence) or [None, ""])[1]
    at = sentence.find("): ")
    return {
        "count": count,
        "fields": "" if at < 0 else sentence[at + 3:],
        "split": at,
        "rel_preview": "would be removed" in sentence,
        "prior_preview": "is marked" in sentence,
        "sched_preview": "would be updated" in sentence,
    }


def drift_of(pair_map):
    bad = []
    for key in server_ids:
        for label in ("preview", "applied"):
            sentence = pair_map[label][key]
            got = parse(sentence)
            want_preview = label == "preview"
            if CITATIONS[key] not in sentence:
                bad.append("%s/%s lost its citation" % (key, label))
            # Every note is one full sentence, except the scheduling note, which the service ends on
            # the field list it appends — the shape the client slices, so a trailing stop there would
            # be carried into the translated line.
            tail_ok = sentence.endswith(FIELD_LIST) if key == SCHED else sentence.rstrip().endswith(".")
            if not tail_ok:
                bad.append("%s/%s runs on past its clause" % (key, label))
            if key == REL:
                if got["count"] != str(DELETED):
                    bad.append("%s/%s count %r != plan %d" % (key, label, got["count"], DELETED))
                if got["rel_preview"] != want_preview:
                    bad.append("%s/%s tense flag %r" % (key, label, got["rel_preview"]))
            if key == NO_PRIOR and got["prior_preview"] != want_preview:
                bad.append("%s/%s tense flag %r" % (key, label, got["prior_preview"]))
            if key == SCHED:
                if got["fields"] != FIELD_LIST:
                    bad.append("%s/%s field list %r" % (key, label, got["fields"][:40]))
                if sentence.count("): ") != 1:
                    bad.append("%s/%s has %d split markers" % (key, label, sentence.count("): ")))
                elif sentence.index(CITATIONS[key]) > got["split"]:
                    bad.append("%s/%s citation sits past the split" % (key, label))
                if got["sched_preview"] != want_preview:
                    bad.append("%s/%s tense flag %r" % (key, label, got["sched_preview"]))
    # manual_deletion_required has no parse to break; its coupling is the vocabulary itself.
    for label in ("preview", "applied"):
        if MANUAL not in pair_map[label][MANUAL]:
            bad.append("%s/%s no longer names the response field" % (MANUAL, label))
    return bad


pairs = {}
for label, dry in (("preview", True), ("applied", False)):
    got = ScenarioMergeService._warning_pairs(None, PLAN, baseline={}, dry_run=dry)
    keys = [k for k, _s in got]
    verdict("%s: one key per served sentence" % label, len(keys) == 4 and len(set(keys)) == 4, str(keys))
    verdict("%s: keys follow the server's own order" % label, keys == server_ids, str(keys))
    pairs[label] = dict(got)

drift = drift_of(pairs)
verdict("live sentences survive the dialog's parse", not drift, "; ".join(drift[:4]))
verdict("the client would not fall back on any id",
        not [k for k in server_ids
             if (parse(pairs["preview"][k])["count"] == "" if k == REL else False)
             or (parse(pairs["preview"][k])["fields"] == "" if k == SCHED else False)])

# Controls. Each is the drift the leg claims to catch, planted in a copy and convicted — not a
# nonsense string that would fail any checker.
def copy(**over):
    out = {"preview": dict(pairs["preview"]), "applied": dict(pairs["applied"])}
    for label, (key, sentence) in over.items():
        out[label][key] = sentence
    return out


c1 = copy(preview=(NO_PRIOR, pairs["preview"][NO_PRIOR].replace("is marked", "has been flagged")))
verdict("control: a reworded tense marker convicts",
        any(NO_PRIOR in d and "tense" in d for d in drift_of(c1)), "; ".join(drift_of(c1)[:2]))
c2 = copy(applied=(NO_PRIOR, pairs["applied"][NO_PRIOR].replace("was created", "is marked")))
verdict("control: a tense-blind apply sentence convicts",
        any(NO_PRIOR in d and "tense" in d for d in drift_of(c2)), "; ".join(drift_of(c2)[:2]))
c3 = copy(preview=(SCHED, pairs["preview"][SCHED].replace(CITATIONS[SCHED] + ": ", ": ") + " " + CITATIONS[SCHED]))
verdict("control: a citation past the split convicts",
        any(SCHED in d for d in drift_of(c3)), "; ".join(drift_of(c3)[:2]))
c4 = copy(preview=(REL, pairs["preview"][REL].replace("2 source", "3 source", 1)))
verdict("control: a served count off the plan convicts",
        any(REL in d and "count" in d for d in drift_of(c4)), "; ".join(drift_of(c4)[:2]))
c5 = copy(preview=(MANUAL, pairs["preview"][MANUAL].replace("manual_deletion_required", "manual deletions")))
verdict("control: renaming the field in the sentence convicts",
        any(MANUAL in d and "response field" in d for d in drift_of(c5)), "; ".join(drift_of(c5)[:2]))

# One pass over the conditions, so no id can be paired from a second list.
src = inspect.getsource(ScenarioMergeService._warning_pairs)
counts = {n: src.count(n) for n in ("RELATIONSHIP_REMOVAL_WARNING", "MANUAL_DELETION_WARNING",
                                    "NO_PRIOR_BASELINE_WARNING", "SCHEDULING_FIELDS_WARNING")}
verdict("_warning_pairs appends each id exactly once", all(v == 1 for v in counts.values()), str(counts))
verdict("the sentences-only view reads from the pairs",
        "self._warning_pairs(plan, baseline=baseline, dry_run=dry_run)"
        in inspect.getsource(ScenarioMergeService._warnings), "no second list")

# Persian half of the table: one non-English line per id, and the shared tokens survive it.
blocks = [(m.group(1), m.start()) for m in re.finditer(r'^\s{2}([a-z_]+): \(locale', table, re.M)]
per_id = {}
for index, (key, at) in enumerate(blocks):
    end = blocks[index + 1][1] if index + 1 < len(blocks) else len(table)
    per_id[key] = table[at:end]
verdict("every id has its own branch", sorted(per_id) == sorted(server_ids), str(sorted(per_id)))
verdict("every branch writes Persian",
        all(len(re.findall(r"[؀-ۿ]", text)) > 20 for text in per_id.values()),
        str({k: len(re.findall(r"[؀-ۿ]", v)) for k, v in per_id.items()}))
verdict("the tokens the operator reads back survive",
        "manual_deletion_required" in per_id[MANUAL] and "(DEC-001)" in per_id[REL]
        and "G57535-02" in per_id[NO_PRIOR] and "G57535-02" in per_id[SCHED])
verdict("dialog renders one item per warning",
        'data-scenario-warning="' in dialog and "warningLines.length" in dialog)
verdict("api parses the ids additively",
        "value.warning_keys !== undefined && !Array.isArray(value.warning_keys)" in read(API))

# ------------------------------------------------------------------ line endings / NULs
for rel in TOUCHED:
    raw = open(os.path.join(ROOT, *rel.split("/")), "rb").read()
    crlf, lf, nul = raw.count(b"\r\n"), raw.count(b"\n"), raw.count(b"\x00")
    verdict("line endings %s" % os.path.basename(rel), crlf == lf and nul == 0 and lf > 0,
            "crlf %d lf %d nul %d" % (crlf, lf, nul))

log = os.path.join(ROOT, "docs/audit/fix-log-scenario.md")
if os.path.exists(log):
    raw = open(log, "rb").read()
    verdict("fix-log stays CRLF", raw.count(b"\r\n") == raw.count(b"\n") and raw.count(b"\n") > 0,
            "crlf %d lf %d" % (raw.count(b"\r\n"), raw.count(b"\n")))

# ------------------------------------------------------------------ census
if not os.path.exists(CENSUS):
    verdict("census instrument present", False, CENSUS)
else:
    census = run((PY, "-B", CENSUS, ROOT))
    text = census.stdout.decode("utf-8", "replace")
    print("--- census of the tree as it stands ---")
    print(text.rstrip())
    rows = re.search(r"working tree rows (\d+).*blind (\d+)", text)
    verdict("census readable", bool(rows) and census.returncode == 0, census.returncode)
    if os.path.exists(CHECKER):
        digest = run((PY, "-B", "-c",
                      "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())",
                      CHECKER)).stdout.decode().strip()
        print("checker bytes %d sha256 %s" % (os.path.getsize(CHECKER), digest[:12]))
        print("note: the checker's committed blob is LF; this working copy is the autocrlf export, so "
              "the digest printed here is the CRLF form and is not the pinned value.")

print("\nVERDICT: %s" % ("SC33 STATIC GATES PASS" if not FAILURES else "FAILURES: %s" % FAILURES))
sys.exit(0 if not FAILURES else 1)
