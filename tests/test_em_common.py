"""EM common pipeline (tools/common/geometry.py): GDS -> 3D gmsh model -> mesh with net-labelled groups."""

from __future__ import annotations

import gdsfactory as gf
import pytest

import ihp.sg13cmos5l
import ihp.sg13g2

gmsh = pytest.importorskip("gmsh")
pytest.importorskip("meshio")

from gdsfactory.technology import LogicalLayer  # noqa: E402

from tools.common.geometry import (  # noqa: E402
    build_model,
    conductor_polygons,
    layer_polygons,
    mesh,
    reset,
)
from tools.common.nets import extract_nets  # noqa: E402

LAYER = ihp.sg13g2.LAYER
STACK = ihp.sg13g2.LAYER_STACK.layers


@pytest.fixture(autouse=True)
def gmsh_session():
    """Each test starts and ends with an empty gmsh session."""
    reset()
    yield
    reset()


def parallel_plate() -> gf.Component:
    """Two overlapping squares: 10 µm on Metal4 and 8 µm on Metal5, each with a pin port."""
    c = gf.Component()
    c.add_polygon([(0, 0), (10, 0), (10, 10), (0, 10)], layer=LAYER.Metal4drawing)
    c.add_polygon([(1, 1), (9, 1), (9, 9), (1, 9)], layer=LAYER.Metal5drawing)
    c.add_port("bottom", center=(0, 5), width=1, orientation=180, layer=LAYER.Metal4pin)
    c.add_port("top", center=(9, 5), width=1, orientation=0, layer=LAYER.Metal5pin)
    return c


def volume(model, group) -> float:
    return sum(gmsh.model.occ.getMass(group.dim, tag) for tag in group.entities)


def test_conductor_polygons_of_a_via_stack() -> None:
    component = ihp.sg13g2.cells.via_stack(top_layer="Metal3")
    polygons = conductor_polygons(component, "sg13g2")
    assert {"metal1", "via1", "metal2", "via2", "metal3"} <= set(polygons)
    flat = component.dup()
    flat.flatten()
    gds = flat.get_polygons(merge=True, by="tuple")
    for level, parts in polygons.items():
        key = tuple(STACK[level].layer.layer)
        expected = sum(p.area() for p in gds[key]) * component.kcl.dbu**2
        assert sum(p.area for p in parts) == pytest.approx(expected, rel=1e-9)


def test_conductor_polygons_layer_filter() -> None:
    component = ihp.sg13g2.cells.via_stack(top_layer="Metal3")
    assert set(conductor_polygons(component, "sg13g2", layers=["metal2"])) == {"metal2"}


def test_parallel_plate_volumes_and_dielectric() -> None:
    model = build_model(parallel_plate(), "sg13g2")
    groups = {g.name: g for g in model.groups if g.dim == 3}
    for level, side in (("metal4", 10), ("metal5", 8)):
        expected = side**2 * STACK[level].thickness
        assert volume(model, groups[level]) == pytest.approx(expected, rel=1e-6)
    oxide = groups["sio2"]
    assert oxide.kind == "dielectric"
    card = ihp.sg13g2.MATERIAL_CARDS[oxide.material]
    assert card.rf.permittivity.eps_real.value == pytest.approx(4.1)
    # the oxide fills the gap between the plates (top of Metal4 to the bottom of Metal5)
    z_gap = (
        STACK["metal4"].zmin + STACK["metal4"].thickness + STACK["metal5"].zmin
    ) / 2
    assert any(gmsh.model.isInside(3, tag, [5, 5, z_gap]) for tag in oxide.entities), (
        "no oxide between the plates"
    )


def test_groups_named_by_net() -> None:
    component = parallel_plate()
    nets = extract_nets(component, "sg13g2")
    model = build_model(component, "sg13g2", nets=nets)
    names = {g.name for g in model.groups if g.kind == "conductor" and g.dim == 3}
    assert names == {"bottom", "top"}
    terminals = extract_nets(component, "sg13g2").terminals
    assert {port: t.net for port, t in terminals.items()} == {
        "bottom": "bottom",
        "top": "top",
    }


