"""The PDK must install without proprietary packages."""

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
PROPRIETARY = ("gdsfactoryplus", "gsim")
CORE = ("gflvs", "gfschema", "oxymorph", "gfpex")


def _name(req: str) -> str:
    return (
        req.split(";")[0]
        .replace("[", " ")
        .replace(">", " ")
        .replace("=", " ")
        .replace("~", " ")
        .replace("<", " ")
        .split()[0]
        .lower()
    )


def test_pyproject_deps() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    core = {_name(r) for r in data["project"]["dependencies"]}
    extras = {
        _name(r)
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
