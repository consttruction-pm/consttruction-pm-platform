"""HS-035: twelve legs for the tool that asks whether the tree CI scored is the tree that landed.

The fixtures are real git objects in a throwaway clone under tmp_path - `git init`, a branch, a landing built with
`git merge-tree --write-tree` - because every claim this tool makes is about parentage and blob identity, and a mocked
repository would only assert the mock. Nothing here touches a network or a platform session, and no fixture is larger
than three files.

The refusals are the plants: a landing that lost a line this branch wrote, an owned path main never touched that
changed anyway, a merge commit passed off as a squash, a merge ref nobody fetched. Each leg names the claim it expects
to bite, so a claim that stops being able to fail fails the leg.

The last three legs are the plants the first version of the tool could not see, because it searched the landed blob
for each line instead of comparing lines: a paragraph re-wrapped around a deleted line, a deleted line that really
did come back, and an added line that survives only inside somebody else's sentence.
"""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = pathlib.Path(os.environ.get(
    "CUBI_DRIFT_TOOL", str(REPO / "docs/qa/tools/v26-help-parity-audit/pr-merge-ref-drift.mjs")))

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is needed to run the drift check")


def git(repo, *args):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    assert proc.returncode == 0, "git %s failed: %s" % (" ".join(args), proc.stderr.strip()[:300])
    return proc.stdout.strip()


def make_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "--initial-branch=main")
    git(repo, "config", "user.email", "fixture@example.invalid")
    git(repo, "config", "user.name", "fixture")
    git(repo, "config", "commit.gpgsign", "false")
    return repo


def write(repo, name, text):
    (repo / name).write_text(text, encoding="utf-8", newline="\n")


