"""Routing wires on TopMetal1, the top metal (SG13G2 cells).

The cross-section is spelled out so each cell name differs from the SG13G2
cell of the same defaults, whose `strip`/`metal_routing` is TopMetal2.
"""

from functools import partial

from ihp.sg13g2.cells import waveguides

TOP_METAL = "topmetal1_routing"

straight = partial(waveguides.straight, cross_section=TOP_METAL)
bend_euler = partial(waveguides.bend_euler, cross_section=TOP_METAL)
bend_s = partial(waveguides.bend_s, cross_section=TOP_METAL)
wire_corner = partial(waveguides.wire_corner, cross_section=TOP_METAL)
wire_corner45 = partial(waveguides.wire_corner45, cross_section=TOP_METAL)
straight_metal = partial(waveguides.straight_metal, cross_section=TOP_METAL)
bend_metal = partial(waveguides.bend_metal, cross_section=TOP_METAL)
bend_s_metal = partial(waveguides.bend_s_metal, cross_section=TOP_METAL)

__all__ = [
    "bend_euler",
    "bend_metal",
    "bend_s",
    "bend_s_metal",
    "straight",
    "straight_metal",
    "wire_corner",
    "wire_corner45",
]
