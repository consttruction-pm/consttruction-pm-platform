"""Digest the artifacts this unit ships, and prove the digest instrument can fail.

The point of the file is that a reader can confirm the ledger they are looking at is the ledger the run
produced, and that the ledgers were produced against the code sha the gates ran on. Two checks are recorded
in the same output: a mutated copy must change the digest (otherwise "all identical" would be vacuous), and
every listed artifact must exist (a missing file is a refusal, not a blank line).

The repository ships `.gitattributes` with `* text eol=lf`, so the object git stores for a text file is the
newline-normalized bytes, which on this host is not what the working copy holds. A digest of the working copy
therefore cannot be reproduced from a fresh Linux checkout. Every digest and size here describes the stored
object: CRLF is folded to LF for text (a NUL byte marks a binary file, which git leaves alone).
`tools/assistant-digest-verify.py` re-derives these digests from `git cat-file blob` to prove it.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent.parent
ROOT = BUNDLE.parents[3]
# An instrument cannot certify the run that certifies it: the ledger pins every artifact except itself and
# except the verification log that reports on this ledger.
SELF_EXCLUDED = {"code-digests.txt", "digest-blob-verify.log", "digest-unix-export.log"}
CODE_FILES = [
    "apps/web/src/ai-assistant-chat.ts",
    "apps/web/src/ai-action-panel.ts",
    "apps/web/src/workbench/mount.ts",
    "apps/web/e2e/assistant-native-witness.mjs",
    "apps/web/e2e/assistant-contract.mjs",
    "apps/web/e2e/witness-control.mjs",
    "apps/web/e2e/witness-scan.mjs",
    "apps/web/e2e/witness-control.test.mjs",
    "apps/web/e2e/ram-instrument.test.mjs",
    "apps/web/src/ai-assistant-chat.test.ts",
    "src/construction_pm/preview/runtime.py",
    "src/construction_pm/ai_action_team_tools.py",
]


def stored(data: bytes) -> bytes:
    """The bytes git keeps for this content: text has CRLF folded to LF, binary is untouched."""
    return data if b"\x00" in data else data.replace(b"\r\n", b"\n")


def sha(path: Path) -> str:
    return hashlib.sha256(stored(path.read_bytes())).hexdigest()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(stored(data)).hexdigest()


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
lines = [f"generated_utc={subprocess.run(['date', '-u', '+%FT%TZ'], capture_output=True, text=True).stdout.strip()}",
         f"working_head={head}"]

artifacts = sorted(p for p in BUNDLE.rglob("*") if p.is_file() and p.name not in SELF_EXCLUDED)
missing = []
normalized = 0
for p in artifacts:
    data = p.read_bytes()
    normalized += data != stored(data)
lines.append(f"stored_object_digests=true gitattributes_eol=lf text_files_folded={normalized}")
lines.append(f"self_excluded={sorted(SELF_EXCLUDED)}")
lines.append("artifacts:")
for p in artifacts:
    rel = p.relative_to(BUNDLE).as_posix()
    if not p.exists():
        missing.append(rel)
        continue
    lines.append(f"  {sha(p)}  {len(stored(p.read_bytes()))}  {rel}")

lines.append("tested_code_sha:")
for rel in CODE_FILES:
    f = ROOT / rel
    if not f.exists():
        missing.append(rel)
        continue
    lines.append(f"  {sha(f)}  {rel}")

# Negative controls: a planted content change must move the digest (otherwise "all identical" is decoration),
# and the newline folding must be the only thing the digest ignores. Both run in memory; nothing on disk moves.
sample = next((p for p in artifacts if p.name == "verdict-enabled.json"), None)
if sample is None:
    print("DIGEST_LEG_REFUSED verdict-enabled.json is missing")
    raise SystemExit(66)
real = sample.read_text(encoding="utf-8")
mutated = real.replace('"verdict": "PASS"', '"verdict": "FAIL"', 1)
if mutated == real:
    print("DIGEST_LEG_REFUSED the planted mutation did not change the artifact")
    raise SystemExit(66)
appended = real + "an appended content line that must trip the pin\n"
control = "PASS" if sha_text(mutated) != sha_text(real) else "FAIL"
control += "+appended" if sha_text(appended) != sha_text(real) else "-appended"
crlf = real.replace("\n", "\r\n")
fold = "PASS" if sha_bytes(crlf.encode("utf-8")) == sha_text(real) else "FAIL"
lines.append(f"planted_mismatch_control={control} (one flipped verdict word and one appended line both move the digest)")
lines.append(f"newline_fold_control={fold} (the same text with CRLF hashes to the stored-object digest)")
if missing:
    lines.append(f"missing={len(missing)} {missing[:5]}")

out = BUNDLE / "code-digests.txt"
out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
green = control == "PASS+appended" and fold == "PASS" and not missing
print(f"artifacts={len(artifacts)} code_files={len(CODE_FILES)} control={control} "
      f"newline_fold_control={fold} missing={len(missing)}")
print(f"DIGESTS={'PASS' if green else 'FAIL'} out={out.relative_to(ROOT).as_posix()}")
raise SystemExit(0 if green else 65)
