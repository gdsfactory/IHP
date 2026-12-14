"""DC loop inductance between port pairs: PEEC over the FastHenry segment network, jaxFMM for the 1/r sums.

Example::

    import ihp.sg13g2
    from tools.jaxfmm.inductance import inductance

    ihp.sg13g2.PDK.activate()
    ports, l = inductance(ihp.sg13g2.cells.inductor2(), "sg13g2")  # l in henry, one row per port pair

The network is :func:`tools.fasthenry.export.network`. Its DC currents (unit current into each port pair, split by
the segments' conductances, vias shorted) are carried by filaments: each segment is cut into *nwinc* x *nhinc*
filaments across and near-cubic elements along. The partial inductance energy
L = μ0/4π Σ (I dl)_i·(I dl)_j / r_ij runs on jaxFMM (one potential per current component) between elements, plus
each element's own term from the exact mean 1/r of its box.

# ponytail: DC only. Uniform current per filament set by resistance, no skin or proximity effect; use FastHenry
# for the frequency dependence.
"""

from __future__ import annotations

from functools import cache

import gdsfactory as gf
import jax.numpy as jnp
import numpy as np
from jaxfmm import flex
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from tools.common.nets import Nets
from tools.fasthenry.export import Network, network

__all__ = [
    "box_mean_inverse_distance",
    "dc_currents",
    "filaments",
    "inductance",
    "partial_inductance",
]

MU0_OVER_4PI = 1e-7  # H/m


@cache
def box_mean_inverse_distance(a: float, b: float, c: float, order: int = 48) -> float:
    """Mean 1/r (1/µm) between two points of an a x b x c µm box: 8/V² ∫∫∫ (a-u)(b-v)(c-w)/|(u,v,w)|."""
    x, w = np.polynomial.legendre.leggauss(order)
    axes = [((x + 1) * s / 2, w * s / 2) for s in (a, b, c)]
    (u, wu), (v, wv), (t, wt) = axes
    uu, vv, tt = np.meshgrid(u, v, t, indexing="ij")
    weight = wu[:, None, None] * wv[None, :, None] * wt[None, None, :]
    integrand = (a - uu) * (b - vv) * (c - tt) / np.sqrt(uu**2 + vv**2 + tt**2)
    return float(8 * np.sum(weight * integrand) / (a * b * c) ** 2)


def dc_currents(net: Network) -> np.ndarray:
    """Segment currents (A, from node a to b), one row per port, for 1 A into each port pair."""
    index = {name: k for k, name in enumerate(net.nodes)}
    pairs = np.array([[index[a], index[b]] for a, b in net.equivs], int).reshape(-1, 2)
    equiv = coo_matrix(
        (np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(index),) * 2
    )
    node = connected_components(equiv, directed=False)[1]  # merged node per node
    ends = np.array([[node[index[s.a]], node[index[s.b]]] for s in net.segments])
    length = np.array(
        [
            np.linalg.norm(np.subtract(net.nodes[s.b], net.nodes[s.a]))
            for s in net.segments
        ]
    )
    g = np.array([s.sigma * s.width * s.height for s in net.segments]) / length
    laplacian = np.zeros(
        (len(index), len(index))
    )  # ponytail: dense nodal solve, sparse past ~10k nodes
    for (i, j), gk in zip(ends, g):
        laplacian[[i, j, i, j], [i, j, j, i]] += [gk, gk, -gk, -gk]
    currents = []
    for a, b, _ in net.ports:
        source = np.zeros(len(index))
        source[node[index[a]]], source[node[index[b]]] = 1.0, -1.0
        voltage = np.linalg.lstsq(laplacian, source, rcond=None)[0]
        currents.append(g * (voltage[ends[:, 0]] - voltage[ends[:, 1]]))
    return np.array(currents)


