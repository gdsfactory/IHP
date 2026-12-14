"""Palace config writer, CSV reader and port faces (tools/palace); no binary needed."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

gmsh = pytest.importorskip("gmsh")

from em_helpers import GOLDEN, assert_golden  # noqa: E402

import ihp.sg13g2  # noqa: E402
from tools.common.geometry import build_model, reset  # noqa: E402
from tools.common.nets import extract_nets  # noqa: E402
from tools.common.solvers import find_binary  # noqa: E402
from tools.examples import STACK, parallel_plate  # noqa: E402
from tools.palace.config import add_air, add_outer_boundary, palace_config  # noqa: E402
from tools.palace.inductance import add_port_face  # noqa: E402
from tools.palace.parse import read_terminal_matrix  # noqa: E402
from tools.palace.run import run  # noqa: E402

PALACE = find_binary("PALACE_BIN", "palace")
# the installed Palace ships its config schema next to the binary (bin/schema)
SCHEMA = Path(PALACE).resolve().parent / "schema" if PALACE else None


@pytest.fixture(autouse=True)
def gmsh_session():
    reset()
    yield
    reset()


def plate_model():
    component = parallel_plate(10, 8)
    nets = extract_nets(component, "sg13g2")
    model = build_model(
        component, "sg13g2", nets=nets, conductor_volumes=False, margin=2.0
    )
    return add_outer_boundary(model)


def test_electrostatic_config_golden(tmp_path) -> None:
    model = plate_model()
    config = palace_config(
        model,
        "Electrostatic",
        materials=ihp.sg13g2.MATERIAL_CARDS,
        terminals=["bottom", "top"],
        mesh="parallel_plate.msh",
    )
    terminals = config["Boundaries"]["Terminal"]
    assert [t["Index"] for t in terminals] == [1, 2]
    oxide = next(g for g in model.groups if g.name == "sio2")
    (material,) = [
        m for m in config["Domains"]["Materials"] if m["Attributes"] == [oxide.tag]
    ]
    assert material["Permittivity"] == pytest.approx(4.1)
    assert config["Model"]["L0"] == 1e-6
    path = tmp_path / "parallel_plate.json"
    path.write_text(json.dumps(config, indent=2) + "\n")
    assert_golden(path, GOLDEN / "palace_parallel_plate.json")


def test_magnetostatic_config_has_pec_and_surface_current() -> None:
    model = plate_model()
    config = palace_config(
        model,
        "Magnetostatic",
        materials=ihp.sg13g2.MATERIAL_CARDS,
        terminals={"p": ("outer", "+X")},
        mesh="m.msh",
    )
    (source,) = config["Boundaries"]["SurfaceCurrent"]
    assert source["Direction"] == "+X"
    conductor_tags = {
        g.tag for g in model.groups if g.kind == "conductor" and g.dim == 2
    }
    assert conductor_tags <= set(config["Boundaries"]["PEC"]["Attributes"])
    assert "Magnetostatic" in config["Solver"]


def test_add_port_face_keeps_groups() -> None:
    """A port face across the oxide between the plates: a new 2D group; volumes and the nets keep theirs."""
    model = plate_model()
    before = {g.name: g.dim for g in model.groups}
    z0 = STACK["metal4"].zmin + STACK["metal4"].thickness
    z1 = STACK["metal5"].zmin
    corners = [(8.5, 5, z0), (9, 5, z0), (9, 5, z1), (8.5, 5, z1)]
    face = add_port_face(model, "gap", corners)
    after = {g.name: g.dim for g in face.groups}
    assert after == {**before, "gap": 2}
    assert next(g for g in face.groups if g.name == "gap").entities


def test_add_air_on_top_of_the_stack() -> None:
    """An air box over the stack's footprint; Palace reads its εr 1 from the air card."""
    model = add_air(plate_model(), 5.0)
    (air,) = [g for g in model.groups if g.name == "air"]
    assert (air.dim, air.kind, air.material) == (3, "dielectric", "air")
    volume = sum(gmsh.model.occ.getMass(3, tag) for tag in air.entities)
    assert volume == pytest.approx(
        (10 + 4) ** 2 * 5.0, rel=1e-6
    )  # (plate + 2 x margin)² x height
    config = palace_config(
        model, "Electrostatic", materials=ihp.sg13g2.MATERIAL_CARDS, terminals=["top"]
    )
    assert {"Attributes": [air.tag], "Permittivity": 1.0} in config["Domains"][
        "Materials"
    ]


