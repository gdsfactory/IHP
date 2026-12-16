# tools/jaxfmm — capacitance and inductance on jaxFMM (pure Python)

No external binary: jaxFMM 0.6 (`uv sync --extra em`) evaluates the 1/r sums (`jaxfmm.flex.setup` +
`compile_evaluator`), SciPy's GMRES solves.

| module | public API |
| --- | --- |
| `capacitance.py` | `capacitance(component, flavour, *, nets=None, panel_size=0.5, eps_r=None, tolerance=1e-6) -> (names, C in F)`, `self_potential(triangles)` |
| `inductance.py` | `inductance(component, flavour, *, nets=None, ports=None, grid=1.0, nwinc=4, nhinc=2) -> (ports, L in H)`, `dc_currents(network)`, `box_mean_inverse_distance(a, b, c)` |

- Capacitance: constant-charge triangles (the `tools.fastcap` conductor panels), collocation at the centroids,
  exact self term, one GMRES per net. ponytail: one dielectric (default: the panels' area-weighted background εr);
  layered dielectrics need interface panels.
- Inductance: PEEC on the `tools.fasthenry` segment network. DC currents from the segment conductances, carried
  by `nwinc` x `nhinc` filaments cut into near-cubic elements; L = μ0/4π Σ (I dl)·(I dl)/r on jaxFMM plus each
  element's exact mean 1/r. ponytail: DC only (no skin or proximity effect).
- GMRES runs in SciPy, not `jax.scipy.sparse.linalg.gmres`: JAX 0.8.3 cannot linearize jaxFMM's `lax.map`
  inside `custom_linear_solve`.

Accuracy (tests/test_em_analytic.py): parallel plate within 3 % of εA/d + Yuan–Trick fringe; straight Metal1 and
TopMetal2 bars within 0.3 % of Rosa/Grover.

```python
import ihp.sg13g2
from tools.jaxfmm.capacitance import capacitance
from tools.jaxfmm.inductance import inductance

ihp.sg13g2.PDK.activate()
names, c = capacitance(ihp.sg13g2.cells.cmomi(), "sg13g2", panel_size=0.5)
ports, l = inductance(ihp.sg13g2.cells.inductor2(), "sg13g2")
```
