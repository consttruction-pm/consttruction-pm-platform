# ADM-004n evidence bundle — the organization's Admin Preferences row, witnessed in a served browser

Booked on `enterprise/adm-004n-app-wide-prefs-ui` for matrix section 2.1 row ADM-004n, decision entries D-721 and
D-722, and register row `adm004n-application-wide-prefs-v26`. Every figure in those three places comes out of a
file in this directory, and `bundle.py` here refuses to finish if a booked cell cites a name this directory does
not carry and the tree does not track.

The unit is a client contract, a dialog control and a served walk, so the bundle keeps the instrument of each
measurement rather than a narrative of it:

- `rebook_facts.py` reads the walk artifact, the contract transcripts, the plant transcript and the documentary
  files themselves and prints the fact table every booked figure comes from; `rebook_facts.json` is that table and
  `rebook_docs.py` stamps the register cells, the matrix cells and the D-722 sentences out of it — cell-index and
  section-marker replacement in each file's CRLF, re-runnable, refusing to leave any token of its own stale list
  inside this unit's row. The section markers matter: an exact-string restamp can only ever match the head it was
  written at, and main landed under this branch repeatedly while the row was being booked.
  The register's evidence cell is the one booked place this unit does not own: once the witness run existed,
  `scenario-register-row-sync.mjs --apply` re-scored the row from `witness_ci51328166350.json` and rewrote that cell
  to `github-actions run 51466758584 (line5-browser-witness)` with root_cause `verified-ci-witness`, which is
  what every other CI-stamped row in the file reads. `verify_head_claims.py` was asking the cell for a transcript
  filename, so `patch_booked_cell.py` re-points that one question at the stamp the tool writes - a stronger claim
  than a filename - while the matrix row and the harness header keep naming `witness_ci51466758584.log` and
  `witness_ci51466758584.json` where prose is hand-written.
- `fix_cites.py`, `header_final.py`, `header_walk.py` and `fix_harness_cites.py` are four prose repairs the rebases
  and a citation census forced. The first re-attributes the Help
  claim this unit's own booking had overstated: printed p. 5 of 49 names three of the dialog's eight General
  settings — the code separator, the starting day of week, and the default activity duration with its note that a
  change reaches only later activities — not all eight, and the eight paint as 9 inputs because the
  duration takes a number and a unit. The second stamped the harness header with the walk that was then booked, and
  was itself superseded twice, which is what the third exists to stop: `header_walk.py` re-points the header at
  at the booked transcript and artifact in this directory (`witness_ci51466758584.log` beside `witness_ci51466758584.json`) and
  takes the head sha out of it altogether,
  because a sha written into a tracked file under `apps/web/` invalidates the pass that measures the head it names.
  The same script drops two claims this bundle cannot evidence — a run 26 against run 28 marks comparison and a run
  19 mark sequence, neither of whose artifacts survive — and rebuilds the repaint-gap sentence as a census of the
  transcripts that do. It then applies the second rule the unit learned the expensive way, which is that a tally the
  run is free to change belongs in the artifact for the same reason a head sha does: the header quoted
  `paintsAfterSave` and `bodiesAfterSave` from the pass it was written at, and `test(e2e): keep ADM-004n's harness header on figures a rerun cannot move` records the move
  that made those sentences false on a tree whose product did not change — 2 paints, 1 mark and 1 gap read for the pass it replaced
  against 6 paints, 3 marks and 0 gap reads for the booked one. The witness for that pair is the commit message, not a second artifact:
  nothing of the earlier pass survives, so the booking says so and points at the six transcripts that do, which read
  run 26 read 1, run 27 read 1, run 28 read 0, run 29 read 1, run 30 read 0, run 31 read 1, ci run 51310474236 read 0, ci run 51320608687 read 0, ci run 51328166350 read 0, ci run 51456460075 read 0, ci run 51466758584 read 0 for the same line of harness output. So the header now quotes only figures the
  scenarios assert to a constant, each cited by the harness line that asserts it — every `:NNNN` anchor derived from
  the file rather than typed, corrected by the rewrite's own line delta and iterated to a fixed point — and names the
  sampled fields while leaving their values to `witness.json`; 4 of the kept runs logged a post-write read landing in a gap,
  `run 26`, `run 27`, `run 29`, `run 31`. Re-running it after any later pass prints ALREADY-TRUE only while the header still matches the
  artifact. The fourth repair is the harness's own docstring, which printed three scratch paths: two of them are
  instruments this directory
  ships, so they now name this directory, and the third was another unit's transcript in a folder that no longer
  exists, so the sentence keeps its attribution and drops the path. That script then censuses every file name the
  harness cites and fails on any that no tracked file, this directory, or `bundle.py`'s own output can resolve.
- `sync_anchors.py`, `sync_anchors3.py` and `move_backend.py` re-point the source anchors each rebase moved, and
  `audit_anchors.py` with `audit_anchors.log` opens every anchor the two decision entries cite and prints the line it
  points at, which is the only check that catches a citation whose file moved underneath it. `sync_anchors3.py` additionally reads each
  old number at the old head before it replaces it, because the instrument that only proves a line exists let a
  `workspace-view.ts` anchor stand for a `main.ts` fact.
