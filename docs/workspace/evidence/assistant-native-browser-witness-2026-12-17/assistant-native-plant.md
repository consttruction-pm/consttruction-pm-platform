# Native assistant browser witness - plant

contract cubi-assistant-native-browser-witness.v1 - head 98a1efb56 - tested 98a1efb56 - plant S2-RACE,S1-UNKNOWN,S0-COMPOSED

| surface | document | armed on | bundle | owner | verdict | scenarios | turn calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S0 /preview/health | blank | server | src/construction_pm/preview/runtime.py | ANSWERED | 0/1 | 0 |
| S1 /ai-workbench | /ai-workbench | ai-workbench-entry.bundle.js | src/workbench/mount.ts | FAIL | 11/12 | 7 |
| S1-FA /ai-workbench?lang=fa | /ai-workbench | ai-workbench-entry.bundle.js | src/workbench/mount.ts | ANSWERED | 0/0 | 2 |
| S2 /app | /ai-workbench | main.bundle.js | src/ai-assistant-chat.ts | FAIL | 5/6 | 4 |
| S3 /cubi/workspace | /app | enterprise-entry.bundle.js | src/enterprise/app.ts | MISSING_SURFACE | 1/1 | 0 |
| S4 /platform/ | /cubi/workspace | global-assistant-launcher.bundle.js | src/global-assistant-launcher.ts | DESIGNED_WITHOUT_TURN | 1/1 | 0 |

## Scenarios

