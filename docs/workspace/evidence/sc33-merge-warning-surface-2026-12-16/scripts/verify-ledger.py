"""Re-derive the citation ledger's pins over a checked-out tree, and refuse when they drift.

Why a second instrument: `tests/test_help_quote_pairing.py` holds the pins (`PAIRS`, `BLIND_AFTER`) and the CI test
reads the checker over the working tree. When a number in that table is amended, the amendment has to be *measured*,
and an amendment justified by "the test is green now" is a restatement of the claim it is supposed to support. This
tool compares the committed register against the committed checker without running pytest, prints the row-by-row
evidence, and exits non-zero on any drift — so the record it writes is a measurement, not a transcription.

It carries two negative controls. `--selftest` plants one wrong value in a copy of the parsed register and asserts the
tool convicts it; `--control-against <sha>` measures the register as it stood before the repair over the repaired tree
and must show the drift the runner reported. A tool that prints "all rows match" without ever having been able to see a
mismatch is vacuous.

Usage:
  python verify-ledger.py --root <checkout>            # measure, print, exit 0 only if every pin holds
  python verify-ledger.py --root <checkout> --selftest  # drive the planted-drift control
  python verify-ledger.py --root <checkout> --control-against <pre-repair sha> --out <record>
"""
import argparse
import ast
import datetime
import importlib.util
import os
import subprocess
import sys

GREEN = ("AGREE", "ANCHOR-AGREE")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")
REL_TEST = "tests/test_help_quote_pairing.py"
REL_CHECKER = ("docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py")
REL_PAGES = "docs/reference/help/engineering-v26/pages.txt"


def load_literal(root, name):
    """The register straight out of the committed test file, parsed, never retyped."""
    src = open(os.path.join(root, REL_TEST), encoding="utf-8", errors="replace").read()
    tree = ast.parse(src)
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            if key in ("PAIRS", "BLIND_AFTER", "CHECKER_SHA256"):
                out[key] = ast.literal_eval(node.value)
    if not {"PAIRS", "BLIND_AFTER", "CHECKER_SHA256"} <= set(out):
        raise SystemExit("ABORT the register in %s is missing one of PAIRS/BLIND_AFTER/CHECKER_SHA256" % REL_TEST)
    return out


def load_checker(root, mod_name="cites3_verify"):
    path = os.path.join(root, REL_CHECKER)
    spec = importlib.util.spec_from_file_location(mod_name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod, path


def register_from_git(root, sha):
    """The register as it stood at another commit, measured against today's tree.

    This is the control that matters. A verifier that only ever sees the register it agrees with proves nothing, so the
    pre-repair pins are read out of git and measured over the repaired files: they must show exactly the drifts the
    runner reported on the same citations. If that control reads clean, either this tool and pytest are not reading the
    same thing, or the repair changed nothing the register cares about.
    """
    raw = subprocess.run(["git", "-C", root, "show", "%s:%s" % (sha, REL_TEST)], capture_output=True).stdout
    if not raw:
        raise SystemExit("ABORT git showed no %s at %s" % (REL_TEST, sha))
    out = {}
    src = raw.decode("utf-8", "replace").replace(chr(13) + chr(10), chr(10))
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            k = node.targets[0].id
            if k in ("PAIRS", "BLIND_AFTER", "CHECKER_SHA256"):
                out[k] = ast.literal_eval(node.value)
    if not {"PAIRS", "BLIND_AFTER", "CHECKER_SHA256"} <= set(out):
        raise SystemExit("ABORT no complete register at %s in %s" % (sha, REL_TEST))
    return out


def measure(root):
    """(checker sha, files, rows, table) over the whole tree, exactly as the CI test builds it."""
    import hashlib
    raw = open(os.path.join(root, REL_CHECKER), "rb").read()
    sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    mod, _ = load_checker(root)
    corpus = mod.Corpus(os.path.join(root, REL_PAGES))
    files, rows, skipped = mod.scan(corpus, root, "v3")
    table = {}
    for r in rows:
        key = (r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]))
        table.setdefault(key, {}).setdefault(r["kind"], 0)
        table[key][r["kind"]] += 1
    return sha, mod, len(files), rows, table, skipped


