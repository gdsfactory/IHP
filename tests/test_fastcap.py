"""FastCap2 / FasterCap list-file writer and output parser (tools/fastcap)."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("gmsh")

from em_helpers import GOLDEN, assert_golden  # noqa: E402

import ihp.sg13g2  # noqa: E402
from tools.common.geometry import reset  # noqa: E402
from tools.fastcap.export import permittivity, write_lst  # noqa: E402
from tools.fastcap.parse import parse_capacitance  # noqa: E402


@pytest.fixture(autouse=True)
def gmsh_session():
    reset()
    yield
    reset()


def test_permittivity_of_the_stack() -> None:
    assert permittivity("sg13g2", 4.5) == pytest.approx(4.1)  # inter-metal oxide
    assert permittivity("sg13g2", 15.9) == pytest.approx(6.6)  # passivation nitride
    assert permittivity("sg13g2", 20.0) == 1.0  # air above the stack


def test_lst_golden_via_stack(tmp_path) -> None:
    """A 4 µm Metal1-Metal3 via stack (one via per level): its net's panels (C entry) and the stack's interfaces
    (D entries)."""
    component = ihp.sg13g2.cells.via_stack(
        top_layer="Metal3", size=(4.0, 4.0), vn_columns=1, vn_rows=1
    )
    written = write_lst(
        component, "sg13g2", tmp_path / "via_stack.lst", panel_size=2.0, margin=2.0
    )
    assert written[0] == tmp_path / "via_stack.lst"
    lst = written[0].read_text().splitlines()
    assert sum(line.startswith("C ") for line in lst) == 1
    assert sum(line.startswith("D ") for line in lst) >= 4
    for path in written:
        assert_golden(path, GOLDEN / "fastcap_via_stack" / path.name)


def test_parse_fastcap2_scaled_matrix() -> None:
    names, c = parse_capacitance((GOLDEN / "fastcap2_output.txt").read_text())
    assert names == ["top", "bottom"]
    np.testing.assert_allclose(
        c, [[6.6e-15, -6.35e-15], [-6.35e-15, 9.6e-15]], rtol=1e-12
    )


def test_parse_fastercap_last_iteration() -> None:
    """A real FasterCap 6.4 run (parallel plate): a matrix per refinement pass, the last one is the result."""
    names, c = parse_capacitance((GOLDEN / "fastercap_output.txt").read_text())
    assert names == ["bottom", "top"]
    np.testing.assert_allclose(
        c, [[9.39567e-15, -6.14304e-15], [-6.14378e-15, 6.38217e-15]]
    )
