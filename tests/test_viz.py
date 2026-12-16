"""Mesh and field plots (tools/viz): off-screen renders write PNGs."""

from __future__ import annotations

import os
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("gmsh")
pv = pytest.importorskip("pyvista")

from test_em_common import gmsh_session, parallel_plate  # noqa: E402, F401

from tools.common.geometry import build_model, mesh  # noqa: E402
from tools.viz.field import (  # noqa: E402
    cell_values,
    plot_cell_scalar,
    plot_point_scalar,
)
from tools.viz.mesh import plot_mesh  # noqa: E402

PROBE = (
    "import pyvista as pv; pv.OFF_SCREEN = True; p = pv.Plotter(off_screen=True); "
    "p.add_mesh(pv.Sphere()); p.screenshot('probe.png')"
)


def offscreen_render_error(directory) -> str | None:
    """Render a sphere off-screen in a child process; return why it failed, if it did.

    Without a display, EGL or OSMesa, VTK can segfault instead of raising; the
    child process takes the crash so pytest survives and skips.
    """
    try:
        result = subprocess.run(
            [sys.executable, "-c", PROBE],
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        return "probe render timed out"
    if result.returncode == 0:
        return None
    return f"probe render exited {result.returncode}: {result.stderr[-500:]}"


@pytest.fixture(scope="module")
def offscreen(tmp_path_factory) -> None:
    error = offscreen_render_error(tmp_path_factory.mktemp("probe"))
    if error and os.environ.get("GITHUB_ACTIONS") == "true":
        # `make install` provides EGL/OSMesa on the runners: losing these tests there must not be silent
        pytest.fail(f"off-screen rendering unavailable in CI: {error}")
    if error:
        pytest.skip(f"off-screen rendering unavailable: {error}")


@pytest.fixture
def triangles():
    model = build_model(parallel_plate(), "sg13g2", dielectrics=False)
    return mesh(model, max_size=2.0, min_size=0.5, dim=2)


def render(plot, path) -> None:
    plot(screenshot=path)
    assert path.stat().st_size > 0


@pytest.mark.parametrize("color_by", ["group", "material", "net"])
def test_plot_mesh_png(offscreen, triangles, tmp_path, color_by) -> None:
    render(
        lambda **kw: plot_mesh(triangles, color_by=color_by, **kw),
        tmp_path / "mesh.png",
    )


def test_cell_values_from_group_dict(triangles) -> None:
    values = cell_values(triangles, {"metal4/surface": 1.0, "metal5/surface": 2.0})
    assert len(values) == sum(len(block) for block in triangles.cells)
    assert set(np.unique(values)) == {1.0, 2.0}


def test_plot_cell_and_point_scalar_png(offscreen, triangles, tmp_path) -> None:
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
