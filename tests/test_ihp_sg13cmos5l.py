"""Tests for the ``ihp.sg13cmos5l`` flavour."""

from __future__ import annotations

import gdsfactory as gf
import pytest
from gdsfactory.routing import route_single

import ihp
import ihp.sg13cmos5l
import ihp.sg13g2
from ihp.sg13cmos5l.cells import io, stdcells
from ihp.sg13cmos5l.config import PATH
from tests.test_fixed_cells import cell_functions, lef_pins

PDK = ihp.sg13cmos5l.PDK

# Devices of SG13G2 the SG13CMOS5L process does not have.
ABSENT_DEVICES = [
    "npn13G2",
    "npn13G2L",
    "npn13G2V",
    "cmim",
    "rfcmim",
    "inductor2",
    "inductor3",
    "schottky_nbl1",
    "isolbox",
]
# GDS layer numbers of the absent levels: Metal5, Via4, MIM, Vmim, TopVia2,
# TopMetal2 and nBuLay (forbidden in SG13CMOS5L), any datatype.
ABSENT_LAYERS = {67: "Metal5", 66: "Via4", 36: "MIM", 129: "Vmim"} | {
    133: "TopVia2",
    134: "TopMetal2",
    32: "nBuLay",
}
# Cells without defaults for every argument.
NEEDS_ARGUMENTS = {"pack_doe", "pack_doe_grid"}

STDCELL_AND_IO_PINS = {
    **lef_pins(PATH.lef / "sg13cmos5l_stdcell.lef"),
    **lef_pins(PATH.lef / "sg13cmos5l_io.lef"),
}
STDCELL_AND_IO = sorted([*cell_functions(stdcells), *cell_functions(io)])
# LEF pins without a text label inside a pin box in the layout, per macro.
LEF_PINS_WITHOUT_LABEL: dict[str, set[str]] = {
    # As in sg13g2 (tests/test_fixed_cells.py): no Metal1 "D" label nor pin box.
    "sg13cmos5l_sdfbbp_1": {"D"},
}


@pytest.fixture(autouse=True)
def activate_pdk() -> None:
    PDK.activate()


def test_pdk_activates() -> None:
    assert PDK.name == "IHP_SG13CMOS5L"
    # 45 devices and routing cells, 84 stdcells, 22 IO cells, 30 SRAM macros
    assert len(PDK.cells) == 181


def test_import_ihp_is_sg13g2() -> None:
    assert ihp.PDK is ihp.sg13g2.PDK
    assert ihp.PDK is not PDK


@pytest.mark.parametrize("name", ABSENT_DEVICES)
def test_absent_device_not_in_pdk(name: str) -> None:
    assert name not in PDK.cells


@pytest.mark.parametrize("name", sorted(PDK.cells.keys() - NEEDS_ARGUMENTS))
def test_cell_draws_no_absent_layer(name: str) -> None:
    c = PDK.cells[name]()
    layout = c.kcl.layout
    drawn = {
        layout.get_info(index).layer
        for index in layout.layer_indexes()
        if not c.kdb_cell.bbox(index).empty()
    }
    found = sorted(ABSENT_LAYERS[n] for n in drawn & ABSENT_LAYERS.keys())
    assert not found, f"{name} draws {found}"


def test_layer_stack_metals() -> None:
    levels = PDK.layer_stack.layers
    conductors = [n for n in levels if n.startswith(("metal", "via", "top"))]
    assert conductors == [
        "metal1",
        "via1",
        "metal2",
        "via2",
        "metal3",
        "via3",
        "metal4",
        "topvia1",
        "topmetal1",
    ]
    assert (levels["topvia1"].zmin, levels["topvia1"].thickness) == (4.55, 0.85)
    assert (levels["topmetal1"].zmin, levels["topmetal1"].thickness) == (5.40, 2.0)
    assert levels["passiv"].zmin == pytest.approx(7.40)
    materials = {level.material for level in levels.values()}
    assert {m for m in materials if "sg13g2" in m} <= PDK.material_cards.keys()


