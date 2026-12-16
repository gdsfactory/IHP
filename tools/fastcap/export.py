"""FastCap2 / FasterCap list file (``.lst``) of a layout on ``ihp.<flavour>.LAYER_STACK``.

Example::

    import ihp.sg13g2
    from tools.fastcap.export import write_lst

    ihp.sg13g2.PDK.activate()
    write_lst(ihp.sg13g2.cells.cmom(), "sg13g2", "cmom.lst", panel_size=0.5)

The list file (FastCap2 UG ``ug-listif.tex``) names one panel file per entry, written next to it:

- ``C <file> <outperm> 0 0 0 [+]``: the conductor surface panels of one net (triangles of the
  :func:`tools.common.geometry.mesh` surface mesh), grouped by the εr of the background level around them; ``+``
  merges a net's entries.
- ``D <file> <outperm> <inperm> 0 0 0 <ref>``: each horizontal interface where the background εr changes (stack
  bottom and top included: εr 1 beyond), a grid of quads over the layout's bounding box plus *margin*, minus the
  conductors crossing or touching it; the reference point is on the ``outperm`` (upper) side.

Coordinates are in metres, so the result is in farads.
"""

from __future__ import annotations

import importlib
import math
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

import gdsfactory as gf
import numpy as np
import shapely
from shapely.geometry import box

from tools.common.geometry import build_model, conductor_polygons, layer_stack, mesh
from tools.common.nets import Nets, extract_nets

__all__ = [
    "conductor_panels",
    "interface_panels",
    "permittivity",
    "write_lst",
    "write_panels",
]

METRE = 1e-6  # per µm
Z_TOLERANCE_UM = 1e-6


def background_levels(flavour: str) -> list:
    return [
        level
        for level in layer_stack(flavour).layers.values()
        if str(level.layer) == "WAFER"
    ]


def permittivity(flavour: str, z: float) -> float:
    """εr of the background (``WAFER``) level at height *z* (µm); 1 (air) outside the stack."""
    cards = importlib.import_module(f"ihp.{flavour}").MATERIAL_CARDS
    for level in background_levels(flavour):
        if level.zmin <= z < level.zmin + level.thickness:
            return cards[level.material].rf.permittivity.eps_real.value
    return 1.0


def conductor_panels(
    component: gf.Component,
    flavour: str,
    *,
    nets: Nets | None = None,
    panel_size: float = 1.0,
) -> dict[str, np.ndarray]:
    """Net -> its surface triangles, ``(n, 3, 3)`` corner coordinates in µm (edges up to *panel_size*)."""
    nets = extract_nets(component, flavour) if nets is None else nets
    model = build_model(component, flavour, nets=nets, dielectrics=False)
    result = mesh(model, max_size=panel_size, min_size=panel_size / 10, dim=2)
    name_by_tag = {tag: name for name, (tag, dim) in result.field_data.items()}
    panels = defaultdict(list)
    for block, tags in zip(result.cells, result.cell_data["gmsh:physical"]):
        if block.type != "triangle":
            continue
        for tag in np.unique(tags):
            net = name_by_tag[tag].removesuffix("/surface")
            panels[net].append(result.points[block.data[tags == tag]])
    return {net: np.concatenate(parts) for net, parts in panels.items()}


def grid_panels(region, panel_size: float) -> list[np.ndarray]:
    """*region* (shapely, µm) as panels: a quad per full grid cell, triangles where a conductor cuts the cell."""
    x0, y0, x1, y1 = region.bounds
    nx, ny = (max(1, math.ceil((b - a) / panel_size)) for a, b in ((x0, x1), (y0, y1)))
    xs, ys = np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1)
    panels = []
    for i in range(nx):
        for j in range(ny):
            cell = box(xs[i], ys[j], xs[i + 1], ys[j + 1])
            piece = cell.intersection(region)
            if piece.is_empty:
                continue
            if abs(piece.area - cell.area) < 1e-9 * cell.area:
                panels.append(np.array(cell.exterior.coords[:4]))
                continue
            for triangle in shapely.get_parts(
                shapely.constrained_delaunay_triangles(piece)
            ):
                panels.append(np.array(triangle.exterior.coords[:3]))
    return panels


