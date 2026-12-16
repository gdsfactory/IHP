"""Helpers deriving SG13CMOS5L cells from SG13G2 ones.

Upstream derives most SG13CMOS5L PyCells from the SG13G2 ones by deleting the
shapes on layers the process lacks; :func:`without_layers` does the same to
a gdsfactory cell.

Every SG13CMOS5L cell with a schematic is a cell of its own, named
``sg13cmos5l_<name>`` (``basename``), whose schematic points at the
SG13CMOS5L model libraries (:func:`sg13cmos5l_schematic`);
:func:`sg13cmos5l_cell` re-registers an unchanged SG13G2 cell that way. The
distinct name also keeps the kfactory layout cache, which returns an
existing cell of the same name, from mixing the two flavours.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterable
from typing import Any

import gdsfactory as gf
import kfactory as kf
from kfactory.schematic import DSchematic

from ihp.common.model_libraries import retarget_models


def without_layers(component: gf.Component, layers: Iterable[str]) -> gf.Component:
    """Return a flat copy of ``component`` without shapes on ``layers``."""
    c = component.dup()
    c.flatten()
    c.remove_layers(list(layers), recursive=False)
    return c


def sg13cmos5l_schematic(
    schematic_function: Callable[..., DSchematic],
) -> Callable[..., DSchematic]:
    """Wrap an SG13G2 schematic function to use the SG13CMOS5L model libraries.

    Only the sections the SG13CMOS5L library defines are kept (see
    :func:`ihp.common.model_libraries.retarget_models`).
    """

    @functools.wraps(schematic_function)
    def schematic(*args, **kwargs) -> DSchematic:
        s = schematic_function(*args, **kwargs)
        return retarget_models(s, "sg13g2", "sg13cmos5l")

    return schematic


def sg13cmos5l_cell(cell: Callable[..., Any]) -> Callable[..., Any]:
    """Re-register the SG13G2 cell ``cell`` as SG13CMOS5L ``sg13cmos5l_<name>``.

    Same geometry and arguments; the schematic, if any, uses the SG13CMOS5L
    model libraries.
    """
    factory = kf.kcl.factories[cell.__name__]
    schematic = None
    if factory.schematic_driven():
        schematic = sg13cmos5l_schematic(factory.get_schematic)
    return gf.cell(
        cell.__wrapped__,
        basename=f"sg13cmos5l_{cell.__name__}",
        schematic_function=schematic,
        tags=sorted(factory.tags),
    )
