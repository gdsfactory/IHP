"""Regression tests for every SG13CMOS5L cell (as tests/test_cells.py for SG13G2).

GDS refs live in ``tests/gds_ref_sg13cmos5l/``, settings in
``tests/test_cells_sg13cmos5l/``.
"""

from __future__ import annotations

import pathlib

import gdsfactory as gf
import pytest
from gdsfactory.difftest import difftest
from gdsfactory.get_factories import get_cells
from pytest_regressions.data_regression import DataRegressionFixture

from ihp.sg13cmos5l import PDK
from ihp.sg13cmos5l.cells import io, sram
from tests.test_cells import get_minimal_netlist, instances_without_info


@pytest.fixture(autouse=True)
def activate_pdk() -> None:
    PDK.activate()


cells = PDK.cells
skip_test = {"wire_corner", "pack_doe", "pack_doe_grid"}
# Fixed IO pads and SRAM macros are vendored OASIS (see tests/test_cells.py).
skip_test_gds = set(get_cells(io)) | set(get_cells(sram))
cell_names = sorted(cells.keys() - skip_test)
dirpath = pathlib.Path(__file__).parent / "gds_ref_sg13cmos5l"


@pytest.mark.parametrize("name", cell_names)
def test_cell_in_pdk(name: str) -> None:
    c1 = gf.Component()
    c1.add_ref(gf.get_component(name))
    net1 = get_minimal_netlist(c1)
    net2 = get_minimal_netlist(gf.read.from_yaml(net1))
    assert instances_without_info(net1) == instances_without_info(net2)


@pytest.mark.parametrize("component_name", cell_names)
def test_gds(component_name: str) -> None:
    if component_name in skip_test_gds:
        pytest.skip(f"{component_name}: GDS ref too large, see skip_test_gds")
    component = cells[component_name]()
    difftest(component, test_name=component_name, dirpath=dirpath)


@pytest.mark.parametrize("component_name", cell_names)
def test_settings(component_name: str, data_regression: DataRegressionFixture) -> None:
    component = cells[component_name]()
    data_regression.check(component.to_dict(with_ports=True))
