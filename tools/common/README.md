# tools/common — GDS → 3D → mesh for the EM tools

Open-source pipeline shared by the EM tool scripts: gflvs nets, a gmsh OCC model on
`ihp.<flavour>.LAYER_STACK`, and a meshio mesh whose cells carry their physical group (net or dielectric
material). Install the extra first: `uv sync --extra em`.

| module | public API |
| --- | --- |
| `nets.py` | `extract_nets(component, flavour) -> Nets`, `flavour_package(flavour)`, `layer_name(layer_info, flavour)`, `drawing_layer(layer_info, flavour)` |
| `geometry.py` | `conductor_polygons(component, flavour, layers=None)`, `layer_polygons(component, layer)`, `reset()`, `build_model(component, flavour, *, nets=None, margin=10.0, dielectrics=True, conductor_volumes=True) -> Model3D`, `mesh(model, *, max_size, min_size, dim=2) -> meshio.Mesh` |

Lengths are µm. The model is interconnect only (no wells, implants or junctions, so no device terminals: use
the layout's ports via `extract_nets(...).terminals`); see the `geometry.py` docstring. gmsh is one global session: every
`build_model` adds a uniquely named model, `reset()` finalizes it. Conductors (`layer_type` conductor/via) are extruded polygons; background dielectrics are the
layout's bounding box plus `margin` (minus their `background_exclude_layers`, e.g. pad openings in the
passivation); everything is fragmented so interfaces conform, and an overlap goes to the lowest `mesh_order`.
Physical groups: per net (or per level without nets) a volume group `<name>` and its outer faces
`<name>/surface`; per dielectric material a volume group `<material>` (a key of `ihp.<flavour>.MATERIAL_CARDS`).

```python
import ihp.sg13g2
from tools.common.geometry import build_model, mesh
from tools.common.nets import extract_nets
from tools.viz.mesh import plot_mesh

ihp.sg13g2.PDK.activate()
component = ihp.sg13g2.cells.via_stack(top_layer="Metal3")
model = build_model(component, "sg13g2", nets=extract_nets(component, "sg13g2"))
for group in model.groups:
    print(group.name, group.dim, group.kind, group.material)
triangles = mesh(model, max_size=2.0, min_size=0.2, dim=2)
plot_mesh(triangles, color_by="net", screenshot="via_stack_mesh.png")
```
