# tools/fastcap — capacitance with FasterCap / FastCap2

Writes a FastCap2 list file (`.lst`, UG `ug-listif.tex`) of a gdsfactory layout on `ihp.<flavour>.LAYER_STACK`,
runs FasterCap (or FastCap2) and parses the Maxwell capacitance matrix (farads). Needs `uv sync --extra em`.

| module | public API |
| --- | --- |
| `export.py` | `write_lst(component, flavour, path, *, nets=None, panel_size=1.0, margin=5.0, dielectric_interfaces=True) -> [paths]`, `conductor_panels(...)`, `interface_panels(...)`, `permittivity(flavour, z)`, `write_panels(path, name, panels)` |
| `run.py` | `run(lst_path, *, solver="fastercap" \| "fastcap2", accuracy=0.01) -> stdout` |
| `parse.py` | `parse_capacitance(text) -> (names, C)` (FastCap2's scaled `CAPACITANCE MATRIX, …farads` and FasterCap's `Capacitance matrix is:`, last pass) |

- `C` entries: per net, the triangles of the PR-11 surface mesh, in the εr of the background level around them.
- `D` entries: every horizontal εr change of the stack (bottom and top included, εr 1 beyond), a grid of quads
  over the bounding box plus `margin`, minus the conductors crossing or touching it. The sheets are open at the sides
  (ponytail: no lateral dielectric walls). FasterCap converges slowly on them (minutes for a 20 µm plate); pass
  `dielectric_interfaces=False` for a homogeneous run.
- Coordinates are metres, so the matrix is in farads. Conductor names are the net names.

## Solvers

The runner finds `FasterCap` (or `$FASTERCAP_BIN`) and `fastcap` (or `$FASTCAP_BIN`) on `PATH`. Build them with
`tools/install_solvers.sh`, or activate an existing install before running, for example:

```bash
source /path/to/eda/env.sh   # an install script that puts FasterCap / fasthenry / palace on PATH
```

## Example: cmomi and a via stack

```python
import ihp.sg13g2
from tools.common.geometry import reset
from tools.fastcap.export import write_lst
from tools.fastcap.parse import parse_capacitance
from tools.fastcap.run import run

ihp.sg13g2.PDK.activate()
for component in (ihp.sg13g2.cells.cmomi(), ihp.sg13g2.cells.via_stack(top_layer="Metal3")):
    lst = write_lst(component, "sg13g2", f"{component.name}.lst", panel_size=0.5)[0]
    names, c = parse_capacitance(run(lst, accuracy=0.01))
    print(names, c)
    reset()  # drop the gmsh models
```
