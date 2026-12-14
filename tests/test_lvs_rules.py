"""Smoke tests for the gflvs LVS rules."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import gdsfactory as gf
import gdstk
import gflvs
import oxymorph
import pytest
from gflvs import LvsRunMode
from gflvs.device import trace_cell_electrical_devices
from gflvs.geometry import geometry_build_cell_library_from_gdstk_library
from gfschema import LayerBooleanOperation

from ihp import PDK, cells
from ihp.sg13g2.lvs import rules
from ihp.tech import LAYER

GROUP_FLAGS = {
    "ENABLE_MOSFET_TEMPLATES": "MOSFET_TEMPLATES",
    "ENABLE_RF_MOSFET_TEMPLATES": "RF_MOSFET_TEMPLATES",
    "ENABLE_BJT_TEMPLATES": "BJT_TEMPLATES",
    "ENABLE_RESISTOR_TEMPLATES": "RESISTOR_TEMPLATES",
    "ENABLE_CAPACITOR_TEMPLATES": "CAPACITOR_TEMPLATES",
    "ENABLE_VARACTOR_TEMPLATES": "VARACTOR_TEMPLATES",
    "ENABLE_ESD_TEMPLATES": "ESD_TEMPLATES",
    "ENABLE_INDUCTOR_TEMPLATES": "INDUCTOR_TEMPLATES",
    "ENABLE_PAD_TEMPLATES": "PAD_TEMPLATES",
    "ENABLE_DIODE_TEMPLATES": "DIODE_TEMPLATES",
}


def test_default_config_builds() -> None:
    assert isinstance(rules.DEFAULT_LVS_CONFIG, gflvs.LvsConfig)


def test_connectivity_symmetric() -> None:
    connectivity = rules.LAYER_CONNECTIVITY
    assert all(a in connectivity[b] for a, bs in connectivity.items() for b in bs)


# every template, including groups that are off by default (RF MOS)
ALL_TEMPLATES = [t for _, group in rules.template_groups() for t in group]
ELECTRICAL_TEMPLATES = rules.DEVICE_TEMPLATES


def test_template_layers_in_pdk() -> None:
    pdk_layers = {(int(layer.layer), int(layer.datatype)) for layer in cast(Any, LAYER)}
    used = rules.template_layers(ALL_TEMPLATES) | set(rules.LAYER_CONNECTIVITY)
    assert used <= pdk_layers


def positive_leaves(operation: Any) -> Iterator[tuple[int, int]]:
    """Leaf layers an op requires: the right operand of a NOT (difference) is skipped."""
    is_not = (
        operation.WhichOneof("operation") == "bool_op"
        and operation.bool_op == LayerBooleanOperation.LAYER_BOOLEAN_OPERATION_NOT
    )
    for side in ("left",) if is_not else ("left", "right"):
        field = operation.WhichOneof(f"layer_{side}")
        if field is None:
            continue
        if field.startswith("layer_ref"):
            layer = getattr(operation, field).layer
            yield (layer.layer, layer.datatype)
        else:
            yield from positive_leaves(getattr(operation, field))


def test_terminals_use_markers() -> None:
    for t in ALL_TEMPLATES:
        if t.device_name in rules.NO_MARKER_TEMPLATES:
            continue
        for term in t.device_terminal_template:
            leaves = set(positive_leaves(term.computed_layer))
            assert leaves & rules.MARKER_LAYERS, f"{t.device_name}.{term.terminal_name}"


def test_flags_toggle(monkeypatch: pytest.MonkeyPatch) -> None:
    default = rules.build_lvs_config()
    assert default.electrical_connectivity_policies.galvanic_layers
    assert len(default.device_templates) == len(rules.DEVICE_TEMPLATES)

    with monkeypatch.context() as m:
        m.setattr(rules, "ENABLE_ELECTRICAL_TRACING", False)
        assert (
            rules.build_lvs_config().electrical_connectivity_policies.galvanic_layers
            == frozenset()
        )
        # nothing traced, so no pin layer to land on: none declared (gflvs would raise ValueError)
        config = rules.build_lvs_config(name_nets_from_pins=True)
        assert config.electrical_connectivity_policies.pin_layers == ()

    with monkeypatch.context() as m:
        m.setattr(rules, "ENABLE_DEVICE_EXTRACTION", False)
        # gflvs 0.3 declares passthrough cells as templates: only they remain
        assert rules.build_lvs_config().device_templates == rules.PASSTHROUGH_TEMPLATES

    with monkeypatch.context() as m:
        m.setattr(rules, "ENABLE_PARAMETER_CHECK", False)
        cfg = rules.build_lvs_config()
        assert all(t.properties["blackbox"] == "true" for t in cfg.device_templates)
        assert all("blackbox" not in t.properties for t in rules.DEVICE_TEMPLATES)

    for flag, group in GROUP_FLAGS.items():
        with monkeypatch.context() as m:
            m.setattr(rules, flag, False)
            names = [t.device_name for t in rules.build_lvs_config().device_templates]
            removed = {t.device_name for t in getattr(rules, group)}
            assert names == [
                t.device_name
                for t in rules.DEVICE_TEMPLATES
                if t.device_name not in removed
            ], flag

    with monkeypatch.context() as m:
        m.setattr(rules, "ENABLE_RF_MOSFET_TEMPLATES", True)  # off by default
        rf_on = {t.device_name for t in rules.build_lvs_config().device_templates}
        assert {t.device_name for t in rules.RF_MOSFET_TEMPLATES} <= rf_on

    with monkeypatch.context() as m:
        m.setattr(rules, "HIERARCHICAL_RUN", True)
        assert rules.build_lvs_config().run_mode == LvsRunMode.LVS_RUN_MODE_HIERARCHICAL


def gds_library(component: Any, tmp_path: Any) -> gdstk.Library:
    gds = tmp_path / f"{component.name}.gds"
    component.write_gds(gds)
    library = gdstk.read_gds(str(gds))
    # kfactory also writes a $$$CONTEXT_INFO$$$ top cell
    library.remove(*[c for c in library.cells if c.name.startswith("$$$")])
    return library


def test_mos_terminals_on_traced_nets(tmp_path: Any) -> None:
    """Rule 2: S/D/G land on traced nets in a full tracer + extraction run."""
    component = cells.nmos(nf=3, width=0.6)
    cfg = rules.DEFAULT_LVS_CONFIG
    _, l2n, _ = gflvs.layout_to_netlist(
        gds_library(component, tmp_path), replace(cfg, topcell=component.name)
    )
    # devices[0] holds the top-level pins
    (device,) = l2n.devices[1:]
    nets = {t.name: t.parent_net.net_name for t in device.terminals}
    assert sorted(nets) == ["D", "G", "S"]
    assert len(set(nets.values())) == 3, nets
    # a floating terminal gets a bare Net$k with no traced shapes
    traced = {n.name for n in l2n.nets if n.connected_shapes}
    assert set(nets.values()) <= traced, nets


# one row per HIGH-confidence template, values verified in templates-ihp.md
EXTRACT_CASES: list[Any] = [
    ("nmos", {}, "nmos", 3, {"width": 0.15, "length": 0.13, "nf": 1}),
    (
        "nmos",
        {"nf": 3, "width": 0.6},
        "nmos",
        3,
        {"width": 0.6, "length": 0.13, "nf": 3},
    ),
    (
        "pmos",
        {"nf": 2, "width": 1.0},
        "pmos",
        3,
        {"width": 1.0, "length": 0.13, "nf": 2},
    ),
    ("nmos_hv", {"length": 0.6}, "nmos_hv", 3, {"width": 0.6, "length": 0.6, "nf": 1}),
    (
        "pmos_hv",
        {"nf": 2, "width": 1.0, "length": 0.6},
        "pmos_hv",
        3,
        {"width": 1.0, "length": 0.6, "nf": 2},
    ),
    (
        "npn13G2",
        {"Nx": 2},
        "npn13G2",
        3,
        {"emitter_width": 0.7, "emitter_length": 0.9, "Nx": 2},
    ),
    (
        "npn13G2L",
        {"emitter_length": 2.0},
        "npn13G2L",
        3,
        {"emitter_width": 0.07, "emitter_length": 2.0, "Nx": 1},
    ),
    (
        "npn13G2V",
        {"Nx": 3},
        "npn13G2V",
        3,
        {"emitter_width": 0.12, "emitter_length": 1.0, "Nx": 3},
    ),
    ("pnpMPA", {}, "pnpMPA", 3, {"width": 0.7, "length": 2.0}),
    (
        "pnpMPA",
        {"length": 4.0, "width": 1.2},
        "pnpMPA",
        3,
        {"width": 1.2, "length": 4.0},
    ),
    ("rsil", {"dx": 1.0, "dy": 3.0}, "rsil", 2, {"dx": 1.0, "dy": 3.0}),
    ("rppd", {"dx": 2.0, "dy": 5.0}, "rppd", 2, {"dx": 2.0, "dy": 5.0}),
    (
        "rhigh",
        {"dx": 1.5, "dy": 7.0},
        "rhigh",
        2,
        {"dx": 1.5, "dy": 7.0},
    ),
    # cmim w/l are the MIM extents, as the IHP deck measures them (w = x, l = y); the PCell
    # draws the MIM as (0, 0)-(width, length), like the upstream PyCell
    ("cmim", {}, "cmim", 2, {"width": 6.0, "length": 6.0}),
    ("cmim", {"width": 8.0, "length": 5.0}, "cmim", 2, {"width": 8.0, "length": 5.0}),
]


@pytest.mark.parametrize("pcell, kwargs, device, n_terminals, params", EXTRACT_CASES)
def test_pcell_extracts(
    pcell: str,
    kwargs: dict[str, Any],
    device: str,
    n_terminals: int,
    params: dict[str, float],
    tmp_path: Any,
) -> None:
    component = getattr(cells, pcell)(**kwargs)
    top = next(
        c
        for c in gds_library(component, tmp_path).cells
        if isinstance(c, gdstk.Cell) and c.name == component.name
    )
    devices = extracted_devices(top)
    assert [d.class_name for d in devices] == [device]
    assert len(devices[0].terminals) == n_terminals
    # terminal names are the PCell's logical pins, its port names where it registers none
    pins = {p.name for p in component.pins} or {p.name for p in component.ports}
    assert {t.name for t in devices[0].terminals} == pins
    got = {p.name: p.value for p in devices[0].parameters}
    for name, value in params.items():
        assert got[name] == pytest.approx(value, rel=1e-3), name


def extracted_devices(cell: gdstk.Cell) -> list[Any]:
    """The electrical devices of *cell*'s own polygons; an extraction error fails the test."""
    library = gdstk.Library()
    library.add(cell)
    devices, errors = trace_cell_electrical_devices(
        geometry_build_cell_library_from_gdstk_library(library)[cell.name],
        ELECTRICAL_TEMPLATES,
        rules.DEFAULT_LVS_CONFIG.electrical_device_extraction_config,
    )
    assert not errors
    return devices


