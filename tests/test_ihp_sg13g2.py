"""Smoke tests for the ``ihp.sg13g2`` flavour and the ``ihp`` shim."""

import ihp
import ihp.cells.fet_transistors
import ihp.sg13g2
import ihp.sg13g2.cells.fet_transistors


def test_sg13g2_pdk_activates() -> None:
    ihp.sg13g2.PDK.activate()
    assert len(ihp.sg13g2.PDK.cells) > 140


def test_shim_reexports_same_objects() -> None:
    assert ihp.PDK is ihp.sg13g2.PDK
    assert ihp.cells.fet_transistors is ihp.sg13g2.cells.fet_transistors


def test_routing_strategy_cross_sections_exist() -> None:
    pdk = ihp.sg13g2.PDK
    for name, strategy in pdk.routing_strategies.items():
        xs = strategy.keywords.get("cross_section")
        if isinstance(xs, str):
            assert xs in pdk.cross_sections, f"{name}: unknown cross_section {xs!r}"
