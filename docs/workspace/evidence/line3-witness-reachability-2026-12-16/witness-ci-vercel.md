# Server checks for `36fbb6edb`, and why two Vercel contexts are red

`witness-ci.txt` is the verbatim output of the watcher that polled PR #2498's checks on its exact head,
`36fbb6edbfa4f71276637bfc05eb1a3cd54bef6b`. It is raw tool output, so it carries the en dash (U+2013)
that GitHub puts inside the Vercel context names; nothing was edited after the run.

## The merge gate

All seven Actions legs are `success` on that head: `test (3.11)`, `test (3.12)`, `test (3.13)`,
`typecheck (apps/client-sync)`, `typecheck (apps/desktop)`, `typecheck (apps/mobile)`,
`typecheck (apps/web)`. `Vercel Preview Comments` is `success`. The combined Actions verdict is green
(`ACTIONS=GREEN elapsed=445s`), and `main` has no branch protection, so no required check is red.

## The two red contexts

`Vercel - consttruction-pm-platform-public` and `Vercel - consttruction-pm-platform-web` report
`Deployment failed.` with `target_url = null`. They are commit statuses posted by the Vercel GitHub App,
not check-runs, and they describe two projects of the Vercel account `foroughichamshir-7811`
(`vercel whoami`), while the passing `Vercel - cubi-web-preview` status points at a project of a
different Vercel account (`https://vercel.com/hasan-28ad/cubi-web-preview/Aceri4uy9vXL1NDgEGWuP7g8HCtB`).

What was measured, in order:

1. `vercel ls consttruction-pm-platform-web` and `vercel ls consttruction-pm-platform-public` list their
   newest deployments as 37 and 40 days old, both `Ready`. No deployment object from today exists in
   either project, which is why the status has no target URL: the attempt failed before a deployment was
   created, so there is no build log of mine to read.
2. `vercel project inspect` shows both projects are linked to `consttruction-pm/consttruction-pm-platform`
   (GitHub), production branch `main`, so the linkage name is correct and the repo was not renamed under
   them. The repository owner type is `Organization` (`gh api repos/consttruction-pm/consttruction-pm-platform
   --jq .owner.type`), and the repository is private.
3. Those two contexts do not appear at all on `origin/main` `59a3d1a29`, on the two previously landed
   docs heads `98d224a50` and `f30c00432`, or on the local heads of the two preceding line-3 docs branches
   (`995c37a6b`, `6fddf01a1`): all of them read `combined=success` with only
   `Vercel - cubi-web-preview=success`. So the red is not a property of a docs-only diff.
4. The same integration names its reason out loud on another line's head: PR #2475's head `e4dc1afd2`
   carries `Vercel - cubi-web-preview=failure` with the description `Cannot deploy from a private GitHub
   orga...`. That is the Vercel-side restriction on deployments from a private organization repository,
   which is the class these two `Deployment failed.` statuses belong to.
5. `gh api repos/.../commits/<head>/status` for my head shows the account's *own* linked preview project
   completing (`Deployment has completed`), and the PR's preview alias exists:
   `cubi-web-preview-git-docs-line3-witness-reach-67ac38-...vercel.app` in the Preview-Comments summary.
   The branch therefore does build and deploy where the integration is configured to run.

## Verdict and what was not done

The two red statuses are plan/integration state of the `foroughichamshir-7811` Vercel account against a
private `consttruction-pm` organization repository; they are not produced by this PR's 21 changed paths,
and no deployment record exists for them to have run a build. Nothing in this unit changes a setting, a
plan, or another project's configuration to make a number go green. The unit's merge gate is the local
`ledger-witness-gate.py` (7 legs green, twice) plus the seven Actions legs above; the Vercel deployment
state is recorded here as a blocker of environment, with the reason named.
