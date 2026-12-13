"""gflvs LVS rules for the IHP SG13CMOS5L PDK, built from the SG13G2 rules.

Usage::

    import gflvs
    from ihp.sg13cmos5l.lvs.rules import DEFAULT_LVS_CONFIG

    ok, extracted, l2n, report = gflvs.run_lvs(
        netlist, lib, DEFAULT_LVS_CONFIG, topcell=component.name
    )

Same device templates as :mod:`ihp.sg13g2.lvs.rules`, minus the devices
SG13CMOS5L lacks (HBT, MIM, inductor), with the bondpad on TopMetal1 and the
SG13CMOS5L connectivity (TopVia1 on Metal4). The SG13G2 pnpMPA and svaricap
templates key on nBuLay, which SG13CMOS5L forbids, so they are off too.
"""

from __future__ import annotations

from typing import Any

from gfschema import DeviceTemplate

from ihp.sg13cmos5l import connectivity as pdk_connectivity
from ihp.sg13g2.lvs.rules import (
    DIODE_TEMPLATES,
    ESD_TEMPLATES,
    MOSFET_TEMPLATES,
    PASSTHROUGH_TEMPLATES,
    RESISTOR_TEMPLATES,
    L,
    build_lvs_config,
    connectivity,
    par,
    pin,
    tpl,
)
from ihp.sg13g2.tech import LAYER

__all__ = [
    "DEFAULT_LVS_CONFIG",
    "DEVICE_TEMPLATES",
    "LAYER_CONNECTIVITY",
    "PAD_TEMPLATES",
]


def layer_key(name: str) -> tuple[int, int]:
    """(layer, datatype) of a layer-map name."""
    layer: Any = getattr(LAYER, name)
    return (int(layer.layer), int(layer.datatype))


# Tracer connectivity: the PDK's own `connectivity` minus Activ (as SG13G2).
LAYER_CONNECTIVITY = connectivity(
    (layer_key(a), layer_key(via), layer_key(b))
    for a, via, b in pdk_connectivity
    if a != "Activdrawing"
)

# Bondpad: pad on TopMetal1 (-> PAD). The diameter extractor is SG13G2's.
PAD_TEMPLATES = [
    tpl(
        "bondpad",
        [pin("pad", L(LAYER.TopMetal1drawing) & L(LAYER.dfpaddrawing))],
        [par("diameter", L(LAYER.dfpaddrawing))],
    )
]

ENABLED_TEMPLATES: list[DeviceTemplate] = [
    *MOSFET_TEMPLATES,
    *RESISTOR_TEMPLATES,
    *ESD_TEMPLATES,
    *PAD_TEMPLATES,
    *DIODE_TEMPLATES,
]
DEVICE_TEMPLATES = ENABLED_TEMPLATES + PASSTHROUGH_TEMPLATES
DEFAULT_LVS_CONFIG = build_lvs_config(
    templates=ENABLED_TEMPLATES, layer_connectivity=LAYER_CONNECTIVITY
)
