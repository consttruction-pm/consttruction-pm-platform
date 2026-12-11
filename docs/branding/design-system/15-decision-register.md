# 15 — Decision register for the decision-bound Help rows

**Status:** working register, generated 2026-12-05 from the analysis export
`C:/Users/SAAM FF/Documents/cubi-audit-analysis/cross-reference.csv`
(SHA256 verified against the export's `SHA256SUMS.txt`).

**File:** [`evidence/engineering-decision-register-2026-12-05.tsv`](evidence/engineering-decision-register-2026-12-05.tsv)
· **Generator:** [`docs/qa/tools/v26-help-parity-audit/build-decision-register.mjs`](../../qa/tools/v26-help-parity-audit/build-decision-register.mjs)
· **Rows:** 816

## 1. What the 816 rows are

| bucket | rows |
|---|---|
| Help topics in the Engineering inventory | 909 |
| minus `VERIFIED` in the export snapshot | −82 |
| minus rows with a named dedicated test (engineering work, not a decision) | −11 |
| **decision-bound rows** | **816** |

The exclusion in the first line reads the export's own status column, which is older than this
repository; the live matrix currently scores **104 `VERIFIED`**, and the register re-marks the 22
newly settled rows as `closed — implemented and evidenced` rather than asking the owner about them.

## 2. Split by what is actually blocking

Status, basis and evidence come from the live matrix
([`evidence/engineering-help-parity.tsv`](evidence/engineering-help-parity.tsv)), not from the
export snapshot, so a row never asks the owner for something the prototype has already settled.

| blocker | rows | approver |
|---|---|---|
| surface / workspace scope (Enterprise, EPS/OBS, registers, admin, Activity Network, tools) | 289 | product owner |
| preference / chrome model (menus, docks, tabs, layout files) | 223 | product owner |
| write contract (add/edit/delete procedures still display-only; none in Activities/WBS or Calendars, see D-42 and D-43) | 51 | product owner |
| implementation / test gap (capability rule; engineering work) | 214 | engineering |
| display procedure not reproduced | 17 | engineering |
| closed — implemented and evidenced in the prototype | 22 | engineering |

**563 rows wait on a product-owner decision; 253 are engineering work or already closed and need
no decision.** No decision has been invented: every owner row carries
`decision_status = awaiting owner`, and every closed row cites the matrix evidence that closed it.

## 3. Fields

`help_id, chapter, section, help_page, topic, bundle, current_status, basis, blocker_type,
decision_needed, approver, existing_evidence, decision_status, next_action`

`help_id` is the topic id from the export (`T###`), so every row maps back to the 909-topic
inventory and to the matrix row by chapter/section/topic.

## 4. How to regenerate

```bash
node docs/qa/tools/v26-help-parity-audit/build-decision-register.mjs \
  "C:/Users/SAAM FF/Documents/cubi-audit-analysis/cross-reference.csv"
```

The script refuses nothing silently: it reports the row count, the owner/engineering split and
the blocker histogram, so a mismatch is visible instead of swallowed.

## 5. Verification of the analysis export (before relying on it)

- All 8 files listed in `SHA256SUMS.txt` hash OK (`sha256sum -c`); the only warning is a blank line.
- `cross-reference.csv`: 909 data rows + header; 85 sections; bundle assignment covers all 909
  topics (bundle-summary totals 909).
- `analysis-numbers.json` agrees with this repository at export time: 82 verified / 255 partial /
  572 remaining, 84 acceptance checks. The export snapshot is 06:15, i.e. **before** the Command Bar
  and Details/Relationships packages landed; its per-row verdicts must not be compared against the
  current matrix without regenerating it. For that reason the generator reads the matrix for
  status, basis and evidence and uses the export only for the topic list and the rows the matrix
  does not carry.
- The Codes section has 61 topics across four scopes (project 17, activity 26, resource 10,
  role 8), not one scope — the three-way Project/Resource/Role framing in the plan is incomplete.
- **Effort is a hypothesis, not a schedule:** `bundle-summary.csv` estimates sum to 795 minutes
  (13.25 h), while the plan quotes 24.8 h engineering inside a 30.8 h total (incl. 6 h owner
  meetings). The two figures are not derived from the same table. Treat both as planning
  hypotheses and calibrate against measured package time; do not aggregate packages when doing so
  would reduce test quality.
