"""2D GDS -> 3D gmsh model -> mesh, from ``ihp.<flavour>.LAYER_STACK``, in µm.

Example::

    import ihp.sg13g2
    from tools.common.geometry import build_model, mesh
    from tools.common.nets import extract_nets

    ihp.sg13g2.PDK.activate()
    component = ihp.sg13g2.cells.inductor2()
    model = build_model(component, "sg13g2", nets=extract_nets(component, "sg13g2"))
    triangles = mesh(model, max_size=5.0, min_size=0.5, dim=2)

Every conducting level (``layer_type`` conductor or via) is its polygons extruded from ``zmin`` to
``zmin + thickness``; every background level (on ``WAFER``) is the layout's bounding box plus *margin*, minus its
``background_exclude_layers``; patterned dielectric levels (MIM dielectric, SalBlock...) are extruded like the
conductors. Everything is fragmented together so the interfaces conform, and an overlap goes to the level with the
lowest ``mesh_order``.

What the model contains: interconnect only. The metals, vias, TopMetals, MIM and resistor/heater levels, and Cont,
which ends on Activ; Activ and GatPoly are present as drawn (as plain conductors, grouped by level when gflvs does
not trace them). What it omits: wells, implants and junctions (semiconductor levels), so there are no device
terminals: a transistor or diode is just the shapes of its layers, not a port. Use the layout's ports
(``tools.common.nets.nets_for_ports``) for terminals.

gmsh is one global session: each :func:`build_model` adds a uniquely named model to it; :func:`reset` clears it.
"""

from __future__ import annotations

import importlib
import itertools
import tempfile
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import gdsfactory as gf
import gmsh
import meshio
from gdsfactory.technology import LayerStack, LogicalLayer
from shapely import unary_union
from shapely.geometry import Polygon, box

from tools.common.nets import Nets

__all__ = [
    "Model3D",
    "PhysicalGroup",
    "build_model",
    "conductor_polygons",
    "layer_polygons",
    "mesh",
    "reset",
]
# layer_stack, extrude and level_pieces are public steps of build_model, left out of __all__: not an entry point.

MODEL_NUMBERS = itertools.count(
    1
)  # model names: component name + a number, unique within the session

CONDUCTING = ("conductor", "via")


@dataclass(frozen=True)
class PhysicalGroup:
    """A gmsh physical group: *kind* ``"conductor"`` (named by net, or by level without nets) or ``"dielectric"``.

    *material* is the ``MATERIAL_CARDS`` key; ``None`` for a net that spans several materials.
    """

    name: str
    dim: int
    tag: int
    entities: tuple[int, ...]
    kind: str
    material: str | None


@dataclass(frozen=True)
class Model3D:
    """The gmsh model *name* (in the global gmsh session), its physical groups and the stack it was built from.

    *name* is ``"<component name>#<n>"``: two components of the same name get two models.
    """

    name: str
    groups: list[PhysicalGroup]
    stack: LayerStack


def reset() -> None:
    """Finalize the gmsh session, dropping every model; the next :func:`build_model` starts a new one."""
    if gmsh.isInitialized():
        gmsh.finalize()


def layer_stack(flavour: str) -> LayerStack:
    return importlib.import_module(f"ihp.{flavour}").LAYER_STACK


def layer_polygons(component: gf.Component, layer: LogicalLayer) -> list[Polygon]:
    """The merged polygons (µm) of *layer* in *component*, hierarchy included."""
    dbu = component.kcl.dbu
    polygons = []
    for polygon in layer.get_shapes(component).each():
        polygon = polygon.to_dtype(dbu)
        holes = [
            [(p.x, p.y) for p in polygon.each_point_hole(i)]
            for i in range(polygon.holes())
        ]
        polygons.append(Polygon([(p.x, p.y) for p in polygon.each_point_hull()], holes))
    return polygons


