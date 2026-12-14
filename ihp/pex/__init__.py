"""Old import path of :mod:`ihp.sg13g2.pex`: ``import ihp.pex`` returns that same module."""

import sys

import ihp.sg13g2.pex
import ihp.sg13g2.pex.rules

sys.modules[__name__] = ihp.sg13g2.pex
sys.modules[__name__ + ".rules"] = ihp.sg13g2.pex.rules
