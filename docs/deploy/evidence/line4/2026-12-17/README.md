# Line 4 evidence, rows 58-62 (2026-12-17)

Every artifact quoted by the five newest rows of [PRODUCTION_VERCEL.md](../../../PRODUCTION_VERCEL.md), plus the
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
| `merge-row61.py`, `merge-row61-*.json` | the row 61 cycle's gate: four runs, the accepted one and three published with their reasons in the file name, each beside the census it read |
| `landing-proof-row61.py`, `post-landing-witness-row61.py`, `patch-landing-61.py`, `patch-witness-61.py` | the #2526 landing proof and production witness, with the two counted-replacement scripts that cloned them from the row 60 pair |
| `poll-ci-row61.py`, `poll-row61-*.log` | the Actions watcher and the three logs it left for the heads the gate measured |
| `fill-row61.py`, `row61.tmpl.md`, `fill-pr-body-row61.py`, `pr-body-row61.tmpl.md`, `pr-body-row61.md` | row 61 and its PR body as published, with the template each was projected from |
| `stage-evidence-row61.py` | the pass-4 stager, staged with the totals it froze |
| `alias-map-row62.py`, `alias-map-row62-*.json` | the six-hostname survey behind row 62, with the run superseded when the digest locator and two verdicts were added |
| `fill-row62.py`, `row62.tmpl.md` | row 62 and the template it was projected from |

Four staging passes are recorded in `MANIFEST.json`. The block now kept under `revision_history` as pass 1 adds the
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
`stage-evidence-row60.py`. The block under `revision` now is pass 4, which adds the #2526 cycle and the survey that
row 62 rests on: the gate with its three superseded runs, the four census reads those runs opened, the landing proof
and the production witness with their artifacts, the secret probe, the watcher with its three logs, the row-61 filler
and body filler with their templates and published text, the two patch scripts, this stager itself, and the alias-map
survey with both its runs and its composer. A file whose run was
replaced is kept under a `superseded-<reason>` name rather than deleted, so the reader sees the defect and the
fix; unlabeled authoring iterations are not published.

One consequence of staging an instrument: its own bytes feed the totals its row publishes. Pass 3 therefore froze
`stage-evidence-row60.py` before row 61 was written, and the row-61 filler reads the totals from a dry run of that
frozen file rather than from a transcription - the manifest lists 86 entries over 963,510 bytes, 22 of them from
this pass. That filler is authored on the branch and published by the next pass, which is why this bundle names no
instrument it does not carry: an earlier draft of this paragraph cited it by file name, and the row-61 gate reader
answered that a bare name is a bundle citation, so it has to resolve. Pass 4 repeats the arrangement in the other
direction: `stage-evidence-row61.py` was frozen before row 62 was composed, and `fill-row62.py` takes its manifest
figures from a dry run of that frozen file rather than from a transcription - 117 entries over 1,368,689 bytes, 31 of
them added by this pass - so the totals in the row and the totals in the manifest can only disagree if a staged file
is edited afterwards.

Read-only instruments: no production setting was altered and no DDL was issued to produce any file here. Each
script carries its own plant controls, so a reader can see that the instrument is able to say no.
