# CUBI Ideas Register

> **Purpose:** Preserve product ideas and their reasoning so they are not lost. This register is an ideas/design archive only; entries are not implementation tasks, commitments, or release requirements.

## Priority and governance

- **Priority: LOWEST / LAST.** The ideas below must remain dormant until all higher-priority CUBI work is complete, including Engineering release acceptance and completion of the native CUBI Assistant.
- **No execution authorization:** Recording an idea here does not authorize code changes, infrastructure changes, model downloads, deployment, agent missions, or operational work.
- **No issue/PR workflow:** Ideas in this register must not automatically become GitHub Issues, Projects, milestones, pull requests, or sprint work. Promotion requires a separate, explicit product-owner decision.
- **No impact on current work:** These concepts must not interrupt, replace, weaken, or change the current Engineering parity/release work or the existing CUBI knowledge/assistant architecture.
- **Design status:** Preliminary feasibility concepts; no implementation or hardware benchmark has been performed.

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

# Idea 002 — CUBI Distributed Web, Desktop & Mobile Platform

**Working title:** CUBI Distributed Platform  
**Concept family:** Web + Desktop + Mobile / Local-First Application Runtime / Portable Local Project Data  
**Status:** Preserved idea — feasibility discussed, not approved for implementation  
**Priority:** Lowest / last; subordinate to current Engineering acceptance and completion of the native CUBI Assistant  
**Recorded:** 2026-12-02

## 1. Vision

Evolve CUBI from a cloud-only web application into one product with three execution modes:

1. **CUBI Web:** Browser-based cloud service.
2. **CUBI Desktop:** Installable desktop application that runs the CUBI web experience and local application services, stores project data locally, and can support full offline work when the required project data and assets are present.
3. **CUBI Mobile:** Installable Android/iOS application with local project storage, selected offline workflows, and controlled synchronization with desktop and/or cloud.

The desktop and mobile applications should not become separate products with divergent Engineering behavior. They should share the same domain model, validated scheduling/calculation logic, permissions model, and compatible project-data format wherever technically possible.

This idea is about application runtime, local data, offline capability, and cross-device portability. **It does not include or authorize a licensing-system redesign.** Licensing and commercial entitlement design are explicitly outside this idea's current scope.

## 2. Proposed architecture

```text
                    CUBI SHARED PRODUCT CORE
              Shared domain model / APIs / migrations
             Shared Engineering calculation engine
                 Shared validation and permissions
                              |
             +----------------+----------------+
             |                |                |
          CUBI WEB         CUBI DESKTOP      CUBI MOBILE
             |                |                |
         Cloud APIs       Local services     Mobile services
             |                |                |
        PostgreSQL       Local database      Local database
       (current cloud)   SQLite candidate    SQLite candidate
             |                |                |
             +---------- Optional Sync --------+
                              |
                   CUBI Cloud / Other Devices
```

The existing cloud database remains PostgreSQL (currently Supabase PostgreSQL). This concept does **not** propose replacing the current cloud database with SQLite or MySQL. The database question concerns the local desktop/mobile runtime.

## 3. Desktop feasibility

A desktop shell can host the existing web UI while running local CUBI services and local data storage. Electron and Tauri are candidate shells; selection requires a prototype against the actual CUBI stack, operating systems, native integrations, update strategy, and security requirements.

A desktop installation could provide:

- Local application backend and local project database.
- Local project files and attachments.
- Offline project opening, editing, scheduling, reporting, and file operations, subject to data availability and tested feature coverage.
- Local execution of the shared Engineering calculation engine.
- Optional local AI runtime, connected to the native CUBI Assistant concept (Idea 001) if separately approved.
- Optional synchronization or migration to CUBI Cloud or another authorized device.

For a single-user desktop installation, **SQLite is a strong candidate for the local database**, rather than installing and operating a separate MySQL/PostgreSQL server process. SQLite is embedded in the application, stores a database in a portable file, and requires little or no database-server administration. This can reduce installation footprint, background services, memory use, configuration, and operational maintenance. It does not make the entire CUBI application automatically small or fast; the actual savings must be measured against the packaged runtime and workload.

