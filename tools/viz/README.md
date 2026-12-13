# tools/viz — mesh and field plots

pyvista plots of a `tools.common.geometry.mesh` result (`uv sync --extra em`). Every function returns the
`pyvista.Plotter`; `screenshot="file.png"` renders off-screen (headless), `plotter=` draws into an existing scene.

| module | public API |
| --- | --- |
| `mesh.py` | `plot_mesh(mesh, *, color_by="group" \| "material" \| "net", show_edges=True, plotter=None, screenshot=None)` |
| `field.py` | `plot_cell_scalar(mesh, values, *, name, cmap="viridis", clim=None, ...)`, `plot_point_scalar(mesh, values, *, name, ...)`, `cell_values(mesh, values)` |

Surface meshes show their triangles; volume meshes show the outer faces of their tetrahedra. Cell `values` is an
array aligned with the mesh cells (all blocks, in order) or a `{group name: value}` dict broadcast to that
group's cells (other cells are NaN, drawn translucent).

```python
import ihp.sg13g2
from tools.common.geometry import build_model, mesh
from tools.viz.field import plot_cell_scalar, plot_point_scalar
from tools.viz.mesh import plot_mesh

ihp.sg13g2.PDK.activate()
model = build_model(ihp.sg13g2.cells.inductor2(), "sg13g2", dielectrics=False)
triangles = mesh(model, max_size=5.0, min_size=0.5, dim=2)
plot_mesh(triangles, color_by="material", screenshot="inductor2_mesh.png")
# a stand-in IR-drop map: the potential falls along x across the spiral
x = triangles.points[:, 0]
plot_point_scalar(
    triangles,
    (x - x.min()) / (x.max() - x.min()),
    name="V",
    screenshot="inductor2_ir.png",
)
```