@pytest.mark.parametrize(
    "params",
    [
        {"width": 8.0, "space": 2.1, "diameter": 150.0},
        {"width": 2.0, "space": 2.1, "diameter": 25.35},
        {"width": 5.0, "space": 3.0, "diameter": 40.0},
    ],
)
def test_inductor2_extracts(params: dict[str, float], tmp_path: Any) -> None:
    """inductor2's PCell arguments are measured on its geometry (gflvs 0.3 has no PCell fit)."""
    component = cells.inductor2(**params)
    top = next(
        c
        for c in gds_library(component, tmp_path).cells
        if isinstance(c, gdstk.Cell) and c.name == component.name
    )
    (device,) = extracted_devices(top)
    assert device.class_name == "inductor2"
    assert sorted(t.name for t in device.terminals) == ["P1", "P2"]
    assert {p.name: p.value for p in device.parameters} == pytest.approx(
        params, rel=1e-3
    )


# cut from IHP-Open-PDK testcases (Apache-2.0) @ e73adb40 unit/cap_devices: they draw no MemCap/Varicap
OFFICIAL = Path(__file__).parent / "lvs_official"


@pytest.mark.parametrize(
    "gds, device",
    [("sg13_hv_svaricap_cell.gds", "svaricap"), ("cap_cmim_one.gds", "cmim")],
)
def test_official_layout_extracts(gds: str, device: str) -> None:
    (top,) = gdstk.read_gds(str(OFFICIAL / gds)).top_level()
    assert isinstance(top, gdstk.Cell)
    assert [d.class_name for d in extracted_devices(top)] == [device]


