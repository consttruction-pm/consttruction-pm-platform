"""ADM-004n: carry the fifth witness and the rebase #16 transcript in the bundle.

Rebase #16 was forced by main taking #2773, whose four files under `src/construction_pm` (`administration_api.py`,
`administration_application.py`, `http/mcp_http_routes.py`, `oauth_authorization.py`) sit inside the read set this
served walk boots, and by the rebase rewriting `3b5596bc7` - the head run 51456460075 certified - out of the branch.
Either one alone voids the certificate, so a fifth Actions witness was dispatched at the rebased tip and booked.

The README interpolates the booked run, head and filenames from `rebook_facts.json`, so the only hand-written edits
are the shipped names, the witness count, and the rebase transcript bullet beside its two predecessors. The guard in
`sub` looks for the replacement first because two of these blocks end with the text they replace, and a patcher that
searches for its own old string after a successful edit applies it twice. Run 16 also re-took the static selector
audit, so `selectors_head16.log` joins the shipped transcripts and the archived copy of the old one gets a reason.

Applied by: `py -3 patch_bundle_r16.py`, before `bundle.py`."""

from pathlib import Path

P = Path("D:/Temp/adm004n/bundle.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str, probe: str | None = None) -> None:
    """Apply one edit to bundle.py, idempotently.

    `probe` is the token that says this edit is already in the file. It is needed whenever a later edit rewrites
    part of this one's replacement - the KEEP block here is touched three times over - because then the exact
    replacement text stops being present even though the edit landed, and a guard that only compares whole blocks
    would fall through to an old string that no longer exists.
    """
    global t
    if t.count(probe or new):
        print("already applied", tag)
        return
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


sub(
    r'''    "witness_ci51456460075.json", "witness_ci51456460075.log", "preview_ci51456460075.log", "rebase15.log",
    "legs_head.log", "fetch_ci.py", "rebook_facts.log",''',
    r'''    "witness_ci51456460075.json", "witness_ci51456460075.log", "preview_ci51456460075.log", "rebase15.log",
    # the witness rebase #16 forced: main took #2773, whose four files under src/construction_pm are code this walk
    # boots, and the rebase rewrote 3b5596bc7 - the head run 51456460075 served - out of the branch
    "witness_ci51466758584.json", "witness_ci51466758584.log", "preview_ci51466758584.log", "rebase16.log",
    "legs_head.log", "fetch_ci.py", "rebook_facts.log",''',
        "keep-run16-witnesses",
    r'"witness_ci51466758584.json"',
)

sub(
    r'''    "stamp_row.py", "resolve15.py", "resolve15_1.py",''',
    r'''    "stamp_row.py", "resolve15.py", "resolve15_1.py", "resolve16.py", "patch_bundle_r16.py",''',
        "keep-run16-instruments",
    r'"resolve16.py"',
)

sub(
    r'''    (r"(register_before_stamp|census_before_run15)\.tsv",''',
    r'''    (r"(register_before_stamp\d*|census_before_run15)\.tsv",''',
    "widen-register-snapshot-reason",
)

sub(
    r'''  says it served. Four such witnesses ship here, one per head this unit's booking moved across, with the preview''',
    r'''  says it served. Five such witnesses ship here, one per head this unit's booking moved across, with the preview''',
    "five-witnesses",
)

sub(
    r'''- `rebase15.log` is the same record for the rebase that moved the booking again: main took #2778 and #2780 while''',
    r'''- `rebase16.log` is the record of the rebase that moved it a third time, in two legs: main took #2773 and #2782
  first, then #2779 while the first leg replayed, so the branch was rebased twice before it was whole. Five stops
  collided in the e2e register and one in `scenario-register-row-sync.mjs`, where main's HS-014 harness list and this
  unit's entry met in one hunk; `resolve16.py` kept both, and `node --check` reads the result. This is the rebase
  that put `src/construction_pm` under the walk, which is why the booking sits on a fifth witness run.
- `rebase15.log` is the same record for the rebase that moved the booking again: main took #2778 and #2780 while''',
    "rebase16-bullet",
)

sub(
    r'''    "legs_head.log", "fetch_ci.py", "rebook_facts.log",''',
    r'''    # the selector audit re-taken on this tip, because the booked row now names the head each transcript measured
    "legs_head.log", "selectors_head16.log", "fetch_ci.py", "rebook_facts.log",''',
        "keep-selector-rerun",
    r'"selectors_head16.log", "fetch_ci.py"',
)

sub(
    r'''    (r"(legs|plants|selectors|typecheck|witness)_final_ae7d81b07\.log",''',
    r'''    (r"selectors_final_3cab9f6da\.log",
     "the selector audit as it stood on the checkout `legs_head.log` measured, which rebase #16 rewrote out of the "
     "branch: the row books `selectors_head16.log` instead, and `rebook_facts.py` reads both copies rather than "
     "trusting the filenames"),
    (r"(legs|plants|selectors|typecheck|witness)_final_ae7d81b07\.log",''',
    "reason-for-archived-selector-log",
)

sub(
    r'''    "stamp_row.py", "resolve15.py", "resolve15_1.py", "resolve16.py", "patch_bundle_r16.py",''',
    r'''    "stamp_row.py", "resolve15.py", "resolve15_1.py", "resolve16.py", "patch_bundle_r16.py", "patch_r16_facts.py",''',
        "keep-facts-patcher",
    r'"patch_r16_facts.py"',
)

sub(
    r'''    (r"(builder_final|header_walk|rebook_docs|verify_head_claims|verify_bundle)\.log",''',
    r'''    (r"drift_control-r1[45]\.log",
     "the drift census taken mid-booking, before the restamp it exists to check: `drift_control.log` is the "
     "measurement the row books, and it is the copy re-run against the committed tree"),
    (r"(builder_final|header_walk|rebook_docs|verify_head_claims|verify_bundle|stamp_row)\.log",''',
        "reason-for-run16-leftovers",
    r'|verify_bundle|stamp_row)\.log"',
)

for token in ('"witness_ci51466758584.json"', "- `rebase16.log` is", '"resolve16.py"', '"selectors_head16.log"',
              r"(legs|plants|selectors|typecheck|witness)_final_ae7d81b07\.log", r"selectors_final_3cab9f6da\.log",
              "Five such witnesses ship here", r"(register_before_stamp\d*|", '"patch_r16_facts.py"',
              r"drift_control-r1[45]\.log", "|verify_bundle|stamp_row"):
    assert t.count(token) == 1, (token, t.count(token))

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("bundle.py carries run 16's witness and its rebase transcript")
