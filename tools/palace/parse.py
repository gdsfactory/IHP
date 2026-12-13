"""Palace postprocessing CSVs: ``terminal-C.csv`` (F), ``terminal-M.csv`` (H) and their kin.

Format: a header ``i, C[i][1] (F), C[i][2] (F), ...`` then one row per terminal, its index first.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

__all__ = ["read_terminal_matrix"]


def read_terminal_matrix(path: str | Path) -> np.ndarray:
    """The terminal matrix in *path* (SI units), rows and columns in terminal-index order."""
    table = np.atleast_2d(np.loadtxt(path, delimiter=",", skiprows=1))
    return table[np.argsort(table[:, 0]), 1:]
