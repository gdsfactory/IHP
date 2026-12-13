"""RF material cards of the SG13CMOS5L stack.

The subset of the SG13G2 cards (:mod:`ihp.sg13g2.material_cards`) whose layers
SG13CMOS5L has: no Metal5, Via4, MIM, Vmim, TopVia2 or TopMetal2.
"""

from ihp.sg13g2.material_cards import MATERIAL_CARDS as SG13G2_MATERIAL_CARDS

ABSENT_LAYERS = ("metal5", "via4", "mim", "vmim", "topvia2", "topmetal2")

MATERIAL_CARDS = {
    name: card
    for name, card in SG13G2_MATERIAL_CARDS.items()
    if not name.endswith(ABSENT_LAYERS)
}

__all__ = ["MATERIAL_CARDS"]
