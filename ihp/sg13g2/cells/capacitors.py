"""Capacitor components for IHP PDK."""

import math

import gdsfactory as gf
from gdsfactory import Component
from gdsfactory.add_pins import add_electrical_pins
from gdsfactory.typings import LayerSpec
from kfactory.schematic import DSchematic

from ihp.sg13g2 import tech
from ihp.sg13g2.cells.bjt_transistors import contactArray
from ihp.sg13g2.cells.via_stacks import via_stack
from ihp.sg13g2.tech import CbCapCalc

_XS = "metal1_routing"


def snap_to_grid(p, grid: float = 0.005):
    return round(p / grid) * grid


# TODO: snap dims to grid


def cmom_extractor(
    nfingers: int = 1,
    length: float = 2.0,
    spacing: float = 0.26,
    min_width: float = 0.2,
    mom_metals: list[LayerSpec] | None = None,
    **kwargs,
) -> float:
    if mom_metals is None:
        mom_metals = []
    layer_thickness = {
        "Metal1": tech.LAYER_STACK["metal1"].thickness,
        "Metal2": tech.LAYER_STACK["metal2"].thickness,
        "Metal3": tech.LAYER_STACK["metal3"].thickness,
        "Metal4": tech.LAYER_STACK["metal4"].thickness,
        "Metal5": tech.LAYER_STACK["metal5"].thickness,
    }

    total_cap: float = 0.0
    fringe_field_factor = kwargs.get("fringe_field_factor", 0.2)
    permitivity = kwargs.get("interlayer_dielectric", 3.8)
    eps0 = 8.8541878188e-3  #

    for metal in mom_metals:
        th = layer_thickness[metal]
        min_finger_width = min_width
        total_cap += (
            permitivity
            * eps0
            * (th / spacing)
            * (
                (nfingers * 2) * (length + spacing)
                + min_finger_width * (nfingers * 2 + 1)
            )
        )
    return total_cap * (1 + fringe_field_factor)


