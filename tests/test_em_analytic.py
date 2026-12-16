"""Analytic and cross-tool checks of the EM solvers: parallel-plate C and straight-wire L.

jaxFMM (pure Python) always runs; FasterCap, FastHenry and Palace run when their binary is found
(``tools.common.solvers.find_binary``; tests/conftest.py adds a local /opt/eda install to PATH) and skip otherwise.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("gmsh")
pytest.importorskip("jaxfmm")

import ihp.sg13g2  # noqa: E402
from tools.common.geometry import reset  # noqa: E402
from tools.common.solvers import find_binary  # noqa: E402
from tools.examples import (  # noqa: E402
    STACK,
    bar_inductance,
    gap_face,
    parallel_plate,
    plate_capacitance,
    square_loop,
    straight_wire,
)

FASTERCAP = find_binary("FASTERCAP_BIN", "FasterCap")
FASTHENRY = find_binary("FASTHENRY_BIN", "fasthenry")
PALACE = find_binary("PALACE_BIN", "palace")
needs_fastercap = pytest.mark.skipif(not FASTERCAP, reason="FasterCap not found")
needs_fasthenry = pytest.mark.skipif(not FASTHENRY, reason="fasthenry not found")
needs_palace = pytest.mark.skipif(not PALACE, reason="palace not found")
WIRES = [("metal1", 100.0, 2.0), ("topmetal2", 200.0, 10.0)]
RESULTS: dict[
    str, dict[str, float]
] = {}  # per check: solver -> value (cross-tool tests read it)


@pytest.fixture(autouse=True)
def gmsh_session():
    reset()
    yield
    reset()


def mutual(names, c) -> float:
    """The plate-to-plate capacitance: minus the Maxwell off-diagonal (mean of both)."""
    i, j = names.index("bottom"), names.index("top")
    return -(c[i, j] + c[j, i]) / 2


def record(check: str, solver: str, value: float, start: float) -> float:
    RESULTS.setdefault(check, {})[solver] = value
    print(f"{check} {solver}: {value:.4e} ({time.perf_counter() - start:.1f} s)")
    return value


def plate_c(solver: str, tmp_path) -> float:
    start = time.perf_counter()
    component = parallel_plate()
    if solver == "jaxfmm":
        from tools.jaxfmm.capacitance import capacitance

        names, c = capacitance(component, "sg13g2", panel_size=0.5)
    elif solver == "fastercap":
        from tools.fastcap.export import write_lst
        from tools.fastcap.parse import parse_capacitance
        from tools.fastcap.run import run

        # homogeneous oxide like the reference: with the stack's D interfaces FasterCap takes minutes
        lst = write_lst(
            component,
            "sg13g2",
            tmp_path / "plate.lst",
            panel_size=1.0,
            dielectric_interfaces=False,
        )[0]
        names, c = parse_capacitance(run(lst, accuracy=0.01))
    else:
        from tools.palace.capacitance import capacitance

        names, c = capacitance(
            component, "sg13g2", tmp_path, max_size=4.0, min_size=0.25
        )
    return record("plate C", solver, mutual(names, c), start)


@pytest.mark.parametrize(
    "solver",
    [
        "jaxfmm",
        pytest.param("fastercap", marks=needs_fastercap),
        pytest.param("palace", marks=needs_palace),
    ],
)
def test_parallel_plate_capacitance(solver, tmp_path) -> None:
    """Metal5 8x8 µm over Metal4 20x20 µm: within 10 % of εA/d + fringe."""
    ihp.sg13g2.PDK.activate()
    c = plate_c(solver, tmp_path)
    assert c == pytest.approx(plate_capacitance(), rel=0.10)


def wire_l(solver: str, level: str, length: float, width: float, tmp_path) -> float:
    start = time.perf_counter()
    component = straight_wire(level, length, width)
    if solver == "jaxfmm":
        from tools.jaxfmm.inductance import inductance

        _, inductance_matrix = inductance(component, "sg13g2", nwinc=4, nhinc=2)
        value = inductance_matrix[0, 0]
    else:
        from tools.fasthenry.export import write_inp
        from tools.fasthenry.parse import parse_zc, rl_from_z
        from tools.fasthenry.run import run

        path = tmp_path / "wire.inp"
        write_inp(component, "sg13g2", path, frequencies=(1e3, 1e3), nwinc=4, nhinc=2)
        z = parse_zc(run(path))
        value = rl_from_z(z[1e3], 1e3)[1][0, 0]
    return record(f"{level} wire L", solver, value, start)


@pytest.mark.parametrize(("level", "length", "width"), WIRES)
@pytest.mark.parametrize(
    "solver", ["jaxfmm", pytest.param("fasthenry", marks=needs_fasthenry)]
)
def test_straight_wire_inductance(solver, level, length, width, tmp_path) -> None:
    """Partial self-inductance of a straight bar: within 5 % of Rosa/Grover.

    Palace is not in this check: Magnetostatic gives loop inductance, and an open wire has no loop.
    """
    ihp.sg13g2.PDK.activate()
    value = wire_l(solver, level, length, width, tmp_path)
    expected = bar_inductance(length, width, STACK[level].thickness)
    assert value == pytest.approx(expected, rel=0.05)


def loop_l(solver: str, name: str, tmp_path) -> float:
    """L between P1 and P2 of the square loop or inductor2; Palace's port face bridges the gap at the ports."""
    start = time.perf_counter()
    if name == "square loop":
        component, gap = square_loop(), gap_face(-1, 1, 2)
    else:
        component, gap = ihp.sg13g2.cells.inductor2(), gap_face(-1.05, 1.05, -1)
    if solver == "jaxfmm":
        from tools.jaxfmm.inductance import inductance

        value = inductance(component, "sg13g2", nwinc=4, nhinc=2)[1][0, 0]
    elif solver.startswith("fasthenry"):
        from tools.fasthenry.export import write_inp
        from tools.fasthenry.parse import parse_zc, rl_from_z
        from tools.fasthenry.run import run

        # DC: 1 kHz; "fasthenry hf": 100 GHz, the current pushed to the surface like on Palace's PEC
        f, nwinc, nhinc = (1e11, 9, 7) if solver.endswith("hf") else (1e3, 4, 2)
        path = tmp_path / "loop.inp"
        write_inp(
            component, "sg13g2", path, frequencies=(f, f), nwinc=nwinc, nhinc=nhinc
        )
        value = rl_from_z(parse_zc(run(path))[f], f)[1][0, 0]
    else:
        from tools.palace.inductance import inductance

        ports = {"P1": (gap, "+X")}
        value = inductance(
            component, "sg13g2", tmp_path, ports=ports, max_size=8.0, min_size=0.5
        )[1][0, 0]
    return record(f"{name} L", solver, value, start)


