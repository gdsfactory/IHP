"""FastHenry input (``.inp``) of a layout: its extracted nets as a network of rectangular segments.

Example::

    import ihp.sg13g2
    from tools.fasthenry.export import write_inp

    ihp.sg13g2.PDK.activate()
    write_inp(ihp.sg13g2.cells.inductor2(), "sg13g2", "inductor2.inp", frequencies=(1e6, 1e10))

Each net's polygons on a conductor level are cut into rectangles (:func:`rectangles`). A rectangle is a node at
its centre and one segment from there to every point it connects through: the midpoint of the edge it shares
with a neighbour, a terminal (port) on it, a via landing. Segments are as wide as the rectangle across them and as
thick as the level, at its mid height, with ``sigma`` in S/µm (``.units um``). A via cut shorts (``.equiv``) the
landings above and below it: via resistance and inductance are left out. Each port pair is one ``.external``.

# ponytail: Manhattan only. A 45° or curved shape is staircased on *grid* (strips sampled at their middle), so
# its current path zig-zags; an exact model needs path skeletonisation (centre lines of the traces).
"""

from __future__ import annotations

import importlib
import itertools
import math
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import gdsfactory as gf
import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

from tools.common.geometry import CONDUCTING, layer_stack
from tools.common.nets import Nets, extract_nets

__all__ = ["Network", "Segment", "network", "port_pairs", "rectangles", "write_inp"]

Rect = tuple[float, float, float, float]  # x0, y0, x1, y1 in µm
TOLERANCE_UM = 1e-6


@dataclass(frozen=True)
class Segment:
    """A straight bar from node *a* to node *b*: *width* and *height* in µm, *sigma* in S/µm."""

    a: str
    b: str
    width: float
    height: float
    sigma: float


@dataclass
class Network:
    """Nodes (name -> x, y, z in µm), segments, shorted node pairs and ports ``(node a, node b, name)``."""

    nodes: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    segments: list[Segment] = field(default_factory=list)
    equivs: list[tuple[str, str]] = field(default_factory=list)
    ports: list[tuple[str, str, str]] = field(default_factory=list)

    def node(self, x: float, y: float, z: float) -> str:
        """The node at (x, y, z), added when new; points closer than 1 pm are one node."""
        key = (round(x, 6) + 0.0, round(y, 6) + 0.0, round(z, 6) + 0.0)
        for (
            name,
            position,
        ) in self.nodes.items():  # ponytail: O(n) lookup, index by key if networks grow
            if position == key:
                return name
        name = f"N{len(self.nodes) + 1}"
        self.nodes[name] = key
        return name


def is_manhattan(polygon: Polygon) -> bool:
    rings = [polygon.exterior, *polygon.interiors]
    return all(
        abs(x0 - x1) < TOLERANCE_UM or abs(y0 - y1) < TOLERANCE_UM
        for ring in rings
        for (x0, y0), (x1, y1) in zip(ring.coords, ring.coords[1:])
    )


def rectangles(polygon: Polygon, grid: float = 1.0) -> list[Rect]:
    """*polygon* as axis-aligned rectangles: vertical strips (cut at its vertices, and also every *grid* µm when
    it is not Manhattan), each strip's spans at its middle; neighbouring strips with the same span are merged."""
    x0, y0, x1, y1 = polygon.bounds
    rings = [polygon.exterior, *polygon.interiors]
    cuts = sorted({round(x, 6) for ring in rings for x, _ in ring.coords})
    if not is_manhattan(
        polygon
    ):  # grid cuts between the vertices, none closer than grid/4 to one
        steps = np.linspace(x0, x1, max(1, math.ceil((x1 - x0) / grid)) + 1)
        cuts = sorted(
            cuts
            + [
                round(float(x), 6)
                for x in steps
                if min(abs(x - c) for c in cuts) > grid / 4
            ]
        )
    result: list[Rect] = []
    open_spans: dict[
        tuple[float, float], int
    ] = {}  # span -> index of the rectangle ending at this cut
    for a, b in zip(cuts, cuts[1:]):
        middle = LineString([((a + b) / 2, y0 - 1), ((a + b) / 2, y1 + 1)])
        spans = [
            (round(min(ys), 6), round(max(ys), 6))
            for part in shapely.get_parts(middle.intersection(polygon))
            if isinstance(part, LineString) and part.length > TOLERANCE_UM
            for ys in [[y for _, y in part.coords]]
        ]
        following = {}
        for span in spans:
            if span in open_spans:
                k = open_spans[span]
                result[k] = (result[k][0], span[0], float(b), span[1])
            else:
                k = len(result)
                result.append((float(a), span[0], float(b), span[1]))
            following[span] = k
        open_spans = following
    return result


def contains(rect: Rect, x: float, y: float, tolerance: float = 1e-3) -> bool:
    x0, y0, x1, y1 = rect
    return (
        x0 - tolerance <= x <= x1 + tolerance and y0 - tolerance <= y <= y1 + tolerance
    )


def port_pairs(nets: Nets) -> list[tuple[str, str]]:
    """The terminals sorted by name, paired in turn: ``P1, P2`` -> ``[("P1", "P2")]``."""
    names = sorted(nets.terminals)
    if len(names) % 2:
        raise ValueError(f"odd number of terminals {names}: pass ports=[(a, b), ...]")
    return list(zip(names[::2], names[1::2]))


