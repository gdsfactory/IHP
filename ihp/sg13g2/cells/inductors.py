"""Inductor components for IHP PDK."""

import math
from typing import Literal

import gdsfactory as gf
from gdsfactory import Component
from gdsfactory.add_pins import add_electrical_pins
from kfactory.schematic import DSchematic

from ihp.sg13g2.cells.antennas import GridFix, add_box, add_device_guard_ring
from ihp.sg13g2.cells.geometry import add_polygon

_XS = "metal1_routing"


def inductor2_schematic(
    width: float = 2.0,
    space: float = 2.1,
    diameter: float = 15.48,
    turns: int = 1,
    **kwargs,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "P1", "side": "top", "type": "electric"},
        {"name": "P2", "side": "bottom", "type": "electric"},
    ]
    # The PDK has no compact model for inductor2; simulate it as ``inductance``
    # in series with ``resistance`` (as the SAX model does). For RF work set
    # ``resistance`` to the loss at the operating frequency, 2*pi*f*L/Q.
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "ihp_inductor_rl",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/local/ihp_inductor_rl.lib",
            "sections": [],
            "port_order": ["P1", "P2"],
            "params": {"inductance": "inductance", "resistance": "resistance"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "ihp_inductor_rl",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/ihp_inductor_rl.lib",
            "sections": [],
            "port_order": ["P1", "P2"],
            "params": {"inductance": "inductance", "resistance": "resistance"},
        },
    ]
    s.create_port(name="P1", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name="P2", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


def inductor_min_diameter(w: float, s: float, turns: int) -> float:
    """Upstream ``inductor_minD`` (grid 0.01)."""
    sqrt2 = math.sqrt(2)
    if turns == 1:
        return GridFix((s + w + w) * (1 + sqrt2) / 2 + 0.01 * 2) * 2
    if turns == 2:
        return GridFix(
            (GridFix(w / sqrt2 + s / 2) + GridFix(s * 0.4143) + 0.02 + w)
            * 2
            * (1 + sqrt2)
            + 0.01
        )
    return GridFix(
        ((GridFix(w / sqrt2 + s / 2) + GridFix(s * 0.4143)) * 2 + 2 * s + 4 * w)
        * (1 + sqrt2)
    )


INDUCTOR_KEEPOUT = (
    "PWellblock",
    "Activnofill",
    "GatPolynofill",
    "Metal1nofill",
    "Metal2nofill",
    "Metal3nofill",
    "Metal4nofill",
    "Metal5nofill",
    "TopMetal1nofill",
    "TopMetal2nofill",
    "INDdrawing",
)


def octagon_inductor(
    c: Component,
    center_tap: bool,
    width: float,
    space: float,
    diameter: float,
    turns: int,
    blockqrc: bool,
    subE: bool,
) -> None:
    """Upstream ``inductors.genDeviceLayout``: the octagonal spiral.

    ``center_tap`` selects inductor3 (port ``P3`` = upstream ``LC``). Ports
    ``P1``/``P2`` are upstream's ``LA`` (left) and ``LB`` (right) feeds.
    """
    TM2, TM1, TV2 = "TopMetal2drawing", "TopMetal1drawing", "TopVia2drawing"
    sqrt = math.sqrt
    nr_r = turns
    w = GridFix(width / 2) * 2
    s = GridFix(space)
    d = GridFix(diameter / 2) * 2
    d1 = d
    nr_vias = round((w + 0.06) / 1.96 - 0.5)
    var = 1 + sqrt(2)
    grid = 0.01
    d = max(d, inductor_min_diameter(w, s, nr_r))
    lat_sm = GridFix(d / (2 * var)) * 2
    cateta_sm = (d - lat_sm) / 2
    type2, type3 = not center_tap, center_tap

    def pin(name: str, x: float, layer: str) -> None:
        add_box(c, f"{layer}pin", x - w / 2, -1, x + w / 2, 1)
        add_box(c, "INDpin", x - w / 2, -1, x + w / 2, 1)
        c.add_port(
            name=name,
            center=(x, -1),
            width=w,
            orientation=270,
            layer=f"{layer}pin",
            port_type="electrical",
        )

    if type3:
        add_box(c, TM2, -w / 2, -1, w / 2, 30)
        c.add_label("LC", position=(0, 0), layer="INDtext")
        pin("P3", 0, "TopMetal2")

    x1 = GridFix(lat_sm / 2) - w
    y2 = nr_r * w + (nr_r - 1) * s + 30 - w
    x_cross = GridFix(w / sqrt(2) + s / 2)
    d_via_cross = GridFix(s * 0.4143) + grid
    d1_via_cross = GridFix(w * 0.4143) + grid
    x_via = x_cross + d_via_cross + grid
    via_off = 0.5 + (w - nr_vias * 0.9 - (nr_vias - 1) * 1.06 - 1) / 2

    if type3 or nr_r % 2 == 0:
        add_box(c, TM2, -x_via, 30, x_via, w + 30)

    def via_start() -> float:
        if nr_r in (1, 2):
            return (s + w / 2 if type3 else s / 2) + via_off
        return x_via + s + w + via_off

    if nr_r != 1:
        x1_via, y1_via = via_start(), y2 + via_off
        for _ in range(int(nr_vias)):
            for _ in range(int(nr_vias)):
                add_box(c, TV2, x1_via, y1_via, x1_via + 0.9, y1_via + 0.9)
                add_box(c, TV2, -x1_via, y1_via, -(x1_via + 0.9), y1_via + 0.9)
                x1_via += 1.96
            x1_via = via_start()
            y1_via += 1.96

    for index in range(nr_r):
        if index == 0:
            if nr_r in (1, 2):
                start = s + w / 2 if type3 else s / 2
            else:
                start = x_via + s + w
        else:
            start = x1
        for sign in (1, -1):
            add_polygon(
                c,
                TM2,
                [
                    (sign * x, y)
                    for x, y in (
                        (start, y2),
                        (start, y2 + w),
                        (lat_sm / 2, y2 + w),
                        (d / 2, y2 + w + cateta_sm),
                        (d / 2, y2 + w + cateta_sm + lat_sm),
                        (lat_sm / 2, y2 + w + d),
                        (x_via, y2 + w + d),
                        (x_via, y2 + w * 2 + d),
                        (lat_sm / 2 + d1_via_cross, y2 + d + 2 * w),
                        ((d + 2 * w) / 2, y2 + w + cateta_sm + lat_sm + d1_via_cross),
                        ((d + 2 * w) / 2, y2 + w + cateta_sm - d1_via_cross),
                        (lat_sm / 2 + d1_via_cross, y2),
                    )
                ],
            )

        if index % 2 == 0:
            if type2 and nr_r % 2 == 1 and index == nr_r - 1:
                add_box(c, TM2, -x_via, y2 + w + d, x_via, y2 + w * 2 + d)
            else:
                top = y2 + w * 3 + s + d + 2 * grid
                mid = y2 + w * 2 + s + d + 2 * grid
                add_polygon(
                    c,
                    TM1,
                    [
                        (x_via + w, y2 + w + d),
                        (x_via + w, y2 + w * 2 + d),
                        (x_cross, y2 + w * 2 + d),
                        (x_cross - (w + s + 2 * grid), top),
                        (-x_via - w, top),
                        (-x_via - w, mid),
                        (-x_cross, mid),
                        (w + s + 2 * grid - x_cross, y2 + w + d),
                    ],
                )
                add_polygon(
                    c,
                    TM2,
                    [
                        (-x_via, y2 + w + d),
                        (-x_via, y2 + w * 2 + d),
                        (-x_cross, y2 + w * 2 + d),
                        (w + s + 2 * grid - x_cross, top),
                        (x_via, top),
                        (x_via, mid),
                        (x_cross + 3 * grid, mid),
                        (x_cross - (w + s - grid), y2 + w + d),
                    ],
                )
                x1_via, y1_via = x_via + via_off, y2 + w + d + via_off
                for _ in range(int(nr_vias)):
                    for _ in range(int(nr_vias)):
                        add_box(c, TV2, x1_via, y1_via, x1_via + 0.9, y1_via + 0.9)
                        add_box(
                            c,
                            TV2,
                            -x1_via,
                            y1_via + s + w,
                            -(x1_via + 0.9),
                            y1_via + 0.9 + s + w,
                        )
                        x1_via += 1.96
                    x1_via = x_via + via_off
                    y1_via += 1.96

            if index != 0:
                add_polygon(
                    c,
                    TM2,
                    [
                        (x_via, y2),
                        (x_via, y2 + w),
                        (x_cross + grid, y2 + w),
                        (x_cross - (w + s) + grid, y2 + w * 2 + s),
                        (-x_via, y2 + w * 2 + s),
                        (-x_via, y2 + w + s),
                        (-x_cross, y2 + w + s),
                        (-x_cross + w + s, y2),
                    ],
                )
                add_polygon(
                    c,
                    TM1,
                    [
                        (-x_via - w, y2),
                        (-x_via - w, y2 + w),
                        (-x_cross - grid, y2 + w),
                        (-x_cross + w + s - grid, y2 + w * 2 + s),
                        (x_via + w + grid, y2 + w * 2 + s),
                        (x_via + w + grid, y2 + w + s),
                        (x_cross, y2 + w + s),
                        (x_cross - (w + s), y2),
                    ],
                )
                x1_via, y1_via = x_via + grid + via_off, y2 + w + s + via_off
                for _ in range(int(nr_vias)):
                    for _ in range(int(nr_vias)):
                        add_box(c, TV2, x1_via, y1_via, x1_via + 0.9, y1_via + 0.9)
                        add_box(
                            c,
                            TV2,
                            -x1_via + grid,
                            y1_via - s - w,
                            -(x1_via - grid + 0.9),
                            y1_via + 0.9 - s - w,
                        )
                        x1_via += 1.96
                    x1_via = x_via + grid + via_off
                    y1_via += 1.96

        y2 = y2 - w - s
        x1 = x_via
        d = d + 2 * (s + w + grid)
        lat_sm = GridFix(d / (2 * var)) * 2
        cateta_sm = (d - lat_sm) / 2

    if type2:
        x1 = (w + s) / 2 if nr_r in (1, 2) else x1 + w / 2 + s + w
    else:
        x1 = w + s if nr_r == 2 else x1 + w / 2 + s + w
    feed = "TopMetal2" if type2 and nr_r == 1 else "TopMetal1"
    top = nr_r * w + (nr_r - 1) * s + 30
    for x in (x1, -x1):
        add_box(c, f"{feed}drawing", x - w / 2, -1, x + w / 2, top)
    pin("P2", x1, feed)
    pin("P1", -x1, feed)
    add_electrical_pins(c, port_pin_mapping={p.name: [p.name] for p in c.ports})
    c.add_label("LB", position=(x1, 0), layer="INDtext")
    c.add_label("LA", position=(-x1, 0), layer="INDtext")
    c.add_label(
        "inductor3" if type3 else "inductor2",
        position=(0, y2 + cateta_sm / 2 + lat_sm),
        layer="TEXTdrawing",
    )

    d = d - 2 * s + 2 * 30
    lat_sm = GridFix(d / (2 * var)) * 2
    cateta_sm = (d - lat_sm) / 2
    outline = [
        (lat_sm / 2, 0),
        (d / 2, cateta_sm),
        (d / 2, cateta_sm + lat_sm),
        (lat_sm / 2, d),
        (-lat_sm / 2, d),
        (-d / 2, cateta_sm + lat_sm),
        (-d / 2, cateta_sm),
        (-lat_sm / 2, 0),
    ]
    layers = INDUCTOR_KEEPOUT + (("NoRCXdrawing",) if blockqrc else ())
    layers += ("LBEdrawing",) if subE else ()
    for layer in layers:
        add_polygon(c, layer, outline)
    c.add_label(
        f"  width={w:.1f}\n  space={s:.1f}\n  diameter={d1:.2f}\n  turns={nr_r:d}",
        position=(
            -d / 2,
            2 * nr_r * w + 2 * (nr_r - 1) * s + (d1 - lat_sm) / 4 + lat_sm,
        ),
        layer="TEXTdrawing",
    )


@gf.cell(schematic_function=inductor2_schematic, tags=["IHP", "inductor"])
def inductor2(
    width: float = 2.0,
    space: float = 2.1,
    diameter: float = 15.48,
    resistance: float = 0.5777,
    inductance: float = 33.303e-12,
    turns: int = 1,
    blockqrc: bool = True,
    subE: bool = False,
    guardRingType: Literal["none", "nwell", "psub"] = "none",
    guardRingDistance: float = 1.0,
) -> Component:
    """Upstream ``inductor2`` PCell: two-terminal octagonal inductor.

    Ports ``P1`` (upstream ``LA``, left feed) and ``P2`` (``LB``, right
    feed) sit at the feed ends (y = -1); a guard ring tie is port ``TIE``.


    Args:
        width: trace width in um (snapped to 10 nm).
        space: turn spacing in um.
        diameter: inner diameter in um; raised to the minimum for the turns.
        resistance: series resistance in ohm (model parameter).
        inductance: inductance in H (model parameter).
        turns: number of turns.
        blockqrc: draw the NoRCX block over the inductor.
        subE: draw the LBE substrate-etch marker.
        guardRingType: ``"none"``, ``"nwell"`` or ``"psub"`` guard ring.
        guardRingDistance: guard ring distance from the device in um (>= 0.6).
    """
    if not isinstance(turns, int) or turns < 1:
        raise ValueError("turns must be an integer >= 1")
    c = Component()
    octagon_inductor(c, False, width, space, diameter, turns, blockqrc, subE)
    add_device_guard_ring(c, guardRingType, guardRingDistance, "TIE")
    c.info["resistance"] = resistance
    c.info["inductance"] = inductance
    c.info["model"] = "inductor2"
    c.info["turns"] = turns
    c.info["width"] = width
    c.info["space"] = space
    c.info["diameter"] = diameter
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


@gf.cell(tags=["IHP", "inductor"])
def inductor3(
    width: float = 2.0,
    space: float = 2.1,
    diameter: float = 25.84,
    resistance: float = 1.386,
    inductance: float = 221.5e-12,
    turns: int = 2,
    blockqrc: bool = True,
    subE: bool = False,
    guardRingType: Literal["none", "nwell", "psub"] = "none",
    guardRingDistance: float = 1.0,
) -> Component:
    """Upstream ``inductor3`` PCell: centre-tapped octagonal inductor.

    Ports ``P1`` (upstream ``LA``), ``P2`` (``LB``) and the centre tap ``P3``
    (``LC``) sit at the feed ends (y = -1); a guard ring tie is port ``TIE``.


    Args:
        width: trace width in um (snapped to 10 nm).
        space: turn spacing in um.
        diameter: inner diameter in um; raised to the minimum for the turns.
        resistance: series resistance in ohm (model parameter).
        inductance: inductance in H (model parameter).
        turns: number of turns.
        blockqrc: draw the NoRCX block over the inductor.
        subE: draw the LBE substrate-etch marker.
        guardRingType: ``"none"``, ``"nwell"`` or ``"psub"`` guard ring.
        guardRingDistance: guard ring distance from the device in um (>= 0.6).
    """
    if not isinstance(turns, int) or turns < 2:
        raise ValueError("inductor3 turns must be an integer >= 2")
    c = Component()
    octagon_inductor(c, True, width, space, diameter, turns, blockqrc, subE)
    add_device_guard_ring(c, guardRingType, guardRingDistance, "TIE")
    c.info["resistance"] = resistance
    c.info["inductance"] = inductance
    c.info["model"] = "inductor3"
    c.info["turns"] = turns
    c.info["width"] = width
    c.info["space"] = space
    c.info["diameter"] = diameter
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
