"""Maxwell capacitance matrix of a layout's nets with Palace (Electrostatic; one terminal per net).

Example::

    import ihp.sg13g2
    from tools.palace.capacitance import capacitance

    ihp.sg13g2.PDK.activate()
    names, c = capacitance(ihp.sg13g2.cells.cmom(), "sg13g2", "cmom_palace", max_size=4.0, min_size=0.2)

The full stack (dielectric levels and their εr from ``MATERIAL_CARDS``) is meshed around the conductors (holes)
over the layout's bounding box plus *margin*, with *air* µm of air on top; the outside of that box is ``Ground``.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import gdsfactory as gf
import numpy as np

from tools.common.geometry import build_model
from tools.common.nets import Nets, extract_nets
from tools.palace.config import add_air, add_outer_boundary, palace_config
from tools.palace.parse import read_terminal_matrix
from tools.palace.run import solve

__all__ = ["capacitance"]


def capacitance(
    component: gf.Component,
    flavour: str,
    directory: str | Path,
    *,
    nets: Nets | None = None,
    max_size: float = 4.0,
    min_size: float = 0.2,
    margin: float = 10.0,
    air: float = 10.0,
    order: int = 2,
    processes: int = 1,
) -> tuple[list[str], np.ndarray]:
    """(net names, Maxwell C matrix in F); mesh, config and Palace output go to *directory*.

    *nets* defaults to :func:`tools.common.nets.extract_nets`; sizes, *margin* and *air* are µm.
    """
    nets = extract_nets(component, flavour) if nets is None else nets
    model = build_model(
        component, flavour, nets=nets, conductor_volumes=False, margin=margin
    )
    model = add_outer_boundary(add_air(model, air))
    names = [g.name for g in model.groups if g.kind == "conductor"]
    config = palace_config(
        model,
        "Electrostatic",
        materials=importlib.import_module(f"ihp.{flavour}").MATERIAL_CARDS,
        terminals=names,
        mesh="model.msh",
        order=order,
    )
    output = solve(
        model,
        config,
        directory,
        max_size=max_size,
        min_size=min_size,
        processes=processes,
    )
    return names, read_terminal_matrix(output / "terminal-C.csv")