A local PostgreSQL option may still be needed for private/team deployments with multiple concurrent users or other server-database requirements. SQLite should not be imposed on every deployment.

## 4. Mobile feasibility

A native mobile shell or a suitable cross-platform wrapper can provide:

- Local project cache and offline-capable project workspaces.
- Local data entry, progress/actual updates, selected activity edits, viewing, and reporting.
- Selected schedule calculations using the same portable Engineering engine, subject to device-performance and correctness testing.
- Local file access and queued changes for later synchronization.
- Local AI models only where the device, OS, memory, thermal, battery, model license, and language support make them practical.

SQLite is a strong candidate for mobile structured storage. A full PostgreSQL/MySQL server is not recommended as the default mobile database. Mobile should expose a deliberately scoped offline capability rather than promise that every desktop/enterprise workflow is available on every phone.

## 5. SQLite versus a local MySQL/PostgreSQL server

The working assumption for this comparison is **SQLite instead of installing a separate MySQL server for the local desktop application**. The current CUBI cloud PostgreSQL database is not being replaced.

| Dimension | SQLite local database | MySQL/PostgreSQL local server |
|---|---|---|
| Installation | Embedded library; no separate DB server service | Separate server installation/service and configuration |
| Runtime footprint | Usually substantially smaller for the database component; measure total application package and RAM | Larger due to server process, service management, and supporting files |
| Administration | Minimal; database is an application-managed file | Server setup, users, ports, service lifecycle, backup/configuration |
| Single-user local work | Excellent fit for many desktop/mobile application workloads | Capable, but may be operationally heavier than needed |
| Read concurrency | Multiple readers supported | Multiple readers supported |
| Write concurrency | One writer at a time per database file; writes are serialized | Designed for more concurrent writers |
| Multi-user LAN access | Do not share the database file directly over a network filesystem | Better fit for multiple clients over a network |
| Portability | Single database file format is cross-platform | Usually requires dump/restore, replication, or migration tooling |
| Backup/restore | Simple file/package workflow when performed safely through SQLite backup mechanisms | Mature server backup and restore mechanisms |
| SQL/features | Different feature set and some SQL/typing/extension differences | Richer server features, roles, extensions, and operational controls |
| Scale | Strong for device-local data and modest write concurrency | Better for shared, high-concurrency, centralized enterprise data |

SQLite's official guidance describes it as a strong fit for local application storage, mobile devices, and application file formats, while recommending client/server databases when many clients access a shared database over a network or high concurrent write volume is required. SQLite allows multiple readers but only one writer at a time per database file. WAL mode can improve reader/writer coexistence, but WAL databases must remain on the same host and should not be placed on network filesystems.

## 6. What is gained by using SQLite locally?

- No separate database server process to install, start, monitor, or upgrade.
- Smaller database-specific installation and runtime footprint; actual total savings require measurement.
- Less configuration and fewer local administration tasks.
- A portable database file that can be transferred between supported desktop operating systems and mobile platforms.
- A natural local storage format for offline project workspaces.
- Simpler backup/export workflows when using SQLite's supported backup mechanisms.
- Potentially lower latency for local operations because the application and database are on the same device.
- One embedded database technology can be used on both desktop and mobile, simplifying local storage and transfer tooling.

## 7. What is lost or constrained?

- SQLite is not a drop-in replacement for MySQL or PostgreSQL. SQL dialect, data types, constraints, migrations, functions, extensions, and query behavior must be checked.
- Only one writer can modify a given SQLite database file at a time. This is often acceptable for a single-user desktop app with short transactions, but it can become a bottleneck for heavy concurrent writes.
- A SQLite database file should not be directly shared by multiple computers over a network filesystem. Multi-user LAN/private deployments should use a client/server database or a local application server that owns the database file and exposes application APIs.
- Server-grade account/role management and centralized administration are not provided by SQLite itself; CUBI must enforce application-level authorization and protect local files.
- A file-based database increases the importance of device encryption, OS permissions, safe backups, recovery testing, and protection against file theft or corruption.
- SQLite and server-database schema differences can complicate portability unless CUBI deliberately maintains a portable schema and database-adapter layer.

