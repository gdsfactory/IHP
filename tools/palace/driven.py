"""S-parameters with Palace (Driven): lumped ports on planar faces, conductors PEC, an absorbing box.

Example (a microstrip: TopMetal2 line over a Metal1 ground, a vertical port face at each end)::

    import ihp.sg13g2
    from tools.palace.driven import s_parameters

    ihp.sg13g2.PDK.activate()
    z0, z1 = 1.46, 11.23  # Metal1 top, TopMetal2 bottom
    ports = {
        "P1": [([(0, -7, z0), (0, 7, z0), (0, 7, z1), (0, -7, z1)], "+Z")],
        "P2": [([(300, -7, z0), (300, 7, z0), (300, 7, z1), (300, -7, z1)], "+Z")],
    }
    network = s_parameters(line, "sg13g2", "line", ports=ports, frequencies_Hz=[10e9, 50e9])

The box is the stack over the layout's bounding box plus *margin*, with *air* µm of air on top; all its outer faces
(the substrate's too) are ``Absorbing`` (order 2).
"""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from pathlib import Path

import gdsfactory as gf
import skrf

from tools.common.geometry import Model3D, build_model
from tools.palace.config import add_air, add_outer_boundary, palace_config
from tools.palace.inductance import add_port_face
from tools.palace.parse import read_s_parameters
from tools.palace.run import solve

__all__ = ["driven_model", "port_terminals", "s_parameters"]

Ports = dict[str, list[tuple[list[tuple[float, float, float]], str]]]


def port_terminals(ports: Ports) -> dict[str, list[tuple[str, str]]]:
    """The ``palace_config`` Driven terminals of *ports*: element *k* of port *P* is the face group ``"port P k"``."""
    return {
        name: [
            (f"port {name} {k}", direction) for k, (_, direction) in enumerate(elements)
        ]
        for name, elements in ports.items()
    }


def driven_model(
    component: gf.Component,
    flavour: str,
    ports: Ports,
    *,
    margin: float = 20.0,
    air: float = 50.0,
) -> Model3D:
    """The stack around *component* (conductors are holes), every port element's face as a group (see
    :func:`port_terminals`), *air* µm of air on top and the ``outer`` group."""
    model = build_model(component, flavour, conductor_volumes=False, margin=margin)
    # the port faces before the air: fragmenting a face in after it leaves a non-conforming boundary mesh
    for name, elements in ports.items():
        for k, (corners, _) in enumerate(elements):
            model = add_port_face(model, f"port {name} {k}", corners)
    return add_outer_boundary(add_air(model, air))


def s_parameters(
    component: gf.Component,
    flavour: str,
    directory: str | Path,
    *,
    ports: Ports,
    frequencies_Hz: Sequence[float],
    margin: float = 20.0,
    air: float = 50.0,
    max_size: float = 20.0,
    min_size: float = 0.5,
    order: int = 2,
    processes: int = 1,
) -> skrf.Network:
    """The S matrix (50 Ω) of *component* between *ports*, each a list of ``(face corners in µm, direction)``
    elements (a CPW port has two: signal to either ground). Mesh, config and Palace output go to *directory*."""
    model = driven_model(component, flavour, ports, margin=margin, air=air)
    config = palace_config(
        model,
        "Driven",
        materials=importlib.import_module(f"ihp.{flavour}").MATERIAL_CARDS,
        terminals=port_terminals(ports),
        order=order,
        frequencies_Hz=tuple(frequencies_Hz),
    )
    output = solve(
        model,
        config,
        directory,
        max_size=max_size,
        min_size=min_size,
        processes=processes,
    )
    return read_s_parameters(output / "port-S.csv")
