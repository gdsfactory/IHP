"""IR drop with Palace: DC conduction in the metals, solved as an electrostatic problem.

Example::

    import ihp.sg13g2
    from tools.palace.ir_drop import ir_drop
    from tools.viz.field import plot_point_scalar

    ihp.sg13g2.PDK.activate()
    result = ir_drop(ihp.sg13g2.cells.inductor2(), "sg13g2", "ind2_ir", source_port="P1", sink_ports=["P2"],
                     current_A=1e-3)
    plot_point_scalar(result.mesh, result.potential, name="V", screenshot="ind2_ir.png")

DC conduction, ∇·(σ∇φ) = 0 in the metals with no current through their outer faces, is Laplace's equation of
electrostatics, ∇·(ε∇φ) = 0 with zero charge on the boundary, under ε → σ. Palace has no DC conduction mode, so the
metals are meshed (no dielectric) with ``Permittivity`` = σ (S/m, ``MATERIAL_CARDS``): the source contact is
Terminal 1, the sink contacts (shorted together) Terminal 2, every other face ``ZeroCharge``. Palace's capacitance
C11 is then ε0 · G, the conductance between them, and its saved potential is φ for 1 V on the source. This is
exact at DC; a near-DC Driven run would give only E (no φ) and needs a return path and ports.

A contact is the whole side face of the conductor where the port sits (the port's net and layer from
:func:`tools.common.nets.extract_nets`): the current enters uniformly over it, like a via landing on the full edge.
"""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import gdsfactory as gf
import gmsh
import meshio
import numpy as np
import pyvista as pv
from scipy.spatial import cKDTree

from tools.common.geometry import Model3D, PhysicalGroup, build_model
from tools.common.nets import PORT_TOLERANCE_UM, Nets, extract_nets
from tools.palace.config import LINEAR
from tools.palace.parse import read_terminal_matrix
from tools.palace.run import solve

__all__ = ["IRDrop", "conduction_config", "conduction_model", "ir_drop"]

EPS0 = 8.8541878128e-12  # F/m


@dataclass(frozen=True)
class IRDrop:
    """An IR-drop solution on *mesh* (the tetrahedra and contact/insulated triangles Palace solved on, µm).

    *potential* is V per mesh point and *cell_potential* V per cell (all blocks, in order; the mean of its
    nodes), both 0 at the sinks; *drop* is the source's potential, *resistance* source to sinks in Ω.
    """

    mesh: meshio.Mesh
    potential: np.ndarray
    cell_potential: np.ndarray
    drop: float
    resistance: float


def contact_faces(faces: Sequence[int], point: tuple[float, float, float]) -> list[int]:
    """The faces among *faces* that *point* (µm) lies on: inside their bounding box and on their surface."""
    found = []
    for face in faces:
        x0, y0, z0, x1, y1, z1 = gmsh.model.getBoundingBox(2, face)
        lo, hi = np.array([x0, y0, z0]), np.array([x1, y1, z1])
        if np.any(point < lo - PORT_TOLERANCE_UM) or np.any(
            point > hi + PORT_TOLERANCE_UM
        ):
            continue
        closest = gmsh.model.getClosestPoint(2, face, point)[0]
        if np.linalg.norm(np.asarray(closest) - point) < PORT_TOLERANCE_UM:
            found.append(face)
    return found


def conduction_model(
    component: gf.Component,
    flavour: str,
    nets: Nets,
    ports: Sequence[str],
) -> Model3D:
    """The metals of *component* (volumes by level, no dielectric) with a ``"contact <port>"`` face group per
    port in *ports* and an ``"insulated"`` group of every other outer face.

    Raises:
        ValueError: a port lands on no net, or on no conductor face.
    """
    model = build_model(component, flavour, dielectrics=False)
    levels = {str(level.layer): level for level in model.stack.layers.values()}
    gmsh.model.setCurrent(model.name)
    volumes = [g for g in model.groups if g.dim == 3]
    outer = sorted(
        {
            tag
            for _, tag in gmsh.model.getBoundary(
                [(3, t) for g in volumes for t in g.entities],
                combined=True,
                oriented=False,
            )
        }
    )
    contacts = {}
    for port in ports:
        if port not in nets.terminals:
            raise ValueError(f"port {port!r} lands on no extracted net")
        terminal = nets.terminals[port]
        level = levels[terminal.layer]
        point = np.array([*terminal.position, level.zmin + level.thickness / 2])
        if not (faces := contact_faces(outer, point)):
            raise ValueError(f"port {port!r} at {point} is on no conductor face")
        contacts[port] = faces
    gmsh.model.removePhysicalGroups()
    groups = []
    for g in volumes:
        gmsh.model.addPhysicalGroup(3, list(g.entities), tag=g.tag, name=g.name)
        groups.append(g)

    def add(name: str, faces: list[int], kind: str) -> None:
        tag = gmsh.model.addPhysicalGroup(2, faces, name=name)
        groups.append(PhysicalGroup(name, 2, tag, tuple(faces), kind, None))

    for port, faces in contacts.items():
        add(f"contact {port}", faces, "contact")
    touching = {face for faces in contacts.values() for face in faces}
    add("insulated", [f for f in outer if f not in touching], "boundary")
    return replace(model, groups=groups)


