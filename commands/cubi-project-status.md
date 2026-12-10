# CUBI Project Status Command

Use this command to get a comprehensive status report for a CUBI project.

## Usage

```
/cubi-project-status <project_id>
```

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

- Requires: `viewer` or higher
- Requires: project read permission

## Tools used

- `wbs.tree` — WBS hierarchy
- `schedule.critical_path` — critical activities
- `evm.summary` — EVM metrics
- `resource.capacity` — resource allocation
- `baseline.variance` — baseline comparison
- `management.report` — aggregated report (optional)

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
