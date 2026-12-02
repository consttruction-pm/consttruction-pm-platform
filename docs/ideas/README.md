# CUBI Ideas Register

> **Purpose:** Preserve product ideas and their reasoning so they are not lost. This register is an ideas/design archive only; entries are not implementation tasks, commitments, or release requirements.

## Priority and governance

- **Priority: LOWEST / LAST.** The idea below must remain dormant until all higher-priority CUBI work is complete, including Engineering release acceptance and completion of the native CUBI Assistant.
- **No execution authorization:** Recording an idea here does not authorize code changes, infrastructure changes, model downloads, deployment, agent missions, or operational work.
- **No issue/PR workflow:** Ideas in this register must not automatically become GitHub Issues, Projects, milestones, pull requests, or sprint work. Promotion requires a separate, explicit product-owner decision.
- **No impact on current work:** This concept must not interrupt, replace, weaken, or change the current Engineering parity/release work or the existing CUBI knowledge/assistant architecture.
- **Design status:** Preliminary feasibility concept; no implementation or hardware benchmark has been performed.

---

# Idea 001 — CUBI Full Assistant & Auto Intelligence Framework

**Working title:** CUBI Full Assistant  
**Concept family:** Full AI Workspace / Local-First Multi-Model Intelligence / Auto AI Orchestration  
**Status:** Preserved idea — feasibility discussed, not approved for implementation  
**Priority:** Lowest / last  
**Recorded:** 2026-12-02

## 1. Vision

Create one complete, unified CUBI AI environment in which a user can ask questions, converse, provide files, receive analysis and reports, and request supported work to be carried out — without having to select models, runtimes, or processing locations manually.

The user interacts with one CUBI Assistant. Behind the scenes, an automatic intelligence layer detects the task and device capabilities, selects the most suitable available local model/runtime, coordinates specialist models when useful, and securely accesses CUBI knowledge and authorized tools.

This is intended to be a complete working environment, not merely a chat box or a model selector.

## 2. Core principles

1. **Local-first inference:** Prefer running language-model inference on the user's own device (desktop, browser, or mobile) to reduce dependence on central GPU inference.
2. **CUBI-owned control plane:** CUBI retains ownership and control of identity, authorization, knowledge, policies, model/runtime registry, tool access, audit, and product experience.
3. **Automatic model selection:** Users should not need to understand or choose the underlying model or runtime.
4. **Model independence:** Support multiple replaceable models and runtimes; do not make one vendor or model a mandatory dependency.
5. **No mandatory paid model API:** Core assistant operation must not require paid external inference APIs or token-based cloud model services.
6. **No hidden paid fallback:** If local processing is unavailable, clearly explain the limitation or offer an explicitly approved alternative. Never silently route user content to a paid external model API.
7. **One coherent experience:** Web, desktop, and mobile clients should present a consistent assistant experience, while selecting runtimes appropriate to each device.
8. **Deterministic domain operations:** Language models may interpret, reason, explain, and propose; authoritative CPM, schedule, resource, cost, and EVM calculations must remain in validated CUBI domain engines/tools.
9. **Human authorization:** Sensitive or consequential actions require permission checks, validation, explicit user approval, and audit evidence.
10. **Privacy and tenant isolation:** Project, organization, and user data must only be available within the caller's authorized scope.

## 3. Conceptual architecture

```text
CUBI Web / Desktop / Mobile
          |
Unified CUBI Assistant Workspace
          |
Device AI Connector
          |
Auto Intelligence Router / Orchestrator
          |
Hardware & Capability Detector
          |
Local Runtime Adapters + Model Registry
          |
One or more approved local models
          |
Local inference on the user's device

For authorized CUBI knowledge and actions:

Local Assistant / Agent
          |
CUBI Knowledge & Tool Gateway
          |
Authentication / Authorization / Tenant Isolation
          |
Knowledge Base | Project APIs | Engineering Engines
          | Enterprise Services | Audit
```

