"""On-chip antenna tools (tools/antenna): config golden, far-field post-processing, SAX/skrf, Palace end to end."""

from __future__ import annotations

import json
import time

import numpy as np
import pytest

pytest.importorskip("gmsh")
skrf = pytest.importorskip("skrf")

from em_helpers import GOLDEN, assert_golden, dipole  # noqa: E402

import ihp.sg13g2  # noqa: E402
from tools.antenna.network import s11, with_matching  # noqa: E402
from tools.antenna.pattern import (  # noqa: E402
    antenna_config,
    antenna_model,
    feed_face,
    pattern_from_farfield,
    radiation_pattern,
)
from tools.common.geometry import reset  # noqa: E402
from tools.common.solvers import find_binary  # noqa: E402
from tools.palace.parse import read_s_parameters  # noqa: E402

PALACE = find_binary("PALACE_BIN", "palace")
THETA = np.arange(0, 181, 15)
PHI = np.arange(0, 360, 30)


@pytest.fixture(autouse=True)
def gmsh_session():
    reset()
    yield
    reset()


def test_feed_face_bridges_the_gap() -> None:
    """The feed face spans the 10 µm gap between the arms over TopMetal2's thickness, along +X."""
    corners, direction = feed_face(dipole(), "sg13g2", "feed")
    top = ihp.sg13g2.LAYER_STACK.layers["topmetal2"]
    assert direction == "+X"
    np.testing.assert_allclose(
        corners,
        [
            (-5, 0, top.zmin),
            (5, 0, top.zmin),
            (5, 0, top.zmin + top.thickness),
            (-5, 0, top.zmin + top.thickness),
        ],
        atol=1e-9,
    )


def test_antenna_config_golden(tmp_path) -> None:
    """Driven at 300 GHz: the feed is a 50 Ω lumped port, the airbox Absorbing (order 2) and the far-field surface."""
    model, direction = antenna_model(
        dipole(), "sg13g2", "feed", margin=20.0, airbox_margin=250.0
    )
    config = antenna_config(
        model, ihp.sg13g2.MATERIAL_CARDS, direction, 300e9, THETA, PHI
    )
    groups = {g.name: g for g in model.groups}
    boundaries = config["Boundaries"]
    assert boundaries["Absorbing"] == {"Attributes": [groups["outer"].tag], "Order": 2}
    (port,) = boundaries["LumpedPort"]
    assert port["Elements"] == [
        {"Attributes": [groups["port feed"].tag], "Direction": "+X"}
    ]
    assert boundaries["Postprocessing"]["FarField"]["Attributes"] == [
        groups["outer"].tag
    ]
    assert config["Solver"]["Driven"]["Samples"] == [{"Type": "Point", "Freq": [300.0]}]
    path = tmp_path / "dipole.json"
    path.write_text(json.dumps(config, indent=2) + "\n")
    assert_golden(path, GOLDEN / "palace_dipole.json")


def short_dipole_farfield(path) -> None:
    """A ``farfield-rE.csv`` (Palace 0.16 columns) of a z-directed short dipole: r·E = sin θ θ̂."""
    theta, phi = np.meshgrid(
        np.arange(0, 181, 1.0), np.arange(0, 360, 5.0), indexing="ij"
    )
    t, p = np.radians(theta), np.radians(phi)
    e = np.sin(t)[..., None] * np.stack(
        [np.cos(t) * np.cos(p), np.cos(t) * np.sin(p), -np.sin(t)], axis=-1
    )
    names = ["f (GHz)", "theta (deg.)", "phi (deg.)"] + [
        f"r*{part}{{E_{axis}}} (V)" for axis in "xyz" for part in ("Re", "Im")
    ]
    rows = [
        [100.0, a, b, *(v for x in field for v in (x, 0.0))]
        for a, b, field in zip(theta.ravel(), phi.ravel(), e.reshape(-1, 3))
        if not (a in (0.0, 180.0) and b > 0)  # Palace writes each pole once
    ]
    lines = [", ".join(names)] + [", ".join(f"{v:+.12e}" for v in row) for row in rows]
    path.write_text("\n".join(lines) + "\n")


def test_short_dipole_pattern(tmp_path) -> None:
    """sin θ pattern: maximum at θ = 90°, the same for every φ, directivity 1.76 dBi (within 0.1 dB)."""
    path = tmp_path / "farfield-rE.csv"
    short_dipole_farfield(path)
    pattern = pattern_from_farfield(path)
    d = pattern.directivity_dBi
    assert pattern.frequency_Hz == pytest.approx(100e9)
    assert pattern.theta[np.argmax(d.max(axis=1))] == 90.0
    np.testing.assert_allclose(d[90], d[90, 0], atol=1e-9)
    assert d.max() == pytest.approx(10 * np.log10(1.5), abs=0.1)
    assert np.isnan(pattern.gain_dBi).all()  # no accepted power given


def test_read_s_parameters(tmp_path) -> None:
    path = tmp_path / "port-S.csv"
    path.write_text(
        "        f (GHz),             |S[1][1]| (dB),        arg(S[1][1]) (deg.)\n"
        " 3.00000000e+02,        -6.020599913280e+00,        +9.000000000000e+01\n"
    )
    network = read_s_parameters(path)
    assert network.f[0] == pytest.approx(300e9)
    assert network.s[0, 0, 0] == pytest.approx(0.5j, abs=1e-9)


def load(z: np.ndarray, f: np.ndarray) -> skrf.Network:
    gamma = (z - 50) / (z + 50)
    return skrf.Network(
        frequency=skrf.Frequency.from_f(f, unit="Hz"), s=gamma[:, None, None], z0=50
    )


