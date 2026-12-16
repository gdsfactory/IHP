"""Old import path of :mod:`ihp.sg13g2.lvs`: ``import ihp.lvs`` returns that same module."""

import sys

import ihp.sg13g2.lvs
import ihp.sg13g2.lvs.rules

sys.modules[__name__] = ihp.sg13g2.lvs
sys.modules[__name__ + ".rules"] = ihp.sg13g2.lvs.rules