def conductor_polygons(
    component: gf.Component, flavour: str, layers: Iterable[str] | None = None
) -> dict[str, list[Polygon]]:
    """Stack level name -> merged polygons (µm) of every conducting level drawn in *component*.

    *layers* restricts the result to those level names.
    """
    wanted = None if layers is None else set(layers)
    result = {}
    for name, level in layer_stack(flavour).layers.items():
        if level.info.get("layer_type") not in CONDUCTING:
            continue
        if wanted is not None and name not in wanted:
            continue
        if polygons := layer_polygons(component, level.layer):
            result[name] = polygons
    return result


def extrude(polygon: Polygon, zmin: float, thickness: float) -> list[int]:
    """OCC volume tags of *polygon* extruded from *zmin* by *thickness*: its outline's prism minus its holes'.

    The holes are cut, not passed as hole loops of one plane surface: OCC adds such a hole to the area when the
    loops wind in opposite directions (shapely's do), which gives solids of wrong, even negative, volume.
    """
    occ = gmsh.model.occ

    def prism(ring) -> tuple[int, int]:
        points = [occ.addPoint(x, y, zmin) for x, y in list(ring.coords)[:-1]]
        lines = [occ.addLine(a, b) for a, b in zip(points, points[1:] + points[:1])]
        surface = occ.addPlaneSurface([occ.addCurveLoop(lines)])
        (volume,) = [
            d_t for d_t in occ.extrude([(2, surface)], 0, 0, thickness) if d_t[0] == 3
        ]
        return volume

    outline = prism(polygon.exterior)
    if not polygon.interiors:
        return [outline[1]]
    solids, _ = occ.cut([outline], [prism(ring) for ring in polygon.interiors])
    return [tag for _, tag in solids]


def level_pieces(
    component: gf.Component, name: str, level, nets: Nets | None, background: Polygon
) -> list[tuple[str, Polygon]]:
    """(group name, polygon) of a stack level: a dielectric's material, a conductor's net or level name."""
    layer = str(level.layer)
    if layer == "WAFER":
        cuts = [
            p
            for excluded in level.background_exclude_layers or ()
            for p in layer_polygons(component, LogicalLayer(layer=excluded))
        ]
        pieces = [(level.material, background.difference(unary_union(cuts)))]
    elif level.info.get("layer_type") not in CONDUCTING:
        pieces = [(level.material, p) for p in layer_polygons(component, level.layer)]
    elif nets and any(layer in layers for layers in nets.nets.values()):
        pieces = [
            (net, p) for net, layers in nets.nets.items() for p in layers.get(layer, [])
        ]
    else:
        pieces = [(name, p) for p in layer_polygons(component, level.layer)]
    return [
        (owner, polygon)
        for owner, region in pieces
        for polygon in getattr(region, "geoms", [region])
        if not polygon.is_empty
    ]


