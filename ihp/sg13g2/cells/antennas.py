"""Antenna components for IHP PDK."""

import math
from typing import Literal

import gdsfactory as gf
from gdsfactory.add_pins import add_electrical_pins
from gdsfactory.typings import LayerSpec
from kfactory.schematic import DSchematic

from ihp.models.circulax import with_circulax_models
from ihp.sg13g2.tech import TECH as _TECH

_XS = "metal1_routing"
MIN_GUARD_RING_DISTANCE = 0.6  # upstream MIN_GUARD_RING_DISTANCE_UM


def fix(value: float) -> int:
    """Rounds a floating-point value down to the nearest integer.

    Args:
        value: Value to be rounded or passed through.

    Returns:
        The rounded integer of ``value``.
    """
    return int(math.floor(value))


def GridFix(x: float) -> float:
    """Snaps a coordinate to the technology grid.

    Args:
        x: Coordinate value to be aligned to the technology grid.

    Returns:
        The grid-aligned coordinate value.
    """
    SG13_GRID = _TECH.grid  # tech["grid"]
    SG13_IGRID = 1 / SG13_GRID
    SG13_EPSILON = _TECH.epsilon  # tech["epsilon1"]
    return (
        fix(x * SG13_IGRID + SG13_EPSILON) * SG13_GRID
    )  # always use "nice" numbers, as 1/grid may be irrational


def add_box(c, layer, x1: float, y1: float, x2: float, y2: float) -> None:
    """Add the rectangle (x1, y1)-(x2, y2) to ``c`` without size snapping."""
    c.add_polygon(gf.kdb.DPolygon(gf.kdb.DBox(x1, y1, x2, y2)), layer=layer)


def add_metal1_port(
    c,
    name: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    layer_metal1_pin: LayerSpec = "Metal1pin",
) -> None:
    """Draw the Metal1pin shape over the Metal1 box and add electrical port ``name``.

    Like upstream ``MkPin``, the pin shape is the whole Metal1 contact box.
    """
    add_box(c, layer_metal1_pin, x1, y1, x2, y2)
    c.add_port(
        name=name,
        center=((x1 + x2) / 2, y2),
        width=round((x2 - x1) / 2, 3) * 2,
        orientation=90,
        layer=layer_metal1_pin,
        port_type="electrical",
    )
    add_electrical_pins(c, port_pin_mapping={name: [name]})


def min_guard_ring_span() -> float:
    """Smallest guard-ring width/height that keeps a contact on every side."""
    t = _TECH
    activ = t.cont_size + 2 * t.cont_enc_active
    return GridFix(2 * (activ - t.cont_enc_active + t.cont_spacing) + t.cont_size)


