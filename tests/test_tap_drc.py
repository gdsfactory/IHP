"""The inverter tutorial's body taps (ptap1, ntap1) pass drcgen's IHP rules.

drcgen (doplaydo/drctesting) pins its own kfactory, so it runs from its checkout through
notebooks/run_drcgen.py; the test is skipped without one (set DRCTESTING_PROJECT).
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import gdsfactory as gf
import pytest

from ihp import PDK
from ihp.cells import ntap1, ptap1

DRCTESTING_PROJECT = Path(
    os.environ.get(
        "DRCTESTING_PROJECT", Path.home() / "Documents/GF_Software/drctesting"
    )
)
RUNNER = Path(__file__).parents[1] / "notebooks" / "run_drcgen.py"

pytestmark = pytest.mark.skipif(
    not DRCTESTING_PROJECT.exists(), reason="no drctesting checkout"
)


def drc_violations(component: gf.Component, directory: Path) -> dict[str, int]:
    gds = component.write_gds(directory / f"{component.name}.gds")
    command = ["uv", "run", "--project", str(DRCTESTING_PROJECT), "python"]
    command += [str(RUNNER), "ihp", str(gds), str(gds.with_suffix(".lyrdb"))]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    return json.loads(result.stdout.splitlines()[-1])


def test_drc_catches_a_narrow_metal1(tmp_path: Path) -> None:
    PDK.activate()
    probe = gf.Component("narrow_metal1")
    probe.add_polygon([(0, 0), (2, 0), (2, 0.08), (0, 0.08)], layer="Metal1drawing")
    assert drc_violations(probe, tmp_path).get("M1.a", 0) >= 1


@pytest.mark.parametrize("tap", [ptap1, ntap1])
def test_tap_drc_clean(tap, tmp_path: Path) -> None:
    """The size the tutorial uses: a 1.78 um long tap at the minimum height."""
    PDK.activate()
    assert drc_violations(tap(width=1.78, length=0.78), tmp_path) == {}
