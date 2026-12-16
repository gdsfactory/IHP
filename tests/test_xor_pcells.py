"""XOR the gdsfactory PCells of every flavour against the upstream PyCell refs.

The refs in ``tests/xor_ref/<flavour>`` are produced by
``scripts/generate_xor_refs.py --flavour <flavour>`` from the vendored
upstream PyCells; the sweeps live in ``tests/xor_sweeps.py``. Every layer
must XOR to zero except pin/text layers and the reviewed
``FLAVOUR_KNOWN_DIFFERENCES`` entries.
"""

from __future__ import annotations

import json
from pathlib import Path

import klayout.db as kdb
import pytest
from xor_sweeps import FLAVOUR_KNOWN_DIFFERENCES, FLAVOUR_SWEEPS

import ihp.sg13cmos5l
import ihp.sg13g2

FLAVOURS = {"sg13g2": ihp.sg13g2, "sg13cmos5l": ihp.sg13cmos5l}
REF_ROOT = Path(__file__).parent / "xor_ref"
PARAMS = {
    flavour: json.loads((REF_ROOT / flavour / "params.json").read_text())
    for flavour in FLAVOURS
}
CASES = [
    (flavour, name, i)
    for flavour, recorded in PARAMS.items()
    for name, sweep in recorded.items()
    for i in range(len(sweep))
]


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


def gf_kwargs(flavour: str, name: str, upstream: dict) -> dict:
    """Translate the recorded upstream params to gdsfactory kwargs."""
    sweep = FLAVOUR_SWEEPS[flavour][name]
    translate = sweep["translate"]
    return sweep.get("kwargs", {}) | {
        gf_name: convert(upstream[up_name])
        for up_name, (gf_name, convert) in translate.items()
        if up_name in upstream
    }


@pytest.mark.parametrize(
    "flavour,name,index", CASES, ids=[f"{f}-{n}_{i}" for f, n, i in CASES]
)
def test_xor_pcell(flavour: str, name: str, index: int) -> None:
    package = FLAVOURS[flavour]
    package.PDK.activate()
    ref = kdb.Layout()
    ref.read(str(REF_ROOT / flavour / f"{name}_{index}.oas"))
    kwargs = gf_kwargs(flavour, name, PARAMS[flavour][name][index])
    cell = FLAVOUR_SWEEPS[flavour][name]["cell"]
    new = getattr(package.cells, cell)(**kwargs)

    areas = xor_areas(ref.top_cell(), new.kdb_cell)
    known = {
        layer: entry
        for (n, i, layer), entry in FLAVOUR_KNOWN_DIFFERENCES[flavour].items()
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


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_sweeps_match_refs(flavour: str) -> None:
    """Every sweep has its refs generated, and nothing stale is left over."""
    sweeps, recorded = FLAVOUR_SWEEPS[flavour], PARAMS[flavour]
    assert {n: len(s["params"]) for n, s in sweeps.items()} == {
        n: len(p) for n, p in recorded.items()
    }
    for name, sweep in sweeps.items():
        for override, params in zip(sweep["params"], recorded[name], strict=True):
            assert override.items() <= params.items(), (name, override)
    expected = {f"{n}_{i}.oas" for f, n, i in CASES if f == flavour}
    assert {p.name for p in (REF_ROOT / flavour).glob("*.oas")} == expected
