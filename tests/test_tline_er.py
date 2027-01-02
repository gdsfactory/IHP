"""Tests for substrate permittivity (e_r) propagation in tline and RF cells."""

from __future__ import annotations

import math
from collections.abc import Callable

import gdsfactory as gf
import pytest

from ihp.sg13g2.cells.rf_devices import (
    branch_line_coupler,
    coupled_line_bandpass_filter,
    directional_coupler,
    hairpin_coupled_line_bandpass_filter,
    quarter_wave_transformer,
    wilkinson_power_divider,
)
from ihp.sg13g2.cells.waveguides import (
    _calculate_width_from_Z0,
    _calculate_Z0_from_width,
    _resolve_tline_width_and_Z0,
    coupler_tline,
    tline,
    tline_bend_circular,
    tline_bend_euler,
    tline_bend_s,
    tline_corner,
)

SIGNAL_XS = "topmetal2_routing"
GROUND_XS = "topmetal1_routing"


@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_resolve_tline_width_and_z0_uses_er(e_r: float) -> None:
    """_resolve_tline_width_and_Z0 propagates e_r in both Z0->width and width->Z0 modes."""
    expected_w = _calculate_width_from_Z0(50, SIGNAL_XS, GROUND_XS, e_r=e_r)
    width, z0 = _resolve_tline_width_and_Z0(
        width=None,
        Z0=50,
        signal_cross_section=SIGNAL_XS,
        ground_cross_section=GROUND_XS,
        e_r=e_r,
    )
    assert width == pytest.approx(expected_w)
    assert z0 == pytest.approx(50.0)

    expected_z0 = _calculate_Z0_from_width(2.0, SIGNAL_XS, GROUND_XS, e_r=e_r)
    width_default, z0_default = _resolve_tline_width_and_Z0(
        width=None,
        Z0=None,
        signal_cross_section=SIGNAL_XS,
        ground_cross_section=GROUND_XS,
        e_r=e_r,
    )
    assert width_default == pytest.approx(2.0)
    assert z0_default == pytest.approx(expected_z0)

    width_explicit, z0_explicit = _resolve_tline_width_and_Z0(
        width=2.0,
        Z0=None,
        signal_cross_section=SIGNAL_XS,
        ground_cross_section=GROUND_XS,
        e_r=e_r,
    )
    assert width_explicit == pytest.approx(2.0)
    assert z0_explicit == pytest.approx(expected_z0)

    with pytest.raises(ValueError, match="Provide only one of width or Z0"):
        _resolve_tline_width_and_Z0(
            width=2.0,
            Z0=50,
            signal_cross_section=SIGNAL_XS,
            ground_cross_section=GROUND_XS,
            e_r=e_r,
        )


@pytest.mark.parametrize(
    "cell_fn",
    [
        tline,
        tline_bend_circular,
        tline_bend_euler,
        tline_bend_s,
        tline_corner,
    ],
)
@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_tline_primitives_respect_er(
    cell_fn: Callable[..., gf.Component], e_r: float
) -> None:
    """All tline primitives accept e_r and derive port width from it when Z0 is given."""
    expected_w = _calculate_width_from_Z0(50, SIGNAL_XS, GROUND_XS, e_r=e_r)
    comp = cell_fn(Z0=50, e_r=e_r)
    for port in comp.ports:
        assert port.width == pytest.approx(expected_w)


@pytest.mark.parametrize(
    "cell_fn",
    [
        tline,
        tline_bend_circular,
        tline_bend_euler,
        tline_bend_s,
        tline_corner,
    ],
)
def test_tline_primitives_defaults_unchanged(
    cell_fn: Callable[..., gf.Component],
) -> None:
    """Default calls (width=None, Z0=None) keep the cross-section default width."""
    comp = cell_fn()
    for port in comp.ports:
        assert port.width == pytest.approx(2.0)


@pytest.mark.parametrize("order", [2, 3])
@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_hairpin_bandpass_filter_respects_er(order: int, e_r: float) -> None:
    """hairpin_coupled_line_bandpass_filter builds cleanly and matches width for any e_r."""
    expected_w = _calculate_width_from_Z0(50, SIGNAL_XS, GROUND_XS, e_r=e_r)
    comp = hairpin_coupled_line_bandpass_filter(order=order, e_r=e_r)
    assert comp.ports["e1"].width == pytest.approx(expected_w)
    assert comp.ports["e2"].width == pytest.approx(expected_w)

    coupler_insts = [
        inst for inst in comp.insts if inst.cell.name.startswith("coupler_tline")
    ]
    assert len(coupler_insts) == order + 1
    for inst in coupler_insts:
        assert inst.cell.settings["e_r"] == pytest.approx(e_r)


