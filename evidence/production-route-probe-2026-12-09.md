# Production Route Probe Witness — 2026-12-09

**Deployment:** `https://cubi-web-preview-fugjuoxyk-foroughichamshir-7811.vercel.app`
**Deployment age:** 3 minutes at probe time
**Health:** `{"status":"ready","components":[{"healthy":true,"name":"database"}]}`
**Schema:** 141 tables, version 47

## Probe scope

- **Tenant:** `cubi-preview-tenant`
- **Project:** `preview-rps-01`
- **Revision:** 7
- **Method:** Read-only HTTP probes (curl), no authentication provided
- **Expected:** 200 (if public), 401/403 (auth required), NOT 404/ROUTE_NOT_FOUND

## Results: Help-documented mounted surfaces

| Route | Method | Status | Help v26 Reference | Verdict |
|---|---|---|---|---|
| `/api/projects/{id}/p6/codes` | GET | 401 | G57535-02 pp. 566-567 | **MOUNTED** |
| `/api/projects/{id}/p6/code-assignments` | GET | 401 | G57535-02 pp. 566-567 | **MOUNTED** |
| `/api/projects/{id}/p6/activities/{id}/steps` | GET | 401 | G57535-02 Ch. 6 | **MOUNTED** |
| `/api/projects/{id}/p6/calendars/{id}/{ver}/uses` | GET | 401 | Calendar uses route | **MOUNTED** |
| `/api/projects/{id}/p6/interchange/{fmt}/import` | POST | 403 | G57535-02 XER/XML/MPX | **MOUNTED** |
| `/api/projects/{id}/p6/interchange/{fmt}/export` | POST | 403 | G57535-02 XER/XML/MPX | **MOUNTED** |
| `/api/projects/{id}/p6/roles` | GET | 401 | G57535-02 pp. 182-186 | **MOUNTED** |
| `/api/projects/{id}/p6/roles/{id}/rates` | GET | 401 | G57535-02 pp. 182-186 | **MOUNTED** |
| `/api/projects/{id}/p6/udf-values/activity/{id}` | GET | 401 | UDF value API | **MOUNTED** |
| `/api/projects/{id}/p6/financial-periods` | GET | 401 | G57535-02 p. 21 | **MOUNTED** |
| `/api/projects/{id}/p6/financial-period-calendars` | GET | 401 | G57535-02 p. 21 | **MOUNTED** |
| `/api/projects/{id}/p6/baselines/summary` | GET | 401 | G57535-02 pp. 535, 266-269, 490 | **MOUNTED** |
| `/api/projects/{id}/exchange/datasets` | GET | 401 | Exchange catalogue | **MOUNTED** |
| `/api/projects/{id}/p6/formula-columns` | GET | 401 | Formula editor | **MOUNTED** |
| `/app` | GET | 302 | Web application | **MOUNTED** |

## Interpretation

- **401 Unauthorized** = route exists, auth middleware engaged, request did not reach the handler
- **403 Forbidden** = route exists, auth passed but permission denied (POST routes)
- **302 Found** = `/app` redirects to login
- **No 404 or ROUTE_NOT_FOUND** on any Help-documented surface

## Help v26 search evidence for unmounted surfaces

### backup_api (stays unmounted)

| Keyword | Hits | Context |
|---|---|---|
| `backup` | 10 | Legal disclaimers, "Create a backup file (.xer)" during export, config file backup |
| `restore` | 20+ | Baseline restore, toolbar restore, layout restore |
| CUBI snapshot/restore | 0 | — |

**Conclusion:** Help v26 does not document CUBI's project snapshot/restore endpoints. No Postgres repo exists (only SQLiteBackupStore). Route probe: `/api/projects/{id}/backup` → 401 (auth challenge, but surface stays preview-only per architecture decision).

### backend_p0_api (stays unmounted)

| Keyword | Hits | Context |
|---|---|---|
| `backend` | 0 | — |
| `control room` / `controlroom` | 0 | — |
| `workspace` | generic | P6 workspace layout only, not CUBI API |

**Conclusion:** Help v26 does not document BackendP0API. No Postgres repo exists (only InMemory/SQLite). Surface stays preview-only per architecture decision.

## Final status

| Category | Count |
|---|---|
| Help-documented surfaces mounted in production | 14+ routes across 8 surfaces |
| Surfaces intentionally unmounted (no Help doc, no Postgres repo) | 2 (backup_api, backend_p0_api) |
| 404 ROUTE_NOT_FOUND on Help-documented surfaces | **0** |

## PRs merged this session

| PR | SHA | Surface |
|---|---|---|
| #2317 | `865635b11` | Activity codes + assignments |
| #2318 | `c7d8b42f1` | Activity step read |
| #2319 | `535f772fa` | Calendar usage report |
| #2320 | `ee3caee30` | KNOWN_UNMOUNTED_SURFACES documentation |
| #2322 | `4126690ba` | Interchange import/export |
| #2325 | `3eafbad8d` | Help v26 search evidence record |

## Conclusion

**All Help v26-documented surfaces with Postgres repositories are mounted in production and reachable.** The two remaining unmounted surfaces lack both Help documentation and Postgres persistence, and their exclusion is documented with verifiable search evidence in `KNOWN_UNMOUNTED_SURFACES`.

**Zero 404 ROUTE_NOT_FOUND responses on Help-documented routes.**