def network(
    component: gf.Component,
    flavour: str,
    *,
    nets: Nets | None = None,
    ports: list[tuple[str, str]] | None = None,
    grid: float = 1.0,
) -> Network:
    """The segment network of *component*'s nets (see the module docstring).

    *nets* defaults to :func:`tools.common.nets.extract_nets`; *ports* to :func:`port_pairs`.
    """
    nets = extract_nets(component, flavour) if nets is None else nets
    ports = port_pairs(nets) if ports is None else ports
    cards = importlib.import_module(f"ihp.{flavour}").MATERIAL_CARDS
    stack = layer_stack(flavour).layers
    levels = {  # drawing layer -> stack level name
        str(level.layer): name
        for name, level in stack.items()
        if level.info.get("layer_type") in CONDUCTING
    }
    # (net, level) -> rectangles; the via levels are only landings
    rects: dict[tuple[str, str], list[Rect]] = defaultdict(list)
    for net, layers in nets.nets.items():
        for layer, polygons in layers.items():
            if layer in levels:
                for polygon in polygons:
                    rects[net, levels[layer]] += rectangles(polygon, grid)

    result = Network()
    attached: dict[tuple[str, str, int], list[str]] = defaultdict(list)

    def mid(level: str) -> float:
        return stack[level].zmin + stack[level].thickness / 2

    def attach(net: str, level: str, x: float, y: float) -> str | None:
        for k, rect in enumerate(rects.get((net, level), [])):
            if contains(rect, x, y):
                node = result.node(x, y, mid(level))
                attached[net, level, k].append(node)
                return node
        return None

    for (net, level), pieces in list(rects.items()):
        via = stack[
            level
        ]  # a via cut shorts its landings; other levels connect side by side
        if via.info.get("layer_type") == "via":
            metals = [
                n
                for n in levels.values()
                if stack[n].info.get("layer_type") == "conductor"
            ]
            below = [
                n
                for n in metals
                if abs(stack[n].zmin + stack[n].thickness - via.zmin) < TOLERANCE_UM
            ]
            above = [
                n
                for n in metals
                if abs(stack[n].zmin - via.zmin - via.thickness) < TOLERANCE_UM
            ]
            for x0, y0, x1, y1 in pieces:
                x, y = (x0 + x1) / 2, (y0 + y1) / 2
                ends = [
                    next(filter(None, (attach(net, lv, x, y) for lv in side)), None)
                    for side in (below, above)
                ]
                if all(ends):
                    result.equivs.append(tuple(ends))
            continue
        # ponytail: O(n²) neighbour search per net and level, fine up to a few thousand rectangles
        for i, j in itertools.permutations(range(len(pieces)), 2):
            left, right = pieces[i], pieces[j]
            overlap = min(left[3], right[3]) - max(left[1], right[1])
            if abs(left[2] - right[0]) < TOLERANCE_UM and overlap > TOLERANCE_UM:
                node = result.node(
                    left[2], max(left[1], right[1]) + overlap / 2, mid(level)
                )
                attached[net, level, i].append(node)
                attached[net, level, j].append(node)

    for a, b in ports:
        ends = []
        for name in (a, b):
            terminal = nets.terminals[name]
            node = attach(terminal.net, levels[terminal.layer], *terminal.position)
            if node is None:
                raise ValueError(
                    f"port {name} lands on no rectangle of net {terminal.net}"
                )
            ends.append(node)
        result.ports.append((*ends, a))

    for (net, level, k), points in attached.items():
        x0, y0, x1, y1 = rects[net, level][k]
        sigma = cards[stack[level].material].rf.conductivity.value * 1e-6  # S/m -> S/µm
        centre = result.node((x0 + x1) / 2, (y0 + y1) / 2, mid(level))
        cx, cy, _ = result.nodes[centre]
        for point in dict.fromkeys(points):
            if point == centre:
                continue
            px, py, _ = result.nodes[point]
            width = y1 - y0 if abs(px - cx) >= abs(py - cy) else x1 - x0
            result.segments.append(
                Segment(centre, point, width, stack[level].thickness, sigma)
            )
    return result


def write_inp(
    component: gf.Component,
    flavour: str,
    path: str | Path,
    *,
    nets: Nets | None = None,
    ports: list[tuple[str, str]] | None = None,
    frequencies: tuple[float, float] = (1e6, 1e9),
    ndec: int = 1,
    nhinc: int = 1,
    nwinc: int = 1,
    grid: float = 1.0,
) -> Network:
    """Write the FastHenry input *path* (``.units um``) for :func:`network`; returns the network.

    *frequencies* is ``(fmin, fmax)`` swept at *ndec* points per decade; *nwinc* x *nhinc* filaments per segment.
    """
    net = network(component, flavour, nets=nets, ports=ports, grid=grid)
    lines = [
        f"* {component.name} on ihp.{flavour}: rectangle segments of the extracted nets",
        ".units um",
        f".default nhinc={nhinc} nwinc={nwinc}",
    ]
    lines += [
        f"{name} x={x:.9g} y={y:.9g} z={z:.9g}" for name, (x, y, z) in net.nodes.items()
    ]
    lines += [
        f"E{k} {s.a} {s.b} w={s.width:.9g} h={s.height:.9g} sigma={s.sigma:.9g}"
        for k, s in enumerate(net.segments, 1)
    ]
    lines += [f".equiv {a} {b}" for a, b in net.equivs]
    lines += [f".external {a} {b} {name}" for a, b, name in net.ports]
    fmin, fmax = frequencies
    lines += [f".freq fmin={fmin:g} fmax={fmax:g} ndec={ndec}", ".end"]
    Path(path).write_text("\n".join(lines) + "\n")
    return net