def test_std_cell_is_plain_mos(tmp_path: Any) -> None:
    """sg13g2_inv_2 is one nmos + one pmos, never rfnmos/rfpmos (the IHP deck reads it so)."""
    component = cells.sg13g2_inv_2()
    library = gds_library(component, tmp_path)
    top = next(
        c
        for c in library.cells
        if isinstance(c, gdstk.Cell) and c.name == component.name
    )
    assert sorted(d.class_name for d in extracted_devices(top)) == ["nmos", "pmos"]


def fet_with_tap(transistor: str, tap: str, width: float) -> gf.Component:
    """*transistor* with its bulk tap 0.3 um away, as the inverter places them (the PCells draw no bulk pin,
    IHP#302), flattened: gflvs extracts a device from one cell's own polygons, so tap and channel must share it."""
    layout = gf.Component()
    fet = layout.add_ref(getattr(cells, transistor)(width=width, length=0.13))
    fet.dmove((-fet.ports["G"].dcenter[0], 0))
    tap_y = width + 0.3 + 0.39 if tap == "ntap1" else -0.3 - 0.39
    # 1.78 um (x) by 0.78 um (y) tap centred on (0, tap_y); the tap's origin is its lower-left corner
    layout.add_ref(getattr(cells, tap)(width=1.78, length=0.78)).dmove(
        (-0.89, tap_y - 0.39)
    )
    if tap == "ntap1":  # the n-well holding the pmos and its tap
        layout.add_polygon(
            [(-1.2, -0.31), (1.2, -0.31), (1.2, tap_y + 0.7), (-1.2, tap_y + 0.7)],
            layer=LAYER.NWelldrawing,
        )
    layout.flatten()
    return layout


