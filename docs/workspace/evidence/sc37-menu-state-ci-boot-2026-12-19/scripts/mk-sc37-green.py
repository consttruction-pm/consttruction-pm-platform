"""Park SC-37's green CI witness into its bundle, judged from the bytes the bundle will carry.

Order matters: the files are copied first, then the verdict instrument is run against the *copied* folder, so the
record certifies the committed artifact rather than a scratch download that could differ from it. The CI-side
sentences are taken from the run log only when the runner printed them, and the local verdict must agree with the
runner's, or the record is refused.

  py -3 -X utf8 -B mk-sc37-green.py --root <sc37 worktree> --scratch <sc37-plan folder> \
      --run 50510744604 --expect 52592d3d9
"""
import argparse
import hashlib
import pathlib
import re
import shutil
import subprocess

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
WITNESS_DIR = "apps/web/e2e/artifacts/projects-scenario-menu-state-e2e"
HARNESS = "projects-scenario-menu-state-e2e.mjs"
VERDICT_TOOL = "docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs"
# What the workflow's own steps printed, quoted into the record. Each must appear in the gate lines.
CI_NEEDLES = [
    ("harness_exit=0", "the browser leg exited clean"),
    ("status passed pass 5 nonpass 0 skipped 0 exceptions 0 consoleErrors 0 apiFailures 0 expected 1",
     "the scenario tally with no hidden failures"),
    ("VERDICT ok artifacts=1 red=0", "the runner-side gate accepting the artifact"),
    ("WITNESS_ACCEPTABLE", "the gate step's own release line"),
    ("verdict=GREEN", "the evidence JSON read back by the instrument"),
]


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Actions logs also reach us with the escapes already flattened to a caret sequence, so strip both spellings.
CARET = re.compile(r"\^\[\[[0-9;]*m")
# A step's echoed command line contains the same words as its output line. Taking the first hit quotes the
# command, which is not a sentence the runner printed about the run.
ECHO = re.compile(r'\becho\b|set -|^\s*\$')


def clean(s):
    """Runner logs are full of colour escapes; a committed record must hold readable text, not control bytes."""
    return CARET.sub("", ANSI.sub("", s)).replace("\r", "")


def pick(hits):
    """The last hit that is not an echoed command, which is the line where the runner actually said it."""
    real = [h for h in hits if not ECHO.search(clean(h))]
    return (real or hits)[-1]


