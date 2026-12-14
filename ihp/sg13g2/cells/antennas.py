"""Antenna components for IHP PDK."""

from typing import Literal

import gdsfactory as gf
from gdsfactory.typings import LayerSpec
from kfactory.schematic import DSchematic

from ihp.sg13g2.cells.geometry import (
    GridFix,
    add_box,
    add_device_guard_ring,
    add_pin_port,
    fix,
)
from ihp.sg13g2.tech import TECH

_XS = "metal1_routing"


def DrawContArray(
    c,
    cont_layer,
    y_min,
    x_min,
    width,
    length,
    cont_size,
    cont_dist,
    cont_diff_over,
) -> tuple[float, float, float, float]:
    """Distributes an array of square contacts inside a rectangular region.

    Args:
        c: Target gdsfactory component to which the contacts are added.
        cont_layer: Layer on which the contact rectangles are drawn.
        y_min: Y-coordinate of the lower-left corner of the enclosing region.
        x_min: X-coordinate of the lower-left corner of the enclosing region.
        width: Width of the enclosing region.
        length: Length of the enclosing region.
        cont_size: Size of one square contact.
        cont_dist: Spacing between adjacent contacts.
        cont_diff_over: Minimum enclosure of contacts by the surrounding
            diffusion or active region.

    Returns:
        Tuple[float, float, float, float]: Coordinates of the bounding box
        enclosing the generated contact array in the form
        ``(x_min, y_min, x_max, y_max)``.
    """
    epsilon = TECH.epsilon

    xanz = fix(
        (width - 2 * cont_diff_over + cont_dist + epsilon) / (cont_size + cont_dist)
    )
    yanz = fix(
        (length - 2 * cont_diff_over + cont_dist + epsilon) / (cont_size + cont_dist)
    )

    cont_dist_big = TECH.cont_b1
    cont_dist_big_nr = TECH.cont_b1_nr
    # now check, if it is cont and more than 4 rows/lines
    is_cont = gf.get_layer(cont_layer) == gf.get_layer("Contdrawing")
    if is_cont and xanz >= cont_dist_big_nr and yanz >= cont_dist_big_nr:
        # it has to be bigger space between contacts
        cont_dist = cont_dist_big
        # it has to be bigger space between contacts
        xanz = fix(
            (width - 2 * cont_diff_over + cont_dist + epsilon) / (cont_size + cont_dist)
        )
        yanz = fix(
            (length - 2 * cont_diff_over + cont_dist + epsilon)
            / (cont_size + cont_dist)
        )

    xmin = xanz * (cont_size + cont_dist) - cont_dist + 2 * cont_diff_over
    ymin = yanz * (cont_size + cont_dist) - cont_dist + 2 * cont_diff_over
    xoff = (width - xmin) / 2
    xoff = GridFix(xoff)
    yoff = (length - ymin) / 2
    yoff = GridFix(yoff)

    for j in range(int(yanz)):
        for i in range(int(xanz)):
            x = x_min + xoff + cont_diff_over + (cont_size + cont_dist) * i
            y = y_min + yoff + cont_diff_over + (cont_size + cont_dist) * j
            add_box(c, cont_layer, x, y, x + cont_size, y + cont_size)

    x_min = x_min + xoff + cont_diff_over
    y_min = y_min + yoff + cont_diff_over
    x_max = x_min + (cont_size + cont_dist) * i + cont_size
    y_max = y_min + (cont_size + cont_dist) * j + cont_size

    return x_min, y_min, x_max, y_max


