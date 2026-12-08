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

**File:** `src/construction_pm/deployment/production_runtime.py`

- Line 38: `from ..ai_assistant_orchestration import OpenAICompatibleChatProvider`
- Line 1007: `ai_assistant_provider = OpenAICompatibleChatProvider.from_environment()`

The production runtime actively mounts an OpenAI-compatible provider. This violates Principle 13 and the Internal Command Assistant Principle.

### 2.3 CI Guard Scope

**File:** `tests/knowledge/test_architecture.py`, lines 21-37

```python
PACKAGE = Path(__file__).resolve().parents[2] / "src" / "construction_pm" / "knowledge"
FORBIDDEN_PROVIDER_TOKENS = ["openai", "ollama", "api_key", ...]
```

The guard scans only `knowledge/*.py`. It cannot detect the provider import in `deployment/production_runtime.py` or `ai_assistant_orchestration/`. The guard is incomplete.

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

### 6.1 Module Access Gate Bypass

**Routes that bypass Module Access gate:**
- `/api/knowledge/*` — uses `Permission.KNOWLEDGE_READ/CONTRIBUTE` only
- `/workbench/*` — uses separate middleware with `_owns()` check

**Routes covered by Module Access gate:**
- `/api/projects/**/ai/**` — covered via dispatch order in `project_lifecycle_routes.py:674-682`

**Risk:** Users without Engineering module access can still access knowledge and workbench routes.

**Fix:** Add Module Access gate to knowledge and workbench routes.

### 6.2 Missing Per-Command Privilege Rules

**Current state:**
- AI routes are covered by Module Access gate (Engineering module checkbox)
- No per-command privilege rules for specific AI commands (e.g., `ai.analyze`, `ai.suggest`)

**Risk:** All AI commands have the same privilege level, even if some should be restricted to specific roles.

**Fix:** Add `GATE_RULES` for `ai` command family with per-command privilege rules.

### 6.3 Audit Log Immutability

**Current state:**
- Audit log entries can be modified after creation

**Risk:** Audit trail can be tampered with.

**Fix:** Add immutability trigger (prevent UPDATE/DELETE on audit log table).

### 6.4 Activity Create Domain Read-Back

**Current state:**
- `activity.create` does not verify the domain exists before creating the activity

**Risk:** Orphaned activities can be created for non-existent domains.

**Fix:** Add domain read-back (verify domain exists before creating activity).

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
