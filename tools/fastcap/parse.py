"""Maxwell capacitance matrix from FastCap2 or FasterCap standard output.

- FastCap2 (``mulDisplay.c``): ``CAPACITANCE MATRIX, <prefix>farads``, a header row of column indices, then a row
  ``<name>%GROUP<n> <i> c_i1 c_i2 ...`` per conductor, scaled by the prefix.
- FasterCap: ``Capacitance matrix is:``, ``Dimension N x N``, then ``g<k>_<name> c_k1 ...`` in farads, printed
  after every refinement pass; the last matrix is the result.
"""

from __future__ import annotations

import re

import numpy as np

__all__ = ["parse_capacitance"]

PREFIX = {
    "": 1.0,
    "milli": 1e-3,
    "micro": 1e-6,
    "nano": 1e-9,
    "pico": 1e-12,
    "femto": 1e-15,
    "atto": 1e-18,
}


def parse_capacitance(text: str) -> tuple[list[str], np.ndarray]:
    """(conductor names, Maxwell C matrix in F) of the last matrix in *text*.

    Raises:
        ValueError: no capacitance matrix in *text*.
    """
    lines = text.splitlines()
    starts = [
        i
        for i, line in enumerate(lines)
        if line.startswith("CAPACITANCE MATRIX,")
        or line.strip() == "Capacitance matrix is:"
    ]
    if not starts:
        raise ValueError("no capacitance matrix in the solver output")
    start = starts[-1]
    if lines[start].startswith("CAPACITANCE MATRIX,"):  # FastCap2
        unit = lines[start].split(",", 1)[1].strip().removesuffix("farads")
        rows = []
        for line in lines[start + 2 :]:
            fields = line.split()
            if len(fields) < 3:
                break
            rows.append(fields)
        names = [fields[0].split("%")[0] for fields in rows]
        values = [[float(v) for v in fields[2:]] for fields in rows]
        return names, np.array(values) * PREFIX[unit]
    # FasterCap
    dimension = next(
        line for line in lines[start:] if line.strip().startswith("Dimension")
    )
    n = int(dimension.split()[1])
    rows = [line.split() for line in lines[start:] if re.match(r"\s*g\d+_", line)][:n]
    names = [re.sub(r"^g\d+_", "", fields[0]) for fields in rows]
    return names, np.array([[float(v) for v in fields[1:]] for fields in rows])