def interface_panels(
    component: gf.Component, flavour: str, *, margin: float, panel_size: float
) -> list[tuple[float, float, float, list[np.ndarray]]]:
    """``(z, εr below, εr above, panels)`` per horizontal εr change of the stack; panels are ``(k, 3)`` µm."""
    levels = background_levels(flavour)
    heights = sorted(
        {
            round(z, 6)
            for level in levels
            for z in (level.zmin, level.zmin + level.thickness)
        }
    )
    bbox = component.dbbox()
    plane = box(bbox.left, bbox.bottom, bbox.right, bbox.top).buffer(
        margin, join_style="mitre"
    )
    stack = layer_stack(flavour).layers
    conductors = conductor_polygons(component, flavour)
    result = []
    for z in heights:
        below = permittivity(flavour, z - Z_TOLERANCE_UM)
        above = permittivity(flavour, z + Z_TOLERANCE_UM)
        if below == above:
            continue
        # conductors crossing or touching z: a sheet on a conductor face would double its panels
        crossing = [
            polygon
            for name, polygons in conductors.items()
            if stack[name].zmin - Z_TOLERANCE_UM
            <= z
            <= stack[name].zmin + stack[name].thickness + Z_TOLERANCE_UM
            for polygon in polygons
        ]
        region = plane.difference(shapely.unary_union(crossing)) if crossing else plane
        panels = [
            np.column_stack([p, np.full(len(p), z)])
            for p in grid_panels(region, panel_size)
        ]
        result.append((z, below, above, panels))
    return result


def write_panels(path: Path, name: str, panels: Iterable[np.ndarray]) -> None:
    """A FastCap generic panel file: ``T``/``Q`` lines for conductor *name*, µm corners written in metres."""
    lines = [f"0 {name}"]
    for panel in panels:
        kind = "T" if len(panel) == 3 else "Q"
        corners = " ".join(f"{v * METRE:.9g}" for v in np.ravel(panel))
        lines.append(f"{kind} {name} {corners}")
    path.write_text("\n".join(lines) + "\n")


def write_lst(
    component: gf.Component,
    flavour: str,
    path: str | Path,
    *,
    nets: Nets | None = None,
    panel_size: float = 1.0,
    margin: float = 5.0,
    dielectric_interfaces: bool = True,
) -> list[Path]:
    """Write the list file *path* and its panel files beside it (see the module docstring); returns all paths.

    *nets* defaults to :func:`tools.common.nets.extract_nets` (the flavour's PDK must be active). Without
    *dielectric_interfaces* every conductor sits in its own surrounding εr, with no ``D`` entries.
    """
    path = Path(path)
    written = [path]

    def panel_file(name: str, panels) -> str:
        file = path.with_name(f"{path.stem}_{len(written)}.txt")
        write_panels(file, name, panels)
        written.append(file)
        return file.name

    lines = [f"* {component.name} on ihp.{flavour}; coordinates in metres"]
    for net, triangles in conductor_panels(
        component, flavour, nets=nets, panel_size=panel_size
    ).items():
        name = "_".join(net.split())
        by_eps = defaultdict(list)
        for triangle in triangles:
            by_eps[permittivity(flavour, triangle[:, 2].mean())].append(triangle)
        entries = sorted(by_eps.items())
        for k, (eps, panels) in enumerate(entries):
            merge = " +" if k < len(entries) - 1 else ""
            lines.append(f"C {panel_file(name, panels)} {eps:g} 0 0 0{merge}")
    if dielectric_interfaces:
        bbox = component.dbbox()
        x, y = (bbox.left + bbox.right) / 2, (bbox.bottom + bbox.top) / 2
        for z, below, above, panels in interface_panels(
            component, flavour, margin=margin, panel_size=panel_size
        ):
            ref = " ".join(f"{v * METRE:.9g}" for v in (x, y, z + 1.0))
            lines.append(f"D {panel_file('d', panels)} {above:g} {below:g} 0 0 0 {ref}")
    path.write_text("\n".join(lines) + "\n")
    return written