def sha256(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()[:40]


def sha_lf(p):
    """The digest of the bytes the repository carries. This host checks sources out with CRLF, so a raw file
    digest pins the record to one platform's working copy and misleads every other reader; the blob is
    platform-independent, and the git hash-object id names it."""
    return hashlib.sha256(pathlib.Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:40]


def blob_id(root, rel):
    rc, out = sh("git", "hash-object", "--", rel, cwd=str(root))
    oid = (out or "").strip()
    if rc != 0 or not re.fullmatch(r"\w{40}", oid):
        raise SystemExit("ABORT git hash-object could not name the blob of %s (%s)" % (rel, oid[:60]))
    return oid


def digest_problems(name, raw, lf, text):
    """Pure so --selftest can plant the misleading shapes. A record may only print a digest it labels, and when
    the two spellings of a file differ it must print both with the reason."""
    problems = []
    if re.search(r"^  \w{40}  %s\s*$" % re.escape(name), text, re.M):
        problems.append("%s: an unqualified digest line, which pins the claim to one platform's working copy" % name)
    if raw != lf and ("blob, CRLF folded to LF" not in text or "working copy as parked" not in text):
        problems.append("%s: working-copy and blob digests differ and the record does not label both" % name)
    return problems


def selftest():
    """Plant the two ways a quoted CI line can lie: the echoed command instead of the output, and an escape
    sequence surviving into a committed record. Both must be convicted, and a clean line must still be quotable."""
    cases = [
        ('  echo "WITNESS_ACCEPTABLE"', "WITNESS_ACCEPTABLE", False),
        ('2026-12-19T16:26:09.9636670Z WITNESS_ACCEPTABLE', "WITNESS_ACCEPTABLE", True),
        ('\x1b[36;1mharness_exit=0\x1b[0m', "harness_exit=0", True),
        ('^[[36;1mecho "harness_exit=$code"^[[0m', "harness_exit=$code", False),
    ]
    bad = 0
    for raw, needle, want in cases:
        c = clean(raw)
        got = (needle in c) and not ECHO.search(c)
        if got != want:
            bad += 1
        print("%s[%s] -> %s (%s)" % ("OK " if got == want else "WRONG ", needle,
                                     "quotable" if got else "not quotable",
                                     c.strip()[:52].replace(chr(27), "ESC")))
        if chr(27) in c or "^[[" in c:
            print("WRONG escape survived cleaning: %r" % c[:60])
            bad += 1
    # pick() must land on the output line when the runner printed the command echo first, which is the shape
    # every Actions gate line has.
    pair = ['  echo "WITNESS_ACCEPTABLE"', '2026-12-19T16:26:09.9636670Z WITNESS_ACCEPTABLE']
    if pick(pair) != pair[1]:
        print("WRONG pick() quoted the command instead of the output: %r" % pick(pair))
        bad += 1
    D = "a" * 40
    E = "b" * 40
    good = "  %s  r.json  (working copy as parked)\n  %s  r.json  (blob, CRLF folded to LF)\n" % (D, E)
    dcases = [
        ("bare digest line, the shape that pretends one platform is every checkout", "r.json",
         "  %s  r.json\n" % D, D, E, False),
        ("both spellings labelled, differing, as this host produces", "r.json", good, D, E, True),
        ("labels removed by a later editor while the digests still differ", "r.json",
         "  %s  r.json  (as parked)\n  %s  r.json  (as normalised)\n" % (D, E), D, E, False),
        ("the real screenshot line, digest plus size, which must not be convicted", "p.png",
         "  %s  p.png (221536 B)\n" % D, D, D, True),
    ]
    for name, fn, text, raw, lf, want in dcases:
        probs = digest_problems(fn, raw, lf, text)
        got = not probs
        if got != want:
            bad += 1
        print("%s%-62s -> %s (%s)" % ("OK " if got == want else "WRONG ", name,
                                      "release" if got else "refuse", probs[0][:56] if probs else "clean"))
    print("selftest: %d quoting states + 1 pick case + %d digest shapes judged, %d misjudged"
          % (len(cases), len(dcases), bad))
    print("VERDICT: SC37 GREEN PARKER SELFTEST PASS" if not bad else "VERDICT: SC37 GREEN PARKER SELFTEST RED")
    return 0 if not bad else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--scratch", default="")
    ap.add_argument("--run", default="")
    ap.add_argument("--expect", default="")
    ap.add_argument("--selftest", action="store_true", help="judge planted CI lines, touch nothing")
    ap.add_argument("--head", default="", help="the branch tip the record is pinned to; defaults to HEAD")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    missing = [n for n in ("root", "scratch", "run", "expect") if not getattr(a, n)]
    if missing:
        raise SystemExit("ABORT missing argument(s): %s (or pass --selftest)" % ", ".join("--" + m for m in missing))
    root = pathlib.Path(a.root)
    scratch = pathlib.Path(a.scratch)
    art = scratch / ("artifact-%s" % a.run)
    src_witness = art / WITNESS_DIR
    gates = scratch / ("run-%s-gates.txt" % a.run)
    watch = scratch / ("watch-%s.txt" % a.run)
    dest = root / BUNDLE
    problems = []
    head = a.head or sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip()

    for need, why in [(src_witness, "the witness folder in the download"), (gates, "the parked CI gate lines")]:
        if not need.is_dir() and not need.is_file():
            print("ABORT missing %s at %s" % (why, need))
            return 1
    jsons = sorted(p for p in src_witness.iterdir() if p.suffix == ".json")
    pngs = sorted(p for p in src_witness.iterdir() if p.suffix == ".png")
    if len(jsons) != 1:
        problems.append("the download carries %d evidence JSONs, not the one report the harness writes" % len(jsons))
    if len(pngs) != 5:
        problems.append("the download carries %d screenshots, not one per scenario" % len(pngs))
    gate_text = clean(gates.read_text(encoding="utf-8", errors="replace"))
    for needle, why in CI_NEEDLES:
        if needle not in gate_text:
            problems.append("the CI gate lines do not print %s (%s)" % (needle, why))
    sha_lines = re.findall(r"CUBI_TESTED_CODE_SHA=(\w{9,40})", gate_text)
    if not sha_lines:
        problems.append("the CI log never prints CUBI_TESTED_CODE_SHA, so nothing ties the run to a commit")
    elif not all(s.startswith(a.expect) for s in sha_lines):
        problems.append("the run stamped testedCodeSha %s, not the expected %s" % (sha_lines, a.expect))
    gh_line = re.search(r"gitHead=(\w{9,40})", gate_text)
    if not gh_line or not gh_line.group(1).startswith(a.expect):
        problems.append("the evidence gitHead is not %s, so the witness measured a different tree" % a.expect)

    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 WITNESS NOT PARKED")
        return 1

    # Copy the report, then judge the copy. The screenshots stay in the Actions artifact: SC-36's row on main
    # established that a bundle carries the evidence JSON and the logs, not megabytes of PNG, so this unit keeps
    # that convention and records each image's digest instead, which is what lets a reader tie a bundle row to a
    # downloaded artifact without the repository holding the pixels.
    out_art = dest / "artifacts"
    out_art.mkdir(exist_ok=True)
    kept = scratch / ("screenshots-not-committed-%s" % a.run)
    kept.mkdir(exist_ok=True)
    for f in jsons:
        shutil.copyfile(f, out_art / f.name)
    for f in pngs:
        if (out_art / f.name).exists():
            shutil.move(str(out_art / f.name), str(kept / f.name))
        elif not (kept / f.name).is_file():
            shutil.copyfile(f, kept / f.name)
    harness_log = art / ("apps/web/e2e/artifacts/%s.log" % HARNESS)
    preview_log = art / "apps/web/e2e/artifacts/preview-server.log"
    (dest / "logs").mkdir(exist_ok=True)
    for lg, nm in ((harness_log, "harness-%s.log" % a.run), (preview_log, "preview-server-%s.log" % a.run)):
        if lg.is_file():
            shutil.copyfile(lg, dest / "logs" / nm)
    # The record quotes five lines and points here for their context, so the context has to be in the bundle too.
    shutil.copyfile(gates, dest / "logs" / ("run-%s-gates.txt" % a.run))
    rc, verdict = sh("node", VERDICT_TOOL, str(out_art), "--expect=%s" % a.expect, cwd=str(root))
    verdict = clean(verdict)
    if rc != 0 or "VERDICT ok artifacts=1 red=0" not in verdict:
        print(verdict)
        print("PROBLEM the instrument refuses the folder that was just copied (rc=%d)" % rc)
        print("VERDICT: SC37 WITNESS NOT PARKED")
        return 1

    total = sum(f.stat().st_size for f in out_art.iterdir())
    png_total = sum(f.stat().st_size for f in pngs)
    lines = [
        "SC-37 - the green CI browser witness for PR 2584, Actions run %s." % a.run,
        "Parked 2026-12-19 by scripts/mk-sc37-green.py: the evidence JSON was copied into this bundle first and",
        "the verdict instrument was then run against the copy, so what is certified below is what the branch",
        "carries. The screenshots are not committed, following SC-36's row on main; they are digested instead, and",
        "the copies the digests were taken from are kept in the scratch download named below.",
        "",
        "  checkout the parker ran in ....... %s" % head,
        "  harness blob the run executed .... %s  (git hash-object of %s, so this witness is pinned to bytes rather than to a moving tip)"
        % (blob_id(root, "apps/web/e2e/" + HARNESS), "apps/web/e2e/" + HARNESS),
        "  report blob committed here ....... %s  (git hash-object of %s/artifacts/%s)"
        % (blob_id(root, "%s/artifacts/%s" % (BUNDLE, jsons[0].name)), BUNDLE, jsons[0].name),
        "  witness job ran against head ..... %s (gitHead and testedCodeSha both stamped by the run)" % a.expect,
        "  CUBI_TESTED_CODE_SHA printed ..... %s" % ", ".join(sorted(set(sha_lines))),
        "  workflow ........................ .github/workflows/line5-browser-witness.yml, dispatch-only",
        "  dispatch command ................ gh workflow run line5-browser-witness.yml --repo consttruction-pm/",
        "      consttruction-pm-platform --ref main -f harness=%s -f sha=%s -f ref_hint=<branch>"
        % (HARNESS, a.expect),
        "  artifact download ............... %s" % (art.name),
        "  committed in bundle/artifacts .... %d file(s), %d B (the evidence JSON)"
        % (len(list(out_art.iterdir())), total),
        "  screenshots, left in the artifact  %d file(s), %d B, under %s in the scratch folder"
        % (len(pngs), png_total, kept.name),
        "",
        "The runner's own gate lines, verbatim (full context in logs/run-%s-gates.txt):" % a.run,
    ]
    for needle, _ in CI_NEEDLES:
        hit = [l for l in gate_text.splitlines() if needle in l]
        if not hit:
            raise SystemExit("ABORT no CI line prints %s, so the record could not quote it" % needle)
        lines.append("  [" + clean(pick(hit)).split("Z ")[-1].strip() + "]")
    lines += [
        "",
        "Watch transcript of the run, verbatim (jobs, steps and the artifact list it downloaded):",
        "",
    ] + clean(watch.read_text(encoding="utf-8", errors="replace")).rstrip().splitlines() + [
        "",
        "Local re-judgement of the copied folder, verbatim:",
        "",
    ] + verdict.rstrip().splitlines() + [
        "",
        "Digests of the committed report, so a later reader can prove the bundle holds these bytes. Two are given",
        "because this host checks text out with CRLF: the first is the working copy as it sits on disk here, the",
        "second is the repository's blob, which is what any other checkout reproduces after newline normalisation.",
        ""] + ["  %s  %s  (working copy as parked)" % (sha256(f), f.name) for f in sorted(out_art.iterdir())] + [
        ""] + ["  %s  %s  (blob, CRLF folded to LF)" % (sha_lf(f), f.name) for f in sorted(out_art.iterdir())] + [
        "",
        "sha256 of each screenshot in the Actions artifact, which is what a reader re-downloading run %s" % a.run,
        "matches against. These are the visual half of P3 and P4: the disabled menu items with their reason line.",
        "They are binary and are not checked out, so one digest is enough and it is the artifact's own bytes.",
        "",
        ] + ["  %s  %s (%d B)" % (sha256(f), f.name, f.stat().st_size) for f in pngs] + [
        "",
        "Read the tally out loud: five scenarios, five passing, no exceptions, no console errors, no API",
        "failures, and the counters were computed by the harness rather than asserted by it. P3 and P4 are the",
        "two scenarios that used to kill the run: pp.24-25 checked-out and merged rows showing their menu items",
        "disabled with the reason line, which is the clause this witness exists for.",
        "",
        "Commands, verbatim:",
        "  py -3 -X utf8 -B scripts/mk-sc37-green.py --root . --scratch %LOCALAPPDATA%\\cubi-gates\\sc37-plan \\",
        "      --run %s --expect %s" % (a.run, a.expect),
        "  node %s %s/artifacts --expect=%s" % (VERDICT_TOOL, BUNDLE, a.expect),
        "",
    ]
    text = NL.join(lines)
    dest_file = dest / ("ci-witness-run-%s-green.txt" % a.run)
    dest_file.write_text(text, encoding="utf-8", newline="")
    back = dest_file.read_text(encoding="utf-8")
    if back != text:
        raise SystemExit("ABORT the record on disk is not the text written")
    if "(absent)" in text:
        raise SystemExit("ABORT a quoted CI gate line was absent, the record would claim a sentence nobody printed")
    # A bare digest list is a claim about bytes the reader may never reproduce, so whenever the two spellings differ
    # the record has to say why they differ rather than print one of them as if it were the file.
    for f in sorted(out_art.iterdir()):
        for p in digest_problems(f.name, sha256(f), sha_lf(f), text):
            raise SystemExit("ABORT %s" % p)
    print("wrote %s (%d B, %d files judged in place)"
          % (dest_file.relative_to(root), len(text.encode("utf-8")), len(list(out_art.iterdir()))))
    print("VERDICT: SC37 GREEN WITNESS PARKED AND REJUDGED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
