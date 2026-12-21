# WS-010 — workspace theme and status-colour semantics (line 5, 2026-12-21)

Help basis: `engineering-v26`, Workspace themes — the six skins the View menu offers, and the
rule that a theme changes colour without changing meaning. Nothing in Help asks for a specific
ratio; the floor used here is WCAG 2.1 AA (4.5:1 body text, 3:1 large text and UI boundaries),
which is the standard the rest of the V26 audit measures chrome against.

## What the unit claims

Switching skin repaints tokens only, and every piece of text the served page paints stays
readable on the surface it actually sits on. Twelve scenarios in
`apps/web/e2e/workspace-theme-contrast-v26.mjs`:

| id | claim |
|---|---|
| 00 | the served page boots on Classic and the picker offers exactly the six registry skins |
| 01 | the View menu carries the six skins and marks the active one three ways |
| 02 | each skin is reachable from the View menu and leaves the documented token triple |
| 03 | switching skins changes tokens only: planted DOM identity survives the walk |
| 04 | the served stylesheet carries a palette block for exactly the five layered skins |
| 05 | every skin keeps its served text at WCAG AA against the surface it paints on |
| 06 | boundaries, icons and the active tab clear 3:1 on every skin |
| 07 | status signals stay visible and distinct on light and dark skins |
| 08 | bar state survives without colour: kind, shape and title text carry it |
| 09 | the picker and the menu share one state, and the menu-wins staleness is bounded |
| 10 | every skin label is localized under fa and tr falls back to English |
| 11 | the chosen skin survives a reload and Classic leaves no surface attribute |

The scenario wrapper stops the run at the first failed scenario, so a witness reports the scenarios
it reached: the first five CI runs in `verdicts.txt` below executed 00-05 and record `scenarios=6`, the
sixth reached 06 and records `scenarios=7 pass=6 fail=1`, the seventh reached 07 and records
`scenarios=8 pass=7 fail=1`, and the eighth got past 07 for the first time — `scenarios=12 pass=11 fail=1`
on the scenario that had never executed. Inside a scenario the same rule holds per
skin, which is why graphite was the only skin measured in scenario 06.

## Why the register row needed re-measuring

The previous row modelled the six palettes from the stylesheet. Modelling cannot see a cascade
miss: the sheet declares a dark titlebar bar for every layered skin and the P6 workbench block
paints `#111` ink for a white bar, and the two met in the browser, not in the file. The harness
now walks the served DOM (`getComputedStyle`) and grades each sampled element against the worst
surface in its own paint chain, so a repaint that forgets its ink goes red.

Eleven CI dispatches have run on this harness so far, ten of them witnesses, and each one is a real verdict rather
than a step:

`verdicts.txt` carries them, ten in all. The short version: run 50775368243 failed on the instrument (the
sweep sampled fewer pairs than its own floor assumed, so the floor was taken from the measured
page instead of an assumed one); run 50777725978 failed on the product but named only `CUBI<1.26`,
which is not an actionable diagnosis, so the harness was made to report element, container, CSS
colour, painted ink and painted paper for every graded pair; run 50782596960 then named it —
`CUBI .cp-titlebar css=rgb(17, 17, 17) painted=#111111@#0f2747=1.26/2surfaces min 3`; run
50786253354, with that repaired, proved the repair (modern cleared) and surfaced two more rules of
the same class on graphite — `Activities .cp-window-tabs … =1.25` and
`Activity Details #cp-details … =1.03`; and run 50797296728, with those paired too, proved that
repair and surfaced the mirror image of the miss — the label ink now correct, still sitting on the
chip's own light paper, `Projects .cp-window-tabs css=rgb(237, 244, 251) painted=#edf4fb@#edf1f6=1.02`.
Run 50808445839 proved that third repair too, executed scenario 06 for the first time, and named the next
member of the same family: `graphite UI: selected-row-boundary css=rgb(0, 0, 0) painted=#4cc8d8@#d8f3f6=1.71`
against a 3:1 floor. The scenario asserts per skin and threw on graphite, so midnight was never graded live;
the same arithmetic over its own declared tokens puts its ring at 1.67:1. Run 50822151805 proved that fourth
repair too, executed scenario 07 for the first time, and then red on a line that blamed the sheet for
something the sheet does correctly: `classic: --cp-ui-critical="#c0392b" is not a painted colour
(unparseable_ink:#c0392b)`. That one is the instrument's miss, and reading it properly is what turned up a
product miss of the same family the first four runs had been finding. Run 50911258153 proved that fifth repair
too — scenario 07 executed and passed with the painted read — got through 08, 09 and 10 for the first time, and
then stopped on 11 with `dark skin text Not available=2.88 below 4.5`, a number that was not about a dark skin
and a message that named no element, which is what the sixth repair is about. Run 50917893445 proved that sixth
repair: all twelve scenarios green on `d3a43dfdf`, and the reload sweep that had failed now prints the repaired
placeholder as `painted=#5f6b7a@#f7f9fc=5.14` with an empty offender list.