def check(root, pins=None, label="tree"):
    """Compare the register to the measurement. Returns (lines, bad)."""
    sha, _mod, nfiles, rows, table, skipped = measure(root)
    pins = pins or load_literal(root, "register")
    out = []
    bad = 0
    if sha != pins["CHECKER_SHA256"]:
        out.append("  RED checker blob digest %s is not the pinned %s — the census below is not comparable" % (sha, pins["CHECKER_SHA256"]))
        bad += 1
    else:
        out.append("  ok checker digest matches the pin: %s" % sha[:16])
    out.append("  scanned files %d | cite rows %d | markdown code-span mentions skipped %d" % (nfiles, len(rows), skipped))
    green = {k: sum(v.get(x, 0) for x in GREEN) for k, v in table.items()}
    blind = {k: sum(v.get(x, 0) for x in BLIND) for k, v in table.items()}
    moved = []
    for rel, lo, hi, bb, ba, gb, ga in pins["PAIRS"]:
        key = (rel, lo, hi)
        got_b, got_g = blind.get(key, 0), green.get(key, 0)
        if got_b != ba or got_g != ga:
            moved.append((key, ba, got_b, ga, got_g))
        if got_b > bb or got_g < gb:
            out.append("  RED monotonic bound broken at %s (blind %d<=%d, green %d>=%d)" % (key, got_b, bb, got_g, gb))
            bad += 1
        bad += 0 if (got_b, got_g) == (ba, ga) else 1
    out.append("  PAIRS rows checked %d | rows whose measured verdict differs from the pinned after-columns: %d"
               % (len(pins["PAIRS"]), len(moved)))
    for key, ba, got_b, ga, got_g in moved:
        out.append("     DRIFT %s blind pinned %d measured %d | green pinned %d measured %d" % (key, ba, got_b, ga, got_g))
    creep = []
    for rel, ceiling in pins["BLIND_AFTER"].items():
        got = sum(v for (r, _lo, _hi), v in blind.items() if r == rel)
        if got > ceiling:
            creep.append((rel, ceiling, got))
    out.append("  BLIND_AFTER files checked %d | files over their ceiling: %d" % (len(pins["BLIND_AFTER"]), len(creep)))
    for rel, ceiling, got in creep:
        out.append("     CREEP %s ceiling %d measured %d" % (rel, ceiling, got))
    bad += len(creep)
    out.append("  verdict for %s: %s (%d pinned value(s) disagree with the checker)"
               % (label, "LEDGER PINS HOLD" if bad == 0 else "LEDGER PINS DO NOT HOLD", bad))
    return out, bad, (nfiles, len(rows), green, blind)


