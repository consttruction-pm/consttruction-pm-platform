"""Mutation control for the record quote scanner: a fabricated quote must turn the scan red.

The planted span carries a nonce so it cannot exist anywhere in the archive, including in this file's own
source. The record is edited in memory, the scanner runs against the edited tree, and the original bytes are
restored afterwards; the restore is asserted byte-for-byte, otherwise the control would leave the document
changed.
"""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent.parent
R = BUNDLE.parents[3]
RECORD = R / "docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md"
TOOL = BUNDLE / "tools/assistant-record-quotes.py"
original = RECORD.read_bytes()
digest_before = hashlib.sha256(original).hexdigest()
nonce = os.urandom(8).hex()
anchor = "`TRIO_VERDICT=PASS`"
planted = f"`TRIO_VERDICT=PASS mutant_nonce_{nonce}`"
text = original.decode("utf-8")
if text.count(anchor) != 1:
    print(f"MUTANT_CONTROL verdict=REFUSED anchor_count={text.count(anchor)}")
    raise SystemExit(66)
RECORD.write_bytes(text.replace(anchor, planted, 1).encode("utf-8"))
try:
    proc = subprocess.run([sys.executable, str(TOOL)], capture_output=True, text=True, encoding="utf-8")
finally:
    RECORD.write_bytes(original)
restored = hashlib.sha256(RECORD.read_bytes()).hexdigest() == digest_before
flagged = nonce in (proc.stdout or "")
print(f"mutant_exit={proc.returncode} mutant_reported_the_planted_span={flagged} restored_byte_identical={restored}")
print(f"MUTANT_CONTROL verdict={'PASS' if proc.returncode == 66 and flagged and restored else 'FAIL'}")
raise SystemExit(0 if proc.returncode == 66 and flagged and restored else 65)