## The product repair

`html[data-cubi-theme-surface="layered"] .cp-titlebar` replaced the workbench background with
`--skin-titlebar` and left the inherited `#111` in place. The rule now also paints
`color: var(--skin-titlebar-text, #fff)`, and each of the five layered skins declares
`--skin-titlebar-text: #ffffff`. White was chosen because it clears 4.5:1 against both stops of
every bar in the sheet, measured with the same helpers the walk uses: arctic's top stop is the
weakest at 6.07:1, then midnight 7.98, copper 7.93, classic 8.19, graphite 9.03, modern 9.90. The
same pairing is what the non-P6 chrome already did
at `apps/web/styles.css:3869`, which paints a navy bar with `color: #fff`, so the repair restores
the sheet's own convention rather than inventing one.

The ink token is declared per skin instead of hard-coded in the rule, so a future light titlebar
states its own ink and the stylesheet contract below fails loudly if a skin paints a bar it has no
ink for.

The second repair is the same miss found twice more, by the same mechanism. The block titled
"Classic engineering workbench theme" (`apps/web/styles.css:8407`) is unscoped, so its white-chrome
inks reach every layered skin; the layered section re-papers the surfaces under them and re-inks
most of them (`--skin-text` on the menu trigger, the toolbar button, the statusbar, `--skin-grid-text`
on the table head). Five text selectors were left unpaired, and CI measured two of them:

- `.cp-p6 .cp-window-tab-label` (`:8468`, `#111`) and `.cp-window-tab-close` (`:3751`, `#5b6878`) on
  the layered `--skin-chrome` strip — the tab a user reads and the × that closes it.
- `.cp-p6 .cp-details-head h2` (`:6501`, `#1f2d3d`) and `.cp-p6 .cp-activity-details-heading h2` /
  `span` / `small` (`:8113-8114`, `#173d68` / `#68798d`) on the layered `--skin-chrome` head that
  `:9388-9394` paints.

Each now carries the section's own ink token (`--skin-text` for headings and labels, `--skin-muted`
for secondary text), and the tab-close hover moved from the block's `#e8edf4` to `--skin-hover` so a
re-inked glyph cannot become white-on-white on hover. No threshold, floor, sample list or scenario
was changed in this step: 43 of the 45 pairs that run already passed, and the two that failed were
repaired where they were written.

## The third repair: a re-inked label on a paper nobody re-papered

Run 50797296728 proved the second repair — both of its graphite offenders cleared — and then reported
`Projects .cp-window-tabs … painted=#edf4fb@#edf1f6=1.02`. `#edf4fb` is graphite's `--skin-text`, the
ink that repair put on `.cp-p6 .cp-window-tab-label`; `#edf1f6` is not a layered surface at all. It is
the chip's own background, which the same unscoped workbench block writes at `apps/web/styles.css:7746`
and repeats on the close glyph at `:8105`. `html[data-cubi-theme-surface="layered"] .cp-window-tabs`
(`:9210`) re-papers the rail, and `… .cp-window-tab.is-active` (`:9251`) re-papers the selected tab, so
the strip had been re-papered everywhere except under the text this unit had just re-inked — which is
why one tab in the strip measured readable and another measured 1.02:1.

The section now carries the missing half: the layered chip paints `border-color: var(--skin-border)`,
`background: var(--skin-sunken)` and `color: var(--skin-muted)`, its hover takes `--skin-surface` with
`--skin-text`, and `.cp-p6 .cp-window-tab-item .cp-window-tab-close` becomes `background: transparent`
so the glyph reads on the chip it sits in rather than on a second patch of classic chrome. Graphite's
`--skin-sunken` is `#121e2c`: the chip's own ink `--skin-muted` `#a9bbcd` measures 8.56:1 on it and the
label's `--skin-text` `#edf4fb` measures 15.17:1, where the same muted ink on the classic
`#edf1f6` chip measured 1.73:1. The arithmetic gate below checks every layered skin's `--skin-sunken`
against every paired ink rather than trusting the one the browser happened to sample. No threshold
moved: the fix is again in the rule that wrote the miss.

## The fourth repair: a ring drawn across somebody else's table

