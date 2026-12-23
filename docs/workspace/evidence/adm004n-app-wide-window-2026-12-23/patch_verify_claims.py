"""ADM-004n: make verify_head_claims.py ask each booked place for the citation that place actually carries.

Written before the first head it pinned survived a rebase, the loop demanded all three product blobs *and* the walked
head from each of the matrix row, the register row and the D-721/D-722 entries. Two of those demands are wrong on
purpose: the decision entries cite transcripts in the bundle rather than a head sha, because a sha they named once
(`fb264fcfc`) stopped existing when the branch was rebased, and the register row keeps the blob identities in the
matrix row where the "source blobs as this head carries them" sentence lives. What every booked place has to carry is
a citation that outlives a rebase, so the instrument now asks for the booked head and the booked witness where the row
quotes them, holds the matrix row to the three blob ids, and keeps the two assertions that do the real work unchanged:
each quoted blob equals HEAD's *and* the booked walk's, and every nine-hex commit token all three places print is an
ancestor of the head the PR merges.

Applied by: `py -3 patch_verify_claims.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/verify_head_claims.py")
t = P.read_text(encoding="utf-8")

OLD = (
    "    for name, body in docs:\n"
    "        for label, sha in quoted.items():\n"
    '            if f"{label} ${sha}" in body or f"{label}: {sha}" in body or sha in body:\n'
    "                continue\n"
    "            # the row abbreviates some hashes to nine characters, so accept the prefix it prints\n"
    '            assert sha[:9] in body, (name, label, sha[:9])\n'
    '        assert walked[:9] in body or walked in body, (name, "walked head not named")\n'
    '        print(f"  {name}: three source hashes and the walked head all present")\n'
)
NEW = (
    "    # each booked place carries the citation its own prose makes: the matrix row quotes the three product\n"
    "    # blobs beside the sentence that claims them, the register row names the head and the witness it books, and\n"
    "    # the decision entries name bundle transcripts only - a head sha there is what a rebase rewrites out, which\n"
    "    # is the mistake `fb264fcfc` recorded once already.\n"
    "    NEEDS = {\n"
    '        "v26-window-traceability-and-acceptance-matrix.md": list(quoted) + ["head", "witness", "run"],\n'
    '        "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv": ["head", "witness", "run"],\n'
    '        "CUBI_V26_HELP_DECISION_REGISTER.md": ["bundle"],\n'
    "    }\n"
    "    witness = json.loads((OUT / 'rebook_facts.json').read_text(encoding='utf-8'))\n"
    "    for name, body in docs:\n"
    "        for want in NEEDS[name]:\n"
    "            if want == \"head\":\n"
    '                assert walked[:9] in body or walked in body, (name, "walked head not named")\n'
    "            elif want == \"witness\":\n"
    '                assert witness["booked_log"] in body, (name, witness["booked_log"])\n'
    "            elif want == \"run\":\n"
    '                assert witness.get("booked_ci", witness["ci_run"]) in body, (name, "run not named")\n'
    "            elif want == \"bundle\":\n"
    "                hits = re.findall(r\"[\\w-]+\\.log\", body)\n"
    "                assert hits, (name, \"no transcript cited\")\n"
    "                assert not re.search(r\"\\b\" + walked[:9] + r\"\\b\", body), \\\n"
    '                    (name, "the decision entries quote a head a rebase can rewrite")\n'
    "            else:\n"
    "                sha = quoted[want]\n"
    '                if f"{want} ${sha}" in body or f"{want}: {sha}" in body or sha in body:\n'
    "                    continue\n"
    "                # the row abbreviates some hashes to nine characters, so accept the prefix it prints\n"
    '                assert sha[:9] in body, (name, want, sha[:9])\n'
    "                assert git(\"rev-parse\", f\"{walked}:apps/web/src/{want}\")[:9] == sha[:9], (name, want)\n"
    "        print(f\"  {name}: carries {', '.join(NEEDS[name])} \"\n"
    '              + (f"({len(hits)} transcripts)" if NEEDS[name] == ["bundle"] else "") + " and nothing a rebase moved")\n'
)
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("verify_head_claims.py asks per booked place")