@gf.cell(tags=["IHP", "capacitor", "mom"])
def cmom(
    nfingers: int = 1,
    length: float = 4.0,
    spacing: float = 0.26,
    botmetal: LayerSpec = "Metal1",
    topmetal: LayerSpec = "Metal3",
    layer_metal1: LayerSpec = "Metal1drawing",
    layer_metal2: LayerSpec = "Metal2drawing",
    layer_metal3: LayerSpec = "Metal3drawing",
    layer_metal4: LayerSpec = "Metal4drawing",
    layer_metal5: LayerSpec = "Metal5drawing",
    layer_metal1pin: LayerSpec = "Metal1pin",
    layer_metal2pin: LayerSpec = "Metal2pin",
    layer_metal3pin: LayerSpec = "Metal3pin",
    layer_metal4pin: LayerSpec = "Metal4pin",
    layer_metal5pin: LayerSpec = "Metal5pin",
    layer_metal1label: LayerSpec = "Metal1label",
    layer_metal2label: LayerSpec = "Metal2label",
    layer_metal3label: LayerSpec = "Metal3label",
    layer_metal4label: LayerSpec = "Metal4label",
    layer_metal5label: LayerSpec = "Metal5label",
    layer_metal1nofill: LayerSpec = "Metal1nofill",
    layer_metal2nofill: LayerSpec = "Metal2nofill",
    layer_metal3nofill: LayerSpec = "Metal3nofill",
    layer_metal4nofill: LayerSpec = "Metal4nofill",
    layer_metal5nofill: LayerSpec = "Metal5nofill",
    layer_cap_mark: LayerSpec = "MemCapdrawing",
    layer_text: LayerSpec = "TEXTdrawing",
    model: str = "cmom",
    **kwargs,
) -> Component:
    """Create a MOM (Metal-Over-Metal) interdigitated capacitor.

    Args:
        nfingers: Number of inside fingers.
        length: Length of the capacitor in micrometers.
        spacing: Spacing between top and bottom electrodes.
            Higher spacing, lower capacitance.
        botmetal: Bottom Metal layer for the capacitor stack.
        topmetal: Top Metal layer for the capacitor stack.
        --- Layers
        layer_metal1: Metal1 drawing layer.
        layer_metal2: Metal2 drawing layer.
        layer_metal3: Metal3 drawing layer.
        layer_metal4: Metal4 drawing layer.
        layer_metal5: Metal5 drawing layer.
        layer_metal1pin: Metal1 pin logic layer.
        layer_metal2pin: Metal2 pin logic layer.
        layer_metal3pin: Metal3 pin logic layer.
        layer_metal4pin: Metal4 pin logic layer.
        layer_metal5pin: Metal5 pin logic layer.
        layer_metal1label: Metal1 label logic layer.
        layer_metal2label: Metal2 label logic layer.
        layer_metal3label: Metal3 label logic layer.
        layer_metal4label: Metal4 label logic layer.
        layer_metal5label: Metal5 label logic layer.
        layer_metal1nofill: Metal1 nofill logic layer.
        layer_metal2nofill: Metal2 nofill logic layer.
        layer_metal3nofill: Metal3 nofill logic layer.
        layer_metal4nofill: Metal4 nofill logic layer.
        layer_metal5nofill: Metal5 nofill logic layer.
        layer_cap_mark: MemCapdrawing logic layer.
        layer_text: TEXT drawing layer
        model: Device model name.

    Returns:
        Component with MOM capacitor layout.
    Raises:
    """

    metals = {
        "Metal1": layer_metal1,
        "Metal2": layer_metal2,
        "Metal3": layer_metal3,
        "Metal4": layer_metal4,
        "Metal5": layer_metal5,
    }

    labels = {
        "Metal1": layer_metal1label,
        "Metal2": layer_metal2label,
        "Metal3": layer_metal3label,
        "Metal4": layer_metal4label,
        "Metal5": layer_metal5label,
    }

    pins = {
        "Metal1": layer_metal1pin,
        "Metal2": layer_metal2pin,
        "Metal3": layer_metal3pin,
        "Metal4": layer_metal4pin,
        "Metal5": layer_metal5pin,
    }

    nofills = {
        "Metal1": layer_metal1nofill,
        "Metal2": layer_metal2nofill,
        "Metal3": layer_metal3nofill,
        "Metal4": layer_metal4nofill,
        "Metal5": layer_metal5nofill,
    }

    pdk_design_rules = {
        "Metal1": {
            "min_width": tech.TECH.metal1_width,
            "min_spacing": tech.TECH.metal1_spacing,
        },
        "Metal2": {
            "min_width": tech.TECH.metal2_width,
            "min_spacing": tech.TECH.metal2_spacing,
        },
        "Metal3": {
            "min_width": tech.TECH.metal3_width,
            "min_spacing": tech.TECH.metal3_spacing,
        },
        "Metal4": {
            "min_width": tech.TECH.metal4_width,
            "min_spacing": tech.TECH.metal4_spacing,
        },
        "Metal5": {
            "min_width": tech.TECH.metal5_width,
            "min_spacing": tech.TECH.metal5_spacing,
        },
    }

    min_width_global = min([v["min_width"] for v in pdk_design_rules.values()])
    min_spacing_global = min([v["min_spacing"] for v in pdk_design_rules.values()])
    min_length = 3 * min_width_global  # to comply with minimum metal area DRC

    assert length > min_length, (
        f"Minimum Area for all metals > {min_length * min_width_global}"
    )
    assert spacing > min_spacing_global, (
        f"Minimum metal spacing for all metals > {min_spacing_global}"
    )

    ordered_metals = list(metals.keys())
    # ordered_vias = [lay for lay in ordered_layers if "via" in lay]
    assert botmetal in ordered_metals, (
        "{botmetal} not it available layers: {_ordered_metals}"
    )
    assert topmetal in ordered_metals, (
        "{topmetal} not it available layers: {_ordered_metals}"
    )
    mom_metals = ordered_metals[
        ordered_metals.index(botmetal) : ordered_metals.index(topmetal) + 1
    ]
    c = gf.Component()
    total_length = 0.0
    top_pad_ref = None
    bot_pad_ref = None
    for metal_layer in mom_metals:
        min_width = min_width_global
        layer = metals[metal_layer]
        top_finger = gf.components.rectangle(size=(min_width, length), layer=layer)
        top_finger_array = c.add_ref(
            top_finger,
            columns=nfingers + 1,
            rows=1,
            column_pitch=2 * (spacing + min_width),
        )
        top_finger_array.ymin += spacing
        bot_finger = gf.components.rectangle(size=(min_width, length), layer=layer)
        bot_finger_array = c.add_ref(
            bot_finger, columns=nfingers, rows=1, column_pitch=2 * (spacing + min_width)
        )
        bot_finger_array.xmin += min_width + spacing
        total_length = (min_width + spacing) * (2 * nfingers + 1) - spacing
        top_pad = gf.components.rectangle(
            size=(total_length, 3 * min_width), layer=layer
        )
        top_pad_ref = c.add_ref(top_pad)
        top_pad_ref.ymin += length + spacing
        bot_pad_ref = c.add_ref(top_pad)
        bot_pad_ref.ymax = 0

        #   add no fill and no QRC layers to the mom device region
        # nofill_layer = metal_layer.capitalize()+'nofill'
        nofill_layer = nofills[metal_layer.capitalize()]
        c.add_ref(gf.components.bbox(c, layer=nofill_layer))

    # add capacitor region marker
    c.add_ref(gf.components.bbox(c, layer=layer_cap_mark))

    # add ports
    # pin_layer: LayerSpec = metal_layer.capitalize()+'pin'
    # label_layer: LayerSpec = metal_layer.capitalize()+'label'
    pin_layer = pins[metal_layer.capitalize()]
    label_layer = labels[metal_layer.capitalize()]
    c.add_port(
        "PLUS",
        center=(top_pad_ref.x, top_pad_ref.y),
        width=min_width,
        layer=pin_layer,
        port_type="electrical",
    )
    c.add_port(
        "MINUS",
        center=(bot_pad_ref.x, bot_pad_ref.y),
        width=min_width,
        layer=pin_layer,
        port_type="electrical",
    )

    c.add_label(text="PLUS", position=(top_pad_ref.x, top_pad_ref.y), layer=label_layer)
    c.add_label(
        text="MINUS", position=(bot_pad_ref.x, bot_pad_ref.y), layer=label_layer
    )
    c.add_label(text="PLUS", position=(top_pad_ref.x, top_pad_ref.y), layer=layer_text)
    c.add_label(text="MINUS", position=(bot_pad_ref.x, bot_pad_ref.y), layer=layer_text)

    c.add_label(text=model, position=(c.x, c.y + min_width), layer=layer_text)

    #   add a via array stack to the top and bottom pads
    mom_via_stack = via_stack(
        bottom_layer=botmetal.capitalize(),
        top_layer=topmetal.capitalize(),
        size=(total_length, 3 * min_width),
        vn_columns=nfingers * 4,
        vn_rows=1,
    )

    via_stack_bot = c.add_ref(mom_via_stack)
    via_stack_bot.xmin = bot_pad_ref.xmin
    via_stack_bot.ymax = bot_pad_ref.ymax
    via_stack_top = c.add_ref(mom_via_stack)
    via_stack_top.xmin = top_pad_ref.xmin
    via_stack_top.ymin = top_pad_ref.ymin

    #   add place and route layers to define the device's bounding box
    prboundary_layer = "prBoundarydrawing"
    c.add_ref(gf.components.bbox(c, layer=prboundary_layer))
    c.info["capacitance"] = cmom_extractor(
        nfingers,
        length,
        spacing,
        min_width=min_width_global,
        mom_metals=mom_metals,
        **kwargs,
    )
    c.add_label(
        text=f"C = {c.info['capacitance']} fF",
        position=(c.x, c.y - min_width),
        layer=layer_text,
    )
    c.info["model"] = model
    c.info["nfingers"] = nfingers
    c.info["length"] = length
    c.info["spacing"] = spacing

    #   return the component
    add_electrical_pins(c, port_pin_mapping={"PLUS": ["PLUS"], "MINUS": ["MINUS"]})
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


