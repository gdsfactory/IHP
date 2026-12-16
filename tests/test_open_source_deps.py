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

    def names(reqs: list[str]) -> set[str]:
        return {Requirement(r).name.lower() for r in reqs}

    core = names(data["project"]["dependencies"])
    extras = data["project"].get("optional-dependencies", {})
    for pkg in CORE:
        assert pkg in core
    # gdsfactoryplus is only in its own opt-in extra
    assert "gdsfactoryplus" not in core
    assert names(extras["gdsfactoryplus"]) == {"gdsfactoryplus"}
    for extra, reqs in extras.items():
        if extra != "gdsfactoryplus":
            assert not names(reqs) & set(PROPRIETARY)
    # gsim is declared nowhere
    declared = core | {n for reqs in extras.values() for n in names(reqs)}
    assert "gsim" not in declared
    # CI opts in to the extra explicitly; the dev group never pulls it in
    dev = data["dependency-groups"]["dev"]
    assert "gdsfactoryplus" not in names(dev)
    assert not any("gdsfactoryplus" in r.lower() for r in dev)
    assert "gsim" not in names(dev)
    assert data["tool"]["gdsfactoryplus"]["pdk"]["name"] == "ihp"
    assert "gsim" not in data["tool"]


def export_lines(*args: str) -> list[str]:
    cmd = ["uv", "export", "--locked", "--no-hashes", "--no-emit-project", *args]
    out = subprocess.run(
        cmd, cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout
    return [line.lower() for line in out.splitlines()]


def test_install_closure_has_no_proprietary_packages() -> None:
    # Everything `pip install ihp-gdsfactory[...]` can pull in except the opt-in extra.
    lines = export_lines("--no-dev", "--all-extras", "--no-extra", "gdsfactoryplus")
    assert any(line.startswith("gflvs") for line in lines)  # export is not empty
    assert not any(line.startswith(PROPRIETARY) for line in lines)


def test_default_environment_has_no_proprietary_packages() -> None:
    # `uv sync` / `uv export` (default groups, no extras) never pull gdsfactoryplus.
    lines = export_lines()
    assert any(line.startswith("gflvs") for line in lines)
    assert not any(line.startswith(PROPRIETARY) for line in lines)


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
