"""Tests for the generated fixed-cell wrappers (stdcells, IO, pr, SRAM)."""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import gdsfactory as gf
import pytest
from pytest_regressions.data_regression import DataRegressionFixture

from ihp.common.fixed import import_fixed
from ihp.sg13g2.cells import io, pr, sram, stdcells
from ihp.sg13g2.config import PATH

LEF = PATH.module / "lef"

# Top cells of sg13g2_pr.oas that are neither upstream PyCells (``*_code.py``
# stems or their classes), nor wrapped elsewhere (diodevdd_*/diodevss_* in
# esd.py), nor helpers (colors_and_stipples).
PR_CELLS = [
    "L2_IND_LVS",
    "ViaStack",
    "diffstbprobe",
    "dummy1",
    "iprobe",
    "lvsres",
    "nmoscl_2",
    "nmoscl_4",
    "ntap",
    "ptap",
    "scr1",
    "sealring_complete",
]

# LEF pins without a text label inside a pin box in the layout, per macro.
LEF_PINS_WITHOUT_LABEL: dict[str, set[str]] = {
    # Upstream sg13g2_stdcell layout has no Metal1 "D" text label nor a pin
    # box for D (the LEF pin is drawn on Metal1+Metal2), so no port can be made.
    "sg13g2_sdfbbp_1": {"D"},
}


def cell_functions(module) -> dict:
    """Return the cell functions defined in a generated module."""
    return {
        name: func
        for name, func in vars(module).items()
        if inspect.isfunction(func) and func.__module__ == module.__name__
    }


def lef_pins(path: Path) -> dict[str, list[str]]:
    """Return ``{macro: [pin, ...]}`` from a LEF file (MACRO/PIN/END only)."""
    pins: dict[str, list[str]] = {}
    macro = None
    for line in path.read_text().splitlines():
        if m := re.match(r"MACRO\s+(\S+)", line):
            macro = m.group(1)
            pins[macro] = []
        elif m := re.match(r"\s+PIN\s+(\S+)", line):
            if macro is not None:
                pins[macro].append(m.group(1))
        elif macro is not None and re.match(rf"END\s+{re.escape(macro)}\s*$", line):
            macro = None
    return pins


def lef_name_to_port(name: str) -> str:
    """Map a LEF bus pin ``A[3]`` to the layout label spelling ``A<3>``."""
    return name.replace("[", "<").replace("]", ">")


STDCELL_AND_IO_PINS = {
    **lef_pins(LEF / "sg13g2_stdcell.lef"),
    **lef_pins(LEF / "sg13g2_io.lef"),
}
STDCELL_AND_IO = sorted([*cell_functions(stdcells), *cell_functions(io)])
SRAM = sorted(cell_functions(sram))
ALL_FIXED = [
    *STDCELL_AND_IO,
    *SRAM,
    *sorted(cell_functions(pr)),
]
MODULES = {"stdcells": stdcells, "io": io, "sram": sram, "pr": pr}


def test_cell_counts() -> None:
    assert len(cell_functions(stdcells)) == 84
    assert len(cell_functions(io)) == 22
    assert len(cell_functions(sram)) == 30
    assert sorted(cell_functions(pr)) == PR_CELLS


@pytest.mark.parametrize("name", STDCELL_AND_IO)
def test_lef_pins_are_ports(name: str) -> None:
    module = stdcells if name in cell_functions(stdcells) else io
    c = getattr(module, name)()
    missing = (
        set(STDCELL_AND_IO_PINS[name])
        - {p.name for p in c.ports}
        - LEF_PINS_WITHOUT_LABEL.get(name, set())
    )
    assert not missing, f"{name}: LEF pins without port: {sorted(missing)}"


@pytest.mark.parametrize("name", SRAM)
def test_sram_lef_pins_are_ports(name: str) -> None:
    c = getattr(sram, name)()
    expected = {
        lef_name_to_port(p) for p in lef_pins(LEF / "sram" / f"{name}.lef")[name]
    }
    missing = (
        expected - {p.name for p in c.ports} - LEF_PINS_WITHOUT_LABEL.get(name, set())
    )
    assert not missing, f"{name}: LEF pins without port: {sorted(missing)}"


@pytest.mark.parametrize("name", ALL_FIXED)
def test_ports_electrical_on_pin_layer(name: str) -> None:
    module = next(m for m in MODULES.values() if name in cell_functions(m))
    c = getattr(module, name)()
    for p in c.ports:
        assert p.port_type == "electrical", p
        assert p.layer_info.datatype == 2, p


def test_import_fixed_stdcell() -> None:
    c = import_fixed(PATH.gds / "sg13g2_stdcell.oas", "sg13g2_inv_1", ("Metal1",))
    assert sorted(p.name for p in c.ports) == ["A", "VDD", "VSS", "Y"]
    for p in c.ports:
        assert gf.get_layer(p.layer) == gf.get_layer("Metal1pin")


def test_import_fixed_duplicate_names() -> None:
    metals = ("Metal1", "Metal2", "Metal3", "Metal4", "Metal5")
    metals += ("TopMetal1", "TopMetal2")
    c = import_fixed(PATH.gds / "sg13g2_io.oas", "sg13g2_IOPadIn", metals)
    # Via-stacked pins (same label and centre on several metals) give one
    # port on the top-most metal: iovdd is stacked Metal3..TopMetal2.
    assert gf.get_layer(c.ports["iovdd"].layer) == gf.get_layer("TopMetal2pin")
    # Non-coincident repeats are suffixed in order of metal, then y, then x:
    # vdd sits on Metal3, then on different boxes on Metal4/TopMetal1.
    names = [p.name for p in c.ports if re.fullmatch(r"vdd(_\d+)?", p.name)]
    assert sorted(names) == ["vdd", "vdd_2", "vdd_3"]
    assert gf.get_layer(c.ports["vdd"].layer) == gf.get_layer("Metal3pin")
    centres = {}
    for p in c.ports:
        key = (p.name.rsplit("_", 1)[0] if p.name[-1].isdigit() else p.name, p.center)
        assert key not in centres, f"{p.name} coincides with {centres[key]}"
        centres[key] = p.name


# pr cells with no net label inside a metal pin box, so no ports:
PR_CELLS_WITHOUT_PORTS = {
    "L2_IND_LVS",  # TEXT labels (L2_M3, l=1p, r=1m) but no metal pin box
    "ViaStack",  # no labels, no pin boxes
    "lvsres",  # Metal1 pin boxes but no labels
    "ntap",  # TEXT "well" sits on the NWell pin (31/2), not on a metal pin
    "ptap",  # Metal1 pin box but no labels
    "sealring_complete",  # no labels, no pin boxes
}


@pytest.mark.parametrize("name", PR_CELLS)
def test_pr_ports(name: str) -> None:
    c = getattr(pr, name)()
    assert (len(c.ports) == 0) == (name in PR_CELLS_WITHOUT_PORTS)


@pytest.mark.parametrize("name", [*sorted(cell_functions(io)), *SRAM])
def test_bbox_and_ports(name: str, data_regression: DataRegressionFixture) -> None:
    """IO and SRAM have no GDS difftest ref (too large): pin bbox + port names."""
    module = io if name in cell_functions(io) else sram
    c = getattr(module, name)()
    b = c.dbbox()
    data_regression.check(
        {
            "bbox": [round(v, 3) for v in (b.left, b.bottom, b.right, b.top)],
            "ports": sorted(p.name for p in c.ports),
        }
    )
