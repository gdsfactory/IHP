"""Loop inductance matrix with Palace (Magnetostatic): a surface current on a port face per port, conductors PEC.

Example::

    import ihp.sg13g2
    from tools.palace.inductance import inductance

    ihp.sg13g2.PDK.activate()
    z0, z1 = 11.23, 14.23  # TopMetal2
    gap = [(-1.05, -1, z0), (1.05, -1, z0), (1.05, -1, z1), (-1.05, -1, z1)]  # between the leads' ends
    names, l = inductance(ihp.sg13g2.cells.inductor2(), "sg13g2", "ind2", ports={"P1": (gap, "+X")})

A port face is a planar polygon (corners in µm) bridging the gap between the two ends of the loop, in the
dielectric; its edges lie on the conductors' faces. Its surface current (*direction* ``"+X"``, ``"-Y"``, ...)
closes the loop through the PEC conductors: Palace reports L of that closed loop (the port included), not the
partial inductance of an open wire.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import gdsfactory as gf
import gmsh
import numpy as np

from tools.common.geometry import Model3D, build_model
from tools.common.nets import Nets, extract_nets
from tools.palace.config import add_air, add_entity, add_outer_boundary, palace_config
from tools.palace.parse import read_terminal_matrix
from tools.palace.run import solve

__all__ = ["add_port_face", "inductance"]


def add_port_face(
    model: Model3D, name: str, corners: list[tuple[float, float, float]]
) -> Model3D:
    """*model* with the planar polygon *corners* (µm) as a 2D group *name* (see :func:`add_entity`).

    Raises:
        ValueError: no part of the face lies in the dielectric.
    """
    gmsh.model.setCurrent(model.name)
    occ = gmsh.model.occ
    points = [occ.addPoint(*corner) for corner in corners]
    lines = [occ.addLine(a, b) for a, b in zip(points, points[1:] + points[:1])]
    face = (2, occ.addPlaneSurface([occ.addCurveLoop(lines)]))
    return add_entity(model, face, name, "port")


def inductance(
    component: gf.Component,
    flavour: str,
    directory: str | Path,
    *,
    ports: dict[str, tuple[list[tuple[float, float, float]], str]],
    nets: Nets | None = None,
    max_size: float = 8.0,
    min_size: float = 0.5,
    margin: float = 40.0,
    air: float = 40.0,
    order: int = 2,
    processes: int = 1,
) -> tuple[list[str], np.ndarray]:
    """(port names, loop inductance matrix in H); *ports* maps a name to ``(face corners, direction)``.

    The PEC box (*margin* µm around the layout, *air* µm of air above the stack) bounds the flux: too close, it
    lowers L. Mesh, config and Palace output go to *directory*; *nets* defaults to
    :func:`tools.common.nets.extract_nets`.
    """
    nets = extract_nets(component, flavour) if nets is None else nets
    model = build_model(
        component, flavour, nets=nets, conductor_volumes=False, margin=margin
    )
    model = add_air(model, air)
    for name, (corners, _) in ports.items():
        model = add_port_face(model, f"port {name}", corners)
    model = add_outer_boundary(model)
    config = palace_config(
        model,
        "Magnetostatic",
        materials=importlib.import_module(f"ihp.{flavour}").MATERIAL_CARDS,
        terminals={name: (f"port {name}", d) for name, (_, d) in ports.items()},
        mesh="model.msh",
        order=order,
    )
    output = solve(
        model,
        config,
        directory,
        max_size=max_size,
        min_size=min_size,
        processes=processes,
    )
    return list(ports), read_terminal_matrix(output / "terminal-M.csv")
