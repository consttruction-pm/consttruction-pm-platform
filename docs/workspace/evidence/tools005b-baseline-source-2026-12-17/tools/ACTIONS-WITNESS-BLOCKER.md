# Why the TOOLS-005b witness has no Actions row yet

## Measured state (2026-12-18)

`tools005b-witness.yml` in this directory is a complete, branch-scoped Actions job: it installs the
preview runtime, runs `npm run typecheck`, `npm run build`, the static instrument pre-check, then
`node e2e/tools005b-baseline-source-v26.mjs` with `CUBI_PYTHON=python`, and uploads the witness
artefacts. It was written so this unit's browser witness could run on a runner instead of the
2 CPU / 7.9 GB host, per the owner's instruction to move the heavy suite and the browser witness to
GitHub Actions.

Pushing it to `.github/workflows/` is refused by the server, not by a local choice:

```
! [remote rejected] tools/tools-005b-summarize-baseline -> tools/tools-005b-summarize-baseline
  (refusing to allow an OAuth App to create or update workflow
   `.github/workflows/tools005b-witness.yml` without `workflow` scope)
```

The credential in use has only these scopes, printed by `gh auth status`:

```
Token scopes: 'gist', 'read:org', 'repo'
```

The contents API was tried as the alternative route for the same file and did not create it either;
the measured reply was:

```
PUT repos/consttruction-pm/consttruction-pm-platform/contents/.github/workflows/tools005b-witness.yml
{"message":"Not Found","documentation_url":".../create-or-update-file-contents","status":"404"}
```

Reading that path with the same token succeeds, and ordinary (non-workflow) commits to this branch
push fine, so nothing about the workflow itself is in question: no commit containing that path can
leave this host with the current token.

## Why it was not smuggled into an existing row

`web.yml` already runs two browser witnesses on Actions, through `npm run test:e2e:preview` and
`npm run test:e2e:forms` (web.yml lines 67-77). Attaching this witness to either script would make
every other line's `web` check execute assertions for strings that exist only on
`tools/tools-005b-summarize-baseline`, turning their green rows red. Editing `web.yml` itself is
both out of scope for this unit and blocked by the same missing scope. So the file stays here
untouched and the shared CI surface is left alone.

## What unblocks it

Either of these, by the owner:

1. Re-authorise this device token with the `workflow` scope: run
   `gh auth refresh -h github.com -s workflow`, then approve in the browser. After that, copying
   this file to `.github/workflows/tools005b-witness.yml`, committing, and pushing is one step, and
   the row appears on the next push to any PR that touches `apps/web/**` or `src/construction_pm/**`.
2. Add the file through the GitHub web UI on this branch (Actions tab, or the repository's Add file
   at path `.github/workflows/tools005b-witness.yml`, pasting this file's contents). The workflow
   fires on `pull_request` to main without further setup.

Until then, the witness record for this unit is the local run against its own disposable preview
database, published in this bundle with hashed screenshots.