Scenario 06 measures the UI objects — the selected-row boundary, a toolbar icon, the titlebar caption, the
active tab — against the 3:1 floor of WCAG 1.4.11 rather than the 4.5:1 text floor. Run 50808445839 executed
it for the first time and reported `graphite UI: selected-row-boundary css=rgb(0, 0, 0) painted=#4cc8d8@#d8f3f6=1.71/1surfaces min 3`.
`#4cc8d8` is graphite's `--skin-selection-outline`, which `apps/web/styles.css:173` gives to every
`tr.is-selected`; `#d8f3f6` is that skin's `--skin-row-selected` (`rgba(76, 200, 216, .22)`) composited over
the paper the Table Style dialog owns, which the workbench block paints on the `<table>` element itself at
`:6221` with a literal white fallback. That paper is nearer to the row than any layered surface, and the
layered section had already re-papered the wrap around the table at `:9329` and the cells inside it at
`:8944` while leaving the table behind. So a dark skin was drawing its own accent across a user's light
table — the
same miss as the first three repairs, read from the side where the *signal* is the thing left unpaired.

The layered section takes the ring in the pairing the cells already use,
`outline-color: var(--cp-p6-text-color, var(--skin-selection-outline, var(--cp-blue)))`, so the ring becomes
the ink the dialog pairs with its own paper, and nests the skin surface under the dialog colour on the table
so the branch where nobody opened the dialog has real paper under it. Both branches are then graded for all
six skins, and scenario 06 stops measuring only the branch the served page happens to be in: it reads the
boundary a second time with `--cp-p6-bg-color` / `--cp-p6-text-color` taken off the root, puts them back,
refuses the run if the strip leaves the root recoloured, and grades that unpresented ring too. Nothing moved
in the floors, the object list or the scenario set; the repair is in the rules that wrote the miss.

## The fifth repair: an instrument that could not read the colour it was grading

Run 50822151805 (head `70e117b07`, 2026-12-21T14:27:07Z) passed 00-06, reached scenario 07 for the first
time, and failed with `ASSERTION_FAILED: classic: --cp-ui-critical="#c0392b" is not a painted colour
(unparseable_ink:#c0392b)`. Nothing is wrong with `#c0392b`: it is what the sheet types for that token, and
the browser paints it as `rgb(192, 57, 43)`. The scenario had been reading tokens through
`getComputedStyle(root).getPropertyValue("--name")`, which answers with the **authored** text, and feeding
that into the parser written for the **computed** grammar — the `rgb()`/`rgba()` form every computed property
arrives in. A hex literal is the form all ten signal tokens are written in, so all sixty grades this scenario
makes (ten tokens over six skins) were guaranteed to be wrong in the same direction. The run did not measure
the palette; it measured its own reader.

The fix reads both halves and refuses to let one stand for the other:

- The used value is now read where the sheet uses it. `signalTokens()` appends a probe `<span>` inside
  `.cp-app-shell`, sets `probe.style.color = "var(--name)"`, and takes `getComputedStyle(probe).color` —
  that is substitution, not transcription. The baseline comes from a name nobody declares
  (`var(--ws010-token-that-does-not-exist)`), so "this token carries no colour here" is decided by comparing
  against a real miss instead of a guessed sentinel: `painted === unresolved` means unresolved.
- The authored text is still flattened arithmetically, the painted value is graded against the skin's own
  chain, and the two are then required to **agree**: a disagreement over 0.02 goes red naming both readings.
  A row that passes therefore carries a paint and a proof of the paint, and the report line shows both
  (`#c0392b→rgb(192, 57, 43)`).
- The floors moved nowhere. The split that decides 3:1 versus 4.5:1 got *stricter*, which is the only reason
  the run had anything to find: `workspace-contrast.test.ts` used to grade `--cp-warning` in a 3:1 bucket of
  its own (`SIGNAL_3_TEXT_BORDER`, now deleted) and did not grade `--cp-ui-primary-strong` at all. Both are
  now in `SIGNAL_45_TEXT`, because the token is painted as text — `.cp-schedule-population[...]` sets
  `color: var(--cp-warning)` at `apps/web/styles.css:2512` — and the stricter of a token's duties is the one
  that governs it, even though the same token is also the 3px card stripe at `:1402`. The harness states the
  same two lists token for token, and the arithmetic gate pins the list against both files.

Grading the amber at the floor the sheet claims for it found the product miss. The root block
(`apps/web/styles.css:20-28`) says these three values "are set to clear WCAG 2.1 AA against the light skins",
and `#A87100` did not: **4.18:1** on white (classic, modern, arctic) and 4.11:1 on copper's `#fffdfa`, against
the 4.5:1 text floor. The dark skins inherited the same value under their own lifting blocks and were worse
still — 3.62:1 on graphite's `#1a2736`, 3.76:1 on midnight's `#10243a`. So the amber moved the way the block
already moves its two siblings: root `#8A5C00` (5.81:1 on white, 5.73:1 on copper), graphite
`--cp-warning:#f8d69b` at `:9067` (10.87:1) and midnight `--cp-warning:#ffe0ae` at `:9117` (12.37:1), the
darker paper taking the shade a step higher. Classic, modern and arctic need no skin value because the root
value clears their paper, and the gate now fails if any skin drops below its floor.

