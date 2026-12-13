"""Description: Test netlists for all cells in the PDK."""

from __future__ import annotations

import inspect
import pathlib

import gdsfactory as gf
import jax.numpy as jnp
import jsondiff
import numpy as np
import pytest
from gdsfactory.difftest import difftest
from gdsfactory.get_factories import get_cells
from pytest_regressions.data_regression import DataRegressionFixture
from pytest_regressions.ndarrays_regression import NDArraysRegressionFixture

from ihp import PDK
from ihp.sg13g2.cells import io, sram


@pytest.fixture(autouse=True)
def activate_pdk() -> None:
    """Activate PDK."""
    PDK.activate()


cells = PDK.cells
skip_test = {
    "wire_corner",
    "die",
    "pack_doe",
    "pack_doe_grid",
    "import_gds",
    "subckt",  # requires mocking with model and ports
    "svaricap",
    "SVaricap",
    "guard_ring",  # Requires bbox or path argument
    "via_stack_with_pads",  # GDS geometry mismatch - pre-existing issue
}


# Fixed IO pads and SRAM macros: a GDS ref would be 0.05-11 MB each (most over the
# 500 KB check-added-large-files limit). Their geometry is the checksummed vendored
# OASIS; tests/test_fixed_cells.py checks their bbox and port names instead.
skip_test_gds = set(get_cells(io)) | set(get_cells(sram))

cell_names = cells.keys() - skip_test
cell_names = [name for name in cell_names if not name.startswith("_")]
dirpath = pathlib.Path(__file__).absolute().with_suffix(".gds").parent / "gds_ref"
dirpath.mkdir(exist_ok=True, parents=True)


def get_minimal_netlist(comp: gf.Component):
    """Get minimal netlist from a component."""
    net = comp.get_netlist()

    def _get_instance(inst):
        return {
            "component": inst["component"],
            "settings": inst["settings"],
        }

    return {"instances": {i: _get_instance(c) for i, c in net["instances"].items()}}


def instances_without_info(net):
    """Get instances without info."""
    return {
        k: {
            "component": v.get("component", ""),
            "settings": v.get("settings", {}),
        }
        for k, v in net.get("instances", {}).items()
    }


@pytest.mark.parametrize("name", cell_names)
def test_cell_in_pdk(name):
    """Test that cell is in the PDK."""
    c1 = gf.Component()
    c1.add_ref(gf.get_component(name))
    net1 = get_minimal_netlist(c1)

    c2 = gf.read.from_yaml(net1)
    net2 = get_minimal_netlist(c2)

    instances1 = instances_without_info(net1)
    instances2 = instances_without_info(net2)
    assert instances1 == instances2


@pytest.mark.parametrize("component_name", cell_names)
def test_gds(component_name: str) -> None:
    """Avoid regressions in GDS geometry shapes and layers."""
    if component_name in skip_test_gds:
        pytest.skip(f"{component_name}: GDS ref too large, see skip_test_gds")
    component = cells[component_name]()
    difftest(component, test_name=component_name, dirpath=dirpath)


@pytest.mark.parametrize("component_name", cell_names)
def test_settings(component_name: str, data_regression: DataRegressionFixture) -> None:
    """Avoid regressions when exporting settings."""
    component = cells[component_name]()
    data_regression.check(component.to_dict(with_ports=True))


MANHATTAN_ORIENTATIONS = (0.0, 90.0, 180.0, 270.0)

skip_test_manhattan_ports: set[str] = set()


@pytest.mark.parametrize("component_name", cell_names)
def test_port_orientations_manhattan(component_name: str) -> None:
    """Ensure that all ports have a manhattan orientation (0, 90, 180 or 270 deg)."""
    if component_name in skip_test_manhattan_ports:
        pytest.skip(f"Skipping manhattan port orientation test for {component_name}")
    component = cells[component_name]()
    if isinstance(component, gf.ComponentAllAngle):
        pytest.skip(f"{component_name} is an all-angle component")
    for port in component.ports:
        orientation = port.orientation % 360
        if not np.any(np.isclose(orientation, MANHATTAN_ORIENTATIONS, atol=1e-3)):
            raise AssertionError(
                f"Port {port.name} of {component_name} has non-manhattan "
                f"orientation {port.orientation} degrees."
            )


skip_test_models = {}


models = PDK.models
model_names = sorted(
    [
        name
        for name in set(models.keys()) - set(skip_test_models)
        if not name.startswith("_")
    ]
)


@pytest.mark.parametrize("model_name", model_names)
def test_models_with_frequency_sweep(
    model_name: str, ndarrays_regression: NDArraysRegressionFixture
) -> None:
    """Test models at different frequencies to avoid regressions in frequency response."""
    model = models[model_name]
    if "f" not in inspect.signature(getattr(model, "__wrapped__", model)).parameters:
        pytest.skip(f"{model_name} does not accept an f argument")

    f = jnp.array([1e9, 5e9, 10e9])
    s_params = model(f=f)

    # Convert s_params dictionary to arrays for regression testing
    # s_params is a dict with tuple keys (port pairs) and JAX array values
    arrays_to_check = {}
    for key, value in sorted(s_params.items()):
        # Convert tuple key to string for regression test compatibility
        key_str = f"s_{key[0]}_{key[1]}"
        # Convert JAX arrays to numpy and separate real/imag parts

        value_np = np.array(value)
        arrays_to_check[f"{key_str}_real"] = np.real(value_np)
        arrays_to_check[f"{key_str}_imag"] = np.imag(value_np)

    ndarrays_regression.check(
        arrays_to_check,
        default_tolerance={"atol": 1e-2, "rtol": 1e-2},
    )


if __name__ == "__main__":
    component_type = "coupler_symmetric"
    c = cells[component_type]()
    n = c.get_netlist()
    n.pop("connections", None)
    print(n)
    c2 = gf.read.from_yaml(n)
    n2 = c2.get_netlist()
    d = jsondiff.diff(n, n2)
    assert len(d) == 0, d
