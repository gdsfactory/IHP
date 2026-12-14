"""IHP PDK Technology definitions.

- LayerMap with IHP PDK layers
- LayerStack for 3D representation
- Cross-sections for routing
- Technology parameters
"""

import sys
from functools import partial
from typing import Any

import gdsfactory as gf
from gdsfactory import typings
from gdsfactory.component import Component
from gdsfactory.cross_section import (
    CrossSection,
    get_cross_sections,
    port_names_electrical,
    port_types_electrical,
    xsection,
)
from gdsfactory.technology import LayerStack
from gdsfactory.typings import LayerSpec
from pydantic import BaseModel

from ihp.sg13g2.config import PATH
from ihp.sg13g2.layer_stack import LAYER_STACK as LAYER_STACK
from ihp.sg13g2.layer_stack import get_layer_stack
from ihp.sg13g2.layers import LAYER as LAYER
from ihp.sg13g2.layers import LayerMapIHP as LayerMapIHP

nm = 1e-3
pin_length = 10 * nm
heater_width = 4


def add_labels_to_ports_optical(
    component: Component,
    label_layer: LayerSpec = LAYER.TEXTdrawing,
    port_type: str | None = "optical",
    **kwargs,
) -> Component:
    """Add labels to component ports.

    Args:
        component: to add labels.
        label_layer: layer spec for the label.
        port_type: to select ports.

    keyword Args:
        layer: select ports with GDS layer.
        prefix: select ports with prefix in port name.
        orientation: select ports with orientation in degrees.
        width: select ports with port width.
        layers_excluded: List of layers to exclude.
        port_type: select ports with port_type (optical, electrical, vertical_te).
        clockwise: if True, sort ports clockwise, False: counter-clockwise.
    """
    suffix = "o3_0" if len(component.ports) == 4 else "o2_0"
    ports = component.ports.filter(port_type=port_type, suffix=suffix, **kwargs)
    for port in ports:
        component.add_label(text=port.name, position=port.center, layer=label_layer)

    return component


margin = 0.5


def get_routing_stack() -> LayerStack:
    """Returns IHP PDK LayerStack with only metallization and GatPoly layers.

    Subset of get_layer_stack() for routing and interconnect visualization.
    """
    _routing_keys = {
        "poly": "GatPoly",
        "metal1": "Metal1",
        "metal2": "Metal2",
        "metal3": "Metal3",
        "metal4": "Metal4",
        "metal5": "Metal5",
        "topmetal1": "TopMetal1",
        "topmetal2": "TopMetal2",
    }
    full = get_layer_stack()
    return LayerStack(
        layers={
            _routing_keys[k]: v
            for k, v in full.layers.items()
            if k in _routing_keys.keys()
        }
    )