def available(*solvers: str) -> list[str]:
    found = {"jaxfmm": True, "fastercap": FASTERCAP, "fasthenry": FASTHENRY}
    return [s for s in solvers if found.get(s, PALACE)]


def assert_agree(values: dict[str, float], rel: float) -> None:
    reference = values["jaxfmm"]
    for solver, value in values.items():
        assert value == pytest.approx(reference, rel=rel), (solver, values)


@pytest.mark.skipif(
    len(available("jaxfmm", "fastercap", "palace")) < 2, reason="needs 2 C solvers"
)
def test_capacitance_cross_tool(tmp_path) -> None:
    """Every available C solver within 10 % of jaxFMM on the parallel plate."""
    ihp.sg13g2.PDK.activate()
    check = RESULTS.get("plate C", {})
    values = {}
    for solver in available("jaxfmm", "fastercap", "palace"):
        (tmp_path / solver).mkdir()
        values[solver] = check.get(solver) or plate_c(solver, tmp_path / solver)
    assert_agree(values, 0.10)


@needs_fasthenry
@pytest.mark.parametrize("name", ["square loop", "inductor2"])
def test_dc_inductance_cross_tool(name, tmp_path) -> None:
    """P1 to P2 of a loop: FastHenry at 1 kHz within 10 % of jaxFMM (both DC, same segment network)."""
    ihp.sg13g2.PDK.activate()
    values = {}
    for solver in ("jaxfmm", "fasthenry"):
        (tmp_path / solver).mkdir()
        values[solver] = loop_l(solver, name, tmp_path / solver)
    assert values["fasthenry"] == pytest.approx(values["jaxfmm"], rel=0.10), values


@needs_fasthenry
@needs_palace
@pytest.mark.parametrize(
    "name",
    [
        "square loop",
        pytest.param(
            "inductor2",
            marks=pytest.mark.xfail(
                strict=True,
                reason="measured Palace 30.6 pH (order 2; 32.0 pH at order 3) vs FastHenry 35.9 pH at 100 GHz, "
                "-15 %: the FastHenry network staircases inductor2's 45° sides (tools/fasthenry ponytail ceiling)",
            ),
        ),
    ],
)
def test_pec_inductance_cross_tool(name, tmp_path) -> None:
    """P1 to P2 of a loop: Palace (PEC conductors carry surface current, no internal inductance) within 10 % of
    FastHenry at 100 GHz (current crowded to the surface)."""
    ihp.sg13g2.PDK.activate()
    values = {}
    for solver in ("fasthenry hf", "palace"):
        (tmp_path / solver).mkdir()
        values[solver] = loop_l(solver, name, tmp_path / solver)
    assert values["palace"] == pytest.approx(values["fasthenry hf"], rel=0.10), values


def test_partial_inductance_gives_the_loop_inductance() -> None:
    """The jaxFMM PEEC partial inductance matrix is symmetric and I·Lp·I is the loop L of :func:`inductance`."""
    from tools.fasthenry.export import network
    from tools.jaxfmm.inductance import dc_currents, inductance, partial_inductance

    ihp.sg13g2.PDK.activate()
    component = square_loop()
    net = network(component, "sg13g2")
    lp = partial_inductance(net)
    current = dc_currents(net)[0]
    assert lp == pytest.approx(lp.T, rel=1e-3, abs=1e-16)
    loop = inductance(component, "sg13g2")[1][0, 0]
    assert current @ lp @ current == pytest.approx(loop, rel=1e-3)


def test_panel_charges_sum_to_the_capacitance() -> None:
    from tools.jaxfmm.capacitance import capacitance, panel_charges

    ihp.sg13g2.PDK.activate()
    names, triangles, owner, charges = panel_charges(parallel_plate(), "sg13g2")
    assert charges.shape == (len(triangles), len(names))
    c = capacitance(parallel_plate(), "sg13g2")[1]
    total = [
        charges[owner == i, k].sum()
        for i in range(len(names))
        for k in range(len(names))
    ]
    assert total == pytest.approx(c.ravel(), rel=1e-3)