## 8. Desktop-to-mobile data transfer and synchronization

Using SQLite on both desktop and mobile can make **database-file portability** much easier because the core SQLite file format is cross-platform. However, simply copying a live database file is not a complete synchronization strategy.

Recommended design:

1. Define a canonical CUBI project data model and stable IDs independent of database engine.
2. Use versioned schema migrations and a database adapter/repository layer; avoid leaking SQLite-, MySQL-, or PostgreSQL-specific SQL into domain logic.
3. For deliberate project transfer, create a **CUBI Project Package** containing a consistent SQLite snapshot, attachments, a manifest, schema version, project identity, and integrity metadata.
4. Use SQLite's Online Backup API or an equivalent safe snapshot mechanism; do not blindly copy a live database while WAL/journal activity is in progress.
5. On import, validate package integrity, schema compatibility, project identity, and referential integrity; then migrate to the target schema version.
6. For ongoing multi-device synchronization, exchange versioned application-level changes/events with conflict detection and resolution. Do not attempt to synchronize by copying the live SQLite database file back and forth.
7. Preserve audit history and make conflicting edits visible; never silently discard one user's project changes.

This provides two distinct capabilities: reliable **export/import or device migration**, and ongoing **multi-device synchronization**. The first is simpler; the second is a substantial separate engineering problem.

## 9. Engineering correctness requirements

Changing the local database engine must not change Engineering behavior or results. The same validated domain engine and test vectors must cover Web, Desktop, and Mobile, including:

- CPM and all supported relationship types and lags/leads.
- Data date, calendars, inheritance, exceptions, and time zones.
- Constraints, progress, actuals, out-of-sequence behavior, and rescheduling.
- Baselines and comparisons.
- Resources, rates, capacities, spreads, costs, and EVM.
- Import/export fidelity and project-package round trips.

The database adapter must preserve transaction boundaries, precision, null/empty semantics, date/time handling, ordering, and referential integrity. Any difference in calculated outputs is a release-blocking defect.

## 10. Deployment modes

| Mode | Runtime | Data location | Intended use |
|---|---|---|---|
| CUBI Web | Browser + cloud services | Current cloud PostgreSQL | Hosted cloud users |
| CUBI Desktop Local | Installed desktop + local services | SQLite candidate by default for single-user local work | Individual/offline project work |
| CUBI Desktop Private/Team | Desktop clients + private application/database server | PostgreSQL or another approved client/server DB | Multi-user organization/LAN |
| CUBI Mobile | Installed Android/iOS app | Local SQLite candidate + controlled sync | Field work and selected offline workflows |

The same project package and domain model should support controlled movement between these modes. A desktop app that is merely a browser wrapper with all requests still sent to the cloud does not satisfy the local-first/offline objective.

## 11. Main risks and proof required

Before any implementation approval, a prototype and benchmark should measure:

- Installer size, installed footprint, idle/peak RAM, CPU, startup time, battery, and disk usage.
- Desktop and mobile SQLite read/write performance using representative large CUBI projects.
- Concurrent read/write behavior, transaction duration, lock contention, crash recovery, and power-loss recovery.
- Full project export/import between Windows, macOS, Linux, Android, and iOS as applicable.
- Attachment packaging, integrity validation, encryption, backup, restore, and schema upgrades.
- Round-trip fidelity between local SQLite and current cloud PostgreSQL.
- Multi-device synchronization, offline edits, conflict handling, retries, and duplicate prevention.
- Identical Engineering calculation results across all runtimes and storage adapters.
- Data isolation, local file protection, authorization, audit, and recovery from a damaged device.

No percentage reduction in install size, RAM, server load, or cost should be claimed until measured on representative devices and real CUBI workloads.

## 12. Dependencies, boundaries, and non-goals

