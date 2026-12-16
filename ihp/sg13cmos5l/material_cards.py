"""SG13CMOS5L RF material cards.

Read from the vendored ``parasitics/sg13cmos5l_typ.itf`` (permittivity, sheet
resistance) and ``em_stack/SG13CMOS5L_200um.xml`` (conductivity, EPI and
substrate); see :mod:`ihp.common.material_cards`.
"""

from ihp.common.material_cards import get_material_cards
from ihp.sg13cmos5l.layer_stack import EM_STACK, ITF

MATERIAL_CARDS = get_material_cards("sg13cmos5l", ITF, EM_STACK)

__all__ = ["MATERIAL_CARDS"]
