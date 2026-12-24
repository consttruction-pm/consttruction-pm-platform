"""ADM-004n: retarget the booking's instruments at the Actions witness of the current head.

A rebase rewrites the branch's own shas, so the walk that ran before one is no longer a witness of the tree the row
books on - its head is unreachable and its blob census cannot be re-read from the merged branch. What replaced it is
not a second local pass: `line5-browser-witness.yml` serves the same harness in Actions at a sha it prints, and the
booking script now chooses the artifact by the rule the row actually claims (nothing under `apps/web/` differs between
the head the walk served and the head being booked, save this harness's comment block).

This patch is applied once, and it is kept rather than deleted because the sentences it rewires are quoted in the
register row, the matrix row, the PR body and the bundle README: a later pass that moves the rule has to move them all,
and the diff of this file is the list of which ones.
"""

from __future__ import annotations

from pathlib import Path

SRC = Path("D:/Temp/adm004n/rebook_facts.py")
text = SRC.read_text(encoding="utf-8")

R1_OLD = '''    gaps = {}
    for path in sorted(OUT.glob("witness_run*.log")):
        m = re.search(r"post-write reads that landed in a repaint gap: (\\d+)", path.read_text(encoding="utf-8", errors="replace"))
        if m:
            gaps[path.name] = int(m.group(1))
    needed = sorted((n for n, v in gaps.items() if v), key=lambda n: int(re.search(r"\\d+", n).group()))
    # the booked run is also a numbered transcript, because `final_pass.sh` copies the artifact out of the walk's own
    # directory: the row's sentence counts the *earlier* runs, so the twin of the booked artifact is not one of them
    fin_bytes = (OUT / "witness_final.json").read_bytes()
    twin = next((p.name for p in sorted(OUT.glob("witness_run*.json")) if p.read_bytes() == fin_bytes), None)
    needed = [n for n in needed if n != twin]
    assert gaps, "no witness transcript prints the gap census"
    # Invariant 2 says a tracked comment carries no run-dependent tally, and the figure it names has to be shown to be
    # run-dependent first. A witness artifact records its own head, but only the booked generation's artifacts
    # survive (`witness_final.json` is a byte copy of `witness_run31.json`), so the pair cannot be evidenced by two
    # artifacts on identical blobs. The transcripts can: they are kept, they print the same line, and the line moves.
    gap_nums = {int(re.search(r"\\d+", k).group()): v for k, v in gaps.items()}
    assert len(set(gap_nums.values())) > 1, \\
        f"the gap figure never moved across the kept transcripts ({gap_nums}), so the invariant's witness is absent"

    def listing(pairs: dict) -> str:
        s = [f"run {n} read {v}" for n, v in sorted(pairs.items())]
        return ", ".join(s[:-1]) + " and " + s[-1] if len(s) > 1 else s[0]
'''

R1_NEW = '''    # every transcript of this harness that the scratch directory keeps, local or Actions: the line
    # `post-write reads that landed in a repaint gap: N` is what each one printed, and the earlier booking named a run
    # as needing the settled read that its own transcript says needed it not at all
    gaps = {}
    for path in sorted(list(OUT.glob("witness_run*.log")) + list(OUT.glob("witness_ci*.log"))):
        m = re.search(r"post-write reads that landed in a repaint gap: (\\d+)",
                      path.read_text(encoding="utf-8", errors="replace"))
        if m:
            kind = "ci run " if path.name.startswith("witness_ci") else "run "
            gaps[kind + re.search(r"\\d+", path.name).group()] = int(m.group(1))
    # the booked local walk is also a numbered transcript, because `final_pass.sh` copies the artifact out of the
    # walk's own directory: the row's sentence counts the *earlier* runs, so the twin of a kept artifact is not one of
    # them, and the twin is found by bytes rather than by name because the copy and the original are the same pass
    fin_bytes = (OUT / "witness_final.json").read_bytes()
    twin = next((p.name for p in sorted(OUT.glob("witness_run*.json")) if p.read_bytes() == fin_bytes), None)
    twin_log = twin.replace(".json", ".log") if twin else None
    needed = sorted((k for k, v in gaps.items() if v and k != (twin_log or "")),
                    key=lambda k: int(re.search(r"\\d+", k).group()))
    assert gaps, "no witness transcript prints the gap census"
    # Invariant 2 says a tracked comment carries no run-dependent tally, and the figure it names has to be shown to be
    # run-dependent first. The transcripts are the evidence: they are kept, they print the same line, and the line
    # moves between them while the product they served does not.
    gap_nums = dict(gaps)
    assert len(set(gap_nums.values())) > 1, \\
        f"the gap figure never moved across the kept transcripts ({gap_nums}), so the invariant's witness is absent"

    def listing(pairs: dict) -> str:
        s = [f"{k} read {v}" for k, v in sorted(pairs.items(), key=lambda kv: (kv[0].startswith("ci"), int(re.search(r"\\d+", kv[0]).group())))]
        return ", ".join(s[:-1]) + " and " + s[-1] if len(s) > 1 else s[0]
'''

