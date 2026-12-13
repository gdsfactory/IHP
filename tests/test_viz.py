"""Mesh and field plots (tools/viz): off-screen renders write PNGs."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("gmsh")
pv = pytest.importorskip("pyvista")

from tests.test_em_common import gmsh_session, parallel_plate  # noqa: E402, F401
from tools.common.geometry import build_model, mesh  # noqa: E402
from tools.viz.field import (  # noqa: E402
    cell_values,
    plot_cell_scalar,
    plot_point_scalar,
)
from tools.viz.mesh import plot_mesh  # noqa: E402


@pytest.fixture
def triangles():
    model = build_model(parallel_plate(), "sg13g2", dielectrics=False)
    return mesh(model, max_size=2.0, min_size=0.5, dim=2)


def render(plot, path) -> None:
    try:
        plot(screenshot=path)
    except RuntimeError as error:  # no OpenGL context on this machine
        pytest.skip(f"off-screen rendering unavailable: {error}")
    assert path.stat().st_size > 0


@pytest.mark.parametrize("color_by", ["group", "material", "net"])
def test_plot_mesh_png(triangles, tmp_path, color_by) -> None:
    render(
        lambda **kw: plot_mesh(triangles, color_by=color_by, **kw),
        tmp_path / "mesh.png",
    )


def test_cell_values_from_group_dict(triangles) -> None:
    values = cell_values(triangles, {"metal4/surface": 1.0, "metal5/surface": 2.0})
    assert len(values) == sum(len(block) for block in triangles.cells)
    assert set(np.unique(values)) == {1.0, 2.0}


def test_plot_cell_and_point_scalar_png(triangles, tmp_path) -> None:
    values = {"metal4/surface": 0.0, "metal5/surface": 1.0}
    render(
        lambda **kw: plot_cell_scalar(triangles, values, name="V", **kw),
        tmp_path / "cells.png",
    )
    z = triangles.points[:, 2]
    render(
        lambda **kw: plot_point_scalar(triangles, z, name="z", **kw),
        tmp_path / "points.png",
    )
