"""gfpex PEX rules of both flavours: built from the flavour's typical ITF, and runnable on a stdcell inverter."""

from __future__ import annotations

import importlib
import math
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import gflvs
import gfpex
import gfschema
import pytest

from ihp.common.stack import read_itf

FLAVOURS = ("sg13g2", "sg13cmos5l")


def pex_rules(flavour: str) -> ModuleType:
    return importlib.import_module(f"ihp.{flavour}.pex")


def itf(flavour: str):
    return read_itf(importlib.import_module(f"ihp.{flavour}.layer_stack").ITF)


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_config_builds(flavour: str, tmp_path: Path) -> None:
    config = pex_rules(flavour).DEFAULT_PEX_RULES_CONFIG
    assert isinstance(config, gfschema.Technology)
    gfpex.techfile_save_json(config, tmp_path / "pex.json")
    assert gfpex.techfile_load_json(tmp_path / "pex.json") == config


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_resistance_is_the_itf(flavour: str) -> None:
    """Sheet R in mΩ/sq and via R in mΩ/cut are the ITF's RPSQ (Ω/sq) and RPV (Ω) times 1000."""
    resistance = pex_rules(
        flavour
    ).DEFAULT_PEX_RULES_CONFIG.process_parasitics.resistance
    sheet = {layer.layer_name: layer.resistance for layer in resistance.layers}
    vias = {via.via_name: via.resistance for via in resistance.vias}
    conductors = itf(flavour).conductors
    assert sheet["Metal1"] == pytest.approx(conductors["Metal1"].rpsq * 1e3)
    assert sheet["Metal1"] == pytest.approx(110)
    rpv = {via.name: via.rpv for via in itf(flavour).vias}
    assert vias["Via1"] == pytest.approx(rpv["Via1"] * 1e3) == pytest.approx(9000)
    assert set(vias) == {name for name in rpv if name not in ("Cont", "ContIntActiv")}
    contacts = {c.device_layer_name: c.resistance for c in resistance.contacts}
    # the LVS terminals' contact landing layers (ihp.<flavour>.lvs pin(..., landing))
    assert contacts == {
        "nsd_fet": rpv["ContIntActiv"] * 1e3,
        "psd_fet": rpv["ContIntActiv"] * 1e3,
        "poly_con": rpv["Cont"] * 1e3,
    }


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_metal1_over_substrate_is_parallel_plate(flavour: str) -> None:
    """Metal1's area capacitance to the substrate: ε0 over the series t/k of the dielectrics under it."""
    stack = itf(flavour)
    spans = stack.z()
    metal1_bottom = spans["Metal1"][0]
    series = sum(
        (min(top, metal1_bottom) - max(bottom, 0.0)) / dielectric.er
        for name, dielectric in stack.dielectrics.items()
        for bottom, top in [spans[name]]
        if top > 0.0 and bottom < metal1_bottom
    )
    capacitance = pex_rules(
        flavour
    ).DEFAULT_PEX_RULES_CONFIG.process_parasitics.capacitance
    area = {s.layer_name: s.area_capacitance for s in capacitance.substrates}
    assert area["Metal1"] == pytest.approx(8.854 / series)


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_no_gate_overlap(flavour: str) -> None:
    """GatPoly over Activ is the MOS gate, which the device model holds: no parasitic overlap for it."""
    capacitance = pex_rules(
        flavour
    ).DEFAULT_PEX_RULES_CONFIG.process_parasitics.capacitance
    pairs = {(x.top_layer_name, x.bottom_layer_name) for x in capacitance.overlaps}
    pairs |= {(x.in_layer_name, x.out_layer_name) for x in capacitance.sideoverlaps}
    assert ("GatPoly", "Activ") not in pairs
    assert ("Metal1", "Activ") in pairs


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_names_resolve(flavour: str) -> None:
    """Every name a stack entry or a parasitics table uses is a layer or a computed layer of the techfile."""
    config = pex_rules(flavour).DEFAULT_PEX_RULES_CONFIG
    names = {layer.name for layer in config.layers} | {
        c.name for c in config.computed_layers
    }
    contacts = gfpex.techfile_get_stack_contacts(config)
    used = {n for c in contacts for n in (c.name, c.layer_below, c.metal_above)}
    resistance = config.process_parasitics.resistance
    capacitance = config.process_parasitics.capacitance
    used |= {x.layer_name for x in resistance.layers} | {
        x.via_name for x in resistance.vias
    }
    used |= {
        n
        for x in resistance.contacts
        for n in (x.contact_name, x.device_layer_name, x.layer_above)
    }
    used |= {x.layer_name for x in capacitance.substrates} | {
        x.layer_name for x in capacitance.sidewalls
    }
    used |= {
        n for x in capacitance.overlaps for n in (x.top_layer_name, x.bottom_layer_name)
    }
    used |= {
        n for x in capacitance.sideoverlaps for n in (x.in_layer_name, x.out_layer_name)
    }
    assert used <= names
    assert all(c.name in gfpex.techfile_build_layer_z_lookup(config) for c in contacts)


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_pex_runs_on_inverter(flavour: str, tmp_path: Path) -> None:
    """gfpex extracts the LVS-clean stdcell inverter, its nets named by its pin labels (PIN_NAMED_LVS_CONFIG).

    gfpex has no delay against a pre-layout reference (that needs a simulator), so this checks the extracted
    capacitance instead: every net's total is finite, positive and below 1 pF (a stdcell net is a few fF).
    """
    package = importlib.import_module(f"ihp.{flavour}")
    package.PDK.activate()
    lvs = importlib.import_module(f"ihp.{flavour}.lvs")
    component = getattr(package.cells, f"{flavour}_inv_1")()
    library = gflvs.layout_component_to_gdstk_library(component, tmp_path)
    _, extracted, layout_to_netlist, _ = gflvs.run_lvs(
        extracted_reference(library, lvs, component.name),
        library,
        lvs.PIN_NAMED_LVS_CONFIG,
        topcell=component.name,
    )
    _, report = gfpex.ParasiticExtractor().extract(
        extracted,
        layout_to_netlist,
        pex_rules(flavour).DEFAULT_PEX_RULES_CONFIG,
        gfpex.PexConfig(mode=gfpex.PexExtractionMode.C_CC),
    )
    table = (
        report.capacitance_table
    )  # net, other_net ("0" the substrate), capacitance_ff
    assert table is not None
    totals = {
        net: table.loc[
            (table["net"] == net) | (table["other_net"] == net), "capacitance_ff"
        ].sum()
        for net in ("A", "Y", "VDD", "VSS")
    }
    assert all(math.isfinite(c) and 0 < c < 1000 for c in totals.values()), totals


def extracted_reference(library, lvs: ModuleType, topcell: str):
    """The layout's own extracted circuit, as a reference in the layout's names."""
    circuit, _, _ = gflvs.layout_to_netlist(
        library, replace(lvs.PIN_NAMED_LVS_CONFIG, topcell=topcell)
    )
    return circuit
