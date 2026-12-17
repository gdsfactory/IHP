"""SPICE -> Verilog-A generation through oxymorph (scripts/spice_to_veriloga.py)."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "spice_to_veriloga.py"
ESD_LIB = ROOT / "ihp/sg13g2/models/spice/ngspice/sg13g2_esd.lib"


def load_script():
    spec = importlib.util.spec_from_file_location("spice_to_veriloga", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_esd_subckts_become_modules() -> None:
    va = load_script().spice_to_veriloga(ESD_LIB.read_text())
    for name in ("diodevdd_2kv", "diodevss_4kv"):
        match = re.search(rf"module {name}\s*\(([^)]*)\)", va)
        assert match, f"no module {name}"
        assert {p.strip() for p in match.group(1).split(",")} == {"VDD", "PAD", "VSS"}


def test_raw_lib_converts() -> None:
    """IHP's ``.MODEL name type ( params )`` cards convert as written, no preprocessing."""
    text = ESD_LIB.read_text()
    assert re.search(r"^\.MODEL\s+\S+\s+\S+\s*\(", text, re.I | re.M)
    va = load_script().spice_to_veriloga(text)
    assert "module diodevdd_2kv" in va
    assert "parameter rs = 289.6;" in va
    assert "224.9559" in va


def test_cli_writes_va(tmp_path: Path) -> None:
    out = tmp_path / "esd.va"
    subprocess.run([sys.executable, str(SCRIPT), str(ESD_LIB), str(out)], check=True)
    assert "module diodevdd_2kv" in out.read_text()


def test_model_parameters_survive() -> None:
    text = ESD_LIB.read_text()
    va = load_script().spice_to_veriloga(text)
    names = set(
        re.findall(r"(\w+)\s*=", " ".join(re.findall(r"\.MODEL[^\n]*", text)))
    ) - {"tnom", "level"}
    assert names, "no model parameters parsed"
    for name in names:
        assert re.search(rf"\b{name}\b", va), f"parameter {name} missing"
    assert "224.9559" in va
