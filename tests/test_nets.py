"""Net extraction for the EM tools (tools/common/nets.py)."""

from __future__ import annotations

import gdsfactory as gf
import pytest

import ihp.sg13cmos5l
import ihp.sg13g2
from tools.common.nets import extract_nets, layer_name


def test_inductor2_nets() -> None:
    """The spiral is one conductor from P1 to P2 (a DC short, as gflvs and the deck trace it): one net, named by
    the port labels on the pin layer, both terminals on it."""
    ihp.sg13g2.PDK.activate()
    component = ihp.sg13g2.cells.inductor2()
    nets = extract_nets(component, "sg13g2")
    assert set(nets.terminals) == {"P1", "P2"}
    (net,) = nets.nets
    assert net in {"P1", "P2"}
    assert {t.net for t in nets.terminals.values()} == {net}
    assert {t.layer for t in nets.terminals.values()} == {"TopMetal2drawing"}
    assert nets.terminals["P1"].position == pytest.approx(component.ports["P1"].center)
    spiral = nets.nets[net]["TopMetal2drawing"]
    assert (
        sum(polygon.area for polygon in spiral) > 100
    )  # um^2: the whole ring, not the pin squares


def test_via_stack_is_one_net() -> None:
    ihp.sg13g2.PDK.activate()
    component = ihp.sg13g2.cells.via_stack(top_layer="Metal3")
    nets = extract_nets(component, "sg13g2")
    (net,) = nets.nets
    layers = set(nets.nets[net])
    assert {"Metal1drawing", "Via1drawing", "Metal2drawing", "Via2drawing"} <= layers
    assert "Metal3drawing" in layers
    assert {t.net for t in nets.terminals.values()} == {net}


def test_inverter_nets_cmos5l() -> None:
    """The stdcell's pin labels name its four nets; Metal1 carries each of them."""
    ihp.sg13cmos5l.PDK.activate()
    nets = extract_nets(ihp.sg13cmos5l.cells.sg13cmos5l_inv_1(), "sg13cmos5l")
    assert set(nets.nets) == {"A", "Y", "VDD", "VSS"}
    assert all(nets.nets[net]["Metal1drawing"] for net in nets.nets)
    assert {name: t.net for name, t in nets.terminals.items()} == {
        name: name for name in ("A", "Y", "VDD", "VSS")
    }


def test_wrong_flavour_raises() -> None:
    """The component's flavour must be the active PDK: extract_nets never switches it."""
    ihp.sg13g2.PDK.activate()
    component = ihp.sg13g2.cells.via_stack()
    with pytest.raises(ValueError, match="IHP_SG13CMOS5L"):
        extract_nets(component, "sg13cmos5l")


def test_layer_name_of_unknown_layer_raises() -> None:
    with pytest.raises(ValueError, match=r"\(999, 7\)"):
        layer_name(gf.kdb.LayerInfo(999, 7), "sg13g2")
