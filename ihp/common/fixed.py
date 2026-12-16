"""Import fixed (non-parametric) upstream layouts as cells with electrical ports.

Shared by every IHP flavour: standard cells, IO pads, ``*_pr`` primitives and
SRAM macros are imported from the vendored layouts and get one electrical port
per text label that sits inside a pin box.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import gdsfactory as gf
import klayout.db as kdb
from gdsfactory.add_pins import add_electrical_pins

__all__ = [
    "find_layer",
    "import_fixed",
    "labelled_pins",
    "load_layout",
    "snap",
    "texts",
]

GRID = 0.002


@cache
def load_layout(path: Path) -> kdb.Layout:
    """Read a layout file once and return the cached ``kdb.Layout``."""
    layout = kdb.Layout()
    layout.read(str(path))
    return layout


def snap(value: float) -> float:
    """Snap ``value`` (um) to the 0.002 um port grid."""
    return round(round(value / GRID) * GRID, 6)


def find_layer(layout: kdb.Layout, name: str) -> int | None:
    """Return the index of the PDK layer ``name`` in ``layout`` (None if absent)."""
    info = gf.kcl.get_info(gf.get_layer(name))
    return layout.find_layer(info.layer, info.datatype)


def texts(cell: kdb.Cell, layer: str) -> list[tuple[str, kdb.DPoint]]:
    """Return ``(text, position)`` of the text labels on PDK layer ``layer``."""
    li = find_layer(cell.layout(), layer)
    if li is None:
        return []
    return [
        (s.text_string, s.dtext.position()) for s in cell.each_shape(li) if s.is_text()
    ]


def labelled_pins(
    cell: kdb.Cell, metals: Sequence[str]
) -> list[tuple[int, str, kdb.DBox]]:
    """Return ``(metal index, label, pin box)``, one per labelled pin.

    Each text label on ``<metal>text`` is matched to the smallest box on
    ``<metal>pin`` that contains it. A cell without any ``<metal>text`` label
    falls back to ``TEXTdrawing`` labels (``key=value`` properties skipped),
    matched to the smallest containing pin box on any metal. Labels outside
    every pin box are dropped. Boxes with the same label and centre on several
    metals (a via-stacked pin) count once, on the top-most metal.
    """
    layout = cell.layout()
    boxes: dict[int, list[kdb.DBox]] = {}
    for index, metal in enumerate(metals):
        li = find_layer(layout, f"{metal}pin")
        shapes = cell.each_shape(li) if li is not None else []
        boxes[index] = [s.dbbox() for s in shapes if not s.is_text()]

    labels = [
        (label, point, [index])
        for index, metal in enumerate(metals)
        for label, point in texts(cell, f"{metal}text")
    ]
    if not labels:
        # Skip "key=value" property annotations (e.g. "layer=M1", "net=NoName").
        labels = [
            (label, point, list(boxes))
            for label, point in texts(cell, "TEXTdrawing")
            if "=" not in label
        ]

    stacks: dict[tuple[str, float, float], tuple[int, str, kdb.DBox]] = {}
    for label, point, indexes in labels:
        inside = [(i, b) for i in indexes for b in boxes[i] if b.contains(point)]
        if not inside:
            continue
        index, box = min(inside, key=lambda ib: ib[1].area())
        key = (label, snap(box.center().x), snap(box.center().y))
        if key not in stacks or index > stacks[key][0]:
            stacks[key] = (index, label, box)
    return list(stacks.values())


def import_fixed(path: Path, cell_name: str, metals: Sequence[str]) -> gf.Component:
    """Return ``cell_name`` from the layout at ``path`` with electrical ports.

    One port per labelled pin (see :func:`labelled_pins`), placed at the box
    centre on the ``<metal>pin`` layer. A label repeated on several pins is
    suffixed ``_2``, ``_3``, ... in order of metal, then y, then x.

    Args:
        path: layout file (GDS or OASIS).
        cell_name: cell to import.
        metals: layer-map metal names, e.g. ``("Metal1",)``.
    """
    cell = load_layout(path).cell(cell_name)
    if cell is None:
        raise ValueError(f"{cell_name!r} not found in {path}")
    c = gf.Component()
    c.kdb_cell.copy_tree(cell)

    bb = c.dbbox()
    mid_y = (bb.top + bb.bottom) / 2
    pins = sorted(
        labelled_pins(cell, metals),
        key=lambda p: (p[0], p[2].center().y, p[2].center().x),
    )
    seen: Counter[str] = Counter()
    for index, label, box in pins:
        seen[label] += 1
        name = label if seen[label] == 1 else f"{label}_{seen[label]}"
        cx, cy = snap(box.center().x), snap(box.center().y)
        if box.width() > box.height():
            orientation = 90 if cy > mid_y else 270
        else:
            distance = {
                180: abs(cx - bb.left),
                0: abs(cx - bb.right),
                90: abs(cy - bb.top),
                270: abs(cy - bb.bottom),
            }
            orientation = min(distance, key=distance.get)
        width = box.width() if orientation in (90, 270) else box.height()
        c.add_port(
            name=name,
            center=(cx, cy),
            width=snap(width),
            orientation=orientation,
            layer=f"{metals[index]}pin",
            port_type="electrical",
        )
    add_electrical_pins(c, port_pin_mapping={p.name: [p.name] for p in c.ports})
    return c
