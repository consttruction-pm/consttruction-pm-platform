# Install and verify in Qoder Desktop

## Before importing

- Use Qoder Desktop (not a Qoder Cloud Agent session) for plugin import and load verification.
- Open the CUBI repository workspace in the desktop client.
- Ensure you have a recoverable working tree and do not allow the plugin task to change unrelated Engineering work.
- The package contains no credentials and no live MCP/API connection.

## Import

1. Open **Extensions → Plugins → Add Plugins**.
2. Choose **Import plugin**.
3. Select this plugin root folder, the one containing `.qoder-plugin/plugin.json`. If importing a ZIP is supported by your installed client, use the ZIP with that same structure and no extra wrapper folder.
4. Enable the plugin at user scope or project scope as desired.
5. Start a new task and type `/`; verify these commands appear:
   - `cubi-audit`
   - `cubi-status`
   - `cubi-scenario-review`
   - `cubi-release-gate`
   - `cubi-handoff`

## Smoke test

Run `/cubi-audit` and require the agent to:
- report exact HEAD SHA and working-tree state;
- read the canonical assistant status and security docs;
- cite real source paths and tests;
- identify that plugin load is not proof of live CUBI connectivity;
- avoid modifying files.

Then run `/cubi-handoff` and confirm the checkpoint is factual and includes the single next step.

## If commands are missing

- Confirm the plugin is enabled.
- Confirm the selected import folder contains `.qoder-plugin/plugin.json`.
- Open a new task or restart the client if required.
- Check command/skill naming conflicts.
- Do not create duplicate standalone skills or commands as a workaround until the plugin import path has been diagnosed.

## Acceptance checklist

- [ ] Plugin appears in Installed and is enabled.
- [ ] All five commands appear in the slash menu.
- [ ] Five Skills are discoverable (automatic or slash invocation).
- [ ] `/cubi-audit` returns correct repository SHA and evidence.
- [ ] No CUBI secrets or direct database credentials are requested or stored.
- [ ] No source file is modified by the read-only smoke test.
- [ ] Plugin package hash and Qoder Desktop version are recorded.
