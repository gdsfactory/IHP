"""Maxwell capacitance matrix of a layout's nets: a panel BEM with jaxFMM as the 1/r matrix-vector product.

Example::

    import ihp.sg13g2
    from tools.jaxfmm.capacitance import capacitance

    ihp.sg13g2.PDK.activate()
    names, c = capacitance(ihp.sg13g2.cells.cmom(), "sg13g2", panel_size=0.5)  # c in farads

The conductor surfaces are the :func:`tools.fastcap.export.conductor_panels` triangles, each carrying a constant
charge. Collocation at the centroids: the potential there is the jaxFMM sum over the other panels as point
charges, plus the panel's own exact self term (the 1/r integral of a triangle at its centroid). One GMRES solve per
net at 1 V (the others at 0 V) gives a column of C.

# ponytail: one dielectric. The panels sit in a homogeneous εr (default: the area-weighted εr of the background
# levels around them), no interfaces; the stack's layered dielectric needs interface panels (see tools/fastcap).
"""

from __future__ import annotations

import gdsfactory as gf
import jax.numpy as jnp
import numpy as np
from jaxfmm import flex
from scipy.sparse.linalg import LinearOperator, gmres

from tools.common.nets import Nets
from tools.fastcap.export import conductor_panels, permittivity

__all__ = ["capacitance", "panel_charges", "self_potential"]

EPS0_F_PER_UM = 8.8541878128e-18


def self_potential(triangles: np.ndarray) -> np.ndarray:
    """∫ 1/r dA over each triangle ``(n, 3, 3)`` at its centroid: per edge, h·[asinh(t)] between its ends."""
    centre = triangles.mean(axis=1)
    total = np.zeros(len(triangles))
    for k in range(3):
        p, q = triangles[:, k], triangles[:, (k + 1) % 3]
        u = (q - p) / np.linalg.norm(q - p, axis=1)[:, None]
        t1 = np.einsum("ij,ij->i", p - centre, u)
        t2 = np.einsum("ij,ij->i", q - centre, u)
        h = np.linalg.norm(p - centre - t1[:, None] * u, axis=1)
        total += h * (np.arcsinh(t2 / h) - np.arcsinh(t1 / h))
    return total


def panel_charges(
    component: gf.Component,
    flavour: str,
    *,
    nets: Nets | None = None,
    panel_size: float = 0.5,
    eps_r: float | None = None,
    tolerance: float = 1e-6,
) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
    """(net names, panel triangles ``(n, 3, 3)`` µm, panel owner (net index), charge per panel and net in C):
    column *k* is the charge with net *k* at 1 V and the others at 0 V (see the module docstring).

    *nets* defaults to :func:`tools.common.nets.extract_nets`; *eps_r* to the panels' area-weighted background εr.
    jaxFMM evaluates in float32 unless JAX runs with ``jax_enable_x64``: a *tolerance* much below ~1e-6 is then
    below the operator's own precision.

    Raises:
        RuntimeError: GMRES did not reach *tolerance*.
    """
    panels = conductor_panels(component, flavour, nets=nets, panel_size=panel_size)
    names = list(panels)
    triangles = np.concatenate([panels[name] for name in names])
    owner = np.repeat(np.arange(len(names)), [len(panels[name]) for name in names])
    area = 0.5 * np.linalg.norm(
        np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]),
        axis=1,
    )
    if eps_r is None:
        local = [permittivity(flavour, z) for z in triangles[:, :, 2].mean(axis=1)]
        eps_r = float(np.average(local, weights=area))

    # jaxFMM sums q/(4π r) over the other points; the diagonal adds each panel's own potential
    fmm = flex.compile_evaluator(flex.setup(jnp.asarray(triangles.mean(axis=1))))
    diagonal = self_potential(triangles) / (4 * np.pi * area)
    n = len(triangles)
    operator = LinearOperator(
        (n, n),
        matvec=lambda q: np.array(fmm(jnp.asarray(q)), dtype=float) + diagonal * q,
    )
    charges = np.zeros((n, len(names)))
    for k in range(len(names)):
        charge, info = gmres(
            operator, (owner == k).astype(float), rtol=tolerance, restart=200
        )
        if info:
            raise RuntimeError(f"GMRES did not converge for net {names[k]} ({info})")
        charges[:, k] = charge
    return names, triangles, owner, charges * eps_r * EPS0_F_PER_UM


def capacitance(
    component: gf.Component,
    flavour: str,
    *,
    nets: Nets | None = None,
    panel_size: float = 0.5,
    eps_r: float | None = None,
    tolerance: float = 1e-6,
) -> tuple[list[str], np.ndarray]:
    """(net names, Maxwell C matrix in F) of *component*: :func:`panel_charges` summed per net."""
    names, _, owner, charges = panel_charges(
        component,
        flavour,
        nets=nets,
        panel_size=panel_size,
        eps_r=eps_r,
        tolerance=tolerance,
    )
    c = np.stack(
        [np.bincount(owner, weights=q, minlength=len(names)) for q in charges.T],
        axis=1,
    )
    return names, c