The device-side inference layer and CUBI's cloud control/data services are separate responsibilities. Local inference does not imply that project data, permissions, or authoritative records should be copied wholesale onto the device.

## 4. Full Assistant workspace capabilities

The intended unified workspace may include:

- Text and, where supported, voice conversation.
- Multilingual interaction, with Persian, English, German, and other CUBI product locales considered in model evaluation.
- Upload, reading, extraction, and analysis of PDF, Word, Excel, image, and other supported files.
- Generation of usable reports, tables, charts, and documents.
- Conversation context and user-controlled memory, with clear privacy and synchronization controls.
- Research, explanation, tutoring, and guided workflows.
- Task-oriented agent capabilities: prepare an analysis, create a draft, call an authorized CUBI tool, and return a verifiable result.
- Contextual access to CUBI knowledge, project data, and specialist tools.
- Clear display of source evidence, limitations, and whether an answer was produced locally or depends on cloud data/services.

## 5. Auto Intelligence framework

The automatic orchestration layer is expected to contain:

| Component | Responsibility |
|---|---|
| Hardware Detector | Detect OS, browser, CPU, RAM, GPU/WebGPU, available memory/storage, and relevant device constraints |
| Model Registry | Catalog approved models, versions, licenses, languages, capabilities, quantization, and hardware requirements |
| Runtime Adapters | Abstract supported browser, desktop, and mobile inference engines |
| Auto Model Selector | Select a suitable model for the task, language, quality target, and device |
| AI Router | Route requests to the appropriate model, local service, CUBI knowledge source, or deterministic tool |
| Multi-Model Orchestrator | Coordinate more than one model for tasks where this adds measurable value |
| Context Manager | Manage conversation context, token limits, and user-controlled local/synchronized memory |
| Quality Controller | Check grounding, completeness, uncertainty, and tool-result consistency |
| Policy & Permission Layer | Enforce user, project, tenant, and organization permissions |
| Diagnostics | Explain model availability, processing location, performance, and errors without exposing sensitive data |

The selector should optimize for task quality, language competence, latency, memory use, device temperature/battery, and privacy — not simply choose the largest model.

## 6. Candidate models and runtimes for feasibility testing

These are candidates, not final technology decisions. Every version, model size, quantization, license, language capability, and commercial-use condition must be checked before selection.

**Candidate model families:** Qwen, DeepSeek distilled models, Gemma, Mistral, Llama, Phi, and Chrome Built-in AI / Gemini Nano where available and suitable.

**Candidate runtimes and device paths:**

- Browser: Chrome Built-in AI APIs where supported; WebLLM/WebGPU; Transformers.js where suitable.
- Desktop: Ollama and llama.cpp as candidate local runtimes; a managed desktop client may be evaluated if browser-only execution is insufficient.
- Android: LiteRT / Google AI Edge, MediaPipe, MLC, or llama.cpp paths, subject to device testing.
- iOS/macOS: Core ML and/or MLC paths, subject to platform and model compatibility.

No single candidate should be assumed to work across every operating system, browser, device, language, or model family. Chrome Built-in AI is a useful optional adapter, not the sole platform foundation; its browser-managed model availability and language/device coverage must be treated as constraints.

## 7. CUBI knowledge and tool integration

The assistant should use CUBI's controlled knowledge and tool interfaces for current, authorized information. Candidate integration areas include:

- CUBI central knowledge and approved reference material.
- User, project, and organization knowledge, with strict scope isolation.
- Engineering project, WBS, activity, relationship, calendar, baseline, progress, and schedule APIs.
- Deterministic CPM and schedule calculation services.
- Resource, capacity, rate, cost, cash-flow, and EVM services.
- Enterprise services and authorized reporting/workflows.
- File extraction and document workflows.

The model must not fabricate access to project records or present a generated estimate as an authoritative calculation. Tool calls must return traceable results and respect the same permissions as direct CUBI operations.

## 8. Feasibility findings so far

