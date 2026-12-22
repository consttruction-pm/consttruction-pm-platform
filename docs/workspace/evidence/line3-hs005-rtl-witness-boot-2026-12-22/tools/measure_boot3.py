r"""HS-005 correction pass: re-measure the boot census exactly as the gate's own criteria state it.

The HS-005 docstring was written from `measure_boot.py`, which walked the worktree *after* step1 converted
`localization-rtl-v26`, so it reported the post-conversion split (98 / 21 / 12) while naming the pre-conversion
head `5302fffe8`. Same directory, one harness on the other side of the line. This measures both heads through
`git show`, with the same two regexes the test uses, plus the two sub-classifications the prose makes: what each
unbootable file falls back to, and whether its `report` literal carries a `status` key.
"""
import re, subprocess

BOOT = re.compile(r"from\s+[\"']\./witness-boot\.mjs[\"']")
DIRECT = re.compile(r"\bstartManagedRuntime\b")
TARGET = re.compile(r"(?:const|let)\s+baseUrl\s*=\s*([^\n]{0,120})")
NAMES = sorted(x for x in subprocess.run(["git", "ls-tree", "--name-only", "5302fffe8:apps/web/e2e"],
              capture_output=True, text=True).stdout.split() if x.endswith("-v26.mjs"))


def blob(sha, f):
    return subprocess.run(["git", "show", "%s:apps/web/e2e/%s" % (sha, f)], capture_output=True).stdout.decode("utf-8", "replace")


def report_status_key(src):
    """True if the file's own `const report = {` literal, brace-matched, or a later assignment names a status."""
    i = src.find("const report = {")
    if i < 0:
        return "NO_REPORT_LITERAL"
    j = k = i + len("const report = ")
    depth = 0
    while k < len(src):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                j = k + 1
                break
        k += 1
    body = src[i:j]
    if re.search(r"(?m)^\s*status\s*:", body):
        return "literal"
    if re.search(r"report\.status\s*=", src):
        return "assigned"
    if "stampWitnessReport" in src:
        return "stamped"
    return "absent"


for sha in ("5302fffe8", "HEAD"):
    imp = dre = neither = 0
    ns = []
    for f in NAMES:
        s = blob(sha, f)
        a, b = bool(BOOT.search(s)), bool(DIRECT.search(s))
        imp += a
        dre += (b and not a)
        if not a and not b:
            neither += 1
            ns.append(f[:-4])
    print("%s files %d import %d direct-only %d neither %d" % (sha, len(NAMES), imp, dre, neither))
    if sha == "5302fffe8":
        for n in ns:
            s = blob("5302fffe8", n + ".mjs")
            m = TARGET.search(s)
            tgt = (m.group(1) if m else "<no baseUrl assignment>")
            kind = ("literal-port" if re.search(r"[\"']https?://", tgt)
                    else "null/empty" if re.search(r"\|\|\s*(null|\x27\x27|\x22\x22)", tgt) else "other")
            print("   %-30s %-14s %-6s %s" % (n, kind, report_status_key(s), tgt.strip()[:70]))
