"""IHP PDK.

Backwards-compatible shim: the code lives in the ``ihp.sg13g2`` flavour, and
``import ihp`` re-exports it so existing ``ihp.*`` imports keep working.
"""

import sys

import ihp.sg13g2.models.sax  # noqa: F401  (aliased as `ihp.models.sax` below)
from ihp.sg13g2 import *  # noqa: F403
from ihp.sg13g2 import (
    LAYER,
    MATERIAL_CARDS,
    PATH,
    PDK,
    cells,
    components,
    cross_sections,
    tech,
)

# Names the old flat `ihp` namespace carried outside its `__all__`.
from ihp.sg13g2 import LAYER_STACK as LAYER_STACK
from ihp.sg13g2 import LAYER_VIEWS as LAYER_VIEWS
from ihp.sg13g2 import IhpPdk as IhpPdk
from ihp.sg13g2 import connectivity as connectivity
from ihp.sg13g2 import models as models
from ihp.sg13g2 import routing_strategies as routing_strategies

__version__ = "3.0.0"
__all__ = [
    "PATH",
    "components",
    "tech",
    "LAYER",
    "cells",
    "cross_sections",
    "PDK",
    "MATERIAL_CARDS",
    "__version__",
]

# Old import paths (`ihp.cells.fet_transistors`, `ihp.tech`, ...) must return the
# SAME module objects as `ihp.sg13g2.*`; importing them anew would register every
# cell twice. Alias each already-imported flavour module under its old name, and
# expose top-level ones (`ihp.config`, ...) as attributes like before. The lazy
# ones (`ihp.lvs`, `ihp.pex`, `ihp.samples`, `ihp.import_pdk`) are stub modules.
for name, module in list(sys.modules.items()):
    if name.startswith("ihp.sg13g2."):
        old_name = name.removeprefix("ihp.sg13g2.")
        sys.modules.setdefault("ihp." + old_name, module)
        if "." not in old_name:
            globals().setdefault(old_name, module)
del name, module, old_name
