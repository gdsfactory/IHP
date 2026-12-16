"""The PDK must install without proprietary packages."""

import subprocess
import sys
import tomllib
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).parent.parent
PROPRIETARY = ("gdsfactoryplus", "gsim")
CORE = ("gflvs", "gfschema", "oxymorph", "gfpex")


def test_pyproject_deps() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    core = {Requirement(r).name.lower() for r in data["project"]["dependencies"]}
    extras = {
        Requirement(r).name.lower()
        for reqs in data["project"].get("optional-dependencies", {}).values()
        for r in reqs
    }
    for pkg in PROPRIETARY:
        assert pkg not in core | extras
    for pkg in CORE:
        assert pkg in core
    assert "gdsfactoryplus" not in data.get("tool", {})


def test_lock_has_no_proprietary_packages() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    names = {p["name"] for p in lock["package"]}
    assert not names & set(PROPRIETARY)


def test_import_ihp_pulls_no_proprietary_modules() -> None:
    code = (
        "import sys, ihp; "
        "assert 'gdsfactoryplus' not in sys.modules and 'gsim' not in sys.modules"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_no_private_index() -> None:
    uv = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["uv"]
    assert "gfp-private" not in {i.get("name") for i in uv.get("index", [])}
    assert not set(uv.get("sources", {})) & set(CORE)


def test_core_floor_versions() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    specs = {
        r.name.lower(): str(r.specifier)
        for r in map(Requirement, data["project"]["dependencies"])
    }
    assert {pkg: specs[pkg] for pkg in CORE} == {
        "gflvs": ">=0.4.1",
        "gfpex": ">=0.5.0",
        "gfschema": ">=0.2.0",
        "oxymorph": ">=0.1.1",
    }


def test_lock_from_pypi() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    sources = {p["name"]: p["source"] for p in lock["package"] if p["name"] in CORE}
    assert set(sources) == set(CORE)
    for source in sources.values():
        assert source == {"registry": "https://pypi.org/simple"}
