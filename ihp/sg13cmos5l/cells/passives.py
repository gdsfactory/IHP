"""Passives, taps, guard ring, sealring and filler blockage.

SG13CMOS5L has no nBuLay, Metal5, Via4, TopVia2 or TopMetal2: the cells that
draw them in SG13G2 are derived here (see :mod:`ihp.sg13cmos5l.derived`).
"""

from __future__ import annotations

from functools import partial
from typing import Literal

import gdsfactory as gf
from gdsfactory.component import Component

from ihp.sg13cmos5l.derived import sg13cmos5l_schematic, without_layers
from ihp.sg13g2.cells import passives
from ihp.sg13g2.cells.antennas import (
    add_device_guard_ring,
    add_guard_ring,
    add_metal1_port,
)
from ihp.sg13g2.cells.passives import esd_nmos, ptap1

__all__ = [
    "NoFillerStack",
    "esd_nmos",
    "guard_ring",
    "ntap1",
    "ptap1",
    "sealring",
    "svaricap",
]

# Upstream NoFillerStack without the noM5/noTM2 options.
NoFillerStack = partial(passives.NoFillerStack, noM5=False, noTM2=False)


@gf.cell(
    basename="sg13cmos5l_ntap1",
    schematic_function=sg13cmos5l_schematic(passives.ntap1_schematic),
    tags=["IHP", "tap", "n-type"],
)
def ntap1(width: float = 1.0, length: float = 1.0) -> Component:
    """Upstream SG13CMOS5L ``ntap1``: the SG13G2 N+ NWell tap without nBuLay.

    Args:
        width: Width (x) of the tap Activ in micrometers.
        length: Length (y) of the tap Activ in micrometers.
    """
    return without_layers(passives.ntap1(width=width, length=length), ["nBuLaydrawing"])


@gf.cell(basename="sg13cmos5l_sealring", tags=["IHP", "sealring"])
def sealring(
    width: float = 400.0, height: float = 400.0, edge_box: float = 25.0
) -> Component:
    """Upstream SG13CMOS5L ``sealring``: the SG13G2 ring on Metal1..Metal4, TopMetal1.

    Args:
        width: chip size along X in um (upstream ``l``), without ``edge_box``.
        height: chip size along Y in um (upstream ``w``), without ``edge_box``.
        edge_box: margin between the EdgeSeal boundary and the ring in um.
    """
    c = passives.sealring(width=width, height=height, edge_box=edge_box)
    absent = ("Via4", "Metal5", "TopVia2", "TopMetal2")
    return without_layers(c, [f"{layer}drawing" for layer in absent])


@gf.cell(basename="sg13cmos5l_guard_ring", tags=["IHP", "guardring"])
def guard_ring(
    width: float = 3.05,
    height: float = 3.05,
    guardRingType: Literal["nwell", "psub"] = "nwell",
) -> Component:
    """Upstream ``guard_ring`` PCell without nBuLay, centred on the origin.

    Args:
        width: outer ring width in um (>= ``min_guard_ring_span()``).
        height: outer ring height in um (>= ``min_guard_ring_span()``).
        guardRingType: ``"nwell"`` (NWell box only covers the tie) or ``"psub"``.

    Note:
        Port ``B`` (the tie) sits on the bottom Metal1 bar.
    """
    c = Component()
    x1, y1, x2, y2 = add_guard_ring(c, guardRingType, width, height, nbulay=False)
    add_metal1_port(c, "B", x1, y1, x2, y2)
    c.info["type"] = f"{guardRingType}-guard-ring"
    return c


@gf.cell(
    basename="sg13cmos5l_svaricap",
    schematic_function=sg13cmos5l_schematic(passives.svaricap_schematic),
    tags=["IHP", "varicap", "hv"],
)
def svaricap(
    width: float = 3.74,
    length: float = 0.3,
    nf: int = 1,
    guardRingType: Literal["none", "nwell"] = "none",
    guardRingDistance: float = 1.0,
) -> Component:
    """Upstream SG13CMOS5L ``SVaricap``: ThickGateOx marks it instead of nBuLay.

    Args:
        width: finger width in um (upstream choices 3.74 or 9.74).
        length: finger length in um (upstream choices 0.3 or 0.8).
        nf: number of columns (upstream ``Nx``), 1..10.
        guardRingType: ``"none"`` or ``"nwell"`` guard ring.
        guardRingDistance: guard ring distance from the device in um (>= 0.6).
    """
    if not 1 <= nf <= 10:
        raise ValueError(f"svaricap nf={nf} out of range [1, 10]")
    c = Component()
    passives.add_svaricap(c, width, length, nf, nbulay=False)
    add_device_guard_ring(c, guardRingType, guardRingDistance, "TIE", nbulay=False)
    c.info["model"] = "sg13_hv_svaricap"
    c.info["width"] = width
    c.info["length"] = length
    c.info["nf"] = nf
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
