# Line 4 evidence, rows 58-59 (2026-12-17)

Every artifact quoted by the three newest rows of [PRODUCTION_VERCEL.md](../../../PRODUCTION_VERCEL.md), plus the
instruments that wrote them. The rows are the narrative; this directory is the record they point at, so a
number published in the audit document can be checked against the file that produced it.

`MANIFEST.json` lists the set with a byte count and a sha256 for each file, the citation list read out of the
document itself, and the document blob the set was staged against. `sha256` is over the bytes git stores, so
`git show HEAD:docs/deploy/evidence/line4/2026-12-17/<name> | sha256sum` reproduces it on any platform; the
five files this host kept with CRLF are listed with both digests under `raw_sha256` and `normalised`.

| File | Role |
| --- | --- |
| `merge-2501-*.json`, `merge-2515-*.json`, `merge-2519-*.json`, `merge-carry-2521-*.json` | the merge gate: preconditions, controls, Actions census, merge reply |
| `merge-2515-1797506072.superseded-vacuous-control.json` | the same gate refusing a green PR on one vacuous control |
| `merge-carry-2521-*.superseded-*.json` | the two carry-gate runs discarded for defects in the instrument, not in the branch |
| `landing-proof-*.py`, `landing-proof-*.json` | squash-landing proof: tree equality, per-file blob identity, append-only |
| `post-landing-witness-*.py`, `post-landing-witness-*.json` | production witness: which build the alias serves, schema shape, `/login` bytes |
| `row58-serving-probe.py`, `row58-reseed-probe.py`, `row59-host-census-probe.py` | the hostname reads behind rows 58 and 59 |
| `append-row59.py` | writes row 59 from these artifacts and refuses if any figure cannot be loaded |
| `fill-pr-body-carry.py`, `pr-body-carry-2519.tmpl.md`, `pr-body-carry-2519.md` | the PR body as published and the template plus filler that projected every figure in it out of the files here |
| `pr-body-bytecheck-2515.py` | the cp1252 reader trap on the PR body |
| `poll-ci-*.py` | the GitHub Actions watcher that produced the census |

Two staging passes are recorded in `MANIFEST.json`. The block now kept under `revision_history` as pass 1 adds the
instruments of the #2519 cycle: `merge-2519.py` with its two censuses (the no-grant measurement run and the run
that merged), the census it delegates to (`census-2481.py` and its two JSON reads), `landing-proof-2519.py` and
`post-landing-witness-2519.py` each with the artifact that superseded their first version, `poll-ci-2519.py`, and
the two staging scripts. The block under `revision` is pass 2 and adds the #2521 carry cycle in the same shape -
`merge-carry-2521.py` with the accepted measurement and both discarded runs beside the censuses each of them
read, `landing-proof-carry-2521.py`, `post-landing-witness-carry-2521.py`, `poll-ci-carry-2521.py`, the body
filler with its template and published text, and `stage-evidence-carry-2521.py` itself. A file whose run was
replaced is kept under a `superseded-<reason>` name rather than deleted, so the reader sees the defect and the
fix; unlabeled authoring iterations are not published.

Read-only instruments: no production setting was altered and no DDL was issued to produce any file here. Each
script carries its own plant controls, so a reader can see that the instrument is able to say no.
