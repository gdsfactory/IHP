"""Helpers deriving SG13CMOS5L cells from SG13G2 ones.

Upstream derives most SG13CMOS5L PyCells from the SG13G2 ones by deleting the
shapes on layers the process lacks; :func:`without_layers` does the same to
a gdsfactory cell.

A derived cell differs in geometry from the SG13G2 cell of the same
arguments, so it is decorated with ``basename="sg13cmos5l_<name>"``: the
kfactory layout cache returns an existing cell of the same name, and both
flavours can be loaded in one process.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterable

import gdsfactory as gf
from kfactory.schematic import DSchematic


def without_layers(component: gf.Component, layers: Iterable[str]) -> gf.Component:
    """Return a flat copy of ``component`` without shapes on ``layers``."""
    c = component.dup()
    c.flatten()
    c.remove_layers(list(layers), recursive=False)
    return c


def sg13cmos5l_schematic(
    schematic_function: Callable[..., DSchematic],
) -> Callable[..., DSchematic]:
    """Wrap an SG13G2 schematic function to use the SG13CMOS5L model libraries."""

    @functools.wraps(schematic_function)
    def schematic(*args, **kwargs) -> DSchematic:
        s = schematic_function(*args, **kwargs)
        for model in s.info["models"]:
            model["library"] = model["library"].replace(
                "ihp/sg13g2/", "ihp/sg13cmos5l/"
            )
        return s

    return schematic
