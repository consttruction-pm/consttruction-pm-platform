# Module gate: an unlisted key is refused, not bridged (TOOLS-007 hand-off)

Branch `sec/line3-module-gate-unlisted-key`, base `origin/main` `d0c224691` (merged as `c082c48f9`).
Product change: `src/construction_pm/privilege_gates.py` (+25/-3). Tests:
`tests/test_privilege_gates_v26.py` (+93, six new cases). Nothing else in the tree moves.

## The finding this closes

TOOLS-007 asked the matrix row "Tools ▸ Visualizer launches P6 Visualizer" for *its entitlement gate*, and
while measuring that row the audit found `evaluate_module_gate` could not refuse anything outside the
module catalogue. The function read:

```python
if target.is_platform_owner:
    return GateDecision(True, "platform-owner", None)
if service is None:
    return GateDecision(True, "no-profile-store", None)
stored = service.stored_module_access(target)
if module_key not in stored:
    return GateDecision(True, "legacy-module-bridge", None)   # <- granted any unlisted key
```

`stored_module_access` returns the rows Admin ▸ Users has written, and Admin ▸ Users only writes rows for
`MODULE_KEYS`, so for a key outside that tuple `module_key not in stored` is true **by construction** —
the branch meant for "an account the tab never touched" instead read as "an environment the tab cannot
name", and returned `allowed=True`. `evaluate_module_gate(module_key="visualizer", …)` granted entry, and
`module_denial_detail` was never reached. That is recorded in
`docs/workspace/evidence/tools007-visualizer-refusal-2026-12-19/README.md` ("The gate hazard — handed over,
deliberately not changed") and in the matrix row that closed TOOLS-007.

## Why refuse, from Help v26 rather than from preference

Administration Guide G57530-01 Ch. 8 p. 60, the Module Access tab, is a set of checkboxes and nothing
else; the same instruction is committed inside the engineering help at G57535-02 p. 480 — "mark the
checkbox for P6 Professional. This enables the user to access the application". Entry is therefore
something the tab *grants*, on a closed list. The product already encodes that closed list:
`security_privileges.MODULE_KEYS == ('engineering', 'enterprise')`
(`src/construction_pm/security_privileges.py:1036`, `:1055`), and the **write** side refuses anything
outside it:

- `SecurityProfileService.set_module_access` raises `MODULE_UNKNOWN` —
  `src/construction_pm/security_profiles.py:1590-1591` (`if module_key not in MODULE_KEYS:`);
- Admin ▸ Users refuses unlisted keys on create at `src/construction_pm/user_directory.py:868-870` and on
  update at `:1078-1079`.

So a row for an unlisted key cannot exist, and the read side treating its absence as a grant was not a
policy anyone could have configured — it was the read half disagreeing with the write half. Refusing is
the minimal fix that makes the two halves say the same thing, and it is what Help's closed list implies.
No new concept is introduced: the answer reuses the product's own code shape (`MODULE_UNLISTED =
"module-unknown"`, mirroring `MODULE_UNKNOWN` at `security_profiles.py:95`).

## The change

`evaluate_module_gate` gained one clause, placed after the platform-owner check and before the
no-profile-store check, so the two invariants that outrank the tab keep their precedence:

1. the platform owner always enters (Invariant 1, unchanged);
2. **new** — a key outside `MODULE_KEYS` is refused with `module-unknown`, before any store is consulted;
3. no profile store means nothing is enforced (unchanged);
4. an account the tab never touched keeps pre-tab behaviour — the legacy bridge, unchanged in scope, now
   reachable only for keys the tab does write;
5. ticked enters, cleared refuses (unchanged).

`MODULE_KEYS` joined the module imports at `privilege_gates.py:69-75`, `MODULE_UNLISTED` is declared at
`:116-126` with the citations above in its comment, and both are exported (`__all__`, `:83`).
`module_denial_detail` (`:1050-1067`) already tolerated a key with no `ModuleDefinition`: it falls back to
`module_label=module_key` and `route=""`, so the refusal is reportable without inventing a route, and
`tests/test_privilege_gates_v26.py` pins exactly that rather than changing the function.

## Blast radius, measured

- **Production reachability: none.** All twelve `.module_gate(` call sites go through
  `administration_api.module_gate`, whose signature defaults `module_key=ENGINEERING_MODULE`
  (`src/construction_pm/administration_api.py:1766-1786`); a grep for `module_key` within the six lines
  after each call site returns 0 hits, i.e. no caller passes a key at all. Every HTTP family's
  `_check_module_gate` (for example `src/construction_pm/http/status_update_routes.py:450-470`) asks about
  `ENGINEERING_MODULE` and renders its denial with `ENGINEERING_MODULE`. This is hardening a door nobody
  walks through yet, which is why the unit ships without a browser witness.
- **Owner path unchanged**: `is_platform_owner` still answers `platform-owner` first, including for an
  unlisted key (pinned).
- **Accounts unchanged**: an account with no rows for a *listed* module still answers
  `legacy-module-bridge` (pinned), so no existing login, seated identity or signup gains a refusal.
- **Request-driven keys elsewhere are unaffected**: `users_view(module_key=…)`
  (`administration_api.py:1250-1274`, fed from `?module=` at
  `src/construction_pm/http/project_lifecycle_routes.py:7589`) is a register filter, and
  `user_directory.py:411` already guards it with `if module_key in MODULE_KEYS:`.
- `tests/test_role_architecture_guards_v26.py:460-496` iterates `MODULE_KEYS` only, and `:373` requires the
  strings `evaluate_module_gate` and `service.stored_module_access(` to stay in the module — both hold.

## Tests

Six cases added to `tests/test_privilege_gates_v26.py` after
`test_the_module_catalogue_and_the_gate_agree_on_keys`:

| test | what it pins |
| --- | --- |
| `test_a_key_the_module_tab_cannot_tick_refuses_instead_of_bridging` | unlisted key → `(False, MODULE_UNLISTED)`, with empty and with fully-ticked stored rows |
| `test_the_legacy_bridge_still_answers_for_a_listed_module_with_no_rows` | every `MODULE_KEYS` member with no rows → `(True, "legacy-module-bridge")` — the refusal is about keys, not accounts |
| `test_an_unlisted_key_refuses_even_without_a_profile_store` | `service=None` + unlisted key → refusal, not `no-profile-store` |
| `test_the_owner_still_enters_an_unlisted_module_key` | Invariant 1 keeps precedence → `(True, "platform-owner")` |
| `test_the_unlisted_denial_detail_names_the_key_and_invents_no_route` | `module_label="visualizer"`, `route=""`, `reason="module-unknown"`, citations intact |
| `test_the_unlisted_branch_is_reachable_only_through_the_catalogue` | gate and store read the same list: every `MODULES` key can still be granted |

`py -3 -m pytest -q` on this head:

| leg | result |
| --- | --- |
| `tests/test_privilege_gates_v26.py tests/test_role_architecture_guards_v26.py` | 136 passed (8.04s warm, 41.13s cold) |
| `tests/test_privilege_gates_http.py tests/test_security_profiles_v26.py tests/test_security_profiles_http.py tests/test_user_directory_v26.py tests/test_user_directory_http.py tests/test_administration_api.py` | 85 passed in 422.38s |
| full suite | CI is the authority: `test (3.11)` 10588 passed, 25 skipped, 17 subtests passed in 910.02s; `test (3.12)` the same count in 518.71s; `test (3.13)` the same count in 525.11s — the 131 tests this unit adds are inside that number on head `424d33bfc` |

Line endings were checked after editing: both files stay pure CRLF, no bare LF (`privilege_gates.py`
1067 lines / 1067 CRLF, `test_privilege_gates_v26.py` 861 / 861), so no diff noise rides along.

## Instruments that read this area

`docs/workspace/evidence/line3-row-sweep-2026-12-19/row-sweep.py` — #2573's measurement script — cites
`src/construction_pm/privilege_gates.py:1002` for `stored_module_access`, which had already drifted before
this unit (the token is at `:1020` on `d0c224691` and `:1042` here). Running the sweep on `d0c224691` in a
detached worktree and on this head gives byte-identical output (`SWEEP VERDICT red=18` both times), so this
unit introduces no new red and re-pins none of the stale ones: the script is a dated instrument for
`1a18a26e1`, not a CI gate.

## What is not claimed

- No new module is added to `MODULES`, and Visualizer stays outside it under owner decision D-50 — this
  unit refuses an unlisted key, it does not make Visualizer a module.
- No route, migration, contract version or client surface changes, so no witness legs were run; the
  browser behaviour on `engineering` is what it was on `d0c224691`.
- The change is not a claim that every future caller passes a valid key: it makes an invalid one fail
  closed instead of failing open.

## Landing (PR #2579, squash-merged as `ee735ef14`)

CI on head `424d33bfc` (merge state `MERGEABLE`, so the only red is the non-gating preview leg):

| leg | result |
| --- | --- |
| `test (3.11)` | pass, 16m26s |
| `test (3.12)` | pass, 9m27s |
| `test (3.13)` | pass, 9m35s |
| `typecheck (apps/web)` | pass, 1m13s |
| `typecheck (apps/client-sync)` | pass, 23s |
| `typecheck (apps/desktop)` | pass, 19s |
| `typecheck (apps/mobile)` | pass, 26s |
| `Vercel — cubi-web-preview` | fail: "Deployment rate limited — retry in 24 hours" (`?upgradeToPro=build-rate-limit`), an account quota on the free plan, not a build error; the same leg was recorded the same way for #2577 |

`main` moved twice while this PR waited (`36b760e1d` for #2577, then `a8c1a095a` for #2578), so the
prediction was re-taken against the new base rather than reused.

Tree proof: `git merge-tree --write-tree --name-only origin/main 424d33bfc` exited 0 with no conflict
output and predicted tree `6316e544be7bf6599725936e5cd4e6675ecd1734`. After the squash merge,
`git rev-parse origin/main` is `ee735ef1444957a4468e3b4a54ddf39a88c91d05` and
`git rev-parse 'origin/main^{tree}'` is `6316e544be7bf6599725936e5cd4e6675ecd1734` — the predicted tree and
the landed tree are the same object, so what merged is exactly what the merge was predicted to produce.
The landed commit touches five paths: `privilege_gates.py`, `tests/test_privilege_gates_v26.py`, this
README, one line of the matrix, and the TOOLS-007 hand-off note.

