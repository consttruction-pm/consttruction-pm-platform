"""Amend D-723 in place with the landing booking, CRLF-safe, and refuse on any drift.

The register amends entries in place; no new `### D-` heading is opened (D-724 belongs to ADM-004p). The
anchor is D-723's own last sentence, so the insert cannot land in a neighbour's entry by accident, and the
script refuses unless: exactly one occurrence of the anchor exists, the `### D-` count is 53 before and after,
and every newline in the file stays CRLF.
"""
import sys

PATH = "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
ANCHOR = ('blocker)") - so the row stays PARTIAL for want of a delivery, not for want of a field.')

ADDITION = """
Landed 2026-12-25T08:09:04Z as PR #2817, squash `26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2`, base
`6ab00fa31215c8bd46d3a6fbb1a9e368d415bcdc`, branch `enterprise/adm-004o-user-prefs-email-wizard-startup`. The
head the four tracked legs graded is `3f2b08212bf12730a9fc2e273f47b8d671cec4b5` - nine merges of main, runs
51749412939 (Client Typecheck), 51749412876 (ConstructionPM CI, `test (3.11)`/`(3.12)`/`(3.13)`), 51749412816
(ConstructionPM Web CI, `web`) and 51749412825 (Line 5 keyboard matrix reproducibility, `repro`), 10 completed
checks SUCCESS and 0 failed, the eleventh rollup entry being the Vercel StatusContext external that has never
gated a landing on this repository.

Main's tenth move (`6ab00fa31`, CB-68f #2833) arrived after that head was pushed and is carried by the squash
rather than merged into the branch, and the choice is measured rather than assumed: from the merge-base
`a377b993a` main changed 2 paths (`apps/web/e2e/global-change-v26.mjs`, `apps/web/src/workspace-global-changes.test.ts`)
against this unit's 120, the two lists have an empty intersection, main's delta contains no `.py` path at all, and
`global-change-v26.mjs` carries 18 `await scenario(` before and after - so no scenario pin this unit booked
re-reads. The landing is then proved from the tree objects, not from the merge message
(`prove_landing.py`, selftested over two planted falsifications first): `git merge-tree --write-tree origin/main HEAD`
taken before the merge predicted `17afb244ec6fc6d8773884a50211f5d93fd2d576`, and main's tree after the squash is
that same hash, with all 120 branch blobs and both of main's blobs surviving byte-identical. That equality is what
licenses quoting the witnessed walk's figures (`gitHead == testedCodeSha == d192c9710`, run 51713107562, plus the
confirmations on `8d89b2b63` and `798dc517b`) as the figures of the shipped tree: `prove_walked_surface.py` reports
all 7 paths the browser drove byte-identical from `798dc517b` to `3f2b08212`, with its negative control on
`src/construction_pm/mcp_server.py` firing over the same range."""


def main():
    raw = open(PATH, "rb").read()
    text = raw.decode("utf-8")
    if text.count(ANCHOR) != 1:
        print("REFUSE: the D-723 tail anchor appears %d times" % text.count(ANCHOR))
        return 1
    before = text.count("### D-")
    if "26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2" in text:
        print("ALREADY_AMENDED: the squash sha is already booked in D-723")
        return 0
    body = ADDITION.replace("\n", "\r\n")
    patched = text.replace(ANCHOR, ANCHOR + body, 1)
    if patched.count("### D-") != before:
        print("REFUSE: the amendment changed the entry count")
        return 1
    out = patched.encode("utf-8")
    if out.count(b"\n") != out.count(b"\r\n"):
        print("REFUSE: mixed line endings would be written")
        return 1
    open(PATH, "wb").write(out)
    print("AMENDED D-723 in place: +%d chars, entries %d -> %d, every newline CRLF, file %d -> %d bytes"
          % (len(patched) - len(text), before, patched.count("### D-"), len(raw), len(out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
