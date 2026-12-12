"""Where a staging helper's own checkout is, and the guard that its product imports came from there.

Why this exists
---------------
The three ``stage-*.py`` helpers under ``apps/web/e2e`` each prepend ``<checkout>/src`` to ``sys.path`` before
importing ``construction_pm``, because the fixture row they write has to be written by the code the browser run
is meant to be testing. All three computed that root as ``Path(__file__).resolve().parents[2]``, which is
``apps`` — no ``src`` beside it. The insert therefore resolved nothing, the import fell through to a
namespace-importable copy of ``construction_pm`` from an unrelated clone on this host, and the helper still
printed success. Measured by loading the committed ``stage-shared-reference.py`` the way the probe does: 379
``construction_pm`` modules resolved, 379 of them outside this checkout and 0 inside. Measured
line-ending-normalized against this head, that foreign tree differs in three of the nine product modules the
three helpers import — ``activity_master_repository.py``, ``p6_resource_assignment_repository.py`` and
``scenario_diff.py`` — the first two of which are how the cost row is written.

The arithmetic is the one ``production-login-server.py:25`` already uses: ``parents[3]`` from
``<checkout>/apps/web/e2e/<script>.py`` — e2e, web, apps, checkout. ``assert_own_checkout`` is what stops the
class of mistake from being silent again; ``construction_pm`` has no ``__file__`` on this host, so the check
walks the loaded submodules rather than the package. A wrong checkout raises; it does not stage.
"""

from __future__ import annotations

import sys
from pathlib import Path


def checkout_root(script_file: str | Path) -> Path:
    """The repository that owns ``apps/web/e2e/<script>.py``, refusing a root with no product source."""
    root = Path(script_file).resolve().parents[3]
    if not (root / "src" / "construction_pm").is_dir():
        raise SystemExit(
            "STAGING_CHECKOUT_UNRESOLVED: %s has no src/construction_pm beside it" % root
        )
    return root


def assert_own_checkout(root: Path) -> None:
    """Raise if any loaded ``construction_pm`` module came from outside ``root/src``."""
    own = (root / "src").resolve()
    strays = sorted(
        {
            str(Path(module.__file__).resolve())
            for name, module in sys.modules.items()
            if name.startswith("construction_pm") and getattr(module, "__file__", None)
            and not Path(module.__file__).resolve().is_relative_to(own)
        }
    )
    if strays:
        raise SystemExit(
            "STAGING_CHECKOUT_MISMATCH: construction_pm loaded from outside %s — %s" % (own, strays[:2])
        )