def filaments(net: Network, nwinc: int = 4, nhinc: int = 2):
    """The PEEC elements of *net*'s segments, as arrays over elements: segment index, centre (µm), unit
    direction, length (µm) and self term (mean 1/r of its box, 1/µm). Each segment is cut into *nwinc* x *nhinc*
    filaments across, each into near-cubic elements along; a filament carries 1/(nwinc*nhinc) of the current."""
    segment, positions, directions, lengths, self_terms = [], [], [], [], []
    for k, s in enumerate(net.segments):
        start, end = np.array(net.nodes[s.a]), np.array(net.nodes[s.b])
        length = np.linalg.norm(end - start)
        along = (end - start) / length
        across = np.cross([0.0, 0.0, 1.0], along)
        across = (
            across / np.linalg.norm(across)
            if np.linalg.norm(across)
            else np.array([1.0, 0, 0])
        )
        dw, dh = s.width / nwinc, s.height / nhinc
        steps = max(1, round(length / max(dw, dh)))
        dl = length / steps
        offsets = [
            (i + 0.5) * dl * along
            + ((j + 0.5) * dw - s.width / 2) * across
            + ((m + 0.5) * dh - s.height / 2) * np.array([0, 0, 1.0])
            for i in range(steps)
            for j in range(nwinc)
            for m in range(nhinc)
        ]
        segment += [k] * len(offsets)
        positions += [start + o for o in offsets]
        directions += [along] * len(offsets)
        lengths += [dl] * len(offsets)
        self_terms += [
            box_mean_inverse_distance(round(dl, 9), round(dw, 9), round(dh, 9))
        ] * len(offsets)
    return (
        np.array(segment),
        np.array(positions),
        np.array(directions),
        np.array(lengths),
        np.array(self_terms),
    )


def inductance(
    component: gf.Component,
    flavour: str,
    *,
    nets: Nets | None = None,
    ports: list[tuple[str, str]] | None = None,
    grid: float = 1.0,
    nwinc: int = 4,
    nhinc: int = 2,
) -> tuple[list[str], np.ndarray]:
    """(port names, DC loop inductance matrix in H) between the port pairs (see the module docstring).

    *nets*, *ports* and *grid* go to :func:`tools.fasthenry.export.network`.
    """
    net = network(component, flavour, nets=nets, ports=ports, grid=grid)
    currents = dc_currents(net)
    segment, positions, directions, lengths, self_terms = filaments(net, nwinc, nhinc)
    # per port and element: I dl (A µm)
    share = currents[:, segment] * lengths / (nwinc * nhinc)
    moments = share[:, :, None] * directions[None]  # (ports, elements, 3)
    fmm = flex.compile_evaluator(flex.setup(jnp.asarray(positions)))
    potential = np.stack(  # Σ_j m_j / r_ij per port and component
        [
            [
                4 * np.pi * np.asarray(fmm(jnp.asarray(m[:, c])), dtype=float)
                for c in range(3)
            ]
            for m in moments
        ]
    ).transpose(0, 2, 1)
    energy = np.einsum("kec,lec->kl", moments, potential) + np.einsum(
        "kec,lec,e->kl", moments, moments, self_terms
    )
    return [name for *_, name in net.ports], MU0_OVER_4PI * energy * 1e-6


def partial_inductance(net: Network, nwinc: int = 4, nhinc: int = 2) -> np.ndarray:
    """The PEEC partial inductance matrix (H) between *net*'s segments, for a unit current in each.

    The loop inductance of port pair *k* is ``currents[k] @ lp @ currents[k]`` with
    ``currents = dc_currents(net)``: :func:`inductance` without forming the matrix. One jaxFMM pass per segment.
    """
    segment, positions, directions, lengths, self_terms = filaments(net, nwinc, nhinc)
    unit = (lengths / (nwinc * nhinc))[:, None] * directions  # I dl per element at 1 A
    fmm = flex.compile_evaluator(flex.setup(jnp.asarray(positions)))
    count = len(net.segments)
    lp = np.zeros((count, count))
    for t in range(count):
        m = np.where((segment == t)[:, None], unit, 0.0)
        potential = np.stack(
            [
                4 * np.pi * np.asarray(fmm(jnp.asarray(m[:, c])), dtype=float)
                for c in range(3)
            ],
            axis=1,
        )
        own = np.einsum("ec,ec->e", m, m) * self_terms
        lp[:, t] = np.bincount(
            segment, weights=np.einsum("ec,ec->e", unit, potential), minlength=count
        )
        lp[t, t] += own.sum()
    return MU0_OVER_4PI * lp * 1e-6