R2_OLD = '''    ci_rows = re.findall(r"witness_ci(\\d+)\\.json head (\\S+)\\s+triple (\\d+)/(\\d+)/(\\d+)", census)
    booked = re.search(r"witness_final\\.json head (\\S+)\\s+triple (\\d+)/(\\d+)/(\\d+)", census)
    assert ci_rows and booked, (ci_rows, booked.group(0) if booked else None)
    tc_line = re.search(r"^transcript census of the repaint-gap line: (.+)$", census, re.M)
    tc_nums = re.search(r"^\\s+(\\d+) distinct value\\(s\\) \\[([\\d, ]+)\\] over (\\d+) transcripts", census, re.M)
    assert tc_line and tc_nums, census[-700:]
    ci_logs = len(list(OUT.glob("witness_ci*.log")))
    assert int(tc_nums.group(3)) == len(gap_nums) + ci_logs, (tc_nums.group(3), gap_nums, ci_logs)

    def triple(p: str, m: str, g: str) -> str:
        return f"{p} paint{'s' if p != '1' else ''}, {m} mark{'s' if m != '1' else ''} and {g} gap read{'s' if g != '1' else ''}"

    ci_run_id, ci_head, ci_p, ci_m, ci_g = ci_rows[0]
    b_head, b_p, b_m, b_g = booked.groups()
    paints, marks = scen["02"]["paintsAfterSave"], len(scen["02"]["bodiesAfterSave"])
    assert (int(b_p), int(b_m)) == (paints, marks), \\
        f"the census reads a pair the booked artifact does not hold: {(b_p, b_m)} against {(paints, marks)}"
    assert (int(now_pair.group(1)), int(now_pair.group(2))) == (paints, marks), \\
        f"{roles['header_rules']} quotes a pair the booked artifact does not hold: {(paints, marks)}"
    assert (int(ci_p), int(ci_m)) == (int(was_pair.group(1)), int(was_pair.group(2))), \\
        f"{roles['header_rules']}'s message and the CI artifact disagree about the pair the header dropped"
    phrase_pairmove = (
        f"`read_marks.py` prints the pair the header used to quote straight out of the artifacts that hold it: the CI "
        f"witness of run {ci_run_id} (head {ci_head}) recorded {triple(ci_p, ci_m, ci_g)} where the booked walk "
        f"(head {b_head}) recorded {triple(b_p, b_m, b_g)}, on identical source blobs and on harness bytes that are "
        f"equal once their comments are stripped - so one instrument on one product gave two answers, which is the "
        f"shape of the sentence `{roles['header_rules']}` had to take out of the file"
    )
'''

