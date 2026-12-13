"""IHP SG13CMOS5L technology: the SG13G2 layer map on a 5-metal stack.

SG13CMOS5L has Metal1..Metal4 and TopMetal1 (TopVia1 connects Metal4 to
TopMetal1), and no Metal5, Via4, MIM, Vmim, TopVia2 or TopMetal2. The layer
map and layer views are SG13G2's (same GDS numbers); only the stack,
cross-sections and connectivity differ.
"""

import sys

from gdsfactory.cross_section import get_cross_sections
from gdsfactory.technology import LayerStack

from ihp.sg13g2 import tech as sg13g2_tech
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

ABSENT_LEVELS = ("via4", "metal5", "mim_diel", "mim", "vmim", "topvia2", "topmetal2")


def get_layer_stack(
    zmin_topvia1: float = 4.55,
    thickness_topvia1: float = 0.85,
    thickness_topmetal1: float = 2.0,
) -> LayerStack:
    """Returns the SG13CMOS5L LayerStack.

    The SG13G2 stack without the absent levels, with TopVia1 on Metal4 and
    TopMetal1 on TopVia1 at the z of the SG13CMOS5L ITF/lyd25, and the
    passivation on TopMetal1. Provisional: the stacks of both flavours are
    rebuilt from the ITF, lyd25 and EM XML later.

    Args:
        zmin_topvia1: TopVia1 bottom z in um.
        thickness_topvia1: TopVia1 thickness in um.
        thickness_topmetal1: TopMetal1 thickness in um.
    """
    layers = {
        name: level
        for name, level in sg13g2_tech.get_layer_stack().layers.items()
        if name not in ABSENT_LEVELS
    }
    zmin_topmetal1 = round(zmin_topvia1 + thickness_topvia1, 6)
    updates = {
        "topvia1": {"zmin": zmin_topvia1, "thickness": thickness_topvia1},
        "topmetal1": {"zmin": zmin_topmetal1, "thickness": thickness_topmetal1},
        "passiv": {"zmin": round(zmin_topmetal1 + thickness_topmetal1, 6)},
    }
    for name, update in updates.items():
        layers[name] = layers[name].model_copy(update=update)
    return LayerStack(layers=layers)


LAYER_STACK = get_layer_stack()

# Routing cross-sections: SG13G2's without TopMetal2. `strip` and
# `metal_routing` (the routing defaults) are the top metal, TopMetal1.
strip = topmetal1_routing
metal_routing = topmetal1_routing
cross_sections = get_cross_sections(sys.modules[__name__])
