"""Cross-check with the vendored upstream KLayout DRC runner (``ihp/<flavour>/klayout/drc/run_drc.py``).

``run_drc.py`` is imported and its ``main`` run as its ``__main__`` block does, with its default rule set (the
main tables, offgrid, angle and the extra ``maximal`` deck) except density (``--no_density``: density is a
chip-level rule that fill satisfies, a lone cell always fails it); antenna rules are off by default. Two steps of
``__main__`` are replaced: ``check_klayout_version`` reads the IHP-Open-PDK ``versions.txt``, which is not vendored
(the binary's version is checked here instead), and ``workers_count`` is set to 1. ``run_drc`` calls ``klayout``
on PATH, so a ``klayout`` link to the binary goes first on PATH.

The klayout application is found as in ``test_klayout_lvs.py``; without one the tests skip.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

import gdsfactory as gf
import pytest
from test_klayout_lvs import KLAYOUT

pytestmark = pytest.mark.skipif(
    KLAYOUT is None,
    reason="no klayout binary (the pip klayout module cannot run the deck's Ruby DRC DSL)",
)

SAMPLES = [
    ("sg13g2", "sg13g2_inv_1"),
    ("sg13g2", "sg13g2_IOPadIn"),
    ("sg13g2", "inductor2"),
    ("sg13cmos5l", "sg13cmos5l_inv_1"),
    ("sg13cmos5l", "sg13cmos5l_IOPadIn"),
]


def run_drc(flavour: str, component, tmp_path: Path, monkeypatch) -> set[str]:
    """The rules the vendored ``run_drc.py`` flags on *component* (its default rule set, no density)."""
    layout = tmp_path / "layout.gds"
    component.write_gds(layout)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "klayout").symlink_to(KLAYOUT)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")

    path = (
        Path(importlib.import_module(f"ihp.{flavour}").__file__).parent
        / "klayout"
        / "drc"
        / "run_drc.py"
    )
    spec = importlib.util.spec_from_file_location(f"run_drc_{flavour}", path)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    monkeypatch.setattr(runner, "check_klayout_version", lambda: None)
    monkeypatch.setattr(runner, "workers_count", 1, raising=False)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(path),
            f"--path={layout}",
            f"--topcell={component.name}",
            f"--run_dir={run_dir}",
            "--no_density",
        ],
    )
    status = runner.main(run_dir, runner.parse_args())
    reports = sorted(run_dir.glob("*.lyrdb"))
    assert reports, "run_drc.py wrote no report"
    rules = set().union(*map(runner.get_rules_with_violations, reports))
    assert status == (1 if rules else 0)
    return rules


def test_klayout_version() -> None:
    """``run_drc.py`` wants KLayout >= 0.30.5 (its README's tested setup)."""
    version = subprocess.run(
        [str(KLAYOUT), "-b", "-v"], capture_output=True, text=True, check=True
    ).stdout.split()[-1]
    assert tuple(map(int, version.split("."))) >= (0, 30, 5), version


@pytest.mark.parametrize(("flavour", "cell"), SAMPLES)
def test_sample_is_drc_clean(flavour: str, cell: str, tmp_path, monkeypatch) -> None:
    package = importlib.import_module(f"ihp.{flavour}")
    package.PDK.activate()
    start = time.perf_counter()
    rules = run_drc(flavour, getattr(package.cells, cell)(), tmp_path, monkeypatch)
    print(f"{flavour} {cell}: DRC in {time.perf_counter() - start:.1f} s")
    assert rules == set()


@pytest.mark.parametrize("flavour", ["sg13g2", "sg13cmos5l"])
def test_deck_flags_a_narrow_metal1(flavour: str, tmp_path, monkeypatch) -> None:
    """Negative control: a 0.1 µm wide Metal1 line (minimum 0.16 µm) fails ``M1.a``."""
    package = importlib.import_module(f"ihp.{flavour}")
    package.PDK.activate()
    component = gf.Component(f"narrow_metal1_{flavour}")
    component.add_polygon(
        [(0, 0), (5, 0), (5, 0.1), (0, 0.1)], layer=package.LAYER.Metal1drawing
    )
    assert "M1.a" in run_drc(flavour, component, tmp_path, monkeypatch)
