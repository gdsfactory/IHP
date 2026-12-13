"""Antenna diodes: ``dpantenna``'s NWell guard ring has no nBuLay here."""

from __future__ import annotations

from typing import Literal

import gdsfactory as gf
from gdsfactory.component import Component

from ihp.sg13cmos5l.derived import sg13cmos5l_cell, sg13cmos5l_schematic, without_layers
from ihp.sg13g2.cells import antennas
from ihp.sg13g2.cells.antennas import add_device_guard_ring

__all__ = ["dantenna", "dpantenna"]

dantenna = sg13cmos5l_cell(antennas.dantenna)


@gf.cell(
    basename="sg13cmos5l_dpantenna",
    schematic_function=sg13cmos5l_schematic(antennas.dpantenna_schematic),
    tags=["IHP", "diode", "antenna"],
)
def dpantenna(
    width: float = 0.78,
    length: float = 0.78,
    addRecLayer: Literal["t", "f"] = "t",
    guardRingType: Literal["none", "nwell"] = "none",
    guardRingDistance: float = 1.0,
) -> Component:
    """SG13G2 ``dpantenna`` with the SG13CMOS5L guard ring (no nBuLay).

    Args:
        width: Width of the antenna rectangle in microns.
        length: Length of the antenna rectangle in microns.
        addRecLayer: ``"t"`` adds the diode recognition layer.
        guardRingType: ``"none"`` or ``"nwell"`` guard ring.
        guardRingDistance: guard ring distance from the device in um.
    """
    core = antennas.dpantenna(width=width, length=length, addRecLayer=addRecLayer)
    c = without_layers(core, [])
    add_device_guard_ring(c, guardRingType, guardRingDistance, "2", nbulay=False)
    return c