class TechIHP(BaseModel):
    """IHP PDK Technology parameters."""

    # Grid and precision
    grid: float = 0.005  # 5nm grid
    precision: float = 1e-9

    # Design rules - transistors
    nmos_min_width: float = 0.15
    nmos_min_length: float = 0.13
    pmos_min_width: float = 0.15
    pmos_min_length: float = 0.13

    # Design rules - contacts and vias
    cont_size: float = 0.16
    cont_spacing: float = 0.18
    cont_enc_active: float = 0.07
    cont_enc_poly: float = 0.07
    cont_enc_metal: float = 0.06
    cont_b1: float = 0.2
    cont_b1_nr: float = 4.0

    via1_size: float = 0.26
    via1_spacing: float = 0.36
    via1_enc_metal: float = 0.06

    # Design rules - metal
    metal1_width: float = 0.14
    metal1_spacing: float = 0.14
    metal2_width: float = 0.16
    metal2_spacing: float = 0.16
    metal3_width: float = 0.20
    metal3_spacing: float = 0.20
    metal4_width: float = 0.20
    metal4_spacing: float = 0.20
    metal5_width: float = 0.20
    metal5_spacing: float = 0.20
    topmetal1_width: float = 1.0
    topmetal1_spacing: float = 1.0
    topmetal2_width: float = 2.0
    topmetal2_spacing: float = 2.0

    # Design rules - resistors
    rsil_sheet_res: float = 7.0  # ohms/square
    rppd_sheet_res: float = 300.0  # ohms/square
    rhigh_sheet_res: float = 1350.0  # ohms/square

    # Design rules - capacitors
    mim_min_size: float = 0.5
    mim_cap_density: float = 1.5  # fF/um^2

    # Design rules - inductors
    inductor_min_width: float = 2.0
    inductor_min_spacing: float = 2.1
    inductor_min_diameter: float = 15.0

    # Design rules - FET layout
    epsilon: float = 0.001
    cont_gate_dist: float = 0.11  # Cnt_f
    gatpoly_activ_over: float = 0.18  # Gat_c
    gat_d: float = 0.07  # Gat_d
    psd_activ_over: float = 0.18  # pSD_c
    psd_activ_over_pwell: float = 0.03  # pSD_c1 (p+ tie in PWell)
    psd_gate_over_lv: float = 0.3  # pSD_i
    pSD_a: float = 0.31
    psd_gate_over_hv: float = 0.4  # pSD_i1
    nw_activ_over_lv: float = 0.31  # NW_c
    nw_activ_over_hv: float = 0.62  # NW_c1
    nw_tie_over: float = 0.24  # NW_e (NWell tie)
    nbulay_min_width: float = 1.0  # NBL_a
    tgo_activ: float = 0.27  # TGO_a
    tgo_gatpoly: float = 0.34  # TGO_c
    m1_over: float = 0.0  # M1_c
    m1_endcap: float = 0.05  # M1_c1

    # Design rules - RF layout (vias)
    via1_size_rf: float = 0.19  # V1_a
    via1_spacing_narrow: float = 0.22  # V1_b
    via1_spacing_wide: float = 0.29  # V1_b1
    via1_width_threshold: float = 1.52  # W threshold for via spacing switch
    via1_enc: float = 0.01  # V1_c
    via1_endcap: float = 0.05  # V1_c1

    # Design rules - RF layout (rings and spacings)
    rf_gate_ring_width: float = 0.3
    rf_guard_ring_width: float = 0.32
    rf_guard_ring_m1_width: float = 0.32
    rf_psd_ring_width: float = 0.38
    rf_sd_metal_width_over: float = 0.14  # metWidth = cont_size + this

    rf_active_gate_dist_x: float = 0.13  # dgatx (cnt_rows <= 2)
    rf_active_gate_dist_x_wide: float = 0.17  # dgatx (cnt_rows > 2)
    rf_active_gate_dist_y: float = 0.235  # dgaty
    rf_gate_guard_dist: float = 0.36  # dguard

    rf_channel_dist_base: float = 0.38  # dc scaling base
    rf_channel_dist_step: float = 0.03  # dc scaling step
    rf_endpiece_base: float = 0.345  # ec scaling base
    rf_endpiece_step: float = 0.065  # ec scaling step
    rf_short_wide_adjust: float = 0.005  # dce
    rf_short_wide_l_threshold: float = 0.14
    rf_short_wide_w_threshold: float = 1.0

    # Design rules - RF layout (contacts and offsets)
    rf_sd_margin_x: float = 0.05
    rf_sd_margin_y: float = 0.015
    rf_sd_metal_adjust: float = 0.02
    rf_sd_row_spacing: float = 0.13
    rf_gate_cont_offset: float = 0.02  # u_cont = u + this
    rf_gate_cont_margin_single: float = 0.075  # u when cnt_rows == 1
    rf_gate_cont_margin_multi: float = 0.36  # u when cnt_rows > 1

    rf_guard_cont_offset_h: float = 0.08
    rf_guard_cont_offset_v: float = 0.11

    rf_psd_pmos_inset_x: float = 0.5
    rf_psd_pmos_inset_y: float = 0.6

    rf_tgo_nmos: float = 0.35  # ThickGateOx extension (NMOS HV)
    rf_tgo_pmos: float = 0.31  # ThickGateOx extension (PMOS HV)
    rf_nw_pmos_hv: float = 0.35  # NWell extension (PMOS HV)
    rf_nw_pmos_lv: float = 0.31  # NWell extension (PMOS LV)

    rf_gate_pin_half_width: float = 0.1

    # --- Device sizing limits (from sg13g2_tech.json) ---

    # NMOS (LV)
    nmos_max_width: float = 10.0
    nmos_max_length: float = 10.0
    nmos_max_nf: int = 100

    # PMOS (LV)
    pmos_max_width: float = 10.0
    pmos_max_length: float = 10.0
    pmos_max_nf: int = 100

    # NMOS HV
    nmos_hv_min_width: float = 0.30
    nmos_hv_max_width: float = 10.0
    nmos_hv_min_length: float = 0.45
    nmos_hv_max_length: float = 10.0
    nmos_hv_max_nf: int = 100

    # PMOS HV
    pmos_hv_min_width: float = 0.30
    pmos_hv_max_width: float = 10.0
    pmos_hv_min_length: float = 0.40
    pmos_hv_max_length: float = 10.0
    pmos_hv_max_nf: int = 100

    # RF NMOS (LV)
    rfnmos_min_width: float = 0.15
    rfnmos_max_width: float = 10.0
    rfnmos_min_length: float = 0.13
    rfnmos_max_length: float = 10.0
    rfnmos_max_nf: int = 40

    # RF PMOS (LV)
    rfpmos_min_width: float = 0.15
    rfpmos_max_width: float = 10.0
    rfpmos_min_length: float = 0.13
    rfpmos_max_length: float = 10.0
    rfpmos_max_nf: int = 40

    # RF NMOS HV
    rfnmos_hv_min_width: float = 0.33
    rfnmos_hv_max_width: float = 10.0
    rfnmos_hv_min_length: float = 0.45
    rfnmos_hv_max_length: float = 10.0
    rfnmos_hv_max_nf: int = 40

    # RF PMOS HV
    rfpmos_hv_min_width: float = 0.39
    rfpmos_hv_max_width: float = 10.0
    rfpmos_hv_min_length: float = 0.40
    rfpmos_hv_max_length: float = 10.0
    rfpmos_hv_max_nf: int = 40

    # BJT NPN (npn13G2, npn13G2L, npn13G2V) - only Nx validated;
    # emitter dimensions are fixed-size in the JSON but variable in our cells.
    npn_min_nx: int = 1
    npn_max_nx: int = 10

    # BJT PNP (pnpMPA)
    pnp_min_length: float = 0.68
    pnp_max_length: float = 1000.0
    pnp_min_width: float = 0.30
    pnp_max_width: float = 2.0

    # Resistors
    rsil_min_width: float = 0.50
    rsil_max_width: float = 1000.0
    rsil_min_length: float = 0.50
    rsil_max_length: float = 1000.0

    rppd_min_width: float = 0.50
    rppd_max_width: float = 1000.0
    rppd_min_length: float = 0.50
    rppd_max_length: float = 1000.0

    rhigh_min_width: float = 0.50
    rhigh_max_width: float = 1000.0
    rhigh_min_length: float = 0.96
    rhigh_max_length: float = 1000.0

    # Capacitors
    cmim_min_size: float = 1.14
    cmim_max_size: float = 1000.0
    rfcmim_min_size: float = 1.14
    rfcmim_max_size: float = 1000.0

    # MIM capacitor model parameters (from sg13g2_tech.json)
    cmim_caspec: float = 1.5  # fF/um² — area-specific capacitance
    cmim_cpspec: float = 0.04  # fF/um  — perimeter-specific capacitance
    cmim_lwd: float = 0.01  # um     — line-width delta
    rfcmim_caspec: float = 1.5  # fF/um²
    rfcmim_cpspec: float = 0.04  # fF/um
    rfcmim_lwd: float = 0.01  # um

    # Taps
    ptap1_min_size: float = 0.78
    ptap1_max_size: float = 10_000_000.0
    ntap1_min_size: float = 0.78
    ntap1_max_size: float = 10_000.0

    # Antennas
    dantenna_min_width: float = 0.48
    dantenna_max_width: float = 1000.0
    dantenna_min_length: float = 0.48
    dantenna_max_length: float = 1000.0
    dantenna_dov: float = 0.02
    dpantenna_min_width: float = 0.48
    dpantenna_max_width: float = 1000.0
    dpantenna_min_length: float = 0.48
    dpantenna_max_length: float = 1000.0
    dpantenna_dov: float = 0.02

    # Sealring
    sealring_min_width: float = 150.0
    sealring_max_width: float = 25000.0
    sealring_min_height: float = 150.0
    sealring_max_height: float = 32000.0


