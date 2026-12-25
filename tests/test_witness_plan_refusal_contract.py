"""WB-03: a witness dispatch that queues nothing has to fail, and this test runs the workflow to prove it.

`.github/workflows/line5-browser-witness.yml` decides what to witness in a shell step: it resolves the commit the
browser will run on, diffs it against a base to find the changed `apps/web/e2e/*-v26.mjs` harnesses, filters that
list by what exists in the target's tree, and hands the result to a witness job gated on `count != '0'`. Note 2b of
that file made a *requested* harness missing from the target a refusal, but the road that ends with an empty list
stayed open, and it is the one that actually burned this line:

* run 51184240741 dispatched a `sha` that a force-push had orphaned. The `--depth=1` fetch resolved it to a
  parentless graft, so neither `merge-base` nor `TARGET^` produced a base, `BASE_SHA == HEAD_SHA`, the diff named
  nothing, `detected=[]`, the witness job skipped, and the run finished SUCCESS with no artifact to score.
* The same shape arrives without any force-push: dispatching a pin that already equals the tip its base was measured
  against (a merged head, or main itself) is an empty diff by construction.

Both printed `NO_HARNESS_REQUESTED` in a step that returned 0 — an honest log line and a dishonest verdict. These
tests execute the plan step itself, in a throwaway repository, so the refusal is measured rather than asserted from
the YAML text: three empty-plan dispatches exit 1 and name their cause, two plans that do have work still exit 0,
and the guard's own `exit 1` is shown to be load-bearing by a mutation that removes it.

WB-03b added the other half. Run 51207289860, the first dispatch WB-03 refused, went RED for the right reason and
labelled itself for the wrong one, because the detect step writes `count` before it exits 1 — so the closing step
saw a zero count and said "no harness was requested" about a plan it had just refused. The verdict step is therefore
read from its own outcome, and these tests execute that step with the environment pairs the runner passes.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "line5-browser-witness.yml"

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("git") is None,
    reason="this test executes the workflow's bash plan step; neither bash nor git is on PATH",
)

# Enough jq for the plan step (`jq -R .` quotes lines, `jq -sc .` collects them). Written in bash rather than
# python so the shim needs no interpreter that this host happens to name differently.
JQ_SHIM = """#!/usr/bin/env bash
args="$*"
case "$args" in
  *-R*) sed -e 's/\\\\/\\\\\\\\/g' -e 's/"/\\\\"/g' -e 's/^/"/' -e 's/$/"/' | grep -v '^""$' ;;
  *-sc*) printf '['; sep=""; while IFS= read -r l; do printf '%s%s' "$sep" "$l"; sep=","; done; printf ']' ;;
  *) cat ;;