def commit_all(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def commit_tree(repo, tree, parents, message):
    args = ["commit-tree", tree]
    for parent in parents:
        args += ["-p", parent]
    return git(repo, *(args + ["-m", message]))


def merge_tree(repo, onto, other):
    """The combination git builds, as a tree oid: --write-tree prints the tree first and conflict notes after."""
    first = git(repo, "merge-tree", "--write-tree", onto, other).split("\n")[0].strip()
    assert len(first) == 40 and all(c in "0123456789abcdef" for c in first), first
    return first


def base_fixture(tmp_path):
    """main carries three files, the branch edits two of them; returns (repo, base, head)."""
    repo = make_repo(tmp_path)
    write(repo, "README.md", "line one\nline two\nline three\n")
    write(repo, "other.md", "alpha\nbeta\n")
    write(repo, "third.md", "untouched\n")
    base = commit_all(repo, "base")
    git(repo, "checkout", "-q", "-b", "br")
    write(repo, "README.md", "line one\nline two\nline three\nmine\n")
    write(repo, "other.md", "alpha\nbeta\ngamma\n")
    head = commit_all(repo, "branch work")
    git(repo, "checkout", "-q", "main")
    return repo, base, head


def merge_ref_for(repo, base, head):
    """GitHub's merge ref: parents (base, head) and the head's tree, since the head descends from the base."""
    return commit_tree(repo, git(repo, "rev-parse", "%s^{tree}" % head), [base, head], "merge ref")


def run(repo, landed, head, base, merge_ref=None, json_path=None):
    args = ["node", str(TOOL), "--check", "--repo=%s" % repo, "--landed=%s" % landed,
            "--head=%s" % head, "--base=%s" % base]
    if merge_ref:
        args.append("--merge-ref=%s" % merge_ref)
    if json_path:
        args.append("--json=%s" % json_path)
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_a_clean_squash_is_safe(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    landed = commit_tree(repo, git(repo, "rev-parse", "%s^{tree}" % head), [base], "squash")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "scored base == landing parent? yes" in proc.stdout
    assert "0 owned paths scored differently from what landed" in proc.stdout
    assert "5 claims, 0 refusing, SAFE" in proc.stdout


def test_main_moving_on_a_path_this_branch_does_not_own_is_explained(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    write(repo, "third.md", "untouched\nanother line\n")
    other = commit_all(repo, "another line's work")
    landed = commit_tree(repo, merge_tree(repo, other, head), [other], "squash onto a moved main")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "scored base == landing parent? no" in proc.stdout
    assert "no path this branch owns differs between the scored tree and the landing" in proc.stdout
    assert "5 claims, 0 refusing, EXPLAINED" in proc.stdout


def test_a_combined_path_survives_when_every_written_line_is_present(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    write(repo, "README.md", "THEIRS\nline one\nline two\nline three\n")
    other = commit_all(repo, "another line edits the top of the same file")
    landed = commit_tree(repo, merge_tree(repo, other, head), [other], "squash onto a moved main")
    mref = merge_ref_for(repo, base, head)
    assert git(repo, "rev-parse", "%s:README.md" % landed) != git(repo, "rev-parse", "%s:README.md" % mref)
    proc = run(repo, landed, head, base, mref, json_path=tmp_path / "verdict.json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "combined README.md: added 1/1 present, dropped 0/0 absent" in proc.stdout
    assert "every owned path matches the landing" in proc.stdout
    assert "5 claims, 0 refusing, EXPLAINED" in proc.stdout
    verdict = json.loads((tmp_path / "verdict.json").read_text(encoding="utf-8"))
    assert verdict["sameScoredBase"] is False and verdict["trialDrift"] == []
    assert [e["path"] for e in verdict["explained"]] == ["README.md"]


def test_a_combined_path_that_loses_this_branch_line_refuses(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    write(repo, "README.md", "THEIRS\nline one\nline two\nline three\n")
    other = commit_all(repo, "another line edits the top of the same file")
    landed = commit_tree(repo, git(repo, "rev-parse", "%s^{tree}" % other), [other], "squash that dropped my line")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 1, proc.stdout
    assert "LOST LINES README.md - 1 of 1 added lines absent" in proc.stdout
    assert "shared-path-line-survival" in proc.stdout
    assert "REFUSED" in proc.stdout


def test_a_combination_that_conflicts_refuses_because_nobody_scored_the_resolution(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    write(repo, "README.md", "line one\nline two\nline three\nmine and theirs\n")
    other = commit_all(repo, "another line resolves the same lines by hand")
    landed = commit_tree(repo, git(repo, "rev-parse", "%s^{tree}" % other), [other], "squash of a hand resolution")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 1, proc.stdout
    assert "TRIAL CONFLICTS" in proc.stdout
    assert "merge-ref-parent" in proc.stdout


def test_an_unshared_owned_path_that_changed_anyway_refuses(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    write(repo, "third.md", "untouched\nanother line\n")
    other = commit_all(repo, "another line's work")
    landed = commit_tree(repo, git(repo, "rev-parse", "%s^{tree}" % other), [other], "squash that dropped my work")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 1, proc.stdout
    assert "DRIFT README.md" in proc.stdout or "DRIFT other.md" in proc.stdout
    assert "owned-path-blob-identity" in proc.stdout


def test_a_merge_commit_is_not_a_squash(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    write(repo, "third.md", "untouched\nanother line\n")
    other = commit_all(repo, "another line's work")
    merged = commit_tree(repo, merge_tree(repo, other, head), [other, head], "a merge, not a squash")
    proc = run(repo, merged, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 1, proc.stdout
    assert "NOT SQUASH the landed commit carries 2 parents" in proc.stdout
    assert "landing-is-squash" in proc.stdout


def test_an_unreadable_merge_ref_refuses_rather_than_scoring_it_clean(tmp_path):
    repo, base, head = base_fixture(tmp_path)
    landed = commit_tree(repo, git(repo, "rev-parse", "%s^{tree}" % head), [base], "squash")
    proc = run(repo, landed, head, base, "refs/pull/9999/merge")
    assert proc.returncode == 1, proc.stdout
    assert "is not readable in this clone" in proc.stdout
    assert "disappears once" in proc.stdout
    assert "REFUSED" in proc.stdout
    missing = run(repo, landed, head, base)
    assert missing.returncode == 1 and "NO MERGE REF no --merge-ref was given" in missing.stdout


def test_a_base_that_is_not_an_ancestor_of_the_head_refuses(tmp_path):
    """The mistake this tool was written after: `pull_request.base.sha` moves ahead of the branch.

    #2890 was cut from `ac69e21497` and its declared base became `ef4d11c9b7` when another line landed in between.
    Asking the tool the second one makes fifteen foreign paths look like this branch's own work.
    """
    repo, base, head = base_fixture(tmp_path)
    write(repo, "third.md", "untouched\nanother line\n")
    other = commit_all(repo, "another line's work")
    landed = commit_tree(repo, merge_tree(repo, other, head), [other], "squash onto a moved main")
    proc = run(repo, landed, head, other, merge_ref_for(repo, other, head))
    assert proc.returncode == 1, proc.stdout
    assert "BASE MOVED" in proc.stdout
    assert "ancestor of the head? no" in proc.stdout
    assert "base-is-ancestor" in proc.stdout


def wide_repo(tmp_path):
    """Twelve README lines, so a branch edit in the middle and a main edit at either end stay three hunks apart."""
    repo = make_repo(tmp_path)
    body = "".join("line %d\n" % n for n in range(1, 13))
    write(repo, "README.md", body)
    write(repo, "other.md", "alpha\nbeta\n")
    base = commit_all(repo, "base")
    return repo, base, body


def test_a_rewrapped_paragraph_is_not_read_as_a_line_coming_back(tmp_path):
    """The shape #2892's own landing had: the deleted line survives as the head of a longer one.

    `rather than quietly narrowing coverage.` is gone as a line and still inside the file as characters, which the
    first version of this tool counted as a line this branch failed to drop. It refused a landing whose tree was
    byte-for-byte the tree `git merge-tree` had rebuilt for it.
    """
    repo, base, body = wide_repo(tmp_path)
    git(repo, "checkout", "-q", "-b", "br")
    write(repo, "README.md", body.replace("line 5\n", "line 5 rewritten into one longer sentence\n") + "mine\n")
    head = commit_all(repo, "branch rewraps a line and adds one")
    git(repo, "checkout", "-q", "main")
    write(repo, "README.md", "THEIRS\n" + body)
    other = commit_all(repo, "another line edits the top of the same file")
    landed = commit_tree(repo, merge_tree(repo, other, head), [other], "squash onto a moved main")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head), json_path=tmp_path / "verdict.json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "added 2/2 present, dropped 1/1 absent (1 dropped, 0 added present only inside a longer landed line)" \
        in proc.stdout, proc.stdout
    assert "every owned path matches the landing" in proc.stdout
    assert "5 claims, 0 refusing, EXPLAINED" in proc.stdout
    verdict = json.loads((tmp_path / "verdict.json").read_text(encoding="utf-8"))
    assert verdict["explained"][0]["wrapped"] == 1 and verdict["explained"][0]["insideOnly"] == 0, verdict["explained"]
    assert verdict["trialDrift"] == [] and verdict["verdict"] == "EXPLAINED", verdict["verdict"]


def test_a_dropped_line_that_really_does_come_back_still_refuses(tmp_path):
    """The other side of the same test: a whole landed line is evidence, a substring is not."""
    repo, base, body = wide_repo(tmp_path)
    git(repo, "checkout", "-q", "-b", "br")
    write(repo, "README.md", body.replace("line 5\n", "")
          .replace("line 9\n", "line 9\nmine\n"))
    head = commit_all(repo, "branch deletes a line and inserts one")
    git(repo, "checkout", "-q", "main")
    write(repo, "README.md", body + "line 5\n")
    other = commit_all(repo, "another line puts the same sentence back at the end")
    landed = commit_tree(repo, merge_tree(repo, other, head), [other], "squash onto a moved main")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 1, proc.stdout
    assert "TRIAL CONFLICTS" not in proc.stdout, proc.stdout
    assert "LOST LINES README.md - 0 of 1 added lines absent from the landing, 1 of 1 dropped lines still present" \
        in proc.stdout, proc.stdout
    assert "shared-path-line-survival" in proc.stdout
    assert "REFUSED" in proc.stdout


def test_an_added_line_that_survives_only_inside_another_sentence_refuses(tmp_path):
    """The mask runs both ways: containment would also read a lost line as a landed one."""
    repo, base, body = wide_repo(tmp_path)
    git(repo, "checkout", "-q", "-b", "br")
    write(repo, "README.md", body + "mine\n")
    head = commit_all(repo, "branch adds a line")
    git(repo, "checkout", "-q", "main")
    write(repo, "README.md", body.replace("line 5\n", "line 5 looks mine\n"))
    other = commit_all(repo, "another line writes a sentence that happens to contain the word")
    landed = commit_tree(repo, git(repo, "rev-parse", "%s^{tree}" % other), [other], "squash without my line")
    proc = run(repo, landed, head, base, merge_ref_for(repo, base, head))
    assert proc.returncode == 1, proc.stdout
    assert "LOST LINES README.md - 1 of 1 added lines absent from the landing, 0 of 0 dropped lines still present" \
        in proc.stdout, proc.stdout
    assert "(0 dropped, 1 added present only inside a longer landed line)" in proc.stdout
    assert "TRIAL DIFFERS README.md" in proc.stdout
    assert "shared-path-line-survival" in proc.stdout and "merge-ref-parent" in proc.stdout