def fet_schematic(transistor: str, width: float) -> oxymorph.Circuit:
    """One *transistor*, terminals left unconnected.

    No top-level ports: the flattened layout draws no pins, and gflvs anchors every
    reference port to a layout pin (an unpinned port is ``LVS/missing_pin``)."""
    module = oxymorph.module("fet_with_tap")
    module.add(
        oxymorph.module_reference(
            "fet",
            transistor,
            parameters=[("width", width), ("length", 0.13), ("nf", 1.0)],
        )
    )
    schematic = oxymorph.Circuit(name="fet_with_tap", top_module="fet_with_tap")
    schematic.add(module)
    return schematic


@pytest.mark.parametrize(
    ("transistor", "tap", "width"), [("nmos", "ptap1", 0.3), ("pmos", "ntap1", 0.6)]
)
def test_single_fet_lvs_clean(
    transistor: str, tap: str, width: float, tmp_path: Path
) -> None:
    """nmos/pmos with its ptap1/ntap1 is LVS clean against its one-device schematic, bulk B on the tap."""
    PDK.activate()
    library = gflvs.layout_component_to_gdstk_library(
        fet_with_tap(transistor, tap, width), tmp_path
    )
    is_clean, _, layout_to_netlist, report = gflvs.run_lvs(
        fet_schematic(transistor, width), library, rules.DEFAULT_LVS_CONFIG
    )
    assert is_clean, [item.comment for item in report.items]
    # gflvs leaves a net with one device terminal out of the comparison, so check the terminals here
    (device,) = layout_to_netlist.devices[1:]
    assert device.class_name == transistor
    # each terminal names the PEX contact it lands on (ihp.pex.rules contact device layers)
    diffusion, tap_diffusion = (
        ("nsd_fet", "psd_fet") if transistor == "nmos" else ("psd_fet", "nsd_fet")
    )
    assert {t.name: t.contact_landing_layer for t in device.terminals} == {
        "D": diffusion,
        "S": diffusion,
        "G": "poly_con",
        "B": tap_diffusion,
    }


# ── Both flavours ───────────────────────────────────────────────────
FLAVOURS = ("sg13g2", "sg13cmos5l")


def activate(flavour: str) -> tuple[ModuleType, ModuleType]:
    """The flavour package, activated (it clears the gdsfactory cache on a switch), and its gflvs rules."""
    package = importlib.import_module(f"ihp.{flavour}")
    package.PDK.activate()
    return package, importlib.import_module(f"ihp.{flavour}.lvs.rules")