TECH = TechIHP()
ROUTING_STACK = get_routing_stack()
LAYER_VIEWS = gf.technology.LayerViews(PATH.lyp_yaml)


def CbCapCalc(calc: str, c: float, length: float, width: float, cell: str) -> float:
    """Calculate MIM capacitor parameters (all dimensions in um, capacitance in fF).

    Args:
        calc: "C" (capacitance from l/w), "l" (length from C/w),
            "w" (width from C/l), "lw" (square dimension from C).
        c: Capacitance in fF (used when calc != "C").
        length: Length in um.
        width: Width in um.
        cell: Model name ("cmim" or "rfcmim").
    """
    from math import sqrt

    caspec = getattr(TECH, f"{cell}_caspec")  # fF/um²
    cpspec = getattr(TECH, f"{cell}_cpspec")  # fF/um
    lwd = getattr(TECH, f"{cell}_lwd")  # um

    if calc == "C":
        leff = length + lwd
        weff = width + lwd
        return leff * weff * caspec + 2.0 * (leff + weff) * cpspec
    elif calc == "l":
        weff = width + lwd
        return (c - 2.0 * weff * cpspec) / (caspec * weff + 2.0 * cpspec) - lwd
    elif calc == "w":
        leff = length + lwd
        return (c - 2.0 * leff * cpspec) / (caspec * leff + 2.0 * cpspec) - lwd
    elif calc == "lw":
        return (
            -2.0 * cpspec / caspec
            + sqrt(4.0 * cpspec**2 / caspec**2 + c / caspec)
            - lwd
        )
    return 0.0


