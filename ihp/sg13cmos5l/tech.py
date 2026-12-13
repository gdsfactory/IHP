"""IHP SG13CMOS5L technology: the SG13G2 layer map on a 5-metal stack.

SG13CMOS5L has Metal1..Metal4 and TopMetal1 (TopVia1 connects Metal4 to
TopMetal1), and no Metal5, Via4, MIM, Vmim, TopVia2 or TopMetal2. The layer
map and layer views are SG13G2's (same GDS numbers); only the stack,
cross-sections and connectivity differ.
"""

import sys

from gdsfactory.cross_section import get_cross_sections

from ihp.sg13cmos5l.layer_stack import LAYER_STACK, get_layer_stack
from ihp.sg13g2.tech import (
    LAYER,
    LAYER_VIEWS,
    TECH,
    metal1_routing,
    metal2_routing,
    metal3_routing,
    routing_strategies,
    topmetal1_routing,
)

__all__ = [
    "LAYER",
    "LAYER_STACK",
    "LAYER_VIEWS",
    "TECH",
    "cross_sections",
    "get_layer_stack",
    "metal1_routing",
    "metal2_routing",
    "metal3_routing",
    "metal_routing",
    "routing_strategies",
    "strip",
    "topmetal1_routing",
]

# Routing cross-sections: SG13G2's without TopMetal2. `strip` and
# `metal_routing` (the routing defaults) are the top metal, TopMetal1.
strip = topmetal1_routing
metal_routing = topmetal1_routing
cross_sections = get_cross_sections(sys.modules[__name__])
