---
description: Read a CUBI project's authoritative status - structure, schedule, EVM and report-register evidence - with the source of every figure
argument-hint: <project_id> [revision]
---

# CUBI Project Status Command

Use this command to get a comprehensive status report for a CUBI project.

## Usage

```
/cubi-project-status <project_id>
```

The project this command reports on is the argument above: `$ARGUMENTS`. If it is
empty, ask for the project id instead of guessing one, and never read a project the
caller has no membership row in.

## What it does

1. **Reads project metadata**
   - Project name, description, start_date
   - Status (active/completed/suspended)
   - Revision and settings_revision

2. **Reads WBS structure**
   - WBS hierarchy
   - Activity count per WBS
   - WBS coverage

3. **Reads activity summary**
   - Total activities
   - Activities by status (Not Started, In Progress, Completed)
   - Activities by type
   - Critical activities count

4. **Reads schedule metrics**
   - Project data date
   - Early start/finish (project-level)
   - Late start/finish (project-level)
   - Total float (min/max/avg)

5. **Reads EVM metrics** (if baseline exists)
   - Planned Value (PV)
   - Earned Value (EV)
   - Actual Cost (AC)
   - Schedule Performance Index (SPI)
   - Cost Performance Index (CPI)
   - Estimate at Completion (EAC)

6. **Reads resource summary**
   - Total resources assigned
   - Resource allocation percentage
   - Over-allocated resources count

7. **Reads baseline status**
   - Baseline exists (yes/no)
   - Baseline date
   - Variance from baseline (days)

8. **Generates health indicators**
   - Schedule health: on_track / slightly_behind / behind
   - Cost health: on_track / slightly_over / over_budget
   - Overall health: green / yellow / red

## Output format

```
Project: <name> (<project_id>)
Status: <status> | Revision: <revision>
Start: <start_date> | Data Date: <data_date>

Activities: <total> (Not Started: <n>, In Progress: <n>, Completed: <n>)
Critical: <n> | Total Float: <min>-<max> days

WBS: <count> nodes
  <wbs_id>: <name> (<activity_count> activities)
  ...

EVM (as of <data_date>):
  PV: <value> | EV: <value> | AC: <value>
  SPI: <value> | CPI: <value> | EAC: <value>

Resources: <total> assigned (<allocation>% allocated)
  Over-allocated: <count>

Baseline: <exists> (<date>)
  Variance: <days> days

Health:
  Schedule: <indicator>
  Cost: <indicator>
  Overall: <indicator>
```

## Permissions

Nothing here is granted by a role the caller claims. Each invoke re-checks the
caller's membership row for the pinned project:

| Grant level | What this command can read |
| --- | --- |
| `read` | Everything below, for the whole project |
| `write` | Everything below, plus the WBS-limited scope still applies if set |
| `limited_wbs_read` | Only activities under the granted WBS roots |
| no membership row | Nothing — every tool answers `GATEWAY_PERMISSION_DENIED` |

`global_admin` is the one documented exception and is not extended to any other
account. Revoking a grant takes effect on the next invoke, not at login.

## Tools used

Schedule and structure, from the composition the native assistant registers:

- `wbs.tree` — WBS hierarchy
- `schedule.critical_path` — critical activities
- `evm.summary` — EVM metrics
- `resource.capacity` — resource allocation
- `baseline.variance` — baseline comparison
- `project.data_date.read` — the data date every variance is measured against
- `management.report` — aggregated report (optional)

Report-register evidence, from the MCP connector composition, used to show the
figures come from a stored run rather than from the model:

- `report.catalogue` — which subjects and columns CUBI can actually report on
- `report.list_definitions` — the definitions stored for this project
- `report.run` — a run the engineer approves (it writes to the report register)
- `report.list_runs` / `report.read_run` — the earlier runs and their rows
- `report.export_run` — the same rows as XLSX or PDF

Every figure in the output must name the tool that returned it. A number no tool
returned is reported as unavailable, never estimated.

## Error handling

- `PROJECT_NOT_FOUND` — project_id does not exist
- `PERMISSION_DENIED` — user lacks read permission
- `NO_BASELINE` — baseline not yet captured (EVM section shows "N/A")
- `NO_RESOURCES` — no resources assigned (resource section shows "N/A")

## Example

```
/cubi-project-status cubi-oilgas-2026

Project: North Field Gas Compression Upgrade (cubi-oilgas-2026)
Status: active | Revision: 0
Start: 2026-01-05 | Data Date: 2026-06-15

Activities: 72 (Not Started: 12, In Progress: 28, Completed: 32)
Critical: 8 | Total Float: 0-45 days

WBS: 15 nodes
  WBS-ENG-01: Process & FEED (8 activities)
  WBS-ENG-02: Detailed Design (12 activities)
  WBS-PROC-01: Procurement (10 activities)
  ...

EVM (as of 2026-06-15):
  PV: 15,200,000 | EV: 14,800,000 | AC: 15,500,000
  SPI: 0.97 | CPI: 0.95 | EAC: 16,300,000

Resources: 24 assigned (87% allocated)
  Over-allocated: 2

Baseline: yes (2026-01-05)
  Variance: -5 days

Health:
  Schedule: slightly_behind
  Cost: slightly_over
  Overall: yellow
```
