---
name: cubi-audit
description: Audit the current CUBI repository's Engineering and Enterprise assistant capability coverage using source evidence and current HEAD.
---

Perform an evidence-based audit of the current CUBI repository.

1. Report repository, branch, clean/dirty state and exact HEAD SHA.
2. Read canonical assistant architecture, security, tool/API, implementation-status and capability-matrix documents.
3. Inspect current source routes, application services, repositories, authorization and tests for each claimed capability.
4. Produce a concise matrix: environment, capability, source path/symbol, API/service, grant, side-effect, tests, status.
5. Distinguish real implementation from docs, shells, mocks, fixtures and planned work.
6. Report only tests actually executed and include exact commands/results.
7. Do not edit files unless the user separately asks for implementation.
