Row 59 asked which of the three documented hostnames serves main. This row asks what a landing costs when it
changes no code, no document and no setting - and answers it with the #2521 cycle, which merged at 18:21:42Z,
got its own production build 5.920 s later, and moved the alias onto the landing commit itself. The audit
document gains row 60 for that, and this PR carries the instruments and witnesses of the cycle it describes.

## Scope

Line 4 only, and inside line 4 only two places: this document and the evidence directory. The diff against main `57e6c8104` is 19 paths - 16 new files under `docs/deploy/evidence/line4/2026-12-17/`, the extended `MANIFEST.json` and `README.md` there, and `docs/deploy/PRODUCTION_VERCEL.md` gaining row 60. `src/construction_pm/deployment/*` and `production_runtime.py` are untouched; main's two newest commits touch nothing under `docs/deploy/` - the path census just below checks it - so this branch lands on main's `57e6c8104` with nothing to reconcile. Every instrument is read-only: GitHub REST, the `vercel` CLI with the host's own credentials, and local git. No production setting was altered, no DDL was issued, and no `.env` file was opened to produce any byte in this PR.

## What this carries

The second staging block, published in the manifest's `revision` field with the first block preserved under `revision_history`: 16 files, 172,264 bytes at their stored digests, taking the set to 64 entries over 715,226 bytes. It is the #2521 carry cycle's own record - `merge-carry-2521.py` with the accepted measurement `merge-carry-2521-1797531072.json` and the two runs it replaced (`merge-carry-2521-1797528340.superseded-pre-merge-head-and-unretried-body-read.json`, `merge-carry-2521-1797530334.superseded-git-fetch-flap.json`), the three census reads those runs opened, `landing-proof-carry-2521.py` and its artifact, `post-landing-witness-carry-2521.py` and its artifact, `poll-ci-carry-2521.py`, the PR-body filler `fill-pr-body-carry.py` with the template and the published text it projected, and `stage-evidence-carry-2521.py` itself. Row 60 cites 7 artifacts by bare file name; the stager resolves each of those against this directory and refuses if one is absent, and the list is stored in the manifest as `row60_citations`.

## Verification chain for the numbers in row 60

Every figure in the new row is read out of a file in this directory, so the chain below is the chain a reader
re-derives.

- Gate `merge-carry-2521-1797531072.json`: 37 preconditions and 25 controls all true, head `292994089`, census 66 steps over 7 Actions rows read at 2026-12-17T18:11:20Z, no row in progress, no payment annotation, merge reply `d024bfad2587b7d0baae1e7c44b2f1f69c5127b0` with `merged: true`. Two earlier runs of the same gate are published with their reasons: one pinned a head from before main moved, one failed only on a dropped `git fetch`, which is why the fetch step now retries and records its try count (`1` try in the accepted run).
- Landing proof `landing-proof-carry-2521-1797531908.json`: verdict `pass`, 25 gating verdicts and 21 controls, 0 drift items, one parent `4f632c80d`, landed tree `3ffefa6570` equal to the `merge-tree` prediction, 17 landed paths all under the evidence directory, every landed blob surviving the squash byte for byte, `receiving_tip_is_landing` true.
- Production witness `post-landing-witness-carry-2521-1797531923.json`: pass, 19 gating verdicts, 2 drift items, 23 controls. Build `dpl_9mAh7q8bB8Cz4BiQjLT9zexCYmWC` created `5.920` s after the squash and READY 67.7 s of build work later; the alias resolved on try 1 to commit `d024bfad2` - the landing itself, `commits_between_served_and_main` 0. `GET /login` answered edge MISS with `age: 0` 188.9 s after READY and HIT 20 s later on the same object, body `d9c226465e6e` equal to `apps/web/login.html` on main (`87aaf6b8494c`). `/api/health/ready` served version 57, 160 tables, `current_hash d5b70e8416cb1233`, field for field the baseline in `post-landing-witness-2519-1797526644.json`.
- Manifest re-derivation: the witness recomputed every digest in `MANIFEST.json` over the bytes git stores at `d024bfad2` and found 48 entries with 0 mismatches across the 50 files then in the directory.
- The document this PR changes: blob `2e8e48e5e0` -> `8d45709e28`, 6,183 -> 6,299 LF lines, 537,098 -> 546,647 bytes, 59 -> 60 `## ` rows, 104 non-blank lines added, 0 CR bytes, and main's text present unchanged and in order in front of the new row.

## Secret scan over the bytes this PR adds

16 files, 172,264 bytes at the bytes git stores at `fdd7f23a1`: 0 hits. The scanner is value-shaped - a bare `-----BEGIN` does not fire, so a source file that names the pattern is not a leak - and it carries its own negative control: 1 hit on a planted OpenSSH key header, 1 on a planted `ghp_` token, 0 on a header prefix with no key type, and 0 hits on this script's own text. This PR's merge gate runs the same scan again over the directory, and that gate artifact travels with the next unit, as this pass carries the #2521 cycle's.

## Boundaries

Read-only throughout: the witness performed 0 host-path writes (`writes_performed` is the empty list in `post-landing-witness-carry-2521-1797531923.json`), two `vercel` CLI reads, and local git reads. The alias claim in row 60 is bounded the way the instrument bounds it - the alias follows main, so serving the landing commit exactly is a property of the 261-second quiet window between the merge and the alias read, not of the pipeline, and the witness keeps both pointer comparisons out of gating for that reason. `vercel inspect`'s hostname-to-deployment mapping is still untrustworthy (row 59), so every identity claim rests on the HTTP reads and the `vercel ls` commit column. This PR's own green gate is the head's Actions census at merge time; no production setting, no other line's unit, branch or file was touched.
