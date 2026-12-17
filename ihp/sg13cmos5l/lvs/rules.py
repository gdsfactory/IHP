"""gflvs LVS rules for the IHP SG13CMOS5L PDK, built from the SG13G2 rules.

Usage::

    import gflvs
    from ihp.sg13cmos5l.lvs.rules import DEFAULT_LVS_CONFIG

    ok, extracted, l2n, report = gflvs.run_lvs(
        netlist, lib, DEFAULT_LVS_CONFIG, topcell=component.name
    )

``DEFAULT_LVS_CONFIG`` numbers the nets; ``PIN_NAMED_LVS_CONFIG`` names them from the top cell's labelled metal
pins, and then needs every top-level pin polygon labelled (``label_ports``); see :mod:`ihp.sg13g2.lvs.rules`
for when to use which.

The SG13G2 template builders on the SG13CMOS5L stack: connectivity Metal1..Metal4, TopVia1, TopMetal1; the
bondpad on TopMetal1; cmomi/cmomf combs on Metal4 (their default top metal). Without
nBuLay, the pnpMPA emitter and base are keyed on NWell alone and the svaricap channel on NWell & ThickGateOx, as
in the vendored deck (``bjt_derivations.lvs``, ``cap_svaricap_cmos5l.lvs``).
"""

from __future__ import annotations

from gfschema import DeviceTemplate

from ihp.sg13cmos5l import connectivity as pdk_connectivity
from ihp.sg13g2.lvs.rules import (
    ANTENNA_TEMPLATES,
    ESD_TEMPLATES,
    HBT_TEMPLATES,
    INDUCTOR_TEMPLATES,
    ISOLBOX_TEMPLATES,
    MIM_TEMPLATES,
    MOSFET_TEMPLATES,
    PASSTHROUGH_TEMPLATES,
    RESISTOR_TEMPLATES,
    SCHOTTKY_TEMPLATES,
    Activ,
    Metal4,
    NWell,
    ThickGateOx,
    TopMetal1,
    bondpad_templates,
    build_lvs_config,
    label_ports,
    mom_templates,
    nwell_ngate,
    pnp_emitter,
    pnp_template,
    svaricap_template,
    tracer_connectivity,
)

__all__ = [
    "DEFAULT_LVS_CONFIG",
    "DEVICE_TEMPLATES",
    "LAYER_CONNECTIVITY",
    "PAD_TEMPLATES",
    "PIN_NAMED_LVS_CONFIG",
    "label_ports",
]

# SG13CMOS5L lacks these SG13G2 devices: their template groups stay off.
ENABLE_HBT_TEMPLATES = False  # npn13G2/L/V
ENABLE_MIM_TEMPLATES = False  # cmim, rfcmim
ENABLE_INDUCTOR_TEMPLATES = False  # inductor2/3
ENABLE_SCHOTTKY_TEMPLATES = False  # schottky_nbl1 and isolbox (both need nBuLay)

# the pnpMPA/svaricap parameter extractors are SG13G2's: PARAMETER_EXTRACTORS is keyed by template name
LAYER_CONNECTIVITY = tracer_connectivity(pdk_connectivity)

PAD_TEMPLATES = bondpad_templates(TopMetal1)
PNP_TEMPLATES = [pnp_template(pnp_emitter(NWell), Activ & NWell)]
VARACTOR_TEMPLATES = [svaricap_template(nwell_ngate & ThickGateOx)]
MOM_TEMPLATES = mom_templates(Metal4)

ENABLED_TEMPLATES: list[DeviceTemplate] = [
    *MOSFET_TEMPLATES,
    *(HBT_TEMPLATES if ENABLE_HBT_TEMPLATES else []),
    *PNP_TEMPLATES,
    *RESISTOR_TEMPLATES,
    *(MIM_TEMPLATES if ENABLE_MIM_TEMPLATES else []),
    *MOM_TEMPLATES,
    *VARACTOR_TEMPLATES,
    *ESD_TEMPLATES,
    *(INDUCTOR_TEMPLATES if ENABLE_INDUCTOR_TEMPLATES else []),
    *PAD_TEMPLATES,
    *ANTENNA_TEMPLATES,
    *(SCHOTTKY_TEMPLATES + ISOLBOX_TEMPLATES if ENABLE_SCHOTTKY_TEMPLATES else []),
]
DEVICE_TEMPLATES = ENABLED_TEMPLATES + PASSTHROUGH_TEMPLATES
DEFAULT_LVS_CONFIG = build_lvs_config(
    templates=ENABLED_TEMPLATES, layer_connectivity=LAYER_CONNECTIVITY
)
PIN_NAMED_LVS_CONFIG = build_lvs_config(
    templates=ENABLED_TEMPLATES,
    layer_connectivity=LAYER_CONNECTIVITY,
    name_nets_from_pins=True,
)