esac
"""


def git(cwd: Path, *args: str) -> str:
    p = subprocess.run(
        ("git", "-c", "user.email=probe@example.invalid", "-c", "user.name=probe") + args,
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if p.returncode != 0:
        raise AssertionError("git %s failed: %s" % (" ".join(args), p.stderr.strip()[:300]))
    return p.stdout.strip()


def plan_step_script() -> str:
    """The `run:` body of the detect step, dedented, exactly as the runner receives it."""
    return step_run_body("        id: detect\n")


def verdict_step_script() -> str:
    """The `run:` body of the WB-03b verdict step, dedented, exactly as the runner receives it.

    That step is the run's last words about what it measured, so it is part of the same contract: a refusal and a
    legitimate skip may not leave the log wearing the same sentence.
    """
    return step_run_body("      - name: Say out loud when a plan witnesses nothing\n", stop="\n  witness:")


def step_run_body(anchor: str, stop: str = "\n      - name: ") -> str:
    src = WORKFLOW.read_bytes().decode("utf-8").replace("\r\n", "\n")
    start = src.index(anchor)
    end = src.index(stop, start + len(anchor))
    body = src[start:end]
    m = re.search(r"\n(\s*)run: \|\n", body)
    assert m, "the step at %r no longer has a literal block scalar; this test's anchor must follow the workflow" % anchor
    lines = body[m.end():].split("\n")
    indent = len(re.match(r"[ \t]*", lines[0]).group(0))
    return "\n".join(l[indent:] if len(l) >= indent else l for l in lines)


def run_plain(tmp_path: Path, script: str, **env_over: str) -> tuple[int, str]:
    """Execute a workflow step body with only the environment the runner would give it."""
    plan = tmp_path / "verdict.sh"
    plan.write_text(script, encoding="utf-8", newline="\n")
    env = dict(os.environ)
    for k in ("COUNT", "DETECT_OUTCOME"):
        env.setdefault(k, "")
    env.update(env_over)
    p = subprocess.run(("bash", str(plan)), cwd=str(tmp_path), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    return p.returncode, p.stdout


class Sandbox:
    """A bare origin with two commits, cloned completely and shallowly, plus a PATH that supplies jq."""

    def __init__(self, tmp_path: Path) -> None:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        jq = bin_dir / "jq"
        jq.write_text(JQ_SHIM, encoding="utf-8", newline="\n")
        os.chmod(str(jq), 0o755)
        self.bin = bin_dir

        origin = tmp_path / "origin.git"
        origin.mkdir()
        git(origin, "init", "-q", "--bare", "-b", "main")
        seed = tmp_path / "seed"
        (seed / "apps" / "web" / "e2e").mkdir(parents=True)
        git(seed, "init", "-q", "-b", "main")
        self.harness(seed, "alpha-v26.mjs")
        self.harness(seed, "beta-v26.mjs")
        git(seed, "add", "-A")
        git(seed, "commit", "-q", "-m", "base")
        self.base = git(seed, "rev-parse", "HEAD")
        self.harness(seed, "gamma-v26.mjs")
        git(seed, "add", "-A")
        git(seed, "commit", "-q", "-m", "adds gamma")
        self.head = git(seed, "rev-parse", "HEAD")
        git(seed, "push", "-q", origin, "main")

        # `--no-local` keeps the clones real clones: the shallow case has to be shallow for a reason.
        self.full = tmp_path / "full"
        git(tmp_path, "clone", "-q", "--no-local", str(origin), str(self.full))
        self.shallow = tmp_path / "shallow"
        git(tmp_path, "clone", "-q", "--depth=1", "--no-local", str(origin), str(self.shallow))
        self.tmp = tmp_path

    @staticmethod
    def harness(root: Path, name: str) -> None:
        (root / "apps" / "web" / "e2e" / name).write_text("export const x = 1;\n", encoding="utf-8", newline="\n")

    def run(self, cwd: Path, script: str, **env_over: str) -> tuple[int, str, dict[str, str]]:
        plan = self.tmp / "plan.sh"
        plan.write_text(script, encoding="utf-8", newline="\n")
        out_file = self.tmp / "github-output"
        out_file.write_text("", encoding="utf-8")
        env = dict(os.environ)
        env["PATH"] = str(self.bin) + os.pathsep + env["PATH"]
        env["GITHUB_OUTPUT"] = str(out_file)
        for k in ("BASE_SHA", "HEAD_SHA", "DISPATCH_HARNESS", "PIN_SHA", "REF_HINT"):
            env.setdefault(k, "")
        env.update({k: v for k, v in env_over.items()})
        p = subprocess.run(("bash", str(plan)), cwd=str(cwd), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env)
        kv = dict(l.split("=", 1) for l in out_file.read_text(encoding="utf-8").split("\n") if "=" in l)
        return p.returncode, p.stdout, kv


@pytest.fixture(scope="module")
def script() -> str:
    return plan_step_script()


@pytest.fixture(scope="module")
def verdict() -> str:
    return verdict_step_script()


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory) -> Sandbox:
    # One repository set per module: the plan step only reads these clones, and rebuilding six of them per test
    # cost more than the legs it checks.
    return Sandbox(tmp_path_factory.mktemp("witness-plan"))


def test_the_plan_step_is_still_the_one_this_test_reads(sandbox: Sandbox, script: str) -> None:
    """A test that silently runs a stale copy of the snippet certifies nothing."""
    assert "WITNESS_PLAN_EMPTY" in script, "the extract no longer contains the guard WB-03 added"
    assert "EMPTY_HARNESS_ENTRY" in script and "DUPLICATE_HARNESS" in script, (
        "the extract no longer contains the WB-04 batch guards these legs refuse with"
    )
    assert "set -uo pipefail" in script
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.head, DISPATCH_HARNESS="alpha-v26.mjs")
    assert rc == 0, out
    assert kv.get("count") == "1" and "alpha-v26.mjs" in kv.get("harnesses", "")


def test_changed_harness_on_a_pull_request_is_queued(sandbox: Sandbox, script: str) -> None:
    rc, out, kv = sandbox.run(sandbox.full, script, BASE_SHA=sandbox.base, HEAD_SHA=sandbox.head)
    assert rc == 0, out
    assert kv.get("count") == "1" and "gamma-v26.mjs" in kv.get("harnesses", "")


def test_dispatch_with_a_harness_input_is_queued(sandbox: Sandbox, script: str) -> None:
    """The refusal must not eat the case the operator got right."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base, DISPATCH_HARNESS="beta-v26.mjs")
    assert rc == 0, out
    assert kv.get("count") == "1" and "beta-v26.mjs" in kv.get("harnesses", "")


