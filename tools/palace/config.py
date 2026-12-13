"""Palace configuration (JSON) for a :class:`tools.common.geometry.Model3D`: Electrostatic, Magnetostatic or Driven.

Example::

    import json
    import ihp.sg13g2
    from tools.common.geometry import build_model
    from tools.common.nets import extract_nets
    from tools.palace.config import add_outer_boundary, palace_config

    ihp.sg13g2.PDK.activate()
    component = ihp.sg13g2.cells.cmom()
    model = add_outer_boundary(
        build_model(component, "sg13g2", nets=extract_nets(component, "sg13g2"), conductor_volumes=False)
    )
    config = palace_config(model, "Electrostatic", materials=ihp.sg13g2.MATERIAL_CARDS,
                           terminals=["PLUS", "MINUS"], mesh="cmom.msh")

Keys follow the Palace config schema, checked against v0.16 (``scripts/schema``) and v0.20 (``docs/gap_analysis.md``
§B.3); the keys used here are the same in both. The model must be built with ``conductor_volumes=False``: the
conductors are holes bounded by their net's surface group. Mesh attributes are the gmsh physical-group tags; lengths
are µm (``Model.L0`` = 1e-6).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import gmsh

from tools.common.geometry import Model3D, PhysicalGroup

__all__ = [
    "add_air",
    "add_airbox",
    "add_entity",
    "add_outer_boundary",
    "material_properties",
    "palace_config",
]

LINEAR = {
    "Electrostatic": {
        "Type": "BoomerAMG",
        "KSPType": "CG",
        "Tol": 1e-8,
        "MaxIts": 1000,
    },
    "Magnetostatic": {"Type": "AMS", "KSPType": "CG", "Tol": 1e-8, "MaxIts": 1000},
    "Driven": {"Type": "Default", "KSPType": "GMRES", "Tol": 1e-8, "MaxIts": 1000},
}
PORT_RESISTANCE = 50.0  # Ω, every lumped port's reference


def add_entity(
    model: Model3D,
    entity: tuple[int, int],
    name: str,
    kind: str,
    material: str | None = None,
) -> Model3D:
    """*model* with the gmsh OCC *entity* ``(dim, tag)`` fragmented in as a group *name*.

    Fragmenting renumbers the model, so every group is rebuilt (same names and tags) on the new entities. A face's
    pieces outside every volume (inside a conductor hole) are dropped.

    Raises:
        ValueError: nothing of *entity* is left.
    """
    gmsh.model.setCurrent(model.name)
    occ = gmsh.model.occ
    objects = list(
        dict.fromkeys((g.dim, tag) for g in model.groups for tag in g.entities)
    )
    _, children = occ.fragment(objects, [entity])
    occ.synchronize()
    pieces = dict(zip([*objects, entity], children))
    keep, loose = [], []
    for dim, tag in pieces[
        entity
    ]:  # fragment embeds a face piece in the volume around it, or leaves it in a hole
        centre = occ.getCenterOfMass(dim, tag)
        inside = dim == 3 or any(
            gmsh.model.isInside(3, v, centre) for _, v in gmsh.model.getEntities(3)
        )
        (keep if inside else loose).append(tag)
    if loose:
        occ.remove([(entity[0], tag) for tag in loose])
        occ.synchronize()
    if not keep:
        raise ValueError(f"{name} lies in no dielectric volume")
    gmsh.model.removePhysicalGroups()
    groups = []
    for g in model.groups:
        tags = list(dict.fromkeys(t for e in g.entities for _, t in pieces[g.dim, e]))
        gmsh.model.addPhysicalGroup(g.dim, tags, tag=g.tag, name=g.name)
        groups.append(replace(g, entities=tuple(tags)))
    tag = gmsh.model.addPhysicalGroup(entity[0], keep, name=name)
    group = PhysicalGroup(name, entity[0], tag, tuple(keep), kind, material)
    return replace(model, groups=[*groups, group])


def add_air(model: Model3D, height: float, material: str = "air") -> Model3D:
    """*model* with an air box *height* µm thick on top of the stack, over its whole footprint.

    The stack ends a few µm above the top metal; a boundary condition there would act as a nearby lid.
    """
    gmsh.model.setCurrent(model.name)
    x0, y0, _, x1, y1, z1 = gmsh.model.getBoundingBox(-1, -1)
    box = (3, gmsh.model.occ.addBox(x0, y0, z1, x1 - x0, y1 - y0, height))
    return add_entity(model, box, material, "dielectric", material)


def add_airbox(model: Model3D, margin: float, material: str = "air") -> Model3D:
    """*model* inside a box of air *margin* µm larger on every side (below too) than everything in it.

    The box's faces are then the only outer faces: a far field taken on them sees one homogeneous medium.
    """
    gmsh.model.setCurrent(model.name)
    occ = gmsh.model.occ
    x0, y0, z0, x1, y1, z1 = gmsh.model.getBoundingBox(-1, -1)
    box = occ.addBox(
        x0 - margin,
        y0 - margin,
        z0 - margin,
        x1 - x0 + 2 * margin,
        y1 - y0 + 2 * margin,
        z1 - z0 + 2 * margin,
    )
    volumes = [(3, tag) for g in model.groups if g.dim == 3 for tag in g.entities]
    (shell,), _ = occ.cut([(3, box)], volumes, removeTool=False)
    occ.synchronize()
    return add_entity(model, shell, material, "dielectric", material)


def add_outer_boundary(model: Model3D, name: str = "outer") -> Model3D:
    """*model* plus a 2D group *name* of the faces that bound the dielectric box (not a conductor)."""
    gmsh.model.setCurrent(model.name)
    volumes = [(3, tag) for g in model.groups if g.dim == 3 for tag in g.entities]
    faces = {
        tag for _, tag in gmsh.model.getBoundary(volumes, combined=True, oriented=False)
    }
    conductors = {
        tag
        for g in model.groups
        if g.kind == "conductor" and g.dim == 2
        for tag in g.entities
    }
    outer = sorted(faces - conductors)
    tag = gmsh.model.addPhysicalGroup(2, outer, name=name)
    group = PhysicalGroup(name, 2, tag, tuple(outer), "boundary", None)
    return replace(model, groups=[*model.groups, group])


def material_properties(card) -> dict[str, float]:
    """Palace material keys of a ``MATERIAL_CARDS`` entry: Permittivity, LossTan, Conductivity (when set)."""
    rf = card.rf
    if rf.permittivity is None:
        return {"Conductivity": rf.conductivity.value}
    eps = rf.permittivity.eps_real.value
    properties = {"Permittivity": eps}
    if rf.permittivity.eps_imag is not None and rf.permittivity.eps_imag.value:
        properties["LossTan"] = rf.permittivity.eps_imag.value / eps
    if rf.permittivity.conductivity is not None and rf.permittivity.conductivity.value:
        properties["Conductivity"] = rf.permittivity.conductivity.value
    return properties


def palace_config(
    model: Model3D,
    problem: str,
    *,
    materials: dict,
    terminals,
    mesh: str = "model.msh",
    boundaries: dict | None = None,
    order: int = 2,
    output: str = "postpro",
    frequencies_Hz: tuple[float, ...] = (),
) -> dict[str, Any]:
    """The Palace config dict of *model* for *problem* ``"Electrostatic"``, ``"Magnetostatic"`` or ``"Driven"``.

    - Electrostatic: *terminals* lists the conductor groups (nets), ``Terminal`` 1, 2, ... in that order; the
      ``outer`` group, when present, is ``Ground`` (a stand-in for infinity, *margin* away).
    - Magnetostatic: *terminals* maps a port name to ``(face group, direction)`` (``SurfaceCurrent`` 1, 2, ...);
      every conductor surface and the ``outer`` group are ``PEC``.
    - Driven: *terminals* maps a port name to its elements, a list of ``(face group, direction)``
      (``LumpedPort`` 1, 2, ..., 50 Ω, port *k* is excitation *k*: the full S matrix); conductors are ``PEC``, the
      ``outer`` group ``Absorbing`` (order 2); solved at *frequencies_Hz*.

    *materials* is ``ihp.<flavour>.MATERIAL_CARDS`` (each dielectric volume group's material); *boundaries* is merged
    over the generated ``Boundaries``.
    """
    groups = {g.name: g for g in model.groups}
    outer = [groups["outer"].tag] if "outer" in groups else []
    domains = [
        {"Attributes": [g.tag], **material_properties(materials[g.material])}
        for g in model.groups
        if g.kind == "dielectric" and g.dim == 3
    ]
    if problem == "Electrostatic":
        bounds: dict[str, Any] = {
            "Terminal": [
                {"Index": k, "Attributes": [groups[name].tag]}
                for k, name in enumerate(terminals, 1)
            ]
        }
        if outer:  # grounded box: ZeroCharge would force C11 = -C12 (no charge can leave a 2-net system)
            bounds["Ground"] = {"Attributes": outer}
    elif problem == "Magnetostatic":
        conductors = [
            g.tag for g in model.groups if g.kind == "conductor" and g.dim == 2
        ]
        bounds = {
            "PEC": {"Attributes": conductors + outer},
            "SurfaceCurrent": [
                {"Index": k, "Attributes": [groups[face].tag], "Direction": direction}
                for k, (face, direction) in enumerate(terminals.values(), 1)
            ],
        }
    elif problem == "Driven":
        conductors = [
            g.tag for g in model.groups if g.kind == "conductor" and g.dim == 2
        ]
        bounds = {
            "PEC": {"Attributes": conductors},
            "LumpedPort": [
                {
                    "Index": k,
                    "R": PORT_RESISTANCE,
                    "Excitation": k,
                    "Elements": [
                        {"Attributes": [groups[face].tag], "Direction": direction}
                        for face, direction in elements
                    ],
                }
                for k, elements in enumerate(terminals.values(), 1)
            ],
        }
        if outer:
            bounds["Absorbing"] = {"Attributes": outer, "Order": 2}
    else:
        raise ValueError(
            f"problem {problem!r}: 'Electrostatic', 'Magnetostatic' or 'Driven'"
        )
    if problem == "Driven":
        if not frequencies_Hz:
            raise ValueError("a Driven config needs frequencies_Hz")
        solver = {
            "Samples": [{"Type": "Point", "Freq": [f / 1e9 for f in frequencies_Hz]}]
        }  # GHz
    else:
        solver = {"Save": 0}
    return {
        "Problem": {"Type": problem, "Verbose": 2, "Output": output},
        "Model": {"Mesh": mesh, "L0": 1e-6},
        "Domains": {"Materials": domains},
        "Boundaries": {**bounds, **(boundaries or {})},
        "Solver": {"Order": order, problem: solver, "Linear": LINEAR[problem]},
    }
