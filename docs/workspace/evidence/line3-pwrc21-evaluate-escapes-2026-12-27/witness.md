# PWRC-21 — the witness was rewriting the labels it read, in four harnesses; PR #2871

Unit branch `line3/pwrc21-evaluate-escapes`, cut from main `0ff667ab9` (#2865, PWRC-20) and rebased onto
`cd1cf7edc` (#2869), decision register **D-734**. No product file changes: this unit edits four witness harnesses
and one corpus guard, and the whole claim is about the instruments.

## The artifact PWRC-20 promised, read verbatim

Dispatch `line5-browser-witness.yml -f harness=project-website-v26.mjs -f sha=0ff667ab96eca914acf00c688c0f9527b44e9a3b`,
run **52045090589**, artifact `project-website-v26.mjs-witness-ci-52045090589`. `status=failed`, `passed 0 /
failed 1`, `gitHead=testedCodeSha=0ff667ab96eca914acf00c688c0f9527b44e9a3b`, `capturedAt=2026-12-27T02:35:55.670Z`,
scenario 01 `at=2026-12-27T02:36:02.585Z`, `exceptions=[]`, `consoleErrors=[]`, `apiFailures=[]`. The error text,
from `witness.json`:

```
Error: ASSERTION_FAILED: graphics legend is "Graphic", not "Graphics"; the same read held
"<legend>Graphics</legend>"; settle reads [{"ms":0,"graphics":"Graphic","graphicsHtml":"<legend>Graphics</legend>",
"reports":"Report"},{"ms":200,"graphics":"Graphic","graphicsHtml":"<legend>Graphics</legend>","reports":"Report"}];
painted {"painted":{"groups":1,"legendOuter":"<legend>Graphics</legend>","legendNodes":["3:\"Graphics\""],
"legends":["General","Topics","Graphics","Reports"],"groupHead":"<fieldset data-pw-graphics=\"\">\n
<legend>Graphics</legend>\n ...","scripts":["/dist/main.bundle.js","/dist/global-assistant-launcher.bundle.js"]},
"served":{"status":200,"url":"http://127.0.0.1:34915/dist/main.bundle.js","bytes":6721388,"graphicsPlural":10,
"graphicSingular":0}}
    at assert      (apps/web/e2e/project-website-v26.mjs:76:25)
    at assertLegend (apps/web/e2e/project-website-v26.mjs:295:3)
    at async       (apps/web/e2e/project-website-v26.mjs:432:7)
```

## What those numbers establish

1. **The page held the plural at the moment of the read.** `groups: 1`, `legendOuter: <legend>Graphics</legend>`,
   `legendNodes: ["3:\"Graphics\""]` — one text node, not an element, not an entity, and all four legends
   `["General","Topics","Graphics","Reports"]` are plural, so there was no short caption elsewhere to walk into.
2. **The bundle still holds no singular.** `graphicsPlural: 10`, `graphicSingular: 0` over the 6,721,388-byte
   `main.bundle.js` the page reported running, and `apps/web/src/workspace-project-website.ts:388` is the panel's
   only producer.
3. **The two settle reads agreed on the wrong value.** `ms` 0 and `ms` 200 both answered `"Graphic"` and
   `"Report"` — while each carried `graphicsHtml` with the plural in the same reply. PWRC-20's settle rule cannot
   catch this because the two reads run the *same* script; agreement was never evidence of a settle.
4. **D-732's table chose its row.** Of the three causes the instrument was built to separate, the middle one —
   `observed="Graphic"` with same-read `<legend>Graphics</legend>` → *the read pipeline shortens the value, and the
   harness is the defect* — is what the artifact states. So the four reds on ledger row 86 (51898904977,
   51929978959, 52028346353, 52045090589) were never four views of a product defect, and D-728's tail claim that
   «the value comes from the served page rather than from a string anyone wrote» was right about the page and wrong
   about what the witness compared it to.

## The mechanism, measured one letter at a time

`dialogState` builds its page script inside a template literal. A template literal resolves escapes before the
page sees a character, so what the file shows and what the page runs are different programs. Measured by handing
each letter to the template-literal rule itself — one backslash plus one letter, resolved the way the engine
resolves it — which is the same table the new leg asserts against:

| written | the page receives | as a regular expression it means |
|---|---|---|
| `\s` `\S` `\d` `\D` `\w` `\W` | the bare letter `s` `S` `d` `D` `w` `W` | a literal character class, not whitespace |
| `\b` | U+0008 (backspace) | a control character, not a word boundary |
| `\B` | the letter `B` | a literal `B` |
| `\p` `\P` | the letter `p` `P` | a literal, not a Unicode property |
| `\n` `\t` `\r` | a newline, a tab, a carriage return | exactly what the author asked for — not convicted |

So `.replace(/\s+/g, " ")` arrived as `.replace(/s+/g, " ")`, which deletes the letter `s` and leaves every real
whitespace run alone. Reproduced from the shipped text against a fake host — the CDP contract
`apps/web/e2e/nav-flyout.test.mjs` uses — the pre-repair read returned:

- `"Graphic"` off `<legend>Graphics</legend>` and `"Report"` off `<legend>Reports</legend>`;
- `"Ri k Regi ter" + "\n" + "      3 row( )"` off the report stamp `Risk Register 3 row(s)` — the newline and the
  indent surviving is what a collapse that collapses nothing looks like, and it is the fingerprint that separates
  this defect from a genuine whitespace race;
- `"R-AIW-1\n      Mitigate   lip"` off the AIW risk row in `preview-e2e.mjs` — `strip` losing its `s` too.

Nothing about those answers looked broken. Each is a trimmed string that still reads like a label.

## Corpus census, not a guess about scope

The scan `apps/web/e2e/harness-selectors.test.mjs` now ships walks every `.evaluate(...)`/`.evaluateHandle(...)`/
`.waitFor(...)` template in `apps/web/e2e/*.mjs` except the test files, honouring escapes, `${}` nesting and nested
backticks, and judges only the segments the page receives verbatim (inside `${}` the characters are Node's own
code, where `/\\s+/g` is a regex literal written the ordinary way, so the scan cannot convict the idiom it protects):

```
harness sources scanned: 175; evaluated templates walked: 3880
origin/main convictions: 12
  dictionary-codes-v26.mjs:235 \s
  dictionary-codes-v26.mjs:236 \b   (x4)
  preview-e2e.mjs:708 \s
  project-website-v26.mjs:169 \s   :179 \s   :187 \s   :195 \s   :198 \s
  top-down-estimation-v26.mjs:1443 \s
worktree convictions: 0
```

What each one was doing to its scenario, all four verified against the shipped bytes:

- `project-website-v26.mjs` — the red above, plus the two notes and the two table-cell readers in the same
  template; the three already-correct reads at `:144`, `:156`, `:161` show the file knew the form.
- `dictionary-codes-v26.mjs:235` — `/max\s*length/i` became `/maxs*length/i`, which matches a glued `maxlength`
  and misses "Max Length"; `:236`'s `/\bdelete\b|\bremove\b/i` became four backspace-delimited literals that can
  never match painted text. Scenario 09 claims the *absence* of controls Help draws and this contract cannot store,
  so both counts were vacuous: they could only ever report 0, and the absence was recorded without looking.
- `top-down-estimation-v26.mjs:1443` — the `waitFor` predicate `!/:\\s*—/` lost its class, so the pattern became
  `/:s*—/`, which never matches the placeholder `: —`. The predicate was therefore true on the first poll and the
  30-second budget was never spent waiting for the server's Estimated Units.
- `preview-e2e.mjs:708` — the AIW risk row read every `textContent` through the eaten collapse, rewriting `s` in
  whatever it read back.

## What this unit changes

Twelve escapes over four harnesses, each a single-character change in a page-side regular expression:
`project-website-v26.mjs` 169/179/187/195/198, `dictionary-codes-v26.mjs` 235/236 (four `\b`), `preview-e2e.mjs`
708, `top-down-estimation-v26.mjs` 1443. No selector, no expectation, no assertion, no scenario count moves. The
file still ends with a bare `await main();` so `tests/test_pwrc20_legend_trace.py`'s export-seam rewrite keeps
working.

`apps/web/e2e/harness-selectors.test.mjs` gains a block (3,696 → 4,214 lines, five tests) whose first leg is the
scan above and whose remaining legs are behavioural, so the guard is not the only thing asserting the fix:

1. *no witness harness ships an escape its own evaluate template eats* — the corpus scan, 0 convictions.
2. *the eaten-escape scan is not vacuous* — house rule for every scan in this file: it must convict the text the
   unit repaired and clear the shipped harnesses, on a needle the corpus guard reads from the file itself.
3. *the shipped dialogState hands the page the read the file says, and the labels survive it* — resolves the real
   template's raw text the way Node does, runs it on a fake dialog, and requires `"Graphics"`, `"Reports"`,
   `"Risk Register 3 row(s)"`, both notes, both table cell sets, the heading and the notice; then the mutation
   control (`script.split("\\s").join("s")`) reproduces run 52045090589's values from the same host, so the red is
   re-created here rather than quoted from a run.
4. *the other three witnesses now hand the page the pattern their file shows* — dictionary-codes' two probes
   matching what Help draws, top-down's gate refusing the placeholder and accepting the painted number, and
   preview-e2e's AIW row keeping its `s`.
5. Unmapped selectors on the fake host throw (`FAKE_HOST_MISSING_*`), so a future read cannot pass by being ignored.

## Gates on this tree

- `node --test apps/web/e2e/harness-selectors.test.mjs` — **71 tests / 71 pass / 0 fail** (66 on the landed tree;
  this unit adds 5).
- `py -m pytest tests/test_pwrc20_legend_trace.py -q` — **9 passed**, PWRC-20's legs unaffected by the repair.
- `node --check` clean on all four repaired harnesses.
- `preflight-witness-hooks.mjs`, run on the `origin/main` copy and the repaired copy of each file with the same
  `apps/web/src` root: identical stale profiles (project-website 1, preview-e2e 122, dictionary-codes 1,
  top-down 4), which is the testable form of "this diff added no selector and lost none". The project-website
  finding is the pre-existing `STALE: value="admin"`, painted by `src/construction_pm/preview/server.py:988-990`
  outside the tool's scan root.
- `line5-closure-census.mjs` — GREEN; `LINE5_CENSUS_CONTROL=1` — `CONTROL PASS: all 9 planted falsifications were
  refused`.
- `apps/web`: `npm run typecheck` — `tsc --noEmit`, exit 0. `npm test` reached its seventh suite and stopped
  there: `e2e/ram-instrument.test.mjs` failed its `control=block_differ` replay with `RAM_CONTROL_REFUSED
  differing pair did not print REFUSED`, on a file this unit does not touch, and the same file passed on the
  re-run below. Every suite before it ran and passed — `tsc -p tsconfig.test.json`, `tsx --test src/*.test.ts`,
  `preview-server`, `identity-bridge`, `identity-source`, `harness-selectors`, `witness-control`, `witness-boot`.
  The five e2e suites other than `harness-selectors` were then run on their own: **61 tests / 61 pass / 0 fail**. `witness-teardown`'s
  held-profile leg failed once on this Windows host and passed on the same re-run; both flaked files are outside
  this diff, and CI's Ubuntu lane is the authoritative gate.
- `register-run-claims.mjs --check` on this tree: `register 140 rows, 153 citations, 133 distinct runs, 0 cited
  runs absent from the map`, `14 claims, 0 rows refusing`, `0 unresolvable, 0 ambiguous`; `--control` exits 0.
- `py -m pytest tests/test_register_evidence_citations.py tests/test_register_run_claim_gate.py
  tests/test_help_quote_pairing.py tests/test_matrix_row_shape.py tests/test_src_citation_coverage.py
  tests/test_pwrc20_legend_trace.py -q` — **54 passed**; `tests/test_e2e_harness_register_census.py
  tests/test_witness_ci_boot_contract.py tests/test_help_coverage_matrix_check.py -q` — **46 passed**.
- Line endings: the six files this unit writes carry 0 bare LF (project-website 791, dictionary-codes 891,
  harness-selectors 4,214, preview-e2e 12,988, top-down 1,959, this pack 154 lines, all CRLF).

## What this does not claim

It does not re-book anything. Register row 86 stays at six scenarios until the green witness this repair earns
says otherwise (HS-024: a red artifact books nothing), matrix line 129 keeps `WIRED_WRITE`, section 2.1 gains no
row because no requirement row changes status — the same call D-732 made — and PUB-001b's owed browser leg stays
owed. It does not claim the four harnesses are now correct in general: it claims that 3,880 evaluated templates in
this corpus contain no page-side escape that resolution removes, and that the reads which produced run
52045090589's payload now hand the page the patterns the source shows. The next artifact is a dispatch of
`project-website-v26.mjs` on the landed sha; its scenario 01 pass details carry `legendReads`, so a green run keeps
this proof rather than losing it.
