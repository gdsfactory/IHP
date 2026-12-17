"""RF MOSFETs (SG13G2 cells on the SG13CMOS5L model libraries)."""

from ihp.sg13cmos5l.derived import sg13cmos5l_cell
from ihp.sg13g2.cells import rf_transistors

__all__ = ["rfnmos", "rfnmos_hv", "rfpmos", "rfpmos_hv"]

rfnmos = sg13cmos5l_cell(rf_transistors.rfnmos)
rfpmos = sg13cmos5l_cell(rf_transistors.rfpmos)
rfnmos_hv = sg13cmos5l_cell(rf_transistors.rfnmos_hv)
rfpmos_hv = sg13cmos5l_cell(rf_transistors.rfpmos_hv)
