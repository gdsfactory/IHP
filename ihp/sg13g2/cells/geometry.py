"""Ports of the upstream IHP PyCell geometry helpers (``ihp/geometry.py``).

They draw the same shapes as their upstream namesakes, so cells ported from
the PyCells can follow the upstream code line by line.
"""

import math
from typing import Literal

import gdsfactory as gf
from gdsfactory.add_pins import add_electrical_pins
from gdsfactory.typings import LayerSpec
from kfactory.schematic import DSchematic

from ihp.sg13g2.tech import TECH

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
    SG13_GRID = TECH.grid  # tech["grid"]
    SG13_IGRID = 1 / SG13_GRID
    SG13_EPSILON = TECH.epsilon  # tech["epsilon1"]
    return (
        fix(x * SG13_IGRID + SG13_EPSILON) * SG13_GRID
    )  # always use "nice" numbers, as 1/grid may be irrational


def add_box(c, layer, x1: float, y1: float, x2: float, y2: float) -> None:
    """Add the rectangle (x1, y1)-(x2, y2) to ``c`` without size snapping."""
    c.add_polygon(gf.kdb.DPolygon(gf.kdb.DBox(x1, y1, x2, y2)), layer=layer)


def add_pin_port(
    c,
    name: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    pin_layer: LayerSpec = "Metal1pin",
) -> None:
    """Draw the ``pin_layer`` box (x1, y1)-(x2, y2) and add electrical port ``name``.

    Like upstream ``MkPin``, the pin shape is the whole Metal1 contact box.
    """
    add_box(c, pin_layer, x1, y1, x2, y2)
    c.add_port(
        name=name,
        center=((x1 + x2) / 2, y2),
        width=round((x2 - x1) / 2, 3) * 2,
        orientation=90,
        layer=pin_layer,
        port_type="electrical",
    )
    add_electrical_pins(c, port_pin_mapping={name: [name]})


def min_guard_ring_span() -> float:
    """Smallest guard-ring width/height that keeps a contact on every side."""
    t = TECH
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
    t = TECH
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
    add_pin_port(c, port, x1, y1, x2, y2)


def contact_array(
    c: gf.Component,
    layer: LayerSpec,
    xl: float,
    yl: float,
    xh: float,
    yh: float,
    ox: float,
    oy: float,
    ws: float,
    ds: float,
) -> None:
    """Upstream ``contactArray``: as many ``ws`` squares in the box as fit.

    The spacing is stretched so the outer contacts keep ``ox``/``oy`` from
    the box sides; a single row or column is centred.
    """
    w, h = xh - xl, yh - yl
    nx = math.floor((w - ox * 2 + ds) / (ws + ds) + TECH.epsilon)
    ny = math.floor((h - oy * 2 + ds) / (ws + ds) + TECH.epsilon)
    if nx <= 0 or ny <= 0:
        return
    dsx = 0 if nx == 1 else (w - ox * 2 - ws * nx) / (nx - 1)
    dsy = 0 if ny == 1 else (h - oy * 2 - ws * ny) / (ny - 1)
    x = (w - ws) / 2 if nx == 1 else ox
    for _ in range(nx):
        y = (h - ws) / 2 if ny == 1 else oy
        for _ in range(ny):
            add_box(
                c,
                layer,
                xl + GridFix(x),
                yl + GridFix(y),
                xl + GridFix(x + ws),
                yl + GridFix(y + ws),
            )
            y += ws + dsy
        x += ws + dsx


def metal_cont(
    c: gf.Component,
    p1_x: float,
    p1_y: float,
    p2_x: float,
    p2_y: float,
    layer_metal: LayerSpec,
    layer_cont: LayerSpec,
    width: float,
    cont_w: float,
    cont_l: float,
    offset: float,
    cont_space: float,
) -> None:
    """Upstream ``MetalCont``: a metal bar from p1 to p2 filled with a cut row.

    The bar is ``width`` wide; cuts of ``cont_w`` x ``cont_l`` keep ``offset``
    from both bar ends and at least ``cont_space`` between each other.
    """
    vertical = p1_x == p2_x
    if not vertical and p1_y != p2_y:
        return
    if vertical:
        lo, hi, mid = min(p1_y, p2_y), max(p1_y, p2_y), p1_x
    else:
        lo, hi, mid = min(p1_x, p2_x), max(p1_x, p2_x), p1_y

    def cut(a: float) -> None:
        b = a + cont_l
        s1, s2 = mid - cont_w / 2, mid + cont_w / 2
        if vertical:
            add_box(c, layer_cont, GridFix(s1), GridFix(a), GridFix(s2), GridFix(b))
        else:
            add_box(c, layer_cont, GridFix(a), GridFix(s1), GridFix(b), GridFix(s2))

    span = hi - lo - 2 * offset
    n = math.floor((span + cont_space) / (cont_l + cont_space))
    if n > 1:
        space = (span - n * cont_l) / (n - 1)
        a = lo + offset
        while a + cont_l <= hi - offset + 0.0001:
            cut(a)
            a += cont_l + space
    elif n == 1:
        cut((hi + lo - cont_l) / 2)

    if vertical:
        x1, y1, x2, y2 = mid - width / 2, lo, mid + width / 2, hi
    else:
        x1, y1, x2, y2 = lo, mid - width / 2, hi, mid + width / 2
    add_box(c, layer_metal, GridFix(x1), GridFix(y1), GridFix(x2), GridFix(y2))


