"""Check the vendored IHP-Open-PDK assets against scripts/upstream_manifest.json."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import klayout.db as kdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "scripts" / "upstream_manifest.json").read_text())
DESTS = [entry["dest"] for entry in MANIFEST]
MAX_BYTES = 500 * 1024


def test_manifest_dests_unique_and_non_empty() -> None:
    assert DESTS
    assert len(DESTS) == len(set(DESTS))


@pytest.mark.parametrize("entry", MANIFEST, ids=DESTS)
def test_manifest_entry(entry: dict[str, str]) -> None:
    path = ROOT / entry["dest"]
    assert path.is_file()
    assert path.stat().st_size < MAX_BYTES
    assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]


@pytest.mark.parametrize("flavour", ["sg13g2", "sg13cmos5l"])
def test_flavour_contents(flavour: str) -> None:
    root = ROOT / "ihp" / flavour
    assert (root / "gds" / f"{flavour}_stdcell.oas").is_file()
    assert (root / "gds" / f"{flavour}_io.oas").is_file()
    assert any((root / "models" / "spice" / "ngspice").iterdir())
    assert (root / "em_stack").is_dir()
    assert (ROOT / "ihp" / "refs" / f"{flavour}_pycell_lib" / "__init__.py").is_file()


def test_sg13g2_only_assets() -> None:
    gds = ROOT / "ihp" / "sg13g2" / "gds"
    assert (gds / "sg13g2_pr.oas").is_file()
    assert len(list((gds / "sram").glob("*.oas"))) >= 30


def top_cell_names(path: Path) -> set[str]:
    layout = kdb.Layout()
    layout.read(str(path))
    return {cell.name for cell in layout.top_cells()}


@pytest.mark.parametrize("flavour", ["sg13g2", "sg13cmos5l"])
def test_stdcell_top_cells(flavour: str) -> None:
    names = top_cell_names(ROOT / "ihp" / flavour / "gds" / f"{flavour}_stdcell.oas")
    assert len(names) == 84


@pytest.mark.parametrize("flavour", ["sg13g2", "sg13cmos5l"])
def test_io_top_cells(flavour: str) -> None:
    names = top_cell_names(ROOT / "ihp" / flavour / "gds" / f"{flavour}_io.oas")
    assert {f"{flavour}_IOPadIn", f"{flavour}_Corner"} <= names


def test_sync_check_passes() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync_upstream.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_precommit_exclude_matches_only_vendored() -> None:
    import re

    import yaml

    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
    pattern = re.compile(config["exclude"])
    unmatched = [d for d in DESTS if not pattern.search(d)]
    assert not unmatched, unmatched
    for owned in (
        "ihp/sg13g2/gds/nmos.gds",
        "ihp/sg13g2/cells/fet_transistors.py",
        "ihp/sg13g2/klayout/tech/tech.lyt",
        "ihp/sg13g2/models/vacask/cornerMOSlv.lib",
        "ihp/sg13g2/models/spice/ngspice/local/ihp_inductor_rl.lib",
    ):
        assert not pattern.search(owned), owned