def test_read_terminal_matrix(tmp_path) -> None:
    path = tmp_path / "terminal-C.csv"
    path.write_text(
        "            i,      C[i][1] (F),      C[i][2] (F)\n"
        " 1.000000e+00, +9.600000000e-15, -6.350000000e-15\n"
        " 2.000000e+00, -6.350000000e-15, +6.600000000e-15\n"
    )
    np.testing.assert_allclose(
        read_terminal_matrix(path), [[9.6e-15, -6.35e-15], [-6.35e-15, 6.6e-15]]
    )


@pytest.mark.skipif(
    not (SCHEMA and SCHEMA.is_dir()), reason="no Palace config schema installed"
)
@pytest.mark.parametrize("problem", ["Electrostatic", "Magnetostatic", "Driven"])
def test_config_matches_the_installed_palace_schema(problem) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    from referencing import Registry, Resource

    def retrieve(uri: str) -> Resource:
        return Resource.from_contents(
            json.loads((SCHEMA / "config" / Path(uri).name).read_text())
        )

    schema = json.loads((SCHEMA / "config-schema.json").read_text())
    validator = jsonschema.Draft7Validator(schema, registry=Registry(retrieve=retrieve))
    terminals = {
        "Electrostatic": ["bottom", "top"],
        "Magnetostatic": {"p": ("outer", "+X")},
        "Driven": {"p": [("outer", "+X")]},
    }[problem]
    config = palace_config(
        plate_model(),
        problem,
        materials=ihp.sg13g2.MATERIAL_CARDS,
        terminals=terminals,
        frequencies_Hz=(1e9,),
    )
    assert [error.message for error in validator.iter_errors(config)] == []


def test_driven_config_needs_frequencies() -> None:
    with pytest.raises(ValueError, match="frequencies_Hz"):
        palace_config(
            plate_model(),
            "Driven",
            materials=ihp.sg13g2.MATERIAL_CARDS,
            terminals={"p": [("outer", "+X")]},
        )


def face_areas(model) -> dict[str, float]:
    return {
        g.name: sum(gmsh.model.occ.getMass(2, tag) for tag in g.entities)
        for g in model.groups
        if g.dim == 2
    }


def test_add_entity_keeps_every_face_group() -> None:
    """Fragmenting in faces one after the other splits the conductor faces but keeps their area, and no face
    lands in two groups (gmsh's fragment map is wrong for faces: this used to drop half a conductor)."""
    component = parallel_plate(20, 8)
    model = build_model(
        component,
        "sg13g2",
        nets=extract_nets(component, "sg13g2"),
        conductor_volumes=False,
        margin=2.0,
    )
    before = face_areas(model)
    z0 = STACK["metal4"].zmin + STACK["metal4"].thickness
    z1 = STACK["metal5"].zmin
    for name, x in (("p1", 7.0), ("p2", 13.0)):
        model = add_port_face(
            model, name, [(x, 6, z0), (x, 14, z0), (x, 14, z1), (x, 6, z1)]
        )
    after = face_areas(model)
    for name, area in before.items():
        assert after[name] == pytest.approx(area, rel=1e-9), name
    assert after["p1"] == pytest.approx(after["p2"]) == pytest.approx(8 * (z1 - z0))
    tags = [t for g in model.groups if g.dim == 2 for t in g.entities]
    assert len(tags) == len(set(tags))


def test_run_error_carries_palace_stderr(tmp_path, monkeypatch) -> None:
    """A failing Palace run raises with its stderr in the message."""
    fake = tmp_path / "palace"
    fake.write_text("#!/bin/sh\necho 'config parse error: bad Domains' >&2\nexit 3\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PALACE_BIN", str(fake))
    config = tmp_path / "config.json"
    config.write_text("{}")
    with pytest.raises(subprocess.CalledProcessError, match="bad Domains"):
        run(config)