- S0-COMPOSED FAIL - the health block reports the turn surface the routes really hold
  - ASSERTION_FAILED: PLANTED_EXPECTATION_FAILED: S0-COMPOSED ran the un-planted assertion through the real path and it came back green; the plant forces this row red at the end of its body, so a green ledger cannot be vacuous and no following row inherits an abandoned turn. Measured observation: health says {"actions_enabled":true,"available_tools":["activity.create","activity.update","activity.delete","relationship.create","relationship.update","relationship.delete","baseline.capture","resource.assignme
- S1-EMPTY PASS - an empty conversation renders no assistant claim
- S1-RISK PASS - the risk capability answers a structured read in the browser
- S1-FIDELITY PASS - the numbers in the answer are the project's own numbers
- S1-TEAM PASS - the team capability answers from the same register the panel uses
- S1-PROPOSAL PASS - a command that changes the project is stored, not executed
- S1-UNKNOWN FAIL - an unknown command clarifies and records nothing
  - ASSERTION_FAILED: PLANTED_EXPECTATION_FAILED: S1-UNKNOWN ran the un-planted assertion through the real path and it came back green; the plant forces this row red at the end of its body, so a green ledger cannot be vacuous and no following row inherits an abandoned turn. Measured observation: an unknown command must create no record: {"document":"/ai-workbench","message":"/no.such.tool {}","http_status":200,"code":null,"contract_version":"ai-assistant-turn.v1","kind":"clarification","message_head":"Unknown command: no.such.tool. Available commands: activity.create, activity.update, activity.delete, relationship.create, relationship.update, relationship.delete, baseline.capture, resourc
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
  - ASSERTION_FAILED: PLANTED_EXPECTATION_FAILED: S2-RACE ran the un-planted assertion through the real path and it came back green; the plant forces this row red at the end of its body, so a green ledger cannot be vacuous and no following row inherits an abandoned turn. Measured observation: the raced submit could not run: {"ok":true,"switch_control":"[data-desktop-window=\"schedule\"]","replaced":true,"controls":["project","project","roles","schedule","project","wbs","resources","assignments","reports","tracking","schedule","wbs","thresholds","assignments","expenses","documents","issues","risks","schedule","cost","progress","resources","roles","calendars","reports","exchange","backup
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
- 5xx api responses: 0 (turn route 0, other api 0)
- planted controls, each with the un-planted assertion it actually ran: 16 measurements over 3 rows -> [{"scenario":"S0-COMPOSED","un_planted_result":"green","un_planted_failure":null,"observed":"health says {\"actions_enabled\":true,\"available_tools\":[\"activity.create\",\"activity.update\",\"activity.delete\",\"relationship.create\",\"relationship.update\",\"relationship.delete\",\"baseline.capture\",\"resource.assignme","at":"2026-12-17T16:44:39.483Z"},{"scenario":"S0-COMPOSED","un_planted_result":"green","un_planted_failure":null,"observed":"risk.identify absent from [\"activity.create\",\"activity.update\",\"activity.delete\",\"relationship.create\",\"relationship.update\",\"relationship.delete\",\"baseline.capture\",\"resource.assignment.create\",\"activity.calendar.assign\",\"evm","at":"2026-12-17T16:44:39.484Z"},{"scenario":"S0-COMPOSED","un_planted_result":"green","un_planted_failure":null,"observed":"risk.register_read absent from [\"activity.create\",\"activity.update\",\"activity.delete\",\"relationship.create\",\"relationship.update\",\"relationship.delete\",\"baseline.capture\",\"resource.assignment.create\",\"activity.calendar.assign\",\"evm","at":"2026-12-17T16:44:39.484Z"},{"scenario":"S0-COMPOSED","un_planted_result":"green","un_planted_failure":null,"observed":"team.task_read absent from [\"activity.create\",\"activity.update\",\"activity.delete\",\"relationship.create\",\"relationship.update\",\"relationship.delete\",\"baseline.capture\",\"resource.assignment.create\",\"activity.calendar.assign\",\"evm","at":"2026-12-17T16:44:39.484Z"},{"scenario":"S0-COMPOSED","un_planted_result":"green","un_planted_failure":null,"observed":"wbs.tree absent from [\"activity.create\",\"activity.update\",\"activity.delete\",\"relationship.create\",\"relationship.update\",\"relationship.delete\",\"baseline.capture\",\"resource.assignment.create\",\"activity.calendar.assign\",\"evm","at":"2026-12-17T16:44:39.484Z"},{"scenario":"S0-COMPOSED","un_planted_result":"green","un_planted_failure":null,"observed":"activity.create absent from [\"activity.create\",\"activity.update\",\"activity.delete\",\"relationship.create\",\"relationship.update\",\"relationship.delete\",\"baseline.capture\",\"resource.assignment.create\",\"activity.calendar.assign\",\"evm","at":"2026-12-17T16:44:39.484Z"},{"scenario":"S0-COMPOSED","un_planted_result":"green","un_planted_failure":null,"observed":"the served workbench bundle predates the executed-read notice","at":"2026-12-17T16:44:39.484Z"},{"scenario":"S1-UNKNOWN","un_planted_result":"green","un_planted_failure":null,"observed":"an unknown command must create no record: {\"document\":\"/ai-workbench\",\"message\":\"/no.such.tool {}\",\"http_status\":200,\"code\":null,\"contract_version\":\"ai-assistant-turn.v1\",\"kind\":\"clarification\",\"message_head\":\"Unknown command: no.such.tool. Available commands: activity.create, activity.update, activity.delete, relationship.create, relationship.update, relationship.delete, baseline.capture, resourc","at":"2026-12-17T16:45:00.340Z"},{"scenario":"S1-UNKNOWN","un_planted_result":"green","un_planted_failure":null,"observed":"unknown command was persisted","at":"2026-12-17T16:45:00.403Z"},{"scenario":"S1-UNKNOWN","un_planted_result":"green","un_planted_failure":null,"observed":"a clarification must not fabricate a plan: 0","at":"2026-12-17T16:45:00.467Z"},{"scenario":"S2-RACE","un_planted_result":"green","un_planted_failure":null,"observed":"the raced submit could not run: {\"ok\":true,\"switch_control\":\"[data-desktop-window=\\\"schedule\\\"]\",\"replaced\":true,\"controls\":[\"project\",\"project\",\"roles\",\"schedule\",\"project\",\"wbs\",\"resources\",\"assignments\",\"reports\",\"tracking\",\"schedule\",\"wbs\",\"thresholds\",\"assignments\",\"expenses\",\"documents\",\"issues\",\"risks\",\"schedule\",\"cost\",\"progress\",\"resources\",\"roles\",\"calendars\",\"reports\",\"exchange\",\"backup","at":"2026-12-17T16:45:57.300Z"},{"scenario":"S2-RACE","un_planted_result":"green","un_planted_failure":null,"observed":"[data-desktop-window=\"schedule\"] left the same panel element in the document, so no race was forced","at":"2026-12-17T16:45:57.719Z"},{"scenario":"S2-RACE","un_planted_result":"green","un_planted_failure":null,"observed":"the raced turn did not execute a read: {\"document\":\"/app\",\"message\":\"/team.task_read {}\",\"http_status\":200,\"code\":null,\"contract_version\":\"ai-assistant-turn.v1\",\"kind\":\"answer\",\"message_head\":\"team.task_read: {\\\"as_of\\\":\\\"2026-12-17T16:45:56.379442+00:00\\\",\\\"contract_version\\\":\\\"ai-team-task-tools.v1\\\",\\\"derivation_rules\\\":{\\\"TEAM-B1\\\":\\\"open work is a task whose stored status is open, in_progress","at":"2026-12-17T16:45:57.867Z"},{"scenario":"S2-RACE","un_planted_result":"green","un_planted_failure":null,"observed":"the panel that replaced the answering one shows no recorded read: {\"text\":\"team.task_read: {\\\"as_of\\\":\\\"2026-12-17T16:45:56.379442+00:00\\\",\\\"contract_version\\\":\\\"ai-team-task-tools.v1\\\",\\\"derivation_rules\\\":{\\\"TEAM-B1\\\":\\\"open work is a task whose stored status is open, in_progress or blocked\\\",\\\"TEAM-B10\\\":\\\"a completed task still naming an open dependency is rep","at":"2026-12-17T16:45:57.867Z"},{"scenario":"S2-RACE","un_planted_result":"green","un_planted_failure":null,"observed":"the newest visible answer is not the raced read: team.task_read: {\"as_of\":\"2026-12-17T16:45:56.379442+00:00\",\"contract_version\":\"ai-team-task-tools.v1\",\"derivation_rules\":{\"TEAM-B1\":\"open work is a task whose ","at":"2026-12-17T16:45:57.867Z"},{"scenario":"S2-RACE","un_planted_result":"green","un_planted_failure":null,"observed":"the raced answer rendered stand-in text: []","at":"2026-12-17T16:45:57.872Z"}]
- planted names armed: S2-RACE,S1-UNKNOWN,S0-COMPOSED; fired: S0-COMPOSED,S1-UNKNOWN,S2-RACE; never reached by this composition: none
- planted rows, each forced only after its own body finished: S0-COMPOSED:7green+0red, S1-UNKNOWN:3green+0red, S2-RACE:6green+0red; every armed row measured: COMPLETE
- red rows in this leg: S0-COMPOSED,S1-UNKNOWN,S2-RACE
- scenario rows carrying a published body field list: 18 of 21
