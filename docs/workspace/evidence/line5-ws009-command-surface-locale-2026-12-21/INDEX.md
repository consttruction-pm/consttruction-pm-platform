# WS-009 — line 5's command-surface locale witness bundle (2026-12-21)

Matrix line 39 ("RTL/LTR and eight-language coverage") had never been counted. This bundle holds the evidence that
replaces that sentence with numbers: the measurement suites that enumerate the shipped command-surface labels, and
the CI witness that proves the routing they describe reaches the served DOM. The Actions artifact expires after 30
days; after that, everything the register claim rests on must still be readable here.

Witnessed head (the pushed WS-009 branch head, `line5/ws009-command-surface-locales`):

    3cdac0d123216e114fb23f95785dc8d75ef551ca

## What is in this directory

| path | what it is |
| --- | --- |
| `reports/command-surface-locale-v26-ci-50723175008.json` | the report the verdict gate judged inside CI, byte-for-byte as downloaded |
| `logs/command-surface-locale-v26-ci-50723175008.log.txt` | the harness stdout the workflow teed beside the artifact (boot, page, teardown lines) |
| `logs/measurement-local.txt` | `npx tsx --test src/command-surface-locale-coverage.test.ts src/bootstrap-labels.test.ts` on the witnessed head — 15/15 and the per-locale counts the matrix now quotes |
| `logs/harness-selectors.txt` | the committed selector guard, 13/13 on the witnessed head (its rule against an un-invoked `page.evaluate` arrow is the cousin of the defect that cost run 50721724531) |
| `logs/eval-bodies.txt` | `scripts/ws009-check-eval-bodies.mjs` over this harness and six controls, before dispatch |
| `logs/eval-bodies-run.txt` | `scripts/ws009-run-eval-bodies.mjs` over this harness, its three planted mutants, and the pre-fix head that CI paid for |
| `logs/parity-checks.txt` | the three parity gates: shortcut catalogue (27 rows), toolbar parity (139), coverage ledger (974 topics) |
| `logs/census-before-repin.txt` | `line5-closure-census.mjs` plain and in control mode before the WS-009 re-pin — `register=80 rows, line-5 verified=13`, 6/6 falsifications refused |
| `logs/census-pin-live.txt` | the census with the pin and the pending row in place but no artifact — 5 refusals, `exit=1`, which is what proves the pin is live |
| `logs/census-after-apply.txt` | the census after the row was written from the artifact — `register=81 rows, line-5 verified=14`, GREEN, plus 6/6 falsifications |
| `logs/register-sync.txt` | `scenario-register-row-sync.mjs` replayed against a pre-apply copy of the register, and its 6 control falsifications |
| `shots/*.png` | the nine frames the harness wrote inside CI, hashed in `digests.txt` so they survive the run |
| `verdicts.txt` | `ci-witness-verdict.mjs --expect=3cdac0d123…` over the downloaded directory and over this bundle's own `reports/` |
| `controls.txt` | the instrument self-tests: census (6 falsifications), register sync (6), the verdict gate against a wrong `--expect`, and both evaluate-body gates |
| `digests.txt` | sha256 + byte count of every file in this directory, verified by re-hashing (`digest verify ok=28 bad=0 of 28`) |
| `scripts/ws009-judge.mjs` | run the committed gate over a downloaded artifact directory and print the fields the register row reads |
| `scripts/ws009-bundle.mjs` | copy report + log into this bundle with digests |
| `scripts/ws009-check-eval-bodies.mjs` | compile every `page.evaluate` body a harness hands to the browser |
| `scripts/ws009-run-eval-bodies.mjs` | execute every one of those bodies against a fake DOM, for the class that compiles and then throws |

## The witness

| harness | run | report | scenarios | pass / fail | register row |
| --- | --- | --- | --- | --- | --- |
| `command-surface-locale-v26` | 50723175008 | `report.json` | 12 | 12 / 0 | VERIFIED, 12+0-12 |