def extract_devices(
    component: Any,
    flavour_rules: ModuleType,
    tmp_path: Path,
    allowed_error: str | None = None,
) -> list[Any]:
    """The devices of *component*'s own polygons under *flavour_rules*; an extraction error fails the test
    unless it contains *allowed_error*."""
    gds = tmp_path / f"{component.name}.gds"
    component.write_gds(gds)
    (top,) = [c for c in gdstk.read_gds(str(gds)).cells if c.name == component.name]
    library = gdstk.Library()
    library.add(top)
    devices, errors = trace_cell_electrical_devices(
        geometry_build_cell_library_from_gdstk_library(library)[top.name],
        flavour_rules.DEVICE_TEMPLATES,
        flavour_rules.DEFAULT_LVS_CONFIG.electrical_device_extraction_config,
    )
    assert all(allowed_error and allowed_error in error for error in errors), errors
    return devices


def inverter_schematic(name: str, ports: bool = True) -> oxymorph.Circuit:
    """The stdcell inverter: nmos Y/A/VSS/VSS (0.74/0.13) and pmos Y/A/VDD/VDD (1.12/0.13), as its CDL; its nets
    are top-level ports unless *ports* is False (a layout without pins, gflvs anchoring every port to a pin)."""
    module = oxymorph.module(name)
    for instance, transistor, width in (("MN0", "nmos", 0.74), ("MP0", "pmos", 1.12)):
        module.add(
            oxymorph.module_reference(
                instance,
                transistor,
                parameters=[("width", width), ("length", 0.13), ("nf", 1.0)],
            )
        )
    nets = {
        "A": [("MN0", "G"), ("MP0", "G")],
        "Y": [("MN0", "D"), ("MP0", "D")],
        "VSS": [("MN0", "S"), ("MN0", "B")],
        "VDD": [("MP0", "S"), ("MP0", "B")],
    }
    for net, terminals in nets.items():
        module.connect(net, *terminals, *([("", net)] if ports else []))
    schematic = oxymorph.Circuit(name=name, top_module=name)
    schematic.add(module)
    return schematic


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_inverter_lvs_clean(flavour: str, tmp_path: Path) -> None:
    """The stdcell inverter is LVS clean under both configs; the opt-in pin layers name its nets after the
    cell's own pin labels and anchor the schematic's ports A/Y/VDD/VSS to them. Without pin layers the layout
    has no pins, so that schematic declares no ports."""
    package, flavour_rules = activate(flavour)
    component = getattr(package.cells, f"{flavour}_inv_1")()
    library = gflvs.layout_component_to_gdstk_library(component, tmp_path)
    for config, ports in (
        (flavour_rules.DEFAULT_LVS_CONFIG, False),
        (flavour_rules.PIN_NAMED_LVS_CONFIG, True),
    ):
        is_clean, _, layout_to_netlist, report = gflvs.run_lvs(
            inverter_schematic(component.name, ports),
            library,
            config,
            topcell=component.name,
        )
        assert is_clean, [item.comment for item in report.items]
    pins = {
        t.name: t.parent_net.net_name for t in layout_to_netlist.devices[0].terminals
    }
    assert pins == {name: name for name in ("A", "Y", "VDD", "VSS")}


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_nmos_lvs_clean(flavour: str, tmp_path: Path) -> None:
    """A lone nmos PCell is LVS clean against its one-device schematic (no tap, so no bulk terminal): portless
    without pin layers, and with ports D/S on its labelled Metal1 pins under the opt-in pin layers (G is on
    GatPoly.pin, not a pin layer: no port)."""
    package, flavour_rules = activate(flavour)
    component = package.cells.nmos()

    def schematic_with_ports(*ports: str) -> oxymorph.Circuit:
        module = oxymorph.module(component.name)
        module.add(
            oxymorph.module_reference(
                "fet",
                "nmos",
                parameters=[("width", 0.15), ("length", 0.13), ("nf", 1.0)],
            )
        )
        for port in ports:  # the other terminals stay unconnected
            module.connect(port, ("fet", port), ("", port))
        schematic = oxymorph.Circuit(name=component.name, top_module=component.name)
        schematic.add(module)
        return schematic

    library = gflvs.layout_component_to_gdstk_library(component, tmp_path)
    is_clean, _, _, report = gflvs.run_lvs(
        schematic_with_ports(),
        library,
        flavour_rules.DEFAULT_LVS_CONFIG,
        topcell=component.name,
    )
    assert is_clean, [item.comment for item in report.items]
    # opt-in: unlabelled PCell pins fail; label_ports names the Metal1 pin nets after the ports
    config = flavour_rules.PIN_NAMED_LVS_CONFIG
    schematic = schematic_with_ports("D", "S")
    is_clean, _, _, report = gflvs.run_lvs(
        schematic, library, config, topcell=component.name
    )
    assert not is_clean
    assert any("has no label" in item.comment for item in report.items), report.items
    flavour_rules.label_ports(library, component)
    (top,) = [cell for cell in library.cells if cell.name == component.name]
    # IHP's convention (fixed cells, KLayout deck): a pin's label on its metal's text layer, <metal>/25
    metal1_text = (LAYER.Metal1text.layer, LAYER.Metal1text.datatype)
    assert {(label.layer, label.texttype) for label in top.labels} == {metal1_text}
    is_clean, _, layout_to_netlist, report = gflvs.run_lvs(
        schematic, library, config, topcell=component.name
    )
    assert is_clean, [item.comment for item in report.items]
    pins = {
        t.name: t.parent_net.net_name for t in layout_to_netlist.devices[0].terminals
    }
    assert pins == {"S": "S", "D": "D"}  # G is on GatPoly.pin, not a pin layer


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_flattened_design_lvs_clean(flavour: str, tmp_path: Path) -> None:
    """Two nmos PCells flattened into one cell (the route to a MOS bulk on a tap, IHP#302) are LVS clean under
    DEFAULT_LVS_CONFIG: their unlabelled pin polygons are plain geometry there, so the schematic declares no
    ports (gflvs anchors each port to a pin) and leaves the terminals unconnected."""
    package, flavour_rules = activate(flavour)
    layout = gf.Component()
    for x in (0.0, 5.0):
        layout.add_ref(package.cells.nmos()).dmove((x, 0))
    layout.flatten()
    module = oxymorph.module(layout.name)
    for fet in ("M0", "M1"):
        module.add(
            oxymorph.module_reference(
                fet, "nmos", parameters=[("width", 0.15), ("length", 0.13), ("nf", 1.0)]
            )
        )
    schematic = oxymorph.Circuit(name=layout.name, top_module=layout.name)
    schematic.add(module)
    library = gflvs.layout_component_to_gdstk_library(layout, tmp_path)
    is_clean, _, layout_to_netlist, report = gflvs.run_lvs(
        schematic, library, flavour_rules.DEFAULT_LVS_CONFIG, topcell=layout.name
    )
    assert is_clean, [item.comment for item in report.items]
    assert [d.class_name for d in layout_to_netlist.devices[1:]] == ["nmos", "nmos"]