def test_connectivity() -> None:
    assert ("Metal4drawing", "TopVia1drawing", "TopMetal1drawing") in PDK.connectivity
    layers = {layer for chain in PDK.connectivity for layer in chain}
    assert not {n for n in layers if n.startswith(tuple(ABSENT_LAYERS.values()))}


def test_cross_sections_and_routing() -> None:
    assert "topmetal2_routing" not in PDK.cross_sections
    for name, strategy in PDK.routing_strategies.items():
        xs = strategy.keywords.get("cross_section")
        if isinstance(xs, str):
            assert xs in PDK.cross_sections, f"{name}: unknown cross_section {xs!r}"


def test_fixed_cell_counts() -> None:
    assert len(cell_functions(stdcells)) == 84
    assert len(cell_functions(io)) == 22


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


@pytest.mark.parametrize("name", ["ntap1", "sealring", "bondpad", "via_stack"])
def test_derived_cell_not_shadowed_by_sg13g2(name: str) -> None:
    """Both flavours in one process: the layout cache must not mix them up."""
    ihp.sg13g2.PDK.activate()
    kwargs = {"top_layer": "TopMetal1"} if name == "via_stack" else {}
    sg13g2_name = getattr(ihp.sg13g2.cells, name)(**kwargs).name
    PDK.activate()
    assert getattr(ihp.sg13cmos5l.cells, name)(**kwargs).name != sg13g2_name


FLAVOURS = {"sg13g2": ihp.sg13g2, "sg13cmos5l": ihp.sg13cmos5l}
TOP_METAL = {"sg13g2": 134, "sg13cmos5l": 126}  # TopMetal2, TopMetal1


def drawn_layers(c) -> set[int]:
    layout = c.kcl.layout
    return {
        layout.get_info(index).layer
        for index in layout.layer_indexes()
        if not c.kdb_cell.bbox(index).empty()
    }


def cells_resolved_by_name(flavour: str) -> dict[str, set[int]]:
    """Cells whose arguments the active PDK resolves by name, built in ``flavour``."""
    package = FLAVOURS[flavour]
    package.PDK.activate()
    straight = gf.get_component("straight", length=7, cross_section="strip")
    doe = package.cells.pack_doe(doe="bondpad", settings={"diameter": (60.0, 80.0)})
    c = gf.Component()
    a = c << gf.get_component("straight", length=10, cross_section="metal_routing")
    b = c << gf.get_component("straight", length=10, cross_section="metal_routing")
    b.move((50, 50))
    route_single(c, a.ports["e2"], b.ports["e1"], cross_section="metal_routing")
    return {
        "straight": drawn_layers(straight),
        "pack_doe": drawn_layers(doe),
        "route_single": drawn_layers(c),
    }


@pytest.mark.parametrize(
    "first,second", [("sg13g2", "sg13cmos5l"), ("sg13cmos5l", "sg13g2")]
)
def test_flavour_switch_clears_cell_cache(first: str, second: str) -> None:
    """Same cell name, different geometry per flavour: a switch must rebuild."""
    cells_resolved_by_name(first)
    for name, layers in cells_resolved_by_name(second).items():
        assert TOP_METAL[second] in layers, (name, sorted(layers))
        if second == "sg13cmos5l":
            assert not layers & ABSENT_LAYERS.keys(), (name, sorted(layers))


@pytest.mark.parametrize(
    "name, kwargs",
    [
        ("NoFillerStack", {"noM5": True}),
        ("NoFillerStack", {"noTM2": True}),
        ("cmomi", {"mmax": 5}),
        ("cmomf", {"mmax": 5}),
        ("bondpad", {"top_metal": "TM2"}),
        ("via_stack", {"top_layer": "TopMetal2"}),
    ],
)
def test_absent_metal_rejected(name: str, kwargs: dict) -> None:
    with pytest.raises(ValueError):
        getattr(ihp.sg13cmos5l.cells, name)(**kwargs)
