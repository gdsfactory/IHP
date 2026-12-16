"""SG13G2 RF material cards.

Read from the vendored ``parasitics/sg13g2_typ.itf`` (permittivity, sheet
resistance) and ``em_stack/SG13G2_FEM_200um.xml`` (conductivity, EPI and
substrate); see :mod:`ihp.common.material_cards`.
"""

from ihp.common.material_cards import (
    BEOL_COMPOSITION_URL,
    EM_REVISION,
    IHP_REVISION,
    PROCESS_SPEC_URL,
    get_material_cards,
)
from ihp.sg13g2.layer_stack import EM_STACK, ITF

MATERIAL_CARDS = get_material_cards("sg13g2", ITF, EM_STACK)

__all__ = [
    "BEOL_COMPOSITION_URL",
    "EM_REVISION",
    "IHP_REVISION",
    "MATERIAL_CARDS",
    "PROCESS_SPEC_URL",
]
