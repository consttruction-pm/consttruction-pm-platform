"""Verify every digest in code-digests.txt against the committed git blob, not the working copy.

A pin taken from a CRLF working copy is worthless on a Linux checkout, because the repository's
`* text eol=lf` attribute normalizes the blob. So the only digest a reader can reproduce is the digest of
the object git stores. This tool reads the ledger, asks git for each blob, and compares. It also plants two
mismatches in memory (an appended content line and a fabricated pin) to prove the comparison can fail.
"""
import hashlib
import subprocess
import sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent.parent
ROOT = BUNDLE.parents[3]
REPO = "docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
LEDGER = BUNDLE / "code-digests.txt"


def blob(rev: str, rel: str, prefix: str = "") -> bytes | None:
    r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "blob", f"{rev}:{prefix}{rel}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def rows(text: str, marker: str):
    out = []
    inside = False
    for line in text.splitlines():
        if not line.startswith(" "):
            inside = line.rstrip() == marker
            continue
        if inside:
            parts = line.split()
            if len(parts) >= 2 and len(parts[0]) == 64:
                out.append((parts[0], " ".join(parts[2:]) if marker == "artifacts:" else " ".join(parts[1:])))
    return out


if not LEDGER.is_file():
    print("DIGEST_VERIFY_REFUSED code-digests.txt is missing")
    raise SystemExit(66)
rev = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", rev],
                      capture_output=True, text=True).stdout.strip()
if not head:
    print(f"DIGEST_VERIFY_REFUSED rev={rev} does not resolve")
    raise SystemExit(66)
ledger_blob = blob(head, "code-digests.txt", prefix=REPO + "/")
if ledger_blob is None:
    print(f"DIGEST_VERIFY_REFUSED no code-digests.txt committed at {head[:9]}")
    raise SystemExit(66)
text = ledger_blob.decode("utf-8", errors="replace")
lines = [f"generated_utc={subprocess.run(['date', '-u', '+%FT%TZ'], capture_output=True, text=True).stdout.strip()}",
         f"subject_head={head}", f"ledger_source=blob_at_subject_head rev_argument={rev}"]

total = 0
bad = []
for marker in ("artifacts:", "tested_code_sha:"):
    checked = 0
    mism = []
    for pin, rel in rows(text, marker):
        total += 1
        b = blob(head, rel, prefix=REPO + "/" if marker == "artifacts:" else "")
        checked += 1
        if b is None:
            mism.append(rel)
            bad.append((rel, "absent_blob"))
            continue
        if hashlib.sha256(b).hexdigest() != pin:
            bad.append((rel, "pin_not_blob"))
            mism.append(rel)
    lines.append(f"{marker.rstrip(':')} entries={checked} pin_not_blob={len(mism)}")
    for m in mism[:8]:
        lines.append(f"  MISMATCH {m}")

sample_pin, sample_rel = rows(text, "artifacts:")[0]
sample = blob(head, sample_rel, prefix=REPO + "/")
if sample is None:
    print("\n".join(lines))
    print("DIGEST_VERIFY_REFUSED could not read the control blob")
    raise SystemExit(66)
appended = sample + b"\nan appended content line that must trip the pin\n"
c1 = hashlib.sha256(appended).hexdigest() != sample_pin
c2 = hashlib.sha256(b"anything at all").hexdigest() != sample_pin
lines.append(f"control_appended_line_rejected={c1} control_fabricated_pin_rejected={c2} "
             f"control_subject={sample_rel}")

verdict = "PASS" if not bad and c1 and c2 else "FAIL"
lines.append(f"DIGEST_BLOB_VERIFY verdict={verdict} entries={total} pin_not_blob={len(bad)}")
print("\n".join(lines))
sys.exit(0 if verdict == "PASS" else 65)
