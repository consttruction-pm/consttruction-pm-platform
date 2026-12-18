# Native assistant browser witness - fallback

contract cubi-assistant-native-browser-witness.v1 - head a1c97cbd8 - tested a1c97cbd8 - plant none

| surface | document | armed on | bundle | owner | verdict | scenarios | turn calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S5 /ai-workbench | blank | ai-workbench-entry.bundle.js | src/workbench/mount.ts | HONEST_FALLBACK | 2/2 | 1 |
| S6 /app | /ai-workbench | main.bundle.js | src/ai-assistant-chat.ts | REFUSED_AS_EXPECTED | 0/1 | 1 |

## Scenarios

- S5-HEALTH PASS - the health block does not claim a surface the routes do not hold
- S5-FALLBACK PASS - the unmounted surface refuses, and the panel says so out loud
- S6-REFUSED FAIL - the workspace panel reports unavailability instead of answering
  - DRIVER_FIELD_COLLISION S6-REFUSED: status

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
- 5xx api responses: 0