def build_model(
    component: gf.Component,
    flavour: str,
    *,
    nets: Nets | None = None,
    margin: float = 10.0,
    dielectrics: bool = True,
    conductor_volumes: bool = True,
) -> Model3D:
    """A fragmented gmsh OCC model of *component* on the ``ihp.<flavour>`` stack (see the module docstring).

    Conductor groups are named by net when *nets* is given (polygons of a traced layer that no net holds are
    dropped), else by level; each has a volume group (when *conductor_volumes*) and a ``"<name>/surface"`` group of
    its outer faces (just ``"<name>"`` without volumes). Dielectric volumes are grouped by material.
    """
    stack = layer_stack(flavour)
    if not gmsh.isInitialized():
        # interruptible=False: gmsh would install a SIGINT handler, which only works from the main thread
        gmsh.initialize(interruptible=False)
        gmsh.option.setNumber("General.Terminal", 0)
    name = f"{component.name}#{next(MODEL_NUMBERS)}"
    gmsh.model.add(name)
    occ = gmsh.model.occ

    bbox = component.dbbox()
    background = box(bbox.left, bbox.bottom, bbox.right, bbox.top).buffer(
        margin, join_style="mitre"
    )
    # (group name, kind, material, mesh_order) of every extruded volume
    owners: dict[int, tuple[str, str, str, int]] = {}
    for level_name, level in stack.layers.items():
        layer_type = level.info.get("layer_type")
        kind = "conductor" if layer_type in CONDUCTING else "dielectric"
        if layer_type == "semiconductor" or (kind == "dielectric" and not dielectrics):
            continue
        for owner, polygon in level_pieces(
            component, level_name, level, nets, background
        ):
            for tag in extrude(polygon, level.zmin, level.thickness):
                owners[tag] = (owner, kind, level.material, level.mesh_order)

    inputs = [(3, tag) for tag in owners]
    # one volume has nothing to conform to (and OCC fragment wants two): it is its own only piece
    _, children = occ.fragment(inputs, []) if len(inputs) > 1 else (inputs, [inputs])
    occ.synchronize()
    piece_owner: dict[int, tuple[str, str, str, int]] = {}  # lowest mesh_order wins
    for (_, parent), pieces in zip(inputs, children):
        for _, piece in pieces:
            if piece not in piece_owner or owners[parent][3] < piece_owner[piece][3]:
                piece_owner[piece] = owners[parent]
    members: dict[tuple[str, str], list[int]] = defaultdict(list)
    materials: dict[tuple[str, str], set[str]] = defaultdict(set)
    for piece, (owner, kind, material, _) in piece_owner.items():
        members[owner, kind].append(piece)
        materials[owner, kind].add(material)

    groups = []

    def add(
        name: str, dim: int, tags: list[int], kind: str, material: str | None
    ) -> None:
        tag = gmsh.model.addPhysicalGroup(dim, tags, name=name)
        groups.append(PhysicalGroup(name, dim, tag, tuple(tags), kind, material))

    for (owner, kind), tags in members.items():
        material = (
            materials[owner, kind].pop() if len(materials[owner, kind]) == 1 else None
        )
        volumes = [(3, t) for t in tags]
        if kind == "dielectric":
            add(owner, 3, tags, kind, material)
            continue
        faces = [t for _, t in gmsh.model.getBoundary(volumes, oriented=False)]
        if conductor_volumes:
            add(owner, 3, tags, kind, material)
            add(f"{owner}/surface", 2, faces, kind, material)
        else:
            occ.remove(volumes)  # keeps the faces: the dielectric around shares them
            add(owner, 2, faces, kind, material)
    occ.synchronize()
    return Model3D(name, groups, stack)


def mesh(
    model: Model3D, *, max_size: float, min_size: float, dim: int = 2
) -> meshio.Mesh:
    """Mesh *model* up to *dim* (2: triangles of the surface groups, 3: also tetrahedra), sizes in µm.

    Only cells of physical groups are kept: ``cell_data["gmsh:physical"]`` is each cell's group tag and
    ``field_data`` maps group name -> ``[tag, dim]``; ``info["groups"]`` maps it to its :class:`PhysicalGroup`.
    """
    gmsh.model.setCurrent(model.name)
    gmsh.model.mesh.clear()
    sizes = {"Mesh.MeshSizeMax": max_size, "Mesh.MeshSizeMin": min_size}
    previous = {option: gmsh.option.getNumber(option) for option in sizes}
    try:
        for option, value in sizes.items():
            gmsh.option.setNumber(option, value)
        gmsh.model.mesh.generate(dim)
    finally:  # the session's sizes are global: leave them as they were
        for option, value in previous.items():
            gmsh.option.setNumber(option, value)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "model.msh"
        gmsh.write(str(path))
        result = meshio.read(path)
    result.cell_sets = {}  # meshio's entity sets index cells gmsh did not save; cell_data has the groups
    result.info = {"groups": {group.name: group for group in model.groups}}
    return result
