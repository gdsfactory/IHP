"""Mixer5GHz layout, built from Mixer5GHz.gsch as GDSFactory+'s Build does.

The devices are the schematic's (sizes from the SPICE netlist) at the
schematic's positions, one grid step = 25 um. The schematic's wires are not
layout routes yet, so the nets are left open (GDSFactory+ logs each one as an
unrouted connection).
"""

from __future__ import annotations

from pathlib import Path

import gdsfactory as gf
from gdsfactoryplus.dschematic_to_gds import materialize_dschematic
from gdsfactoryplus.nyancir_to_dschematic import nyancir_to_dschematic

GSCH = Path(__file__).with_suffix(".gsch")


@gf.cell
def mixer5ghz() -> gf.Component:
    """Return the Mixer5GHz devices placed as in Mixer5GHz.gsch, unrouted."""
    schematic = nyancir_to_dschematic(str(GSCH), "ihp.PDK", kcl=gf.kcl)
    layout, _unrouted = materialize_dschematic(
        schematic.top,
        kcl=schematic.kcl,
        schem_name=schematic.schem_name,
        factories=schematic.factories,
    )
    c = gf.Component()
    ref = c << layout
    c.add_ports(ref.ports)
    return c