def dantenna_schematic(
    width: float = 0.78,
    length: float = 0.78,
    addRecLayer: Literal["t", "f"] = "t",
    guardRingType: Literal["none", "psub"] = "none",
    guardRingDistance: float = 1.0,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "1", "side": "top", "type": "electric"},
        {"name": "2", "side": "bottom", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "dantenna",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerDIO.lib",
            "sections": ["dio_tt", "dio_ss", "dio_ff"],
            "port_order": ["1", "2"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "dantenna",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerDIO.lib",
            "sections": ["dio_tt", "dio_ss", "dio_ff"],
            "port_order": ["1", "2"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
    ]
    s.create_port(name="1", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name="2", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


@gf.cell(schematic_function=dantenna_schematic, tags=["IHP", "diode", "antenna"])
def dantenna(
    width: float = 0.78,
    length: float = 0.78,
    addRecLayer: Literal["t", "f"] = "t",
    guardRingType: Literal["none", "psub"] = "none",
    guardRingDistance: float = 1.0,
) -> gf.Component:
    """Creates a diode antenna (dantenna) structure.

    This function generates a layout cell containing a rectangular antenna
    region with optional recognition layers and guard ring structures.
    Parameters allow customization of the antenna geometry and the type
    and spacing of guard rings.

    Args:
        width: Width of the antenna rectangle in microns.
        length: Length of the antenna rectangle in microns.
        addRecLayer: Recognition layer to add (e.g., 'M1' for metal1, 'M2' for metal2,
            or None for none).
        guardRingType: Type of guard ring to include. Options include:
            - 'none': No guard ring
            - 'psub': P-type guard ring
        guardRingDistance: Spacing between the antenna body and guard ring in microns.

    Returns:
        gdsfactory.Component: The generated antenna component.

    Note:
        ``2`` (cathode, nSD) on the Metal1 contact. The anode ``1`` is the
        p-substrate: with ``guardRingType="psub"`` it is the port on the
        guard ring's bottom Metal1 bar, otherwise it is not tied and has no
        port.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < TECH.dantenna_min_width or width > TECH.dantenna_max_width:
        raise ValueError(
            f"dantenna width={width} out of range [{TECH.dantenna_min_width}, {TECH.dantenna_max_width}]"
        )
    if length < TECH.dantenna_min_length or length > TECH.dantenna_max_length:
        raise ValueError(
            f"dantenna length={length} out of range [{TECH.dantenna_min_length}, {TECH.dantenna_max_length}]"
        )

    c = gf.Component()

    layer_metal1: LayerSpec = "Metal1drawing"
    ndiff_layer: LayerSpec = "Activdrawing"
    pdiff_layer: LayerSpec = "Activdrawing"
    pdiffx_layer: LayerSpec = "pSDdrawing"
    cont_layer: LayerSpec = "Contdrawing"
    diods_layer: LayerSpec = "Recogdiode"
    layer_text: LayerSpec = "TEXTdrawing"

    cont_size = TECH.cont_size
    cont_dist = TECH.cont_spacing
    cont_diff_over = TECH.cont_enc_active
    pdiffx_over = TECH.pSD_a
    diods_over = TECH.dantenna_dov

    typ = "N"

    x_min, y_min, x_max, y_max = DrawContArray(
        c,
        cont_layer,
        0,
        0,
        width,
        length,
        cont_size,
        cont_dist,
        cont_diff_over,
    )

    # Metal1 encloses the contacts
    add_box(c, layer_metal1, x_min, y_min, x_max, y_max)
    add_pin_port(c, "2", x_min, y_min, x_max, y_max)

    if typ == "N":
        add_box(c, ndiff_layer, 0, 0, width, length)
    else:
        add_box(c, pdiff_layer, 0, 0, width, length)
        o = pdiffx_over
        add_box(c, pdiffx_layer, -o, -o, width + o, length + o)

    c.add_label(
        "dant",
        layer=layer_text,
        position=(
            width / 2,
            length / 2,
        ),
    )

    if addRecLayer == "t":
        o = diods_over
        add_box(c, diods_layer, -o, -o, width + o, length + o)

    add_device_guard_ring(c, guardRingType, guardRingDistance, "1")
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


def dpantenna_schematic(
    width: float = 0.78,
    length: float = 0.78,
    addRecLayer: Literal["t", "f"] = "t",
    guardRingType: Literal["none", "nwell"] = "none",
    guardRingDistance: float = 1.0,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "1", "side": "top", "type": "electric"},
        {"name": "2", "side": "bottom", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "dpantenna",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerDIO.lib",
            "sections": ["dio_tt", "dio_ss", "dio_ff"],
            "port_order": ["1", "2"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "dpantenna",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerDIO.lib",
            "sections": ["dio_tt", "dio_ss", "dio_ff"],
            "port_order": ["1", "2"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
    ]
    s.create_port(name="1", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name="2", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


@gf.cell(schematic_function=dpantenna_schematic, tags=["IHP", "diode", "antenna"])
def dpantenna(
    width: float = 0.78,
    length: float = 0.78,
    addRecLayer: Literal["t", "f"] = "t",
    guardRingType: Literal["none", "nwell"] = "none",
    guardRingDistance: float = 1.0,
) -> gf.Component:
    """Creates a dual-polarity antenna (dpantenna) structure.

    Generates a layout cell containing a rectangular antenna region with an
    optional recognition layer and an optional n-well guard ring. Parameters
    allow customization of the antenna geometry and the spacing between the
    antenna body and the surrounding guard ring.

    Args:
        width: Width of the antenna rectangle in microns.
        length: Length of the antenna rectangle in microns.
        addRecLayer: Whether to add a recognition layer. Valid values:
            - 't': Add recognition layer.
            - 'f': Do not add a recognition layer.
        guardRingType: Type of guard ring to include. Valid values:
            - 'none': No guard ring.
            - 'nwell': Surrounding n-well guard ring.
        guardRingDistance: Spacing between the antenna body and the n-well
            guard ring, in microns.

    Returns:
        gdsfactory.Component: The generated antenna component.

    Note:
        ``1`` (anode, pSD) on the Metal1 contact. The cathode ``2`` is the
        NWell: with ``guardRingType="nwell"`` it is the port on the guard
        ring's bottom Metal1 bar, otherwise it is not tapped and has no port.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < TECH.dpantenna_min_width or width > TECH.dpantenna_max_width:
        raise ValueError(
            f"dpantenna width={width} out of range [{TECH.dpantenna_min_width}, {TECH.dpantenna_max_width}]"
        )
    if length < TECH.dpantenna_min_length or length > TECH.dpantenna_max_length:
        raise ValueError(
            f"dpantenna length={length} out of range [{TECH.dpantenna_min_length}, {TECH.dpantenna_max_length}]"
        )

    c = gf.Component()

    layer_metal1: LayerSpec = "Metal1drawing"
    pdiff_layer: LayerSpec = "Activdrawing"
    pdiffx_layer: LayerSpec = "pSDdrawing"
    cont_layer: LayerSpec = "Contdrawing"
    diods_layer: LayerSpec = "Recogdiode"
    layer_text: LayerSpec = "TEXTdrawing"
    layer_nwell: LayerSpec = "NWelldrawing"

    cont_size = TECH.cont_size
    cont_dist = TECH.cont_spacing
    cont_diff_over = TECH.cont_enc_active
    pdiffx_over = TECH.psd_activ_over
    diods_over = TECH.dpantenna_dov
    NW_c = TECH.nw_activ_over_lv

    x_min, y_min, x_max, y_max = DrawContArray(
        c,
        cont_layer,
        0,
        0,
        width,
        length,
        cont_size,
        cont_dist,
        cont_diff_over,
    )

    # Metal1 encloses the contacts
    add_box(c, layer_metal1, x_min, y_min, x_max, y_max)
    add_pin_port(c, "1", x_min, y_min, x_max, y_max)

    add_box(c, pdiff_layer, 0, 0, width, length)
    o = pdiffx_over
    add_box(c, pdiffx_layer, -o, -o, width + o, length + o)

    c.add_label(
        "dant",
        layer=layer_text,
        position=(
            width / 2,
            length / 2,
        ),
    )

    if addRecLayer == "t":
        o = diods_over
        add_box(c, diods_layer, -o, -o, width + o, length + o)

    add_box(c, layer_nwell, -NW_c, -NW_c, width + NW_c, length + NW_c)

    add_device_guard_ring(c, guardRingType, guardRingDistance, "2")
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
