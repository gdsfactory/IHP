"""Every model library a cell references exists; simulators load the new tree."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import shutil
import subprocess
from pathlib import Path

import pytest

import ihp.sg13g2.cells as cells

ROOT = Path(__file__).resolve().parent.parent
NGSPICE_DIR = ROOT / "ihp/sg13g2/models/spice/ngspice"
OSDI_DIR = ROOT / "ihp/sg13g2/models/vacask/osdi"


def schematic_functions():
    for info in pkgutil.iter_modules(cells.__path__):
        module = importlib.import_module(f"ihp.sg13g2.cells.{info.name}")
        for name, fn in inspect.getmembers(module, inspect.isfunction):
            if (
                name.endswith("_schematic")
                and not name.startswith("_")
                and fn.__module__ == module.__name__
            ):
                yield pytest.param(fn, id=f"{info.name}.{name}")


@pytest.mark.parametrize("factory", list(schematic_functions()))
def test_model_libraries_exist(factory) -> None:
    for model in factory().info.get("models", []):
        library = model.get("library")
        if library:
            assert library.startswith("ihp/sg13g2/models/"), library
            assert (ROOT / library).is_file(), f"missing {library}"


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