@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_directional_coupler_respects_er(e_r: float) -> None:
    """directional_coupler forwards e_r to coupler_tline, tline, and tline_corner."""
    expected_w = _calculate_width_from_Z0(50, SIGNAL_XS, GROUND_XS, e_r=e_r)
    comp = directional_coupler(e_r=e_r)
    for port in comp.ports:
        assert port.width == pytest.approx(expected_w)

    # Verify coupler_tline inside directional_coupler also used e_r (affects gap d).
    k = 10 ** (-3 / 20)
    ref_coupler = coupler_tline(
        Z0e=50 * (1 + k) / (1 - k),
        Z0o=50 * (1 - k) / (1 + k),
        length=10,
        e_r=e_r,
    )
    assert comp.ports["e1"].center[1] == pytest.approx(
        ref_coupler.ports["e1"].center[1], abs=1e-3
    )


@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_quarter_wave_transformer_respects_er(e_r: float) -> None:
    """quarter_wave_transformer forwards e_r to input, transformer, and load tlines."""
    expected_w_in = _calculate_width_from_Z0(50, SIGNAL_XS, GROUND_XS, e_r=e_r)
    expected_w_load = _calculate_width_from_Z0(30, SIGNAL_XS, GROUND_XS, e_r=e_r)
    expected_w_xfmr = _calculate_width_from_Z0(
        math.sqrt(50 * 30), SIGNAL_XS, GROUND_XS, e_r=e_r
    )
    comp = quarter_wave_transformer(Z_in=50, Z_L=30, e_r=e_r)
    assert comp.ports["e1"].width == pytest.approx(expected_w_in)
    assert comp.ports["e2"].width == pytest.approx(expected_w_load)

    inst_widths = sorted(round(inst.ports["e1"].width, 6) for inst in comp.insts)
    assert inst_widths == pytest.approx(
        sorted(
            [
                round(expected_w_in, 6),
                round(expected_w_xfmr, 6),
                round(expected_w_load, 6),
            ]
        )
    )


@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_coupled_line_bandpass_filter_respects_er(e_r: float) -> None:
    """coupled_line_bandpass_filter forwards e_r to feed tlines and coupled sections."""
    expected_w = _calculate_width_from_Z0(50, SIGNAL_XS, GROUND_XS, e_r=e_r)
    comp = coupled_line_bandpass_filter(e_r=e_r)
    assert comp.ports["e1"].width == pytest.approx(expected_w)
    assert comp.ports["e2"].width == pytest.approx(expected_w)

    # Total y-shift across all coupled sections depends on coupler_tline's gap d(e_r).
    if e_r != 4.1:
        comp_default = coupled_line_bandpass_filter(e_r=4.1)
        assert comp.ports["e2"].center[1] != pytest.approx(
            comp_default.ports["e2"].center[1], abs=1e-2
        )


@pytest.mark.parametrize("shape", ["C", "U"])
@pytest.mark.parametrize(
    ("Z0", "ground_xs"),
    [(30, GROUND_XS), (50, "metal1_routing")],
)
@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_wilkinson_power_divider_respects_er(
    shape: str, Z0: float, ground_xs: str, e_r: float
) -> None:
    """wilkinson_power_divider forwards e_r to tline_corner for both C and U shapes."""
    expected_w = _calculate_width_from_Z0(Z0, SIGNAL_XS, ground_xs, e_r=e_r)
    comp = wilkinson_power_divider(
        Z0=Z0,
        shape=shape,
        ground_cross_section=ground_xs,
        e_r=e_r,
    )
    for port in comp.ports:
        assert port.width == pytest.approx(expected_w)


@pytest.mark.parametrize("e_r", [3.9, 4.1, 7.0])
def test_branch_line_coupler_respects_er(e_r: float) -> None:
    """branch_line_coupler keeps computing widths with e_r."""
    expected_w = _calculate_width_from_Z0(50, SIGNAL_XS, GROUND_XS, e_r=e_r)
    comp = branch_line_coupler(e_r=e_r)
    for port in comp.ports:
        assert port.width == pytest.approx(expected_w)


def test_tline_stripline_respects_er() -> None:
    """Stripline mode (two ground layers) propagates e_r in tline and tline_corner."""
    sig = "topmetal1_routing"
    gnd = ["metal3_routing", "topmetal2_routing"]
    w_39 = _calculate_width_from_Z0(50, sig, gnd, e_r=3.9)
    w_41 = _calculate_width_from_Z0(50, sig, gnd, e_r=4.1)
    assert not math.isclose(w_39, w_41, abs_tol=1e-3)

    c_line = tline(Z0=50, signal_cross_section=sig, ground_cross_section=gnd, e_r=3.9)
    c_corner = tline_corner(
        Z0=50, signal_cross_section=sig, ground_cross_section=gnd, e_r=3.9
    )
    assert c_line.ports["e1"].width == pytest.approx(w_39)
    assert c_corner.ports["e1"].width == pytest.approx(w_39)
