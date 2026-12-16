"""Cross-check with the vendored upstream KLayout LVS deck (``ihp/<flavour>/klayout/lvs/<flavour>.lvs``).

The deck is the DSL script ``run_lvs.py`` hands to ``klayout -b -r`` (its README); ``run_lvs.py`` itself reads
the IHP-Open-PDK ``versions.txt``, which is not vendored, so the test runs the deck the same way directly. The
stdcell library ships no CDL here, so the inverter's reference is its two transistors, hand-written.

The klayout application is ``$KLAYOUT_BIN``, else ``klayout`` on PATH, else the macOS app bundle; without one
(e.g. Linux CI without klayout on PATH) the tests skip.
"""

from __future__ import annotations

import importlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

# the pip klayout module is the Python API only: the deck's Ruby LVS DSL needs the klayout application
MACOS_KLAYOUT = Path("/Applications/KLayout/klayout.app/Contents/MacOS/klayout")
KLAYOUT = (
    os.environ.get("KLAYOUT_BIN")
    or shutil.which("klayout")
    or (str(MACOS_KLAYOUT) if MACOS_KLAYOUT.exists() else None)
)
pytestmark = pytest.mark.skipif(
    KLAYOUT is None,
    reason="no klayout binary (the pip klayout module cannot run the deck's Ruby LVS DSL)",
)

FLAVOURS = ("sg13g2", "sg13cmos5l")
INVERTER_CDL = """.SUBCKT {name} A VDD VSS Y
MN0 Y A VSS VSS sg13_lv_nmos w=0.74u l=0.13u ng=1 m=1
MP0 Y A VDD VDD sg13_lv_pmos w=1.12u l=0.13u ng=1 m=1
.ENDS
"""
NMOS_CDL = """.SUBCKT {name} D G S
MN0 D G S sub! sg13_lv_nmos w=0.15u l=0.13u ng=1 m=1
.ENDS
"""


def klayout_lvs(
    flavour: str, component, cdl: str, tmp_path: Path, *switches: str
) -> str:
    """The deck's log of *component* (GDS) against *cdl* (formatted with the cell name)."""
    layout, netlist = tmp_path / "layout.gds", tmp_path / "netlist.cdl"
    component.write_gds(layout)
    netlist.write_text(cdl.format(name=component.name))
    deck = (
        Path(importlib.import_module(f"ihp.{flavour}").__file__).parent
        / "klayout"
        / "lvs"
    )
    run = subprocess.run(
        [
            str(KLAYOUT),
            "-b",
            "-r",
            str(deck / f"{flavour}.lvs"),
            *(
                argument
                for switch in (
                    f"input={layout}",
                    f"schematic={netlist}",
                    f"topcell={component.name}",
                    f"report={tmp_path / 'report.lvsdb'}",
                    "run_mode=flat",
                    *switches,
                )
                for argument in ("-rd", switch)
            ),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return run.stdout + run.stderr


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_inverter_matches_deck(flavour: str, tmp_path: Path) -> None:
    package = importlib.import_module(f"ihp.{flavour}")
    package.PDK.activate()
    log = klayout_lvs(
        flavour, getattr(package.cells, f"{flavour}_inv_1")(), INVERTER_CDL, tmp_path
    )
    assert "Congratulations! Netlists match." in log, log[-2000:]


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_nmos_matches_deck(flavour: str, tmp_path: Path) -> None:
    """A bare nmos PCell: its pins draw no text, so the deck can't name the top ports (ignored here)."""
    package = importlib.import_module(f"ihp.{flavour}")
    package.PDK.activate()
    log = klayout_lvs(
        flavour,
        package.cells.nmos(),
        NMOS_CDL,
        tmp_path,
        "ignore_top_ports_mismatch=true",
    )
    assert "Congratulations! Netlists match." in log, log[-2000:]
