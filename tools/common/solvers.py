"""Find an EM solver binary: the path in its environment variable, else the first of its names on ``PATH``.

Example::

    from tools.common.solvers import find_binary

    find_binary("FASTHENRY_BIN", "fasthenry")  # "/usr/local/bin/fasthenry" or None
"""

from __future__ import annotations

import os
import shutil

__all__ = ["find_binary", "require_binary"]


def find_binary(env: str, *names: str) -> str | None:
    """``$env`` when set, else the first of *names* found on ``PATH``; ``None`` when neither is there."""
    if path := os.environ.get(env):
        return shutil.which(path) or path
    return next(filter(None, map(shutil.which, names)), None)


def require_binary(env: str, *names: str) -> str:
    """:func:`find_binary`, raising when the solver is missing.

    Raises:
        FileNotFoundError: neither ``$env`` nor any of *names* on ``PATH``.
    """
    if path := find_binary(env, *names):
        return path
    raise FileNotFoundError(
        f"{names[0]} not found: set {env} or put it on PATH (see tools/install_solvers.sh)"
    )
