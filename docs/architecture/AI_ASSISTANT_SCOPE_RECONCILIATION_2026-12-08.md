# AI Assistant Scope Reconciliation — Decision Record

**Date:** 2026-12-08
**Status:** PROPOSED — awaiting owner decision
**Baseline SHA:** `c828d6acd` (origin/main at time of writing)

---

## 1. Problem Statement

Three authoritative sources in the repository contradict each other on whether the AI assistant may use external model providers:

| Source | Stance | File |
|--------|--------|------|
| **Principle 13** (PRODUCT_PRINCIPLES.md) | Absolute prohibition: no local/remote model runtime, no Ollama, no provider abstraction | `docs/architecture/PRODUCT_PRINCIPLES.md:144` |
| **Internal Command Assistant Principle** | Prohibits Ollama, ChatGPT, any provider; states existing provider code is "legacy to be retired" | `docs/architecture/CUBI_INTERNAL_COMMAND_ASSISTANT_PRINCIPLE.md:13-27` |
| **AI Assistant V1 Requirements** | Requires "supported model/provider abstraction" and "genuine local model/runtime abstraction for Desktop" | `docs/architecture/AI_ASSISTANT_V1_REQUIREMENTS.md:68-75` |

Meanwhile, production code mounts a live provider:

```python
# src/construction_pm/deployment/production_runtime.py:38
from ..ai_assistant_orchestration import OpenAICompatibleChatProvider

# src/construction_pm/deployment/production_runtime.py:1007
ai_assistant_provider = OpenAICompatibleChatProvider.from_environment()
```

The CI guard (`tests/knowledge/test_architecture.py:21-37`) only scans `knowledge/*.py` — it cannot see the provider import in the parent package.

---

## 2. Evidence Register

### 2.1 Documentation Contradictions

**Principle 13** (PRODUCT_PRINCIPLES.md, line 144):
> "No third-party AI model of any kind, no local or remote model runtime, no Ollama, no llama.cpp, no LM Studio, no Jan, no vLLM, no provider abstraction layer, no model gateway."

**V1 Requirements** (AI_ASSISTANT_V1_REQUIREMENTS.md, lines 68-75):
> "Provide a supported model/provider abstraction layer..."
> "Provide a genuine local model/runtime abstraction for Desktop..."

These two statements are mutually exclusive. One must be wrong, or the V1 Requirements doc is stale.

**Internal Command Assistant Principle** (CUBI_INTERNAL_COMMAND_ASSISTANT_PRINCIPLE.md, lines 13-27):
> Lists prohibited items: Ollama, ChatGPT, any provider abstraction.
> States: "Existing provider-backed code and configuration are legacy paths to be retired."

This aligns with Principle 13 and treats the provider code as legacy.

### 2.2 Production Code

**Provider code** — single file `src/construction_pm/ai_assistant_orchestration.py` (396 lines):

- Line 49: `class AIChatProvider(Protocol)` — the protocol definition
- Line 91: `class OpenAICompatibleChatProvider` — concrete HTTPS-only provider
- Line 144: `from_environment()` classmethod
- Line 247: `AIAssistantTurnOrchestrator.__init__` accepts `provider: AIChatProvider`

**Where provider is imported:**

| File | Line | Usage |
|------|------|-------|
| `src/construction_pm/http/production_composition.py` | 80, 82 | Imports `AIChatProvider` + `OpenAICompatibleChatProvider` |
| `src/construction_pm/http/production_composition.py` | 221 | `OpenAICompatibleChatProvider.from_environment()` |
| `src/construction_pm/preview/runtime.py` | 32 | Imports `OpenAICompatibleChatProvider` |
| `src/construction_pm/preview/runtime.py` | 1740 | `OpenAICompatibleChatProvider.from_environment()` |

**Critical finding:** The `ProductionRuntime._build()` method (`production_runtime.py:336-363`) does NOT pass AI dependencies to `build_project_lifecycle_wsgi_app()`. It passes `environment={}` (empty dict), so `CUBI_AI_ENABLED` is not set. **The AI assistant is NOT active in production.** It is only active in the preview runtime when `CUBI_AI_ENABLED=true`.

The provider code exists in the composition layer and is reachable, but the production runtime does not activate it. This means:
- The code violates Principle 13 by existing in the codebase
- But it is not actually running in production
- The preview runtime does activate it when enabled

### 2.3 CI Guard Scope

**File:** `tests/knowledge/test_architecture.py`, line 29

