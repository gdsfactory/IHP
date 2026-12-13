"""Plot a :func:`tools.common.geometry.mesh` result: triangles/quads, or the boundary of the tetrahedra.

Example::

    from tools.viz.mesh import plot_mesh

    plot_mesh(triangles, color_by="net", screenshot="mesh.png")  # headless
"""

from __future__ import annotations

from pathlib import Path

import meshio
import numpy as np
import pyvista as pv

__all__ = ["group_names", "plot_mesh", "show", "to_pyvista"]


def group_names(mesh: meshio.Mesh, color_by: str = "group") -> np.ndarray:
    """Per cell (all blocks, in order): its physical group name, or that group's material / net.

    ``"material"`` labels a net of several materials ``"conductor"``; ``"net"`` labels every dielectric
    ``"dielectric"``.
    """
    name_by_tag = {int(tag): name for name, (tag, _dim) in mesh.field_data.items()}
    groups = (mesh.info or {}).get("groups", {})

    def label(name: str) -> str:
        group = groups.get(name)
        if group is None or color_by == "group":
            return name
        if color_by == "material":
            return group.material or "conductor"
        return (
            group.name.removesuffix("/surface")
            if group.kind == "conductor"
            else "dielectric"
        )

    tags = np.concatenate(mesh.cell_data["gmsh:physical"])
    return np.array([label(name_by_tag[int(tag)]) for tag in tags])


def to_pyvista(
    mesh: meshio.Mesh,
    cell_data: dict[str, np.ndarray] | None = None,
    point_data: dict[str, np.ndarray] | None = None,
) -> pv.DataSet:
    """The pyvista grid of *mesh* with these arrays: its cells, or the outer faces of the tetrahedra if any."""
    grid = pv.from_meshio(mesh)
    grid.cell_data.update(cell_data or {})
    grid.point_data.update(point_data or {})
    if pv.CellType.TETRA in grid.celltypes:
        grid = grid.extract_cells_by_type(pv.CellType.TETRA).extract_surface()
    return grid


def show(plotter: pv.Plotter, screenshot: str | Path | None) -> pv.Plotter:
    """Show *plotter*, or save it to *screenshot* (a PNG path) without a window."""
    if screenshot is None:
        plotter.show()
    else:
        plotter.screenshot(str(screenshot))
    return plotter


def plot_mesh(
    mesh: meshio.Mesh,
    *,
    color_by: str = "group",
    show_edges: bool = True,
    plotter: pv.Plotter | None = None,
    screenshot: str | Path | None = None,
) -> pv.Plotter:
    """Colour the cells of *mesh* by physical ``"group"``, ``"material"`` or ``"net"``.

    *screenshot* renders off-screen to that PNG; pass *plotter* to draw into an existing scene.
    """
    if color_by not in ("group", "material", "net"):
        raise ValueError(f"color_by must be group, material or net, not {color_by!r}")
    grid = to_pyvista(mesh, cell_data={color_by: group_names(mesh, color_by)})
    plotter = plotter or pv.Plotter(off_screen=screenshot is not None)
    plotter.add_mesh(grid, scalars=color_by, categories=True, show_edges=show_edges)
    return show(plotter, screenshot)