@pytest.mark.parametrize("flavour", FLAVOURS)
@pytest.mark.parametrize(
    "kwargs",
    [
        {"shape": "octagon"},
        {"shape": "square"},
        {"shape": "circle"},
        {"shape": "circle", "flip_chip": True},  # 10 um enclosure, no dfpad
        {"pad_type": "probepad", "pass_encl": 5.0},  # no dfpad
        {
            "shape": "octagon",
            "hwquota": 2.0,
        },  # 40 x 80: the lead runs along the short side
    ],
    ids=[
        "octagon",
        "square",
        "circle",
        "circle-flip-chip",
        "probepad-encl5",
        "octagon-hwquota2",
    ],
)
def test_bondpad_diameter_with_lead(
    flavour: str, kwargs: dict[str, Any], tmp_path: Path
) -> None:
    """In a flat layout a lead on the pad metal does not widen the measured diameter (the pad's short side),
    whatever the enclosure: a 9 um lead along x, inside the 10.5 um reach around the opening."""
    package, flavour_rules = activate(flavour)
    pad = package.cells.bondpad(**kwargs)
    top_metal = pad.ports["PAD"].layer_info.layer
    layout = gf.Component()
    layout.add_ref(pad)
    x0 = pad.xmax - 1
    layout.add_polygon(
        [(x0, -2), (x0 + 9, -2), (x0 + 9, 2), (x0, 2)], layer=(top_metal, 0)
    )
    short_side = min(pad.xsize, pad.ysize)
    layout.flatten()
    (device,) = extract_devices(layout, flavour_rules, tmp_path)
    assert device.class_name == "bondpad"
    assert {p.name: p.value for p in device.parameters}["diameter"] == pytest.approx(
        short_side, rel=rules.PARAMETER_RELATIVE_TOLERANCE
    )


