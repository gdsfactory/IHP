"""Mixer5GHz.gsch: built by GDSFactory+, wired as the SPICE netlist."""

from __future__ import annotations

import json
import runpy
from collections import defaultdict
from pathlib import Path

import pytest

pytest.importorskip("gdsfactoryplus")
from gdsfactoryplus.compile import build_nyancir_gds  # noqa: E402

CONVERTER = runpy.run_path(
    str(Path(__file__).parents[1] / "tools/Mixer5GHz/pic_yml_to_gsch.py")
)
# SPICE pin order -> cell port; the nmos bulk has no port on the cell.
PINS = {
    "nmos": ("D", "G", "S", None),
    "rppd": ("P1", "P2"),
    "cmim": ("PLUS", "MINUS"),
    "inductor2": ("P1", "P2"),
}


def _nets(pairs) -> set[frozenset]:
    """Merge pairwise connections into nets of ``(instance, port)``."""
    nets: list[set] = []
    for pair in pairs:
        touching = [net for net in nets if net & set(pair)]
        merged = set(pair).union(*touching)
        nets = [net for net in nets if net not in touching] + [merged]
    return {frozenset(net) for net in nets}


@pytest.mark.parametrize("gsch", CONVERTER["OUTPUTS"], ids=["pdk", "sample-project"])
def test_gsch_is_regenerated(gsch: Path) -> None:
    assert json.loads(gsch.read_text()) == CONVERTER["convert"](), (
        "stale: run tools/Mixer5GHz/pic_yml_to_gsch.py"
    )


def test_gsch_meets_the_editor_schema() -> None:
    """Required keys of the editor's document spec (Mosaic common/device-spec)."""
    for key, doc in json.loads(CONVERTER["OUTPUTS"][0].read_text()).items():
        required = {"type", "x", "y"} | (
            {"rx", "ry"} if doc["type"] == "wire" else {"name"}
        )
        assert required <= doc.keys(), (key, sorted(required - doc.keys()))


def test_gdsfactoryplus_builds_the_spice_netlist(tmp_path: Path) -> None:
    gsch = CONVERTER["OUTPUTS"][0]
    dschematic = tmp_path / "Mixer5GHz.json"
    result = build_nyancir_gds(
        str(gsch), str(tmp_path / "Mixer5GHz.gds"), "ihp.PDK", str(dschematic)
    )
    assert (tmp_path / "Mixer5GHz.gds").stat().st_size
    # Schematic wires are not layout routes: the layout leaves every net open.
    assert all(w.startswith("Unrouted connection") for w in result["warnings"])

    cells = {
        doc["name"]: doc["model"].rpartition(".")[2]
        for doc in json.loads(gsch.read_text()).values()
        if "model" in doc
    }
    spice = defaultdict(set)
    for name, nodes in CONVERTER["spice_nets"](CONVERTER["SPICE"]).items():
        for port, node in zip(PINS[cells[name]], nodes, strict=True):
            if port:
                spice[node].add((name, port))

    built = json.loads(dschematic.read_text())
    pairs = [tuple((p["instance"], p["port"]) for p in c["net"]) for c in built["nets"]]
    assert _nets(pairs) == {frozenset(net) for net in spice.values() if len(net) > 1}
    for port, ref in built["ports"].items():
        assert (ref["instance"], ref["port"]) in spice[port]


def test_sample_project_builds_the_layout(tmp_path: Path) -> None:
    script = CONVERTER["OUTPUTS"][1].with_suffix(".py")
    gds, unrouted = runpy.run_path(str(script))["build"](tmp_path / "Mixer5GHz.gds")
    assert gds.stat().st_size
    assert all(w.startswith("Unrouted connection") for w in unrouted)
