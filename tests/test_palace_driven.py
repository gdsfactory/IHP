"""Palace Driven S-parameters (tools/palace/driven.py): a TopMetal2 microstrip over a Metal1 ground."""

from __future__ import annotations

import time

import gdsfactory as gf
import numpy as np
import pytest

pytest.importorskip("gmsh")

import ihp.sg13g2  # noqa: E402
from tools.common.geometry import reset  # noqa: E402
from tools.common.solvers import find_binary  # noqa: E402
from tools.examples import LAYER, STACK  # noqa: E402
from tools.palace.driven import driven_model, s_parameters  # noqa: E402

PALACE = find_binary("PALACE_BIN", "palace")
LENGTH, WIDTH = 300.0, 14.0


@pytest.fixture(autouse=True)
def gmsh_session():
    reset()
    yield
    reset()


def microstrip() -> gf.Component:
    """A LENGTH x WIDTH µm TopMetal2 line over a Metal1 ground 20 µm wider on every side."""
    c = gf.Component()
    c.add_polygon(
        [(0, -WIDTH / 2), (LENGTH, -WIDTH / 2), (LENGTH, WIDTH / 2), (0, WIDTH / 2)],
        layer=LAYER.TopMetal2drawing,
    )
    c.add_polygon(
        [(-20, -27), (LENGTH + 20, -27), (LENGTH + 20, 27), (-20, 27)],
        layer=LAYER.Metal1drawing,
    )
    return c


def ports():
    """A vertical face from the ground's top to the line's bottom at each end, current along +Z."""
    z0 = STACK["metal1"].zmin + STACK["metal1"].thickness
    z1 = STACK["topmetal2"].zmin
    w = WIDTH / 2
    return {
        name: [([(x, -w, z0), (x, w, z0), (x, w, z1), (x, -w, z1)], "+Z")]
        for name, x in (("P1", 0.0), ("P2", LENGTH))
    }


def test_driven_model_has_port_faces() -> None:
    model = driven_model(microstrip(), "sg13g2", ports())
    names = {g.name for g in model.groups}
    assert {"port P1 0", "port P2 0", "outer", "air"} <= names


@pytest.mark.skipif(not PALACE, reason="palace not found")
def test_microstrip_is_a_matched_low_loss_line(tmp_path) -> None:
    """At 10 GHz the 300 µm line is short (≈ 0.02 λ): |S21| near 0 dB, S passive and reciprocal."""
    ihp.sg13g2.PDK.activate()
    start = time.perf_counter()
    network = s_parameters(
        microstrip(),
        "sg13g2",
        tmp_path,
        ports=ports(),
        frequencies_Hz=[10e9],
        max_size=40.0,
        processes=4,
    )
    s = network.s[0]
    print(
        f"microstrip 10 GHz: S11 {20 * np.log10(abs(s[0, 0])):.2f} dB, "
        f"S21 {20 * np.log10(abs(s[1, 0])):.3f} dB ({time.perf_counter() - start:.1f} s)"
    )
    assert abs(s[1, 0]) > 10 ** (-0.5 / 20)
    assert abs(s[1, 0]) == pytest.approx(abs(s[0, 1]), rel=1e-2)
    assert np.all(np.sum(np.abs(s) ** 2, axis=0) <= 1 + 1e-3)
