"""IHP SG13CMOS5L PDK flavour: SG13G2's CMOS on a 5-metal stack.

Metal1..Metal4 and TopMetal1 (TopVia1 connects Metal4 to TopMetal1); no
HBT, MIM, inductor, Schottky or isolation box.
"""

from typing import cast

from gdsfactory.get_factories import get_cells
from gdsfactory.typings import ConnectivitySpec

from ihp.common import IhpPdk
from ihp.sg13cmos5l import cells, tech
from ihp.sg13cmos5l.config import PATH
from ihp.sg13cmos5l.material_cards import MATERIAL_CARDS
from ihp.sg13cmos5l.models import models
from ihp.sg13cmos5l.tech import (
    LAYER,
    LAYER_STACK,
    LAYER_VIEWS,
    cross_sections,
    routing_strategies,
)

components = cells

__all__ = [
    "LAYER",
    "MATERIAL_CARDS",
    "PATH",
    "PDK",
    "cells",
    "components",
    "connectivity",
    "cross_sections",
    "tech",
]

# SG13G2's connectivity (see ``ihp.sg13g2``) without Via4/Metal5/TopVia2/TopMetal2:
# TopVia1 connects Metal4 to TopMetal1.
connectivity = cast(
    list[ConnectivitySpec],
    [
        ("GatPolydrawing", "Contdrawing", "Metal1drawing"),
        ("Activdrawing", "Contdrawing", "Metal1drawing"),
        ("Metal1drawing", "Via1drawing", "Metal2drawing"),
        ("Metal2drawing", "Via2drawing", "Metal3drawing"),
        ("Metal3drawing", "Via3drawing", "Metal4drawing"),
        ("Metal4drawing", "TopVia1drawing", "TopMetal1drawing"),
    ],
)

PDK = IhpPdk(
    name="IHP_SG13CMOS5L",
    cells=get_cells(cells),
    cross_sections=cross_sections,
    models=models,
    layers=LAYER,
    layer_stack=LAYER_STACK,
    layer_views=LAYER_VIEWS,
    connectivity=connectivity,
    routing_strategies=routing_strategies,
    material_cards=MATERIAL_CARDS,
)