############################
# Cross-sections functions
############################
cross_section = gf.cross_section.metal1


@xsection
def metal_routing(
    width: float = 1,
    layer: typings.LayerSpec = "M3",
    radius: float | None = None,
    port_names: typings.IOPorts = port_names_electrical,
    port_types: typings.IOPorts = port_types_electrical,
    **kwargs: Any,
) -> CrossSection:
    """Return Metal Strip cross_section."""
    radius = radius or width
    return cross_section(
        width=width,
        layer=layer,
        radius=radius,
        radius_min=None,
        port_names=port_names,
        port_types=port_types,
        **kwargs,
    )


# Metal routing cross-sections
metal1_routing = partial(
    metal_routing,
    layer=LAYER.Metal1drawing,
    width=TECH.metal1_width * 2,
    port_names=gf.cross_section.port_names_electrical,
    port_types=gf.cross_section.port_types_electrical,
    radius=None,
)

metal2_routing = partial(
    metal_routing,
    layer=LAYER.Metal2drawing,
    width=TECH.metal2_width * 2,
    port_names=gf.cross_section.port_names_electrical,
    port_types=gf.cross_section.port_types_electrical,
    radius=None,
)

metal3_routing = partial(
    metal_routing,
    layer=LAYER.Metal3drawing,
    width=TECH.metal3_width * 2,
    port_names=gf.cross_section.port_names_electrical,
    port_types=gf.cross_section.port_types_electrical,
    radius=None,
)

topmetal1_routing = partial(
    metal_routing,
    layer=LAYER.TopMetal1drawing,
    width=TECH.topmetal1_width,
    port_names=gf.cross_section.port_names_electrical,
    port_types=gf.cross_section.port_types_electrical,
    radius=None,
)

topmetal2_routing = partial(
    metal_routing,
    layer=LAYER.TopMetal2drawing,
    width=TECH.topmetal2_width,
    port_names=gf.cross_section.port_names_electrical,
    port_types=gf.cross_section.port_types_electrical,
    radius=None,
)

strip = topmetal2_routing
metal_routing = topmetal2_routing

cross_sections = get_cross_sections(sys.modules[__name__])

############################
# Routing functions
############################

route_bundle = partial(gf.routing.route_bundle, cross_section="strip")
route_bundle_metal = partial(
    route_bundle,
    straight="straight_metal",
    bend="bend_metal",
    taper=None,
    cross_section="metal_routing",
    port_type="electrical",
)
route_bundle_metal_corner = partial(
    route_bundle,
    straight="straight_metal",
    bend="wire_corner",
    taper=None,
    cross_section="metal_routing",
    port_type="electrical",
)


routing_strategies = dict(
    route_bundle=route_bundle,
    route_bundle_metal=route_bundle_metal,
    route_bundle_metal_corner=route_bundle_metal_corner,
)


def __getattr__(name: str) -> object:
    if name == "techParams":
        from cni.tech import Tech as _CNITech

        return _CNITech.get("SG13_dev").getTechParams()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":
    LAYER_VIEWS.to_lyp(PATH.lyp)