def test_sax_round_trip() -> None:
    """An antenna Network through SAX unchanged, and seen through a series inductor: Z + jωL."""
    f = np.linspace(200e9, 300e9, 5)
    z = 20 + 10j + np.linspace(0, 30, 5) * 1j
    antenna = load(z, f)
    alone = {"instances": {"ant": "antenna"}, "ports": {"o1": "ant,o1"}}
    np.testing.assert_allclose(with_matching(antenna, alone).s, antenna.s, atol=1e-6)
    inductance = 20e-12
    series = {
        "instances": {
            "L": {"component": "inductor", "settings": {"inductance": inductance}},
            "ant": "antenna",
        },
        "connections": {"L,o2": "ant,o1"},
        "ports": {"o1": "L,o1"},
    }
    matched = with_matching(antenna, series)
    expected = load(z + 2j * np.pi * f * inductance, f)
    np.testing.assert_allclose(matched.s, expected.s, atol=1e-6)


def test_multiport_order_follows_the_netlist() -> None:
    """A 2-port antenna: the result's ports are the netlist's ``ports`` in their order."""
    f = np.linspace(200e9, 300e9, 3)
    s = np.zeros((3, 2, 2), complex)
    s[:, 0, 0], s[:, 1, 1], s[:, 0, 1], s[:, 1, 0] = 0.1, 0.2, 0.3, 0.3  # reciprocal
    antenna = skrf.Network(frequency=skrf.Frequency.from_f(f, unit="Hz"), s=s, z0=50)
    netlist = {"instances": {"ant": "antenna"}, "ports": {"b": "ant,o2", "a": "ant,o1"}}
    swapped = with_matching(antenna, netlist).s
    np.testing.assert_allclose(swapped, s[:, ::-1, ::-1], atol=1e-6)


def test_two_port_non_reciprocal_keeps_s_and_port_order() -> None:
    """S12 != S21 survives the SAX round trip untransposed, and the result follows the netlist ``ports`` order."""
    f = np.linspace(200e9, 300e9, 3)
    s = np.zeros((3, 2, 2), complex)
    s[:, 0, 0], s[:, 1, 1], s[:, 0, 1], s[:, 1, 0] = 0.1, 0.2, 0.3j, 0.4
    antenna = skrf.Network(frequency=skrf.Frequency.from_f(f, unit="Hz"), s=s, z0=50)
    for ports, expected in (
        ({"p1": "ant,o1", "p2": "ant,o2"}, s),
        ({"z": "ant,o1", "a": "ant,o2"}, s),
        ({"a": "ant,o2", "z": "ant,o1"}, s[:, ::-1, ::-1]),
    ):
        netlist = {"instances": {"ant": "antenna"}, "ports": ports}
        np.testing.assert_allclose(
            with_matching(antenna, netlist).s, expected, atol=1e-6
        )


@pytest.mark.skipif(not PALACE, reason="palace not found")
def test_dipole_end_to_end(tmp_path) -> None:
    """Palace run of the TopMetal2 dipole at 300 GHz: a finite pattern, S11 passive, gain at most directivity."""
    ihp.sg13g2.PDK.activate()
    start = time.perf_counter()
    pattern = radiation_pattern(
        dipole(),
        "sg13g2",
        tmp_path,
        feed_port="feed",
        frequency_Hz=300e9,
        airbox_margin=250.0,
        theta=THETA,
        phi=PHI,
        max_size=60.0,
        order=1,
        processes=4,
    )
    network = s11(tmp_path / "postpro")
    print(
        f"dipole: D {pattern.directivity_dBi.max():.2f} dBi, G {pattern.gain_dBi.max():.2f} dBi, "
        f"S11 {20 * np.log10(abs(network.s[0, 0, 0])):.2f} dB ({time.perf_counter() - start:.1f} s)"
    )
    assert np.isfinite(pattern.directivity_dBi).all()
    assert 1.0 < pattern.directivity_dBi.max() < 10.0
    assert (
        pattern.gain_dBi.max() <= pattern.directivity_dBi.max() + 1e-6
    )  # float round-off
    assert abs(network.s[0, 0, 0]) <= 1.0


@pytest.mark.skipif(not PALACE, reason="palace not found")
def test_dipole_in_free_space(tmp_path) -> None:
    """Every material set to air: a ~λ/2 wire dipole along x, null along x, omnidirectional in the yz plane,
    directivity near 2.15 dBi."""
    from tools.palace.run import solve

    ihp.sg13g2.PDK.activate()
    model, direction = antenna_model(
        dipole(), "sg13g2", "feed", margin=20.0, airbox_margin=250.0
    )
    theta, phi = np.arange(0, 181, 10), np.arange(0, 360, 15)
    config = antenna_config(
        model, ihp.sg13g2.MATERIAL_CARDS, direction, 300e9, theta, phi, order=1
    )
    config["Domains"]["Materials"] = [
        {"Attributes": m["Attributes"], "Permittivity": 1.0}
        for m in config["Domains"]["Materials"]
    ]
    output = solve(model, config, tmp_path, max_size=60.0, min_size=1.0, processes=4)
    d = pattern_from_farfield(output / "farfield-rE.csv").directivity_dBi
    along_x, along_y = d[9, 0], d[9, 6]  # θ = 90°: φ = 0°, 90°
    print(
        f"free-space dipole: D {d.max():.2f} dBi, x {along_x:.1f} dBi, y {along_y:.1f} dBi"
    )
    assert d.max() == pytest.approx(2.15, abs=0.5)
    assert along_x < -20.0
    assert np.ptp(d[:, 6]) < 1.0  # yz plane
