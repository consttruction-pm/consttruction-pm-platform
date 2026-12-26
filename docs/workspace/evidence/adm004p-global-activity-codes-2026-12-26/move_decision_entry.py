"""Second leg of the renumber: move ADM-004p's entry to D-727, after D-726, with the numbered spine it lacks.

The first script (D:/Temp/adm004p-renumber-d727.py) renamed the 36 `D-724` citations across 16 files and re-pointed
the two comments that named the wrong clause; it stopped before the register because it compared a header line for
equality against a prefix. Nothing in that file is redone here - this one only edits
docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md, which still carries the entry under the taken id.

The register is pure CRLF and its entries are separated by a `---` rule and a blank line, and the file ends with a
"## Rules this register keeps" section rather than an entry, so the block is cut from its own header to its own
rule and re-inserted after D-726's rule, immediately before that section. Ids stay strictly ascending in the D-7xx
region, and the spine's §1-§5 must cover every section number the shipped comments cite - checked, not assumed.
"""
import collections
import pathlib
import re
import sys
import textwrap

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REG = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"

REASONS_ITEMS = [
    "**§1 - the label was the whole of the tenancy.** A body that said `scope_kind: \"GLOBAL\"` was filed at the opened project's key, so the word described a row instead of addressing one, and `src/construction_pm/http/project_lifecycle_routes.py:11082` is the branch that ends it.",
    "**§2 - the route honours the tenancy for every family, and the box that answers is chosen per family.** `src/construction_pm/privilege_gates.py:807-816` diverts on what the record is rather than on the path it arrived through, so a Global *resource* code keeps its own page's box instead of being refused for an activity-code box its profile cannot hold, and a refusal that does name a box names one the operator can tick.",
    "**§3 - one tenant-wide row on a catalogue key, with no schema change.** The row is an ordinary row at an address nothing else can use: `__global_catalogue__` cannot collide with a project id, `p6_code_definition` is exactly the table it was, and the DTO reports that address as the row's own scope rather than echoing the project that asked (`src/construction_pm/p6_code_api.py:77-97`).",
    "**§4 - the two refusals that exist only because the tenancy does.** CROSS_SCOPE_ACCESS is proven by exempting the sentinel in its own check instead of trusting every caller of `_require_scope`, and `GLOBAL_CATALOGUE_REVISION_IMMUTABLE` is the other half (`src/construction_pm/p6_code_repository.py:48-63`).",
    "**§5 - the per-project ceiling counts what the project actually carries.** A tenant-wide code appears in the opened project's picker, so it is charged against G57535-02 p. 566's \"Maximum activity codes per project\", the bound stays the opened project's own (`src/construction_pm/p6_code_api.py:256-259`), and D-44's platform-owner exemption still applies to that number unchanged.",
]
REASONS = [
    "The five reasons, numbered because six shipped comments cite them as `D-727 §N` and the test module promises its legs arrive",
    "\"in the order the decision register states it\" (tests/test_adm004p_global_codes_wire.py:9-17):",
    "",
] + [
    textwrap.fill(f"{i}. {t}", width=118, subsequent_indent="   ")
    for i, t in enumerate(REASONS_ITEMS, 1)
]

raw = REG.read_bytes().decode("utf-8")
assert "\n" not in raw.replace("\r\n", ""), "expected a pure CRLF file"
lines = raw.split("\r\n")

if any(l.startswith("### D-727") for l in lines):
    sys.exit("the move already happened")
start = next(i for i, l in enumerate(lines) if l.startswith("### D-724 — ADM-004p:"))
nxt = next(i for i in range(start, len(lines)) if lines[i].startswith("### D-725 "))
assert lines[nxt - 1] == "" and lines[nxt - 2] == "---", (lines[nxt - 1], lines[nxt - 2])
block = lines[start:nxt - 1]
block[0] = block[0].replace("### D-724 —", "### D-727 —")
anchor = next(i for i, l in enumerate(block) if l.startswith("is chosen from the record's own fields"))
assert block[anchor + 1] == "" and block[-1] == "---", (block[anchor + 1], block[-1])
block = block[: anchor + 2] + REASONS + [""] + block[anchor + 2:]
assert block[-1] == "---" and sum(1 for l in block if l == "---") == 1

rules = next(i for i, l in enumerate(lines) if l.startswith("## Rules this register keeps"))
assert lines[rules - 1] == "" and lines[rules - 2] == "---", (lines[rules - 1], lines[rules - 2])
out = lines[:start] + lines[nxt:rules] + block + [""] + lines[rules:]
REG.write_bytes("\r\n".join(out).encode("utf-8"))

back = REG.read_bytes().decode("utf-8")
assert "\n" not in back.replace("\r\n", ""), "mixed terminators written"
bl = back.split("\r\n")
ids = [(i + 1, l[4:9]) for i, l in enumerate(bl) if l.startswith("### D-7")]
nums = [int(n) for _, n in ids]
dups = [k for k, v in collections.Counter(x[1] for x in ids).items() if v > 1]
print("tail ids:", ids[-7:])
print("duplicates:", dups, "| ascending:", all(a < b for a, b in zip(nums, nums[1:])))
print("file lines:", len(bl), "| D-727 at file line:", [i + 1 for i, l in enumerate(bl) if l.startswith("### D-727")])

cited = set()
for p in REPO.rglob("*"):
    if not p.is_file() or p.suffix not in (".py", ".mjs", ".ts", ".md"):
        continue
    if "node_modules" in p.parts or ".git" in p.parts:
        continue
    cited |= set(re.findall(r"D-727 §(\d)", p.read_bytes().decode("utf-8", "replace")))
spine = set(re.findall(r"\*\*§(\d) - ", back))
print("cited sections:", sorted(cited), "| spine sections:", sorted(spine))
if cited - spine:
    sys.exit("a shipped comment cites a section the entry does not carry")
if dups:
    sys.exit("the register still carries a duplicate id")
sys.exit(0)