One constraint fought the repair back: the amber is also a *bar tone*, and `:root[data-bar-tone="amber"]`
repaints `--cp-ui-critical` to `#d99a00` at `:4330` — the warning's own hue. A warning that only differs from
that tone by name is not a signal, so the separation is graded, not asserted in prose: warning against the
amber bar tone must stay at 1.6:1 or better on every skin, which is what rejected the first mid-amber tried
for the dark skins (1.33:1 apart) and what mutant `W4` below re-plants.

Every number in this section is arithmetic over the shipped tokens, labelled `derived, not measured` in the
gate: run 50822151805 never reached the arithmetic, because the parser refused the token first. No floor,
threshold, token list or product rule was relaxed to make the run green; one token list was tightened, and the
product was changed to satisfy it.

Because the painted read rests on an assumption no live browser can see — that a token's authored text and its
substituted value denote one colour — the static half is pinned too. Two cases per token per skin require the
declaration characters to be a literal hex, and require the literal and the substituted value to score
identically. They had to be written against the raw text: `token()` in the gate normalises through
`toComputed()`, so it hands back `rgb(...)` for a hex and for an alias alike and cannot tell a literal from
`var(--cp-blue)`. That mistake is on the record — the first version reported `ARITH 328/388 … failures=60`,
sixty cases red because the premise check was reading a normaliser. A scratch negative control then planted
`--cp-ui-bar: var(--cp-blue)` in the real sheet, and separately a colour keyword the walk cannot name
(`--skin-…: slate`): each plant took the gate to `exit=1` with 17 named `FAIL` lines — including
`classic --cp-ui-bar is typed as a literal colour` and `… typed and substituted name one colour` — and the
sheet came back byte-identical (`RESTORED sha-equal=true`). An alias cannot pass this gate silently.



## The sixth repair: a placeholder that owned no paper

Run 50911258153 was the first witness to get past the fifth repair's parser: scenarios 00–10 all passed,
including 07 with its authored-versus-painted cross-check, and the run died on 11 with
`dark skin text Not available=2.88 below 4.5`. The wording pointed at the dark skins and the number pointed
somewhere else. "Not available" is the empty-state placeholder in Activity Details
(`workspace-activity-details.ts:1798`, `:416`), and the element never paints a background of its own:
`.cp-detail-value` carries the white box (`styles.css:4255`) and `.cp-detail-identity-field .cp-detail-value`
strips it away (`:4269`), so the placeholder lands on the identity strip's `#f7f9fc` (`:6565`) — light paper on
all six skins. The ink the sheet had there, `#8a95a3` (the rule now at `:6557`), measures 2.88:1 on that strip and 3.04:1 on
the white field, and the unscoped rule's `#97a1ae` (now `:4256`) 2.62:1 on white. It is a plain AA miss on small italic
text, and the reason scenarios 00–10 never saw it is that the details panel only renders a placeholder for a
field with no value, which the reload in scenario 11 is what puts on screen.

Because the paper is light in every skin, the repair is one token rather than the per-skin lift
`--cp-warning` needed: `--cp-ui-detail-empty: #5f6b7a`, declared in the sheet's shared `:root` UI block
(`:3875`) and read by both empty-state rules (`:4256`, `:6557`). The value is not arithmetic-only. This same run
measured it: scenario 05's paintLog records `#5f6b7a@#f7f9fc=5.14` as the worst text pair on all six skins,
because that is what the detail labels already use. So the pairing the repair installs is a colour the served
browser had already cleared on the paper the failing sample actually sits on; the white field's 5.44:1 is
arithmetic until the next sweep reaches it. The placeholder also stays a *placeholder* — 2.78:1 apart from the
real value ink `#1f2d3d` and lighter than it, both graded in `workspace-contrast.test.ts` and in the gate, so a
future repair that inks the empty state like data cannot pass either.

The instrument was the other half of the fix. Scenario 11 asserted on its own worst pair and printed a text
snippet, a ratio and a floor; scenarios 05–07 already run the offender machinery, and 11 now does too:
`offenderLines` and `reportFailures` over every graded pair, a `paintLog` record with the three lowest pairs and
the containers reached, and an assertion on the whole offender list instead of the single worst. To make an
offender line actionable it has to say *which element*, so the sweep samples now carry the tag, id and first two
classes, and `describePair` prints them: `Not available #cp-details on <span.cp-detail-value.is-empty>
css=rgb(138, 149, 163) painted=#8a95a3@#f7f9fc=2.88/1surfaces min 4.5`. One red run now names every miss in the
sweep, which matters when each run costs a serialised witness slot on a queue this line shares with itself.

Nothing was relaxed to get green: no floor, threshold, container list or sampling cap moved, the sweep gained a
strictness tripwire of its own (`the reload sweep measured only N text pairs on graphite`), and the repair adds
a colour that has to beat the same 4.5:1 the failing sample was graded at.



