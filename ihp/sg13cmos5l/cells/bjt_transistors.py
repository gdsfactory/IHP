"""Bipolar transistors: SG13CMOS5L has no HBT, only the pnpMPA."""

from __future__ import annotations

import gdsfactory as gf
from gdsfactory.component import Component
from kfactory.schematic import DSchematic

from ihp.sg13cmos5l.derived import without_layers
from ihp.sg13g2.cells import bjt_transistors

__all__ = ["pnpMPA"]


def pnpMPA_schematic(length: float = 2, width: float = 1.0) -> DSchematic:
    """pnpMPA symbol on the SG13CMOS5L ``cornerPNP.lib`` model."""
    s = DSchematic()
    s.info["symbol"] = "pnp"
    s.info["ports"] = [
        {"name": "E", "side": "bottom", "type": "electric"},
        {"name": "B", "side": "left", "type": "electric"},
        {"name": "C", "side": "right", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "pnpMPA",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13cmos5l/models/spice/ngspice/cornerPNP.lib",
            "sections": ["typ", "bcs", "wcs"],
            "port_order": ["C", "B", "E"],
            "params": {},
        },
    ]
    xs = "metal1_routing"
    s.create_port(name="C", cross_section=xs, x=1, y=0, orientation=0)
    s.create_port(name="B", cross_section=xs, x=-1, y=0, orientation=180)
    s.create_port(name="E", cross_section=xs, x=0, y=-1, orientation=270)
    return s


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
