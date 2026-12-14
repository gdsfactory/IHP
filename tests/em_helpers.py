"""Shared test geometry, analytic references and golden comparison for the EM solver tests."""

from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

import gdsfactory as gf
import numpy as np
import shapely

import ihp.sg13g2
from tools.examples import LAYER

GOLDEN = Path(__file__).parent / "tools" / "golden"
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def normalise(text: str) -> str:
    """Every number to 6 significant digits (and -0 to 0), so goldens survive float noise."""

    def six(match: re.Match) -> str:
        return f"{round(float(match.group()), 12) + 0.0:.6g}"

    return NUMBER.sub(six, text)


def panel_surface(text: str) -> list[str]:
    """A FastCap panel file as the surface it covers: panel count per conductor; per plane, summed area and union.

    gmsh triangulates the same faces differently across platforms, so panels cannot be compared one by one.
    Each conductor gives its panel count (the mesh density). Each axis-aligned plane gives its summed panel
    area (µm², 6 significant digits; an overlap shows here) and the outline of the panels' union, snapped to
    1 pm (a gap, a moved edge or a moved hole shows here).
    """
    title, *panels = text.splitlines()
    planes = defaultdict(list)
    counts = Counter()
    for line in panels:
        _, name, *values = line.split()
        counts[name] += 1
        corners = np.array(values, dtype=float).reshape(-1, 3) * 1e6  # metres -> µm
        # ponytail: axis-aligned planes only (Manhattan conductors); sloped walls need a per-normal grouping
        axis = int(np.argmin(np.ptp(corners, axis=0)))
        at = " ".join(
            sorted({f"{c:.6g}" for c in corners[:, axis]})
        )  # one value unless tilted
        plane = (name, "xyz"[axis], at)
        planes[plane].append(shapely.Polygon(np.delete(corners, axis, axis=1)))
    lines = [title, *(f"{name}: n={n}" for name, n in sorted(counts.items()))]
    for (name, axis, at), polygons in sorted(planes.items()):
        union = shapely.set_precision(shapely.unary_union(polygons), 1e-6).simplify(0)
        area = sum(polygon.area for polygon in polygons)
        lines.append(
            f"{name} {axis}={at} area={area:.6g} {shapely.normalize(union).wkt}"
        )
    return lines


def assert_golden(
    path: Path, golden: Path, compare: Callable[[str], object] = normalise
) -> None:
    """*path* equals *golden* after *compare* (:func:`normalise`); ``UPDATE_GOLDENS=1`` rewrites the golden instead."""
    if os.environ.get("UPDATE_GOLDENS"):
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(path.read_text())
    assert compare(path.read_text()) == compare(golden.read_text()), golden.name


def dipole(
    arm: float = 150.0, width: float = 10.0, gap: float = 10.0, pad: float = 60.0
) -> gf.Component:
    """A TopMetal2 dipole along x from IHP cells: two *arm* x *width* µm ``straight_metal`` arms across a *gap*
    µm feed at the origin, a *pad* µm square ``bondpad`` (TopMetal2 only) at each outer end; port ``feed`` in the
    gap, facing +x."""
    cells = ihp.sg13g2.cells
    c = gf.Component()
    for sign in (-1, 1):
        a = c << cells.straight_metal(length=arm, width=width)
        if sign > 0:
            a.dmove((gap / 2, 0))
        else:
            a.dmirror_x(0).dmove((-gap / 2, 0))
        p = c << cells.bondpad(shape="square", diameter=pad, stack=False)
        p.dmove((sign * (gap / 2 + arm + pad / 2), 0))
    c.add_port(
        "feed", center=(0, 0), width=width, orientation=0, layer=LAYER.TopMetal2pin
    )
    return c
