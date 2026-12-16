"""gfpex parasitic-extraction rules for IHP SG13G2 (see :mod:`ihp.sg13g2.pex.rules`).

The rules are a ``gfschema.Technology`` for ``gfpex``; importing ``ihp`` never imports this package.
"""

from ihp.sg13g2.pex.rules import DEFAULT_PEX_RULES_CONFIG, build_pex_rules

__all__ = ["DEFAULT_PEX_RULES_CONFIG", "build_pex_rules"]
