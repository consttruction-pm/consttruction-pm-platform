"""SC-35, half 2a — fill SC-33's two TODO fields from records that actually executed, or refuse.

Why this exists: PR #2487 merged SC-33's product paths (merge `dd6cb8b50`, 2026-12-17T20:44:48Z) but not its ledger
row, so `docs/audit/fix-log-scenario.md` on main has an SC-30..SC-32 and an SC-34 entry and no SC-33 between them.
The drafted row sits in the unit's own evidence folder with two placeholders: **The gate.** and **Witness, and its
limit.** both still say TODO. SC-33's committed filler (`sc33-fixlog-fill.py`) reads a seven-leg local heavy-gates
log, and that lane never opened — the window never came. What ran instead is what this unit is meant to use:
GitHub-hosted runners. So the two sentences are filled from the CI matrix record and from the browser-witness
bundle, and every figure is *read* out of those artifacts in this pass rather than typed.

Guards, each proved by `--selftest` before the instrument is trusted with the draft:
  * the CI record must still say `VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD`, must name the same head in its
    `headSha` line and its per-version lines, and its bucket tally must be read from its own line;
  * the witness bundle's `gitHead` and `testedCodeSha` must be the same commit, that commit must contain SC-33's
    landing merge (`git merge-base --is-ancestor`), and both `s15-warnings-in-*` screenshots must be present;
  * the S15 record's served ids and rendered ids must be equal, and its Persian line non-empty — a witness that
    translated nothing must not be quoted as a translation;
  * the landed footprint is recounted from `git diff --numstat <merge>^1 <merge>`, so the row cannot inherit the
    branch-time count of a commit that later gained a CI-repair round;
  * the four `scripts/` references in the draft name files that live under the evidence bundle on main, and each
    rewritten path is checked to exist before the entry is written.

Run: python -B fill-sc33-row.py <checkout-root> [--dry] [--selftest]
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

BUNDLE = "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16"
SCRIPTS = f"{BUNDLE}/scripts"
DRAFT = f"{BUNDLE}/fixlog-sc33-entry.md"
CI_RECORD = f"{BUNDLE}/ci-green-ca5b6120f.txt"
GATES_RECORD = f"{BUNDLE}/final-gates-carried-main.txt"
BASE_RECORD = f"{BUNDLE}/base-census-head.txt"
ADDED_RECORD = f"{BUNDLE}/added-cite-rows.txt"
CITATION_RECORD = f"{BUNDLE}/evaluate-bodies.txt"

CI_RUN = "50149862286"
CI_HEAD = "ca5b6120f"
LANDING_MERGE = "dd6cb8b50"
WITNESS_RUN = "50257842780"
EVIDENCE_JSON = "apps/web/e2e/artifacts/projects-scenario-e2e/projects-scenario-evidence.json"

TODO_GATE = "TODO — fill from the evidence folder: the backend legs, the client totals, typecheck, and the S15 witness."
TODO_WITNESS = (
    "TODO — the leg needs the Chrome-and-server window and is carried until its log is parked in\n"
    "this unit's evidence folder."
)

MOVED_OLD = "Eight files, 691 insertions and 17 deletions:"
MOVED_NEW = (
    "Nine product and test files, {ins} insertions against {dele} deletions, recounted from the landed merge "
    "`{merge}` rather than inherited from the branch (the draft's 8 files / 691 insertions was measured before the "
    "CI-repair round grew `tests/test_scenario_merge.py` by 31 lines and `apps/web/src/scenario-api.test.ts` by 2, "
    "and before the pairing table joined):"
)
LIST_OLD = (
    "the three colocated tests, and `apps/web/e2e/projects-scenario-e2e.mjs`\n(leg S15)."
)
LIST_NEW = (
    "the three colocated tests, `tests/test_scenario_merge.py`, `apps/web/e2e/projects-scenario-e2e.mjs` (leg S15), "
    "and two rows of `tests/test_help_quote_pairing.py`'s census table."
)
DEL_OLD = (
    "Every deletion sits in the one Python function that stopped building two lists; no test file lost a line. Three"
)
DEL_NEW = (
    "Seventeen of the deletions sit in the one Python function that stopped building two lists; the other two are "
    "rows of the pairing table that this unit's own added cites made stale, amended to green counts only, with the "
    "reason written under the table instead of here. Three"
)

GATE_FILL = (
    "The heavy half ran where Line 2 runs heavy legs now: on GitHub-hosted runners, on the head that merged. Run "
    "`{ci_run}` on `{ci_head}` reads `test (3.11)`, `test (3.12)` and `test (3.13)` each at {py_passed} passed, "
    "{py_skipped} skipped, {py_subtests} subtests passed and {py_failed} failed, taken from each job's own pytest "
    "summary line rather than from the run's conclusion, and its check table is {checks_pass} of {checks_total}: the "
    "three matrix jobs, `web`, the four `typecheck (apps/*)` legs and both Vercel checks. `{ci_record}` prints the "
    "run's `headSha` and compares it against the pushed head before it prints anything else, and ends "
    "`VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD`. The {py_skipped} skips are quoted as the job wrote them: this "
    "unit produced no attribution record for them, so no sentence here claims to explain them. The `web` leg's own "
    "vitest totals live in its job log; this row quotes that leg's verdict rather than retyping a number it did not "
    "read."
)

WITNESS_FILL = (
    "It was taken, on a runner. Leg S15 of `projects-scenario-e2e.mjs` ran in witness run `{witness_run}`, whose "
    "evidence JSON pins `gitHead` and `testedCodeSha` to the same commit, `{witness_sha}`, and `{landing}` — SC-33's "
    "landing merge — is an ancestor of that commit, so the page the runner drove carried this unit's ids. The bundle "
    "reads {scen} scenarios, `passed {passed} failed {failed} skipped {skipped}`, empty `exceptions`, `consoleErrors` "
    "and `apiFailures` arrays, and {shots} screenshots, among them `s15-warnings-in-english.png` and "
    "`s15-warnings-in-persian.png`. The S15 record itself: `englishIds {served}`, `persianIds {rendered}`, "
    "{english_lines} English line and one Persian line under the heading `{label}`. That project's preview served "
    "exactly one warning, and the ids the page rendered under the Persian heading are the ids the server sent, "
    "translated rather than copied; the four-note plan that exercises all four ids is the Python half, which is where "
    "a missing id would surface first."
)

CENSUS_OLD = """**Census.** The branch's own baseline is re-measured here rather than inherited from the pin, because main gained 7 commits
since `890cea69b` and now sits at `586d860c7`, carried into this branch by `b0b72e97f`: an export of main's tree at this
branch's base counts rows 526, blind 307, `ANCHOR-AGREE` 84, while this tree counts rows 544, blind 314, `ANCHOR-AGREE` 95
— with `AGREE` 111, `GROUP` 24 and `NO-QUOTE` 172 unchanged and the fix-log itself still 152 rows / 84 blind. The unit
moves the table by eighteen rows: eleven cites sit under a corpus band that proves them, and seven are blind because they
sit inside test fixtures that copy the service's own sentences — a fixture that dropped the citation from the sentence
would be asserting against a string the product never sends. Twenty added lines carry a cite; the two that do not move the
table reuse a citation the rewrite left in place, and `added-cite-rows.txt` lists every one of them row for row. Writing"""
CENSUS_NEW = """**Census.** The branch's own baseline is re-measured here rather than inherited from the pin, because main had gained 7 commits
since `890cea69b` and sat at `586d860c7`, carried into SC-33's branch by `b0b72e97f`: `base-census-head.txt` counts a
main export at that branch's base as rows {base_rows}, blind {base_blind}, `ANCHOR-AGREE` {base_anchor}, and
`final-gates-carried-main.txt` counts the SC-33 tree at rows {head_rows}, blind {head_blind}, `ANCHOR-AGREE` {head_anchor}
— with `AGREE` {agree}, `GROUP` {group} and `NO-QUOTE` {no_quote} unchanged and the fix-log at that merge reading
{fixlog_rows} rows / {fixlog_blind} blind. The table therefore gains {rows_delta} rows, of which {blind_delta} are blind and
{anchor_delta} are cited under a corpus band that proves them. `added-cite-rows.txt` lists the {cite_added} cites that
sit on lines this unit added — {cite_anchor} `ANCHOR-AGREE` and {cite_blind} `NOT-IN-CORPUS`, row for row — and the row
count moves by less than that because two of those cites reuse a citation the rewrite left on the same line; the blind
ones are the fixtures that copy the service's own sentences, where a fixture that dropped the citation would be
asserting against a string the product never sends. Writing"""


def run(*argv, cwd=None):
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def need(cond, reason):
    if not cond:
        raise SystemExit("ABORT: " + reason)


def read(root, rel):
    p = pathlib.Path(root) / rel
    need(p.exists(), f"record not present: {rel}")
    return p.read_text(encoding="utf-8")


def read_ci(root):
    text = read(root, CI_RECORD)
    need("VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD" in text, f"{CI_RECORD} no longer ends in the passing verdict")
    need(f"Run {CI_RUN}" in text, f"{CI_RECORD} names no such run")
    need(f"headSha {CI_HEAD}" in text, f"{CI_RECORD} did not check the pushed head before printing")
    lines = [l for l in text.splitlines() if re.match(r"\s+test \(3\.\d+\)\s+job \d+ \| success", l)]
    need(len(lines) == 3, f"{CI_RECORD} yields {len(lines)} matrix summary lines, not 3")
    totals = []
    for l in lines:
        m = re.search(r"(\d+) passed, (\d+) skipped, (\d+)(?:,\s*\d+ warnings,)? (\d+) subtests passed", l) or \
            re.search(r"(\d+) passed, (\d+) skipped,.*?(\d+) warnings, (\d+) subtests passed", l)
        need(m, f"{CI_RECORD} line without a parseable pytest summary: {l.strip()[:90]}")
        cols = l.split("|")
        need(len(cols) >= 4, f"{CI_RECORD} matrix line is missing its steps or summary column: {l.strip()[:90]}")
        # The conclusion word is not enough: a job can be "success" with a skipped step, and the record prints
        # the pytest tail beside it, so both columns are read rather than the sentence that summarises them.
        steps = re.fullmatch(r"\s*steps (\d+)/(\d+) success\s*", cols[2])
        need(steps and steps.group(1) == steps.group(2),
             f"a matrix job did not finish every step green: {cols[2].strip()!r}")
        tail = next((c for c in cols[3:] if re.search(r"\bfailed \d+\b", c)), None)
        need(tail is not None, f"{CI_RECORD} matrix line carries no failed/errors summary column: {l.strip()[:90]}")
        need(re.search(r"\bfailed 0\b", tail) and re.search(r"\berrors 0\b", tail),
             f"a matrix line's summary reports failures or errors: {tail.strip()[:70]}")
        need(f"passed {m.group(1)}" in tail,
             f"{CI_RECORD} line disagrees with itself on the passed count: {l.strip()[:90]}")
        totals.append(tuple(int(x) for x in m.groups()))
    need({t[:2] + t[3:] for t in totals} == {totals[0][:2] + totals[0][3:]},
         f"the three matrix jobs disagree on passed/skipped/subtests: {totals}")
    tally = re.search(r"bucket tally: pass=(\d+) \| total (\d+)", text)
    need(tally, f"{CI_RECORD} has no bucket tally line to quote")
    checks_pass, checks_total = int(tally.group(1)), int(tally.group(2))
    need(checks_pass == checks_total, f"the record's own tally is not green: {checks_pass}/{checks_total}")
    return {
        "ci_run": CI_RUN, "ci_head": CI_HEAD, "ci_record": pathlib.Path(CI_RECORD).name,
        "py_passed": totals[0][0], "py_skipped": totals[0][1], "py_warnings": totals[0][2],
        "py_subtests": totals[0][3], "py_failed": 0,
        "checks_pass": checks_pass, "checks_total": checks_total,
    }


def read_census(root):
    base = read(root, BASE_RECORD)
    head = read(root, GATES_RECORD)
    added = read(root, ADDED_RECORD)
    mb = re.search(r"baseline \w+: rows (\d+) files \d+ skipped \d+ \{[^}]*'ANCHOR-AGREE': (\d+)[^}]*\} blind (\d+)", base)
    need(mb, f"{BASE_RECORD} has no parsable baseline census line")
    base_rows, base_anchor, base_blind = int(mb.group(1)), int(mb.group(2)), int(mb.group(3))
    mh = re.search(r"working tree rows (\d+) files (\d+) \{([^}]*)\} blind (\d+)", head)
    need(mh, f"{GATES_RECORD} has no parsable working-tree census line")
    head_rows, kinds, head_blind = int(mh.group(1)), mh.group(3), int(mh.group(4))
    def kind(name):
        m = re.search(r"'%s': (\d+)" % name, kinds)
        need(m, f"{GATES_RECORD} census line has no {name} kind")
        return int(m.group(1))
    mfl = re.search(r"fix-log rows (\d+) blind (\d+)", head)
    need(mfl, f"{GATES_RECORD} has no fix-log row count")
    ok_legs = len([l for l in head.splitlines() if " OK" in l])
    need("VERDICT: SC33 STATIC GATES PASS" in head, f"{GATES_RECORD} does not end in the passing verdict")
    need(ok_legs == 39, f"{GATES_RECORD} yields {ok_legs} OK legs, not the 39 the draft quotes")
    mc = re.search(r"cites this unit added: (\d+) of \d+ rows in the tree", added)
    need(mc, f"{ADDED_RECORD} states no added-cite count")
    kinds_added = {k: int(v) for k, v in re.findall(r"'([A-Z-]+)': (\d+)", added.split("kinds:")[1])}
    body = re.search(r"evaluate bodies (\d+), waitFor expressions (\d+)\s*\nclean=(\d+)", read(root, CITATION_RECORD))
    need(body, f"{CITATION_RECORD} states no clean total")
    control = re.search(r"control output:.*\nclean=(\d+)", read(root, CITATION_RECORD))
    need(control, f"{CITATION_RECORD} has no convicted control reading")
    return {
        "base_rows": base_rows, "base_blind": base_blind, "base_anchor": base_anchor,
        "head_rows": head_rows, "head_blind": head_blind, "head_anchor": kind("ANCHOR-AGREE"),
        "agree": kind("AGREE"), "group": kind("GROUP"), "no_quote": kind("NO-QUOTE"),
        "fixlog_rows": int(mfl.group(1)), "fixlog_blind": int(mfl.group(2)),
        "rows_delta": head_rows - base_rows, "blind_delta": head_blind - base_blind,
        "anchor_delta": kind("ANCHOR-AGREE") - base_anchor,
        "cite_added": int(mc.group(1)), "cite_anchor": kinds_added.get("ANCHOR-AGREE"),
        "cite_blind": kinds_added.get("NOT-IN-CORPUS"),
        "static_legs": ok_legs, "bodies_clean": int(body.group(3)), "bodies_control": int(control.group(1)),
    }


def read_witness(root, zip_path):
    zp = pathlib.Path(zip_path)
    need(zp.exists(), f"witness bundle not present: {zp}")
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        need(EVIDENCE_JSON in names, f"{zp.name} carries no {EVIDENCE_JSON}")
        data = json.loads(z.read(EVIDENCE_JSON).decode("utf-8"))
        pngs = [n for n in names if n.lower().endswith(".png")]
    need(data.get("gitHead") == data.get("testedCodeSha"), "the bundle's gitHead and testedCodeSha differ")
    sha = data["gitHead"]
    need(re.fullmatch(r"[0-9a-f]{40}", sha or ""), f"bundle gitHead is not a full sha: {sha}")
    for shot in ("s15-warnings-in-english.png", "s15-warnings-in-persian.png"):
        need(any(n.endswith(shot) for n in pngs), f"witness bundle has no {shot}")
    need([data.get("exceptions"), data.get("consoleErrors"), data.get("apiFailures")] == [[], [], []],
         "the witness bundle reports exceptions, console errors or api failures")
    scen = data.get("scenarios") or []
    need(len(scen) == data.get("passed"), f"scenarios {len(scen)} != passed {data.get('passed')}")
    need(data.get("failed") == 0 and data.get("skipped") == 0, "the witness bundle did not end with zero failures and skips")
    need(data.get("status") == "passed", f"bundle status is {data.get('status')}")
    s15 = [s for s in scen if s.get("id") == "S15"]
    need(len(s15) == 1, f"S15 appears {len(s15)} times in the bundle")
    rec = s15[0]
    need(rec.get("status") == "pass", "S15 is not a pass")
    need(rec.get("englishIds") == rec.get("persianIds"), "the served ids and the rendered Persian ids drift apart")
    need(bool(rec.get("persianLines")) and bool(rec.get("persianLabel")), "S15 rendered no Persian warning line")
    # The shipped Persian string legitimately keeps one loanword (`baseline`), so the test is which script the
    # line is written in, not whether any Latin appears: an English sentence under a Persian label has more
    # Latin letters than Persian ones, and a line with no real Persian text is not a localised warning at all.
    joined = "".join(rec["persianLines"])
    persian_letters = len(re.findall(r"[؀-ۿ]", joined))
    latin_letters = len(re.findall(r"[A-Za-z]", joined))
    need(persian_letters >= 20, f"S15's warning line carries {persian_letters} Persian letters, not a Persian sentence")
    need(latin_letters < persian_letters,
         f"the Persian line is English prose wearing a Persian label ({latin_letters} Latin vs {persian_letters} Persian letters)")
    anc = run("git", "merge-base", "--is-ancestor", LANDING_MERGE, sha, cwd=str(root))
    need(anc.returncode == 0, f"{LANDING_MERGE} is not an ancestor of the witnessed {sha[:9]} — the witness did not test this unit")
    return {
        "witness_run": WITNESS_RUN, "witness_sha": sha, "landing": LANDING_MERGE,
        "scen": len(scen), "passed": data["passed"], "failed": data["failed"], "skipped": data["skipped"],
        "shots": len(pngs), "served": json.dumps(rec["englishIds"]), "rendered": json.dumps(rec["persianIds"]),
        "english_lines": rec.get("englishLines"), "label": rec["persianLabel"],
    }


def read_landed(root):
    res = run("git", "diff", "--numstat", f"{LANDING_MERGE}^1", LANDING_MERGE, cwd=str(root))
    need(res.returncode == 0, f"git numstat over {LANDING_MERGE} failed: {res.stderr.strip()[:120]}")
    files = []
    for line in res.stdout.splitlines():
        m = re.match(r"(\d+)\t(\d+)\t(.+)$", line)
        if m:
            files.append((int(m.group(1)), int(m.group(2)), m.group(3)))
    prod = [f for f in files if not f[2].startswith(BUNDLE)]
    need(len(prod) == 9, f"{LANDING_MERGE} touched {len(prod)} non-evidence files, not the 9 the row lists")
    ins = sum(f[0] for f in prod)
    dele = sum(f[1] for f in prod)
    py_del = sum(f[1] for f in prod if f[2] == "src/construction_pm/scenario_merge.py")
    pair = [f for f in prod if f[2] == "tests/test_help_quote_pairing.py"]
    need(py_del == 17, f"scenario_merge.py lost {py_del} lines, not the 17 the sentence attributes to it")
    need(len(pair) == 1 and pair[0][0] == 17 and pair[0][1] == 2, "the pairing table's amendment is not 17 added / 2 removed")
    return {"ins": ins, "dele": dele, "merge": LANDING_MERGE, "prod_files": len(prod)}


def rewrite_paths(text, root):
    out = text
    for name in re.findall(r"`scripts/([A-Za-z0-9_.-]+)`", text):
        rel = f"{SCRIPTS}/{name}"
        need((pathlib.Path(root) / rel).exists(), f"the draft names scripts/{name}, which is not at {rel} on this tree")
        out = out.replace(f"`scripts/{name}`", f"`{rel}`")
    return out


WIDTH = 123


def tokenize(block):
    """Words, except that an inline code span, with the punctuation welded to it, counts as one word.

    Splitting a finished line on spaces would break `` `test (3.11)` `` into three atoms and let the packer put a
    backtick at the end of one line and the rest on the next, which the ledger renders as literal backticks. The
    trailing class exists for the same reason on a smaller scale: splitting `` `x`, `` into an atom and a comma
    makes the packer rejoin them with a space, and the entry comes out reading "`_warning_pairs` , with".
    """
    toks = []
    for piece in re.split(r"(`[^`\n]*`[.,;:!?)\]]*)", block):
        if not piece:
            continue
        toks.extend([piece] if piece.startswith("`") else piece.split())
    return toks


def wrap_tokens(toks, width=WIDTH):
    lines, cur = [], []
    for tok in toks:
        if cur and len(" ".join(cur + [tok])) > width:
            lines.append(" ".join(cur))
            cur = [tok]
        else:
            cur.append(tok)
    if cur:
        lines.append(" ".join(cur))
    return lines


REFLOW_MARKERS = (
    "runs heavy legs now",
    "It was taken, on a runner",
    "recounted from the landed merge",
    "row for row — and the row",
    "amended to green counts only",
    "census table.",
)


def marker_atoms(toks, markers):
    """Glue every token a marker touches into one atom, so the packer cannot break a guarded phrase.

    The fill sentences are what the next lane's patch scripts anchor on (`patch-pr-body-*.py`, the fix-log
    splice's self-checks), and those tools search one contiguous string. A line break in the middle of
    "amended to green counts only" keeps every word and changes only whitespace, so the token guard cannot see
    the damage; this does, by refusing to put the break there in the first place. Matching is by character
    offset rather than by whole words because the last token of a phrase usually carries the sentence's
    punctuation (`legs now:`), and a phrase that straddles an inline code span is a refusal, not a silent miss.
    """
    for m in markers:
        line = " ".join(toks)
        hit = line.find(m)
        if hit < 0:
            continue  # not this paragraph; reflow's closing loop still requires the phrase in the finished entry
        spans, pos = [], 0
        for t in toks:
            spans.append((pos, pos + len(t)))
            pos += len(t) + 1
        end = hit + len(m)
        touch = [i for i, (a, b) in enumerate(spans) if a < end and b > hit]
        if len(touch) == 1 and spans[touch[0]][0] <= hit and spans[touch[0]][1] >= end:
            return marker_atoms(toks, [x for x in markers if x is not m])
        atom = " ".join(toks[i] for i in touch)
        need("`" not in atom, f"reflow marker straddles an inline code span: {m}")
        return marker_atoms(toks[:touch[0]] + [atom] + toks[touch[-1] + 1:], markers)
    return toks


def reflow(text, markers=REFLOW_MARKERS, width=WIDTH):
    """Rewrap only the paragraphs a fill touched; whitespace is the only thing that may move."""
    blocks = re.split(r"(\n\n)", text)
    touched = 0
    for i, block in enumerate(blocks):
        if not block or block == "\n\n" or not any(m in block for m in markers):
            continue
        need(not block.lstrip().startswith("#"), f"a heading paragraph was marked for reflow: {block[:40]}")
        # lstrip would defeat this test: an indented block is indented, and rewrapping it turns prose into code.
        need(not block.startswith(("```", " ", "\t")), f"a preformatted block was marked for reflow: {block[:40]!r}")
        before = tokenize(block)
        present = [m for m in markers if m in " ".join(before)]
        atoms = marker_atoms(before, present)
        wrapped = "\n".join(wrap_tokens(atoms, width))
        need(tokenize(wrapped) == before, "reflow changed the token stream, not just the whitespace")
        longest = max(len(line) for line in wrapped.split("\n"))
        widest = max(len(tok) for tok in atoms)
        need(longest <= max(width, widest),
             f"reflow left a {longest}-character line while no atom is longer than {widest}")
        for m in present:
            need(any(m in line for line in wrapped.split("\n")),
                 f"reflow split a guarded phrase across a line break: {m}")

        blocks[i] = wrapped
        touched += 1
    out = "".join(blocks)
    need(touched >= 1, "reflow found none of its markers in the entry")
    for m in markers:
        need(m in out, f"a fill marker vanished during reflow: {m}")
    need(tokenize(out) == tokenize(text), "reflow changed prose outside the marked paragraphs")
    return out


def build(root, zip_path):
    draft = read(root, DRAFT)
    # The draft opens with an instruction comment that explains how to fill it. That comment is scaffolding: it
    # says the word TODO, and the shipped ledger must not. Strip it here rather than in main(), so every guard
    # below -- and the splice that consumes this output -- measures the text that will actually be committed.
    need(draft.count("<!--") == 1 and draft.count("-->") == 1,
         "the draft's instruction header is not exactly one HTML comment")
    head, _, draft = draft.partition("-->")
    need("TODO" in head, "the stripped header carries no TODO instruction, so it may not be scaffolding")
    draft = draft.lstrip()
    need(TODO_GATE in draft, "the draft lost its gate placeholder; it has already been filled")
    need(draft.count(TODO_WITNESS) == 1, "the draft lost its witness placeholder")
    for anchor in (MOVED_OLD, LIST_OLD, DEL_OLD, CENSUS_OLD):
        need(draft.count(anchor) == 1, f"anchor not found exactly once: {anchor[:48]}...")
    ci = read_ci(root)
    census = read_census(root)
    witness = read_witness(root, zip_path)
    landed = read_landed(root)
    out = draft
    out = out.replace(TODO_GATE, GATE_FILL.format(**ci))
    out = out.replace(TODO_WITNESS, WITNESS_FILL.format(**witness))
    out = out.replace(MOVED_OLD, MOVED_NEW.format(**landed))
    out = out.replace(LIST_OLD, LIST_NEW)
    out = out.replace(DEL_OLD, DEL_NEW)
    out = out.replace(CENSUS_OLD, CENSUS_NEW.format(**census))
    out = rewrite_paths(out, root)
    out = reflow(out)
    need("TODO" not in out, "the finished entry still holds a TODO token")
    need("`scripts/" not in out, "a bare scripts/ reference survived the rewrite")
    for value in [ci["py_passed"], census["head_rows"], witness["scen"], landed["ins"]]:
        need(str(value) in out, f"the entry does not quote {value}")
    facts = {"ci": ci, "census": census, "witness": witness, "landed": landed}
    return out, facts


def selftest(root, zip_path):
    """Drive each reader over planted artifacts. Every planted state must be refused, and the clean one released."""
    root = pathlib.Path(root)
    results = []

    def expect(label, fn, want_refusal):
        try:
            fn()
        except SystemExit as e:
            results.append((label, "refused" if want_refusal else "RELEASED WRONGLY", str(e)[:70]))
            return
        results.append((label, "passed" if not want_refusal else "MISSED", ""))

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sc33-fill-selftest-"))
    fake = tmp / "wt"
    (fake / BUNDLE).mkdir(parents=True)
    real_ci = (root / CI_RECORD).read_text(encoding="utf-8")

    def ci_variant(mutate):
        text = mutate(real_ci)

        def go():
            (fake / CI_RECORD).write_text(text, encoding="utf-8")
            read_ci(fake)
        return go

    expect("ci: clean record", ci_variant(lambda t: t), False)
    expect("ci: 9 of 10 tally", ci_variant(lambda t: t.replace("pass=10 | total 10", "pass=9 | total 10")), True)
    expect("ci: verdict deleted", ci_variant(lambda t: t.replace("VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD", "VERDICT: something else")), True)
    expect("ci: head not re-read", ci_variant(lambda t: t.replace(f"headSha {CI_HEAD}", "headSha deadbeef1")), True)
    expect("ci: one job disagrees", ci_variant(lambda t: t.replace("9885 passed, 25 skipped", "9884 passed, 25 skipped", 1)), True)
    expect("ci: a matrix line dropped", ci_variant(lambda t: re.sub(r"\n\s+test \(3\.12\)[^\n]*", "", t)), True)
    expect("ci: matrix line says failures", ci_variant(lambda t: t.replace("| success | steps 10/10 success", "| success | steps 9/10 success", 1)), True)
    expect("ci: summary counts a failure", ci_variant(lambda t: t.replace("failed 0", "failed 2", 1)), True)
    expect("ci: summary contradicts its own count", ci_variant(lambda t: t.replace("passed 9885 failed 0", "passed 9884 failed 0", 1)), True)
    expect("ci: summary column deleted", ci_variant(
        lambda t: re.sub(r"(\n  test \(3\.11\)[^\n]*?) \| passed [^\n]*", r"\1", t, count=1)), True)

    good = json.loads(zipfile.ZipFile(zip_path).read(EVIDENCE_JSON).decode("utf-8"))

    def witness_variant(mutate, shots=("s15-warnings-in-english.png", "s15-warnings-in-persian.png")):
        payload = json.loads(json.dumps(good))
        mutate(payload)
        zp = tmp / "bundle.zip"
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr(EVIDENCE_JSON, json.dumps(payload))
            for s in shots:
                z.writestr(f"apps/web/e2e/artifacts/projects-scenario-e2e/{s}", b"\x89PNG\r\n\x1a\n")
        return lambda: read_witness(root, zp)

    real_shots = [n.rsplit("/", 1)[-1] for n in zipfile.ZipFile(zip_path).namelist() if n.endswith(".png")]
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()

    def witness_real():
        return read_witness(root, zip_path)

    expect("witness: the real bundle", witness_real, False)
    expect("witness: heads disagree", witness_variant(lambda d: d.update(testedCodeSha="0" * 40)), True)
    expect("witness: a scenario failed", witness_variant(lambda d: (d.update(failed=1, passed=18), d["scenarios"].pop())), True)
    expect("witness: console error present", witness_variant(lambda d: d.update(consoleErrors=[{"text": "boom"}])), True)
    expect("witness: S15 ids drift", witness_variant(
        lambda d: next(s for s in d["scenarios"] if s["id"] == "S15").update(persianIds=["other_id"])), True)
    expect("witness: Persian line is English", witness_variant(
        lambda d: next(s for s in d["scenarios"] if s["id"] == "S15").update(persianLines=["The baseline was not marked."])), True)
    expect("witness: Persian label over an English sentence", witness_variant(
        lambda d: next(s for s in d["scenarios"] if s["id"] == "S15").update(
            persianLines=["هشدار: هیچ baseline پیش از ادغام علامت نخورده است، so this merge has no rollback "
                          "target in the source project and the destination copy stays exactly as it was "
                          "written (G57535-02 p.22)."])), True)
    expect("witness: shipped loanword line still passes", witness_variant(
        lambda d: next(s for s in d["scenarios"] if s["id"] == "S15").update(
            persianLines=["هیچ baselineِ پیش از ادغام علامت نخورده است، پس این ادغام نسخهٔ بازگشتی‌ای در "
                          "پروژهٔ مبدأ نخواهد داشت (G57535-02 ص ۲۲)."])), False)
    expect("witness: no Persian screenshot", lambda: read_witness(
        root, _zip_without(tmp, good, real_shots, "s15-warnings-in-persian.png")), True)
    expect("witness: an ancestor that predates the landing", witness_variant(
        lambda d: d.update(gitHead=_before_landing(root), testedCodeSha=_before_landing(root))), True)

    def bad_scripts():
        text = read(root, DRAFT) + "\nsee `scripts/definitely-not-a-real-tool.py` for the leg\n"
        rewrite_paths(text, root)
    expect("paths: a scripts/ reference with no landed file", bad_scripts, True)

    def good_scripts():
        rewrite_paths("run `scripts/sc33-final-gates.py` once", root)
    expect("paths: a landed scripts/ reference", good_scripts, False)

    expect("landed: a merge that is not SC-33's", lambda: _landed_as(root, "HEAD"), True)

    wide = ("**The gate.** " + "word " * 60 + "`a-spaced code span`\n\n") + "**Next.** short.\n"
    once = reflow(wide, markers=["word word word"])
    expect("reflow: wraps an over-wide paragraph", lambda: need(
        max(len(l) for l in once.split("\n")) <= WIDTH + 1 and tokenize(once) == tokenize(wide), "reflow failed"), False)
    expect("reflow: idempotent on a second pass", lambda: need(
        reflow(once, markers=["word word word"]) == once, "reflow moved whitespace twice"), False)
    expect("reflow: refuses a heading block", lambda: reflow(
        "### SC-35 " + "word " * 60 + "\n", markers=["word word word"]), True)
    expect("reflow: refuses a preformatted block", lambda: reflow(
        "    " + "word " * 60 + "\n", markers=["word word word"]), True)
    expect("reflow: refuses a vanished marker", lambda: reflow(
        "**The gate.** short.\n", markers=["never written here"]), True)
    tight = "**The gate.** " + ("alpha " * 9) + "amended to green counts only " + ("beta " * 9) + "\n\n"

    def keeps_phrase():
        glued = reflow(tight, markers=["amended to green counts only"], width=40)
        need(any("amended to green counts only" in l for l in glued.split("\n"))
             and tokenize(glued) == tokenize(tight), f"the phrase was broken anyway: {glued!r}")

    expect("reflow: keeps a guarded phrase whole at a narrow width", keeps_phrase, False)
    expect("tokenize: punctuation stays glued to its code span", lambda: need(
        tokenize("`_warning_pairs`, with `_warnings` now\n") == ["`_warning_pairs`,", "with", "`_warnings`", "now"],
        f"atoms were wrong: {tokenize('`_warning_pairs`, with')}"), False)

    def no_welded_comma():
        packed = reflow("**What moved.** " + ("word " * 20) + "`_warning_pairs`, with `_warnings` reduced.\n\n",
                        markers=["word word word"])
        need("` ," not in packed and "`\n," not in packed,
             f"reflow separated a span from its punctuation: {packed!r}")

    expect("reflow: never separates a code span from its punctuation", no_welded_comma, False)

    def old_tokenizer_breaks_it():
        clause = "**What moved.** " + ("word " * 20) + "`_warning_pairs`, with `_warnings` reduced.\n\n"
        old = []
        for piece in re.split(r"(`[^`]*`)", clause):
            if not piece:
                continue
            old.extend([piece] if piece.startswith("`") else piece.split())
        need("` ," in "\n".join(wrap_tokens(old, WIDTH)),
             "the control cannot reproduce the defect, so the new split class proves nothing")

    expect("control: the old span split does weld a space before the comma", old_tokenizer_breaks_it, False)
    expect("reflow control: bare wrapping does break the phrase", lambda: need(
        all("amended to green counts only" not in l
            for l in "\n".join(wrap_tokens(tokenize(tight), 40)).split("\n")),
        "the gluing is vacuous: plain packing already kept the phrase whole"), False)

    entry, facts = build(root, zip_path)
    expect("entry: no TODO left", lambda: need("TODO" not in entry, "TODO survived"), False)
    expect("entry: every figure traceable", lambda: need(
        all(str(v) in entry for v in [facts["ci"]["py_passed"], facts["census"]["head_rows"], facts["witness"]["scen"], facts["landed"]["ins"]]),
        "a read figure vanished from the entry"), False)
    expect("entry: a planted figure that no record carries", lambda: need(
        "9885 passed" in entry and "9886 passed" not in entry, "the entry invented a pytest total"), False)

    ok = 0
    print("SC-33 row filler — selftest over planted artifact states")
    for label, verdict, detail in results:
        wanted = "MISSED" not in verdict and "WRONGLY" not in verdict
        ok += 1 if wanted else 0
        print(f"  {label:44s} {verdict:16s} {detail}")
    print(f"judged {len(results)} states, {ok} correct")
    print("VERDICT: SELFTEST PASS" if ok == len(results) else "VERDICT: SELFTEST FAIL")
    return 0 if ok == len(results) else 1


def _zip_without(tmp, payload, shots, drop):
    zp = tmp / ("without-" + drop + ".zip")
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr(EVIDENCE_JSON, json.dumps(payload))
        for s in shots:
            if s != drop:
                z.writestr(f"apps/web/e2e/artifacts/projects-scenario-e2e/{s}", b"\x89PNG\r\n\x1a\n")
    return zp


def _before_landing(root):
    res = run("git", "rev-parse", f"{LANDING_MERGE}^1", cwd=str(root))
    need(res.returncode == 0, "cannot resolve a commit that predates the landing merge")
    return res.stdout.strip()


def _landed_as(root, ref):
    global LANDING_MERGE
    keep = LANDING_MERGE
    LANDING_MERGE = ref
    try:
        return read_landed(root)
    finally:
        LANDING_MERGE = keep



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--witness-zip", default=str(
        pathlib.Path.home() / "AppData/Local/cubi-gates/sc34-build/artifact-50257842780/"
        "projects-scenario-e2e.mjs-witness-ci-50257842780.zip"))
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    root = pathlib.Path(a.root).resolve()
    if a.selftest:
        return selftest(root, a.witness_zip)
    out, facts = build(root, a.witness_zip)
    body = out.split("-->", 1)
    body = body[1].lstrip() if len(body) == 2 else out
    crlf = re.sub(r"\r?\n", "\r\n", body)
    target = root / DRAFT
    print("facts read:")
    for group in ("ci", "census", "witness", "landed"):
        print(f"  {group:8s}", json.dumps(facts[group], ensure_ascii=False)[:300])
    print("entry bytes", len(crlf.encode("utf-8")), "CRLF", crlf.count("\r\n"), "bare LF",
          len(re.findall(r"(?<!\r)\n", crlf)))
    print("TODO left:", crlf.count("TODO"), " scripts/ refs:", crlf.count("`scripts/"))
    if a.dry:
        print("VERDICT: DRY RUN, nothing written")
        return 0
    target.write_bytes(crlf.encode("utf-8"))
    print("wrote", target.relative_to(root))
    print("VERDICT: FILLED FROM RECORDS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
