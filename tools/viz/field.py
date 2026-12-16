"""Colour a mesh by a field: per cell (IR-drop potential, current density, panel charge) or per node.

Example::

    from tools.viz.field import plot_cell_scalar

    plot_cell_scalar(triangles, {"P2/surface": 0.0, "P1/surface": 1.2}, name="V", screenshot="ir.png")
"""

from __future__ import annotations

from pathlib import Path

import meshio
import numpy as np
import pyvista as pv

from tools.viz.mesh import group_names, show, to_pyvista

__all__ = ["cell_values", "plot_cell_scalar", "plot_point_scalar"]


def cell_values(mesh: meshio.Mesh, values: np.ndarray | dict[str, float]) -> np.ndarray:
    """*values* per cell of *mesh* (all blocks, in order): an aligned array as is, or ``{group name: value}``
    broadcast to that group's cells (NaN elsewhere)."""
    if not isinstance(values, dict):
        values = np.asarray(values, dtype=float)
        count = sum(len(block) for block in mesh.cells)
        if len(values) != count:
            raise ValueError(f"{len(values)} values for {count} cells")
        return values
    return np.array([values.get(name, np.nan) for name in group_names(mesh)])


def plot_scalar(
    mesh: meshio.Mesh,
    values: np.ndarray,
    association: str,
    name: str,
    cmap: str,
    clim: tuple[float, float] | None,
    plotter: pv.Plotter | None,
    screenshot: str | Path | None,
) -> pv.Plotter:
    arrays = {"cell_data" if association == "cell" else "point_data": {name: values}}
    grid = to_pyvista(mesh, **arrays)
    plotter = plotter or pv.Plotter(off_screen=screenshot is not None)
    plotter.add_mesh(grid, scalars=name, cmap=cmap, clim=clim, nan_opacity=0.2)
    return show(plotter, screenshot)


def plot_cell_scalar(
    mesh: meshio.Mesh,
    values: np.ndarray | dict[str, float],
    *,
    name: str,
    cmap: str = "viridis",
    clim: tuple[float, float] | None = None,
    plotter: pv.Plotter | None = None,
    screenshot: str | Path | None = None,
) -> pv.Plotter:
    """Colour each cell by *values* (see :func:`cell_values`); *screenshot* renders off-screen to that PNG."""
    return plot_scalar(
        mesh, cell_values(mesh, values), "cell", name, cmap, clim, plotter, screenshot
    )


def plot_point_scalar(
    mesh: meshio.Mesh,
    values: np.ndarray,
    *,
    name: str,
    cmap: str = "viridis",
    clim: tuple[float, float] | None = None,
    plotter: pv.Plotter | None = None,
    screenshot: str | Path | None = None,
) -> pv.Plotter:
    """Colour *mesh* by a nodal field, one value per point; *screenshot* renders off-screen to that PNG."""
    values = np.asarray(values, dtype=float)
    if len(values) != len(mesh.points):
        raise ValueError(f"{len(values)} values for {len(mesh.points)} points")
    return plot_scalar(mesh, values, "point", name, cmap, clim, plotter, screenshot)