# WB-04 (HS-026, row 101a): the `harness` input is a list. The register still carries 17 rows whose scenario
# triple disagrees with their own counters, and they sit on 17 harnesses; because this workflow is dispatch-only on
# main and `concurrency.group` keys on the ref, 17 separate dispatches would serialise into hours. These legs execute
# the same plan step against a sandbox whose target tree holds two harnesses, so a batch is measured rather than
# quoted: two names plan two matrix legs, a blank entry and a repeat refuse, a missing member still refuses, and a
# single name behaves exactly as it did before the split.

def test_a_comma_batch_is_queued_as_one_matrix(sandbox: Sandbox, script: str) -> None:
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base,
                              DISPATCH_HARNESS="alpha-v26.mjs, beta-v26.mjs")
    assert rc == 0, out
    assert kv.get("count") == "2", "a batch planned %s legs: %s" % (kv.get("count"), out)
    assert kv.get("harnesses") == '["alpha-v26.mjs","beta-v26.mjs"]', (
        "the plan did not hand the matrix two separate entries: %r" % kv.get("harnesses")
    )


def test_a_space_separated_batch_is_queued_too(sandbox: Sandbox, script: str) -> None:
    """Operators paste names either way; the split must not depend on which one they used."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base,
                              DISPATCH_HARNESS="alpha-v26.mjs  beta-v26.mjs")
    assert rc == 0, out
    assert kv.get("count") == "2", out


def test_a_single_name_still_plans_one_leg(sandbox: Sandbox, script: str) -> None:
    """Negative control for the split: the pre-WB-04 shape has to survive it byte for byte."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base, DISPATCH_HARNESS="beta-v26.mjs")
    assert rc == 0, out
    assert kv.get("count") == "1", out
    assert kv.get("harnesses", "").strip() == '["beta-v26.mjs"]', kv.get("harnesses")


def test_a_blank_entry_in_a_batch_refuses(sandbox: Sandbox, script: str) -> None:
    """`a.mjs,,b.mjs` is an operator typo; planning it anyway would book a row nothing witnessed."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base,
                              DISPATCH_HARNESS="alpha-v26.mjs,,beta-v26.mjs")
    assert rc == 1, "a batch with a blank entry planned anyway: " + out
    assert "EMPTY_HARNESS_ENTRY" in out, out


def test_a_repeated_harness_in_a_batch_refuses(sandbox: Sandbox, script: str) -> None:
    """Two legs on one harness upload the same artifact name (`<harness>-witness-ci-<run id>`)."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base,
                              DISPATCH_HARNESS="alpha-v26.mjs,alpha-v26.mjs")
    assert rc == 1, "a repeated harness was queued to collide with itself: " + out
    assert "DUPLICATE_HARNESS" in out, out


