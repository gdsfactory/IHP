"""FastCap2 / FasterCap list-file writer and output parser (tools/fastcap)."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("gmsh")

from em_helpers import GOLDEN, assert_golden, normalise, panel_surface  # noqa: E402

import ihp.sg13g2  # noqa: E402
from tools.common.geometry import reset  # noqa: E402
from tools.fastcap.export import (  # noqa: E402
    interface_panels,
    permittivity,
    write_lst,
)
from tools.fastcap.parse import parse_capacitance  # noqa: E402


@pytest.fixture(autouse=True)
def gmsh_session():
    reset()
    yield
    reset()


def test_permittivity_of_the_stack() -> None:
    assert permittivity("sg13g2", 4.5) == pytest.approx(4.1)  # inter-metal oxide
    assert permittivity("sg13g2", 15.9) == pytest.approx(6.6)  # passivation nitride
    assert permittivity("sg13g2", 20.0) == 1.0  # air above the stack


def test_lst_golden_via_stack(tmp_path) -> None:
    """A 4 µm Metal1-Metal3 via stack (one via per level): its net's panels (C entry) and the stack's interfaces
    (D entries)."""
    component = ihp.sg13g2.cells.via_stack(
        top_layer="Metal3", size=(4.0, 4.0), vn_columns=1, vn_rows=1
    )
    written = write_lst(
        component, "sg13g2", tmp_path / "via_stack.lst", panel_size=2.0, margin=2.0
    )
    assert written[0] == tmp_path / "via_stack.lst"
    lst = written[0].read_text().splitlines()
    assert sum(line.startswith("C ") for line in lst) == 1
    assert sum(line.startswith("D ") for line in lst) >= 4
    # gmsh triangulates conductors differently per platform: compare their surface
    conductors = {line.split()[1] for line in lst if line.startswith("C ")}
    for path in written:
        compare = panel_surface if path.name in conductors else normalise
        assert_golden(path, GOLDEN / "fastcap_via_stack" / path.name, compare)


def test_interfaces_leave_out_conductors_touching_them() -> None:
    """Activ spans z 0.0–0.4, both εr interfaces: its faces lie on them, so no D panel may cover its footprint."""
    import gdsfactory as gf
    from shapely.geometry import Polygon, box

    component = gf.Component()
    component.add_polygon(
        [(0, 0), (4, 0), (4, 4), (0, 4)], layer=ihp.sg13g2.LAYER.Activdrawing
    )
    footprint = box(0, 0, 4, 4)
    planes = {
        z: panels
        for z, _, _, panels in interface_panels(
            component, "sg13g2", margin=2.0, panel_size=1.0
        )
    }
    assert {0.0, 0.4} <= set(planes)
    for z in (0.0, 0.4):
        covered = sum(Polygon(p[:, :2]).intersection(footprint).area for p in planes[z])
        assert covered == pytest.approx(0.0, abs=1e-9), z
        assert sum(Polygon(p[:, :2]).area for p in planes[z]) == pytest.approx(
            8 * 8 - 16
        )


def test_parse_fastcap2_scaled_matrix() -> None:
    names, c = parse_capacitance((GOLDEN / "fastcap2_output.txt").read_text())
    assert names == ["top", "bottom"]
    np.testing.assert_allclose(
        c, [[6.6e-15, -6.35e-15], [-6.35e-15, 9.6e-15]], rtol=1e-12
    )


def test_parse_fastercap_last_iteration() -> None:
    """A real FasterCap 6.4 run (parallel plate): a matrix per refinement pass, the last one is the result."""
    names, c = parse_capacitance((GOLDEN / "fastercap_output.txt").read_text())
    assert names == ["bottom", "top"]
    np.testing.assert_allclose(
        c, [[9.39567e-15, -6.14304e-15], [-6.14378e-15, 6.38217e-15]]
    )
