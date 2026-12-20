"""Splice the scanner block into patch-sc37-harness.py in place of the pattern-driven extraction.

Line-range surgery with a byte-diff report: the script prints the exact lines it replaced, refuses if the range does
not begin and end where the instrument's own text says it does, and keeps a copy of the instrument as it was.

  py -3 -X utf8 -B splice-sc37-scanner.py
"""
import pathlib
import shutil

HERE = pathlib.Path(__file__).resolve().parent
TARGET = HERE / "patch-sc37-harness.py"
BLOCK = HERE / "scanner-block.txt"
START_MARK = "BODY_START = re.compile("
END_MARK = "    return bodies, splicer"

text = TARGET.read_text(encoding="utf-8")
lines = text.split(chr(10))
start = next((k for k, l in enumerate(lines) if l.startswith(START_MARK)), None)
end = next((k for k, l in enumerate(lines) if k > (start or 0) and l == END_MARK), None)
if start is None or end is None:
    raise SystemExit("ABORT marks not found: start %s end %s" % (start, end))
print("replacing instrument lines %d..%d (1-based)" % (start + 1, end + 1))
print("  first: " + lines[start][:90])
print("  last : " + lines[end][:90])
if lines[start - 1].strip() or lines[end + 1].strip():
    raise SystemExit("ABORT the range is not bracketed by blank lines; refusing to concatenate two blocks")
shutil.copyfile(TARGET, HERE / "patch-sc37-harness.before-scanner.py")
block = BLOCK.read_text(encoding="utf-8").rstrip(chr(10)).split(chr(10))
new = lines[:start] + block + lines[end + 1:]
out = chr(10).join(new)
TARGET.write_text(out, encoding="utf-8", newline="")
back = TARGET.read_text(encoding="utf-8")
if back != out:
    shutil.copyfile(HERE / "patch-sc37-harness.before-scanner.py", TARGET)
    raise SystemExit("ABORT the file on disk is not the text written; restored")
compile(out, str(TARGET), "exec")
print("spliced %d lines -> %d lines, instrument compiles, backup patch-sc37-harness.before-scanner.py"
      % (len(lines), len(new)))
print("VERDICT: SCANNER BLOCK SPLICED")
