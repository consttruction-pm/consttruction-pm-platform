"""Prove the arm script this branch carries is the text the live lane runs, by digest — not by eye.

The bundle ships `scripts/arm-sc33.ps1`, and the armed lane runs its own copy under
`AppData/Local/cubi-gates/sc33-witness-build`. A reviewer needs to know the shipped file is the one that actually
behaved, and "I copied it" is not evidence. This tool hashes both after normalising CRLF to LF (the repo stores LF, the
lane folder is a Windows working copy, so raw bytes legitimately differ) and prints sizes, digests and a verdict. It
reads the lane folder and never writes to it.

Usage: python check-arm-identity.py --bundle <path> --lane <path> [--drift-control]
`--drift-control` re-measures a deliberately mutated in-memory copy and must report a different digest, so a tool that
would print "identical" for any two files is caught here rather than trusted.

The mechanism is a general two-file digest comparison, so `--subject`, `--headline` and `--control-token` let the same
proof run over another shipped file — this bundle also uses it to show that the watcher which produced a long
transcript is the copy the branch carries. Their defaults reproduce the arm-script wording byte for byte, because
`logs/arm-script-identity.txt` is a parked record a reviewer must be able to regenerate with the shipped tool.
"""
import argparse
import hashlib
import os
import sys


def measure(path):
    raw = open(path, "rb").read()
    norm = raw.replace(b"\r\n", b"\n")
    return {"raw": len(raw), "lf": len(norm), "crlf": raw.count(b"\r\n"),
            "digest": hashlib.sha256(norm).hexdigest()}


sys.stdout.reconfigure(encoding='utf-8', newline=chr(10))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--lane", required=True)
    ap.add_argument("--bundle-label", default="bundle copy",
                    help="what to call the first path; the controls compare copies that are not the live lane")
    ap.add_argument("--lane-label", default="live lane copy",
                    help="what to call the second path, so a control over an exported commit is not misread as the lane")
    ap.add_argument("--subject", default="arm script", help="what the two files are; capitalised into the verdict line")
    ap.add_argument("--headline", default=None,
                    help="first printed line; defaults to the arm-script wording so the parked record regenerates exactly")
    ap.add_argument("--control-token", default="Write-Output",
                    help="text the drift control mutates; it must occur in the first file or the control proves nothing")
    ap.add_argument("--drift-control", action="store_true")
    a = ap.parse_args()
    for what, p in (("bundle", a.bundle), ("lane", a.lane)):
        if not os.path.isfile(p):
            raise SystemExit("ABORT the %s path names no file: %s — an identity claim over a missing file is worse "
                             "than no claim at all" % (what, p))
        if os.path.getsize(p) == 0:
            raise SystemExit("ABORT the %s path is empty: %s (a 0-byte read would happily 'match' another 0-byte read)"
                             % (what, p))
    b = measure(a.bundle)
    l = measure(a.lane)
    same = b["digest"] == l["digest"]
    print(a.headline or "SC-33: is the arm script on this branch the text the live lane runs? (%s vs %s)"
          % (a.bundle_label, a.lane_label))
    print("Digests are taken over CRLF-normalised bytes, because the repo stores LF and the lane folder is a Windows")
    print("checkout; the raw sizes are printed too so the reader can see what normalisation cost.")
    print("  %-22s %6d raw B | %6d LF B | %4d CRLF | sha256 %s" % (a.bundle_label[:22], b["raw"], b["lf"], b["crlf"], b["digest"][:12]))
    print("  %-22s %6d raw B | %6d LF B | %4d CRLF | sha256 %s" % (a.lane_label[:22], l["raw"], l["lf"], l["crlf"], l["digest"][:12]))
    print("  paths: %s" % a.bundle)
    print("         %s" % a.lane)
    bad = 0
    if not same:
        bad += 1
        print("  DRIFT the two texts differ: %s vs %s" % (b["digest"][:12], l["digest"][:12]))
    elif a.lane_label == "live lane copy":
        print("  identical after newline normalisation, so the file this branch carries is the file that armed the lane")
    else:
        print("  identical after newline normalisation (the two labels above name the paths, not a claim about the lane)")
    if a.drift_control:
        # The control: a one-character mutation of the shipped text must change the digest the tool compares.
        raw = open(a.bundle, "rb").read().replace(b"\r\n", b"\n")
        tok = a.control_token.encode("utf-8")
        if raw.count(tok) == 0:
            # An absent token would mutate nothing, and the tool would print "convicted" for a control that never
            # changed a byte. Refuse by name instead of showing a green control that measured nothing.
            raise SystemExit("ABORT the drift control token %r does not occur in %s, so mutating it would prove nothing"
                             % (a.control_token, a.bundle))
        if tok == tok.lower():
            # The mutation is a case flip, so an all-lowercase token would replace itself with itself. That is the same
            # vacuous control as an absent one; it was hit for real when this tool was reused on a Python watcher.
            raise SystemExit("ABORT the drift control token %r has no upper-case character to flip, so the control "
                             "would compare a file against itself" % a.control_token)
        mutated = hashlib.sha256(raw.replace(tok, tok.lower(), 1)).hexdigest()
        print("  drift control: first %s lower-cased -> sha256 %s | %s"
              % (a.control_token, mutated[:12], "convicted (differs from both sides above)"
                 if mutated not in (b["digest"], l["digest"]) else "WRONG, the tool would not see a mutation"))
        if mutated in (b["digest"], l["digest"]):
            bad += 1
    up = a.subject.upper()
    print("VERDICT: %s" % ("%s IDENTITY HOLDS" % up if bad == 0 else "%s IDENTITY DOES NOT HOLD" % up))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
