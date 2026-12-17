"""MOSFETs (SG13G2 cells on the SG13CMOS5L model libraries)."""

from ihp.sg13cmos5l.derived import sg13cmos5l_cell
from ihp.sg13g2.cells import fet_transistors

__all__ = ["nmos", "nmos_hv", "pmos", "pmos_hv"]

nmos = sg13cmos5l_cell(fet_transistors.nmos)
pmos = sg13cmos5l_cell(fet_transistors.pmos)
nmos_hv = sg13cmos5l_cell(fet_transistors.nmos_hv)
pmos_hv = sg13cmos5l_cell(fet_transistors.pmos_hv)