- `rebase16.log` is the record of the rebase that moved it a third time, in two legs: main took #2773 and #2782
  first, then #2779 while the first leg replayed, so the branch was rebased twice before it was whole. Five stops
  collided in the e2e register and one in `scenario-register-row-sync.mjs`, where main's HS-014 harness list and this
  unit's entry met in one hunk; `resolve16.py` kept both, and `node --check` reads the result. This is the rebase
  that put `src/construction_pm` under the walk, which is why the booking sits on a fifth witness run.
- `rebase15.log` is the same record for the rebase that moved the booking again: main took #2778 and #2780 while
  the PR sat open, the same matrix row collided at five stops, and `resolve15.py` took each one by union so neither
  this unit's restamp nor line 2's row was deleted by a paste. It is also why the fourth witness run exists.
- `rebase14.log` is that rebase's own transcript: which files collided at each of the four stops, and which
  resolver was called for each. The booking crossed fourteen rebases, so the record of a stop where main's restamp
  and this unit's row met in one hunk is evidence rather than recollection.
- The three rebase conflict resolvers keep a hunk from silently deleting a booking. `resolve_adm.py` handles the
  register TSV, where both sides only append. `resolve_top.py` handles the matrix hunk, where the shape is harder:
  main lands its own date-led rows and restamps another line's row in the same place, and every row in the hunk opens
  with the same date, so a resolver keyed on the first cell either drops main's restamp or buries this unit's row -
  and, once, did leave two ADM-004n rows under one ID, which is why it now refuses a section holding a second copy of
  the row it writes. `resolve_union.py` takes `scenario-register-row-sync.mjs` as a union of both sides' harness names
  and then runs `node --check` on the result, because deleting three marker lines is only a proof if the file still
  parses.
- `mutate_dialog.py` with `plants_run26.log` and `plants_final.log` are the nine mutation plants, on the head the
  first walk served and again on dbb098758, each naming the legs it reddens and stamping the sha of the files it
  restores; `gap_read.py`, `count_marks.py` and `view_currency_probe.py` measure what the served browser showed and
  the 207 fake-host legs could not. `count_marks.py` is the instrument that *made* the harness report
  a tally, by patching the observer; `read_marks.py` is the one that reads a tally back out of a shipped artifact, and
  `marks-census.log` is what it prints - head, rebuild evidence, the three source blobs at that head, and the
  paint/mark/gap triple, for every `witness*.json` in this directory's making, plus the repaint-gap line census over
  every kept `witness_run*.log` and a verdict on whether the surviving artifacts are one generation or two. The
  distinction is not pedantry: the
  header cited the patcher as the reporter, which is a citation no reviewer could follow, and the header's own rule
  (no run-dependent figure in a tracked comment) needed the reporter to exist before the figure could be left to the
  artifact.
- `drift_control.py` with its transcript reads the coverage gate closed on the tree this row is booked on: regenerating the matrix over it differs from the committed file in 0 of 974 topic rows, so no evidence span moves and no rollup status changes. The drift this branch used to carry was main's restamping of spans under bookings written before its merges landed; rebase #15 put this branch on the tip that carries those repairs, and the census is the measurement that says so rather than this prose. `build-help-coverage-matrix.mjs --check` exits 0 on the same tree.
- `witness_run17.log` and `witness_run20.log` are the earliest walks kept, and each is kept because it is a red.
  Run 17 is the one that caught the sampler's first blindness — `the save remounted the window without the observer
  seeing a single mount` — which is why the harness counts added nodes with a MutationObserver instead of polling.
  Run 20 is where scenario 05 had been passing
  for the wrong reason, and that run's first failure — `the stale save was not refused with the conflict code`,
  with the dialog answering that the defaults saved — is what forced the scenario to open the tab before moving the
  row under it. `witness_run24.log` through `witness_run31.log` are every served walk after it, including run 25,
  which reddened scenario 02 on the instrument's own loading-gap read; 4 of them logged a
  post-write read landing in a repaint gap: `run 26`, `run 27`, `run 29`, `run 31`. The booking is no local walk at all: `witness_ci51466758584.json` is the artifact Actions run 51466758584 served at `dbb098758`, fetched by `fetch_ci.py`, and no `witness_run*.json` in this directory is its bytes, because every local pass predates the head the lane rebuilt. `witness_final.json` is therefore the disagreement rather than the booking: `read_marks.py` prints the pair the header used to quote straight out of the artifacts that hold it: the booked witness `witness_ci51466758584.json` (head dbb098758) recorded 6 paints, 3 marks and 0 gap reads where `witness_final.json` (head ae7d81b07) recorded 2 paints, 1 mark and 1 gap read, on identical source blobs and on harness bytes that are equal once their comments are stripped - so one instrument on one product gave two answers, which is the shape of the sentence `test(e2e): keep ADM-004n's harness header on figures a rerun cannot move` had to take out of the file The CI transcripts read run 26 read 1, run 27 read 1, run 28 read 0, run 29 read 1, run 30 read 0, run 31 read 1, ci run 51310474236 read 0, ci run 51320608687 read 0, ci run 51328166350 read 0, ci run 51456460075 read 0 and ci run 51466758584 read 0 for the gap line, and `preview_ci51466758584.log` is the request log of the preview that served the booked walk, so the lane's own traffic is checkable apart from this prose too: 2 values across 11 transcripts, all of it printed by `read_marks.py` into `marks-census.log`.
  The booked walk is
  `witness_ci51466758584.log` at `dbb098758` (the Actions witness of run 51466758584), whose artifact is kept here both as
  `witness_ci51466758584.json` and, under the name the row cites, as `witness.json`; the local walk that found this
  unit's three product defects ships beside it as `witness_final.log` with `witness_final.json`, booked as the earlier
  pass it is. `frames-index.txt` lists the screenshots the booked run filed by name, size and sha256 without shipping
  the pixels.
