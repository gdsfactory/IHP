"""SG13G2 LayerStack from the vendored ITF, lyd25 and gds2palace EM XML.

See :mod:`ihp.common.stack` for which source gives which number.
"""

from gdsfactory.technology import LayerStack

from ihp.common.stack import build_layer_stack, read_itf, read_lyd25, read_palace_xml
from ihp.sg13g2.config import PATH
from ihp.sg13g2.layers import LAYER

ITF = PATH.module / "parasitics" / "sg13g2_typ.itf"
LYD25 = PATH.module / "klayout" / "tech" / "d25" / "sg13g2_beol.lyd25"
EM_STACK = PATH.module / "em_stack" / "SG13G2_FEM_200um.xml"

__all__ = ["EM_STACK", "ITF", "LAYER_STACK", "LYD25", "get_layer_stack"]


def get_layer_stack() -> LayerStack:
    """Returns the SG13G2 LayerStack: drawn levels plus background dielectrics."""
    return build_layer_stack(
        LAYER, "sg13g2", read_itf(ITF), read_lyd25(LYD25), read_palace_xml(EM_STACK)
    )


LAYER_STACK = get_layer_stack()
