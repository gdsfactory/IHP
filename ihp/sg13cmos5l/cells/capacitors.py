"""MOM capacitors on the four thin metals Metal1..Metal4 (no MIM).

Upstream cap_cmomi/cap_cmomf: the SG13G2 geometry with the stack topped at
Metal4.
"""

from __future__ import annotations

from typing import Literal

import gdsfactory as gf
from gdsfactory.component import Component

from ihp.sg13cmos5l.derived import sg13cmos5l_schematic
from ihp.sg13g2.cells import capacitors

__all__ = ["cmomf", "cmomi"]

METAL_MAX = 4


def check_metals(name: str, mmin: int, mmax: int) -> None:
    """Reject metals above Metal4."""
    if max(mmin, mmax) > METAL_MAX:
        raise ValueError(f"{name}: SG13CMOS5L has Metal1..Metal{METAL_MAX} only")


@gf.cell(
    basename="sg13cmos5l_cmomi",
    schematic_function=sg13cmos5l_schematic(capacitors.cmomi_schematic),
    tags=["IHP", "capacitor", "mom"],
)
def cmomi(
    width: float = 5.0,
    length: float = 5.0,
    mmin: int = 1,
    mmax: int = METAL_MAX,
    feed: Literal["double", "same", "none"] = "double",
    subblock: bool = False,
) -> Component:
    """Upstream ``cap_cmomi``: SG13G2 ``cmomi`` on Metal1..Metal4.

    Args:
        width: requested Y extent in um; drawn as rows of 0.89 um.
        length: requested X extent (finger length) in um; drawn in 0.84 um steps.
        mmin: bottom metal, 1..4.
        mmax: top metal, 1..4.
        feed: ``"double"``, ``"same"`` or ``"none"`` (see SG13G2 ``cmomi``).
        subblock: add a PWell.block substrate isolation box.
    """
    check_metals("cmomi", mmin, mmax)
    return capacitors.cmomi(width, length, mmin, mmax, feed, subblock).dup()


@gf.cell(
    basename="sg13cmos5l_cmomf",
    schematic_function=sg13cmos5l_schematic(capacitors.cmomf_schematic),
    tags=["IHP", "capacitor", "mom"],
)
def cmomf(
    width: float = 5.0,
    length: float = 5.0,
    mmin: int = 1,
    mmax: int = METAL_MAX,
    subblock: bool = False,
) -> Component:
    """Upstream ``cap_cmomf``: SG13G2 ``cmomf`` on Metal1..Metal4.

    Args:
        width: Y extent in um.
        length: X extent in um.
        mmin: bottom metal, 1..4.
        mmax: top metal, 1..4.
        subblock: add a PWell.block substrate isolation box.
    """
    check_metals("cmomf", mmin, mmax)
    return capacitors.cmomf(width, length, mmin, mmax, subblock).dup()
