"""Renumber this unit's decision entry from D-724 to D-727 and give it the spine its comments cite.

main moved twice while this branch was in the witness queue, and PR #2842 booked `### D-724` for ADM-005's
CI-witness residual. The merge left one ledger with two D-724 entries, so `D-724` in this branch's code means
ADM-004p while the same string in `tests/test_project_website_booking.py` means ADM-005. The unlanded id moves:
this entry becomes D-727 (main's maximum is D-726 and neither open PR adds a register entry), and every comment
that points at it follows - 16 files, comment text only, no behaviour.

Two of those comments also cited the wrong clause, for a reason that is visible rather than arguable: the entry
shipped as prose, while `tests/test_adm004p_global_codes_wire.py:9-17` states its legs "in the order the decision
register states it" and six shipped comments cite them as `D-727 §N`. Adding the numbered spine makes the five
sections exist; `privilege_gates.py:893` (about which box answers per family) moves from §3 to §2 and
`test_adm004p_global_codes_wire.py:188` (about the row's own address) moves from §4 to §3, which is what those two
sentences actually rest on.

Two tracked files that contain the substring are deliberately untouched:
`docs/qa/tools/v26-help-parity-audit/logs/docrerun2-documents-binary-v26.server.log` matches inside a document id
(`DOC-V26-BAD-7245101`), and `docs/workspace/evidence/adm004o-.../fix_d723_landing.py` records that D-724 was the
next free id on 2026-12-25. Both are another unit's record of what was true then.
"""
import collections
import pathlib
import re
import sys
import textwrap

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")

MINE = [
    "apps/web/e2e/adm004p-global-activity-codes-v26.mjs",
    "apps/web/src/workspace-code-dictionary.test.ts",
    "apps/web/src/workspace-code-dictionary.ts",
    "apps/web/src/workspace-desktop-shell.ts",
    "apps/web/src/workspace-toolbar-registry.ts",
    "src/construction_pm/exchange_application.py",
    "src/construction_pm/http/project_lifecycle_routes.py",
    "src/construction_pm/p6_code_api.py",
    "src/construction_pm/p6_code_repository.py",
    "src/construction_pm/privilege_gates.py",
    "tests/test_adm004p_global_codes_wire.py",
    "tests/test_exchange_workbook.py",
    "tests/test_privilege_gates_v26.py",
    "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
    "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/insert_decision_entry.py",
    "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/book_matrix_row.py",
]

for rel in MINE:
    p = REPO / rel
    raw = p.read_bytes()
    n = raw.count(b"D-724")
    assert n > 0, rel
    p.write_bytes(raw.replace(b"D-724", b"D-727"))
    back = p.read_bytes()
    assert back.count(b"D-724") == 0 and back.count(b"D-727") == raw.count(b"D-727") + n, rel
    print(f"renamed {n:>2} in {rel}")

FIXES = [
    ("src/construction_pm/privilege_gates.py", "(D-727 §3)", "(D-727 §2)"),
    ("tests/test_adm004p_global_codes_wire.py", "the project that asked (D-727 §4)", "the project that asked (D-727 §3)"),
]
for rel, old, new in FIXES:
    p = REPO / rel
    t = p.read_bytes().decode("utf-8")
    assert t.count(old) == 1, (rel, t.count(old))
    p.write_bytes(t.replace(old, new).encode("utf-8"))
    print(f"re-pointed {rel}: {old} -> {new}")