# Upstream sg13g2_tech.json design rules used by the MIM PyCells.
MIM_RULES = {"Mim_c": 0.6, "Mim_d": 0.36, "TV1_a": 0.42, "TV1_d": 0.42, "TM1_a": 1.64}
VMIM_SPACE = 0.84  # hard-coded Vmim pitch spacing in cmim_code.generateVias


def grid_fix(x: float) -> float:
    """Upstream ``GridFix``: floor to the 5 nm grid."""
    grid = tech.TECH.grid
    return math.floor(x / grid + tech.TECH.epsilon) * grid


def mim_plates(
    c: Component,
    width: float,
    length: float,
    layer_metal5: LayerSpec,
    layer_mim: LayerSpec,
    layer_vmim: LayerSpec,
    layer_topmetal1: LayerSpec,
) -> gf.kdb.DBox:
    """Draw the MIM, Metal5, Vmim array and TopMetal1 of a MIM capacitor.

    Ports upstream ``cmim_code.genDeviceLayout``/``generateVias``. Returns
    the TopMetal1 box.
    """
    eps = tech.TECH.epsilon
    over, size, space = MIM_RULES["Mim_d"], MIM_RULES["TV1_a"], VMIM_SPACE

    nx = math.floor((width - 2 * over + space) / (size + space) + eps)
    xoffset = grid_fix((width - (nx * (size + space) - space + 2 * over)) / 2)
    ny = math.floor((length - 2 * over + space) / (size + space) + eps)
    yoffset = grid_fix((length - (ny * (size + space) - space + 2 * over)) / 2)

    y = over + yoffset
    while y + size + over <= length + eps:
        x = over + xoffset
        while x + size + over <= width + eps:
            c.add_polygon(
                gf.kdb.DPolygon(gf.kdb.DBox(x, y, x + size, y + size)), layer=layer_vmim
            )
            x += size + space
        y += size + space
    x2 = x + MIM_RULES["TV1_d"] - space
    y2 = y + MIM_RULES["TV1_d"] - space
    x1 = over - MIM_RULES["TV1_d"] + xoffset
    y1 = over - MIM_RULES["TV1_d"] + yoffset

    tm1 = MIM_RULES["TM1_a"]
    tm1_x1 = grid_fix((width - tm1) / 2)
    tm1_y1 = grid_fix((length - tm1) / 2)
    top = gf.kdb.DBox(
        min(x1, tm1_x1), min(y1, tm1_y1), max(x2, tm1_x1 + tm1), max(y2, tm1_y1 + tm1)
    )
    enc = MIM_RULES["Mim_c"]
    c.add_polygon(gf.kdb.DPolygon(gf.kdb.DBox(0, 0, width, length)), layer=layer_mim)
    c.add_polygon(
        gf.kdb.DPolygon(gf.kdb.DBox(-enc, -enc, width + enc, length + enc)),
        layer=layer_metal5,
    )
    c.add_polygon(gf.kdb.DPolygon(top), layer=layer_topmetal1)
    return top


