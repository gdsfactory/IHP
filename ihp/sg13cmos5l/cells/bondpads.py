"""Bond pads on the SG13CMOS5L stack: the pad is on TopMetal1."""

from __future__ import annotations

import math
from typing import Literal

import gdsfactory as gf
from gdsfactory.add_pins import add_electrical_pins

from ihp.sg13cmos5l.derived import sg13cmos5l_schematic
from ihp.sg13g2.cells import bondpads
from ihp.sg13g2.cells.antennas import GridFix as tog

__all__ = ["bondpad"]

BONDPAD_METALS = ("Metal1", "Metal2", "Metal3", "Metal4", "TopMetal1")
# Cut above each stacked metal: (layer, size, distance) from sg13cmos5l_tech.json
# (V1_a/V1_b, Vn_a/Vn_b, TV1_a/TV1_d).
BONDPAD_CUTS = (
    ("Via1", 0.19, 0.22),
    ("Via2", 0.19, 0.22),
    ("Via3", 0.19, 0.22),
    ("TopVia1", 0.42, 0.42),
)
# Upstream ring width: Pad_gR + sqrt(2) * Vn_a / 2.
BONDPAD_STRIPE = tog(1.4 + math.sqrt(2) * 0.19 * 0.5)


@gf.cell(
    basename="sg13cmos5l_bondpad",
    schematic_function=sg13cmos5l_schematic(bondpads.bondpad_schematic),
    tags=["IHP", "bondpad"],
)
def bondpad(
    shape: Literal["octagon", "square", "circle"] = "octagon",
    diameter: float = 80.0,
    stack: bool = True,
    flip_chip: bool = False,
    hwquota: float = 1.0,
    top_metal: Literal["TM1"] = "TM1",
    bottom_metal: Literal["1", "2", "3", "4"] = "3",
    add_filler_ex: bool = False,
    pad_type: Literal["bondpad", "probepad"] = "bondpad",
    pass_encl: float = 2.1,
) -> gf.Component:
    """Upstream SG13CMOS5L ``bondpad`` PCell, centred on the origin.

    The pad sits on TopMetal1; with ``stack`` every metal from
    ``bottom_metal`` up to Metal4 draws a ring connected by via rings.

    Args:
        shape: ``"octagon"``, ``"square"`` or ``"circle"``.
        diameter: pad size in um (across flats for octagon and square).
        stack: draw the metal/via ring stack below the pad.
        flip_chip: flip-chip pad (dfpad.sbump, 10 um passivation enclosure).
        hwquota: height/width ratio (circles need 1.0).
        top_metal: pad metal, always ``"TM1"``.
        bottom_metal: lowest stacked metal, ``"1"``..``"4"``.
        add_filler_ex: add the nofill keep-out (pad + 10 um) on every layer.
        pad_type: ``"bondpad"`` (draws dfpad) or ``"probepad"``.
        pass_encl: probe pad passivation enclosure in um.
    """
    if top_metal != "TM1":
        raise ValueError(f"SG13CMOS5L bondpads are on TM1, got {top_metal!r}")
    c = gf.Component()
    bondpads.add_bondpad(
        c,
        BONDPAD_METALS,
        BONDPAD_CUTS,
        BONDPAD_STRIPE,
        int(bottom_metal),
        shape=shape,
        diameter=diameter,
        stack=stack,
        flip_chip=flip_chip,
        hwquota=hwquota,
        add_filler_ex=add_filler_ex,
        pad_type=pad_type,
        pass_encl=pass_encl,
    )
    c.info["shape"] = shape
    c.info["diameter"] = diameter
    c.info["top_metal"] = top_metal
    add_electrical_pins(c, port_pin_mapping={"pad": ["pad"]})
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
