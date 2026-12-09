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

| Role | Read | Write | Admin |
|------|------|-------|-------|
| `viewer` | ✓ | ✗ | ✗ |
| `planner` | ✓ | ✓ (own projects) | ✗ |
| `project_admin` | ✓ | ✓ (own projects) | ✓ (own projects) |
| `global_admin` | ✓ | ✓ (all) | ✓ (all) |

## Error handling

- `AI_ACTION_REQUIRES_APPROVAL` — Write operation needs explicit approval
- `AI_ACTION_STALE_REVISION` — Project was modified; re-read and retry
- `AI_ACTION_PERMISSION_DENIED` — Insufficient permissions
- `AI_ACTION_PAYLOAD_INVALID` — Payload validation failed
- `AI_ACTION_TOOL_UNKNOWN` — Tool name not recognized

## Evidence requirements

Every operation must cite:
- Tool name and payload
- Proposal ID and status
- Approval decision
- Execution result
- Read-back verification
- Audit trail entry
