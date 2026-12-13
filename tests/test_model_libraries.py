"""Every model library a cell references exists, with its sections; simulators load the new tree."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import kfactory as kf
import pytest

import ihp.sg13cmos5l
import ihp.sg13g2
from ihp.common.model_libraries import library_sections

ROOT = Path(__file__).resolve().parent.parent
NGSPICE_DIR = ROOT / "ihp/sg13g2/models/spice/ngspice"
OSDI_DIR = ROOT / "ihp/sg13g2/models/vacask/osdi"


FLAVOURS = {"sg13g2": ihp.sg13g2, "sg13cmos5l": ihp.sg13cmos5l}
# Cells without defaults for every argument.
NEEDS_ARGUMENTS = {"pack_doe", "pack_doe_grid"}
CASES = [
    pytest.param(flavour, name, id=f"{flavour}-{name}")
    for flavour, package in FLAVOURS.items()
    for name in sorted(package.PDK.cells.keys() - NEEDS_ARGUMENTS)
]


@pytest.mark.parametrize("flavour,name", CASES)
def test_model_libraries_exist(flavour: str, name: str) -> None:
    """Each model library of a PDK cell is its flavour's, and defines its sections."""
    pdk = FLAVOURS[flavour].PDK
    pdk.activate()
    factory = kf.kcl.factories[pdk.cells[name]().factory_name]
    if not factory.schematic_driven():
        return
    for model in factory.get_schematic().info.get("models", []):
        library = model["library"]
        assert library.startswith(f"ihp/{flavour}/models/"), library
        path = ROOT / library
        assert path.is_file(), f"missing {library}"
        missing = set(model["sections"]) - library_sections(path)
        assert not missing, f"{library} lacks sections {sorted(missing)}"


@pytest.fixture(scope="module")
def osdi() -> Path:
    if shutil.which("ngspice") is None:
        pytest.skip("ngspice not on PATH")
    if not (OSDI_DIR / "psp103.osdi").exists():
        if shutil.which("openvaf-r") is None:
            pytest.skip("OSDI not built and openvaf-r not on PATH")
        subprocess.run(["make", "osdi"], cwd=ROOT, check=True)
    return OSDI_DIR


def ngspice_op(tmp_path: Path, deck: str, probe: str) -> float:
    """Run an OP with the OSDI loads of gf.spiceinit; return the probed value.

    ngspice only honours ./.spiceinit (upstream's, $PDK_ROOT-based) from the cwd,
    so gf.spiceinit's ``osdi`` lines are replayed as ``pre_osdi`` in the deck's
    control block, which ngspice runs before parsing the netlist.
    """
    pre = [
        f"pre_{line}"
        for line in (NGSPICE_DIR / "gf.spiceinit").read_text().splitlines()
        if line.startswith("osdi ")
    ]
    assert pre
    control = "\n".join([".control", *pre, "run", f"print {probe}", ".endc"])
    title, body = deck.split("\n", 1)
    (tmp_path / "op.cir").write_text(f"{title}\n{control}\n.op\n{body}")
    proc = subprocess.run(
        ["ngspice", "-n", "-b", str(tmp_path / "op.cir")],
        cwd=NGSPICE_DIR,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    out = proc.stdout + proc.stderr
    line = next((x for x in out.splitlines() if x.startswith(f"{probe} =")), None)
    assert line, out
    return float(line.split("=")[1])


def test_nmos_operating_point(osdi: Path, tmp_path: Path) -> None:
    deck = f""".title nmos op
.lib {NGSPICE_DIR / "cornerMOSlv.lib"} mos_tt
vd d 0 1.2
vg g 0 1.2
xn d g 0 0 sg13_lv_nmos w=1u l=0.13u
.end
"""
    assert abs(ngspice_op(tmp_path, deck, "i(vd)")) > 0


def test_npn_operating_point(osdi: Path, tmp_path: Path) -> None:
    deck = f""".title npn op
.lib {NGSPICE_DIR / "cornerHBT.lib"} hbt_typ
vc c 0 1.0
vb b 0 0.8
xq c b 0 0 npn13G2 Nx=1 we=0.07u le=0.9u
.end
"""
    assert abs(ngspice_op(tmp_path, deck, "i(vc)")) > 0


@pytest.mark.skipif(shutil.which("Xyce") is None, reason="Xyce not on PATH")
def test_xyce_parses_vendored_libs(tmp_path: Path) -> None:
    deck = tmp_path / "p.cir"
    deck.write_text(
        f"xyce parse\n.lib {ROOT / 'ihp/sg13g2/models/spice/xyce/cornerRES.lib'} res_typ\n.end\n"
    )
    assert subprocess.run(["Xyce", "-syntax", str(deck)], check=False).returncode == 0