## Gates that ran before the witness was re-dispatched

- `npx tsx --test apps/web/src/workspace-contrast.test.ts` — 26 tests, 26 pass, including the five
  contracts this unit added: "the layered titlebar paints its ink with its paper", "a layered surface
  re-inks the workbench text it covers", "the layered tab strip repaints the chrome the served sweep
  measured", "the selection ring pairs with the paper the Table Style dialog paints" and "the empty-state
  placeholder clears AA on both papers it lands on". The second one
  carries its own negative control: it re-measures the displaced workbench ink
  on graphite and midnight and requires it to fail AA, so the pairing is pinned to the defect and not to
  whichever colour happens to be in the file. The third is the cascade half of the same claim: for both
  the chip and the close glyph it requires the layered rule to beat the classic rule it displaces — by
  specificity, or by equal weight plus later document order — and then grades the chip's own ink against
  that skin's `--skin-sunken`, so a rule that exists in the sheet but loses the cascade cannot pass. The
  fourth is the same cascade argument for the ring and the table under it, then grades both branches the
  repair can produce: the dialog open, where the ring resolves to the dialog's own ink through the root
  style, and the dialog never opened, where it falls back to the accent over the skin's paper. It carries
  the same kind of tripwire: for every skin whose own paper is dark it requires the accent alone on the
  dialog paper to stay *below* 3:1, so this row cannot pass on a skin the rule was never rescuing. The fifth
  repair changes no test count and adds no new `test()` here: it moves `--cp-warning` and
  `--cp-ui-primary-strong` into `SIGNAL_45_TEXT` and deletes the one-token 3:1 bucket that had been excusing
  the amber, and the "status signals stay visible on light and dark skins alike" row is what mutants W1-W4
  below turn red. The docblock above that list now names what each token is painted *with* and where
  (`styles.css:3938`, `:4050`, `:3941`, `:4291`, `:4724`, `:1402`, `:2512`), so the split can be argued from
  the sheet rather than from the test. The sixth repair adds the fifth row above: it reads the two papers out of
  the shipped sheet (`.cp-detail-value`'s `#fff`, `.cp-p6 .cp-detail-identity`'s `#f7f9fc`) and the value ink out
  of `.cp-p6 .cp-detail-value`, requires both empty-state rules to *read the token* rather than keep a copy of a
  colour, grades the resolved token over each paper on every skin, and keeps the placeholder a placeholder —
  1.6:1 from the value ink and lighter than it — so the row cannot be satisfied by darkening the grey until the
  empty state is indistinguishable from data.
- Twenty-one planted mutants, all in `scripts/ws010-ink-mutants.mjs`, run against the sheet as it stands in
  this commit (`sha256 2ef8b80102ba9f51a082afa5abf415470160eb7b22a5f0b167aecc7a4eb8c473`, 579 552 bytes, with
  `apps/web/public/styles.css` copied from it byte for byte). Each one
  turns exactly one of the contracts red and each fails for its own stated reason:
  `T1` dropping the titlebar `color` line gives *a titlebar that repaints its paper must repaint its
  ink, found nothing*; `T2` forcing `#111` gives the same assert on the value (`found #111`); `T3`
  darkening one skin's `--skin-titlebar-text` gives the arithmetic
  `modern: titlebar ink #3a4a5f on bar #1b4473 is 1.10:1, needs 4.5:1`. `P1`/`P2` delete the tab-label
  and details-head pairings (`found nothing`), `P3` replaces the activity-note pairing with the
  workbench hex (`found #68798d`), `P4` re-points the tab-close pairing at `#5b6878`. `C1` puts the
  classic hex back under the chip (`the tab chip's effective paper is #edf1f6, not a skin surface`),
  `C2` deletes the layered chip rule so the workbench paint wins the cascade
  (`window tab chip: … leaves the workbench ink (found nothing)`), and `C3` gives the close glyph its
  own light patch again (`the close glyph paints its own paper again: #edf1f6`). The four ring mutants
  are the interesting pair of the set: `R1` drops the pairing (`the ring must take the table's own ink
  and keep the accent as its fallback, found var(--skin-selection-outline, var(--cp-blue))`), `R2`
  deletes the rule so the workbench ring wins (`no layered rule for … tbody tr.is-selected`), `R4`
  un-nests the table paper, and `R3` — the one this instrument exists for — keeps **both** tokens and
  only swaps their order, so a grep for either name still finds the repair while the product is back to
  what CI measured: `graphite: the ring #4cc8d8 on the selected band #d8f3f6 is 1.71:1, needs 3:1`.
  The fifth repair adds the four amber mutants, and they are the ones that answer "did the stricter list do
  any work": `W1` puts the root back to `#A87100` and takes
  *status signals stay visible on light and dark skins alike* red on the value the sheet's own comment names;
  `W2` and `W3` delete the graphite and midnight lifts, so the inherited amber falls to the 3.62 and 3.76
  measured above; `W4` is the interesting one — it substitutes a graphite amber that clears AA comfortably and
  sits 1.33:1 from the amber bar tone, and the run it belongs to is
  *the alternate bar tones change the signal without erasing the warning*, so a token that is bright enough but
  no longer tellable apart from the tone cannot ride the contrast floor into green. The sixth repair adds
  `E1`-`E3`: `E1` puts the grey CI measured back in the token and the placeholder row falls on the paper the run
  named, `E2` gives `.cp-p6 .cp-detail-value.is-empty` its own copy of `#8a95a3` so the token read is what breaks
  (no ratio moves, only the pairing), and `E3` is this family's `W4` — it inks the placeholder exactly like a
  real value, which clears AA on both papers with room to spare and is refused only by the separation clause:
  `classic: placeholder #1f2d3d sits 1.00:1 from the value ink #1f2d3d, needs 1.6:1`. The run reports all
  twenty-one `GREEN … restored=byte-identical`, then `RESTORED exit=0 sha=true` over `pass 26 | fail 0`, then
  `PAIRING MUTANTS ALL CAUGHT`.
  The first version of this instrument reported green for P1-P4 and was wrong: its needle was
  CRLF-normalised twice, so no mutant was ever planted and the "red" it caught was the untouched file.
  It now refuses to trust a verdict until the sheet's bytes have actually moved (`NOT_PLANTED`), and it
  measures the sheet's own line endings instead of typing them, which is why the numbers above come from
  a re-run and not from the first one.
