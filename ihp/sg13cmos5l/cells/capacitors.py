"""MOM capacitors on the four thin metals Metal1..Metal4 (no MIM)."""

from functools import partial

from ihp.sg13g2.cells import capacitors

# Upstream cap_cmomi/cap_cmomf: the SG13G2 geometry with the stack topped at Metal4.
cmomi = partial(capacitors.cmomi, mmax=4)
cmomf = partial(capacitors.cmomf, mmax=4)

__all__ = ["cmomf", "cmomi"]
