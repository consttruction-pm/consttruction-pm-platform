# Line 4 evidence, rows 58-61 (2026-12-17)

Every artifact quoted by the four newest rows of [PRODUCTION_VERCEL.md](../../../PRODUCTION_VERCEL.md), plus the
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
| `merge-row60.py`, `merge-row60-*.json` | the row 60 cycle's gate: three runs, two of them discarded for defects named in the file name, plus the `--probe-secret` subcommand |
| `landing-proof-row60.py`, `post-landing-witness-row60.py`, `poll-ci-row60.py` | the same cycle's landing proof, production witness and Actions watcher, each beside its artifact |
| `secret-probe-row60-*.json` | the eleven credential-scanner cases, recorded as digests and hit lengths rather than as specimens |
| `fill-row60.py`, `row60.tmpl.md`, `fill-pr-body-row60.py`, `pr-body-row60.tmpl.md`, `pr-body-row60.md` | row 60 and the PR body as published, with the template each was projected from |
| `repair-regex-literals.py`, `patch-body-filler.py` | the two repairs the row 60 cycle needed: regex literals mangled by shell escaping, and the body filler's figure binding |
| `stage-evidence-row60.py` | the pass-3 stager, staged with the run whose totals it published |

Three staging passes are recorded in `MANIFEST.json`. The block now kept under `revision_history` as pass 1 adds the
instruments of the #2519 cycle: `merge-2519.py` with its two censuses (the no-grant measurement run and the run
that merged), the census it delegates to (`census-2481.py` and its two JSON reads), `landing-proof-2519.py` and
`post-landing-witness-2519.py` each with the artifact that superseded their first version, `poll-ci-2519.py`, and
the two staging scripts. The first history block is pass 2, which adds the #2521 carry cycle in the same shape -
`merge-carry-2521.py` with the accepted measurement and both discarded runs beside the censuses each of them
read, `landing-proof-carry-2521.py`, `post-landing-witness-carry-2521.py`, `poll-ci-carry-2521.py`, the body
filler with its template and published text, and `stage-evidence-carry-2521.py` itself. The block under `revision`
is pass 3 and adds the #2524 cycle: the gate with both discarded runs and the three census reads those runs used,
the landing proof beside the run whose benign plant used the wrong row separator, the production witness, the
watcher, both fillers with their templates and published texts, the two repair scripts, the secret-reader probe and
`stage-evidence-row60.py`. A file whose run was
replaced is kept under a `superseded-<reason>` name rather than deleted, so the reader sees the defect and the
fix; unlabeled authoring iterations are not published.

One consequence of staging an instrument: its own bytes feed the totals its row publishes. Pass 3 therefore froze
`stage-evidence-row60.py` before row 61 was written, and the row-61 filler reads the totals from a dry run of that
frozen file rather than from a transcription - the manifest lists 86 entries over 963,510 bytes, 22 of them from
this pass. That filler is authored on the branch and published by the next pass, which is why this bundle names no
instrument it does not carry: an earlier draft of this paragraph cited it by file name, and the row-61 gate reader
answered that a bare name is a bundle citation, so it has to resolve.

Read-only instruments: no production setting was altered and no DDL was issued to produce any file here. Each
script carries its own plant controls, so a reader can see that the instrument is able to say no.
