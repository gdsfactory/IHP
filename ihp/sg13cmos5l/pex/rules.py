"""Default gfpex parasitic-extraction rules for IHP SG13CMOS5L: the SG13G2 builder on the vendored
``sg13cmos5l_typ.itf`` (Metal1..Metal4, TopVia1, TopMetal1). See :mod:`ihp.sg13g2.pex.rules` for the provenance
tags and units; every value is read from the ITF at import.
"""

from __future__ import annotations

from ihp.sg13cmos5l.layer_stack import ITF
from ihp.sg13g2.pex.rules import build_pex_rules

__all__ = ["DEFAULT_PEX_RULES_CONFIG"]

DEFAULT_PEX_RULES_CONFIG = build_pex_rules(ITF, "sg13cmos5l")
