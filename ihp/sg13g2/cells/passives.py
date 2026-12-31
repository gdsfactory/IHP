"""Passive components (varicaps, ESD, taps, seal rings) for IHP PDK."""

from typing import Literal

import gdsfactory as gf
from gdsfactory import Component
from gdsfactory.add_pins import add_electrical_pins
from gdsfactory.typings import LayerSpec
from kfactory.schematic import DSchematic

from ihp.common.circulax import with_circulax_models
from ihp.sg13g2 import tech
from ihp.sg13g2.cells.antennas import (
    DrawContArray,
    GridFix,
    add_box,
    add_device_guard_ring,
    add_guard_ring,
    add_metal1_port,
)
from ihp.sg13g2.cells.geometry import add_polygon, metal_cont

_XS = "metal1_routing"


def svaricap_schematic(
    width: float = 3.74,
    length: float = 0.3,
    nf: int = 1,
    guardRingType: Literal["none", "nwell"] = "none",
    guardRingDistance: float = 1.0,
) -> DSchematic:
    s = DSchematic()
    s.info["symbol"] = "varicap"
    s.info["ports"] = [
        {"name": "BN", "side": "top", "type": "electric"},
        {"name": "G2", "side": "bottom", "type": "electric"},
        {"name": "G1", "side": "left", "type": "electric"},
        {"name": "W", "side": "right", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "sg13_hv_svaricap",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerMOShv.lib",
            "sections": ["mos_tt", "mos_ss", "mos_ff", "mos_sf", "mos_fs"],
            "port_order": ["G1", "W", "G2", "BN"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "Nx": "nf"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "sg13_hv_svaricap",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerMOShv.lib",
            "sections": ["mos_tt", "mos_ss", "mos_ff", "mos_sf", "mos_fs"],
            "port_order": ["G1", "W", "G2", "BN"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "Nx": "nf"},
        },
    ]
    s.info["models"] = with_circulax_models(s.info["models"])
    s.create_port(name="G1", cross_section=_XS, x=-1, y=0, orientation=180)
    s.create_port(name="W", cross_section=_XS, x=1, y=0, orientation=0)
    s.create_port(name="G2", cross_section=_XS, x=0, y=-1, orientation=270)
    s.create_port(name="BN", cross_section=_XS, x=0, y=1, orientation=90)
    return s


def add_svaricap(
    c: Component, width: float, length: float, nf: int, nbulay: bool = True
) -> None:
    """Draw the upstream ``SVaricap`` device (without guard ring) into ``c``.

    ``nbulay=False`` is the SG13CMOS5L PyCell, whose process has no nBuLay:
    a ThickGateOx box over the whole device marks it instead.
    """
    l, w, nx = length, width, nf  # noqa: E741
    gate_o_activ = 0.35
    cont_w, cont_s = 0.16, 0.18
    met_w = cont_w + 2 * 0.05
    if w == 3.74:
        gate_o_nwell, gate_o_nbulay = 0.11, 0.35
    else:
        gate_o_nwell, gate_o_nbulay = -0.145, 0.1
    x1, gate_s = 0.73, 0.25
    step = (gate_s + l) * 2
    y1 = 0.39 + gate_s
    xr = x1 - gate_s + nx * step  # right end of the gate bars
    if nbulay:
        add_box(
            c,
            "ThickGateOxdrawing",
            -0.1,
            -0.79,
            x1 - gate_s + nx * step + 0.67,
            y1 + w + 0.5 + 0.68,
        )

    span = 2 * nx * l + (2 * nx - 1) * gate_s
    nr_psd = round((span - 0.24) / 10 + 0.5)
    if nr_psd > 1:
        x_psd = GridFix((span - (nr_psd - 1) * 10) / 2 + 0.61)
        if x_psd < x1 + GridFix((2 * l + gate_s - 0.24) / 2):
            nr_psd -= 1
            x_psd = GridFix((span - (nr_psd - 1) * 10) / 2 + 0.61)
    else:
        x_psd = x1 + GridFix((span - 0.24) / 2)

    def bar(x_a, y_a, x_b, y_b, width=met_w):
        metal_cont(
            c,
            x_a,
            y_a,
            x_b,
            y_b,
            "Metal1drawing",
            "Contdrawing",
            width,
            cont_w,
            cont_w,
            0.05,
            cont_s,
        )

    for i in range(nx):
        dx = i * step
        add_box(c, "GatPolydrawing", x1 + dx, y1, x1 + l + dx, y1 + w)
        add_box(
            c,
            "GatPolydrawing",
            x1 + l + gate_s + dx,
            y1 - gate_s,
            x1 - gate_s + (i + 1) * step,
            y1 - gate_s + w,
        )
        xa = GridFix(x1 + l / 2) + dx
        bar(xa, y1 + 0.08, xa, y1 + w - 0.01)
        xb = x1 - gate_s - GridFix(l / 2) + (i + 1) * step
        bar(xb, y1 - gate_s + 0.01, xb, y1 - gate_s + w - 0.08)
        add_box(
            c,
            "Metal1drawing",
            x1 + GridFix((l - met_w) / 2) + dx,
            y1 + w - 0.01,
            x1 + GridFix((l + met_w) / 2) + dx,
            y1 + w + 0.12,
        )
        xb = x1 - gate_s + (i + 1) * step
        add_box(
            c,
            "Metal1drawing",
            xb - GridFix((l + met_w) / 2),
            y1 - gate_s + 0.01,
            xb - GridFix((l - met_w) / 2),
            y1 - gate_s - 0.12,
        )

    for i in range(int(nr_psd)):
        x = x_psd + i * 10
        top, bot = y1 + w + 0.5 - gate_o_activ, y1 - gate_s - 0.5 + gate_o_activ
        add_box(c, "Activdrawing", x, top, x + 0.24, top + 0.76)
        add_box(c, "Activdrawing", x, bot, x + 0.24, bot - 0.76)
        add_box(c, "pSDdrawing", x - 0.1, top + 0.1, x + 0.34, top + 0.1 + 0.76)
        add_box(c, "pSDdrawing", x - 0.1, bot - 0.1, x + 0.34, bot - 0.1 - 0.76)

    add_box(c, "GatPolydrawing", x1, y1 + w, xr, y1 + w + 0.5)
    add_box(c, "GatPolydrawing", x1, y1 - gate_s, xr, y1 - gate_s - 0.5)
    bar(x1 + 0.02, y1 - gate_s - 0.25, xr - 0.02, y1 - gate_s - 0.25)
    bar(x1 + 0.02, y1 + w + 0.25, xr - 0.02, y1 + w + 0.25)
    bar(
        x1 - 0.34,
        y1 + (w - gate_s) / 2 - 0.48,
        x1 - 0.34,
        y1 + (w - gate_s) / 2 + 0.48,
        cont_w + 2 * 0.02,
    )
    add_metal1_port(
        c, "G1", x1 + 0.02, y1 - gate_s - 0.38, xr - 0.02, y1 - gate_s - 0.12
    )
    add_metal1_port(c, "G2", x1 + 0.02, y1 + w + 0.12, xr - 0.02, y1 + w + 0.38)
    ym = y1 + GridFix((w - gate_s) / 2)
    add_metal1_port(c, "W", x1 - 0.44, ym - 0.47, x1 - 0.24, ym + 0.47)

    add_box(
        c,
        "Activdrawing",
        x1 - 0.49,
        y1 - gate_s - 0.5 + gate_o_activ,
        xr + 0.33,
        y1 + w + 0.5 - gate_o_activ,
    )
    add_box(
        c,
        "NWelldrawing",
        x1 - 0.73,
        y1 - gate_s - 0.5 + gate_o_nwell,
        xr + 0.57,
        y1 + w + 0.5 - gate_o_nwell,
    )
    if nbulay:
        add_box(
            c,
            "nBuLaydrawing",
            x1 - 0.49,
            y1 - gate_s - 0.5 + gate_o_nbulay,
            xr + 0.33,
            y1 + w + 0.5 - gate_o_nbulay,
        )
        label_y = y1 - gate_s - 0.5 + gate_o_nbulay + gate_o_activ
    else:
        # ThickGateOx marks the device instead (TGO.a: 0.27 over every Activ,
        # including the 0.76 tie taps above and below).
        o = 0.27
        add_box(
            c,
            "ThickGateOxdrawing",
            x1 - 0.49 - o,
            y1 - gate_s - 0.5 + gate_o_activ - 0.76 - o,
            xr + 0.33 + o,
            y1 + w + 0.5 - gate_o_activ + 0.76 + o,
        )
        label_y = y1 - gate_s - 0.5 + gate_o_activ
    c.add_label("SVaricap", position=(x1 - 0.49, label_y), layer="TEXTdrawing")


@gf.cell(schematic_function=svaricap_schematic, tags=["IHP", "varicap", "hv"])
def svaricap(
    width: float = 3.74,
    length: float = 0.3,
    nf: int = 1,
    guardRingType: Literal["none", "nwell"] = "none",
    guardRingDistance: float = 1.0,
) -> Component:
    """Upstream ``SVaricap`` PCell: HV MOS varicap (``sg13_hv_svaricap``).

    ``nf`` columns of two interleaved gate fingers on nBuLay/NWell under
    ThickGateOx, with the pSD tie taps above and below.

    Args:
        width: finger width in um (upstream choices 3.74 or 9.74).
        length: finger length in um (upstream choices 0.3 or 0.8).
        nf: number of columns (upstream ``Nx``), 1..10.
        guardRingType: ``"none"`` or ``"nwell"`` guard ring.
        guardRingDistance: guard ring distance from the device in um (>= 0.6).

    Note:
        Ports ``G1`` (bottom gate bar), ``G2`` (top gate bar) and ``W`` (well
        contact, left) on Metal1, as upstream's pins. The bulk ``BN`` is the
        substrate and has no port; with ``guardRingType="nwell"`` the guard
        ring tie is port ``TIE``.
    """
    if not 1 <= nf <= 10:
        raise ValueError(f"svaricap nf={nf} out of range [1, 10]")
    c = Component()
    add_svaricap(c, width, length, nf)
    add_device_guard_ring(c, guardRingType, guardRingDistance, "TIE")

    c.info["model"] = "sg13_hv_svaricap"
    c.info["width"] = width
    c.info["length"] = length
    c.info["nf"] = nf
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


def esd_nmos_schematic(
    width: float = 50.0,
    length: float = 0.5,
    nf: int = 10,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "VDD", "side": "top", "type": "electric"},
        {"name": "VSS", "side": "bottom", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "nmoscl_2",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerMOSlv.lib",
            "sections": ["mos_tt", "mos_ss", "mos_ff", "mos_sf", "mos_fs"],
            "port_order": ["VDD", "VSS"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "ng": "nf"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "nmoscl_2",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerMOSlv.lib",
            "sections": ["mos_tt", "mos_ss", "mos_ff", "mos_sf", "mos_fs"],
            "port_order": ["VDD", "VSS"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "ng": "nf"},
        },
    ]
    s.info["models"] = with_circulax_models(s.info["models"])
    s.create_port(name="VDD", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name="VSS", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


@gf.cell(schematic_function=esd_nmos_schematic, tags=["IHP", "esd", "lv"])
def esd_nmos(
    width: float = 50.0,
    length: float = 0.5,
    nf: int = 10,
    model: str = "nmoscl_2",
    layer_pwell: LayerSpec = "PWelldrawing",
    layer_activ: LayerSpec = "Activdrawing",
    layer_gatpoly: LayerSpec = "GatPolydrawing",
    layer_nsd: LayerSpec = "nSDdrawing",
    layer_cont: LayerSpec = "Contdrawing",
    layer_metal1: LayerSpec = "Metal1drawing",
    layer_metal1_pin: LayerSpec = "Metal1pin",
    layer_metal2: LayerSpec = "Metal2drawing",
    layer_metal2_pin: LayerSpec = "Metal2pin",
    layer_esd: LayerSpec = "Recogesd",
) -> Component:
    """Create an ESD protection NMOS device.

    Args:
        width: Total width of the ESD device in micrometers.
        length: Gate length in micrometers.
        nf: Number of fingers.
        model: Device model name.
        layer_pwell: P-well layer.
        layer_activ: Active region layer.
        layer_gatpoly: Gate polysilicon layer.
        layer_nsd: N+ source/drain doping layer.
        layer_cont: Contact layer.
        layer_metal1: Metal1 layer.
        layer_metal2: Metal2 layer.
        layer_esd: ESD marker layer.

    Returns:
        Component with ESD NMOS layout.
    """
    c = Component()

    # Design rules for ESD devices
    gate_width = width / nf
    gate_length = length
    gate_ext = 0.18
    active_ext = 0.3  # Larger for ESD
    cont_size = 0.16
    cont_spacing = 0.18
    cont_enc = 0.07
    metal_enc = 0.06
    pwell_enc = 0.5

    # Grid snap
    grid = 0.005
    gate_width = round(gate_width / grid) * grid
    gate_length = round(gate_length / grid) * grid

    # P-Well for ESD NMOS
    pwell = gf.components.rectangle(
        size=(
            (gate_length + 2 * active_ext) * nf + pwell_enc * 2,
            gate_width + 2 * gate_ext + pwell_enc * 2,
        ),
        layer=layer_pwell,
        centered=True,
    )
    c.add_ref(pwell)

    # Create multi-finger ESD structure
    finger_pitch = gate_length + 2 * active_ext + 0.5
    n_cont_y = max(1, int((gate_width - cont_size) / cont_spacing) + 1)
    y_bot_cont = -gate_width / 2 + cont_enc
    y_top_cont = y_bot_cont + (n_cont_y - 1) * cont_spacing + cont_size

    bus_width = nf * finger_pitch
    source_rail_height = 1.0
    source_rail_top = -gate_width / 2 - 0.25
    source_rail_bottom = source_rail_top - source_rail_height
    drain_bus_bottom = gate_width / 2 + 1.0
    drain_bus_height = 1.0
    m1_finger_width = cont_size + 2 * metal_enc

    for i in range(nf):
        x_offset = (i - nf / 2 + 0.5) * finger_pitch

        # Gate poly
        gate = gf.components.rectangle(
            size=(gate_length, gate_width + 2 * gate_ext),
            layer=layer_gatpoly,
        )
        gate_ref = c.add_ref(gate)
        gate_ref.move((x_offset - gate_length / 2, -gate_width / 2 - gate_ext))

        # Active region
        active = gf.components.rectangle(
            size=(gate_length + 2 * active_ext, gate_width),
            layer=layer_activ,
        )
        active_ref = c.add_ref(active)
        active_ref.move((x_offset - gate_length / 2 - active_ext, -gate_width / 2))

        # N+ implant
        nsd = gf.components.rectangle(
            size=(gate_length + 2 * active_ext, gate_width),
            layer=layer_nsd,
        )
        nsd_ref = c.add_ref(nsd)
        nsd_ref.move((x_offset - gate_length / 2 - active_ext, -gate_width / 2))

        # Source/Drain contacts
        x_s = x_offset - gate_length / 2 - active_ext + cont_enc
        x_d = x_offset + gate_length / 2 + cont_enc

        for j in range(n_cont_y):
            y_pos = y_bot_cont + j * cont_spacing

            # Source contact
            cont_s = gf.components.rectangle(
                size=(cont_size, cont_size),
                layer=layer_cont,
            )
            cont_s_ref = c.add_ref(cont_s)
            cont_s_ref.move((x_s, y_pos))

            # Drain contact
            cont_d = gf.components.rectangle(
                size=(cont_size, cont_size),
                layer=layer_cont,
            )
            cont_d_ref = c.add_ref(cont_d)
            cont_d_ref.move((x_d, y_pos))

        # Source Metal1 finger (connects source contacts to bottom ground rail)
        src_m1 = gf.components.rectangle(
            size=(m1_finger_width, (y_top_cont + metal_enc) - source_rail_top),
            layer=layer_metal1,
        )
        src_m1_ref = c.add_ref(src_m1)
        src_m1_ref.move((x_s - metal_enc, source_rail_top))

        # Drain Metal1 finger (connects drain contacts to top drain rail)
        drn_m1 = gf.components.rectangle(
            size=(m1_finger_width, drain_bus_bottom - (y_bot_cont - metal_enc)),
            layer=layer_metal1,
        )
        drn_m1_ref = c.add_ref(drn_m1)
        drn_m1_ref.move((x_d - metal_enc, y_bot_cont - metal_enc))

    # Metal bus connections
    # Source bus (connected to ground)
    source_bus = gf.components.rectangle(
        size=(bus_width, source_rail_height),
        layer=layer_metal1,
    )
    source_bus_ref = c.add_ref(source_bus)
    source_bus_ref.move((-bus_width / 2, source_rail_bottom))

    # Drain Metal1 bus (under Metal2 PAD bus)
    drain_m1_bus = gf.components.rectangle(
        size=(bus_width, drain_bus_height),
        layer=layer_metal1,
    )
    drain_m1_bus_ref = c.add_ref(drain_m1_bus)
    drain_m1_bus_ref.move((-bus_width / 2, drain_bus_bottom))

    # Drain Metal2 bus (connected to I/O pad)
    drain_bus = gf.components.rectangle(
        size=(bus_width, drain_bus_height),
        layer=layer_metal2,
    )
    drain_bus_ref = c.add_ref(drain_bus)
    drain_bus_ref.move((-bus_width / 2, drain_bus_bottom))

    # Via1 array connecting drain Metal1 bus to Metal2 PAD bus
    via1_size = 0.19
    via1_pitch = 0.48
    via1_enc = 0.1
    n_via_x = max(1, int((bus_width - 2 * via1_enc - via1_size) / via1_pitch) + 1)
    via_span = (n_via_x - 1) * via1_pitch + via1_size
    via_x0 = -via_span / 2
    via_y = drain_bus_bottom + (drain_bus_height - via1_size) / 2
    for k in range(n_via_x):
        via1 = gf.components.rectangle(
            size=(via1_size, via1_size),
            layer="Via1drawing",
        )
        via1_ref = c.add_ref(via1)
        via1_ref.move((via_x0 + k * via1_pitch, via_y))

    # Gate bus (can be tied to source or left floating)
    gate_bus = gf.components.rectangle(
        size=(bus_width, 0.5),
        layer=layer_gatpoly,
    )
    gate_bus_ref = c.add_ref(gate_bus)
    gate_bus_ref.move((-bus_width / 2, -gate_width / 2 - gate_ext - 0.5))

    # ESD marker
    esd_mark = gf.components.rectangle(
        size=(bus_width + 1.0, gate_width + 3.0),
        layer=layer_esd,
        centered=True,
    )
    c.add_ref(esd_mark)

    # Device model text on TEXTdrawing (63/0) for LVS deck recognition
    c.add_label(model, position=(0, 0), layer="TEXTdrawing")

    # Add ports
    c.add_port(
        name="PAD",
        center=(0, drain_bus_bottom + drain_bus_height / 2),
        width=bus_width,
        orientation=90,
        layer=layer_metal2_pin,
        port_type="electrical",
    )

    c.add_port(
        name="GND",
        center=(0, source_rail_bottom + source_rail_height / 2),
        width=bus_width,
        orientation=270,
        layer=layer_metal1_pin,
        port_type="electrical",
    )

    add_electrical_pins(c, port_pin_mapping={"PAD": ["PAD"], "GND": ["GND"]})
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


def tap_metal1(
    c: Component,
    width: float,
    length: float,
    layer_cont: LayerSpec,
    layer_metal1: LayerSpec,
    layer_metal1_pin: LayerSpec,
) -> None:
    """Draw the tap contact array, its Metal1 (+ Metal1pin) and the ``TIE`` port (the upstream PyCell pin)."""
    x1, y1, x2, y2 = DrawContArray(
        c,
        layer_cont,
        0,
        0,
        width,
        length,
        tech.TECH.cont_size,
        tech.TECH.cont_spacing,
        tech.TECH.cont_enc_active,
    )
    endcap = tech.TECH.m1_endcap
    add_box(c, layer_metal1, x1, y1 - endcap, x2, y2 + endcap)
    add_box(c, layer_metal1_pin, x1, y1 - endcap, x2, y2 + endcap)
    c.add_port(
        name="TIE",
        center=((x1 + x2) / 2, (y1 + y2) / 2),
        width=round((x2 - x1) / 2, 3) * 2,
        orientation=90,
        layer=layer_metal1_pin,
        port_type="electrical",
    )


def ptap1_schematic(
    width: float = 1.0,
    length: float = 1.0,
) -> DSchematic:
    s = DSchematic()
    s.info["symbol"] = "tap"
    s.info["ports"] = [
        {"name": "TIE", "side": "top", "type": "electric"},
        {"name": "SUB", "side": "bottom", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "ptap1",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerRES.lib",
            "sections": ["res_typ", "res_bcs", "res_wcs"],
            "port_order": ["TIE", "SUB"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "ptap1",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerRES.lib",
            "sections": ["res_typ", "res_bcs", "res_wcs"],
            "port_order": ["TIE", "SUB"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
    ]
    s.info["models"] = with_circulax_models(s.info["models"])
    s.create_port(name="TIE", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name="SUB", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


@gf.cell(schematic_function=ptap1_schematic, tags=["IHP", "tap", "p-type"])
def ptap1(
    width: float = 1.0,
    length: float = 1.0,
    layer_activ: LayerSpec = "Activdrawing",
    layer_psd: LayerSpec = "pSDdrawing",
    layer_cont: LayerSpec = "Contdrawing",
    layer_metal1: LayerSpec = "Metal1drawing",
    layer_metal1_pin: LayerSpec = "Metal1pin",
    layer_substrate: LayerSpec = "Substratedrawing",
) -> Component:
    """Create a P+ substrate tap (upstream ``ptap1`` PyCell geometry).

    The tap's lower-left Activ corner is at the origin; the contact array
    is sized automatically to fill the Activ.

    Args:
        width: Width (x) of the tap Activ in micrometers.
        length: Length (y) of the tap Activ in micrometers.
        layer_activ: Active region layer.
        layer_psd: P+ source/drain doping layer.
        layer_cont: Contact layer.
        layer_metal1: Metal1 layer.
        layer_metal1_pin: Metal1 pin layer.
        layer_substrate: Substrate marker layer.

    Returns:
        Component with P+ tap layout.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < tech.TECH.ptap1_min_size or width > tech.TECH.ptap1_max_size:
        raise ValueError(
            f"ptap1 width={width} out of range [{tech.TECH.ptap1_min_size}, {tech.TECH.ptap1_max_size}]"
        )
    if length < tech.TECH.ptap1_min_size or length > tech.TECH.ptap1_max_size:
        raise ValueError(
            f"ptap1 length={length} out of range [{tech.TECH.ptap1_min_size}, {tech.TECH.ptap1_max_size}]"
        )

    c = Component()
    tap_metal1(c, width, length, layer_cont, layer_metal1, layer_metal1_pin)
    add_box(c, layer_activ, 0, 0, width, length)
    o = tech.TECH.psd_activ_over_pwell
    add_box(c, layer_psd, -o, -o, width + o, length + o)
    add_box(c, layer_substrate, 0, 0, width, length)

    c.info["type"] = "ptap"
    c.info["width"] = width
    c.info["length"] = length
    add_electrical_pins(c, port_pin_mapping={"TIE": ["TIE"]})
    return c


def ntap1_schematic(
    width: float = 1.0,
    length: float = 1.0,
) -> DSchematic:
    s = DSchematic()
    s.info["symbol"] = "tap"
    s.info["ports"] = [
        {"name": "TIE", "side": "top", "type": "electric"},
        {"name": "WELL", "side": "bottom", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "ntap1",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerRES.lib",
            "sections": ["res_typ", "res_bcs", "res_wcs"],
            "port_order": ["TIE", "WELL"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "ntap1",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerRES.lib",
            "sections": ["res_typ", "res_bcs", "res_wcs"],
            "port_order": ["TIE", "WELL"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
    ]
    s.info["models"] = with_circulax_models(s.info["models"])
    s.create_port(name="TIE", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name="WELL", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


@gf.cell(schematic_function=ntap1_schematic, tags=["IHP", "tap", "n-type"])
def ntap1(
    width: float = 1.0,
    length: float = 1.0,
    layer_nwell: LayerSpec = "NWelldrawing",
    layer_nbulay: LayerSpec = "nBuLaydrawing",
    layer_activ: LayerSpec = "Activdrawing",
    layer_cont: LayerSpec = "Contdrawing",
    layer_metal1: LayerSpec = "Metal1drawing",
    layer_metal1_pin: LayerSpec = "Metal1pin",
) -> Component:
    """Create an N+ NWell tap (upstream ``ntap1`` PyCell geometry).

    The tap's lower-left Activ corner is at the origin; the contact array
    is sized automatically to fill the Activ.

    Args:
        width: Width (x) of the tap Activ in micrometers.
        length: Length (y) of the tap Activ in micrometers.
        layer_nwell: N-well layer.
        layer_nbulay: N buried layer.
        layer_activ: Active region layer.
        layer_cont: Contact layer.
        layer_metal1: Metal1 layer.
        layer_metal1_pin: Metal1 pin layer.

    Returns:
        Component with N+ tap layout.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < tech.TECH.ntap1_min_size or width > tech.TECH.ntap1_max_size:
        raise ValueError(
            f"ntap1 width={width} out of range [{tech.TECH.ntap1_min_size}, {tech.TECH.ntap1_max_size}]"
        )
    if length < tech.TECH.ntap1_min_size or length > tech.TECH.ntap1_max_size:
        raise ValueError(
            f"ntap1 length={length} out of range [{tech.TECH.ntap1_min_size}, {tech.TECH.ntap1_max_size}]"
        )

    c = Component()
    tap_metal1(c, width, length, layer_cont, layer_metal1, layer_metal1_pin)
    add_box(c, layer_activ, 0, 0, width, length)
    o = tech.TECH.nw_tie_over
    add_box(c, layer_nwell, -o, -o, width + o, length + o)
    add_box(c, layer_nbulay, -o, -o, width + o, length + o)

    c.info["type"] = "ntap"
    c.info["width"] = width
    c.info["length"] = length
    add_electrical_pins(c, port_pin_mapping={"TIE": ["TIE"]})
    return c


SEALRING_LAYERS = (
    "Activ",
    "pSD",
    "EdgeSeal",
    "Metal1",
    "Metal2",
    "Metal3",
    "Metal4",
    "Metal5",
    "TopMetal1",
    "TopMetal2",
)
# Cut layer -> cut width (Cnt_a, Vn_a, TV1_a, TV2_a)
SEALRING_CUTS = {
    "Cont": 0.16,
    "Via1": 0.19,
    "Via2": 0.19,
    "Via3": 0.19,
    "Via4": 0.19,
    "TopVia1": 0.42,
    "TopVia2": 0.9,
}


@gf.cell(tags=["IHP", "sealring"])
def sealring(
    width: float = 400.0,
    height: float = 400.0,
    edge_box: float = 25.0,
) -> Component:
    """Upstream ``sealring`` PCell: the complete chip seal ring.

    Stepped corners and straight sides on Passiv, Activ, pSD, EdgeSeal,
    Metal1..TopMetal2 and every cut layer, plus the EdgeSeal boundary box.
    The origin is the lower-left corner of the boundary box.

    Args:
        width: chip size along X in um (upstream ``l``), without ``edge_box``.
        height: chip size along Y in um (upstream ``w``), without ``edge_box``.
        edge_box: margin between the EdgeSeal boundary and the ring in um.

    Raises:
        ValueError: If width or height is outside allowed range.
    """
    t = tech.TECH
    if width < t.sealring_min_width or width > t.sealring_max_width:
        raise ValueError(
            f"sealring width={width} out of range [{t.sealring_min_width}, {t.sealring_max_width}]"
        )
    if height < t.sealring_min_height or height > t.sealring_max_height:
        raise ValueError(
            f"sealring height={height} out of range [{t.sealring_min_height}, {t.sealring_max_height}]"
        )

    eb = edge_box
    w = height + 2 * eb  # upstream w: Y extent
    l = width + 2 * eb  # noqa: E741  upstream l: X extent
    mw = 4.2  # maxMetalWidth = corner_width
    ml = mw * 2  # maxMetalLength = corner_length
    steps = 4
    metal_offset = 3 + mw + eb
    via_offset = 5.1 + mw + eb
    corner_end = 28.2 + eb
    corner_startx = mw * (steps + 1)
    metal_startx = corner_startx + metal_offset

    def corner(sx: float, sy: float, offset: float) -> list[gf.kdb.DBox]:
        """Upstream ``generateCorner``: the staircase from the corner."""
        boxes = [
            gf.kdb.DBox(
                sx - mw * (n + 1),
                sy + offset + (ml - mw) * n,
                sx - mw * n,
                sy + ml + offset + (ml - mw) * n,
            )
            for n in range(steps)
        ]
        boxes.append(
            gf.kdb.DBox(
                sx - mw * (steps + 1),
                sy + offset + (ml - mw) * steps,
                sx - mw * steps,
                corner_end,
            )
        )
        return boxes

    group: dict[str, list[gf.kdb.DBox]] = {
        "Passiv": [
            gf.kdb.DBox(corner_startx + eb, eb, corner_end + eb, mw + eb),
            *corner(corner_startx + eb, eb, 0),
        ]
    }
    for layer in SEALRING_LAYERS:
        group[layer] = corner(metal_startx, 0, metal_offset)
    via_startx = metal_startx - mw / 2 - 0.1
    for layer, vw in SEALRING_CUTS.items():
        first = gf.kdb.DBox(via_startx, via_offset, via_startx + vw, via_offset + mw)
        boxes = [first]
        for n in range(1, steps + 1):
            boxes.append(
                first.transformed(
                    gf.kdb.DTrans(
                        gf.kdb.DTrans.R90,
                        gf.kdb.DVector(
                            2 * via_offset + mw * n + vw - 0.1, -mw * (n - 1)
                        ),
                    )
                )
            )
            boxes.append(first.moved(-mw * (n - 1), mw * (n - 1) - 0.1))
        boxes.append(
            gf.kdb.DBox(via_startx, via_offset - 0.1, corner_end, via_offset - 0.1 + vw)
        )
        boxes.append(
            gf.kdb.DBox(
                via_offset - 0.1,
                corner_end - mw / 2 - 0.1,
                via_offset - 0.1 + vw,
                corner_end,
            )
        )
        group[layer] = boxes

    c = Component()
    copies = [
        gf.kdb.DTrans(),
        gf.kdb.DTrans(gf.kdb.DTrans.R180, gf.kdb.DVector(l, w)),
        gf.kdb.DTrans(gf.kdb.DTrans.R90, gf.kdb.DVector(l, 0)),
        gf.kdb.DTrans(gf.kdb.DTrans.R270, gf.kdb.DVector(0, w)),
    ]
    for layer, boxes in group.items():
        for trans in copies:
            for b in boxes:
                b = b.transformed(trans)
                add_box(c, f"{layer}drawing", b.left, b.bottom, b.right, b.top)

    # Straight sides
    sides = {
        "Passiv": [
            (eb, corner_end, mw + eb, w - corner_end),
            (corner_end, eb, l - corner_end, mw + eb),
            (l - eb, corner_end, l - mw - eb, w - corner_end),
            (corner_end, w - eb, l - corner_end, w - mw - eb),
        ]
    }
    for layer in SEALRING_LAYERS:
        o = metal_offset
        sides[layer] = [
            (o, corner_end, o + mw, w - corner_end),
            (corner_end, o, l - corner_end, o + mw),
            (l - o, corner_end, l - mw - o, w - corner_end),
            (corner_end, w - o, l - corner_end, w - mw - o),
        ]
    for layer, vw in SEALRING_CUTS.items():
        o = via_offset - 0.1
        sides[layer] = [
            (o, corner_end, o + vw, w - corner_end),
            (corner_end, o, l - corner_end, o + vw),
            (l - o, corner_end, l - vw - o, w - corner_end),
            (corner_end, w - o, l - corner_end, w - vw - o),
        ]
    for layer, boxes in sides.items():
        for x1, y1, x2, y2 in boxes:
            add_box(c, f"{layer}drawing", x1, y1, x2, y2)

    add_box(c, "EdgeSealboundary", 0, 0, l, w)
    c.add_label(
        f"Device registration size: x={l:.1f} um ; y={w:.1f} um\n"
        f"Calculated area: {l * w / 1e12:.1e} sq mm",
        position=(5.0, 5.0),
        layer="TEXTdrawing",
    )

    c.info["type"] = "sealring"
    c.info["width"] = width
    c.info["height"] = height
    c.info["edge_box"] = edge_box
    return c


@gf.cell(tags=["IHP", "guardring"])
def guard_ring(
    width: float = 3.05,
    height: float = 3.05,
    guardRingType: Literal["nwell", "psub"] = "nwell",
) -> Component:
    """Upstream ``guard_ring`` PCell, centred on the origin.

    A contacted Activ/Metal1 ring of outer size ``width`` x ``height``:
    ``nwell`` is an NWell tie ring (with NWell box and nBuLay ring), ``psub``
    a p-substrate tie ring (pSD and Substrate rings).

    Args:
        width: outer ring width in um (>= ``min_guard_ring_span()``).
        height: outer ring height in um (>= ``min_guard_ring_span()``).
        guardRingType: ``"nwell"`` or ``"psub"``.

    Note:
        Port ``B`` (the tie) sits on the bottom Metal1 bar.
    """
    c = Component()
    x1, y1, x2, y2 = add_guard_ring(c, guardRingType, width, height)
    add_metal1_port(c, "B", x1, y1, x2, y2)
    c.info["type"] = f"{guardRingType}-guard-ring"
    return c


@gf.cell(tags=["IHP", "isolbox"])
def isolbox(
    length: float = 3.0,
    width: float = 3.0,
    well_width: float = 1.05,
    diode_layer: bool = True,
    cont_ring: Literal["O", "U", "nil"] = "nil",
    pwell_width: float = 0.0,
) -> Component:
    """Upstream ``isolbox`` PCell: an nBuLay/NWell isolated p-well box.

    The NWell ring is ``well_width`` wide and its outer size is ``length``
    (X) by ``width`` (Y); the inner corner of the ring is the origin.

    Args:
        length: outer X size in um (upstream ``l``).
        width: outer Y size in um (upstream ``w``).
        well_width: NWell ring width in um, 1.05 or 1.5.
        diode_layer: draw the Recog.diode ring.
        cont_ring: Metal1/Cont ring around the inner p-well: ``"O"`` closed,
            ``"U"`` open at the top, ``"nil"`` none.
        pwell_width: PWell.block ring width outside the NWell in um (0: none).

    Note:
        Port ``I`` (the NWell tie) sits on the left Activ.pin strip, as
        upstream's pin.
    """
    c = Component()
    l, w, nw_a, pw = length, width, well_width, pwell_width  # noqa: E741
    nw_oact = 0.24
    nw_oact2 = 0.32 if well_width == 0.85 else nw_oact
    dd = 0.4 if well_width == 1.05 else nw_a - 0.62

    add_box(c, "nBuLaydrawing", -nw_a + dd, -nw_a + dd, l - nw_a - dd, w - nw_a - dd)
    ring = [
        (0, 0),
        (l - 2 * nw_a, 0),
        (l - 2 * nw_a, w - 2 * nw_a),
        (0, w - 2 * nw_a),
        (0, 0),
        (-nw_a, 0),
        (-nw_a, w - nw_a),
        (l - nw_a, w - nw_a),
        (l - nw_a, -nw_a),
        (-nw_a, -nw_a),
        (-nw_a, 0),
    ]
    add_polygon(c, "NWelldrawing", ring)
    if diode_layer:
        add_polygon(c, "Recogdiode", ring)
    if pw > 0:
        add_polygon(
            c,
            "PWellblock",
            [
                (-nw_a - pw, -nw_a),
                (l - nw_a, -nw_a),
                (l - nw_a, w - nw_a),
                (-nw_a, w - nw_a),
                (-nw_a, -nw_a),
                (-nw_a - pw, -nw_a),
                (-nw_a - pw, w - nw_a + pw),
                (l - nw_a + pw, w - nw_a + pw),
                (l - nw_a + pw, -nw_a - pw),
                (-nw_a - pw, -nw_a - pw),
            ],
        )
    a = nw_a - nw_oact2
    add_polygon(
        c,
        "Activdrawing",
        [
            (-a, -a),
            (l - nw_a - nw_oact2, -a),
            (l - nw_a - nw_oact2, w - nw_a - nw_oact2),
            (-a, w - nw_a - nw_oact2),
            (-a, -nw_oact),
            (-nw_oact, -nw_oact),
            (-nw_oact, w - 2 * nw_a + nw_oact),
            (l - 2 * nw_a + nw_oact, w - 2 * nw_a + nw_oact),
            (l - 2 * nw_a + nw_oact, -nw_oact),
            (-a, -nw_oact),
        ],
    )
    add_metal1_port(
        c, "I", -a, -a, -nw_oact, w - nw_a - nw_oact2, layer_metal1_pin="Activpin"
    )
    c.add_label("isolbox", position=(0, -nw_a / 2), layer="TEXTdrawing")

    if cont_ring != "nil":
        cont_w, cont_s = 0.16, 0.18
        xm = nw_a / 2 + 0.015
        wm = cont_w + 0.06 * 2
        off = 0.06
        if well_width == 0.85:
            xm, wm, off = xm - 0.05, wm - 0.02, 0.05
        xr, yt = l - nw_a * 2 + xm, w - nw_a * 2 + xm
        bars = [
            (-xm + wm / 2, -xm, xr - wm / 2, -xm, cont_s - off),
            (-xm, -xm - wm / 2, -xm, yt + wm / 2, off),
            (xr, -xm - wm / 2, xr, yt + wm / 2, off),
        ]
        if cont_ring == "O":
            bars.append((-xm + wm / 2, yt, xr - wm / 2, yt, cont_s - off))
        for x1, y1, x2, y2, offset in bars:
            metal_cont(
                c,
                x1,
                y1,
                x2,
                y2,
                "Metal1drawing",
                "Contdrawing",
                wm,
                cont_w,
                cont_w,
                offset,
                cont_s,
            )

    c.info["type"] = "isolbox"
    c.info["length"] = length
    c.info["width"] = width
    return c


NOFILL_LAYERS = {
    "noAct": "Activnofill",
    "noGP": "GatPolynofill",
    "noM1": "Metal1nofill",
    "noM2": "Metal2nofill",
    "noM3": "Metal3nofill",
    "noM4": "Metal4nofill",
    "noM5": "Metal5nofill",
    "noTM1": "TopMetal1nofill",
    "noTM2": "TopMetal2nofill",
}


@gf.cell(tags=["IHP", "nofill"])
def NoFillerStack(
    width: float = 10.0,
    length: float = 10.0,
    noAct: bool = True,
    noGP: bool = True,
    noM1: bool = True,
    noM2: bool = True,
    noM3: bool = True,
    noM4: bool = True,
    noM5: bool = True,
    noTM1: bool = True,
    noTM2: bool = True,
) -> Component:
    """Upstream ``NoFillerStack`` PCell: filler keep-out boxes.

    Draws a ``width`` (X) by ``length`` (Y) box from the origin on the
    ``nofill`` datatype of each selected layer.

    Args:
        width: X size in um (upstream ``w``).
        length: Y size in um (upstream ``l``).
        noAct: block Activ fill.
        noGP: block GatPoly fill.
        noM1: block Metal1 fill.
        noM2: block Metal2 fill.
        noM3: block Metal3 fill.
        noM4: block Metal4 fill.
        noM5: block Metal5 fill.
        noTM1: block TopMetal1 fill.
        noTM2: block TopMetal2 fill.
    """
    c = Component()
    selected = locals()
    for key, layer in NOFILL_LAYERS.items():
        if selected[key]:
            add_box(c, layer, 0, 0, width, length)
    return c
