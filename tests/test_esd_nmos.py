"""Tests for esd_nmos PCell geometry and connectivity (issue #302)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import gdstk
import gflvs
import klayout.db as kdb
import pytest

import ihp
import ihp.sg13cmos5l
from ihp import cells
from ihp.sg13cmos5l import cells as cmos5l_cells
from ihp.sg13cmos5l.lvs import rules as cmos5l_lvs_rules
from ihp.sg13g2.lvs import rules as sg13g2_lvs_rules

CONT = (6, 0)
M1 = (8, 0)
M2 = (10, 0)
V1 = (19, 0)
TEXT = (63, 0)


def _region(c, layer: tuple[int, int]) -> kdb.Region:
    r = kdb.Region()
    for p in c.get_polygons(by="tuple").get(layer, []):
        r.insert(p)
    return r.merged()


def _text_labels(c, layer: tuple[int, int]) -> list[str]:
    ly = c.kcl.layout
    idx = ly.find_layer(*layer)
    if idx is None:
        return []
    labels: list[str] = []
    it = c.kdb_cell.begin_shapes_rec(idx)
    while not it.at_end():
        shape = it.shape()
        if shape.is_text():
            labels.append(shape.text_string)
        it.next()
    return labels


@pytest.mark.parametrize(
    ("factory", "kwargs"),
    [
        (cells.esd_nmos, {}),
        (cells.esd_nmos, {"width": 10.0, "nf": 1, "model": "nmoscl_4"}),
        (cmos5l_cells.esd_nmos, {}),
    ],
)
def test_esd_nmos_metal1_combs_via1_and_label(factory, kwargs) -> None:
    ihp.PDK.activate()
    c = factory(**kwargs)

    m1 = _region(c, M1)
    m2 = _region(c, M2)
    v1 = _region(c, V1)
    cont = _region(c, CONT)

    # Source and drain Metal1 combs must be two separate polygons (not shorted).
    assert m1.count() == 2, (
        f"Expected 2 Metal1 polygons (source and drain combs), got {m1.count()}"
    )

    # Every contact must land on Metal1, split evenly between source and drain combs.
    assert cont.interacting(m1).count() == cont.count()
    polys = [kdb.Region(p) for p in m1.each()]
    counts = sorted(cont.interacting(p).count() for p in polys)
    assert counts[0] == counts[1] == cont.count() // 2

    # Via1 must connect the drain Metal1 comb to the Metal2 PAD bus, without touching source Metal1.
    assert v1.count() > 0, "Expected Via1 shapes connecting drain Metal1 to Metal2 PAD"
    assert v1.interacting(m2).count() == v1.count()
    m1_touching_v1 = [p for p in polys if not p.interacting(v1).is_empty()]
    assert len(m1_touching_v1) == 1, (
        "Via1 must connect only the drain Metal1 comb, not source"
    )

    # Model text label on TEXTdrawing (63/0) for LVS deck recognition.
    expected_model = kwargs.get("model", "nmoscl_2")
    assert expected_model in _text_labels(c, TEXT)


@pytest.mark.parametrize(
    ("pdk", "factory", "lvs_config"),
    [
        (ihp.PDK, cells.esd_nmos, sg13g2_lvs_rules.DEFAULT_LVS_CONFIG),
        (
            ihp.sg13cmos5l.PDK,
            cmos5l_cells.esd_nmos,
            cmos5l_lvs_rules.DEFAULT_LVS_CONFIG,
        ),
    ],
    ids=["sg13g2", "sg13cmos5l"],
)
def test_esd_nmos_lvs_pad_and_gnd_distinct_nets(
    pdk, factory, lvs_config, tmp_path: Path
) -> None:
    pdk.activate()
    c = factory()
    gds = tmp_path / f"{c.name}.gds"
    c.write_gds(gds)
    library = gdstk.read_gds(str(gds))
    library.remove(*[cell for cell in library.cells if cell.name.startswith("$$$")])

    _, l2n, _ = gflvs.layout_to_netlist(library, replace(lvs_config, topcell=c.name))
    esd_devices = [d for d in l2n.devices[1:] if d.class_name == "esd_nmos"]
    assert len(esd_devices) == 1, esd_devices
    nets = {t.name: t.parent_net.net_name for t in esd_devices[0].terminals}
    assert sorted(nets) == ["GND", "PAD"], nets
    assert nets["PAD"] != nets["GND"], f"PAD and GND shorted to {nets['PAD']}"
