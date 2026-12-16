"""Resistors (SG13G2 cells on the SG13CMOS5L model libraries)."""

from ihp.sg13cmos5l.derived import sg13cmos5l_cell
from ihp.sg13g2.cells import resistors

__all__ = ["rhigh", "rppd", "rsil"]

rsil = sg13cmos5l_cell(resistors.rsil)
rppd = sg13cmos5l_cell(resistors.rppd)
rhigh = sg13cmos5l_cell(resistors.rhigh)