def test_mesh_2d_triangles_all_grouped() -> None:
    model = build_model(parallel_plate(), "sg13g2", dielectrics=False)
    result = mesh(model, max_size=2.0, min_size=0.5, dim=2)
    triangles = result.get_cells_type("triangle")
    assert len(triangles) > 0
    assert all(
        len(ids) == len(block)
        for ids, block in zip(result.cell_data["gmsh:physical"], result.cells)
    )
    assert all((ids > 0).all() for ids in result.cell_data["gmsh:physical"])
    assert set(result.field_data) >= {"metal4/surface", "metal5/surface"}


def test_mesh_3d_tetra() -> None:
    model = build_model(parallel_plate(), "sg13g2", margin=2.0)
    result = mesh(model, max_size=4.0, min_size=0.5, dim=3)
    assert len(result.get_cells_type("tetra")) > 0


def test_build_cmos5l_without_top_metal2() -> None:
    ihp.sg13cmos5l.PDK.activate()
    component = ihp.sg13cmos5l.cells.via_stack(top_layer="Metal3")
    model = build_model(component, "sg13cmos5l")
    names = {g.name for g in model.groups}
    assert "metal3" in names
    assert not any("topmetal2" in name for name in names)


def test_passivation_has_the_pad_opening() -> None:
    """The passivation slabs leave out the bondpad's Passiv opening (background_exclude_layers)."""
    component = ihp.sg13g2.cells.bondpad()
    margin = 5.0
    model = build_model(component, "sg13g2", margin=margin)
    (nitride,) = [g for g in model.groups if g.name == "si3n4_sg13g2_passivation"]
    level = STACK["passivation_nitride"]
    bbox = component.dbbox()
    slab = (bbox.width() + 2 * margin) * (bbox.height() + 2 * margin)
    opening = sum(
        p.area
        for p in layer_polygons(component, LogicalLayer(layer=LAYER.Passivdrawing))
    )
    assert opening > 1000  # um^2: the 80 um octagon's opening
    expected = (slab - opening) * level.thickness
    assert volume(model, nitride) == pytest.approx(expected, rel=1e-6)
    z = level.zmin + level.thickness / 2
    assert not any(gmsh.model.isInside(3, tag, [0, 0, z]) for tag in nitride.entities)


def test_surfaces_only_with_nets() -> None:
    """conductor_volumes=False: each net is its outer faces (dim 2), the dielectric keeps the holes."""
    component = parallel_plate()
    nets = extract_nets(component, "sg13g2")
    model = build_model(component, "sg13g2", nets=nets, conductor_volumes=False)
    conductors = {(g.name, g.dim) for g in model.groups if g.kind == "conductor"}
    assert conductors == {("bottom", 2), ("top", 2)}
    assert {"sio2"} <= {g.name for g in model.groups if g.kind == "dielectric"}
    assert len(
        mesh(model, max_size=4.0, min_size=0.5, dim=2).get_cells_type("triangle")
    )


def test_no_dielectrics_with_nets() -> None:
    component = parallel_plate()
    nets = extract_nets(component, "sg13g2")
    model = build_model(component, "sg13g2", nets=nets, dielectrics=False)
    assert {g.kind for g in model.groups} == {"conductor"}
    assert {g.name for g in model.groups} == {
        "bottom",
        "bottom/surface",
        "top",
        "top/surface",
    }


def test_same_component_name_gets_two_models() -> None:
    first = build_model(parallel_plate(), "sg13g2", dielectrics=False)
    second = build_model(parallel_plate(), "sg13g2", dielectrics=False)
    assert first.name != second.name
    assert gmsh.model.list()[-2:] == [first.name, second.name]


def test_mesh_restores_the_session_sizes() -> None:
    model = build_model(parallel_plate(), "sg13g2", dielectrics=False)
    before = gmsh.option.getNumber("Mesh.MeshSizeMax")
    mesh(model, max_size=2.0, min_size=0.5, dim=2)
    assert gmsh.option.getNumber("Mesh.MeshSizeMax") == before