- `scripts/ws010-colour-check.mjs` — 495/495 reference cases (`ARITH 495/495 reference cases pass;
  failures=0`). The 125 that were already here cover the six titlebar cases derived
  from the shipped stylesheet, the `1.26` the browser measured before the first repair, the `1.25` and
  `1.03` it measured before the second, the `1.02` it measured before the third, one presence case per
  paired ink and per re-papered rule, and 60 ink/paper cases read out of the five skin palettes for
  `--skin-chrome`, `--skin-surface` and `--skin-sunken`; plus the planted
  disagreement that the sheet's hex notation is not what `getComputedStyle` returns (the gate
  normalises it first). The fourth repair's 17 sit inside that count: the `1.71` this run printed, recomputed from the
  two colours it printed with it, one case per shape the repair depends on (the ring takes
  `--cp-p6-text-color`, keeps `--skin-selection-outline` as its fallback, the grid table nests
  `--skin-surface` under the dialog colour, that nesting is the sheet's own idiom for a table
  presentation in at least three rules, and the wrap under the grid still paints a skin paper), and both
  branches per layered skin. Midnight's `1.67` is in that list too but labelled `derived, not measured`,
  because the run threw on graphite before it reached that skin — the case pins the arithmetic, it does
  not witness a browser. The fifth repair adds 323, counted where they are written so the number can be
  audited rather than trusted: ten grammar cases that pin the parser to CSS Colour Level 4's own expansion
  rules (`#c0392b` *is* `rgb(192, 57, 43)`, three-digit hashes repeat, four- and eight-digit hashes carry
  alpha, a six-digit hash stays opaque, authored and substituted score identically) and to what it must
  *refuse* instead of guess (an unresolvable `var()`, a wrong-length hash, a colour keyword, and the case that
  keeps `gradientStops` honest about only ever seeing substituted values); 306 cases that grade the same ten
  signal tokens over the same chain scenario 07 builds for all six skins, five per token — declared, typed as
  a literal colour, typed and substituted name one colour, resolves for the walk, clears its floor — plus one
  per skin for the warning against the amber bar tone; six for the amber itself (the derived 4.18 / 3.62 /
  3.76 recomputed from the value the old comment named, the shipped root clearing 4.5:1, and the graphite and
  midnight lifts present as declarations); and one planted alias that must not read as authored text. The sixth
  repair adds 47 more, again all read out of the shipped file rather than typed into the gate: three that pin the
  two papers and the value ink to the declarations they came from (`.cp-detail-value`'s `#fff`,
  `.cp-p6 .cp-detail-identity`'s `#f7f9fc`, `.cp-p6 .cp-detail-value`'s `#1f2d3d`), three that require the token
  to be a literal hash and *both* empty-state rules to read it instead of carrying a copy, three that re-derive
  what CI measured (2.88 on the strip, 3.04 and 2.62 on the field) from the colours the run printed, six per skin
  for the placeholder (resolves, is not overridden by the skin, clears 4.5:1 on each paper, stays 1.6:1 from a
  real value, stays lighter than one), and two planted refusals — `#8a95a3` must not read as AA text and a
  placeholder inked exactly like a value must not read as tellable.
