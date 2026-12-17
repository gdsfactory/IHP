"""Run FastHenry (``$FASTHENRY_BIN`` or ``fasthenry`` on PATH).

Example::

    from tools.fasthenry.parse import parse_zc
    from tools.fasthenry.run import run

    z = parse_zc(run("inductor2.inp"))
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from tools.common.solvers import require_binary

__all__ = ["run"]


def run(inp_path: str | Path) -> str:
    """Solve *inp_path* in its directory and return the ``Zc.mat`` it writes there (text).

    Raises:
        FileNotFoundError: the solver binary is missing.
        subprocess.CalledProcessError: the solver failed.
    """
    inp_path = Path(inp_path)
    binary = require_binary("FASTHENRY_BIN", "fasthenry")
    subprocess.run(
        [binary, inp_path.name],
        cwd=inp_path.parent,
        capture_output=True,
        text=True,
        check=True,
    )
    return (inp_path.parent / "Zc.mat").read_text()
