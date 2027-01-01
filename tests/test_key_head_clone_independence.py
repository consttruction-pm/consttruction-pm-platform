r"""KB-08: ``key-head-claims.mjs`` must answer about the repository, not about the clone it happens to be run in.

Why this file exists: the instrument's verdicts used to be a function of the local ref inventory. ``git branch -r
--contains`` walks *every* remote namespace a host carries, so a laptop holding ``gh/pr2933``, ``linetip/main`` and a
``pref-next`` path remote answered differently from a CI checkout that holds only ``origin/*`` - measured 2026-12-31
when one branch-shaped token flipped and re-grouped ~30 rows into ``TABLE_STALE``, and 2026-12-29 when a clone whose
batch update-ref had seeded no refs printed 56 false ``HEAD_WITNESS_UNLOCATABLE`` refusals. Two other columns had the
same disease: ``kind`` was chosen from what the machine could open (``commit-ref`` existed only to record a fetch
state) and ``harness_drift`` from what it could compare (``unknown-absent``), so the same register derived into
different tables on different hosts and a green line meant "this machine agrees" rather than "the register holds".

KB-08's answer is that a claim is read from committed data and a fetch state is not published as one: the upstream
namespace is picked once (``origin`` first, else the one carrying a ``HEAD`` symref, else the widest), the trunk is
that namespace's ``main``/``master`` (never the checkout's ``HEAD``), containment is asked under that namespace
alone, a booked run head is a ``commit`` whether or not its object is here, and a clone that cannot open an object a
verdict rests on prints one NOTE naming it and derives nothing instead of guessing.

What these legs pin, each in a temporary repository built for the shape it needs - no fixture in the checkout, no
network, the real tool driven through ``KEY_HEAD_REPO``/``KEY_HEAD_MATRIX``/``KEY_HEAD_RUNMAP``/``KEY_HEAD_OUT``:

- a second and third remote namespace (one carrying its own ``HEAD`` symref, one holding a commit ``origin`` does
  not) plus a local branch cannot move one byte of the derivation: two emits, one polluted and one clean, are
  byte-identical, the polluting namespace appears in no row, and the printed trunk/refs line names ``origin``;
- the trunk is the upstream, not the checkout: with ``HEAD`` sitting on a feature tip, an authority cite that only
  that feature carries is ``HEAD_AUTHORITY_NOT_ON_MAIN`` even though ``rev-list HEAD`` contains it, and the same cite
  clears the moment ``origin/main`` carries it - which is the proof the 12-plant control cannot give, because there
  trunk and checkout are the same commit;
- an unopenable booked head makes the whole map's walk unprovable: the ``HEAD_WITNESS_UNLOCATABLE`` accusation is
  withheld and one NOTE names the object, instead of the 56-accusation shape of 2026-12-29; once the map holds only
  openable heads the accusation flushes and names the dead witness;
- a booked run head is published as ``commit``/``run-booked`` from the booking, even when the clone holds no such
  object - and ``commit-ref`` is gone from the vocabulary entirely;
- harness drift is measured against the trunk's copy: with the checkout itself sitting on the drifted commit, a
  HEAD-relative comparison would print ``same`` and the leg demands ``executable-moved``, with the refusal naming
  the measured value;
- the committed table itself carries the vocabulary: token-first order, namespace-relative ``ref_names``, no
  ``commit-ref`` kind and no ``unknown-absent`` drift - so a future re-emit cannot quietly republish the old,
  host-relative answers.
"""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "key-head-claims.mjs"
TABLE_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "key-head-claims.tsv"

FAKE_HEAD = "a" * 40          # booked but never fetched: the certainty gate's input
DEAD_WITNESS = "b" * 40       # cited, unopenable, carried by no ref and no run


def node_missing() -> bool:
    return shutil.which("node") is None


def _require_node() -> None:
    if node_missing():
        pytest.skip("node is not on PATH, so key-head-claims.mjs cannot be exercised here")


def _git(repo: pathlib.Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        check=True, timeout=120,
    )
    return out.stdout.strip()