- A Local-First architecture is technically plausible using existing local inference runtimes and browser/device AI capabilities.
- A multi-model router can hide model/runtime selection from the user and choose a suitable local option based on task and device capability.
- The approach can materially reduce central GPU inference demand when a meaningful share of requests are processed locally.
- It does **not** eliminate cloud costs or server workload: authentication, authorization, database access, retrieval, project APIs, deterministic calculations, audit, synchronization, and network traffic remain.
- Local execution does not automatically make a model more intelligent. Quality depends on model capability, suitable context, validated CUBI knowledge, tools, and evaluation.
- Model size, quantization, RAM/VRAM, browser support, mobile thermal/battery limits, language quality, and concurrent workloads create real constraints.
- Offline local conversation may be possible after model/runtime assets are available; access to cloud-held CUBI knowledge, current projects, permissions, and tools still requires connectivity unless an explicitly designed offline data mode exists.
- A standards-compatible internal API shape may simplify runtime adapters, but compatibility with an API format must not be confused with dependency on that external provider.

## 9. Preliminary time and delivery estimate

The initial planning estimate discussed was approximately **16–24 weeks (4–6 months)** for a professional, broadly complete product, assuming sufficient engineering capacity and reuse of existing CUBI services. This is a preliminary estimate only and must be recalculated after a technical prototype, hardware matrix, and delivery-scope definition.

Indicative stages:

1. Architecture, requirements, and security model.
2. Local runtime prototype and model registry.
3. Hardware detection and automatic model/runtime routing.
4. Unified assistant workspace and file interaction.
5. CUBI Knowledge Gateway and Tool Gateway integration.
6. Agent/task execution with approval and audit.
7. Desktop and mobile device paths.
8. Security, multilingual quality, performance, compatibility, and release testing.

An MVP might be explored in roughly 6–8 weeks, but that is not equivalent to the full cross-platform product and is not a delivery commitment.

## 10. Required proof before any implementation approval

A future feasibility phase should compare representative devices and models using a repeatable benchmark covering:

- Persian, English, and German conversation and technical understanding.
- General reasoning and long-context behavior.
- Engineering, CPM, schedule, cost, and EVM question interpretation.
- File extraction and grounded document analysis.
- Tool selection, argument correctness, permission handling, and refusal behavior.
- Answer quality, latency, memory/VRAM, startup/download size, battery, and thermal behavior.
- Browser, Windows, macOS, Linux, Android, and iOS compatibility as applicable.
- Concurrent local requests and model switching.
- Data isolation, local-network security, prompt injection, model integrity, and privacy.

A prototype must demonstrate actual measured benefits; theoretical savings such as a percentage reduction in cloud inference must not be presented as measured results.

## 11. Dependencies, boundaries, and non-goals

- This idea does not replace the current CUBI Engineering calculation engines or their authoritative data.
- It does not change or weaken the existing CUBI Knowledge and Assistant V1 architecture. Any future relationship must be designed as an extension or a separately approved evolution, preserving validated knowledge, provenance, permission, workflow, and audit behavior.
- It does not authorize training a new foundation model.
- It does not require every model to run on every device.
- It does not promise that all functionality is available offline.
- It does not authorize automatic cloud-model fallback, unapproved data transfer, or unreviewed consequential actions.
- It does not authorize any present implementation, deployment, or agent mission.

## 12. Activation gate and priority order

This is a **lowest-priority future idea** and must not enter active delivery planning while higher-priority CUBI work remains.

At minimum, activation requires:
1. Engineering release acceptance completed.
2. The native CUBI Assistant completed to the product owner's satisfaction.
3. All higher-priority product and operational commitments reviewed.
4. A separate explicit product-owner decision to begin a feasibility/prototype phase.
5. A new scope, security review, hardware benchmark plan, and evidence-based schedule.

Until those conditions are met, this document is a preservation record only. Do not convert it into an Issue, PR, milestone, sprint item, or implementation task.

---

**Record type:** Product idea / feasibility summary / conceptual architecture  
**Implementation status:** Not started; not authorized  
**Priority:** Lowest / last  