def add_guard_ring(
    c: gf.Component,
    guard_ring_type: Literal["nwell", "psub"],
    width: float,
    height: float,
    x_center: float = 0.0,
    y_center: float = 0.0,
    nbulay: bool = True,
) -> tuple[float, float, float, float]:
    """Draw the upstream ``generate_guard_ring`` into ``c``.

    The contacted Activ/Metal1 ring has outer size ``width`` x ``height``
    around the centre. ``nwell`` adds an NWell box and an nBuLay ring,
    ``psub`` the pSD and Substrate rings. Returns the bottom Metal1 bar box.
    ``nbulay=False`` is the upstream ring of a process without nBuLay
    (SG13CMOS5L): no nBuLay ring, and the NWell box only covers the tie.
    """
    t = _TECH
    min_span = min_guard_ring_span()
    if width < min_span or height < min_span:
        raise ValueError(
            f"guard ring width/height must be >= {min_span}um "
            f"(got width={width}um, height={height}um)"
        )
    cont, space, encl = t.cont_size, t.cont_spacing, t.cont_enc_active
    wring = cont + 2 * encl
    nbulay_over = (t.nbulay_min_width - wring) / 2.0
    xl, yb = x_center - width / 2.0, y_center - height / 2.0
    xr, yt = x_center + width / 2.0, y_center + height / 2.0

    def ring(layer: LayerSpec, over: float) -> None:
        outer = gf.kdb.DBox(xl - over, yb - over, xr + over, yt + over)
        inner = gf.kdb.DBox(
            xl + wring + over, yb + wring + over, xr - wring - over, yt - wring - over
        )
        region = gf.kdb.Region(outer.to_itype(c.kcl.dbu)) - gf.kdb.Region(
            inner.to_itype(c.kcl.dbu)
        )
        c.add_polygon(region, layer=layer)

    def count(span: float) -> tuple[int, float]:
        """Upstream contact count along a side and the gap left in the middle."""
        n = math.floor(span / (cont + space) + t.epsilon)
        min_len = n * cont + (n - 2) * space
        if span - (min_len + cont + space) >= space - t.epsilon:
            return n + 1, span - (min_len + cont + space)
        return n, span - min_len

    ring("Metal1drawing", 0.0)
    nh, h_rest = count(xr - xl - 2 * encl)
    nv, v_rest = count((yt - wring) - (yb + wring) + 2 * encl - 2 * space)
    for y in (yb + encl, yt - wring + encl):
        x = xl + encl
        for i in range(nh):
            add_box(c, "Contdrawing", x, y, x + cont, y + cont)
            x += cont + (h_rest if i + 1 == nh // 2 else space)
    for x in (xl + encl, xr - wring + encl):
        y = yb + wring - encl + space
        for i in range(nv):
            add_box(c, "Contdrawing", x, y, x + cont, y + cont)
            y += cont + (v_rest if i + 1 == nv // 2 else space)

    label = ((xl + xr) / 2, yb + wring / 2)
    if guard_ring_type == "nwell":
        o = max(nbulay_over, t.nw_tie_over) if nbulay else t.nw_tie_over
        add_box(c, "NWelldrawing", xl - o, yb - o, xr + o, yt + o)
        c.add_label("well", position=(x_center, y_center), layer="NWelldrawing")
        ring("Activdrawing", 0.0)
        c.add_label("well", position=label, layer="TEXTdrawing")
        if nbulay:
            ring("nBuLaydrawing", nbulay_over)
    elif guard_ring_type == "psub":
        o = t.psd_activ_over_pwell
        ring("Substratedrawing", o)
        c.add_label("sub!", position=label, layer="Substratedrawing")
        ring("pSDdrawing", o)
        ring("Activdrawing", 0.0)
        c.add_label("sub!", position=label, layer="TEXTdrawing")
    else:
        raise ValueError(f"unknown guard ring type {guard_ring_type!r}")
    return xl, yb, xr, yb + wring


def add_device_guard_ring(
    c,
    guard_ring_type: str,
    distance: float,
    port: str,
    nbulay: bool = True,
) -> None:
    """Upstream ``DeviceBase`` guard ring: ``distance`` around the drawn shapes.

    Adds port ``port`` (the ring's tie) on the bottom Metal1 bar. Does nothing
    for ``guard_ring_type == "none"``. ``nbulay`` as in :func:`add_guard_ring`.
    """
    if guard_ring_type == "none":
        return
    if distance < MIN_GUARD_RING_DISTANCE:
        raise ValueError(
            f"guardRingDistance must be >= {MIN_GUARD_RING_DISTANCE}um "
            f"(got {distance}um)"
        )
    box = c.dbbox()
    x1, y1, x2, y2 = add_guard_ring(
        c,
        guard_ring_type,
        box.width() + 2 * distance,
        box.height() + 2 * distance,
        box.center().x,
        box.center().y,
        nbulay,
    )
    add_metal1_port(c, port, x1, y1, x2, y2)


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
    epsilon = _TECH.epsilon

    xanz = fix(
        (width - 2 * cont_diff_over + cont_dist + epsilon) / (cont_size + cont_dist)
    )
    yanz = fix(
        (length - 2 * cont_diff_over + cont_dist + epsilon) / (cont_size + cont_dist)
    )

    cont_dist_big = _TECH.cont_b1
    cont_dist_big_nr = _TECH.cont_b1_nr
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
    s.info["models"] = with_circulax_models(s.info["models"])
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
    if width < _TECH.dantenna_min_width or width > _TECH.dantenna_max_width:
        raise ValueError(
            f"dantenna width={width} out of range [{_TECH.dantenna_min_width}, {_TECH.dantenna_max_width}]"
        )
    if length < _TECH.dantenna_min_length or length > _TECH.dantenna_max_length:
        raise ValueError(
            f"dantenna length={length} out of range [{_TECH.dantenna_min_length}, {_TECH.dantenna_max_length}]"
        )

    c = gf.Component()

    layer_metal1: LayerSpec = "Metal1drawing"
    ndiff_layer: LayerSpec = "Activdrawing"
    pdiff_layer: LayerSpec = "Activdrawing"
    pdiffx_layer: LayerSpec = "pSDdrawing"
    cont_layer: LayerSpec = "Contdrawing"
    diods_layer: LayerSpec = "Recogdiode"
    layer_text: LayerSpec = "TEXTdrawing"

    cont_size = _TECH.cont_size
    cont_dist = _TECH.cont_spacing
    cont_diff_over = _TECH.cont_enc_active
    pdiffx_over = _TECH.pSD_a
    diods_over = _TECH.dantenna_dov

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
    add_metal1_port(c, "2", x_min, y_min, x_max, y_max)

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
    s.info["models"] = with_circulax_models(s.info["models"])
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
    if width < _TECH.dpantenna_min_width or width > _TECH.dpantenna_max_width:
        raise ValueError(
            f"dpantenna width={width} out of range [{_TECH.dpantenna_min_width}, {_TECH.dpantenna_max_width}]"
        )
    if length < _TECH.dpantenna_min_length or length > _TECH.dpantenna_max_length:
        raise ValueError(
            f"dpantenna length={length} out of range [{_TECH.dpantenna_min_length}, {_TECH.dpantenna_max_length}]"
        )

    c = gf.Component()

    layer_metal1: LayerSpec = "Metal1drawing"
    pdiff_layer: LayerSpec = "Activdrawing"
    pdiffx_layer: LayerSpec = "pSDdrawing"
    cont_layer: LayerSpec = "Contdrawing"
    diods_layer: LayerSpec = "Recogdiode"
    layer_text: LayerSpec = "TEXTdrawing"
    layer_nwell: LayerSpec = "NWelldrawing"

    cont_size = _TECH.cont_size
    cont_dist = _TECH.cont_spacing
    cont_diff_over = _TECH.cont_enc_active
    pdiffx_over = _TECH.psd_activ_over
    diods_over = _TECH.dpantenna_dov
    NW_c = _TECH.nw_activ_over_lv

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
    add_metal1_port(c, "1", x_min, y_min, x_max, y_max)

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
