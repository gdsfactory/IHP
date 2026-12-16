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
    "add_port_face",
    "material_properties",
    "on_face",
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


ON_FACE_UM = (
    1e-6  # a point this close to a face's surface and inside its outline lies on it
)


def interior_point(tag: int) -> list[float]:
    """A point inside face *tag*: its centre of mass, else the first of a grid of parametric points inside it
    (a ring's centre is in its hole)."""
    centre = gmsh.model.occ.getCenterOfMass(2, tag)
    if gmsh.model.isInside(2, tag, centre):
        return list(centre)
    low, high = gmsh.model.getParametrizationBounds(2, tag)
    for a in (0.5, 0.25, 0.75, 0.1, 0.9, 0.01, 0.99):
        for b in (0.5, 0.25, 0.75, 0.1, 0.9, 0.01, 0.99):
            uv = [low[0] + a * (high[0] - low[0]), low[1] + b * (high[1] - low[1])]
            point = list(gmsh.model.getValue(2, tag, uv))
            if gmsh.model.isInside(2, tag, point):
                return point
    return list(centre)


def on_face(tag: int, point, tol: float = ON_FACE_UM) -> bool:
    """*point* (µm) lies on the surface of face *tag*: inside its bounding box and within *tol* of the surface."""
    box = gmsh.model.getBoundingBox(2, tag)
    if any(point[k] < box[k] - tol or point[k] > box[k + 3] + tol for k in range(3)):
        return False
    closest = gmsh.model.getClosestPoint(2, tag, point)[0]
    return sum((c - p) ** 2 for c, p in zip(closest, point)) ** 0.5 < tol


def within(tag: int, point: list[float], piece: int) -> bool:
    """Face *piece* (its interior *point*) is part of face *tag*: inside its bounding box, *point* on its surface
    and inside its outline."""
    box = gmsh.model.getBoundingBox(2, tag)
    inner = gmsh.model.getBoundingBox(2, piece)
    if any(
        inner[k] < box[k] - ON_FACE_UM or inner[k + 3] > box[k + 3] + ON_FACE_UM
        for k in range(3)
    ):
        return False
    return on_face(tag, point) and bool(gmsh.model.isInside(2, tag, point))


def add_entity(
    model: Model3D,
    entity: tuple[int, int],
    name: str,
    kind: str,
    material: str | None = None,
) -> Model3D:
    """*model* with the gmsh OCC *entity* ``(dim, tag)`` fragmented in as a group *name*.

    Fragmenting renumbers the model, so every group is rebuilt (same names and tags) on the new entities. Volumes
    follow fragment's map; faces are found again by geometry: gmsh's map is wrong for faces that bound or sit in
    the volumes fragmented with them (it dropped half a conductor's faces and gave one piece two groups). A face's
    pieces outside every volume (inside a conductor hole) are dropped.

    Raises:
        ValueError: nothing of *entity* is left, or a face group lost all its faces.
    """
    gmsh.model.setCurrent(model.name)
    occ = gmsh.model.occ
    objects = list(
        dict.fromkeys((g.dim, tag) for g in model.groups for tag in g.entities)
    )
    faces = {g.name: [(2, t) for t in g.entities] for g in model.groups if g.dim == 2}
    if entity[0] == 2:
        faces[name] = [entity]
    # untouched copies of every face group, to find each fragmented face's group by where it lies
    copies = {owner: occ.copy(tags) for owner, tags in faces.items()}
    _, children = occ.fragment(objects, [entity])
    occ.synchronize()
    pieces = dict(zip([*objects, entity], children))
    copy_tags = {t for tags in copies.values() for _, t in tags}
    members: dict[str, list[int]] = {owner: [] for owner in faces}
    # ponytail: every face against every group face (bbox prefilter in within); an R-tree if models grow large
    for _, tag in gmsh.model.getEntities(2):
        if tag in copy_tags:
            continue
        point = interior_point(tag)
        owner = next(
            (
                o
                for o, tags in copies.items()
                if any(within(t, point, tag) for _, t in tags)
            ),
            None,
        )
        if owner is not None:
            members[owner].append(tag)
    occ.remove([t for tags in copies.values() for t in tags], recursive=True)
    occ.synchronize()
    lost = [o for o, tags in faces.items() if o != name and tags and not members[o]]
    if lost:
        raise ValueError(f"adding {name} left no face in the groups {lost}")
    new = members.pop(name) if entity[0] == 2 else [t for _, t in pieces[entity]]
    keep, loose = [], []
    for tag in (
        new
    ):  # fragment embeds a face piece in the volume around it, or leaves it in a hole
        point = interior_point(tag) if entity[0] == 2 else None
        inside = entity[0] == 3 or any(
            gmsh.model.isInside(3, v, point) for _, v in gmsh.model.getEntities(3)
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
        if g.dim == 2:
            tags = members[g.name]
        else:
            tags = list(
                dict.fromkeys(t for e in g.entities for _, t in pieces[g.dim, e])
            )
        gmsh.model.addPhysicalGroup(g.dim, tags, tag=g.tag, name=g.name)
        groups.append(replace(g, entities=tuple(tags)))
    tag = gmsh.model.addPhysicalGroup(entity[0], keep, name=name)
    group = PhysicalGroup(name, entity[0], tag, tuple(keep), kind, material)
    return replace(model, groups=[*groups, group])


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
    order: int = 2,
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

    *materials* is ``ihp.<flavour>.MATERIAL_CARDS`` (each dielectric volume group's material). Palace writes its
    output to ``postpro/``.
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
        "Problem": {"Type": problem, "Verbose": 2, "Output": "postpro"},
        "Model": {"Mesh": mesh, "L0": 1e-6},
        "Domains": {"Materials": domains},
        "Boundaries": bounds,
        "Solver": {"Order": order, problem: solver, "Linear": LINEAR[problem]},
    }
