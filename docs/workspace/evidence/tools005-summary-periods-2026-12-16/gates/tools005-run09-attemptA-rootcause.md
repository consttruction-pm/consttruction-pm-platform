# run 09 attempt A — the S2 red, measured (written 2026-12-16 before attempt B)

Attempt A died in scenario 2 at `reloadAdministration`, before it could click the page's own Refresh button:

```
FAILED: Error: ASSERTION_FAILED: click target not found: [data-administration-page] [data-admin-action="reload"]
    at assert (file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/preview-e2e.mjs:65:25)
    at Page.click (file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/preview-e2e.mjs:2183:5)
    at async reloadAdministration (file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/tools005-summary-periods-v26.mjs:253:3)
    at async file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/tools005-summary-periods-v26.mjs:623:7
    at async scenario (file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/tools005-summary-periods-v26.mjs:96:22)
    at async main (file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/tools005-summary-periods-v26.mjs:609:5)
```

## What the served page was doing at that moment

The preview's own access log is archived as `probes/preview-run9-attemptA.log`. The preferences save answered at
line 112 (23:01:14), and the page then re-read its registers: 36 further requests over
19 distinct paths, the last one logged at 23:01:21. The driver's assertion fired at
19:31:19.453Z (23:01:19 local); 7 of those requests were answered after that second, so the batch was
still arriving when the click decided the button was missing.

The reload button is not a permanent control. `apps/web/src/workspace-administration.ts:6176` renders the loading
state as a toolbar with only the title plus a `Reading project administration…` placeholder, and the button appears
at `:6211` in the branch that renders the tabs and body. `failure.png` shows the placeholder and the `Partial` chip,
which is that branch. `Page.click` in `apps/web/e2e/preview-e2e.mjs:2175` settles for 2.5 s (`settle` at `:2165`,
`timeoutMs = 2500`) and then asserts once (`:2183`), so a click that starts inside a multi-second re-read loses.

## Why the same line passed run 08 and failed run 09

`git log --oneline -- apps/web/e2e/tools005-summary-periods-v26.mjs` has exactly one commit (3dcb90a7d): the driver
did not change between the two runs. What changed is the work the page has to do after a save. This unit's steps 56
and 57 put the summarization periods and the summary register behind new endpoints, so the Administration window
mounts more register rows than it did on run 08's tree — run 08's own note about its attempt A counts nine, this
driver's docstring counts thirteen. Run 08 attempt A hit the same click and lost it; run 08 attempt C happened to
win the race. Treating that as a flake was the mistake: the wait was never there, only luck.

A save re-renders the whole shell by design, and that is this unit's wiring: `apps/web/src/main.ts:7068`
(`onPreferencesSaved`) drops the cached default activity duration and calls `loadActiveActivityDurationDefault`,
which ends in `renderAppPreservingDrafts` at `main.ts:7439`. The remounted window defaults to the preferences tab
(`workspace-administration.ts:4252`, `options.initialTab ?? "preferences"`) and re-reads its registers.

## The repair

`reloadAdministration` now calls `settleAdministration` before it clicks — the same condition the first mount uses —
then asserts the button exists and reports the loading state in the message if it does not. `settleAdministration`
waits on `[data-admin-tab]` and `[data-admin-preferences-meta]` appearing together (default 20 s WAIT_TIMEOUT) and
then requires the printed revision to hold across 6 x 1.2 s of quiet, so a window stuck in its loading branch still
goes red, on a named condition, rather than passing silently. No product file changed: `apps/web/dist` was not
rebuilt, and the served bundle digest is unchanged (`adc18fe2…`), so attempt B witnesses the same bytes attempt A did.
