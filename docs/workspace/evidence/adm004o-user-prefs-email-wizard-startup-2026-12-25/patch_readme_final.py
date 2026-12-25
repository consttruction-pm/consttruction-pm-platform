"""Bring the bundle README's last ordinals in line with the measured merge count, and record the docs-only batch.

Two sentences still recited ordinals that were never measured: "carried main's twelfth move" (the head after the
eleventh merge is main's *next* move, `6ab00fa31`; the enumeration `git rev-list --first-parent --merges
2fe1a78e4..3f2b08212` = 11 says nothing about which main move it is) and "A tenth branch merge" (eleven were taken,
so the avoided one is the twelfth). The same class of error made D-723 say "nine merges" and the register then say
"Main's tenth move"; the register line is corrected to "Main's next move" in this same commit, so this file has to
agree with the passage it evidences.

Then the section appended at the end is the disclosure D-723's own booking needs: one register sentence changed
*while* the docs gate batch was running, so the log has to say which legs read which text. Every figure quoted comes
from `gates_docs_landing.log` and `gates_docs_final.log`, measured after this branch's commit `a126fbc66`.
"""
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
P = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/workspace/evidence/"
                 r"adm004o-user-prefs-email-wizard-startup-2026-12-25/README.md")

OLD = ("That last merge carried main's twelfth move rather than merging it, and the reason is measured: from the merge-base")
NEW = ("That last merge carried main's next move (`6ab00fa31`, CB-68f #2833) rather than merging it, and the reason is\n"
       "measured: from the merge-base")
OLD2 = "re-reads, and the Python collection the legs graded is byte-identical to the one that ships. A tenth branch merge\nwould have restarted the three-runner matrix only to re-measure unchanged blobs."
NEW2 = ("re-reads, and the Python collection the legs graded is byte-identical to the one that ships. A twelfth branch merge\n"
        "would have restarted the three-runner matrix only to re-measure unchanged blobs.")

SECTION = """
### The docs-only batch, and which legs read which wording

`gates_docs_landing.sh` is this paperwork's own gate: no `src/` or `apps/` path moves in it, so the code legs are not
re-bought; what runs instead is every instrument that reads a booked passage, the generated caches, and the
twelve-file pytest set whose guards parse the register's citations. Fifteen legs, all exit 0
(`gates_docs_landing.log`): census + `LINE5_CENSUS_CONTROL=1`, `build-help-coverage-matrix.mjs --check`,
`register-run-claims.mjs --check` and `--control`, `build-key-matrix.mjs --check`, row-sync dry over run 51713107562
then `git status --porcelain -- <register>` then `CB53_SYNC_CONTROL=1`, `make_bundle.py --check`,
`pin_cites.py` + `--selftest`, `pin_booked_cites.py` + `--selftest`, and last the twelve files under pytest —
`119 passed in 219.22s (0:03:39)`.

One register sentence changed while that batch was in flight. D-723's landing paragraph opened "Main's tenth move
(`6ab00fa31`, CB-68f #2833)" — the same ordinal-from-a-commit-message fault that had already made it say "nine
merges" — and it now opens "Main's next move". That is a single line of prose with no citation in it, so the code
cites, the corpus cites and the pytest guards are unaffected by it; but instrument immutability says a leg that read
a text other than the shipped one cannot be booked as reading the shipped one. So the register-reading legs were run
again against the final bytes, in `gates_docs_final.log`: `line5-closure-census` GREEN with the same
register=140 rows / verified=30 / partial=1 / zero-scenario=1 figures and `CONTROL PASS: all 7 planted
falsifications were refused`; row-sync dry printing `ROW adm004o-user-prefs-email-wizard-startup-v26 line=141
status=VERIFIED scenarios=6+0-6` followed by `PROPOSED only` and a clean `git status --porcelain -- <register>`,
then `CONTROL PASS: all 13 planted falsifications were refused`; `pin_cites` -> `PIN-CITES ok`, `pin_booked_cites`
-> `BOOKED-CITES ok`, and both `--selftest` legs (7 resolver cases + 5 primitive negatives; 4 locator + 4 check
plants). Nine legs therefore read the shipped wording; the six that read the pre-fix text —
`build-help-coverage-matrix.mjs --check`, `register-run-claims.mjs --check` and `--control`,
`build-key-matrix.mjs --check`, `make_bundle.py --check` and the twelve-file pytest — are unaffected by a sentence
that carries no citation, and `make_bundle.py --check` runs again on the tree this commit ships.
"""


def main() -> int:
    raw = P.read_bytes().decode("utf-8")
    lf = raw.count("\n")
    assert "\r\n" not in raw, "README carries CRLF; this patch assumes LF"
    for a in (OLD, OLD2):
        n = raw.count(a)
        if n != 1:
            print("REFUSE: anchor found %d times: %r" % (n, a[:60]))
            return 1
    out = raw.replace(OLD, NEW).replace(OLD2, NEW2)
    if "### The docs-only batch" not in out:
        anchor = "\n## Not claimed\n"
        if out.count(anchor) != 1:
            print("REFUSE: '## Not claimed' anchor found %d times" % out.count(anchor))
            return 1
        out = out.replace(anchor, SECTION.rstrip("\n") + "\n" + anchor)
    heads = re.findall(r"^#{1,3} ", out, re.M)
    P.write_bytes(out.encode("utf-8"))
    after = P.read_bytes()
    print("README %d -> %d bytes; newlines %d -> %d (all LF: %s); headings %d"
          % (len(raw), len(after), lf, after.count(b"\n"),
             after.count(b"\r\n") == 0, len(heads)))
    for a, tag in ((OLD, "twelfth-move"), (OLD2, "tenth-branch-merge")):
        if a in P.read_bytes().decode("utf-8"):
            print("REFUSE: %s survived" % tag)
            return 1
    print("ordinals corrected, docs-batch section appended")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
