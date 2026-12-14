"""IR drop with Palace (tools/palace/ir_drop.py): a Metal1 strip against I · R_sheet(ITF) · squares."""

from __future__ import annotations

import time

import numpy as np
import pytest

pytest.importorskip("gmsh")
pytest.importorskip("pyvista")

import ihp.sg13g2  # noqa: E402
from ihp.common.stack import read_itf  # noqa: E402
from ihp.sg13g2.layer_stack import ITF  # noqa: E402
from tools.common.geometry import reset  # noqa: E402
from tools.common.nets import extract_nets  # noqa: E402
from tools.common.solvers import find_binary  # noqa: E402
from tools.examples import STACK, straight_wire  # noqa: E402
from tools.palace.ir_drop import (  # noqa: E402
    conduction_config,
    conduction_model,
    ir_drop,
)

PALACE = find_binary("PALACE_BIN", "palace")
LENGTH, WIDTH, CURRENT = 100.0, 2.0, 1e-3  # 50 squares of Metal1, 1 mA


@pytest.fixture(autouse=True)
def gmsh_session():
    reset()
    yield
    reset()


def test_conduction_config_has_contacts_and_conductivity() -> None:
    """Source and sink contacts are Terminals 1 and 2 on the strip's end faces; the metal's εr is its σ."""
    component = straight_wire("metal1", LENGTH, WIDTH)
    model = conduction_model(
        component, "sg13g2", extract_nets(component, "sg13g2"), ["a", "b"]
    )
    groups = {g.name: g for g in model.groups}
    assert len(groups["contact a"].entities) == len(groups["contact b"].entities) == 1
    config = conduction_config(model, ihp.sg13g2.MATERIAL_CARDS, "a", ["b"])
    terminals = config["Boundaries"]["Terminal"]
    assert [t["Attributes"] for t in terminals] == [
        [groups["contact a"].tag],
        [groups["contact b"].tag],
    ]
    assert config["Boundaries"]["ZeroCharge"]["Attributes"] == [groups["insulated"].tag]
    (metal,) = config["Domains"]["Materials"]
    sigma = ihp.sg13g2.MATERIAL_CARDS[STACK["metal1"].material].rf.conductivity.value
    assert metal["Permittivity"] == sigma


@pytest.mark.skipif(not PALACE, reason="palace not found")
def test_strip_ir_drop_matches_sheet_resistance(tmp_path) -> None:
    """V(source) within 5 % of I · R_sheet · squares; the potential falls linearly along the strip."""
    ihp.sg13g2.PDK.activate()
    start = time.perf_counter()
    result = ir_drop(
        straight_wire("metal1", LENGTH, WIDTH),
        "sg13g2",
        tmp_path,
        source_port="a",
        sink_ports=["b"],
        current_A=CURRENT,
    )
    expected = CURRENT * read_itf(ITF).conductors["Metal1"].rpsq * LENGTH / WIDTH
    print(
        f"strip IR drop: {result.drop * 1e3:.4f} mV vs {expected * 1e3:.4f} mV "
        f"({time.perf_counter() - start:.1f} s)"
    )
    assert result.drop == pytest.approx(expected, rel=0.05)
    x = result.mesh.points[:, 0]
    middle = np.abs(x - LENGTH / 2) < 1.0
    assert result.potential[middle] == pytest.approx(expected / 2, rel=0.05)
    assert len(result.cell_potential) == sum(len(b) for b in result.mesh.cells)


@pytest.mark.skipif(not PALACE, reason="palace not found")
def test_ir_drop_png(tmp_path) -> None:
    """The strip's surface coloured by its IR drop, rendered off-screen."""
    from tools.viz.field import plot_point_scalar

    ihp.sg13g2.PDK.activate()
    result = ir_drop(
        straight_wire("metal1", LENGTH, WIDTH),
        "sg13g2",
        tmp_path,
        source_port="a",
        sink_ports=["b"],
        current_A=CURRENT,
    )
    path = tmp_path / "ir.png"
    try:
        plot_point_scalar(result.mesh, result.potential, name="V", screenshot=path)
    except RuntimeError as error:  # no OpenGL context on this machine
        pytest.skip(f"off-screen rendering unavailable: {error}")
    assert path.stat().st_size > 0
