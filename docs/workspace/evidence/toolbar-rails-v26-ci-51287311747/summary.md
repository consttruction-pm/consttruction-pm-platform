# CB-63b witnessed in CI: toolbar-rails-v26, 48/48 on the main tip

- Workflow: Line 5 browser witness (full-stack preview), run **51287311747**, `line5-browser-witness.yml`,
  dispatched on `main` with `sha=2df0f7181406d5765eb9a5b9df5cbdb5ecec93d5` and `harness=toolbar-rails-v26.mjs`.
- Job `witness (toolbar-rails-v26.mjs)`: every step success, including "Pin the tested commit",
  "Gate the artifact on the tested commit" and "Upload witness evidence". 2026-12-23T08:31:17Z to 08:35:41Z (4m24s).
- Artifact (`toolbar-rails-v26.mjs-witness-ci-51287311747`, 10,759,710 bytes) committed here: `evidence.json`,
  27 screenshots and `toolbar-rails-v26-ci-51287311747.log.txt` (30 files in all, counted with
  `git ls-tree -r --name-only` on the tree that carries them) (the harness's own stdout, renamed to the
  `logs`-style suffix this repository's witness directories use).
- Report: `status=passed`, `scenarios=48`, `passed=48`, `failed=0`, `exceptions=[]`, `consoleErrors=[]`,
  `apiFailures=[]`, `gitHead=testedCodeSha=2df0f7181...` - the head equals the commit the register row claims,
  which is what `scenario-register-row-sync.mjs` re-checks instead of trusting this file.

## What this run covers for CB-63

The five scenarios the icon menu was scored on, from `apps/web/e2e/toolbar-rails-v26.mjs`:

| record line | scenario |
| --- | --- |
| :1252 | the icon menu's Name field renames the rail button it was opened on |
| :1314 | Begin a Group and the style choices change both the rail and the menu's own checkmarks |
| :1334 | two icons of one toolbar keep two different styles across the reload that stores them |
| :1359 | the icon menu's Reset restores that icon's name, style and group and nothing else |
| :1372 | Reset Toolbar still restores the whole toolbar, including an icon the per-icon Reset never touched |

The two earlier attempts at this witness are kept as history rather than hidden: run 51266875169 on `073fad7ce`
and run 51272163320 on `2f0be5c4b` each died at 32 of 33 on the assertion at `:1264-1298`, because the read
waited for any `.cp-tool-menu` instead of the anchored one and compared the checked style to a constant rather
than to the toolbar default the served page reports. CB-63b (#2765) fixed the record, not the rail.

## What this run does not prove

- Help's caption wording: CUBI prints "Default Style (Icon)" and "Text Only" where pages.txt:2506/:2508 print
  "Default Style" and "Text Only (Always)".
- That "Default Style" clears the override: `setButtonStyle` writes an explicit icon style
  (`apps/web/src/workspace-toolbar-config.ts:455`), so inheriting the toolbar default takes Reset.
- Help's Delete as removal: CUBI's row sets `visible:false`; that half is scored on row 184 of
  `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`, not here.
- Line 3's context-menu matrix: `docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md:167-169` still carries
  toolbar-scoped `rail-style:+text` evidence for these rows and needs that line's own probe to regenerate.

## Records this run moved

- `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` row 72 (`toolbar-rails-v26`): 46+0-46 on `714a139ea`
  became 48+0-48 on `2df0f7181`, written by `--apply` only.
- `docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs`: the `toolbar-rails-v26` pin moved 46 to 48.
- `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` row 186 (`Customize a toolbar icon`, printed
  p.50): PARTIAL became DOCUMENTED_DIVERGENCE, because the open half was the witness and the witness is green;
  the two divergences named above stay, with their citations.
