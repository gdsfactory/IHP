"""Old import path of ``ihp.sg13g2.samples``: ``ihp.samples.<name>`` returns the same modules."""

import importlib
import pkgutil
import sys

import ihp.sg13g2.samples

for info in pkgutil.iter_modules(ihp.sg13g2.samples.__path__):
    sys.modules[f"{__name__}.{info.name}"] = importlib.import_module(
        f"ihp.sg13g2.samples.{info.name}"
    )
sys.modules[__name__] = ihp.sg13g2.samples
