---
name: cubi-release-gate
description: Run an evidence-based release acceptance review for CUBI Engineering without hiding blockers or weakening release criteria.
---

Run a release-gate review for CUBI Engineering.

1. Read the canonical Engineering parity scope, implementation ledger, current issues and release acceptance docs.
2. Verify each mandatory lifecycle area against real source, database integration tests and browser evidence.
3. Check calendars, relationships/lags, constraints, data date, actuals/out-of-sequence, baselines, resources/capacity/rates/spread, costs/EVM, import/export and audit.
4. Check the exact current commit, CI status and official Preview browser journey.
5. List P0 blockers and negative-test gaps. Do not lower acceptance criteria to make the release appear ready.
6. Return PASS/FAIL per gate and an overall NOT READY if any mandatory gate is unproven.
