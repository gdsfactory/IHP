"""FastHenry ``Zc.mat``: one impedance matrix per frequency (``induct.c``).

Format::

    Row 1:  n1  to  n2, port name: p          # row headers, possibly in reverse order
    Impedance matrix for frequency = 1e+06 2 x 2
     0.5 +0.00062832j   -0.01 -0.0001j        # one line per row, Z = R + jωL in ohms
"""

from __future__ import annotations

import math
import re

import numpy as np

__all__ = ["parse_zc", "rl_from_z"]

HEADER = re.compile(r"Impedance matrix for frequency = (\S+) (\d+) x (\d+)")
ENTRY = re.compile(
    r"([-+]?[\d.]+(?:[eE][-+]?\d+)?)\s*([-+]\s*[\d.]+(?:[eE][-+]?\d+)?)j"
)


def parse_zc(text: str) -> dict[float, np.ndarray]:
    """Frequency (Hz) -> complex impedance matrix (ohm) of a ``Zc.mat`` *text*."""
    lines = text.splitlines()
    result = {}
    for i, line in enumerate(lines):
        if match := HEADER.match(line.strip()):
            rows = int(match.group(2))
            result[float(match.group(1))] = np.array(
                [
                    [
                        complex(float(re_), float(im.replace(" ", "")))
                        for re_, im in ENTRY.findall(row)
                    ]
                    for row in lines[i + 1 : i + 1 + rows]
                ]
            )
    return result


def rl_from_z(z: np.ndarray, frequency: float) -> tuple[np.ndarray, np.ndarray]:
    """(R in ohm, L in H) of the impedance matrix *z* at *frequency* (Hz): R = Re Z, L = Im Z / 2πf."""
    return z.real, z.imag / (2 * math.pi * frequency)
