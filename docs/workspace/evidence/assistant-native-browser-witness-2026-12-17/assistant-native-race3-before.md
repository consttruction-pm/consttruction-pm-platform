# Native assistant browser witness - race3-before

contract cubi-assistant-native-browser-witness.v1 - head 4a7c4652b - tested 4a7c4652b - plant none

| surface | document | armed on | bundle | owner | verdict | scenarios | turn calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S0 /preview/health | blank | server | src/construction_pm/preview/runtime.py | ANSWERED | 1/1 | 0 |
| S1 /ai-workbench | /ai-workbench | ai-workbench-entry.bundle.js | src/workbench/mount.ts | ANSWERED | 12/12 | 7 |
| S1-FA /ai-workbench?lang=fa | /ai-workbench | ai-workbench-entry.bundle.js | src/workbench/mount.ts | ANSWERED | 0/0 | 2 |
| S2 /app | /ai-workbench | main.bundle.js | src/ai-assistant-chat.ts | FAIL | 4/6 | 4 |
| S3 /cubi/workspace | /app | enterprise-entry.bundle.js | src/enterprise/app.ts | MISSING_SURFACE | 1/1 | 0 |
| S4 /platform/ | /cubi/workspace | global-assistant-launcher.bundle.js | src/global-assistant-launcher.ts | DESIGNED_WITHOUT_TURN | 1/1 | 0 |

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
- S2-ANSWER A READ-ONLY MEASUREMENT WAS TAKEN AND RECORDED. NOTHING IN YOUR PROJECT WAS CHANGED. - the workspace panel answers a read and says the record is not pending
- S2-EMPTYREAD PASS - an empty register is reported as a verified zero, never as rows
- S2-RACE FAIL - an answer that arrives across a repaint reaches the visible panel
  - ASSERTION_FAILED: WAIT_TIMEOUT: assistant text containing "team.task_read" in #cp-ai-assistant-chat :: panel {"panels":1,"first":{"open":true,"message_nodes":2,"forms":1,"input_disabled":false,"status_lines":["",""],"head":"AI Project AssistantAsk a project-controls question or request a supported change. Project actions are prepared as proposals and are never executed without your explicit approval.When enabled, your me"},"last":{"open":true,"message_nodes":2,"forms":1,"input_disabled":false,"status_lines":["",""],"head":"AI Project AssistantAsk a project-controls question or request a supported change. Project actions are prepared as proposals and are never executed without your explicit approval.When enabled, your me"},"asked_connected":false,"asked_is_first":false,"since_ask_ms":32754}
- S2-PROPOSALS PASS - the actions panel lists the executed read without an approve control
- S2-ROLE PASS - a read-only session can ask but cannot create or inspect records
- S3-SCAN PASS - the enterprise surface carries no assistant entry point at all
- S4-LAUNCHER PASS - the public launcher is an entry point, not a pretend chat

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
| /app | /app | /team.task_read {} | 200 | answer | team.task_read | executed |
| /app | /app | /activity.create {"activity_id":"A | 200 | action_proposal | activity.create | proposed |

## Runtime noise

- driver messages typed: 12, of which 11 were /command lines held to the shipped schema of 68 tools in src/construction_pm (2 intended refusals)
- page exceptions: 0
- console errors: 0
- assistant turns filed against no surface: 0
- assistant turns filed under the wrong document: 0
- assistant turns with no verifiable issuing document: 0
- evidence cells claiming a read with no measurement behind them: 0
- assistant messages carrying stand-in text: 0
- 5xx api responses: 0