def _commit(repo: pathlib.Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=CUBI Test", "-c", "user.email=cubi@example.invalid",
         "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _write(repo: pathlib.Path, rel: str, text: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def _base_repo(tmp_path: pathlib.Path) -> pathlib.Path:
    """A tiny repository with a trunk commit and one file a harness cite can name."""

    repo = tmp_path / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    _write(repo, "README.md", "root\n")
    _write(repo, "apps/web/e2e/demo-v26.mjs", "export const x = 1;\n")
    _commit(repo, "T0 root")
    _write(repo, "README.md", "trunk tip\n")
    trunk = _commit(repo, "T1 trunk tip")
    _git(repo, "update-ref", "refs/remotes/origin/main", trunk)
    return repo


def _run(repo: pathlib.Path, tmp_path: pathlib.Path, runs: dict, matrix: str, name: str,
         check: bool = True) -> subprocess.CompletedProcess:
    matrix_path = tmp_path / (name + "-matrix.tsv")
    matrix_path.write_text(matrix, encoding="utf-8", newline="\n")
    runmap = tmp_path / (name + "-runs.json")
    runmap.write_text(json.dumps({"runs": runs}), encoding="utf-8", newline="\n")
    out = tmp_path / (name + "-out.tsv")
    env = dict(os.environ)
    env.update({
        "KEY_HEAD_REPO": str(repo).replace("\\", "/"),
        "KEY_HEAD_MATRIX": str(matrix_path).replace("\\", "/"),
        "KEY_HEAD_RUNMAP": str(runmap).replace("\\", "/"),
        "KEY_HEAD_OUT": str(out).replace("\\", "/"),
    })

    def call(flag: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["node", str(TOOL_REL), flag],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO), env=env, timeout=600,
        )

    # `--check` compares against the table at KEY_HEAD_OUT, so a check leg derives one first: a comparison against
    # an absent file would prove only that the file is absent.
    res = call("--emit") if not check else (call("--emit"), call("--check"))[1]
    res.out_path = out  # type: ignore[attr-defined]
    return res


def _rows(path: pathlib.Path) -> dict[str, list[str]]:
    """The derived table keyed by token, so a leg asks for a row instead of a line number."""

    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = [ln for ln in text.split("\n") if ln.strip()]
    cols = lines[0].split("\t")
    return {cells[0]: dict(zip(cols, cells)) for cells in (ln.split("\t") for ln in lines[1:])}


def test_another_ref_namespace_cannot_move_one_byte_of_the_derivation(tmp_path):
    _require_node()
    repo = _base_repo(tmp_path)
    trunk = _git(repo, "rev-parse", "refs/remotes/origin/main")
    _git(repo, "checkout", "-q", "-b", "feature", trunk)
    _write(repo, "README.md", "feature tip\n")
    feature = _commit(repo, "F1 feature tip")
    _git(repo, "update-ref", "refs/remotes/origin/feature", feature)
    _git(repo, "checkout", "-q", "-b", "work", feature)
    _write(repo, "README.md", "work tip only\n")
    work = _commit(repo, "W1 held by nobody upstream")
    _git(repo, "checkout", "-q", "main")

    runs = {
        "51322411837": {"head_sha": feature, "status": "completed", "conclusion": "success"},
        "51490654980": {"head_sha": work, "status": "completed", "conclusion": "success"},
    }
    matrix = "\t".join(["row_id", "claim", "evidence"]) + "\n" + "\n".join([
        "\t".join(["R1", "the walk ran on the trunk", f"gitHead = {trunk}"]),
        "\t".join(["R2", "the walk ran on its own head", f"gitHead = {feature} (run 51322411837)"]),
        "\t".join(["R3", "the walk ran on its own head", f"gitHead = {work} (run 51490654980)"]),
    ]) + "\n"

    clean = _run(repo, tmp_path, runs, matrix, "clean", check=False)
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert (tmp_path / "clean-out.tsv").exists()

    # The laptop's ref inventory: a gh-namespace holding a commit origin does not carry, a second remote with its
    # own HEAD symref, and a local branch - the three shapes that used to change the answer.
    _git(repo, "update-ref", "refs/remotes/gh/pr42/head", work)
    _git(repo, "update-ref", "refs/remotes/pref-next/main", feature)
    _git(repo, "symbolic-ref", "refs/remotes/pref-next/HEAD", "refs/remotes/pref-next/main")
    _git(repo, "branch", "-q", "linetip/main", work)

    polluted = _run(repo, tmp_path, runs, matrix, "polluted", check=False)
    assert polluted.returncode == 0, polluted.stdout + polluted.stderr

    clean_bytes = (tmp_path / "clean-out.tsv").read_bytes()
    assert (tmp_path / "polluted-out.tsv").read_bytes() == clean_bytes, (
        "a ref namespace this host happens to carry changed the derivation: "
        + polluted.stdout[-400:]
    )
    assert "refs/remotes/origin" in polluted.stdout, polluted.stdout[-400:]
    assert "pref-next" not in polluted.stdout.splitlines()[0], polluted.stdout.splitlines()[0]

    rows = _rows(tmp_path / "polluted-out.tsv")
    work_row = rows[work]
    assert work_row["state"] == "run-booked", work_row
    assert work_row["ref_names"] == "-", work_row
    for name in ("gh/pr42", "pref-next", "linetip"):
        assert name not in json.dumps(rows), f"{name} reached the published table: {rows[work]}"
    assert rows[feature]["ref_names"] == "feature", rows[feature]


