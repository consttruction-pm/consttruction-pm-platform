# V26 Help-parity audit instruments

These are **audit-only** scripts. They are not product code, they are not imported by the app, and
they are not part of any CI job. They exist so that the rows in
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md` / `.tsv` can be re-derived from the same
runtime, and so a reviewer can see exactly how each verdict was produced. Nothing here modifies the
repository's own `apps/web/e2e/*-v26.mjs` specs.

All paths assume they are run from the audit working directory with the repository checkout at
`repo/`. Raw output is committed under
`docs/workspace/evidence/v26-keyboard-parity-2026-12-01/`.

| script | purpose | output |
| --- | --- | --- |
| `probe-v2.mjs` | one Chrome, four phases: bilingual shortcut-search passes (`PHASE=search`, `PASS=default\|en\|en-reload\|fa-reload`, `CHUNK=1\|2`), direct-chord probes (`PHASE=keys`), English menu model + 19 Alt-cascade probes (`PHASE=en`) | `stage23b/*.json`, `stage23b/*.tsv`, `*-DONE.json` markers, `fatal-*.txt` |
| `probe-reach.mjs` | capture-phase + bubble-phase `keydown` listeners; decides `BROWSER_OWNS_KEY` / `CUBI_HANDLES` / `SEEN_NOT_HANDLED` for each chord and for each documented Alt-cascade | `reach/reach.json`, `reach/reach-cascades.json` |
| `probe-context.mjs` | precondition-controlled re-test: the Edit family with one activity row selected, the New/Open/Undo/F9 family with a grid cell focused, F10 with an editor open; records the runtime shortcut dialog rows (27, with 9 unavailable) and intercepts native dialogs through `Page.javascriptDialogOpening` | `context/*.json` |
| `run-probe-serial.sh` | serialized driver. The host has ~3.2 GiB free RAM and two concurrent headless Chromes make CDP return `DevTools socket closed`, so this runner never starts a second browser: it waits for an idle slot, retries a phase up to four times, and kills only its own `node`/`construction_pm.preview`/`chrome --headless=new` processes | - |
| `analyze-stage1.mjs` | joins the batch suite log with the isolated per-spec logs and the specs' own JSON artifacts, extracts scenario-level PASS/FAIL/SKIP, and attributes each failure to a test-side or product cause | `stage1-status.tsv/.json/.md` |
| `build-key-matrix.mjs` | joins `help-key-register.tsv` (Help side) with `cubi-shortcut-catalogue.tsv` (static side) and every runtime probe, assigns one of the six audit statuses per row, and emits the matrix plus the search matrix | `matrix-keys.tsv`, `matrix-keys.md`, `matrix-search.tsv` |

## Reproduce

```bash
# stage 2/3 probes (one browser job at a time - the driver enforces it)
bash run-probe-serial.sh

# stage 4 matrix
node build-key-matrix.mjs          # writes matrix-keys.tsv/.md, matrix-search.tsv

# stage 1 suite classification, isolated per-spec re-run
bash "$WORK/run-isolated.sh" e2e-isolated/specs.txt
node analyze-stage1.mjs            # writes stage1-status.tsv/.json/.md
node build-stage1-doc.mjs          # writes docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.{md,tsv}
```

`analyze-stage1.mjs` carries a `SPEC_ATTR` table: five scripts are attributed by reading the
assertion call site against the product source and the commit that moved it, because the assertion
text alone does not show whether the product or the spec is stale.

## Known instrument limits (recorded, not hidden)

* `probe-v2.mjs` writes each phase's JSON immediately, so a crashed phase still leaves partial
  evidence; `*-DONE.json` distinguishes a complete pass from a backfilled one.
* The login flow strips `?lang=` (`/app` redirect), so a locale can only be pinned through the
  in-app `[data-workspace-language]` select; passes that need English therefore reload after
  switching, and the `fa-reload` pass proves the state returns to Persian.
* Cascade verdicts are conservative: `MENU_ONLY_NO_EXECUTION` means the popup opened and the second
  letter only moved focus. A row is never marked `MISSING` on mechanism alone - unprobed letter pairs
  stay `PARTIAL` with `evidence_basis = MECHANISM`.
* Chromium never owns any of the tested chords here; the reach probe proves the keydown reaches the
  document, so a "no effect" observation is a CUBI observation, not a browser artifact.
