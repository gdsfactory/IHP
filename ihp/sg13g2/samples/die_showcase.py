"""SG13G2 showcase die: every cell of the flavour on one tapeout-style die.

Example::

    from ihp.sg13g2.samples.die_showcase import die_showcase

    die_showcase().plot()
"""

import gdsfactory as gf

import ihp.sg13g2
from ihp.common.showcase import ensure_active, showcase_die

# Cells left out of the die, with the reason.
SKIPPED = {
    "cmom": "deprecated alias of cmomi (warns on every call)",
    "pack_doe": "needs a doe component and its settings",
    "pack_doe_grid": "needs a doe component and its settings",
}


def die_showcase() -> gf.Component:
    """Sealring, IO ring and every other SG13G2 cell at its defaults, by family.

    Activates the SG13G2 PDK (unless active): the die is built from its cells.
    """
    ensure_active(ihp.sg13g2)
    return sg13g2_die_showcase()


@gf.cell
def sg13g2_die_showcase() -> gf.Component:
    """The cached die of :func:`die_showcase` (needs the SG13G2 PDK active)."""
    return showcase_die(ihp.sg13g2, SKIPPED)
