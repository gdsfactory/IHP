"""Write a GDS with all cells."""

import gdsfactory as gf

from ihp.sg13g2 import PDK, cells

if __name__ == "__main__":
    PDK.activate()

    c1 = cells.straight(cross_section="metal_routing", length=5)

    c = gf.grid([c1])
    c.show()
    s = c.to_3d()
    s.show()