REASONS_ITEMS = [
    "**§1 - the label was the whole of the tenancy.** A body that said `scope_kind: \"GLOBAL\"` was filed at the opened project's key, so the word described a row instead of addressing one, and `src/construction_pm/http/project_lifecycle_routes.py:11082` is the branch that ends it.",
    "**§2 - the route honours the tenancy for every family, and the box that answers is chosen per family.** `src/construction_pm/privilege_gates.py:807-816` diverts on what the record is rather than on the path it arrived through, so a Global *resource* code keeps its own page's box instead of being refused for an activity-code box its profile cannot hold, and a refusal that does name a box names one the operator can tick.",
    "**§3 - one tenant-wide row on a catalogue key, with no schema change.** The row is an ordinary row at an address nothing else can use: `__global_catalogue__` cannot collide with a project id, `p6_code_definition` is exactly the table it was, and the DTO reports that address as the row's own scope rather than echoing the project that asked (`src/construction_pm/p6_code_api.py:77-97`).",
    "**§4 - the two refusals that exist only because the tenancy does.** CROSS_SCOPE_ACCESS is proven by exempting the sentinel in its own check instead of trusting every caller of `_require_scope`, and `GLOBAL_CATALOGUE_REVISION_IMMUTABLE` is the other half (`src/construction_pm/p6_code_repository.py:48-63`).",
    "**§5 - the per-project ceiling counts what the project actually carries.** A tenant-wide code appears in the opened project's picker, so it is charged against G57535-02 p. 566's \"Maximum activity codes per project\", the bound stays the opened project's own (`src/construction_pm/p6_code_api.py:256-259`), and D-44's platform-owner exemption still applies to that number unchanged.",
]
_wrapped = [
    textwrap.fill(f"{i}. {t}", width=118, initial_indent="", subsequent_indent="   ")
    for i, t in enumerate(REASONS_ITEMS, 1)
]
REASONS = (
    "The five reasons, numbered because six shipped comments cite them as `D-727 §N` and the test module promises "
    "its legs arrive \"in the order the decision register states it\" (tests/test_adm004p_global_codes_wire.py:9-17):\n\n"
    + "\n".join(_wrapped)
    + "\n"
)

REG = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
raw = REG.read_bytes().decode("utf-8")
assert "\n" not in raw.replace("\r\n", ""), "expected a pure CRLF file"
lines = raw.split("\r\n")
start = next(i for i, l in enumerate(lines) if l.startswith("### D-724 — ADM-004p:"))
nxt = next(i for i in range(start, len(lines)) if lines[i] == "### D-725")
assert lines[nxt - 1] == "" and lines[nxt - 2] == "---", (lines[nxt - 1], lines[nxt - 2])
block = lines[start:nxt - 1]              # header through its closing `---`
block[0] = block[0].replace("### D-724 —", "### D-727 —")
anchor = next(i for i, l in enumerate(block) if l.startswith("is chosen from the record's own fields"))
assert block[anchor + 1] == "", block[anchor + 1]
block = block[: anchor + 2] + REASONS.rstrip("\n").split("\n") + [""] + block[anchor + 2:]
closing = block.index("---", 3)
assert closing == len(block) - 1, (closing, len(block))

rules = next(i for i, l in enumerate(lines) if l.startswith("## Rules this register keeps"))
assert lines[rules - 1] == "" and lines[rules - 2] == "---", (lines[rules - 1], lines[rules - 2])
out = lines[:start] + lines[nxt:rules] + block + [""] + lines[rules:]
REG.write_bytes("\r\n".join(out).encode("utf-8"))

back = REG.read_bytes().decode("utf-8")
assert "\n" not in back.replace("\r\n", ""), "mixed terminators written"
bl = back.split("\r\n")
ids = [(i + 1, l[4:9]) for i, l in enumerate(bl) if l.startswith("### D-7")]
dups = [k for k, v in collections.Counter(x[1] for x in ids).items() if v > 1]
nums = [int(n) for _, n in ids]
print("tail ids:", ids[-8:])
print("duplicates:", dups, "| last 12 ascending:", all(a < b for a, b in zip(nums[-12:], nums[-11:])))
print("file lines:", len(bl), "| D-727 at file line:", [i + 1 for i, l in enumerate(bl) if l.startswith("### D-727")])

cited = set()
for rel in MINE + ["docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"]:
    t = (REPO / rel).read_bytes().decode("utf-8", "replace")
    cited |= set(re.findall(r"D-727 §(\d)", t))
spine = set(re.findall(r"\*\*§(\d) - ", back))
print("cited sections:", sorted(cited), "| spine sections:", sorted(spine))
if cited - spine:
    sys.exit("a shipped comment cites a section the entry does not carry")
if dups:
    sys.exit("the register still carries a duplicate id")
sys.exit(0)