The guard checks for the string `"ollama"` but only scans `knowledge/*.py` (the `PACKAGE` path is set to `src/construction_pm/knowledge`). It cannot detect:
- `OpenAICompatibleChatProvider` in `ai_assistant_orchestration.py`
- Provider imports in `production_composition.py` or `preview/runtime.py`
- Any provider code outside the `knowledge/` subpackage

The guard is incomplete and gives false assurance.

### 2.4 Local AI History

**File:** `docs/ideas/README.md`

The Local AI ideas register lists llama.cpp, WebLLM, Ollama, etc. with governance:
- "Priority: LOWEST / LAST"
- "No execution authorization"

An Ollama implementation existed on an abandoned branch (now deleted). The ideas register is explicitly dormant.

### 2.5 Qoder Plugin / MCP Status

The Qoder plugin architecture (`.qoder-plugin/plugin.json`, `.mcp.json`) is designed for tool discovery, not model hosting. MCP servers provide transport for tool calls, not inference. No MCP server in the current configuration hosts a model runtime.

---

## 3. Decision Options

### Option A: Enforce Principle 13 Strictly

**Action:**
- Delete `OpenAICompatibleChatProvider` and all provider-backed code
- Amend `AI_ASSISTANT_V1_REQUIREMENTS.md` to remove provider/local-model requirements
- Expand CI guard to scan entire `src/construction_pm/` tree
- Document that the assistant is provider-free, deterministic, propose→approve→execute only

**Pros:**
- Aligns code with Principle 13 (owner-approved 2026-11-04)
- Eliminates contradiction
- Clear architectural stance: no external dependencies, no model hosting

**Cons:**
- Loses flexibility to integrate external models in the future
- V1 Requirements doc must be rewritten
- May require re-scoping some AI assistant features that assumed provider backing

**Cost:** Medium — code deletion + doc rewrite + CI expansion

### Option B: Amend Principle 13 to Allow Optional Provider

**Action:**
- Amend Principle 13 to allow optional provider abstraction, disabled by default
- Keep `OpenAICompatibleChatProvider` but mark as opt-in via environment variable
- Update Internal Command Assistant Principle to reflect optional provider
- Expand CI guard to enforce provider is disabled unless explicitly enabled

**Pros:**
- Preserves existing code
- Allows future flexibility
- Minimal code changes

**Cons:**
- Violates owner's explicit 2026-11-04 decision ("no provider abstraction layer")
- Introduces configuration complexity
- Risks accidental enablement in production

**Cost:** Low — doc amendments only, but contradicts owner directive

**Recommendation:** DO NOT CHOOSE THIS OPTION without explicit owner re-authorization.

### Option C: Retire Provider Code, Keep Docs As-Is

**Action:**
- Delete `OpenAICompatibleChatProvider` and all provider-backed code
- Keep `AI_ASSISTANT_V1_REQUIREMENTS.md` unchanged (treat as historical)
- Add a "Superseded By" note to V1 Requirements pointing to this reconciliation
- Expand CI guard to scan entire `src/construction_pm/` tree

**Pros:**
- Aligns code with Principle 13
- Preserves V1 Requirements as historical record
- Clear architectural stance

**Cons:**
- V1 Requirements doc remains contradictory (but marked superseded)
- May confuse future readers

**Cost:** Medium — code deletion + CI expansion + supersession note

---

## 4. Recommended Next Steps

**Recommended Option:** A (Enforce Principle 13 Strictly)

**Rationale:**
- Principle 13 was explicitly approved by the owner on 2026-11-04
- The Internal Command Assistant Principle aligns with Principle 13
- Provider code is already marked "legacy to be retired" in the Internal Command Assistant Principle
- Option B contradicts owner directive without re-authorization
- Option C leaves contradictory docs in place

**Implementation Plan (after owner approval):**

1. **Code deletion:**
   - Remove `OpenAICompatibleChatProvider` class and imports
   - Remove `ai_assistant_provider = OpenAICompatibleChatProvider.from_environment()` from production runtime
   - Remove any environment variable configuration for provider
   - Verify no other code references the provider

2. **Documentation amendments:**
   - Amend `AI_ASSISTANT_V1_REQUIREMENTS.md` to remove provider/local-model requirements (lines 68-75)
   - Add note: "As of 2026-12-08, the assistant is provider-free per Principle 13"
   - Update any other docs that reference provider abstraction

3. **CI guard expansion:**
   - Expand `tests/knowledge/test_architecture.py` to scan entire `src/construction_pm/` tree
   - Add test case that fails if `OpenAICompatibleChatProvider` is reintroduced
   - Verify guard catches the provider import before this commit

