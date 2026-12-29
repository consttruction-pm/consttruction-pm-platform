"""Server-side provider connection layer for CUBI AI (mission 63841).

Scope and boundaries (owner-approved decision 2026-12-29):

* The deterministic, provider-free native assistant
  (``construction_pm.ai_assistant_orchestration`` and the
  ``construction_pm.intelligence`` language engine) does not import this
  package and must never do so. The native assistant's behaviour is unchanged
  by anything that lives here.
* Everything in this package is server-side only. Adapters talk to remote
  inference endpoints over HTTPS using credentials read exclusively from the
  server process environment. No key is stored on disk, shipped to a client,
  written to a log line, embedded in an error message, or returned in any
  response body.
* This package adds no parallel tool engine. The tools advertised to a model
  are projected from the same canonical surface the native assistant and the
  MCP connector use (``AIActionRuntime.tools`` and
  ``CapabilityContract.public_contract``), so a tool is defined exactly once.
* Model output is never trusted with authority: a model may only *request* a
  tool call. Every call passes server-side schema validation, scope and
  permission checks, and every write-class call goes through the existing
  propose/decide/execute approval chain. Reads may execute; writes never do
  without a human decision recorded server-side.
"""
