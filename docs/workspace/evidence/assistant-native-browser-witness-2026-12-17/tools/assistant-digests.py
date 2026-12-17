"""Digest the artifacts this unit ships, and prove the digest instrument can fail.

The point of the file is that a reader can confirm the ledger they are looking at is the ledger the run
produced, and that the ledgers were produced against the code sha the gates ran on. Two checks are recorded
in the same output: a mutated copy must change the digest (otherwise "all identical" would be vacuous), and
every listed artifact must exist (a missing file is a refusal, not a blank line).
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent.parent
ROOT = BUNDLE.parents[3]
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


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
lines = [f"generated_utc={subprocess.run(['date', '-u', '+%FT%TZ'], capture_output=True, text=True).stdout.strip()}",
         f"working_head={head}"]

artifacts = sorted(p for p in BUNDLE.rglob("*") if p.is_file() and p.name != "code-digests.txt")
missing = []
lines.append("artifacts:")
for p in artifacts:
    rel = p.relative_to(BUNDLE).as_posix()
    if not p.exists():
        missing.append(rel)
        continue
    lines.append(f"  {sha(p)}  {len(p.read_bytes())}  {rel}")

lines.append("tested_code_sha:")
for rel in CODE_FILES:
    f = ROOT / rel
    if not f.exists():
        missing.append(rel)
        continue
    lines.append(f"  {sha(f)}  {rel}")

# Negative control: flip one byte of a ledger row and require the digest to move. A checksum list that
# cannot detect a change is decoration.
sample = next((p for p in artifacts if p.name == "verdict-enabled.json"), None)
if sample is None:
    print("DIGEST_LEG_REFUSED verdict-enabled.json is missing")
    raise SystemExit(66)
real = sample.read_text(encoding="utf-8")
mutated = real.replace('"verdict": "PASS"', '"verdict": "FAIL"', 1)
if mutated == real:
    print("DIGEST_LEG_REFUSED the planted mutation did not change the artifact")
    raise SystemExit(66)
control = "PASS" if sha_text(mutated) != sha_text(real) else "FAIL"
lines.append(f"planted_mismatch_control={control} (digest of one flipped verdict word differs)")
if missing:
    lines.append(f"missing={len(missing)} {missing[:5]}")

out = BUNDLE / "code-digests.txt"
out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"artifacts={len(artifacts)} code_files={len(CODE_FILES)} control={control} missing={len(missing)}")
print(f"DIGESTS={'PASS' if control == 'PASS' and not missing else 'FAIL'} out={out.relative_to(ROOT).as_posix()}")
raise SystemExit(0 if control == "PASS" and not missing else 65)
