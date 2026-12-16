"""ESD protection diodes (SG13G2 cells on the SG13CMOS5L model libraries)."""

from ihp.sg13cmos5l.derived import sg13cmos5l_cell
from ihp.sg13g2.cells import esd

__all__ = ["diodevdd_2kv", "diodevdd_4kv", "diodevss_2kv", "diodevss_4kv"]

diodevdd_2kv = sg13cmos5l_cell(esd.diodevdd_2kv)
diodevdd_4kv = sg13cmos5l_cell(esd.diodevdd_4kv)
diodevss_2kv = sg13cmos5l_cell(esd.diodevss_2kv)
diodevss_4kv = sg13cmos5l_cell(esd.diodevss_4kv)