4. **Security fixes (separate PR):**
   - Add Module Access gate for `/api/knowledge/*` routes
   - Add Module Access gate for `/workbench/*` routes
   - Add `GATE_RULES` for `ai` command family with per-command privilege rules
   - Add immutability trigger for audit log
   - Add domain read-back for `activity.create`

5. **Testing:**
   - Run full pytest suite
   - Verify CI guard catches provider import
   - Verify no regressions in AI assistant functionality (should still work in provider-free mode)

---

## 5. Owner Decision Required

**Question:** Which option should be implemented?

- [ ] Option A: Enforce Principle 13 strictly (recommended)
- [ ] Option B: Amend Principle 13 to allow optional provider (NOT recommended without re-authorization)
- [ ] Option C: Retire provider code, keep docs as-is

**Additional decisions:**
- Should the security fixes (Module Access gates, GATE_RULES) be in the same PR or a separate PR?
- Should the CI guard expansion be in the same PR or a separate PR?

---

## 6. Appendix: Security Gaps Discovered

During this audit, the following security gaps were identified (independent of the provider contradiction):

### 6.1 AI Action Permission Coverage

**Current state:**
- `ai_action_boundary.py:99-126` implements `UserConfiguredAIActionPermissionAdapter`
- Default-deny; exact-match on `subject_id + tenant_id + project_id + project_revision_id + resource_domain + operation + tool_name`
- This covers the AI tools that exist (`activity.create`, `project.plan.create`)

**Gap:** No verification that ALL AI routes go through this permission check. If new AI endpoints are added, they may bypass this adapter.

**Fix:** Add integration test that verifies every AI endpoint checks permission before execution.

### 6.2 Audit Log Immutability

**Current state:**
- `ai_action_runtime.py:224-237` defines `ai_action_audit_events` table
- Code only ever calls INSERT (lines 402-431)
- No SQL-level `PREVENT UPDATE/DELETE` trigger

**Risk:** Immutability is enforced by convention, not by database constraint. A bug or direct DB access could modify audit records.

**Fix:** Add PostgreSQL trigger that rejects UPDATE/DELETE on audit tables.

### 6.3 Production Runtime Does Not Mount AI

**Current state:**
- `ProductionRuntime._build()` (`production_runtime.py:336-363`) passes `environment={}`
- AI assistant is NOT active in production
- Only active in preview runtime when `CUBI_AI_ENABLED=true`

**Risk:** If the owner intends the AI assistant to be active in production, this is a gap. If the owner intends it to be disabled, this is correct behavior but should be documented.

**Decision required:** Should the AI assistant be active in production? If yes, `ProductionRuntime` must pass AI dependencies. If no, document this as intentional.

### 6.4 Knowledge Assistant Is Already Provider-Free

**Current state:**
- `src/construction_pm/knowledge/` (20 files) is fully provider-free
- `__init__.py` states: "Nothing here depends on an external language model, embedding service, API key or third-party assistant provider."
- Uses rule-based BM25 search, no embeddings
- Multilingual support (Persian, Arabic, Russian, Chinese, Japanese, Korean)

**Status:** This is GOOD — the knowledge assistant already complies with Principle 13. No action needed.

### 6.5 Workbench Does Not Exist

**Current state:**
- `src/construction_pm/ai_workbench/` does not exist in source code
- References only appear in git branch names and documentation
- Issue #2090 mentions "AI Workbench" but no implementation exists

**Risk:** Documentation references a non-existent feature. This may confuse future developers.

**Fix:** Either implement the workbench or remove references from docs/issues.

---

## 7. References

- Principle 13: `docs/architecture/PRODUCT_PRINCIPLES.md:144`
- Internal Command Assistant Principle: `docs/architecture/CUBI_INTERNAL_COMMAND_ASSISTANT_PRINCIPLE.md:13-27`
- V1 Requirements: `docs/architecture/AI_ASSISTANT_V1_REQUIREMENTS.md:68-75`
- Production runtime: `src/construction_pm/deployment/production_runtime.py:38,1007`
- CI guard: `tests/knowledge/test_architecture.py:21-37`
- Local AI ideas: `docs/ideas/README.md`
- Module Access gate: `src/construction_pm/privilege_gates.py:112-131`
- Workbench middleware: `src/construction_pm/ai_workbench/http.py:129-132,142,184`
- Knowledge routes: `src/construction_pm/knowledge/http_routes.py:73,105-108`
