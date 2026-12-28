# pre-flight: the checker's own repair, measured on one tree

Both runs use `apps/web/src` and `src/construction_pm` from this branch, so the only variable is the checker.
Old = `git show origin/main:docs/qa/tools/v26-help-parity-audit/preflight-witness-hooks.mjs`,
new = the committed `preflight-witness-hooks.mjs`.

```
node <tool> apps/web/e2e/<harness>.mjs apps/web/src | grep -E "attr names:|attr=value"
```

| harness | old total stale | new total stale | newly resolved pairs |
|---|---|---|---|
| `project-website-v26` | 1 (RED) | 0 (GREEN) | `value="admin"` |
| `dictionary-codes-v26` | 1 (RED) | 0 (GREEN) | `value="admin"` |
| `top-down-estimation-v26` | 4 (RED) | 3 (RED) | `value="labor"` |
| `preview-e2e` | 122 (RED) | 113 (RED) | five persona `value=` cards, `name="next"`, `action="/api/session"`, `action="/preview/login"`, `href="/workbench/"` |

`preflight-old-checker-pairs.txt` and `preflight-new-checker-pairs.txt` are the two `preview-e2e` header lines
verbatim (71/186 pairs against 80/186), which is where the nine-pair delta is visible; `data-action="ai-question"`
and the rest of the `preview-e2e` list stay stale in both, so the repair resolves served markup and does not
silence the harness's genuinely missing hooks.
