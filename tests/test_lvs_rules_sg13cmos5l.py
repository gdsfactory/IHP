"""Smoke tests for the SG13CMOS5L gflvs LVS rules."""

from __future__ import annotations

from typing import Any

import gdstk
import gflvs
import pytest
from gflvs.device import trace_cell_electrical_devices
from gflvs.geometry import geometry_build_cell_library_from_gdstk_library

import ihp.sg13cmos5l
from ihp.sg13cmos5l import cells
from ihp.sg13cmos5l.lvs import rules
from ihp.sg13g2.tech import LAYER


@pytest.fixture(autouse=True)
def activate_pdk() -> None:
    ihp.sg13cmos5l.PDK.activate()


def key(layer: Any) -> tuple[int, int]:
    return (int(layer.layer), int(layer.datatype))


def test_default_config_builds() -> None:
    assert isinstance(rules.DEFAULT_LVS_CONFIG, gflvs.LvsConfig)


def test_device_set() -> None:
    names = {t.device_name for t in rules.DEFAULT_LVS_CONFIG.device_templates}
    assert {"nmos", "pmos", "nmos_hv", "pmos_hv", "rsil", "rppd", "rhigh"} <= names
    assert {"esd_nmos", "bondpad", "dantenna", "dpantenna", "via_stack"} <= names
    absent = {"npn13G2", "npn13G2L", "npn13G2V", "cmim", "rfcmim"}
    assert not names & (absent | {"inductor2", "inductor3"})


def test_connectivity() -> None:
    connectivity = rules.LAYER_CONNECTIVITY
    assert key(LAYER.TopVia1drawing) in connectivity[key(LAYER.Metal4drawing)]
    assert key(LAYER.TopMetal1drawing) in connectivity[key(LAYER.TopVia1drawing)]
    absent = {LAYER.Via4drawing, LAYER.Metal5drawing, LAYER.TopVia2drawing}
    absent |= {LAYER.TopMetal2drawing}
    assert not {key(layer) for layer in absent} & connectivity.keys()
    assert all(a in connectivity[b] for a, bs in connectivity.items() for b in bs)
    tracer = rules.DEFAULT_LVS_CONFIG.netlist_tracer_config.layer_connectivity
    assert tracer == connectivity


@pytest.mark.parametrize(
    "pcell, kwargs, device, params",
    [
        ("bondpad", {}, "bondpad", {"diameter": 80.0}),
        ("nmos", {"nf": 2, "width": 1.0}, "nmos", {"width": 1.0, "nf": 2}),
    ],
)
def test_pcell_extracts(
    pcell: str, kwargs: dict, device: str, params: dict, tmp_path: Any
) -> None:
    component = getattr(cells, pcell)(**kwargs)
    gds = tmp_path / f"{component.name}.gds"
    component.write_gds(gds)
    library = gdstk.read_gds(str(gds))
    (top,) = [c for c in library.cells if c.name == component.name]
    single = gdstk.Library()
    single.add(top)
    devices, errors = trace_cell_electrical_devices(
        geometry_build_cell_library_from_gdstk_library(single)[top.name],
        rules.DEVICE_TEMPLATES,
        rules.DEFAULT_LVS_CONFIG.electrical_device_extraction_config,
    )
    assert not errors
    assert [d.class_name for d in devices] == [device]
    got = {p.name: p.value for p in devices[0].parameters}
    for name, value in params.items():
        assert got[name] == pytest.approx(value, rel=1e-3), name