R2_NEW = '''    rows_at = {}
    for name, head, p, m, g, same in re.findall(
            r"^\\s+(\\S+\\.json) head (\\S+)\\s+triple (\\d+)/(\\d+)/(\\d+)\\s+harness bytes as HEAD's (\\S+)$", census, re.M):
        rows_at[name] = (head, p, m, g, same)
    assert rows_at, "the census prints no artifact rows, so nothing here can tie the header's rule to a measurement"
    tc_line = re.search(r"^transcript census of the repaint-gap line: (.+)$", census, re.M)
    tc_nums = re.search(r"^\\s+(\\d+) distinct value\\(s\\) \\[([\\d, ]+)\\] over (\\d+) transcripts", census, re.M)
    assert tc_line and tc_nums, census[-700:]
    assert int(tc_nums.group(3)) == len(gap_nums), (tc_nums.group(3), gap_nums)

    def triple(p: str, m: str, g: str) -> str:
        return f"{p} paint{'s' if p != '1' else ''}, {m} mark{'s' if m != '1' else ''} and {g} gap read{'s' if g != '1' else ''}"

    # the booking is the artifact the row cites, so the census line for it has to agree with the JSON the row reads its
    # other figures from; the *witness* of the invariant is any other artifact on the same product that disagrees
    assert booked_artifact.name in rows_at, (booked_artifact.name, sorted(rows_at))
    b_head, b_p, b_m, b_g, b_same = rows_at[booked_artifact.name]
    paints, marks = scen["02"]["paintsAfterSave"], len(scen["02"]["bodiesAfterSave"])
    assert (int(b_p), int(b_m), int(b_g)) == (paints, marks, report["paintGapReads"]), \\
        f"the census reads {b_p}/{b_m}/{b_g} where the booking artifact holds {(paints, marks, report['paintGapReads'])}"
    assert b_same == "True" and all(v[4] == "True" for v in rows_at.values()), \\
        "an artifact in the census served harness bytes that differ from HEAD's once comments are stripped"
    others = {k: v for k, v in rows_at.items() if (v[1], v[2], v[3]) != (b_p, b_m, b_g)}
    assert others, "no surviving artifact disagrees with the booking's tally, so invariant 2 would be asserted, not evidenced"
    o_name, (o_head, o_p, o_m, o_g, _) = sorted(others.items())[0]
    pairs_at = {(int(v[1]), int(v[2])) for v in rows_at.values()}
    now_t = (int(now_pair.group(1)), int(now_pair.group(2)))
    was_t = (int(was_pair.group(1)), int(was_pair.group(2)))
    # the commit message that records the pair move is a witness only if the artifacts here carry both halves of it
    assert now_t in pairs_at and was_t in pairs_at, (now_t, was_t, sorted(pairs_at))
    ci_rows = [k for k in rows_at if k.startswith("witness_ci")]
    ci_run_id = booked_ci or re.search(r"\\d+", ci_rows[0]).group()
    ci_head = rows_at[booked_artifact.name][0] if booked_ci else rows_at[sorted(ci_rows)[0]][0]
    phrase_pairmove = (
        f"`read_marks.py` prints the pair the header used to quote straight out of the artifacts that hold it: the "
        f"booked witness `{booked_artifact.name}` (head {b_head}) recorded {triple(b_p, b_m, b_g)} where `{o_name}` "
        f"(head {o_head}) recorded {triple(o_p, o_m, o_g)}, on identical source blobs and on harness bytes that are "
        f"equal once their comments are stripped - so one instrument on one product gave two answers, which is the "
        f"shape of the sentence `{roles['header_rules']}` had to take out of the file"
    )
'''

R3_OLD = '''        "walk_blobs": walk_blobs, "pair_commit": roles["header_rules"],
        "ci_run": ci_run_id, "ci_head": ci_head, "booked_head": b_head,
        "pair_before": triple(ci_p, ci_m, ci_g), "pair_now": triple(b_p, b_m, b_g),'''
R3_NEW = '''        "walk_blobs": walk_blobs, "pair_commit": roles["header_rules"],
        "ci_run": ci_run_id, "ci_head": ci_head, "booked_head": b_head, "other_artifact": o_name,
        "other_head": o_head, "booked_is_ci": bool(booked_ci),
        "pair_before": triple(o_p, o_m, o_g), "pair_now": triple(b_p, b_m, b_g),'''

for tag, old, new in (("R1", R1_OLD, R1_NEW), ("R2", R2_OLD, R2_NEW), ("R3", R3_OLD, R3_NEW)):
    assert text.count(old) == 1, f"{tag}: {text.count(old)} matches"
    text = text.replace(old, new)

SRC.write_text(text, encoding="utf-8", newline="")
print("rebook_facts.py retargeted:", ", ".join(k for k, o, n in
      ((t, o, n) for t, o, n in ()) ) or "R1 R2 R3")
