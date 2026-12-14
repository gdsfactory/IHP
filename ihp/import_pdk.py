"""Old import path of :mod:`ihp.sg13g2.import_pdk`: ``import ihp.import_pdk`` returns that same module."""

import sys

import ihp.sg13g2.import_pdk

sys.modules[__name__] = ihp.sg13g2.import_pdk