Three dispatches went red before this one, and the journal records all three rather than hiding them. Run
50712871813 died on a nested quote inside a template literal (the harness's own `SyntaxError`); run 50716737548 on a
menu-trigger count of 8 where the product serves the preview planner persona 7 (`workspace-desktop-shell.ts:1985-1988`
pushes administration only on the server-issued `caps.canAdminister`); run 50721724531 on a shared helper that handed
`page.evaluate` the body `({...})()` — valid syntax, so nothing on that host could see it, and a `TypeError` the moment
the browser ran it. All three were fixed before the witnessed head, and the last two classes now have a pre-dispatch
gate of their own (`logs/eval-bodies.txt`, `logs/eval-bodies-run.txt`).

The nine frames in `shots/` are the visual half of those same scenarios and are the reason they were copied rather than
left in the run: `03-menubar-fa.png` and `05-menubar-ar.png` are the mirrored shell with its menu bar and table headers
in the chosen language, `04-toolbar-rail-tr.png` is the Turkish shell the rail-band labels are read from (the band
itself paints icons and reveals family names on hover, so that assertion is the DOM text the harness recorded, not
something the frame alone proves), `06-census-locale.png` is the in-browser per-locale census, and
`07-after-reload-ru.png` beside `08-back-to-en.png` bracket the persistence and exact-restore assertions.

## What the suites measure

`apps/web/src/command-surface-locale-coverage.test.ts` lifts every `en:`/`fa:` pair and every
`translateWorkspaceUiText(locale, …)` call out of the shipped modules — the desktop shell, the toolbar command
registry and the six register modules — and reports what the resolver actually returns on the witnessed head:

    menu bar and desktop shell:          de=120/351 zh=121/351 ru=142/351 fr=139/351 ja=141/351 ko=141/351 ar=141/351 tr=140/351
    toolbar command registry:            de=44/195 zh=45/195 ru=53/195 fr=50/195 ja=52/195 ko=52/195 ar=52/195 tr=52/195
    register commands and context menus: de=4/26 zh=5/26 ru=5/26 fr=4/26 ja=5/26 ko=5/26 ar=5/26 tr=5/26

572 pairs enumerated; Persian carries a distinct form for all of them except the two the file names by reason (the
`—` separator glyph, and `OBS…`). Floors are absolute (measured minus three; minus one on the 26-label register
surface) so a locale losing reachability turns the suite red rather than shipping quietly.
`apps/web/src/bootstrap-labels.test.ts` proves the same for the launch dialog: 69-71 of 122 labels per catalog locale
where the resolver used to return 0.

## Re-judging after the Actions artifact expires

From the repository root, with this directory checked out as `<BUNDLE>`:

    node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs <BUNDLE>/reports --expect=3cdac0d123216e114fb23f95785dc8d75ef551ca

The gate judges the copied reports directly; it does not need the run to still exist. Note that it lists `*.json`
non-recursively, so a downloaded artifact is judged at `apps/web/e2e/artifacts/<harness>/`, not at its parent — the
parent prints `VERDICT refused reason=no_evidence_json`, which is recorded in `verdicts.txt` rather than tidied away.
To re-derive the register row from a copied artifact, point `scenario-register-row-sync.mjs` at a directory laid out as
the CI one is (`<harness>/report.json`) with `--head=3cdac0d123…` and the matching `--run`.

`digests.txt` is sha256 over these files, so a host that rewrites line endings would invalidate it; the directory
carries a `.gitattributes` marking `*.json`, `*.txt` and `*.png` `-text` for exactly that reason (the repository sets
`core.autocrlf=true`). Re-hash a copy and compare the `sha256=` field that names it:

    sha256sum reports/command-surface-locale-v26-ci-50723175008.json

## What this bundle does not claim

It proves that `command-surface-locale-v26` ran green in CI on this head and that the register row is re-scored from
that artifact. It does not promote matrix line 39 to VERIFIED, and not for want of a green run: the witness certifies
that locale routing reaches the served DOM, while the row's other half is language-pack content — the eight
non-Persian locales still resolve 120-142 of 351 shell labels (the six interface-catalog locales 139-142, German and
Chinese 120 and 121, since they route through the shared sentence table rather than a catalog) and fall back to English
for the rest, which is the documented contract. The witnessed head is also a PR-head commit that a squash-merge leaves
unreachable from `main`; what survives is the artifact copy here plus its digest, which is why the bundle is committed
in the same PR as the row it supports.

`scripts/ws009-check-eval-bodies.mjs` has one stated limit: it compiles literal-string `page.evaluate` arguments and
reports a call that passes a function reference (`page.evaluate(menuState, …)`) as `nonLiteralArgs` and skips it. Its
first version also produced a false positive — an interpolation inside a quoted selector stubbed to `""stub""` — which
is why the log lists harnesses already witnessed green as controls: a red line on one of them is the instrument's
fault, and that was the instrument's fault until it tracked string state.

`scripts/ws009-run-eval-bodies.mjs` exists because compiling was not enough — run 50721724531 parsed cleanly and threw
anyway. Its stated limits follow from what it is: a crash gate, not a behaviour gate. Unknown element properties
resolve to a permissive callable, so a body that reaches for an un-modelled DOM API is not reported as a defect, which
also means a body can pass here and still assert the wrong thing about a real page. Interpolations are stubbed, so the
gate exercises a selector's shape and not its runtime value. Non-vacuity is recorded the same way twice — the three
planted mutants fire, and the gate fires on line 219 of the harness as it stood at `0aad921fe`, the exact commit whose
CI run died with `TypeError: {(intermediate value)…} is not a function`, while the compile gate over the same file
returns clean. Behaviour is what the CI witness is for; this only stops a harness from arriving at that witness
already broken. Both gates live in this bundle rather than in `apps/web/e2e`, because the workstation that writes
harnesses has no build to run them against — moving them into the committed suites is the obvious next step and is
recorded as such in the fix-log entry, not as something done here.