# inductor3 also matches the inductor2 template (no geometric key tells them apart; the deck reads the LA/LB/LC
# texts), as an inductor2 part with NaN width/space: R3, a gflvs text-keying gap
KNOWN_EXTRACTION_ERRORS = {"inductor3": "inductor2_0: parameter width=nan"}

# terminals no PCell draws a port for: the MOS bulk lands on a ptap1/ntap1 beside the channel (IHP#302)
PORTLESS_TERMINALS = {name: {"B"} for name in ("nmos", "pmos", "nmos_hv", "pmos_hv")}


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_template_pins_are_port_names(flavour: str, tmp_path: Path) -> None:
    """Every enabled template extracts from its own default PCell, named by it, with its port names as pins."""
    package, flavour_rules = activate(flavour)
    for template in flavour_rules.DEVICE_TEMPLATES:
        if template.properties.get("passthrough") == "true":
            continue
        pins = {
            name
            for term in template.device_terminal_template
            for name in term.terminal_name.split("/")
        }
        component = package.PDK.cells[template.device_name]()
        ports = {port.name for port in component.ports}
        assert pins - PORTLESS_TERMINALS.get(template.device_name, set()) == ports, (
            template.device_name
        )
        devices = extract_devices(
            component,
            flavour_rules,
            tmp_path,
            KNOWN_EXTRACTION_ERRORS.get(template.device_name),
        )
        assert [d.class_name for d in devices] == [template.device_name]
        assert {t.name for t in devices[0].terminals} == ports, template.device_name
        cycled = {
            name
            for term in template.device_terminal_template
            if "/" in term.terminal_name
            for name in term.terminal_name.split("/")
        }
        # a cycled ("a/b") name goes to the piece under the port of that name
        for terminal in (t for t in devices[0].terminals if t.name in cycled):
            port = component.ports[terminal.name]
            x, y = (round(v / rules.DBU) for v in port.center)
            # within half a port width: a marker may clip the piece (inductor2 pins end at IND)
            d = round(port.width / 2 / rules.DBU)
            boxes = [s.polygon.bounding_box for s in terminal.shapes]
            assert any(
                b.lower_left.x - d <= x <= b.upper_right.x + d
                and b.lower_left.y - d <= y <= b.upper_right.y + d
                for b in boxes
            ), (template.device_name, terminal.name)


@pytest.mark.parametrize("flavour", FLAVOURS)
@pytest.mark.parametrize("shape", ["octagon", "square", "circle"])
def test_bondpad_shapes_extract(flavour: str, shape: str, tmp_path: Path) -> None:
    """Every bondpad shape extracts: the template keys on Passiv, which a circle pad draws without dfpad."""
    package, flavour_rules = activate(flavour)
    (device,) = extract_devices(
        package.cells.bondpad(shape=shape), flavour_rules, tmp_path
    )
    assert device.class_name == "bondpad"
    assert [t.name for t in device.terminals] == ["PAD"]
    assert {p.name: p.value for p in device.parameters}["diameter"] == pytest.approx(
        80.0, rel=rules.PARAMETER_RELATIVE_TOLERANCE
    )


@pytest.mark.parametrize("flavour", FLAVOURS)
@pytest.mark.parametrize("pcell", ["moscap_n", "moscap_p"])
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="moscap_n/p differ from nmos/pmos only by a 63/0 text (the deck's nmoscap_text); gflvs can't key on text",
)
def test_moscap_extracts(flavour: str, pcell: str, tmp_path: Path) -> None:
    package, flavour_rules = activate(flavour)
    devices = extract_devices(getattr(package.cells, pcell)(), flavour_rules, tmp_path)
    assert [d.class_name for d in devices] == [pcell]


def test_cmos5l_flags_off() -> None:
    """SG13CMOS5L has no HBT, MIM, inductor or Schottky: their templates are off."""
    _, flavour_rules = activate("sg13cmos5l")
    names = {t.device_name for t in flavour_rules.DEVICE_TEMPLATES}
    assert not names & {"npn13G2", "npn13G2L", "npn13G2V", "cmim", "rfcmim"}
    assert not names & {"inductor2", "inductor3", "schottky_nbl1", "isolbox"}
    assert {"pnpMPA", "svaricap", "cmomi", "cmomf"} <= names
