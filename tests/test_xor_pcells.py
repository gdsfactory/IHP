"""XOR the gdsfactory sg13g2 PCells against the upstream IHP PyCell refs.

The refs in ``tests/xor_ref/sg13g2`` are produced by
``scripts/generate_xor_refs.py`` from the vendored upstream PyCells; the
sweeps live in ``tests/xor_sweeps.py``. Every layer must XOR to zero except
pin/text layers and the reviewed ``KNOWN_DIFFERENCES`` entries.
"""

from __future__ import annotations

import json
from pathlib import Path

import klayout.db as kdb
import pytest

from ihp import PDK
from ihp.sg13g2 import cells
from tests.xor_sweeps import KNOWN_DIFFERENCES, XOR_SWEEPS

REF_DIR = Path(__file__).parent / "xor_ref" / "sg13g2"
PARAMS = json.loads((REF_DIR / "params.json").read_text())
CASES = [(name, i) for name, sweep in PARAMS.items() for i in range(len(sweep))]


def ignored(layer: tuple[int, int]) -> bool:
    """Pin (datatype 2), label (datatype 25) and TEXT layers carry no geometry."""
    return layer[1] in (2, 25) or layer == (63, 0)


def layer_regions(cell: kdb.Cell) -> dict[tuple[int, int], kdb.Region]:
    """Merged region per (layer, datatype), skipping ignored and empty layers."""
    layout = cell.layout()
    regions = {}
    for li in layout.layer_indexes():
        info = layout.get_info(li)
        key = (info.layer, info.datatype)
        region = kdb.Region(cell.begin_shapes_rec(li)).merged()
        if not ignored(key) and not region.is_empty():
            regions[key] = region
    return regions


def xor_areas(ref: kdb.Cell, new: kdb.Cell) -> dict[tuple[int, int], float]:
    """XOR area in um^2 per layer, for layers that differ."""
    if ref.layout().dbu != new.layout().dbu:
        raise ValueError("ref and new layouts use different database units")
    dbu = ref.layout().dbu
    ref_regions, new_regions = layer_regions(ref), layer_regions(new)
    areas = {}
    for key in sorted(set(ref_regions) | set(new_regions)):
        diff = ref_regions.get(key, kdb.Region()) ^ new_regions.get(key, kdb.Region())
        if not diff.is_empty():
            areas[key] = diff.area() * dbu * dbu
    return areas


def gf_kwargs(name: str, upstream: dict) -> dict:
    """Translate the recorded upstream params to gdsfactory kwargs."""
    translate = XOR_SWEEPS[name]["translate"]
    return XOR_SWEEPS[name].get("kwargs", {}) | {
        gf_name: convert(upstream[up_name])
        for up_name, (gf_name, convert) in translate.items()
        if up_name in upstream
    }


@pytest.mark.parametrize("name,index", CASES, ids=[f"{n}_{i}" for n, i in CASES])
def test_xor_pcell(name: str, index: int) -> None:
    PDK.activate()
    ref = kdb.Layout()
    ref.read(str(REF_DIR / f"{name}_{index}.oas"))
    kwargs = gf_kwargs(name, PARAMS[name][index])
    new = getattr(cells, XOR_SWEEPS[name]["cell"])(**kwargs)

    areas = xor_areas(ref.top_cell(), new.kdb_cell)
    known = {
        layer: entry
        for (n, i, layer), entry in KNOWN_DIFFERENCES.items()
        if (n, i) == (name, index)
    }
    failures = {k: v for k, v in areas.items() if k not in known}
    assert not failures, f"{name}_{index} {kwargs}: " + ", ".join(
        f"{layer[0]}/{layer[1]} XOR={area:.4f}um2" for layer, area in failures.items()
    )
    stale = [k for k in known if k not in areas]
    assert not stale, f"{name}_{index}: stale KNOWN_DIFFERENCES entry for {stale}"
    changed = {
        k: (known[k][0], round(areas[k], 3))
        for k in known
        if abs(areas[k] - known[k][0]) > 1e-3
    }
    assert not changed, f"{name}_{index}: known XOR area changed (was, now): {changed}"
    if known:
        pytest.xfail(f"{name}_{index}: {next(iter(known.values()))[1]}")


def test_sweeps_match_refs() -> None:
    """Every sweep has its refs generated, and nothing stale is left over."""
    assert {n: len(s["params"]) for n, s in XOR_SWEEPS.items()} == {
        n: len(p) for n, p in PARAMS.items()
    }
    for name, sweep in XOR_SWEEPS.items():
        for override, recorded in zip(sweep["params"], PARAMS[name], strict=True):
            assert override.items() <= recorded.items(), (name, override)
    expected = {f"{n}_{i}.oas" for n, i in CASES}
    assert {p.name for p in REF_DIR.glob("*.oas")} == expected
