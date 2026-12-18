# Native assistant browser witness - plant-fallback

contract cubi-assistant-native-browser-witness.v1 - head 98a1efb56 - tested 98a1efb56 - plant S5-HEALTH

| surface | document | armed on | bundle | owner | verdict | scenarios | turn calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S5 /ai-workbench | blank | ai-workbench-entry.bundle.js | src/workbench/mount.ts | FAIL | 1/2 | 1 |
| S6 /app | /ai-workbench | main.bundle.js | src/ai-assistant-chat.ts | REFUSED_AS_EXPECTED | 1/1 | 1 |

## Scenarios

- S5-HEALTH FAIL - the health block does not claim a surface the routes do not hold
  - ASSERTION_FAILED: PLANTED_EXPECTATION_FAILED: S5-HEALTH ran the un-planted assertion through the real path and it came back green; the plant forces this row red at the end of its body, so a green ledger cannot be vacuous and no following row inherits an abandoned turn. Measured observation: health claims {"actions_enabled":true,"available_tools":["activity.create","activity.update","activity.delete","relationship.create","relationship.update","relationship.delete","baseline.capture","resource.assignme
- S5-FALLBACK PASS - the unmounted surface refuses, and the panel says so out loud
- S6-REFUSED PASS - the workspace panel reports unavailability instead of answering

## Captured assistant turns

| filed under | issuing document | message | http | kind/code | tool | record status |
| --- | --- | --- | --- | --- | --- | --- |
| /ai-workbench | /ai-workbench | /risk.identify {} | 503 | AI_ASSISTANT_NOT_CONFIGURED | - | - |
| /app | /app | /risk.register_read {} | 503 | AI_ASSISTANT_NOT_CONFIGURED | - | - |

## Runtime noise

- driver messages typed: 2, of which 2 were /command lines held to the shipped schema of 68 tools in src/construction_pm (0 intended refusals)
- page exceptions: 0
- console errors: 0
- assistant turns filed against no surface: 0
- assistant turns filed under the wrong document: 0
- assistant turns with no verifiable issuing document: 0
- evidence cells claiming a read with no measurement behind them: 0
- assistant messages carrying stand-in text: 0
- 5xx api responses: 2 (turn route 2, other api 0)
- planted controls, each with the un-planted assertion it actually ran: 1 measurements over 1 rows -> [{"scenario":"S5-HEALTH","un_planted_result":"green","un_planted_failure":null,"observed":"health claims {\"actions_enabled\":true,\"available_tools\":[\"activity.create\",\"activity.update\",\"activity.delete\",\"relationship.create\",\"relationship.update\",\"relationship.delete\",\"baseline.capture\",\"resource.assignme","at":"2026-12-17T16:47:24.069Z"}]
- planted names armed: S5-HEALTH; fired: S5-HEALTH; never reached by this composition: none
- planted rows, each forced only after its own body finished: S5-HEALTH:1green+0red; every armed row measured: COMPLETE
- red rows in this leg: S5-HEALTH
- scenario rows carrying a published body field list: 2 of 3
