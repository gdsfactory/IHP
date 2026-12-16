"""Each flavour's showcase die places every cell, or says why not."""

from __future__ import annotations

import importlib
import time

import gdsfactory as gf
import pytest


def cell_names(die: gf.Component) -> set[str]:
    """Names of the die and every cell under it."""
    return {die.kcl[index].name for index in die.called_cells()} | {die.name}


@pytest.mark.parametrize("flavour", ["sg13g2", "sg13cmos5l"])
def test_die_showcase(flavour: str) -> None:
    package = importlib.import_module(f"ihp.{flavour}")
    sample = importlib.import_module(f"ihp.{flavour}.samples.die_showcase")
    start = time.perf_counter()
    die = sample.die_showcase()
    assert time.perf_counter() - start < 120

    placed = set(die.info["placed_cells"])
    assert placed.isdisjoint(sample.SKIPPED) and all(sample.SKIPPED.values())
    assert placed | set(sample.SKIPPED) == set(package.PDK.cells)
    in_die = cell_names(die)
    for name in placed - {"sealring"}:  # each at its defaults, in the hierarchy
        assert package.PDK.cells[name]().name in in_die, name
    assert any("sealring_W" in name for name in in_die)  # sized to the die

    families = die.info["families"]
    assert sum(f == "Standard cells" for f in families.values()) == 84
    io = {
        n
        for n in package.PDK.cells
        if n.startswith(f"{flavour}_") and not n[len(flavour) + 1 :].islower()
    }
    assert io <= placed
    assert {n for n, f in families.items() if f == "IO"} == {
        n for n in io if "IOPad" in n or "Filler" in n or n.endswith("_Corner")
    }

    if flavour == "sg13cmos5l":
        for layer in ("Metal5drawing", "TopMetal2drawing"):
            region = gf.kdb.Region(die.begin_shapes_rec(gf.get_layer(layer)))
            assert region.is_empty(), layer


def test_io_side_rejects_pads_longer_than_the_side() -> None:
    from ihp.common.showcase import io_side

    pad = gf.Component()
    pad.add_polygon([(0, 0), (80, 0), (80, 180), (0, 180)], layer=(1, 0))
    with pytest.raises(ValueError, match="too short"):
        io_side(["pad", "pad"], [], 100, {"pad": lambda: pad})