def test_the_trunk_is_the_upstream_not_the_checkout(tmp_path):
    _require_node()
    repo = _base_repo(tmp_path)
    trunk = _git(repo, "rev-parse", "refs/remotes/origin/main")
    _git(repo, "checkout", "-q", "-b", "feature", trunk)
    _write(repo, "README.md", "feature tip\n")
    feature = _commit(repo, "F1 feature tip")
    _git(repo, "update-ref", "refs/remotes/origin/feature", feature)
    # HEAD is the feature tip from here on: rev-list HEAD contains feature, origin/main does not.

    matrix = "\t".join(["row_id", "claim", "evidence"]) + "\n" + "\n".join([
        "\t".join(["R1", "the product does this", f"per {trunk} the route answers 200"]),
        "\t".join(["R2", "the product does this", f"per {feature} the route answers 201"]),
    ]) + "\n"
    res = _run(repo, tmp_path, {}, matrix, "trunk")
    out = res.stdout + res.stderr
    assert res.returncode == 1, out[-600:]
    assert "HEAD_AUTHORITY_NOT_ON_MAIN" in out, out[-600:]
    assert feature[:9] in out, out[-600:]
    assert "held only by feature" in out, out[-600:]

    # Once the upstream carries it, the same cite is an authority again - so the refusal read the trunk, not HEAD.
    _git(repo, "update-ref", "refs/remotes/origin/main", feature)
    moved = _run(repo, tmp_path, {}, matrix, "trunk-moved")
    assert moved.returncode == 0, moved.stdout + moved.stderr
    assert "HEAD_AUTHORITY_NOT_ON_MAIN" not in moved.stdout, moved.stdout[-600:]


def test_an_unopenable_booked_head_withholds_the_unlocatable_accusation(tmp_path):
    _require_node()
    repo = _base_repo(tmp_path)
    trunk = _git(repo, "rev-parse", "refs/remotes/origin/main")
    _git(repo, "checkout", "-q", "-b", "temp", trunk)
    _write(repo, "README.md", "dead witness\n")
    dead = _commit(repo, "W1 the witness whose head dies")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "branch", "-q", "-D", "temp")

    matrix = "\t".join(["row_id", "claim", "evidence"]) + "\n" + "\n".join([
        "\t".join(["R1", "the walk ran on its own head", f"gitHead = {dead}"]),
    ]) + "\n"
    runs = {"51322411837": {"head_sha": FAKE_HEAD, "status": "completed", "conclusion": "success"}}
    res = _run(repo, tmp_path, runs, matrix, "thinned")
    out = res.stdout + res.stderr

    assert "HEADCHECK NOTE this clone cannot open" in out, out[-800:]
    assert "withheld" in out, out[-800:]
    assert "HEAD_WITNESS_UNLOCATABLE" not in out, out[-800:]
    assert "HEADCHECK GREEN" not in out, out[-800:]
    assert res.returncode == 0, out[-800:]

    # With every booked head openable, the negative claim is provable again and the accusation flushes.
    full = _run(repo, tmp_path, {}, matrix, "flushed")
    out = full.stdout + full.stderr
    assert "HEAD_WITNESS_UNLOCATABLE" in out, out[-800:]
    assert "REFUSED" in out, out[-800:]
    assert full.returncode == 1, out[-800:]


def test_a_booked_run_head_is_a_commit_even_when_the_clone_cannot_open_it(tmp_path):
    _require_node()
    repo = _base_repo(tmp_path)
    matrix = "\t".join(["row_id", "claim", "evidence"]) + "\n" + "\n".join([
        "\t".join(["R1", "the walk ran on its own head", f"gitHead = {FAKE_HEAD}"]),
    ]) + "\n"
    runs = {"51322411837": {"head_sha": FAKE_HEAD, "status": "completed", "conclusion": "success"}}
    res = _run(repo, tmp_path, runs, matrix, "vocabulary", check=False)
    out = res.stdout + res.stderr
    assert res.returncode == 0, out[-800:]

    rows = _rows(res.out_path)
    row = rows[FAKE_HEAD]
    assert row["kind"] == "commit", row
    assert row["state"] == "run-booked", row
    assert row["verdict"] == "ACCEPTED", row
    assert "51322411837" in row["booked_runs"], row
    assert "commit-ref" not in json.dumps(rows), rows[FAKE_HEAD]
    assert "unknown-absent" not in json.dumps(rows), rows[FAKE_HEAD]