def conduction_config(
    model: Model3D,
    materials: dict,
    source: str,
    sinks: Sequence[str],
    *,
    mesh: str = "model.msh",
    order: int = 2,
    output: str = "postpro",
) -> dict:
    """The Palace Electrostatic config of a :func:`conduction_model`: εr := σ, source contact Terminal 1, the
    sink contacts Terminal 2, ``insulated`` ZeroCharge; the potential of Terminal 1 is saved."""
    groups = {g.name: g for g in model.groups}
    return {
        "Problem": {"Type": "Electrostatic", "Verbose": 2, "Output": output},
        "Model": {"Mesh": mesh, "L0": 1e-6},
        "Domains": {
            "Materials": [
                {
                    "Attributes": [g.tag],
                    "Permittivity": materials[g.material].rf.conductivity.value,
                }
                for g in model.groups
                if g.dim == 3
            ]
        },
        "Boundaries": {
            "Terminal": [
                {"Index": 1, "Attributes": [groups[f"contact {source}"].tag]},
                {
                    "Index": 2,
                    "Attributes": [groups[f"contact {sink}"].tag for sink in sinks],
                },
            ],
            "ZeroCharge": {"Attributes": [groups["insulated"].tag]},
        },
        "Solver": {
            "Order": order,
            "Electrostatic": {"Save": 1},
            "Linear": {**LINEAR["Electrostatic"], "Tol": 1e-10},
        },
    }


def ir_drop(
    component: gf.Component,
    flavour: str,
    directory: str | Path,
    *,
    source_port: str,
    sink_ports: Sequence[str],
    current_A: float,
    max_size: float = 2.0,
    min_size: float = 0.1,
    order: int = 2,
    processes: int = 1,
) -> IRDrop:
    """IR drop of *current_A* flowing from the port *source_port* to the ports *sink_ports* (held at 0 V).

    Mesh, config and Palace output go to *directory*; sizes are µm. Metal not connected to the contacts floats
    (it is meshed and solved too).
    """
    package = importlib.import_module(f"ihp.{flavour}")
    model = conduction_model(
        component,
        flavour,
        extract_nets(component, flavour),
        [source_port, *sink_ports],
    )
    config = conduction_config(model, package.MATERIAL_CARDS, source_port, sink_ports)
    output = solve(
        model,
        config,
        directory,
        max_size=max_size,
        min_size=min_size,
        processes=processes,
    )
    conductance = read_terminal_matrix(output / "terminal-C.csv")[0, 0] / EPS0
    drop = current_A / conductance
    # Palace writes the potential on its own (refined) points, the mesh vertices among them; its scale is
    # nondimensional, so it is normalised by its maximum: the source contact (maximum principle)
    field = pv.read(output / "paraview" / "electrostatic" / "Cycle000001" / "data.pvtu")
    unit = np.asarray(field.point_data["V"]) / np.max(field.point_data["V"])
    result = meshio.read(Path(directory) / config["Model"]["Mesh"])
    _, nearest = cKDTree(field.points).query(result.points)
    potential = drop * unit[nearest]
    cell_potential = np.concatenate(
        [potential[block.data].mean(axis=1) for block in result.cells]
    )
    result.info = {"groups": {g.name: g for g in model.groups}}
    return IRDrop(result, potential, cell_potential, drop, 1 / conductance)
