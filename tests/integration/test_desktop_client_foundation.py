from pathlib import Path


def test_desktop_runtime_foundation_exists() -> None:
    root = Path("apps/desktop/src")
    assert (root / "runtime.ts").exists()
    assert (root / "index.ts").exists()


def test_desktop_is_marked_as_standalone_surface() -> None:
    package = Path("apps/desktop/package.json").read_text()
    assert '"@construction-pm/desktop"' in package


def test_desktop_workspace_shell_reuses_the_engineering_window_design() -> None:
    root = Path("apps/desktop/src")
    assert (root / "workspace-shell.ts").exists()
    assert (root / "workspace-shell.test.ts").exists()

    shell = (root / "workspace-shell.ts").read_text(encoding="utf-8")
    index = (root / "index.ts").read_text(encoding="utf-8")
    assert "export class DesktopWorkspaceShell" in shell
    assert 'export * from "./workspace-shell.js";' in index

    # The window vocabulary and open/close rules come from the Web workspace.
    assert '"../../web/src/workspace-navigation.ts"' in shell
    assert '"../../web/src/workspace-windows.ts"' in shell

    # Edits and scheduling stay on the shared client contracts.
    assert "sync-mutation.v1" in shell
    assert "this.runtime.scheduleOffline(core, input)" in shell