- `final_pass.sh` is how the local generations were produced in one serial chain — build, walk, typecheck, contract
  legs, selector audits, plants — which is why each local transcript prints the head it measured instead of relying
  on the booking to remember it. That matters more than once: the contract legs and the plants ran on checkouts the
  rebases rewrote out of the branch, so the row cites `legs_head.log`, `plants_final.log` and `typecheck_final.log`
  rather than a sha a reviewer cannot open from this PR, and `verify_head_claims.py` fails any booked place that
  prints a commit token which is not an ancestor of the head being merged.
- `fetch_ci.py` is how an Actions witness becomes a booking: `gh run download` nests the artifact directory or
  flattens it depending on how the run packed the archive, the transcript lands beside the harness
  directory rather than inside it, and the script copies the pair into the scratch directory under the names
  `rebook_facts.py` looks for, prints what each one claims, and refuses a run whose `gitHead` is not the commit it
  says it served. Five such witnesses ship here, one per head this unit's booking moved across, with the preview
  request log of the booked one.
- `docs_final.py` with `docs-final.log` runs the documentary gates in order — builder `--check`, the four pytest
  legs, the SC-30 citation census taken twice on this tree, the ledger census read out of both heads — and
  `census-before-booking.txt` against `census-after-booking.txt` is that census showing the booking moved no
  citation bucket. `verify_head_claims.py` proves the claims a restamp can quietly falsify: that the only file
  under `apps/web/` between the walked head and the merged head is the harness, that its two revisions strip to the
  same executable bytes, that the three source blobs the row prints are the tree's own, that every nine-hex token the
  booked places print resolves to an object here, and that every token that resolves to a *commit* is an ancestor of
  the head the PR merges - the last being what catches a sha a rebase rewrote out of the branch while the object
  itself still sits uncollected in the store. It also asks each booked place for the citation that place actually
  makes - the matrix row for the three product blobs beside the sentence that claims them, the register row for the
  head and witness it books, the decision entries for bundle transcripts only - so a template that starts quoting a
  head sha in the prose lane that is meant to outlive a rebase fails here instead of landing.
- `ledgercensus.py` and `ledgercensus.log` read the Help-topic buckets out of `HEAD` and `origin/main`, which is
  what lets the row say the ledger is one blob on both heads instead of asserting it. `rebook_facts.py` goes
  further for the row's own sentence: it takes the Administrative Preferences family out of the ledger's
  `help_section` column rather than typing row numbers, prints the buckets out of the blob, reads the census D-720
  booked out of that entry's own text, and diffs the two - then it asks `git log` for the commits between
  `origin/main` and `HEAD` that touch the ledger path, which must be none. The row therefore prints the census at this head and names what moved since - DOCUMENTED_DIVERGENCE 1 to 2, PARTIAL 91 to 90 - with the ledger's last writer being `f2e15cac3 CB-63c: row 186 moves on artifact 51287311747, not on the local suites (#2765 follow-up) (#2770)`, which is not a commit of this unit.
- `scratch-account.txt` is the census of this directory's own leftovers: every file in `D:/Temp/adm004n` that
  the bundle does not carry, each with the reason it is not evidence for the row, produced by `bundle.py` and
  asserted to cover the whole remainder. A bundle that thins a directory silently cannot be audited.
- `verify_bundle.py` is the second opinion on `digests.txt`: it re-reads every recorded digest from the git index,
  then corrupts one hex digit of one entry and must report exactly that path. A verifier that cannot fail is not
  verifying.

Line endings: with the repository at `core.autocrlf=true`, a plain checkout would rewrite the bytes of a `.log` or
a `.py` and make every digest describe something that no longer exists, so `.gitattributes` takes the whole
directory out of line-ending conversion (`* -text`). Nothing compiled is kept: these instruments import each
other, so a `__pycache__` directory appears in the folder while they run, and a `.pyc` is not evidence of
anything.
