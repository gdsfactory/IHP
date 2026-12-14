# tools/antenna — on-chip antenna radiation with Palace, S11 in scikit-rf, matching in SAX

Needs `uv sync --extra em` and Palace (see `tools/palace/README.md`).

| module | public API |
| --- | --- |
| `pattern.py` | `radiation_pattern(component, flavour, directory, *, feed_port, frequency_Hz, airbox_margin, theta, phi, margin=20.0, max_size=50.0, min_size=1.0, order=2, processes=1) -> Pattern`; `antenna_model`, `antenna_config`, `feed_face`, `read_farfield`, `pattern_from_farfield(path, accepted_power_W, radiated_power_W)`, `accepted_power`, `radiated_power` |
| `network.py` | `s11(output_dir) -> skrf.Network`, `with_matching(network, netlist, models=None) -> skrf.Network`, `sax_model(network)` |

- Model: the chip is the full stack (silicon substrate, BEOL oxides) over the layout's bounding box plus `margin`,
  conductors `PEC`, inside a box of air `airbox_margin` µm larger on every side, below the substrate too. The box's
  faces are `Absorbing` (order 2: Palace has no PML, keep them about λ/4 or more away) and the far-field surface
  (Palace 0.16 integrates on the outer boundary only, here homogeneous air).
- Feed: a 50 Ω lumped port on a vertical face bridging the gap at `feed_port`. Put that port in the gap, oriented
  across it. The face runs to the nearest conductor of the port's layer on either side, over the layer's
  thickness.
- `Pattern`: `theta`, `phi` (degrees), `e` (r·E, complex, x/y/z), `directivity_dBi`, `gain_dBi` on the θ x φ
  grid, `radiated_power_W`, `accepted_power_W`. Directivity comes from the far field's shape. Gain is directivity x
  radiated / accepted power, which counts the substrate loss. The radiated power is the Poynting flux out of the
  airbox (`surface-F.csv`), because Palace 0.16 writes r·E off its SI scale (fixed in 0.18.1). The accepted power
  is V_inc I_inc (1 − |S11|²); Palace normalises the incident power to 1 W. With lossless materials the accepted
  power and the flux agree within the mesh error: 0.0442 W and 0.0414 W for the dipole below (order 1).
- Matching: `with_matching` hands the Network to SAX as the component `"antenna"` (ports `o1`, ...) and builds the
  netlist with `ihp.sg13g2.models` (`capacitor`, `inductor`, `resistor`, `straight`, ...). It returns the
  circuit's S at the Network's frequencies as an skrf Network. Everything is referenced to 50 Ω.

## Example: a TopMetal2 dipole with bondpads at 300 GHz

```python
import gdsfactory as gf
import matplotlib.pyplot as plt
import numpy as np

import ihp.sg13g2
from tools.antenna.network import s11, with_matching
from tools.antenna.pattern import radiation_pattern

ihp.sg13g2.PDK.activate()
cells, LAYER = ihp.sg13g2.cells, ihp.sg13g2.LAYER
dipole = gf.Component()
for sign in (-1, 1):  # 150 µm arms across a 10 µm feed gap, a 60 µm bondpad at each end
    arm = dipole << cells.straight_metal(length=150, width=10)
    arm.dmove((5, 0)) if sign > 0 else arm.dmirror_x(0).dmove((-5, 0))
    pad = dipole << cells.bondpad(shape="square", diameter=60, stack=False)
    pad.dmove((sign * 185, 0))
dipole.add_port("feed", center=(0, 0), width=10, orientation=0, layer=LAYER.TopMetal2pin)

pattern = radiation_pattern(
    dipole, "sg13g2", "dipole", feed_port="feed", frequency_Hz=300e9, airbox_margin=250.0,
    theta=np.arange(0, 181, 5), phi=np.arange(0, 360, 10), max_size=50.0, order=2, processes=4,
)
pattern.directivity_dBi.max(), pattern.gain_dBi.max()  # 4.33 dBi, 3.92 dBi (into the substrate, θ = 180°)

fig, ax = plt.subplots(subplot_kw={"projection": "polar"})
for k, label in [(0, "φ = 0° (xz)"), (9, "φ = 90° (yz)")]:
    ax.plot(np.radians(pattern.theta), np.maximum(pattern.gain_dBi[:, k], -20), label=label)
ax.legend()
fig.savefig("dipole_pattern.png")  # headless (matplotlib Agg)

antenna = s11("dipole/postpro")  # -0.75 dB
series_l = {
    "instances": {"L": {"component": "inductor", "settings": {"inductance": 50e-12}}, "ant": "antenna"},
    "connections": {"L,o2": "ant,o1"},
    "ports": {"o1": "L,o1"},
}
matched = with_matching(antenna, series_l)
```

The run above takes about 5.5 min (order 2, 4 MPI ranks). Order 1 with `max_size=60` takes 4 s and gives
5.0 dBi, which is enough for a smoke test (`tests/test_antenna.py`) but is not converged. On the chip the pattern
is not a free-space dipole's: most of the power goes into the substrate (θ = 180°). The same dipole with every
material set to air gives the free-space pattern: 2.4 dBi (λ/2 dipole: 2.15 dBi), a null along x and a flat yz
plane (`test_dipole_in_free_space`).
