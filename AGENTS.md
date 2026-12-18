# Repository-wide agent instructions — CUBI

MANDATORY: Before any task, every human or automated agent MUST read:

1. `docs/standards/CUBI_PAGE_BY_PAGE_DESIGN_AND_ACCEPTANCE.md`
2. `docs/traceability/ENTERPRISE_PAGE_BY_PAGE_ICON_HELP_CROSSWALK.md` for every Enterprise task (including shared shell, navigation, dashboard, permissions and cross-environment flows).
3. Every applicable nested `AGENTS.md`
4. The exact page's inheritance, capability, icon and official Help records referenced by the standard/crosswalk.

The standard and Enterprise crosswalk are binding for planning, implementation, review, testing and acceptance. No Enterprise task may begin implementation until its exact PageId/route, inheritance chain, environment-specific official Help topic(s), complete feature/control/icon inventory, visual measurement plan and acceptance tests have been identified. If the old Enterprise traceability file conflicts with the current `apps/web/src/enterprise/router.ts`, the mismatch must be reported and reconciled; do not assume old routes are canonical.

There is exactly ONE official Preview URL, set by explicit product-owner decision on 2026-12-01: `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app/login?next=/workbench`. Use only that canonical URL and the URL recorded in the standard. Never create or promote a per-task/per-PR URL, random deployment URL, parallel Vercel project or alternate Preview as the official environment. The former `cubi-web-preview-git-feat-vercel-p-8eb184-…` alias is retired and must not be used for any new test or acceptance claim. If the canonical URL is unhealthy, stop and report; do not substitute another address. Labelling evidence is mandatory: state `STATIC`, `LOCAL_RUNTIME` or `OFFICIAL_PREVIEW` for every claim, and keep live-Preview claims `BLOCKED` until the served commit is independently proven.

Use P6 Professional v26 Help for CUBI Engineering and P6 EPPM v26 Help for CUBI Enterprise. Never mix the references. Preserve CUBI branding; do not expose Oracle/Primavera/P6 branding in product UI.

No page is complete without functional tests, visual comparison evidence for all controls and layout details, every registered icon verified, permission/data verification, and explicit acceptance against its page record. A build passing or an agent saying "done" is insufficient.

Preserve existing user identities, credentials, entitlements, database records, project data, routes and working environments unless the task explicitly authorizes a scoped change. Never introduce role/persona selection at login. Do not create duplicate shells or parallel implementations.

If these rules conflict with a task shortcut, the rules win. If a prerequisite or source is missing, stop and report the exact blocker instead of guessing.

# Delivery priority directive — product owner, 2026-12-18 (binding for every CUBI line)

Goal: complete CUBI against the official Help and the software's real behaviour — not produce reports, logs, screenshots and certificate files.

1. **Mission.** Delivery of working capability is the objective. Documentation and proof artefacts exist only to serve that delivery.
2. **Development reference.** Official Help defines the expected behaviour. Compare the existing implementation to Help; fix incomplete or wrong capability directly; do not re-do capability that is already correct and tested; identify what Help does not cover without guessing.
3. **Less ceremony.** Do not create duplicate reports, Evidence Packs, landing-proof files or extra proof artefacts. Run only the tests that are related and necessary for the change. State the test outcome briefly in the final report. Produce screenshots/logs only when they diagnose a real problem. Change documentation only where the product's use, maintenance or development requires it.
4. **Repository and disk.** Do not generate temporary, duplicate or unused files; do not commit bulky test/report output; do not replicate existing files; clean up the temporary files belonging to your own mission when it ends; leave other agents' files and processes untouched; never delete a product file or necessary history without certainty.
5. **Independent execution.** Do not repeat verification that already holds a valid result. For a small, well-defined change, implement and test directly. When tests are green and the Help criteria are met, declare the work merge-ready. Fix real problems by fixing them — reporting is not a substitute for repair. Do not invent new approval gates or re-request confirmation for already-decided decisions.
6. **Merge.** Do not idle a ready, tested PR. Merge it within the mission's authority. If a genuine blocker exists — failing test, conflict, security risk — report only that blocker. A third-party service being red counts as a merge blocker only when it genuinely affects the correctness or the release of the change.
7. **Final report, exactly these five points:** (a) which capability was completed or fixed; (b) the result of the comparison with Help; (c) whether the related test passed; (d) commit and merge status; (e) whether a real blocker remains. No long or repeated reports.

Success criterion: correct capability, real behaviour, passing test, fast progress toward completing CUBI.

**Precedence.** Where this directive conflicts with the evidence and documentation requirements above it (mandatory evidence packs, per-control visual evidence, landing proofs, repeated re-verification), this dated directive wins. It authorises removing busywork, not lowering quality: it never permits skipping a necessary test, weakening an assertion to obtain green, ignoring security, or destroying existing evidence recorded for work already delivered.