def selftest(root):
    """The control: the tool must convict a register it is shown a wrong number in."""
    pins = load_literal(root, "register")
    clean, bad_clean, _ = check(root, pins, "real register")
    drifted = dict(pins)
    drifted["PAIRS"] = [list(r) for r in pins["PAIRS"]]
    at = next(i for i, r in enumerate(drifted["PAIRS"]) if r[0] == "tests/test_scenario_merge.py" and r[1] == 25)
    original = drifted["PAIRS"][at][6]
    drifted["PAIRS"][at][6] = original + 1
    d_lines, d_bad, _ = check(root, drifted, "planted drift on printed page 25")
    looser = dict(pins)
    looser["BLIND_AFTER"] = dict(pins["BLIND_AFTER"])
    bad_sha = dict(pins)
    bad_sha["CHECKER_SHA256"] = "0" * 64
    b_lines, b_bad, _ = check(root, bad_sha, "planted checker digest")
    out = ["selftest: does the tool see a wrong register as wrong?"]
    out.append("  clean register: %d disagreement(s) (expected 0) -> %s" % (bad_clean, "ok" if bad_clean == 0 else "WRONG"))
    out.append("  planted green drift (+1 on a pinned row): %d disagreement(s) (expected >=1) -> %s"
               % (d_bad, "convicted" if d_bad >= 1 else "WRONG, the control passed"))
    out.append("  planted checker digest: %d disagreement(s) (expected >=1) -> %s"
               % (b_bad, "convicted" if b_bad >= 1 else "WRONG, the control passed"))
    wrong = (bad_clean != 0) or (d_bad < 1) or (b_bad < 1)
    out.append("VERDICT: %s" % ("LEDGER VERIFIER SELFTEST FAIL" if wrong else "LEDGER VERIFIER SELFTEST PASS"))
    return 1 if wrong else 0, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--control-against", default="", help="sha whose PAIRS/BLIND_AFTER must NOT hold over this tree")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    short = head[:9]
    dirty = [l for l in subprocess.run(["git", "-C", root, "status", "--porcelain=v1"], capture_output=True,
                                        text=True).stdout.splitlines() if l.strip()]
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if a.selftest:
        rc, lines = selftest(root)
        print("\n".join(lines))
        return rc
    lines, bad, (nfiles, nrows, green, blind) = check(root, label="head %s" % short)
    py = sys.version.split()[0]
    pinned = load_literal(root, "register")
    amended = [(r[0], r[1], r[3], r[4], r[5], r[6]) for r in pinned["PAIRS"]
               if r[0] == "tests/test_scenario_merge.py" and r[1] in (25, 113)]
    rep = [
        "SC-33 CI repair ledger verification on head %s, %s (Python %s, checkout %s)." % (short, now, py, root),
        "Worktree dirty lines at measurement: %d (0 means the tree this record describes is the committed tree)." % len(dirty),
        "",
        "== the two rows the repair amended, and the third file the repair repaired",
    ]
    for rel, lo, bb, ba, gb, ga in amended:
        k = (rel, lo, lo)
        rep.append("  %s printed page %d | pinned blind %d, green %d | measured blind %d, green %d"
                   % (rel, lo, ba, ga, blind.get(k, 0), green.get(k, 0)))
    ts = "apps/web/src/scenario-api.test.ts"
    rep.append("  %s | blind ceiling %d | measured blind %d | measured green %d"
               % (ts, pinned["BLIND_AFTER"][ts],
                  sum(v for (r, _lo, _hi), v in blind.items() if r == ts),
                  sum(v for (r, _lo, _hi), v in green.items() if r == ts)))
    rep.append("")
    rep.append("== full register, measured with the committed checker (the same call the CI test makes)")
    rep.extend(lines)
    control_bad = 0
    if a.control_against:
        control_lines, control_bad, _ = check(root, register_from_git(root, a.control_against),
                                              label="register at %s over head %s" % (a.control_against[:9], short))
        rep.append("")
        rep.append("== negative control: the register as it stood at %s, measured over THIS tree" % a.control_against[:9])
        rep.append("   The repair was supposed to make the CI reds go away without moving a citation: the old pins must")
        rep.append("   drift here, on exactly the rows the runner reported. A control that reads clean is a vacuous tool.")
        rep.extend(control_lines)
    rep.append("")
    rep.append("VERDICT: %s" % ("LEDGER PINS HOLD" if bad == 0 else "LEDGER PINS DO NOT HOLD (%d)" % bad))
    rep.append("CONTROL: the pre-repair register disagrees with this tree in %d pinned value(s)%s"
               % (control_bad, "" if not a.control_against else
                  (", as the runner's reds require" if control_bad else " — VACUOUS CONTROL, the tool cannot see a red")))
    text = "\n".join(rep) + "\n"
    print(text, end="")
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("WROTE %s" % a.out)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
