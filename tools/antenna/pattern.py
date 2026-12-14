"""Radiation pattern of an on-chip antenna with Palace: Driven, absorbing airbox, far field from ``farfield-rE.csv``.

Example::

    import numpy as np
    import ihp.sg13g2
    from tools.antenna.pattern import radiation_pattern

    ihp.sg13g2.PDK.activate()
    pattern = radiation_pattern(dipole, "sg13g2", "dipole", feed_port="feed", frequency_Hz=300e9,
                                airbox_margin=250.0, theta=np.arange(0, 181, 5), phi=np.arange(0, 360, 10))
    pattern.directivity_dBi.max(), pattern.gain_dBi.max()

The chip is the full stack (``ihp.<flavour>.LAYER_STACK``: silicon substrate, BEOL oxides) over the layout's
bounding box plus *margin*, its conductors ``PEC``; a box of air *airbox_margin* µm larger on every side encloses it.
The box's faces are ``Absorbing`` (order 2; Palace has no PML: keep them about λ/4 or more away) and carry the
far-field integral (Palace 0.16 takes it on the outer boundary only, here homogeneous air). The feed is a 50 Ω
lumped port on a vertical face spanning the gap at the feed port (see :func:`feed_face`).
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path

import gdsfactory as gf
import numpy as np
from shapely import unary_union
from shapely.geometry import LineString, Point

from tools.common.geometry import Model3D, build_model, conductor_polygons
from tools.palace.config import add_airbox, add_outer_boundary, palace_config
from tools.palace.inductance import add_port_face
from tools.palace.parse import read_columns
from tools.palace.run import solve

__all__ = [
    "Pattern",
    "antenna_config",
    "antenna_model",
    "feed_face",
    "pattern_from_farfield",
    "accepted_power",
    "radiated_power",
    "radiation_pattern",
    "read_farfield",
]

ETA0 = 376.730313412  # Ω, free-space wave impedance
DIRECTIONS = {0: "+X", 90: "+Y", 180: "-X", 270: "-Y"}


@dataclass(frozen=True)
class Pattern:
    """A far-field pattern on the grid *theta* x *phi* (degrees).

    *e* is r·E (V, complex peak phasors, Cartesian x/y/z) of shape ``(len(theta), len(phi), 3)``;
    *directivity_dBi* and *gain_dBi* have the grid's shape. Gain is 4πU / *accepted_power_W*: it counts the loss
    in the substrate and dielectrics (NaN when the accepted power is unknown).
    """

    frequency_Hz: float
    theta: np.ndarray
    phi: np.ndarray
    e: np.ndarray
    directivity_dBi: np.ndarray
    gain_dBi: np.ndarray
    radiated_power_W: float
    accepted_power_W: float


def read_farfield(path: str | Path) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """(frequency in Hz, θ, φ in degrees, r·E as complex ``(n, 3)``) of a Palace ``farfield-rE.csv``.

    Columns are found by name (``f (GHz)``, ``theta (deg.)``, ``phi (deg.)``, ``r*Re{E_x} (V)``, ...): the first
    frequency and excitation only.
    """
    columns = read_columns(path)
    frequency = columns["f (GHz)"]
    first = frequency == frequency[0]
    if "exc" in columns:
        first &= columns["exc"] == columns["exc"][0]
    e = np.stack(
        [
            columns[f"r*Re{{E_{axis}}} (V)"] + 1j * columns[f"r*Im{{E_{axis}}} (V)"]
            for axis in "xyz"
        ],
        axis=-1,
    )
    return (
        float(frequency[0]) * 1e9,
        columns["theta (deg.)"][first],
        columns["phi (deg.)"][first],
        e[first],
    )


def pattern_from_farfield(
    path: str | Path,
    accepted_power_W: float = float("nan"),
    radiated_power_W: float | None = None,
) -> Pattern:
    """The :class:`Pattern` of a ``farfield-rE.csv`` sampled on a full θ x φ grid (θ over 0..180°, φ over a
    whole turn, uniformly spaced).

    Directivity is 4πU / ∮U dΩ with U = |rE|² / 2η0 (the grid integral: only the pattern's shape counts). Gain is
    directivity x *radiated_power_W* / *accepted_power_W*; *radiated_power_W* defaults to that integral, which is
    in W only when the far field is (not in Palace 0.16, see :func:`radiation_pattern`).

    Raises:
        ValueError: the samples are not a full θ x φ grid.
    """
    frequency, theta, phi, e = read_farfield(path)
    thetas, phis = np.unique(theta), np.unique(phi)
    grid = np.full((len(thetas), len(phis), 3), np.nan, dtype=complex)
    grid[np.searchsorted(thetas, theta), np.searchsorted(phis, phi)] = e
    for k in np.flatnonzero(np.isin(thetas, (0.0, 180.0))):
        # Palace samples a pole once: r·E (Cartesian) there is the same for every φ
        known = ~np.isnan(grid[k, :, 0])
        if known.any():
            grid[k] = grid[k, known][0]
    if np.isnan(grid).any():
        raise ValueError(
            f"{len(theta)} samples do not fill the {len(thetas)} x {len(phis)} θ x φ grid"
        )
    e = grid
    intensity = np.sum(np.abs(e) ** 2, axis=-1) / (2 * ETA0)  # W/sr
    t = np.radians(thetas)
    closed = np.radians(np.append(phis, phis[0] + 360.0))  # φ wraps around
    around = np.concatenate([intensity, intensity[:, :1]], axis=1)
    integral = np.trapezoid(np.trapezoid(around, closed, axis=1) * np.sin(t), t)
    radiated = integral if radiated_power_W is None else radiated_power_W
    with np.errstate(divide="ignore"):  # a null of the pattern is -inf dBi
        directivity = 10 * np.log10(4 * np.pi * intensity / integral)
    gain = directivity + 10 * np.log10(radiated / accepted_power_W)
    return Pattern(
        frequency,
        thetas,
        phis,
        e,
        directivity,
        gain,
        float(radiated),
        accepted_power_W,
    )


def feed_face(
    component: gf.Component, flavour: str, port: str
) -> tuple[list[tuple[float, float, float]], str]:
    """(corners, direction) of the vertical face that bridges the feed gap at *port*.

    *port* sits in the gap between two conductors of its (drawing) layer, oriented across the gap: the face runs
    from the port's centre to the nearest conductor on either side along that orientation, over the layer's
    thickness; *direction* is the orientation (``"+X"``, ``"-Y"``, ...).

    Raises:
        ValueError: no conductor on one side of the port.
    """
    package = importlib.import_module(f"ihp.{flavour}")
    p = component.ports[port]
    name = next(
        x.name
        for x in package.LAYER
        if (int(x.layer), int(x.datatype))
        == (p.layer_info.layer, p.layer_info.datatype)
    )
    drawing = name.removesuffix("pin") + "drawing" if name.endswith("pin") else name
    level_name, level = next(
        (n, lv)
        for n, lv in package.LAYER_STACK.layers.items()
        if str(lv.layer) == drawing
    )
    metal = unary_union(
        conductor_polygons(component, flavour, [level_name])[level_name]
    )
    centre = np.array(p.center, dtype=float)
    angle = np.radians(p.orientation)
    axis = np.array([np.cos(angle), np.sin(angle)]).round(12)
    ends = []
    for sign in (-1, 1):
        far = centre + sign * axis * 1e5
        hit = LineString([centre, far]).intersection(metal)
        if hit.is_empty:
            raise ValueError(f"no {level_name} conductor on one side of port {port!r}")
        ends.append(centre + sign * axis * Point(centre).distance(hit))
    z0, z1 = level.zmin, level.zmin + level.thickness
    (ax, ay), (bx, by) = ends
    corners = [(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)]
    return corners, DIRECTIONS[round(p.orientation) % 360]


def antenna_model(
    component: gf.Component,
    flavour: str,
    feed_port: str,
    *,
    margin: float,
    airbox_margin: float,
) -> tuple[Model3D, str]:
    """(model, feed direction): the chip (stack over the bounding box plus *margin*) in its airbox, the feed face
    as group ``"port feed"`` and the airbox's faces as ``"outer"``."""
    corners, direction = feed_face(component, flavour, feed_port)
    model = build_model(component, flavour, conductor_volumes=False, margin=margin)
    # the feed face before the airbox: fragmenting it in afterwards leaves a non-conforming boundary mesh
    model = add_port_face(model, "port feed", corners)
    model = add_airbox(model, airbox_margin)
    return add_outer_boundary(model), direction


def antenna_config(
    model: Model3D,
    materials: dict,
    direction: str,
    frequency_Hz: float,
    theta,
    phi,
    *,
    mesh: str = "model.msh",
    order: int = 2,
) -> dict:
    """The Palace Driven config of an :func:`antenna_model`: the feed is lumped port 1, the far field sampled on
    the grid *theta* x *phi* (degrees)."""
    config = palace_config(
        model,
        "Driven",
        materials=materials,
        terminals={"feed": [("port feed", direction)]},
        mesh=mesh,
        order=order,
        frequencies_Hz=(frequency_Hz,),
    )
    outer = next(g.tag for g in model.groups if g.name == "outer")
    config["Boundaries"]["Postprocessing"] = {
        "SurfaceFlux": [{"Index": 1, "Attributes": [outer], "Type": "Power"}],
        "FarField": {
            "Attributes": [outer],
            "ThetaPhis": [[float(t), float(p)] for t in theta for p in phi],
        },
    }
    return config


def accepted_power(output: Path) -> float:
    """V_inc I_inc (1 - |S11|²) of lumped port 1 in W, from ``port-V/I/S.csv``.

    Palace normalises the incident power V_inc I_inc to 1 W; with lossless materials this equals the Poynting
    flux out of the airbox (with lossless materials, the TopMetal2 dipole at 300 GHz, order 1: 0.0442 W
    accepted, 0.0414 W flux).
    """
    v = read_columns(output / "port-V.csv")
    i = read_columns(output / "port-I.csv")
    s = read_columns(output / "port-S.csv")
    incident = v["V_inc[1] (V)"][0] * i["I_inc[1] (A)"][0]
    return float(incident * (1 - 10 ** (s["|S[1][1]| (dB)"][0] / 10)))


def radiated_power(output: Path) -> float:
    """The Poynting flux out of the airbox in W (``surface-F.csv``, surface flux 1)."""
    return float(read_columns(output / "surface-F.csv")["Φ_pow[1] (W)"][0])


def radiation_pattern(
    component: gf.Component,
    flavour: str,
    directory: str | Path,
    *,
    feed_port: str,
    frequency_Hz: float,
    airbox_margin: float,
    theta,
    phi,
    margin: float = 20.0,
    max_size: float = 50.0,
    min_size: float = 1.0,
    order: int = 2,
    processes: int = 1,
) -> Pattern:
    """The :class:`Pattern` of *component* fed at *feed_port* at *frequency_Hz*; lengths in µm.

    *theta* (0..180) x *phi* (a whole turn) is the far-field grid in degrees. Mesh, config and Palace output go
    to *directory*: ``port-S.csv`` there gives S11 (:func:`tools.antenna.network.s11`).

    Palace 0.16 writes r·E off its SI scale (fixed in 0.18.1: the far-field integral of the dipole at 300 GHz
    came out 2.3e11 x below the flux), so the radiated power is the Poynting flux through the airbox and the far
    field gives the pattern's shape (directivity) only.
    """
    model, direction = antenna_model(
        component, flavour, feed_port, margin=margin, airbox_margin=airbox_margin
    )
    materials = importlib.import_module(f"ihp.{flavour}").MATERIAL_CARDS
    config = antenna_config(
        model, materials, direction, frequency_Hz, theta, phi, order=order
    )
    output = solve(
        model,
        config,
        directory,
        max_size=max_size,
        min_size=min_size,
        processes=processes,
    )
    return pattern_from_farfield(
        output / "farfield-rE.csv", accepted_power(output), radiated_power(output)
    )
