"""Run FasterCap (``$FASTERCAP_BIN`` or ``FasterCap`` on PATH) or FastCap2 (``$FASTCAP_BIN`` or ``fastcap``).

Example::

    from tools.fastcap.parse import parse_capacitance
    from tools.fastcap.run import run

    names, c = parse_capacitance(run("cmom.lst"))
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from tools.common.solvers import require_binary

__all__ = ["run"]


def run(
    lst_path: str | Path,
    *,
    solver: str = "fastercap",
    accuracy: float = 0.01,
    timeout: float | None = None,
) -> str:
    """Solve the list file *lst_path* (in its directory) and return the solver's standard output.

    FasterCap runs headless (``-b``) with automatic refinement down to the relative error *accuracy* (``-a``);
    FastCap2 (``-l``) uses the panels as written, so *accuracy* does not apply to it. *timeout* (s) bounds the
    run: FasterCap 6.4's multithreaded auto-refinement occasionally stalls on a model it otherwise solves in
    seconds (measured on cmomi: 24 s, then > 150 s on an identical rerun).

    Raises:
        FileNotFoundError: the solver binary is missing.
        subprocess.CalledProcessError: the solver failed.
        subprocess.TimeoutExpired: the run took longer than *timeout*.
    """
    lst_path = Path(lst_path)
    if solver == "fastercap":
        binary = require_binary("FASTERCAP_BIN", "FasterCap")
        command = [binary, "-b", lst_path.name, f"-a{accuracy}"]
    elif solver == "fastcap2":
        binary = require_binary("FASTCAP_BIN", "fastcap", "FastCap2")
        command = [binary, f"-l{lst_path.name}"]
    else:
        raise ValueError(f"solver {solver!r}: 'fastercap' or 'fastcap2'")
    return subprocess.run(
        command,
        cwd=lst_path.parent,
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    ).stdout