def test_a_non_booked_head_that_is_no_commit_is_still_refused(tmp_path):
    _require_node()
    repo = _base_repo(tmp_path)
    matrix = "\t".join(["row_id", "claim", "evidence"]) + "\n" + "\n".join([
        "\t".join(["R1", "the walk ran on its own head", f"gitHead = {DEAD_WITNESS}"]),
    ]) + "\n"
    res = _run(repo, tmp_path, {}, matrix, "notacommit")
    out = res.stdout + res.stderr
    assert "HEAD_NOT_A_COMMIT" in out, out[-800:]
    assert "REFUSED" in out, out[-800:]
    assert res.returncode == 1, out[-800:]


def test_harness_drift_is_measured_against_the_trunk(tmp_path):
    _require_node()
    repo = _base_repo(tmp_path)
    trunk = _git(repo, "rev-parse", "refs/remotes/origin/main")
    _git(repo, "checkout", "-q", "-b", "work", trunk)
    _write(repo, "apps/web/e2e/demo-v26.mjs", "export const x = 2;\n")
    drift = _commit(repo, "W1 the harness moved")

    runs = {"51322411837": {"head_sha": drift, "status": "completed", "conclusion": "success"}}
    cell = f"gitHead = {drift} (run 51322411837) walked apps/web/e2e/demo-v26.mjs"

    # The checkout *is* the drifted commit here, so a HEAD-relative comparison would say "same".
    assert _git(repo, "rev-parse", "HEAD") == drift

    accused = _run(repo, tmp_path, runs, "\t".join(["row_id", "claim", "evidence"]) + "\n"
                   + "\t".join(["R1", "the walk ran on its own head", cell]) + "\n", "drift-accused")
    out = accused.stdout + accused.stderr
    assert "HEAD_HARNESS_MOVED_UNSTATED" in out, out[-800:]
    assert "is executable-moved against the version on main" in out, out[-800:]
    assert accused.returncode == 1, out[-800:]

    # The same measurement, with the row naming the commit main carries, is published instead of refused - and the
    # column keeps the measured value, which is the pair a reader needs: what moved, and what main runs.
    discharged = _run(repo, tmp_path, runs, "\t".join(["row_id", "claim", "evidence"]) + "\n"
                      + "\t".join(["R1", "the walk ran on its own head", cell + f"; main runs {trunk}"])
                      + "\n", "drift-discharged", check=False)
    out = discharged.stdout + discharged.stderr
    assert discharged.returncode == 0, out[-800:]
    rows = _rows(discharged.out_path)
    assert rows[drift]["harness_drift"] == "apps/web/e2e/demo-v26.mjs=executable-moved", rows[drift]
    assert rows[drift]["verdict"] == "ACCEPTED", rows[drift]
    assert rows[trunk]["state"] == "main", rows[trunk]


def test_the_committed_table_publishes_the_clone_independent_vocabulary():
    """No node here: this is the published artifact, pinned so a re-emit cannot republish host-relative answers."""

    rows = _rows(REPO / TABLE_REL)
    # 54, not 53: the K033 flip's basis names the landing it measured (merge 61155e027), which the register now
    # publishes as a token. 56, not 54: K023's ask used to call PR #2930 "open at this writing" and now names its
    # landing (merge d1d20bfe6 of head c60f25381), so the register publishes two more commits a reader can resolve.
    # The count moves when the register moves, and never silently.
    assert len(rows) == 56, "the register publishes %d tokens; a count that moves means the matrix moved" % len(rows)

    tokens = list(rows)
    assert tokens == sorted(tokens), "rows must be token-first: one kind change used to re-group the whole file"

    for token, row in rows.items():
        assert row["kind"] in ("commit", "fingerprint", "run-id", "not-a-commit", "not-an-object"), row
        assert row["kind"] != "commit-ref", row
        assert "unknown-absent" not in row["harness_drift"], row
        names = row["ref_names"]
        if names != "-":
            for name in names.split(","):
                assert not name.startswith(("origin/", "refs/", "heads/")), (token, name)
                assert "/" in name or name.isalpha(), (token, name)

    named = [r for r in rows.values() if r["ref_names"] != "-"]
    assert named, "eight rows name a holding branch; an empty census reads as a broken scanner"
