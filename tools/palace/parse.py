"""Palace postprocessing CSVs: ``terminal-C.csv`` (F), ``terminal-M.csv`` (H), ``port-S.csv`` and their kin.

Format: a header of comma-separated column names (``i, C[i][1] (F), ...``, ``f (GHz), |S[1][1]| (dB), ...``)
then one row of numbers per terminal or frequency.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import skrf

__all__ = ["read_columns", "read_s_parameters", "read_terminal_matrix"]


def read_terminal_matrix(path: str | Path) -> np.ndarray:
    """The terminal matrix in *path* (SI units), rows and columns in terminal-index order."""
    table = np.atleast_2d(np.loadtxt(path, delimiter=",", skiprows=1))
    return table[np.argsort(table[:, 0]), 1:]


def read_columns(path: str | Path) -> dict[str, np.ndarray]:
    """Column name (stripped, as in the header) -> its values, of any Palace CSV."""
    path = Path(path)
    names = [name.strip() for name in path.read_text().splitlines()[0].split(",")]
    table = np.atleast_2d(np.loadtxt(path, delimiter=",", skiprows=1))
    return dict(zip(names, table.T))


def read_s_parameters(path: str | Path, z0: float = 50.0) -> skrf.Network:
    """The S matrix in a Palace ``port-S.csv`` (columns ``|S[i][j]| (dB)``, ``arg(S[i][j]) (deg.)`` per
    frequency in GHz) as a scikit-rf Network referenced to *z0* Ω; entries Palace did not write are NaN."""
    columns = read_columns(path)
    pairs = [
        tuple(int(k) for k in name[3:].split("|")[0].strip("[]").split("]["))
        for name in columns
        if name.startswith("|S[")
    ]
    n = max(max(pair) for pair in pairs)
    frequency = np.atleast_1d(columns["f (GHz)"]) * 1e9
    s = np.full((len(frequency), n, n), np.nan, dtype=complex)
    for i, j in pairs:
        magnitude = 10 ** (columns[f"|S[{i}][{j}]| (dB)"] / 20)
        phase = np.radians(columns[f"arg(S[{i}][{j}]) (deg.)"])
        s[:, i - 1, j - 1] = magnitude * np.exp(1j * phase)
    return skrf.Network(
        frequency=skrf.Frequency.from_f(frequency, unit="Hz"), s=s, z0=z0
    )
