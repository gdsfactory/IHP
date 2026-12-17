# tools/fasthenry — inductance with FastHenry

Writes a FastHenry input (`.inp`, `.units um`) of a layout's extracted nets, runs `fasthenry` and parses
`Zc.mat`. Needs `uv sync --extra em` (for the nets).

| module | public API |
| --- | --- |
| `export.py` | `write_inp(component, flavour, path, *, nets=None, ports=None, frequencies=(1e6, 1e9), ndec=1, nhinc=1, nwinc=1, grid=1.0) -> Network`, `network(...)`, `rectangles(polygon, grid)`, `port_pairs(nets)` |
| `run.py` | `run(inp_path) -> Zc.mat text` |
| `parse.py` | `parse_zc(text) -> {frequency: Z}`, `rl_from_z(Z, f) -> (R, L)` |

- Each net's polygons per conductor level become rectangles (vertical strips cut at the vertices). A rectangle is
  a node at its centre plus a segment to each point it connects through: a shared edge's midpoint, a port, a via
  landing. Width is the rectangle across the segment, height the level thickness, `sigma` the level's
  `MATERIAL_CARDS` conductivity in S/µm (copper would be 58, not 5.8e7).
- Via cuts short the landings above and below (`.equiv`); via R and L are left out.
- Ports: the extracted terminals sorted by name and paired (`P1`, `P2` -> one `.external`), or `ports=[(a, b)]`.
- ponytail: Manhattan only. 45° and curved shapes are staircased on `grid` µm, so the current zig-zags (inductor2
  comes out 7 % above the jaxFMM DC value on the same network, and a Manhattan loop within 0.5 %); exact models
  need path skeletonisation.

The runner finds `fasthenry` on `PATH` (or `$FASTHENRY_BIN`); see `tools/install_solvers.sh` or activate an
existing install (`source …/env.sh`).

## Example: inductor2 and a straight wire

```python
import gdsfactory as gf
import ihp.sg13g2
from tools.fasthenry.export import write_inp
from tools.fasthenry.parse import parse_zc, rl_from_z
from tools.fasthenry.run import run

ihp.sg13g2.PDK.activate()
write_inp(ihp.sg13g2.cells.inductor2(), "sg13g2", "inductor2.inp", frequencies=(1e6, 1e10), nwinc=4, nhinc=2)
for f, z in parse_zc(run("inductor2.inp")).items():
    r, l = rl_from_z(z, f)
    print(f, r[0, 0], l[0, 0])

wire = gf.Component()
wire.add_polygon([(0, 0), (100, 0), (100, 2), (0, 2)], layer=ihp.sg13g2.LAYER.Metal1drawing)
wire.add_port("a", center=(0, 1), width=2, orientation=180, layer=ihp.sg13g2.LAYER.Metal1pin)
wire.add_port("b", center=(100, 1), width=2, orientation=0, layer=ihp.sg13g2.LAYER.Metal1pin)
write_inp(wire, "sg13g2", "wire.inp", frequencies=(1e3, 1e3), nwinc=4, nhinc=2)
print(rl_from_z(parse_zc(run("wire.inp"))[1e3], 1e3))  # L ≈ 98 pH (Rosa: 98.4 pH)
```
