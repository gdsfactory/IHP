"""Bipolar transistors: SG13CMOS5L has no HBT, only the pnpMPA."""

from __future__ import annotations

import gdsfactory as gf
from gdsfactory.component import Component
from kfactory.schematic import DSchematic

from ihp.sg13cmos5l.derived import without_layers
from ihp.sg13g2.cells import bjt_transistors
from ihp.sg13g2.cells.geometry import schematic_for_device

__all__ = ["pnpMPA"]


def pnpMPA_schematic(length: float = 2, width: float = 1.0) -> DSchematic:
    """pnpMPA symbol on the SG13CMOS5L ``cornerPNP.lib`` model."""
    return schematic_for_device(
        model="pnpMPA",
        library="cornerPNP.lib",
        ports={"C": "right", "B": "left", "E": "bottom"},
        params={},
        sections=["typ", "bcs", "wcs"],
        symbol="pnp",
        vacask=False,
        flavour="sg13cmos5l",
    )


@gf.cell(
    basename="sg13cmos5l_pnpMPA",
    schematic_function=pnpMPA_schematic,
    tags=["IHP", "bjt", "pnp"],
)
def pnpMPA(length: float = 2, width: float = 1.0) -> Component:
    """Upstream SG13CMOS5L ``pnpMPA``: the SG13G2 layout without nBuLay.

    Args:
        length: Length of the transistor, in microns.
        width: Width of the transistor, in microns (SG13CMOS5L default 1.0).
    """
    c = bjt_transistors.pnpMPA(length=length, width=width)
    return without_layers(c, ["nBuLaydrawing"])
