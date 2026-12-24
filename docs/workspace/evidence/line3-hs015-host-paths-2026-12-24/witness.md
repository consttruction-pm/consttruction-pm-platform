# HS-015 - the audit's own tools were re-runnable only on the machine that wrote them

Line 3 / Help-and-coverage audit. Unit HS-015 removes every one-machine user-profile path from the live line-3
tooling, and gates that none comes back. No product behaviour, no harness, no register row changes here.

Head `ba6215679`, on main `8f4cd94db` (#2779, HS-014).

## 1. What was measured

With this unit's own detector (`HOST_PATH = [A-Za-z]:[/\\]+Users[/\\]`, four tool roots, six code suffixes) over the
parent head `855ed2fdd`: **24 occurrences in 22 of 280** code-suffixed files.

| files | shape | consequence off that host |
| --- | --- | --- |
| 15 of the 16 `docs/qa/tools/v26-help-parity-audit/run-*.sh` drivers | `REPO="…/Documents/Qoder/2026-12-01/23d99f44/repo"` (and `run-probe-serial.sh`'s bare `cd` + relative `ART=`/`LOG=`) | the sweep fails at the first path it dereferences, so a recorded sweep cannot be re-attested |
| 2 CB-39 monitors | `const ses = "…/remote-control/sessions/…/ee9c41d79577471e912998db"` | the gate reading of one session is unfindable from any other checkout |
| 4 `docs/workspace/qa/*.mjs` | `` const profile = `C:/Users/SAAMFF~1/AppData/Local/Temp/…` `` | a Chrome profile path that exists under no other user |
| 1 `ci-gate-reading.mjs` | output dir defaulted to one session's scratch | converted by HS-014 in #2779, landed on `8f4cd94db` |

The 16th driver, `run-stage43-needsreview.sh`, already resolved everything from its own `HERE`, which is why the
executed-depth test counts 15 conversions and not 16.

Counting archived transcripts too (`*.log`, `*.out`) the same grep reports **518 occurrences in 174 files**. Those
are untouched by construction: the scan never enters `docs/**/evidence/**`, and a transcript that records the machine
a run happened on is evidence, not a bug. Verified on this head: the unit's file set contains zero paths matching
`evidence/`, `.log`, `.out`.

## 2. The rule applied

Resolve the value from where the file sits, let the environment still win:

```sh
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"      # four levels below the checkout root
```

plus `WORK="${CUBI_WORK:-/tmp/line3-parity-audit}"` in `run-isolated.sh`; `run-probe-serial.sh` now cds to the
checkout, writes under `$HERE/logs/`, and calls `probe-v2.mjs` by committed path. The monitors take
`process.env.CB39_SESSION_DIR || resolve(tmpdir(), "cubi-ci-gate")` - the same directory HS-014 gave
`ci-gate-reading.mjs`, so the pair still finds each other - and `monitor-thresholds-v26-evidence-summary.mjs` loses a
`ses` that was measured unused (its only other occurrence is the word "refuses") in favour of a repo derived from
`import.meta.url`. The four visual-QA tools take `tmpdir()` for the Chrome profile.

## 3. Two defects this unit's own guards caught

* **Wrong depth.** The first draft wrote `$HERE/../../..`, which lands on `docs/`. Every text assertion in the guard
  still passed. The executed test - replay each driver's assignments from a copy at the same depth and ask git, in
  bash, whether `$REPO` is this checkout's root and carries `apps/web/e2e` - is what turned that red, and all 15
  drivers now answer `ROOT_OK`.
* **A bash comment inside a `.mjs`.** The monitor rewrite carried its explanation as `# …` lines, so
  `monitor-thresholds-row-cites.mjs:20` and `monitor-thresholds-v26-evidence-summary.mjs:19` did not parse at all.
  The path detector cannot see it; `node --check` does. Both files now use `//`, and the guard parses every
  JS-suffixed tool under the three standalone roots (57 files on this head). Reverting the two files fails exactly
  that test and names both lines, so the gate is proven load-bearing rather than decorative.

## 4. Guard

`tests/test_qa_tools_host_paths.py` - 6 tests, `6 passed in 36.16s` on this head:

1. `PINNED_OFFENDERS` is empty, so the live tree may name no host path at all;
2. a planted path inside a live root is found, a planted path in an evidence-style tree outside the roots is not;
3. the scan must still walk more than 200 files, so a typo in the root list cannot read as a clean tree;
4. the driver depth is executed, not asserted (15 drivers);
5. every live JS tool passes `node --check` (57 files);
6. a planted shell comment is reported by that gate, and a shebang or a real `//` comment is not.

Also run: `bash -n` over all 16 `run-*.sh` drivers, clean.

## 5. The ratchet closing

This branch was cut while `ci-gate-reading.mjs` was still a live offender, so the gate carried that one name and
#2779's merge was expected to shrink the set to empty. It did: `git show 8f4cd94db:…ci-gate-reading.mjs | grep -c
Users` is 0, and `ba6215679` empties `PINNED_OFFENDERS`. From here a new offender fails the gate instead of joining
an allowlist.

## 6. What stays open

`logs/` under the audit directory is now created by the drivers rather than assumed, so the historical sweep logs on
the old host are not migrated (they are archived evidence, out of scope by §1). Nothing in this unit re-attests a
register row; the re-attestations it makes possible are HS-014's trio (already booked) and HS-016's citation gate.
