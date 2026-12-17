# Native assistant browser witness - plant

contract cubi-assistant-native-browser-witness.v1 - head 76763203f - tested 76763203f - plant S2-RACE

| surface | document | armed on | bundle | owner | verdict | scenarios | turn calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S0 /preview/health | blank | server | src/construction_pm/preview/runtime.py | ANSWERED | 1/1 | 0 |
| S1 /ai-workbench | /ai-workbench | ai-workbench-entry.bundle.js | src/workbench/mount.ts | ANSWERED | 12/12 | 7 |
| S1-FA /ai-workbench?lang=fa | /ai-workbench | ai-workbench-entry.bundle.js | src/workbench/mount.ts | ANSWERED | 0/0 | 2 |
| S2 /app | /ai-workbench | main.bundle.js | src/ai-assistant-chat.ts | UNVERDICTED | 3/4 | 3 |

## Scenarios

- S0-COMPOSED PASS - the health block reports the turn surface the routes really hold
- S1-EMPTY PASS - an empty conversation renders no assistant claim
- S1-RISK PASS - the risk capability answers a structured read in the browser
- S1-FIDELITY PASS - the numbers in the answer are the project's own numbers
- S1-TEAM PASS - the team capability answers from the same register the panel uses
- S1-PROPOSAL PASS - a command that changes the project is stored, not executed
- S1-UNKNOWN PASS - an unknown command clarifies and records nothing
- S1-FREEFORM PASS - a free-form sentence names the supported format instead of guessing
- S1-STALE PASS - a stale revision is refused with its own code
- S1-PERSIAN PASS - the same native answer renders in the Persian document
- S1-BRIEF PASS - a read with nothing in scope refuses with its own code
- S1-EMPTYREAD PASS - an executed read over an empty register reports the zero it measured
- S1-STORE PASS - the server recorded every turn, attributed and mutation-free
- S2-MOUNT PASS - the rail opens the chat panel and the actions panel together
- S2-ANSWER PASS - the workspace panel answers a read and says the record is not pending
- S2-EMPTYREAD PASS - an empty register is reported as a verified zero, never as rows
- S2-RACE FAIL - an answer that arrives across a repaint reaches the visible panel
  - PLANTED_EXPECTATION_FAILED: S2-RACE contradicts an observation the run really made (the un-planted assertion was green); the real observation was: the raced submit could not run: {"ok":true,"switch_control":"[data-desktop-window=\"schedule\"]","replaced":true,"controls":["project","project","roles","schedule","project","wbs","resources","assignments","reports","tracking","schedule","wbs","thresholds","assignments","expenses","documents","issues","risks","schedule","cost","progress","resources","roles","calendars","reports","exchange","backup","project","project","schedule","wbs","assignments","documents","expenses","thresholds","issues","risks","cost","project","project","schedule","wbs","assignments","documents","expenses","thresholds","issues","risks","cost","navigation","project","wbs","schedule","progress","resources","assignments","calendars","roles","cost","expenses","documents","reports","tracking","risks","issues","thresholds","control","settings","administration","exchange","backup","cost","wbs","cost","comments","notebook","details","proposals","assistant","help"],"visible_messages":2}

## Captured assistant turns

| filed under | issuing document | message | http | kind/code | tool | record status |
| --- | --- | --- | --- | --- | --- | --- |
| /ai-workbench | /ai-workbench | /risk.identify {} | 200 | answer | risk.identify | executed |
| /ai-workbench | /ai-workbench | /wbs.tree {} | 200 | answer | wbs.tree | executed |
| /ai-workbench | /ai-workbench | /team.task_read {"limit": 3} | 200 | answer | team.task_read | executed |
| /ai-workbench | /ai-workbench | /activity.create {"activity_id":"A | 200 | action_proposal | activity.create | proposed |
| /ai-workbench | /ai-workbench | /no.such.tool {} | 200 | clarification | - | - |
| /ai-workbench | /ai-workbench | Which activity is most likely to d | 200 | clarification | - | - |
| /ai-workbench | /ai-workbench | /risk.register_read {} | 200 | answer | risk.register_read | executed |
| /ai-workbench?lang=fa | /ai-workbench | /wbs.tree {} | 200 | answer | wbs.tree | executed |
| /ai-workbench?lang=fa | /ai-workbench | /team.briefing_prepare {"mode": "s | 400 | TEAM_BRIEF_NOTHING_TO_REPORT | - | - |
| /app | /app | /wbs.tree {} | 200 | answer | wbs.tree | executed |
| /app | /app | /risk.register_read {} | 200 | answer | risk.register_read | executed |
| /app | UNVERIFIED | /team.task_read {} | 200 | - | - | - |

## Runtime noise

- driver messages typed: 11, of which 10 were /command lines held to the shipped schema of 68 tools in src/construction_pm (2 intended refusals)
- page exceptions: 0
- console errors: 0
- assistant turns filed against no surface: 0
- assistant turns filed under the wrong document: 0
- assistant turns with no verifiable issuing document: 1
- evidence cells claiming a read with no measurement behind them: 0
- assistant messages carrying stand-in text: 0
- 5xx api responses: 0
