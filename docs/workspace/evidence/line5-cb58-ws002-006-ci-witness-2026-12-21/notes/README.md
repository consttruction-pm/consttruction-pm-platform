# Why the witness workflow still needs this note applied

`witness-workflow-note5.patch` adds review note 5 to `.github/workflows/line5-browser-witness.yml`. The note belongs
in that file, next to notes 1-4, because it is a rule about how dispatches of this workflow must be issued.

This line cannot push it. `gh auth status` on this workstation reports the active token as a `gho_…` OAuth token with
scopes `'gist', 'read:org', 'repo'` — no `workflow` — and GitHub rejects the push outright:

    ! [remote rejected] HEAD -> line5/cb58b-reachability-addendum
      (refusing to allow an OAuth App to create or update workflow
       `.github/workflows/line5-browser-witness.yml` without `workflow` scope)

The file therefore stays byte-identical to main in this PR, and the measured facts the note records are written in two
pushable places instead: the closure document (`docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md`, "Dispatch
seriality…") and this patch, which anyone holding a token with the `workflow` scope can apply with

    git apply docs/workspace/evidence/line5-cb58-ws002-006-ci-witness-2026-12-21/notes/witness-workflow-note5.patch

Applying it changes only comments: no trigger, input, step, threshold or job in the workflow is touched, and the patch
adds thirteen comment lines after note 4.
