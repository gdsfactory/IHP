"""Shared test geometry, analytic references and golden comparison for the EM solver tests."""

from __future__ import annotations

import math
import os
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

import gdsfactory as gf
import numpy as np
import shapely

import ihp.sg13g2

LAYER = ihp.sg13g2.LAYER
STACK = ihp.sg13g2.LAYER_STACK.layers
GOLDEN = Path(__file__).parent / "tools" / "golden"
EPS0_F_PER_UM = 8.8541878128e-18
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


def parallel_plate(bottom: float = 20.0, top: float = 8.0) -> gf.Component:
    """A *top* µm Metal5 square centred over a *bottom* µm Metal4 square, a pin port on each."""
    c = gf.Component()
    c.add_polygon(
        [(0, 0), (bottom, 0), (bottom, bottom), (0, bottom)], layer=LAYER.Metal4drawing
    )
    o = (bottom - top) / 2
    c.add_polygon(
        [(o, o), (o + top, o), (o + top, o + top), (o, o + top)],
        layer=LAYER.Metal5drawing,
    )
    c.add_port(
        "bottom",
        center=(0, bottom / 2),
        width=1,
        orientation=180,
        layer=LAYER.Metal4pin,
    )
    c.add_port(
        "top",
        center=(o + top, bottom / 2),
        width=1,
        orientation=0,
        layer=LAYER.Metal5pin,
    )
    return c


def straight_wire(level: str, length: float, width: float) -> gf.Component:
    """A *length* x *width* µm wire on stack *level*, ports ``a`` and ``b`` at its ends."""
    name = str(STACK[level].layer).removesuffix("drawing")
    c = gf.Component()
    c.add_polygon(
        [(0, 0), (length, 0), (length, width), (0, width)],
        layer=getattr(LAYER, f"{name}drawing"),
    )
    pin = getattr(LAYER, f"{name}pin")
    c.add_port("a", center=(0, width / 2), width=width, orientation=180, layer=pin)
    c.add_port("b", center=(length, width / 2), width=width, orientation=0, layer=pin)
    return c


def plate_capacitance(bottom: float = 20.0, top: float = 8.0) -> float:
    """Metal5-over-Metal4 plate capacitance (F): εA/d plus the Yuan–Trick line-over-plane fringe per edge.

    Yuan & Trick, IEEE EDL 3(12) 1982: C/(εL) = w/h + 0.77 + 1.06 (w/h)^0.25 + 1.06 (t/h)^0.5; the excess over
    w/h, halved, is the fringe of one edge, times the top plate's perimeter. *bottom* must overhang by several h.
    """
    del bottom  # the Metal4 plate stands in for the ground plane
    h = STACK["metal5"].zmin - (STACK["metal4"].zmin + STACK["metal4"].thickness)
    t = STACK["metal5"].thickness
    edge = (0.77 + 1.06 * (top / h) ** 0.25 + 1.06 * (t / h) ** 0.5) / 2
    return 4.1 * EPS0_F_PER_UM * (top * top / h + 4 * top * edge)


def bar_inductance(length: float, width: float, thickness: float) -> float:
    """Rosa/Grover partial self-inductance (H) of a rectangular bar, µm: (μ0 l/2π)[ln(2l/(w+t)) + 1/2 + 0.2235(w+t)/l]."""
    s = width + thickness
    return 2e-7 * length * 1e-6 * (math.log(2 * length / s) + 0.5 + 0.2235 * s / length)


def square_loop() -> gf.Component:
    """A Manhattan one-turn TopMetal2 loop (40 µm outside, 4 µm wide), ports P1/P2 facing across a 2 µm gap."""
    c = gf.Component()
    c.add_polygon(
        [(-20, 0), (-1, 0), (-1, 4), (-16, 4), (-16, 36), (16, 36), (16, 4), (1, 4)]
        + [(1, 0), (20, 0), (20, 40), (-20, 40)],
        layer=LAYER.TopMetal2drawing,
    )
    c.add_port("P1", center=(-1, 2), width=4, orientation=0, layer=LAYER.TopMetal2pin)
    c.add_port("P2", center=(1, 2), width=4, orientation=180, layer=LAYER.TopMetal2pin)
    return c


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