def test_a_missing_member_of_a_batch_still_refuses(sandbox: Sandbox, script: str) -> None:
    """The per-name existence filter has to keep refusing when the name arrives inside a list."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base,
                              DISPATCH_HARNESS="alpha-v26.mjs,omega-v26.mjs")
    assert rc == 1, out
    assert "HARNESS_NOT_ON_TARGET" in out and "omega-v26.mjs" in out, out


def test_the_batch_split_is_load_bearing(sandbox: Sandbox, script: str) -> None:
    """Undo the split and the batch leg above has to go red on the very same input."""
    mutant = script.replace(
        'IFS=\', \' read -r -a requested <<< "$DISPATCH_HARNESS"',
        'requested=("$DISPATCH_HARNESS")',
    )
    assert mutant != script, "the split line moved; this control no longer tests anything"
    rc, out, kv = sandbox.run(sandbox.full, mutant, PIN_SHA=sandbox.base,
                              DISPATCH_HARNESS="alpha-v26.mjs, beta-v26.mjs")
    assert rc == 1 and "REFUSE" in out, (
        "without the split the whole string is one harness name, so the run must refuse it: rc=%s %s" % (rc, out)
    )


def test_the_batch_refusals_are_load_bearing(sandbox: Sandbox, script: str) -> None:
    """Each new refusal marker has to be the thing that stops the run, not a sentence in a green log.

    Measured here: with the blank guard removed the empty name survives `git cat-file -e "<target>:apps/web/e2e/"`
    (a tree path), so `real` holds three entries and the run exits 0; with the duplicate guard removed the plan
    hands the matrix the same name twice, which is the artifact collision note 2e of the workflow describes.
    """
    blank = script.replace('if [ -z "$q" ]; then', 'if [ -z "$q" ] && false; then')
    assert blank != script, "the blank-entry guard moved"
    rc, out, kv = sandbox.run(sandbox.full, blank, PIN_SHA=sandbox.base,
                              DISPATCH_HARNESS="alpha-v26.mjs,,beta-v26.mjs")
    assert "EMPTY_HARNESS_ENTRY" not in out, "the mutant still prints the marker it was told to skip"
    assert rc == 0 and kv.get("count") == "3", (
        "measured on this checkout the blank name passes both later filters, so without the guard the plan books "
        "three legs and silently under-witnesses the batch: rc=%s count=%s %s" % (rc, kv.get("count"), out)
    )
    dup = script.replace('if [ -n "$dup" ]; then', 'if [ -n "$dup" ] && false; then')
    assert dup != script, "the duplicate guard moved"
    rc2, out2, kv2 = sandbox.run(sandbox.full, dup, PIN_SHA=sandbox.base,
                                 DISPATCH_HARNESS="alpha-v26.mjs,alpha-v26.mjs")
    assert rc2 == 0 and kv2.get("count") == "2", (
        "the duplicate refusal is not what stops that dispatch: rc=%s %s" % (rc2, out2)
    )


def test_dispatch_on_an_empty_diff_refuses(sandbox: Sandbox, script: str) -> None:
    """A pin equal to the tip its base was measured against: no diff, so nothing to witness."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.head)
    assert rc == 1, "an empty dispatch plan finished green: " + out
    assert "WITNESS_PLAN_EMPTY" in out
    assert "BASE_SHA equals HEAD_SHA" in out
    assert kv.get("count") == "0", "the plan still reports its count so the log keeps its shape"


def test_shallow_pin_refuses_and_names_the_force_push(sandbox: Sandbox, script: str) -> None:
    """Run 51184240741's exact shape: the fetched pin has no parents, so no base can be computed."""
    rc, out, kv = sandbox.run(sandbox.shallow, script, PIN_SHA=sandbox.head)
    assert rc == 1, "a parentless shallow pin still finished green: " + out
    assert "WITNESS_PLAN_EMPTY" in out
    assert "clone is shallow" in out, out
    assert "ref_hint" in out, "the refusal has to tell the operator what to pass"


def test_parentless_pin_in_a_complete_clone_names_the_root_commit(sandbox: Sandbox, script: str) -> None:
    """The same empty PARENTS field has two causes; the log must not blame a force-push for a root commit."""
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base)
    assert rc == 1, out
    assert "root commit" in out and "shallow" not in out.split("WITNESS_PLAN_EMPTY")[1]


def test_requested_harness_absent_from_target_still_refuses(sandbox: Sandbox, script: str) -> None:
    rc, out, kv = sandbox.run(sandbox.full, script, PIN_SHA=sandbox.base, DISPATCH_HARNESS="delta-v26.mjs")
    assert rc == 1, out
    assert "HARNESS_NOT_ON_TARGET" in out


def test_unresolved_target_refuses(sandbox: Sandbox, script: str) -> None:
    """`git rev-parse HEAD` prints the literal argument and fails on an unborn ref; that is not a witness target."""
    mutant = script.replace('TARGET="$(git rev-parse HEAD)"', 'TARGET="HEAD"')
    assert mutant != script, "the target line moved; this mutation no longer tests anything"
    rc, out, kv = sandbox.run(sandbox.full, mutant)
    assert rc == 1, "a plan that could not resolve its target walked on green: " + out
    assert "TARGET_UNRESOLVED" in out


def test_the_refusal_is_load_bearing(sandbox: Sandbox, script: str) -> None:
    """Negative control: remove the guard's exit and the empty dispatch goes green again.

    Without this leg the test only proves the workflow prints a sentence. With it, the sentence is shown to be the
    thing that stops the run.
    """
    mutant, n = re.subn(r'\n(\s+)exit 1\n(\s*fi\n\s*echo "  pull_request mode)', r"\n\1true\n\2", script, count=1)
    assert n == 1, "the WITNESS_PLAN_EMPTY exit is no longer where this control expects it"
    rc, out, kv = sandbox.run(sandbox.full, mutant, PIN_SHA=sandbox.head)
    assert rc == 0, "the mutant still refuses, so the control is not aimed at the guard"
    assert "WITNESS_PLAN_EMPTY" in out, "the mutant stopped printing the marker; the control found the wrong line"


