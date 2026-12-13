"""Shared pytest fixtures for IHP PDK tests."""

from __future__ import annotations

import glob
import os

import pytest

from ihp import PDK

# Local EM solver installs (FasterCap, fasthenry, Palace + its mpirun), when present: prepended to PATH so the
# solver tests find them without `source /opt/eda/env.sh`. Absent directories change nothing.
EDA_BIN_DIRS = [
    "/opt/eda/bin",
    *glob.glob("/opt/eda/spack/opt/spack/*/palace-*/bin"),
    *glob.glob("/opt/eda/spack/opt/spack/*/openmpi-*/bin"),
]
os.environ["PATH"] = os.pathsep.join(
    [d for d in EDA_BIN_DIRS if os.path.isdir(d)] + [os.environ.get("PATH", "")]
)


@pytest.fixture(autouse=True)
def activate_pdk() -> None:
    """Activate IHP PDK before each test."""
    PDK.activate()
