"""SG13CMOS5L LayerStack from the vendored ITF, lyd25 and gds2palace EM XML.

Metal1..Metal4, TopVia1 on Metal4 and TopMetal1; no Metal5, MIM, TopVia2 or
TopMetal2 (absent from its ITF and lyd25). See :mod:`ihp.common.stack`.
"""

from gdsfactory.technology import LayerStack

from ihp.common.stack import build_layer_stack, read_itf, read_lyd25, read_palace_xml
from ihp.sg13cmos5l.config import PATH
from ihp.sg13g2.layers import LAYER

ITF = PATH.module / "parasitics" / "sg13cmos5l_typ.itf"
LYD25 = PATH.tech / "d25" / "sg13cmos5l_beol.lyd25"
EM_STACK = PATH.module / "em_stack" / "SG13CMOS5L_200um.xml"

__all__ = ["EM_STACK", "ITF", "LAYER_STACK", "LYD25", "get_layer_stack"]


def get_layer_stack() -> LayerStack:
    """Returns the SG13CMOS5L LayerStack: drawn levels plus background dielectrics."""
    return build_layer_stack(
        LAYER,
        "sg13cmos5l",
        read_itf(ITF),
        read_lyd25(LYD25),
        read_palace_xml(EM_STACK),
    )


LAYER_STACK = get_layer_stack()