def cmim_schematic(
    width: float = 6.0,
    length: float = 6.0,
    m: int = 1,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "MINUS", "side": "left", "type": "electric"},
        {"name": "PLUS", "side": "right", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "cap_cmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "m": "m"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "cap_cmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "m": "m"},
        },
    ]
    s.create_port(name="PLUS", cross_section=_XS, x=1, y=0, orientation=0)
    s.create_port(name="MINUS", cross_section=_XS, x=-1, y=0, orientation=180)
    return s


@gf.cell(schematic_function=cmim_schematic, tags=["IHP", "capacitor", "mim"])
def cmim(
    width: float = 6.0,
    length: float = 6.0,
    layer_metal5: LayerSpec = "Metal5drawing",
    layer_mim: LayerSpec = "MIMdrawing",
    layer_vmim: LayerSpec = "Vmimdrawing",
    layer_topmetal1: LayerSpec = "TopMetal1drawing",
    layer_text: LayerSpec = "TEXTdrawing",
    layer_metal5pin: LayerSpec = "Metal5pin",
    layer_topmetal1pin: LayerSpec = "TopMetal1pin",
    model: str = "cmim",
    m: int = 1,
    **kwargs,
) -> Component:
    """Create a MIM (Metal-Insulator-Metal) capacitor (upstream ``cmim`` PyCell).

    The MIM layer spans (0, 0)-(width, length); Metal5 (MINUS) encloses it
    by Mim_c and TopMetal1 (PLUS) covers the Vmim array.

    Args:
        width: MIM width in micrometers.
        length: MIM length in micrometers.
        layer_metal5: Metal5 (bottom plate) layer.
        layer_mim: MIM layer.
        layer_vmim: Vmim (MIM-TopMetal1 via) layer.
        layer_topmetal1: TopMetal1 (top plate) layer.
        layer_text: TEXT layer.
        layer_metal5pin: Metal5 pin layer.
        layer_topmetal1pin: TopMetal1 pin layer.
        model: Device model name.
        m: Multiplier (number of parallel devices, netlist only).
        kwargs: Ignored; accepted for backwards compatibility.

    Returns:
        Component with MIM capacitor layout.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < tech.TECH.cmim_min_size or width > tech.TECH.cmim_max_size:
        raise ValueError(
            f"cmim width={width} out of range [{tech.TECH.cmim_min_size}, {tech.TECH.cmim_max_size}]"
        )
    if length < tech.TECH.cmim_min_size or length > tech.TECH.cmim_max_size:
        raise ValueError(
            f"cmim length={length} out of range [{tech.TECH.cmim_min_size}, {tech.TECH.cmim_max_size}]"
        )

    c = Component()
    top = mim_plates(
        c, width, length, layer_metal5, layer_mim, layer_vmim, layer_topmetal1
    )
    bottom_enc = MIM_RULES["Mim_c"]

    c.add_port(
        name="MINUS",
        center=(-bottom_enc + tech.TECH.metal5_width / 2, length / 2),
        width=tech.TECH.metal5_width,
        orientation=180,
        layer=layer_metal5pin,
        port_type="electrical",
    )
    c.add_port(
        name="PLUS",
        center=(top.right - tech.TECH.topmetal1_width / 2, top.center().y),
        width=tech.TECH.topmetal1_width,
        orientation=0,
        layer=layer_topmetal1pin,
        port_type="electrical",
    )

    capacitance = CbCapCalc("C", 0, length, width, model)
    c.add_label(text=model, position=(width / 2, length / 2), layer=layer_text)
    c.add_label(text=f"C = {capacitance} fF", position=(width / 2, 0), layer=layer_text)

    c.info["model"] = model
    c.info["width"] = width
    c.info["length"] = length
    c.info["capacitance_fF"] = capacitance
    c.info["area_um2"] = width * length

    add_electrical_pins(c, port_pin_mapping={"MINUS": ["MINUS"], "PLUS": ["PLUS"]})
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


def rfcmim_schematic(
    width: float = 7.0,
    length: float = 7.0,
    wfeed: float = 2.0,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "BN", "side": "bottom", "type": "electric"},
        {"name": "MINUS", "side": "left", "type": "electric"},
        {"name": "PLUS", "side": "right", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "cap_rfcmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS", "BN"],
            "params": {
                "l": "length * 1e-6",
                "w": "width * 1e-6",
                "wfeed": "wfeed * 1e-6",
            },
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "cap_rfcmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS", "BN"],
            "params": {
                "l": "length * 1e-6",
                "w": "width * 1e-6",
                "wfeed": "wfeed * 1e-6",
            },
        },
    ]
    s.create_port(name="PLUS", cross_section=_XS, x=1, y=0, orientation=0)
    s.create_port(name="MINUS", cross_section=_XS, x=-1, y=0, orientation=180)
    s.create_port(name="BN", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


@gf.cell(schematic_function=rfcmim_schematic, tags=["IHP", "capacitor", "mim", "rf"])
def rfcmim(
    width: float = 7.0,
    length: float = 7.0,
    wfeed: float = 2.0,
    layer_pwellblock: LayerSpec = "PWellblock",
    layer_metal5: LayerSpec = "Metal5drawing",
    layer_mim: LayerSpec = "MIMdrawing",
    layer_vmim: LayerSpec = "Vmimdrawing",
    layer_topmetal1: LayerSpec = "TopMetal1drawing",
    layer_activ: LayerSpec = "Activdrawing",
    layer_cont: LayerSpec = "Contdrawing",
    layer_metal1: LayerSpec = "Metal1drawing",
    layer_psd: LayerSpec = "pSDdrawing",
    noqrc_layers: tuple[LayerSpec, ...] = (
        "Activnoqrc",
        "Metal1noqrc",
        "Metal2noqrc",
        "Metal3noqrc",
        "Metal4noqrc",
        "Metal5noqrc",
        "TopMetal1noqrc",
    ),
    layer_text: LayerSpec = "TEXTdrawing",
    layer_metal1pin: LayerSpec = "Metal1pin",
    layer_metal5pin: LayerSpec = "Metal5pin",
    layer_topmetal1pin: LayerSpec = "TopMetal1pin",
    model: str = "rfcmim",
) -> Component:
    """Create an RF MIM capacitor in a p+ ground ring (upstream ``rfcmim`` PyCell).

    The MIM spans (0, 0)-(length, width). PLUS is a TopMetal1 feed to the
    left, MINUS a Metal5 feed to the right, and TIE_LOW the bottom side of
    the Metal1/Activ/pSD ground ring.

    Args:
        width: MIM width (y) in micrometers.
        length: MIM length (x) in micrometers.
        wfeed: Width of the PLUS/MINUS feed lines in micrometers.
        layer_pwellblock: PWell block layer.
        layer_metal5: Metal5 (bottom plate) layer.
        layer_mim: MIM layer.
        layer_vmim: Vmim (MIM-TopMetal1 via) layer.
        layer_topmetal1: TopMetal1 (top plate) layer.
        layer_activ: Ground ring Activ layer.
        layer_cont: Ground ring contact layer.
        layer_metal1: Ground ring Metal1 layer.
        layer_psd: Ground ring pSD layer.
        noqrc_layers: Extraction-exclusion layers covering the device.
        layer_text: TEXT layer.
        layer_metal1pin: Metal1 pin layer.
        layer_metal5pin: Metal5 pin layer.
        layer_topmetal1pin: TopMetal1 pin layer.
        model: Device model name.

    Returns:
        Component with RF MIM capacitor layout.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < tech.TECH.rfcmim_min_size or width > tech.TECH.rfcmim_max_size:
        raise ValueError(
            f"rfcmim width={width} out of range [{tech.TECH.rfcmim_min_size}, {tech.TECH.rfcmim_max_size}]"
        )
    if length < tech.TECH.rfcmim_min_size or length > tech.TECH.rfcmim_max_size:
        raise ValueError(
            f"rfcmim length={length} out of range [{tech.TECH.rfcmim_min_size}, {tech.TECH.rfcmim_max_size}]"
        )

    c = Component()
    dbu = c.kcl.dbu
    lu, wu, wf = grid_fix(length), grid_fix(width), grid_fix(wfeed)
    feedoy = grid_fix((wu - wf) / 2)
    via_over = MIM_RULES["Mim_d"]
    enc = MIM_RULES["Mim_c"]
    cont_size, cont_dist = tech.TECH.cont_size, tech.TECH.cont_spacing

    def box(layer: LayerSpec, x1: float, y1: float, x2: float, y2: float) -> None:
        c.add_polygon(gf.kdb.DPolygon(gf.kdb.DBox(x1, y1, x2, y2)), layer=layer)

    def ring(inner: float, outer: float) -> gf.kdb.Region:
        region = gf.kdb.Region(
            gf.kdb.DBox(-outer, -outer, lu + outer, wu + outer).to_itype(dbu)
        )
        return region - gf.kdb.Region(
            gf.kdb.DBox(-inner, -inner, lu + inner, wu + inner).to_itype(dbu)
        )

    o = via_over + MIM_RULES["TV1_d"]
    contactArray(c, lu, wu, layer_vmim, 0, 0, o, o, MIM_RULES["TV1_a"], 0.42)
    box(layer_mim, 0, 0, lu, wu)
    box(layer_topmetal1, via_over, via_over, lu - via_over, wu - via_over)
    box(layer_metal5, -enc, -enc, lu + enc, wu + enc)
    box(layer_pwellblock, -3, -3, lu + 3, wu + 3)
    box(layer_topmetal1, -5.6, feedoy, via_over, feedoy + wf)
    for layer in noqrc_layers:
        box(layer, -5.6, -5.6, lu + 5.6, wu + 5.6)
    box(layer_metal5, lu + 5.6, feedoy, lu + 0.6, feedoy + wf)

    # Ground ring, notched on the right where the Metal5 feed leaves
    notch = gf.kdb.Region(
        gf.kdb.DBox(lu + 3.6, feedoy, lu + 5.6, feedoy + wf).to_itype(dbu)
    )
    for layer in (layer_activ, layer_metal1):
        c.shapes(gf.get_layer(layer)).insert(ring(3.6, 5.6) ^ notch)
    c.shapes(gf.get_layer(layer_psd)).insert(ring(3.57, 5.63))
    for xl, yl, xh, yh in (
        (lu + 3.6, -3.6, lu + 5.6, feedoy),
        (lu + 3.6, feedoy + wf, lu + 5.6, wu + 3.6),
        (-5.6, -3.6, -3.6, wu + 3.6),
        (-5.6, wu + 3.6, lu + 5.6, wu + 5.6),
        (-5.6, -5.6, lu + 5.6, -3.6),
    ):
        contactArray(
            c, xh - xl, yh - yl, layer_cont, xl, yl, 0.36, 0.36, cont_size, cont_dist
        )

    ports = (
        ("PLUS", (-5.6, feedoy + wf / 2), wf, 180, layer_topmetal1pin),
        ("MINUS", (lu + 5.6, feedoy + wf / 2), wf, 0, layer_metal5pin),
        ("TIE_LOW", (lu / 2, -5.6), lu + 11.2, 270, layer_metal1pin),
    )
    for name, center, port_width, orientation, layer in ports:
        c.add_port(
            name=name,
            center=center,
            width=port_width,
            orientation=orientation,
            layer=layer,
            port_type="electrical",
        )

    capacitance = CbCapCalc("C", 0, length, width, model)
    c.add_label(text=model, position=(lu / 2, wu + 2), layer=layer_text)
    c.add_label(text=f"C={capacitance}fF", position=(lu / 2, -2), layer=layer_text)
    c.info["model"] = "cap_rfcmim"
    c.info["width"] = width
    c.info["length"] = length
    c.info["capacitance_fF"] = capacitance

    add_electrical_pins(
        c,
        port_pin_mapping={"MINUS": ["MINUS"], "PLUS": ["PLUS"], "TIE_LOW": ["TIE_LOW"]},
    )
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
