# WS-009 — line 5's command-surface locale witness bundle (2026-12-21)

Matrix line 39 ("RTL/LTR and eight-language coverage") had never been counted. This bundle holds the evidence that
replaces that sentence with numbers: the measurement suites that enumerate the shipped command-surface labels, and
the CI witness that proves the routing they describe reaches the served DOM. The Actions artifact expires after 30
days; after that, everything the register claim rests on must still be readable here.

Witnessed head (the pushed WS-009 branch head, `line5/ws009-command-surface-locales`):

    911e67f804c9037bee8a4e2aee2d1e2eca94905e

Four earlier runs are named in this bundle and none is the one the row cites. Run 50723175008 witnessed
`3cdac0d12`; the branch was then rebased onto `547a4c054`, because line 3's group 6 merged first, and that commit
stopped being reachable. Run 50728837650 witnessed `e1ba9d42b`; `origin/main` then moved (#2641 changed
`src/construction_pm/preview/runtime.py` and added an admin surface, #2642 gave three other harnesses the CI boot
path) and the merge of it, `f434a432d`, was witnessed by run 50737193353. `origin/main` then moved a second time
(#2643, #2636) and the merge of that, `294eb595a`, was witnessed by run 50741115792. `origin/main` moved a third
time (#2644, #2635 — #2635 changed `apps/web/src/main.ts`, a module the workflow builds into the page) and the
merge of that, `911e67f80`, is the head this row cites and the head the PR carries.

Each merge was witnessed rather than argued from the head before it. `e1ba9d42b` was served by a preview runtime that
#2641 then changed, so "every commit after the witness touches docs only" had stopped carrying the claim that this
report describes the merged tree: the code had never been served together with main's change. A run costs under two
minutes here and an attestation costs a reviewer its whole confidence, so `verdicts.txt` §5 measures the question
instead of asserting it — all nine frames identical and the recorded scenario payloads equal between the two merge
heads, which is the evidence that the ADM-004f and TOOLS code main landed does not move the command surface. The
standing form of that check is `scripts/ws009-surface-diff.mjs`: it names the 15 files the harness imports or asserts
on and refuses the attestation if one of them changes, so a stale row is a failing command rather than a sentence. The
same tool is run against a head it must refuse in `controls.txt` §9, and against the pre-fix head in `verdicts.txt` §6b.

## What is in this directory

| path | what it is |
| --- | --- |
| `reports/command-surface-locale-v26-ci-50744663156.json` | the report the verdict gate judged inside CI, byte-for-byte as downloaded |
| `logs/command-surface-locale-v26-ci-50744663156.log.txt` | the harness stdout the workflow teed beside the artifact (boot, page, teardown lines) |
| `logs/measurement-local.txt` | `npx tsx --test src/command-surface-locale-coverage.test.ts src/bootstrap-labels.test.ts` on the witnessed head — 15/15 and the per-locale counts the matrix now quotes |
| `logs/harness-selectors.txt` | the committed selector guard, 13/13 on the witnessed head (its rule against an un-invoked `page.evaluate` arrow is the cousin of the defect that cost run 50721724531) |
| `logs/eval-bodies.txt` | `scripts/ws009-check-eval-bodies.mjs` over this harness and nine CI-green controls, before dispatch |
| `logs/eval-bodies-run.txt` | `scripts/ws009-run-eval-bodies.mjs` over this harness, its three planted mutants, and the pre-fix head that CI paid for |
| `logs/parity-checks.txt` | the three parity gates: shortcut catalogue (27 rows), toolbar parity (139), coverage ledger (974 topics) |
| `logs/census-before-repin.txt` | `line5-closure-census.mjs` plain and in control mode before the WS-009 re-pin — `register=80 rows, line-5 verified=13`, 6/6 falsifications refused |
| `logs/census-pin-live.txt` | the census with the pin and the pending row in place but no artifact — 5 refusals, `exit=1`, which is what proves the pin is live |
| `logs/census-after-apply.txt` | the census after the row was written from the artifact — `register=81 rows, line-5 verified=14`, GREEN, plus 6/6 falsifications |
| `logs/surface-after-commit.txt` | `scripts/ws009-surface-diff.mjs 911e67f80 HEAD`, re-run once the ledger commits are on the branch — the reading a reviewer gets of the tree they are merging, rather than a self-comparison |
| `logs/register-sync.txt` | `scenario-register-row-sync.mjs` replayed against a pre-apply copy of the register, and its 6 control falsifications |
| `shots/*.png` | the nine frames the harness wrote inside CI, hashed in `digests.txt` so they survive the run |
| `verdicts.txt` | `ci-witness-verdict.mjs --expect=911e67f80…` over the downloaded directory and over this bundle's own `reports/`, the named-surface gate's real firing against the previous witnessed head, and the frame-and-payload comparison against run 50741115792 |
| `controls.txt` | the instrument self-tests: census (6 falsifications), register sync (6), the verdict gate against a wrong `--expect`, both evaluate-body gates, the selector guard, and the named-surface gate against a head it must refuse |
| `digests.txt` | sha256 + byte count of every file in this directory (31 files, `digest verify ok=31 bad=0 of 31`), over the bytes git stores: `-text` paths raw, the rest LF-normalised, recorded per line in a `mode=` column and proven against three blobs already in the committed tree |
| `scripts/ws009-judge.mjs` | run the committed gate over a downloaded artifact directory and print the fields the register row reads |
| `scripts/ws009-bundle.mjs` | copy report + log into this bundle with digests |
| `scripts/ws009-check-eval-bodies.mjs` | compile every `page.evaluate` body a harness hands to the browser (three stub shapes per interpolation) |
| `scripts/ws009-run-eval-bodies.mjs` | execute every one of those bodies against a fake DOM, for the class that compiles and then throws |
| `scripts/ws009-prefix-harness.mjs` | the harness exactly as it stood at `0aad921fe`, the commit whose CI run died on `({...})()` — the fixture the fake-DOM gate must fire on and the compile gate must not |
| `scripts/ws009-surface-diff.mjs` | compares the 15 files this harness imports or asserts on, plus the two served entries, between a witnessed head and any later ref; exits 1 when one differs, which is what makes "the row is still current" a command |
| `scripts/ws009-nested-cases.mjs` | the planted fixture both gates are measured against: three interpolation shapes that must pass, two broken outer bodies and one called object literal that must not |

## The witness

| harness | run | report | scenarios | pass / fail | register row |
| --- | --- | --- | --- | --- | --- |
| `command-surface-locale-v26` | 50744663156 | `report.json` | 12 | 12 / 0 | VERIFIED, 12+0-12 — witnessed on the head the PR carries |
| `command-surface-locale-v26` | 50741115792 | `report.json` | 12 | 12 / 0 | the same witness on `294eb595a`, superseded when `origin/main` moved a third time |
| `command-surface-locale-v26` | 50737193353 | `report.json` | 12 | 12 / 0 | the same witness on `f434a432d`, superseded when `origin/main` moved a second time |
| `command-surface-locale-v26` | 50728837650 | `report.json` | 12 | 12 / 0 | the same witness on `e1ba9d42b`, superseded when `origin/main` moved |
| `command-surface-locale-v26` | 50723175008 | `report.json` | 12 | 12 / 0 | the same witness on `3cdac0d12`, superseded by the rebase |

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

    node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs <BUNDLE>/reports --expect=911e67f804c9037bee8a4e2aee2d1e2eca94905e

The gate judges the copied reports directly; it does not need the run to still exist. Note that it lists `*.json`
non-recursively, so a downloaded artifact is judged at `apps/web/e2e/artifacts/<harness>/`, not at its parent — the
parent prints `VERDICT refused reason=no_evidence_json`, which is recorded in `verdicts.txt` rather than tidied away.
To re-derive the register row from a copied artifact, point `scenario-register-row-sync.mjs` at a directory laid out as
the CI one is (`<harness>/report.json`) with `--head=911e67f80…` and the matching `--run`.

`digests.txt` is sha256 over these files, so a host that rewrites line endings would invalidate it; the directory
carries a `.gitattributes` marking `*.json`, `*.txt` and `*.png` `-text` for exactly that reason (the repository sets
`core.autocrlf=true`). Re-hash a copy and compare the `sha256=` field that names it:

    sha256sum reports/command-surface-locale-v26-ci-50744663156.json

## What this bundle does not claim

It proves that `command-surface-locale-v26` ran green in CI on this head and that the register row is re-scored from
that artifact. It does not promote matrix line 39 to VERIFIED, and not for want of a green run: the witness certifies
that locale routing reaches the served DOM, while the row's other half is language-pack content — the eight
non-Persian locales still resolve 120-142 of 351 shell labels (the six interface-catalog locales 139-142, German and
Chinese 120 and 121, since they route through the shared sentence table rather than a catalog) and fall back to English
for the rest, which is the documented contract. The witnessed head is also a commit inside the PR that a squash-merge leaves
unreachable from `main`. It is the merge commit itself, so the attested tree is exactly the tree the PR carries, and
the four superseded heads this bundle names are recorded with their run ids rather than deleted; what survives the
retention window is the artifact copy here plus its digest, which is why the bundle is committed in the same PR as the
row it supports.

`scripts/ws009-check-eval-bodies.mjs` has one stated limit: it compiles literal-string `page.evaluate` arguments and
reports a call that passes a function reference (`page.evaluate(menuState, …)`) as `nonLiteralArgs` and skips it. It
produced a false red on a CI-green harness three times before the controls said so: an interpolation inside a quoted
selector stubbed to `""stub""` (`toolbar-rails-v26`), a capture truncated by an inner backtick, and a quoted token
standing where an interpolation expands to a whole `key: value,` pair (both `wbs-hierarchy-v26`). That is why the log
lists nine harnesses already witnessed green as controls: a red line on one of them is the instrument's fault, and
three times it was. The gate now tracks string nesting with a frame stack and stubs each interpolation three ways.

`scripts/ws009-run-eval-bodies.mjs` exists because compiling was not enough — run 50721724531 parsed cleanly and threw
anyway. Its stated limits follow from what it is: a crash gate, not a behaviour gate. Unknown element properties
resolve to a permissive callable, so a body that reaches for an un-modelled DOM API is not reported as a defect, which
also means a body can pass here and still assert the wrong thing about a real page. Interpolations are stubbed, so the
gate exercises a selector's shape and not its runtime value. Non-vacuity is recorded three ways — the three
planted mutants fire, `scripts/ws009-nested-cases.mjs` keeps its three valid bodies clean while naming its two broken
outer bodies and the called object literal, and the gate fires on line 219 of the harness as it stood at `0aad921fe`, the exact commit whose
CI run died with `TypeError: {(intermediate value)…} is not a function`, while the compile gate over the same file
returns clean. Behaviour is what the CI witness is for; this only stops a harness from arriving at that witness
already broken. Both gates live in this bundle rather than in `apps/web/e2e`, because the workstation that writes
harnesses has no build to run them against — moving them into the committed suites is the obvious next step and is
recorded as such in the fix-log entry, not as something done here.
