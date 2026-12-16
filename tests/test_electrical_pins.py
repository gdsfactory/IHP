"""Tests for logical electrical pins registered on IHP PCells."""

from __future__ import annotations

import pytest

import ihp.cells as cells

# Cells with fixed port names: assert the exact pin set.
EXPECTED_PIN_NAMES: dict[str, set[str]] = {
    # BJT transistors
    "npn13G2": {"C", "B", "E"},
    "npn13G2L": {"C", "B", "E"},
    "npn13G2V": {"C", "B", "E"},
    "pnpMPA": {"TIE", "PLUS", "MINUS"},
    # FET transistors (double-call fixed; pins come from mos_core)
    "nmos": {"S", "D", "G"},
    "pmos": {"S", "D", "G"},
    "nmos_hv": {"S", "D", "G"},
    "pmos_hv": {"S", "D", "G"},
    # Antennas: one drawn diode terminal each (the other is substrate/NWell)
    "dantenna": {"2"},
    "dpantenna": {"1"},
    # RF transistors (bulk B on the guard ring at default guard_ring="Yes")
    "rfnmos": {"S", "D", "G", "B"},
    "rfpmos": {"S", "D", "G", "B"},
    "rfnmos_hv": {"S", "D", "G", "B"},
    "rfpmos_hv": {"S", "D", "G", "B"},
    # Capacitors
    "cmom": {"PLUS", "MINUS"},
    "cmomi": {"PLUS", "MINUS"},
    "cmomf": {"PLUS", "MINUS"},
    "moscap_n": {"G", "SUB"},
    "moscap_p": {"G", "NW"},
    "cmim": {"PLUS", "MINUS"},
    "rfcmim": {"PLUS", "MINUS", "BN"},
    # Resistors
    "rsil": {"P1", "P2"},
    "rppd": {"P1", "P2"},
    "rhigh": {"P1", "P2"},
    # Bondpads (fixed single pad)
    "bondpad": {"PAD"},
    # Via stacks
    "via_stack_with_pads": {"pad1", "pad2"},
    # Passives
    "svaricap": {"G1", "G2", "W"},
    "guard_ring": {"B"},
    "isolbox": {"I"},
    "schottky_nbl1": {"PLUS", "MINUS", "TIE"},
    # Inductors: P1/P2 = upstream LA/LB feeds, P3 = inductor3 centre tap LC
    "inductor2": {"P1", "P2"},
    "inductor3": {"P1", "P2", "P3"},
    "esd_nmos": {"PAD", "GND"},
    "ptap1": {"TIE"},
    "ntap1": {"TIE"},
    # RF devices (singleton ports)
    "branch_line_coupler": {"e1", "e2", "e3", "e4"},
    "wilkinson_power_divider": {"e1", "e2", "e3"},
    "quarter_wave_transformer": {"e1", "e2"},
    "coupled_line_bandpass_filter": {"e1", "e2"},
    "hairpin_coupled_line_bandpass_filter": {"e1", "e2"},
    # RF devices (grouped ports — ports sharing a conductor polygon)
    "directional_coupler": {"e1", "e3"},
    # Waveguides (tline primitives: e1+e2 share signal conductor → one pin "e1")
    "tline": {"e1"},
    "tline_bend_circular": {"e1"},
    "tline_bend_euler": {"e1"},
    "tline_bend_s": {"e1"},
    "tline_corner": {"e1"},
    "coupler_tline": {"e1", "e3"},
}

# Cells with dynamic port names (depend on parameters) — only assert non-empty.
DYNAMIC_CELL_NAMES = [
    "bondpad_array",
    "via_stack",
    # stdcells omitted (slow GDS import); tested separately if needed
]


@pytest.mark.parametrize("cell_name,expected", EXPECTED_PIN_NAMES.items())
def test_pin_names(cell_name, expected):
    """Cell must expose exactly the expected set of logical pin names."""
    c = getattr(cells, cell_name)()
    assert {p.name for p in c.pins} == expected, (
        f"{cell_name}: got {sorted(p.name for p in c.pins)}, "
        f"expected {sorted(expected)}"
    )


@pytest.mark.parametrize("cell_name", DYNAMIC_CELL_NAMES)
def test_dynamic_cell_has_pins(cell_name):
    """Dynamic-port cells must register at least one logical pin."""
    c = getattr(cells, cell_name)()
    assert len(c.pins) > 0, f"{cell_name} has no logical pins."


@pytest.mark.parametrize(
    "cell_name",
    list(EXPECTED_PIN_NAMES) + DYNAMIC_CELL_NAMES,
)
def test_port_type_is_electrical(cell_name):
    """Each PCell must have at least one port with port_type='electrical'."""
    c = getattr(cells, cell_name)()
    electrical = [p for p in c.ports if p.port_type == "electrical"]
    assert len(electrical) > 0, f"{cell_name} has no electrical ports."


# Schematic pins the layout leaves to the substrate or well (the model subckt's last pins); every other
# schematic pin is a layout port of the same name.
SCHEMATIC_ONLY_PINS: dict[str, set[str]] = {
    "bondpad": set(),
    "rfcmim": set(),
    "ptap1": {"SUB"},
    "ntap1": {"WELL"},
    "svaricap": {"BN"},
}


@pytest.mark.parametrize("cell_name,extra", SCHEMATIC_ONLY_PINS.items())
def test_schematic_pins_match_ports(cell_name, extra):
    """Layout ports and schematic pins share names, and the model port_order lists the schematic pins."""
    schematic = getattr(cells, f"{cell_name}_schematic")()
    pins = {port["name"] for port in schematic.info["ports"]}
    ports = {p.name for p in getattr(cells, cell_name)().ports}
    assert pins == ports | extra
    for model in schematic.info["models"]:
        assert set(model["port_order"]) == pins, model["implementation"]


def test_cmom_warns_on_every_call_and_has_the_cmomi_schematic() -> None:
    """The deprecated alias warns each call (not only on a cache miss)."""
    for _ in range(2):
        with pytest.warns(DeprecationWarning, match="cmom is deprecated"):
            cells.cmom()
    with pytest.warns(DeprecationWarning):
        schematic = cells.cmom().kcl.factories["cmom"].get_schematic()
    assert schematic.info == cells.cmomi_schematic().info