def build_cont(
    c: gf.Component,
    layer_metal: LayerSpec,
    layer_via: LayerSpec,
    width: float,
    via_size: float,
    x: float,
    y_bottom: float,
    y_top: float,
    enclosure: float,
    offset: float,
    via_space: float,
) -> tuple[float, float, float, float]:
    """Upstream ``ihpBuildCont`` (three-layer case): a ``width`` wide metal
    bar centred on ``x`` from ``y_bottom`` to ``y_top``, filled with vias.

    Like upstream, only ``layer_metal`` and the vias are drawn (the first
    upstream layer is not). Returns the bar box.
    """
    x1, x2 = x - width / 2, x + width / 2
    add_box(c, layer_metal, x1, y_bottom, x2, y_top)
    contact_array(
        c, layer_via, x1, y_bottom, x2, y_top, enclosure, offset, via_size, via_space
    )
    return x1, y_bottom, x2, y_top


def add_polygon(
    c: gf.Component, layer: LayerSpec, points: list[tuple[float, float]]
) -> None:
    """Upstream ``dbCreatePolygon``: insert ``points`` as drawn (raw simple
    polygon), so keyhole outlines merge exactly like upstream's."""
    c.shapes(gf.get_layer(layer)).insert(
        gf.kdb.DSimplePolygon([gf.kdb.DPoint(x, y) for x, y in points], True)
    )


# Symbol side of a schematic pin: its (x, y) and orientation on the symbol.
SCHEMATIC_SIDES = {
    "top": (0, 1, 90),
    "bottom": (0, -1, 270),
    "left": (-1, 0, 180),
    "right": (1, 0, 0),
}


def schematic_for_device(
    model: str,
    library: str,
    ports: dict[str, str],
    params: dict[str, str],
    sections: list[str] | None = None,
    symbol: str | None = None,
    vacask: bool = True,
    flavour: str = "sg13g2",
) -> DSchematic:
    """Schematic of a device netlisted as the SUBCKT ``model``.

    ``ports`` maps each pin to its symbol side (``SCHEMATIC_SIDES``) in the
    netlist port order. The NgSpice model reads
    ``ihp/<flavour>/models/spice/ngspice/<library>``; with ``vacask`` a second
    model reads the converted ``ihp/<flavour>/models/vacask/<library file>``.
    ``params`` maps model parameters to expressions of the cell settings.
    """
    s = DSchematic()
    if symbol:
        s.info["symbol"] = symbol
    s.info["ports"] = [
        {"name": name, "side": side, "type": "electric"}
        for side in SCHEMATIC_SIDES
        for name, port_side in ports.items()
        if port_side == side
    ]
    root = f"ihp/{flavour}/models"
    libraries = [("spice", "NgSpice", f"{root}/spice/ngspice/{library}")]
    if vacask:
        vacask_library = f"{root}/vacask/{library.rsplit('/', 1)[-1]}"
        libraries.append(("spectre", "VACASK", vacask_library))
    s.info["models"] = [
        {
            "language": language,
            "implementation": implementation,
            "name": model,
            "spice_type": "SUBCKT",
            "library": path,
            "sections": list(sections or []),
            "port_order": list(ports),
            "params": dict(params),
        }
        for language, implementation, path in libraries
    ]
    for name, side in ports.items():
        x, y, orientation = SCHEMATIC_SIDES[side]
        s.create_port(
            name=name, cross_section="metal1_routing", x=x, y=y, orientation=orientation
        )
    return s
