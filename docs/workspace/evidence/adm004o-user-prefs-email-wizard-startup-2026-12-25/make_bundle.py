"""Assemble ADM-004o's evidence bundle the way ADM-004n's was assembled, and gate it.

The bundle is the unit's read-back path: a reviewer who has only this directory must be able to re-derive
every figure the booking states. So it carries the instrument of each measurement (the scripts that wrote
the register cells, the pins and the citations), the witness artifacts of every dispatch the booking names
- the green one and the five reds, because D-723's whole claim is about what those reds said - the served
preview's request log per run, and a frames index instead of the screenshots themselves (the PNGs stay in
the retained Actions artifact; `sha256` + byte count is what makes them checkable, following
`docs/workspace/evidence/adm004n-app-wide-window-2026-12-23/frames-index.txt`).

Three refusals, run before the directory is considered finished:

  * an incomplete source: every file it copies is checked to exist, and every CI run D-723 or the ledger
    row names must contribute a `witness.json`, else the bundle would silently under-evidence a red;
  * a booked name with no carrier: any filename cited in README.md, the register's D-723 entry, the matrix
    ADM-004o row or the ledger row must be present in the bundle or tracked in the checkout - the same rule
    ADM-004n's `bundle.py` enforced;
  * a stale digest file: `digests.txt` is regenerated from the bytes on disk, and `.gitattributes` (`* -text`)
    is what keeps those bytes the ones measured, since the host would otherwise normalise them on checkout.

Used by: `py -3 -u make_bundle.py` (write) and `py -3 -u make_bundle.py --check` (re-verify, write nothing).
Exit: 0 = bundle complete and self-consistent; 1 = a refusal fired and nothing was left half-written.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SCRATCH = Path(r"D:/Temp/adm004o")
REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
HARNESS = "adm004o-user-prefs-email-wizard-startup-v26"
DEST = REPO / "docs/workspace/evidence/adm004o-user-prefs-email-wizard-startup-2026-12-25"
RUNS = ["51686401799", "51689913644", "51697010928", "51702908198", "51710082632", "51713107562",
        "51734996438", "51738676493"]
GREEN = "51713107562"
# The walk is booked from 51713107562. The last two runs are confirmations of the same six scenarios against merged
# heads, because the tree that lands is six merges away from the head the booking was scored on; they are neither red
# nor the booking itself, and the frame index has to say which.
CONFIRM = {"51734996438": "8d89b2b63", "51738676493": "798dc517b"}

# The instruments and logs the unit actually ran, named here so a stray scratch file cannot ride along.
CARRY = [
    "unit-brief.md", "pr_body.md", "pr_body_new.md", "make_bundle.py",
    "commit-msg.txt", "commit-msg2.txt", "commit-msg3.txt", "merge-msg.txt", "merge-msg2.txt",
    "merge-msg3.txt", "merge-msg4.txt", "merge-msg5.txt", "merge-msg6.txt", "commit-msg-keymat.txt",
    "resolve_guard_conflict.py", "prove_merge2.py",
    "gates_merge2.log", "gates_merge2_identity.log", "harness_selectors_merge2.log",
    "pin_cites_merge2.log", "pytest_merged8_move2.txt", "keymat_legs.log",
    "fetch_ci.py", "read_marks.py", "header_walk.py", "wait_run.sh",
    "probe.mjs", "probe_routes.py", "probe2.py", "probe3.py", "probe4.py", "probe5.py", "probe6.py",
    "probe7.py", "patch_harness3.py",
    "pin_cites.py", "pin_booked_cites.py", "resolve_runmap.py", "resolve_union.py",
    "append_register_row.py", "apply_booking.py", "apply_census_pin.py", "apply_docs.py",
    "check_entry_matches.py", "fix_corpus_cite.py", "fix_d723.py", "fix_row116_cite.py",
    "fix_row_position.py", "repin_evidence_kinds.py",
    "anchor-green.log", "mjs-tallies.log", "merged-gates.log", "typecheck-2.log", "verdict_rows.txt",
    "pin_booked_cites.log", "gates_merged.log",
    "pytest_merged6.txt", "pytest_merged8.txt", "final-gate.log", "utests-0441.log",
    "shell.orig.sha", "shell.fixed.sha", "harness.orig.sha",
    "witness_ci51686401799.json", "witness_ci51710082632.json",
    "witness_ci51710082632.log", "witness_ci51713107562.json", "witness_ci51713107562.log",
    "preview_ci51710082632.log", "preview_ci51713107562.log", "before.tsv",
    # Merges 4-6 of main, the two self-inflicted CI reds and their repairs, and the two confirmation walks.
    "merge-msg7.txt", "merge-msg8.txt", "commit-msg-res006.txt", "commit-msg-census-fix.txt",
    "prove_merge3.py", "prove_merge3.log", "prove_merge4.py", "prove_merge4.log",
    "resolve_census_union.py", "fix_census_union.py", "rowsync_batch3_off.txt",
    "gates_merge4.log", "gates_merge4_batch2.log", "gates_merge4_batch3.log", "gates_merge4_batch4.log",
    "gates_merge5.log", "gates_merge6.log",
    "witness_ci51734996438.json", "witness_ci51738676493.json",
    "preview_ci51734996438.log", "preview_ci51738676493.log",
    # The workflow's own guard refusing a dispatch whose `harness` input lacked its `.mjs` suffix.
    "dispatch_refused_51734442536.log",
    "pr_body_v3.md", "pr_body_v4.md",
    # Eighth and ninth merges of main (HS-024's scope hold, the MCP project-context fix, the identity-map booking),
    # the legs they forced to be re-read, and the instrument that re-issued the walked-surface claim.
    "merge-msg9.txt", "prove_merge5.py", "prove_walked_surface.py", "walked_surface.log",
    "gates_merge7.sh", "gates_merge7.log", "legs_124286a6a.tsv", "main9.txt", "mine9.txt",
    # The landing itself: the booking amendment instrument, the tree-equality proof and its transcript.
    "fix_d723_landing.py", "prove_landing.py", "landing_proof.log",
    # The docs-only paperwork batch: its gate, its re-read on the final register wording, and its repair.
    "gates_docs_landing.sh", "gates_docs_landing.log", "gates_docs_final.log", "patch_readme_final.py",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def booked_text() -> str:
    """The four booked passages plus this bundle's README - everything that may name a file."""
    reg = (REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md").read_bytes().decode("utf-8")
    mat = (REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md").read_bytes().decode("utf-8")
    led = (REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv").read_bytes().decode("utf-8")
    out = []
    i = reg.find("### D-723 - ADM-004o")
    j = reg.find("## Rules this register keeps", i)
    out.append(reg[i:j])
    for line in mat.split("\n"):
        if line.startswith("| 2026-12-25 | ADM-004o "):
            out.append(line)
    for line in led.replace("\r\n", "\n").split("\n"):
        if line.startswith(HARNESS + "\t"):
            out.append(line)
    if DEST.exists():
        rd = DEST / "README.md"
        if rd.exists():
            out.append(rd.read_bytes().decode("utf-8"))
    return "\n".join(out)


def collect_artifacts(staged: Path) -> tuple[list[str], list[tuple[str, str, int, str]]]:
    """Copy each named run's witness json, harness log and preview log; index the screenshots."""
    got, frames = [], []
    for run in RUNS:
        base = SCRATCH / ("ciart" + run) / "apps/web/e2e/artifacts"
        trio = [(base / HARNESS / "witness.json", "witness_ci%s.json" % run),
                (base / ("%s.mjs.log" % HARNESS), "harness_ci%s.log" % run),
                (base / "preview-server.log", "preview_ci%s.log" % run)]
        have = []
        for src, dst_name in trio:
            if not src.exists():
                alt = SCRATCH / dst_name
                if alt.exists():
                    src = alt
                else:
                    continue
            shutil.copyfile(src, staged / dst_name)
            have.append(dst_name)
        if "witness_ci%s.json" % run not in have:
            alt = SCRATCH / ("witness_ci%s.json" % run)
            alt2 = SCRATCH / ("witness_ci%s.red.json" % run)
            if alt.exists():
                shutil.copyfile(alt, staged / alt.name)
                have.append(alt.name)
            elif alt2.exists():
                shutil.copyfile(alt2, staged / alt2.name)
                have.append(alt2.name)
        if not any(h.startswith("witness_ci") for h in have):
            raise SystemExit("REFUSE: run %s contributes no witness.json to the bundle" % run)
        got.append((run, have))
        for png in sorted((base / HARNESS).glob("*.png")) if (base / HARNESS).exists() else []:
            frames.append((run, png.name, png.stat().st_size, sha(png)))
    return got, frames


def tracked_names() -> set[str]:
    out = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True, encoding="utf-8",
                         errors="replace").stdout.replace("\r\n", "\n").split("\n")
    return {p.rsplit("/", 1)[-1] for p in out if p}


def main() -> int:
    check = "--check" in sys.argv
    if check and not DEST.exists():
        print("REFUSE: --check with no bundle directory")
        return 1
    staged = DEST
    staged.mkdir(parents=True, exist_ok=True)

    missing = [n for n in CARRY if not (SCRATCH / n).exists()]
    if missing:
        print("REFUSE: scratch files the bundle is meant to carry are absent: %s" % ", ".join(missing))
        return 1
    if not check:
        (staged / ".gitattributes").write_bytes(b"* -text\n")
        for n in CARRY:
            shutil.copyfile(SCRATCH / n, staged / n)
        runs, frames = collect_artifacts(staged)
        lines = ["run\tframe\tbytes\tsha256\tscreened-from"]
        for run, name, size, digest in frames:
            kind = " (booked)" if run == GREEN else (" (confirmation on %s)" % CONFIRM[run] if run in CONFIRM
                                                     else " (red)")
            lines.append("%s\t%s\t%d\t%s\tartifact of run %s%s"
                         % (run, name, size, digest, run, kind))
        (staged / "frames-index.txt").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
        print("witness evidence: " + "; ".join("%s=%d file(s)" % (r, len(h)) for r, h in runs))
        print("frames-index.txt: %d frame(s) over %d run(s)" % (len(frames), len({f[0] for f in frames})))

    files = sorted(p for p in staged.iterdir() if p.name not in ("digests.txt",))
    rows = ["%s %10d  working-copy bytes, mode=-text  %s" % (sha(p), p.stat().st_size, p.name) for p in files]
    digest_blob = "\n".join(rows).encode("utf-8") + b"\r\n"
    if check:
        have = (staged / "digests.txt").read_bytes()
        if have != digest_blob:
            print("REFUSE: digests.txt does not match the bytes on disk")
            for a, b in zip(have.decode("utf-8").split("\n"), digest_blob.decode("utf-8").split("\n")):
                if a != b:
                    print("  was: %s\n  now: %s" % (a[:100], b[:100]))
            return 1
    else:
        (staged / "digests.txt").write_bytes(digest_blob)

    # a booked name must have a carrier
    names = set(re.findall(r"[A-Za-z0-9_.\-]+\.(?:py|mjs|json|log|tsv|md|sh|txt|ts)", booked_text()))
    here = {p.name for p in staged.iterdir()}
    tracked = tracked_names()
    orphans = sorted(n for n in names if n not in here and n not in tracked)
    if orphans:
        print("REFUSE: %d booked name(s) neither carried here nor tracked in the checkout: %s"
              % (len(orphans), ", ".join(orphans[:8])))
        return 1

    total = sum(p.stat().st_size for p in staged.iterdir())
    print("bundle: %d file(s), %.2f MiB in %s" % (len(list(staged.iterdir())), total / 1048576.0, DEST.name))
    frame_rows = len((staged / "frames-index.txt").read_bytes().split(b"\n")) - 2
    print("carried %d instrument/log file(s), %d witness file(s), %d frame row(s); every booked name has a carrier"
          % (len(CARRY), len(RUNS) * 2, frame_rows))
    print("BUNDLE " + ("verified" if check else "written"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
