"""FastHenry segment-network writer and Zc.mat parser (tools/fasthenry)."""

from __future__ import annotations

import pytest
from em_helpers import GOLDEN, assert_golden
from shapely.geometry import Polygon

import ihp.sg13g2
from tools.examples import straight_wire
from tools.fasthenry.export import network, rectangles, write_inp
from tools.fasthenry.parse import parse_zc, rl_from_z


def test_rectangles_of_an_l_shape() -> None:
    shape = Polygon([(0, 0), (10, 0), (10, 2), (2, 2), (2, 8), (0, 8)])
    rects = rectangles(shape, grid=1.0)
    assert sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in rects) == pytest.approx(
        shape.area
    )
    assert sorted(rects) == [(0.0, 0.0, 2.0, 8.0), (2.0, 0.0, 10.0, 2.0)]


def test_rectangles_staircase_a_diagonal() -> None:
    """Non-Manhattan shapes are staircased on *grid* (strips sampled at their middle)."""
    shape = Polygon([(0, 0), (10, 0), (10, 10)])
    rects = rectangles(shape, grid=1.0)
    assert len(rects) == 10
    area = sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in rects)
    assert area == pytest.approx(shape.area)


def test_straight_wire_network() -> None:
    """One rectangle: its centre node, a segment to each end terminal, sigma in S/µm."""
    component = straight_wire("metal1", 100, 2)
    net = network(component, "sg13g2")
    assert len(net.segments) == 2
    assert {s.width for s in net.segments} == {2.0}
    assert [s.height for s in net.segments] == pytest.approx([0.42, 0.42])
    assert [s.sigma for s in net.segments] == pytest.approx([21.64, 21.64])
    (port,) = net.ports
    assert port[2] == "a"
    assert {net.nodes[port[0]][0], net.nodes[port[1]][0]} == {0.0, 100.0}


def test_inp_golden_inductor2(tmp_path) -> None:
    path = tmp_path / "inductor2.inp"
    write_inp(
        ihp.sg13g2.cells.inductor2(),
        "sg13g2",
        path,
        frequencies=(1e6, 1e9),
        nwinc=3,
        nhinc=2,
        grid=2.0,
    )
    text = path.read_text()
    assert ".units um" in text
    assert text.count(".external") == 1
    assert_golden(path, GOLDEN / "inductor2.inp")


def test_parse_zc_sample() -> None:
    z = parse_zc((GOLDEN / "Zc_sample.mat").read_text())
    assert sorted(z) == [1e6, 1e9]
    assert z[1e6].shape == (2, 2)
    assert z[1e6][0, 0] == pytest.approx(0.5 + 6.2832e-4j)
    assert z[1e9][1, 0] == pytest.approx(-0.01 - 0.12j)
    r, inductance = rl_from_z(z[1e6], 1e6)
    assert r[0, 0] == pytest.approx(0.5)
    assert inductance[0, 0] == pytest.approx(1e-10, rel=1e-4)
