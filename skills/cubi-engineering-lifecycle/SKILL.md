---
name: cubi-engineering-lifecycle
description: Run the CUBI Engineering project lifecycle through the canonical tools - plan, calendar, resources, baseline, progress, analysis, report register, global changes. Use when the user wants to create or drive a project, asks how the steps sequence, or requests a report, export, or bulk schedule change.
---

# CUBI Engineering Lifecycle

Use this skill to guide users through the complete CUBI Engineering project lifecycle, from project creation to management reporting.

## When to use

- When the user wants to create a new project
- When the user needs to add activities, relationships, or resources
- When the user wants to analyze schedule performance
- When the user needs to generate management reports
- When the user asks about the correct sequence of operations

## Project lifecycle sequence

### Phase 1: Project Setup
1. **Create project plan** (`project.plan.create`)
   - Define project_id, name, start_date, calendar_system
   - Define activities with WBS assignments
   - Define relationships (FS/SS/FF/SF)
   - Requires: `project_admin` or `global_admin` role
   - Requires: explicit approval (write operation)

2. **Verify project structure** (`wbs.tree`)
   - Read back WBS hierarchy
   - Verify activities are assigned correctly
   - No approval required (read operation)

### Phase 2: Calendar and Scheduling
3. **Configure calendars** (`calendar.read`, `calendar.working_days.update`)
   - Read existing calendar configuration
   - Update working days if needed
   - Requires: `project_admin` role for updates

4. **Assign calendars** (`activity.calendar.assign`)
   - Assign specific calendars to activities
   - Requires: explicit approval

5. **Set data date** (`project.data_date.update`)
   - Set the project data date for progress tracking
   - Requires: explicit approval

### Phase 3: Resource Loading
6. **Assign resources** (`resource.assignment.create`)
   - Assign resources to activities
   - Define units, duration, and cost
   - Requires: explicit approval

7. **Check capacity** (`resource.capacity`)
   - Verify resource allocation
   - Identify over-allocations
   - No approval required

8. **Run leveling** (`resource.leveling`)
   - Read resource leveling results
   - Verify leveling priorities
   - No approval required

### Phase 4: Baseline and Progress
9. **Capture baseline** (`baseline.capture`)
   - Create baseline snapshot
   - Requires: explicit approval
   - Requires: all activities have valid dates

10. **Update progress** (via activity updates)
    - Update percent_complete, actual_start, actual_finish
    - Requires: explicit approval

### Phase 5: Analysis and Reporting
11. **Analyze schedule** (`schedule.critical_path`)
    - Identify critical path activities
    - Review float and constraints
    - No approval required

12. **Review variance** (`baseline.variance`)
    - Compare current vs baseline
    - Identify schedule slippage
    - No approval required

13. **Review EVM** (`evm.summary`)
    - Check CPI, SPI, EAC
    - Identify cost/schedule performance
    - No approval required

14. **Generate management report** (`management.report`)
    - Aggregated report with all metrics
    - Health indicators (on_track, slightly_over, over_budget)
    - No approval required

14b. **Use the report register** (`report.catalogue`, `report.list_definitions`,
     `report.read_definition`, `report.run`, `report.list_runs`, `report.read_run`,
     `report.export_run`)
    - `report.catalogue` first: it is the only source of the supported subjects,
      parameter keys, export formats and locales. A subject or filter it does not
      list cannot be requested.
    - `report.run` generates a run from a *stored* definition and the project's own
      registers. It declares a human approval because it stores an immutable run and
      its audit event; an empty register answers with an empty table, never with
      invented figures.
    - `report.export_run` returns base64 with `filename`, `content_type`,
      `byte_length` and `content_sha256` for `csv`, `xlsx` or `pdf`. It reports
      `charts = UNSUPPORTED_IN_REPORT_PIPELINE`: the pipeline renders tables, not
      charts, so a chart claim would be a fabrication.
    - These ids are composed into both the native assistant and the MCP connector;
      `management.report` is the assistant-side aggregate and stays separate.

### Phase 6: Global Changes
15. **Preview change** (`global_change.preview`)
    - Preview impact of bulk changes
    - Review affected activities
    - No approval required (read operation)

16. **Apply change** (`global_change.execute`)
    - Apply approved global change
    - Requires: explicit approval
    - Requires: preview_token from step 15

17. **Review history** (`change.history.read`)
    - Read change history
    - Verify audit trail
    - No approval required

## Approval workflow

All write operations follow this sequence:

1. **Proposal** — Create proposal with payload
2. **Review** — User reviews proposal details
3. **Approval** — User explicitly approves (requires `approved: true`)
4. **Execution** — System executes with revision guard
5. **Read-back** — System reads back to verify
6. **Audit** — System logs to audit trail

## Permission model

Authorization is decided per invoke from the account's membership row, not from the
role name in a token. `default_project_policy` reads `access_level` for the project:

| Grant | Read | Write | Manage members/settings |
|------|------|-------|-------|
| `read` level | yes | no | no |
| `write` level | yes | yes | only if the row says so |
| project owner | yes | yes | yes |
| `global_admin` | yes | yes | yes |

A Pro User account with no membership row in the project holds nothing there, even
with a stale role token, so a refusal after a revoked grant is the expected result and
must be reported as such rather than retried through another tool.

The two tool surfaces differ, and a claim of availability must say which one:

| Surface | Composed tools |
|---|---|
| CUBI native assistant (preview/production app) | schedule, calendar, change, `management.report`, `report.*` |
| MCP connector (`construction_pm.mcp_server_cli`) | `form_*`, `project.comparison`, `report.*` |

## Error handling

- `AI_ACTION_REQUIRES_APPROVAL` — Write operation needs explicit approval
- `AI_ACTION_STALE_REVISION` — Project was modified; re-read and retry
- `AI_ACTION_PERMISSION_DENIED` — Insufficient permissions
- `AI_ACTION_PAYLOAD_INVALID` — Payload validation failed
- `AI_ACTION_TOOL_UNKNOWN` — Tool name not recognized

## Safety rules before any write

Read [rules/safety-and-authorization.md](${QODER_PLUGIN_ROOT}/rules/safety-and-authorization.md)
from the plugin root. It is not loaded by the plugin host on its own, so this skill
must open it: no fixed principal, no permission bypass, scope never taken from the
model's payload, and a PARTIAL/BLOCKED capability is never reported as working.

## Evidence requirements

Every operation must cite:
- Tool name and payload
- Proposal ID and status
- Approval decision
- Execution result
- Read-back verification
- Audit trail entry
