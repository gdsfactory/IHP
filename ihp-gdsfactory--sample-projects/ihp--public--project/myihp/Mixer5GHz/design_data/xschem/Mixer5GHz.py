"""Build the Mixer5GHz layout from Mixer5GHz.gsch, as GDSFactory+'s Build does.

The devices are the schematic's (sizes from the SPICE netlist) at the
schematic's positions, one grid step = 25 um. The schematic's wires are not
layout routes yet, so the nets are left open; GDSFactory+ lists each one as an
"Unrouted connection dropped" warning.

    uv run python myihp/Mixer5GHz/design_data/xschem/Mixer5GHz.py [out.gds]
"""

from __future__ import annotations

import sys
from pathlib import Path

from gdsfactoryplus.dschematic_to_gds import dschematic_to_gds
from gdsfactoryplus.nyancir_to_dschematic import nyancir_to_dschematic

GSCH = Path(__file__).with_suffix(".gsch")


def build(gds: Path = Path("build/Mixer5GHz.gds")) -> tuple[Path, list[str]]:
    """Write the layout to ``gds``; return its path and the open nets."""
    gds.parent.mkdir(parents=True, exist_ok=True)
    result = nyancir_to_dschematic(str(GSCH), "ihp.PDK")
    return dschematic_to_gds(
        result.top,
        str(gds),
        kcl=result.kcl,
        schem_name=result.schem_name,
        factories=result.factories,
    )


if __name__ == "__main__":
    path, unrouted = build(*map(Path, sys.argv[1:2]))
    print(f"wrote {path} ({len(unrouted)} nets left unrouted)")
