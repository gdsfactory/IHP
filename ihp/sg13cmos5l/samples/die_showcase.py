"""SG13CMOS5L showcase die: every cell of the flavour on one tapeout-style die.

Example::

    from ihp.sg13cmos5l.samples.die_showcase import die_showcase

    die_showcase().plot()
"""

import gdsfactory as gf

import ihp.sg13cmos5l
from ihp.common.showcase import ensure_active, showcase_die

# Cells left out of the die, with the reason.
SKIPPED = {
    "pack_doe": "needs a doe component and its settings",
    "pack_doe_grid": "needs a doe component and its settings",
}


def die_showcase() -> gf.Component:
    """Sealring, IO ring and every other SG13CMOS5L cell at its defaults, by family.

    Activates the SG13CMOS5L PDK (unless active): the die is built from its cells.
    """
    ensure_active(ihp.sg13cmos5l)
    return sg13cmos5l_die_showcase()


@gf.cell
def sg13cmos5l_die_showcase() -> gf.Component:
    """The cached die of :func:`die_showcase` (needs the SG13CMOS5L PDK active)."""
    return showcase_die(ihp.sg13cmos5l, SKIPPED)
