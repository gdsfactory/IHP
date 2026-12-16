"""gfpex parasitic-extraction rules for IHP SG13CMOS5L (see :mod:`ihp.sg13cmos5l.pex.rules`).

The rules are a ``gfschema.Technology`` for ``gfpex``; importing ``ihp.sg13cmos5l`` never imports this package.
"""

from ihp.sg13cmos5l.pex.rules import DEFAULT_PEX_RULES_CONFIG

__all__ = ["DEFAULT_PEX_RULES_CONFIG"]
