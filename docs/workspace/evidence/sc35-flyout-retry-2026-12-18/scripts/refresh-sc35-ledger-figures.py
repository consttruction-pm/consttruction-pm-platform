"""SC-35 — refresh the two figures in this unit's fix-log row that age with every evidence commit.

Run from the repository root:  python -X utf8 -B docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/refresh-sc35-ledger-figures.py [--check]

The row was written when the branch held 14 paths and 6 commits. The commits that followed are docs-only (gate
transcripts, the Actions readback, this instrument), so the sentence that counts the branch went stale while the PR
was still open. Rather than retype a newer guess, both sentences live here as templates: the same template produces
the pattern that finds the shipped text and the text that replaces it, so the two cannot drift apart. Spaces in the
pattern match any run of whitespace, which is what lets a re-wrapped paragraph still be found.

The tool refuses instead of writing when

* either template matches the ledger a number of times other than one,
* the product paths the row names are not exactly the footprint's non-`docs/` paths,
* the tree is dirty outside the ledger, or main is not carried into this head,
* the rewritten bytes would carry a bare LF, a lone CR, or a doubled carriage return.

`--check` prints the measured figures and writes nothing.
"""
import os
import re
import subprocess
import sys

LEDGER = "docs/audit/fix-log-scenario.md"
ROOT = os.path.abspath(".")
CHECK = "--check" in sys.argv
WIDTH = 118

S1 = ("**What moved.** {paths} files over the merge base `{mb}`, {ins} insertions and {dele} deletions, of which "
      "{prod} are product or test paths and {docs} are this file and the {bundles} evidence bundles:")
S2 = "The branch is {commits} commits over the merge base with main"
NAMED = ["apps/web/e2e/nav-flyout.test.mjs", "apps/web/e2e/preview-e2e.mjs", "apps/web/package.json"]
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
         10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen",
         17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty"}


def die(*why):
    raise SystemExit("ABORT " + " ".join(str(w) for w in why))


def sh(*args):
    r = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        die("git", " ".join(args), "->", (r.stderr or r.stdout).strip()[:160])
    return (r.stdout or "").strip()


def pattern(template, kinds):
    """One template, two uses: every `{token}` becomes a match of its kind, every space survives a rewrap."""
    out, i = [], 0
    for m in re.finditer(r"\{(\w+)\}", template):
        out.append(re.escape(template[i:m.start()]))
        out.append(kinds.get(m.group(1), r"\d+"))
        i = m.end()
    out.append(re.escape(template[i:]))
    return re.compile(r"\s+".join(r"\s+".join(part.split(" ")) for part in "".join(out).split("\n")))


def wrap(text):
    lines, cur = [], ""
    for w in text.split(" "):
        if cur and len(cur) + 1 + len(w) > WIDTH:
            lines.append(cur)
            cur = w
        else:
            cur = ("%s %s" % (cur, w)) if cur else w
    lines.append(cur)
    return "\n".join(lines)


def measure():
    mb = sh("merge-base", "HEAD", "origin/main")
    name_only = [l for l in sh("diff", "--name-only", mb, "HEAD").splitlines() if l.strip()]
    numstat = [l.split("\t") for l in sh("diff", "--numstat", mb, "HEAD").splitlines() if l.strip()]
    ins = sum(int(a) for a, _d, _p in numstat if a.isdigit())
    dele = sum(int(d) for _a, d, _p in numstat if d.isdigit())
    product = sorted(p for _a, _d, p in numstat if not p.startswith("docs/"))
    bundles = sorted({p.split("/")[3] for p in name_only if p.startswith("docs/workspace/evidence/")})
    return dict(mb=mb, paths=len(name_only), ins=ins, dele=dele, product=product, docs=len(name_only) - len(product),
                bundles=len(bundles), commits=int(sh("rev-list", "--count", "%s..HEAD" % mb)))


def main():
    if not os.path.isfile(os.path.join(ROOT, LEDGER)):
        die("run this from the repository root; %s is not here" % LEDGER)
    dirty = [l[3:] for l in sh("status", "--porcelain").splitlines() if l.strip()]
    # This instrument is itself untracked until the commit that carries it, so the unit's own folder is allowed;
    # anything outside it, or a modified tracked file other than the ledger, means the count would be a guess.
    stray = [d for d in dirty if d != LEDGER and not d.startswith("docs/workspace/evidence/sc35-flyout-retry-")]
    if stray:
        die("the working tree carries %d path(s) outside this unit: %s" % (len(stray), stray[:4]))
    if sh("rev-list", "--count", "HEAD..origin/main") != "0":
        die("main is not carried into this head, so a footprint count read here would not describe the merge")
    m = measure()
    if m["product"] != sorted(NAMED):
        die("the footprint's product paths are %s, not the three the row names" % m["product"])
    fills = dict(paths=str(m["paths"]), mb=m["mb"][:9], ins=str(m["ins"]), dele=str(m["dele"]),
                 prod=str(len(m["product"])), docs=str(m["docs"]), bundles=WORDS.get(m["bundles"], str(m["bundles"])),
                 commits=str(m["commits"]))
    kinds = dict(mb=r"[0-9a-f]{9}", bundles=r"(\d+|\w+)")
    raw = open(os.path.join(ROOT, LEDGER), "rb").read()
    if raw.count(b"\r\n") != raw.count(b"\n") or re.search(rb"\r(?!\n)", raw) or raw.count(b"\r\r\n"):
        die("the ledger is not CRLF-only before the edit, so this is the wrong instrument for it")
    text = raw.decode("utf-8").replace("\r\n", "\n")
    new = text
    for tpl in (S1, S2):
        pat = pattern(tpl, kinds)
        hit = pat.findall(new)
        if len(hit) != 1:
            die("the template %r matched %d times in the ledger, expected exactly one" % (tpl[:40], len(hit)))
        body = wrap(tpl.format(**fills))
        new = pat.sub(lambda _x, b=body: b.replace("\\", "\\\\"), new, count=1)
        if len(pat.findall(new)) != 1:
            die("the substituted text no longer matches its own pattern, so the next run would refuse")
    out = ("\r\n".join(new.split("\n")) + "\r\n").encode("utf-8")
    lone, bare, dbl = len(re.findall(rb"\r(?!\n)", out)), len(re.findall(rb"(?<!\r)\n", out)), out.count(b"\r\r\n")
    if lone or bare or dbl:
        die("the rewritten ledger would carry lone CR %d, bare LF %d, doubled CR %d" % (lone, bare, dbl))
    print("measured: paths %d, +%d/-%d, product %d, docs %d, bundles %d, commits %d, merge base %s"
          % (m["paths"], m["ins"], m["dele"], len(m["product"]), m["docs"], m["bundles"], m["commits"], m["mb"][:9]))
    print("sentence 1:", wrap(S1.format(**fills)).replace("\n", " / ")[:150])
    print("sentence 2:", S2.format(**fills))
    if CHECK:
        print("VERDICT: CHECK ONLY, LEDGER UNTOUCHED")
        return 0
    if out == raw:
        print("VERDICT: LEDGER ALREADY STATES THE MEASURED FIGURES")
        return 0
    open(os.path.join(ROOT, LEDGER), "wb").write(out)
    if open(os.path.join(ROOT, LEDGER), "rb").read() != out:
        die("read-back differs from what was written")
    print("wrote %s: bytes %d -> %d, CRLF %d, lone CR 0, bare LF 0, doubled CR 0"
          % (LEDGER, len(raw), len(out), out.count(b"\r\n")))
    print("VERDICT: LEDGER FIGURES REFRESHED FROM GIT")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    raise SystemExit(main())
