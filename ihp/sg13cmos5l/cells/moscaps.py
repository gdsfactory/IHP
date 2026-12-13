"""MOS capacitors (SG13G2 cells on the SG13CMOS5L model libraries)."""

from ihp.sg13cmos5l.derived import sg13cmos5l_cell
from ihp.sg13g2.cells import moscaps

__all__ = ["moscap_n", "moscap_p"]

moscap_n = sg13cmos5l_cell(moscaps.moscap_n)
moscap_p = sg13cmos5l_cell(moscaps.moscap_p)