- `scripts/ws010-run-eval-bodies.mjs` — 20 `page.evaluate` bodies parsed and executed against stub
  DOMs, 0 runtime errors, 6/6 planted defects caught, plus two positive controls that fail the run if the fake
  host *cannot* do what a body needs (a host so permissive it answers anything would otherwise certify the
  scenario 07 read while making it meaningless): one round trips a planted colour through an inserted probe, and
  one asks a node for its tag, id and first class, which is the descriptor the sweep records since the sixth
  repair. That second control exists because the gate went red on its own host first — `el.tagName` was
  undefined on the fake node — and a host that cannot name an element is a bad host, not a bad harness. The fake host now answers the eight style
  properties this harness reads and its element `style` is a declaration that stores rather than a bag of
  empty strings, because scenario 06 writes the Table Style variables off the root and puts them back:
  under the old stub the body parsed but died on `root.style.getPropertyValue is not a function`, which
  is exactly the class of defect a syntax-only check cannot see. The insertion API came the same way — the
  scenario 07 probe calls `shell.appendChild(...)`, and the stub refused it; the element factory now hands
  back a node with its own declaration, because a `createElement` that returns the shell it is appended to
  would let the write and the read answer each other without any CSS in between. `getClientRects` was added
  for a harness that is not this one: the script takes any path, and `openMenu()` in
  `apps/web/e2e/calendars-usage-v26.mjs` filters visible buttons through it. Two things that check should be
  told, because both were surprises. Element insertion is modelled; colour *substitution* deliberately is not,
  so this gate proves a body runs, never that a paint is right — that is what CI is for. And the extractor
  that lifts the bodies is shared with the WS-009 runner and tracks quotes naively without skipping comments:
  an apostrophe inside a comment in an evaluate body makes the next `${…}` interpolate as a bare stub token and
  the harness dies on `ReferenceError: stub is not defined` in a line nobody wrote. The comment above
  `signalTokens()` is worded to avoid that, which is a fact about the instrument worth knowing before anyone
  adds a sentence to it.
- `apps/web/public/styles.css` — the sheet has a second copy for the published assets, and two repository
  tests (`workspace-modal-register-css.test.ts`, `workspace-presentation-css.test.ts`) pin the two to the
  same bytes. Three pushes of this unit edited only the served copy, so `web` and `typecheck (apps/web)`
  were both red on PR #2651 for one shared cause while every local gate stayed green: the unit's gates all
  read `apps/web/styles.css`, and the witness leg could not see the drift either because the preview serves
  that copy. The mirror is now a byte-for-byte copy of the served sheet (578 083 bytes, `sha256 63fe3e87…`,
  11 732 CRLF lines and no bare LF, which is what the sheet itself uses), and the arithmetic gate compares
  the two files before it grades anything. Its negative control was run against the pre-repair mirror and
  reports `FAIL the published stylesheet is the served one, byte for byte` / `ARITH 124/125 … failures=1`,
  so the case is known to be able to go red rather than only known to be green. The same drift was one edit
  away in the fifth repair, which is why the copy is made from the served file rather than typed: the amber
  moved in `apps/web/styles.css` first, and the pair then stood at 578 718 bytes each,
  `sha256 60b7606061a3d4eb7c6eda13308a739c84f9d66fa078fa2c2eff57085bea3f7f`, with
  `cmp` reporting no difference and the gate's first stylesheet case green. The sixth repair moves the served
  sheet again (the token plus the two rules that read it), so the copy was re-taken the same way: both files are
  579 552 bytes at `sha256 2ef8b80102ba9f51a082afa5abf415470160eb7b22a5f0b167aecc7a4eb8c473`, and the mutation
  gate — which rewrites the served sheet and must restore it — ended `restored=byte-identical` with the mirror
  still equal, which is the same check `cmp` gives without needing a second tool.

## The witness that closed the unit — run 50917893445, GREEN

`node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs …/workspace-theme-contrast-v26 --expect=d3a43dfdf…`

```
FILE workspace-theme-contrast-v26/report.json verdict=GREEN status=passed scenarios=12 pass=12 fail=0
     gitHead=d3a43dfdf testedCodeSha=d3a43dfdf capturedAt=2026-12-21T22:48:10.019Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=d3a43dfdf
```

Both jobs succeeded (`plan`, `witness (workspace-theme-contrast-v26.mjs)`); the artifact
`workspace-theme-contrast-v26.mjs-witness-ci-50917893445` is 4 713 023 bytes over 10 screenshots, the preview
server log and the harness log; `exceptions=0 consoleErrors=0 apiFailures=0`. Ten dispatches in total at that point, nine
witnesses and one refused at `plan` for a missing `.mjs` suffix; run 50926476782, recorded below, is the
eleventh and the one that grades the tree this unit lands as.