- Current Engineering release acceptance remains the immediate priority; this idea must not interrupt it.
- The native CUBI Assistant (Idea 001 and the separately prioritized assistant work) must be completed before this lowest-priority platform concept is activated.
- The current cloud PostgreSQL/Supabase data architecture remains unchanged unless separately reviewed and explicitly approved.
- No implementation, deployment, schema migration, database replacement, or agent mission is authorized by this record.
- No license authority, license enforcement, device activation, or licensing-system redesign is included in this idea.
- No claim is made that every feature can run offline on every mobile device.
- No direct shared-file access to a SQLite database over a network filesystem is permitted as a multi-user architecture.
- Desktop/mobile database-file transfer is not equivalent to live synchronization.

## 13. Activation gate

This idea remains **LOWEST / LAST**. It may be reconsidered only after Engineering release acceptance, completion of the native CUBI Assistant, review of all higher-priority commitments, and a separate explicit product-owner decision. Any future activation requires a technical discovery phase, a prototype, platform/database compatibility tests, synchronization design, security review, and a measured delivery estimate.

Until then, this is a preservation and feasibility record only. Do not convert it into an Issue, PR, milestone, sprint item, or implementation task.


## 14. Product-owner clarification — selectable local database architecture (2026-12-02)

The intended desktop experience is a professional installable CUBI application, comparable in product form to established desktop project-management software, while retaining CUBI's own shared Web/Desktop/Mobile architecture. A key requirement is that the user or organization can select the appropriate database deployment mode when setting up the application/workspace, rather than being locked into one local database choice.

**Important correction to the earlier comparison in Sections 3 and 5:** the local database comparison of interest is **SQLite versus PostgreSQL**, not SQLite versus MySQL. MySQL is not part of this clarified decision.

### Selectable deployment modes

| CUBI mode | Database choice / location | Intended use |
|---|---|---|
| CUBI Web / Cloud | PostgreSQL Cloud (current Supabase PostgreSQL remains unchanged) | Hosted online workspaces |
| CUBI Desktop Personal | SQLite local | Single-user desktop, simple installation, local/offline work |
| CUBI Desktop Organization / Multi-user | PostgreSQL Local or an organization-managed PostgreSQL server | Shared organizational data and concurrent users |
| CUBI Mobile | SQLite local | Device-local storage and selected offline workflows |
| CUBI Hybrid | A supported local database plus controlled synchronization with Cloud | Local work with synchronization when connected |

The setup experience should explain the implications and guide the user: SQLite is the natural lightweight embedded choice for a personal desktop/mobile workspace; PostgreSQL is the client/server choice for organizational deployments and concurrent multi-user access. The exact setup flow and whether a database can later be changed in-place require technical design and must not be assumed.

### Shared product behavior

Regardless of the selected database or execution mode:

- CUBI must retain one shared domain model, project format, validation rules, and authoritative Engineering calculation behavior.
- The Engineering engine must not depend directly on a specific database dialect.
- A database adapter/repository and migration strategy must preserve data types, numeric precision, dates/time zones, transactions, constraints, and referential integrity.
- Moving a project between SQLite and PostgreSQL must use a validated CUBI project package/import-export path; it must not be treated as a raw live database-file copy.
- Multi-device synchronization is a separate capability based on versioned changes/events, stable IDs, conflict detection/resolution, idempotency, and audit; copying SQLite files back and forth is not synchronization.
- The same WBS, activities, relationships, calendars, baselines, resources, costs, progress, and other supported project information must survive transfer without loss or changed calculation results.

### Relationship to Idea 001

The installable Desktop and Mobile clients may host local inference runtimes for the CUBI native assistant described in Idea 001. This is a potential integration point only; the two ideas remain separately recorded and neither authorizes implementation. The desktop/mobile platform can also operate without local AI.

### Product intent and boundary

The desired outcome is one CUBI product available as Web, Desktop, and Mobile applications, with user-appropriate database selection and optional local/offline operation—not three independently evolving products. This clarification is part of Idea 002 only. It does not create a new issue, milestone, implementation task, or change to current Engineering priorities.

---

**Record type:** Product ideas / feasibility summaries / conceptual architectures  
**Implementation status:** Not started; not authorized  
**Priority:** Lowest / last  
