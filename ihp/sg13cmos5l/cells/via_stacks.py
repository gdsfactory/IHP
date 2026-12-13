"""Via stacks on the SG13CMOS5L stack: TopVia1 connects Metal4 to TopMetal1."""

from __future__ import annotations

import gdsfactory as gf
from gdsfactory.component import Component

from ihp.sg13g2.cells.via_stacks import UPSTREAM_VIAS, add_via_stack, via_array

__all__ = ["via_array", "via_stack"]

BEOL_ORDER = ("Metal1", "Metal2", "Metal3", "Metal4", "TopMetal1")
# SG13G2's upstream via table for the SG13CMOS5L metals; TopVia1 sits on Metal4
# with the rules it has on Metal5 (sg13_tech_info SG13G2_VIA_M4_TM1).
UPSTREAM_VIAS_SG13CMOS5L = {
    (bottom, cut, top): rules
    for (bottom, cut, top), rules in UPSTREAM_VIAS.items()
    if {bottom, top} <= {"Activ", "GatPoly", *BEOL_ORDER}
} | {
    ("Metal4", "TopVia1", "TopMetal1"): UPSTREAM_VIAS[
        ("Metal5", "TopVia1", "TopMetal1")
    ]
}


@gf.cell(basename="sg13cmos5l_via_stack", tags=["IHP", "via", "stack"])
def via_stack(
    bottom_layer: str = "Metal1",
    top_layer: str = "Metal2",
    size: tuple[float, float] | None = (10.0, 10.0),
    vn_columns: int = 2,
    vn_rows: int = 2,
    vt1_columns: int = 1,
    vt1_rows: int = 1,
) -> Component:
    """Create a via stack connecting multiple metal layers.

    bottom_layer can be Activ, GatPoly, or any metal (Metal1-TopMetal1).
    Activ and GatPoly connect to Metal1 through Cont; they are independent
    paths and must not appear together in the same stack.

    Args:
        bottom_layer: Bottom layer name (Activ, GatPoly, or Metal1-TopMetal1).
        top_layer: Top metal layer name (Metal1-TopMetal1).
        size: Size of the metal stack (width, height) in micrometers. ``None``
            draws the upstream ``via_stack`` PyCell instead: every metal is
            sized from its via arrays and the design-rule enclosures.
        vn_columns: Number of columns for normal vias (Cont, Via1-Via3).
        vn_rows: Number of rows for normal vias.
        vt1_columns: Number of columns for TopVia1.
        vt1_rows: Number of rows for TopVia1.
    """
    c = Component()
    add_via_stack(
        c,
        BEOL_ORDER,
        bottom_layer,
        top_layer,
        size,
        {"TopVia1": (vt1_columns, vt1_rows)}
        | dict.fromkeys(("Cont", "Via1", "Via2", "Via3"), (vn_columns, vn_rows)),
        {
            name: (f"{name}drawing", f"{name}pin")
            for name in ("Activ", "GatPoly", *BEOL_ORDER)
        },
        {cut: f"{cut}drawing" for cut in ("Cont", "Via1", "Via2", "Via3", "TopVia1")},
        UPSTREAM_VIAS_SG13CMOS5L,
    )
    return c
