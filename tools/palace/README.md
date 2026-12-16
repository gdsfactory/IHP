# tools/palace — capacitance and inductance with Palace

Palace config writer (Electrostatic / Magnetostatic), runner and CSV reader for a
`tools.common.geometry.Model3D` built with `conductor_volumes=False` (conductors are holes bounded by their net's
surface group, the stack's dielectrics are meshed with tetrahedra). Needs `uv sync --extra em`.

| module | public API |
| --- | --- |
| `config.py` | `palace_config(model, problem, *, materials, terminals, mesh="model.msh", boundaries=None, order=2, output="postpro") -> dict`, `add_air(model, height)`, `add_outer_boundary(model)`, `add_entity(model, entity, name, kind)`, `material_properties(card)` |
| `capacitance.py` | `capacitance(component, flavour, directory, *, nets=None, max_size=4.0, min_size=0.2, margin=10.0, air=10.0, order=2, processes=1) -> (names, C in F)` |
| `inductance.py` | `inductance(component, flavour, directory, *, ports, nets=None, max_size=8.0, min_size=0.5, margin=40.0, air=40.0, ...) -> (ports, L in H)`, `add_port_face(model, name, corners)` |
| `run.py` | `run(config_path, *, processes=1) -> output dir`, `solve(model, config, directory, *, max_size, min_size, processes=1)`, `write_mesh(model, path, *, max_size, min_size)` |
| `parse.py` | `read_terminal_matrix(path)` (`terminal-C.csv`, `terminal-M.csv`, ...) |

- The box: the stack over the bounding box plus `margin`, and `air` µm of air on top (the stack ends ~2 µm above
  TopMetal2: a boundary there acts as a lid; a 10 µm box halved a 40 µm loop's L).
- Capacitance: one `Terminal` per net, the box outside grounded (`Ground`), `terminal-C.csv` (Maxwell, F).
- Inductance: conductors and the box are `PEC`; each port is a `SurfaceCurrent` on a planar port face you place
  across the gap between the loop's two ends (`ports={"P1": (corners, "+X")}`), `terminal-M.csv` (H). PEC
  conductors carry surface current only: this is the high-frequency (external) loop inductance, below the DC
  value of FastHenry / jaxFMM by the internal inductance (40 µm square loop: 57.6 pH vs 64.5 pH DC, 59.7 pH
  FastHenry at 100 GHz); an open wire has no loop and no Palace L.
- Materials: εr, loss tangent and conductivity from `ihp.<flavour>.MATERIAL_CARDS`. Mesh: gmsh 2.2, attributes =
  physical-group tags, `Model.L0 = 1e-6` (µm).
- Schema: the keys used are the same in Palace v0.16 (checked against its `bin/schema` in
  tests/test_palace.py) and v0.20 (`docs/gap_analysis.md` §B.3). v0.20 adds far-field and flux-loop options this
  writer does not use.

## Running Palace

`run` uses `$PALACE_BIN`, else `palace` on `PATH` (the MPI wrapper script; `mpirun` must be on `PATH` too), else
`docker run $PALACE_DOCKER_IMAGE palace` with the config's directory mounted. Install with Spack
(`spack install palace`) and put its prefix's `bin/` and OpenMPI's on `PATH`, or activate an existing install
(`source …/env.sh`).

```python
import ihp.sg13g2
from tools.palace.capacitance import capacitance
from tools.palace.inductance import inductance

ihp.sg13g2.PDK.activate()
names, c = capacitance(ihp.sg13g2.cells.cmomi(), "sg13g2", "cmomi_palace", max_size=4.0, min_size=0.2)
z0, z1 = 11.23, 14.23  # TopMetal2
gap = [(-1.05, -1, z0), (1.05, -1, z0), (1.05, -1, z1), (-1.05, -1, z1)]
ports, l = inductance(ihp.sg13g2.cells.inductor2(), "sg13g2", "ind2_palace", ports={"P1": (gap, "+X")})
```