The claim this row makes rests on two numbers from that artifact rather than on the local arithmetic. The reload
sweep that stopped the previous run graded 30 text pairs on graphite after reload with `offenders=[]`, and its
second-lowest line is the exact element run 50911258153 named: `Not available #cp-details on
<span.cp-detail-value.is-empty> css=rgb(95, 107, 122) painted=#5f6b7a@#f7f9fc=5.14/1surfaces min 4.5`. That is a
served-browser measurement of the repaired placeholder on the paper the red sample landed on, which is why this
unit's sixth repair is closed by a witness instead of by `ws010-colour-check.mjs` alone. And the six default-skin
text sweeps now each measure 45 pairs at the same min 5.14, while the six UI sweeps stand at 4.16 / 9.90 / 9.03 /
6.07 / 7.93 / 7.98 against the 3.0 floor — so classic remains the tightest surface pairing and still clears it.
The white field box (`#5f6b7a` on `#fff`, 5.44:1) stays the one premise of the sixth repair that is arithmetic
only, because the served identity strip renders the transparent variant; it is graded in the test file, and the
next skin sweep that samples a non-identity empty field closes it the same way this one did.

## The witness that grades the tree that lands - run 50926476782, GREEN

```
FILE workspace-theme-contrast-v26/report.json verdict=GREEN status=passed scenarios=12 pass=12 fail=0
     gitHead=832486240 testedCodeSha=832486240 capturedAt=2026-12-21T23:37:45.205Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=832486240
```

The green run above certified `d3a43dfdf`, a commit inside the PR. `origin/main` then moved to `1650b36a8`
(TOOLS-004, another line-5 unit), and taking that into this branch carried seven `apps/web` paths - among them
`workspace-activity-details.ts`, the file that renders `#cp-details`, which is where the sixth repair's
empty-state placeholder paints. From that moment the run that closed the unit described a DOM the PR no longer
ships, so the harness was dispatched again on the merge commit `832486240` rather than the row being promoted on
the older certificate.

The merged tree paints what the first green tree painted: 45 text pairs per skin at min 5.14 with `offenders=[]`
on all six skins, UI minima 4.16 / 9.90 / 9.03 / 6.07 / 7.93 / 7.98 against the 3.0 floor, and the reload sweep at
30 pairs over the same eight containers, the repaired placeholder still reading
`css=rgb(95, 107, 122) painted=#5f6b7a@#f7f9fc=5.14/1surfaces min 4.5`. Another line's expense and job-service
panels therefore move nothing in this row's paint, which is the finding, not a formality: the promotion rests on
the merged head, and `832486240` is a merge commit, so landing #2651 with a merge - not a squash - leaves the
witnessed head an ancestor of `main` by id. Docs-only commits sit above it, proven empty under `apps/`, `src/`,
`tests/` and `shared/`.

Every local gate was re-measured on that merged tree before the dispatch spent a queue slot:
`workspace-contrast.test.ts` 26/26, `ws010-colour-check.mjs` `ARITH 495/495 failures=0`, `ws010-ink-mutants.mjs`
`RESTORED exit=0 sha=true`, `ws010-run-eval-bodies.mjs` 20 bodies / 0 runtime errors / 6 of 6 plants caught,
`ws010-alias-control.mjs` `RESTORED sha-equal=true (2ef8b80102ba)`, the published sheet byte-equal at 579 552 B,
and `line5-closure-census.mjs` `GREEN` at `register=82 rows, line-5 verified=15`.

## Scripts here

- `ws010-colour-check.mjs` — arithmetic gate for the helpers the live walk uses; reads the harness
  out of `apps/web/e2e/`, so it needs no browser and no server. Its first stylesheet case compares
  `apps/web/styles.css` to `apps/web/public/styles.css` before any ratio is graded, because a gate that reads
  only the served copy stayed green through three pushes of the mirror's drift.
- `ws010-run-eval-bodies.mjs` — static+executive check of every in-page callback in the harness;
  takes the harness path as its argument.
- `ws010-ink-mutants.mjs` — the twenty-one pairing mutants above. It resolves the repo from its own
  location, edits `apps/web/styles.css` for the length of one run, and restores it byte-identically;
  do not run it beside another job that touches the stylesheet. The four ring needles are lifted out of
  the shipped bytes rather than retyped here, because the block carries an explanatory comment and a
  hand-copied needle would report a mutant that does not exist.
- `ws010-alias-control.mjs` — the two plants that show the painted read can actually go red: an aliased
  bar token and a colour keyword, each lifted from the shipped declaration rather than typed, each expected to
  take the gate to 17 named failures and leave the sheet byte-identical (`RESTORED sha-equal=true`,
  `NEGATIVE CONTROLS FIRED`). Same warning as the mutant runner: it writes the stylesheet for one run.