# WB-03b: the verdict step. The detect step writes its outputs before it refuses, so run 51207289860 arrived with
# count="0" and outcome="failure" and the closing step called a refusal "NO_HARNESS_REQUESTED". These legs execute
# that step with the pairs the runner actually passes, and the last leg shows the outcome branch is load-bearing.

def test_the_verdict_step_is_still_the_one_this_test_reads(tmp_path: Path, verdict: str) -> None:
    assert "DETECT_OUTCOME" in verdict, "the extract no longer contains the WB-03b outcome read"
    assert "PLAN_MISSING_OUTPUT" in verdict


def test_a_refusal_with_a_count_is_not_called_a_skip(tmp_path: Path, verdict: str) -> None:
    rc, out = run_plain(tmp_path, verdict, COUNT="0", DETECT_OUTCOME="failure")
    assert rc == 0, out
    assert "PLAN_REFUSED" in out, out
    assert "NO_HARNESS_REQUESTED" not in out, "a refusal is wearing the skip's sentence again: " + out


def test_a_refusal_before_any_output_keeps_its_own_words(tmp_path: Path, verdict: str) -> None:
    rc, out = run_plain(tmp_path, verdict, COUNT="", DETECT_OUTCOME="failure")
    assert rc == 0, out
    assert "PLAN_REFUSED_BEFORE_COUNT" in out, out


def test_a_legitimate_skip_still_reads_as_a_skip(tmp_path: Path, verdict: str) -> None:
    """The unrefused empty plan is a normal skip; WB-03b must not turn it into a refusal either."""
    rc, out = run_plain(tmp_path, verdict, COUNT="0", DETECT_OUTCOME="success")
    assert rc == 0, out
    assert "NO_HARNESS_REQUESTED" in out and "PLAN_REFUSED" not in out, out


def test_a_queued_plan_reports_its_count(tmp_path: Path, verdict: str) -> None:
    rc, out = run_plain(tmp_path, verdict, COUNT="2", DETECT_OUTCOME="success")
    assert rc == 0, out
    assert out.strip() == "WITNESS_QUEUED count=2", out


def test_a_step_that_never_ran_says_so(tmp_path: Path, verdict: str) -> None:
    rc, out = run_plain(tmp_path, verdict, COUNT="", DETECT_OUTCOME="skipped")
    assert rc == 0, out
    assert "PLAN_MISSING_OUTPUT" in out, out


def test_the_refused_plan_and_its_verdict_agree(sandbox: Sandbox, script: str, verdict: str, tmp_path: Path) -> None:
    """Feed the verdict step the count the refusing plan really emitted, not a hand-written one."""
    rc, out, kv = sandbox.run(sandbox.shallow, script, PIN_SHA=sandbox.head)
    assert rc == 1 and kv.get("count") == "0", out
    rc2, out2 = run_plain(tmp_path, verdict, COUNT=kv.get("count", ""), DETECT_OUTCOME="failure")
    assert rc2 == 0, out2
    assert "PLAN_REFUSED" in out2 and "NO_HARNESS_REQUESTED" not in out2, out2


def test_the_outcome_read_is_load_bearing(tmp_path: Path, verdict: str) -> None:
    """Negative control: drop the two outcome branches and the old mislabel comes back.

    The mutant is WB-03's step, which passed run 51207289860's log. Proving the refusal is labelled correctly
    because of the outcome read, and not because of the count, is what makes this fix rather than cosmetics.
    """
    head, sep, rest = verdict.partition('if [ "${DETECT_OUTCOME')
    assert sep, "the outcome read moved; this control no longer aims at it"
    junk, sep2, tail = rest.partition('elif [ -z "${COUNT:-}" ]; then')
    assert sep2, "the missing-output branch moved; this control no longer rebuilds WB-03's step"
    mutant = head + 'if [ -z "${COUNT:-}" ]; then' + tail
    assert "DETECT_OUTCOME" not in mutant, "the mutation did not remove the outcome read it claims to remove"
    rc, out = run_plain(tmp_path, mutant, COUNT="0", DETECT_OUTCOME="failure")
    assert rc == 0, out
    assert "NO_HARNESS_REQUESTED" in out, "the mutant still separates the two cases, so this control misses the fix: " + out
