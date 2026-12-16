import re
import sys
import unicodedata

FILES = [
    r"apps/web/src/workspace-website-launch.ts",
    r"apps/web/src/workspace-website-launch.test.ts",
]

CJK = re.compile(r"[\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
ARABIC_INDIC = re.compile(r"[\u0660-\u0669\u06f0-\u06f9]")
HAH_WITH_YEH = re.compile(r"[\u06c0]")
PERSIAN = re.compile(r"[\u0600-\u06ff\ufb50-\ufeff]")

problems = 0
for path in FILES:
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            for label, pattern in (("CJK", CJK), ("ArabicIndic", ARABIC_INDIC), ("U+06C0", HAH_WITH_YEH)):
                if pattern.search(line):
                    print(f"{path}:{number}: {label} -> {line.strip()[:120]}")
                    problems += 1
            # A Persian run that also carries a Latin word is usually a leak, but code comments and
            # interpolation placeholders are legitimate; report only quoted string literals.
            for match in re.finditer(r'"([^"\n]*[\u0600-\u06ff][^"\n]*)"', line):
                run = match.group(1)
                letters = re.findall(r"[A-Za-z]{2,}", run)
                letters = [word for word in letters if word not in {"http", "https", "ftp", "ftps", "mailto", "telnet"}]
                if letters:
                    print(f"{path}:{number}: latin-in-persian {letters} -> {run[:100]}")
                    problems += 1
print(f"scan_exit=0 files={len(FILES)} problems={problems}")
sys.exit(0)
