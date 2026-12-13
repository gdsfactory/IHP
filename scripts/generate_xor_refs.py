"""Generate XOR reference layouts from the vendored upstream IHP PyCells.

Runs every PyCell listed in ``tests/xor_sweeps.py:FLAVOUR_SWEEPS[flavour]`` through the
repo's ``cni`` emulation and writes one OASIS per (device, sweep index) to
``tests/xor_ref/<flavour>/<device>_<i>.oas`` plus ``params.json`` with the
exact upstream parameters used. ``tests/test_xor_pcells.py`` XORs the
gdsfactory PCells against these committed refs, so tests never need the
PyCell runtime.

The vendored library's ``__init__`` is not executed: it needs
``pypreprocessor`` and registers KLayout libraries. Instead the ``*_code``
modules are loaded directly, with their ``#ifdef KLAYOUT`` blocks resolved
the way KLayout resolves them (see :func:`preprocess_ifdefs`).

Usage::

    python scripts/generate_xor_refs.py --flavour sg13g2
    python scripts/generate_xor_refs.py --flavour sg13cmos5l
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

import klayout.db as kdb

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from cni.dlo import PCellWrapper, PyCellContext  # noqa: E402
from cni.tech import Tech  # noqa: E402
from tests.xor_sweeps import FLAVOUR_SWEEPS  # noqa: E402

# Both vendored libraries register their Tech as "SG13_dev"; each run loads
# one flavour, whose ``sg13_tech`` reads its own ``<flavour>_tech.json``.
TECH_NAMES = {"sg13g2": "SG13_dev", "sg13cmos5l": "SG13_dev"}


def preprocess_ifdefs(source: str, defines: set[str]) -> str:
    """Resolve C-style ``#ifdef NAME`` / ``#else`` / ``#endif`` blocks.

    Lines of the inactive branch are blanked (not removed) so tracebacks
    keep the original line numbers. Nesting is not used upstream.
    """
    out, keep = [], True
    for line in source.splitlines():
        words = line.split()
        if words[:1] == ["#ifdef"]:
            keep = words[1] in defines
            out.append("")
        elif words[:1] == ["#else"]:
            keep = not keep
            out.append("")
        elif words[:1] == ["#endif"]:
            keep = True
            out.append("")
        else:
            out.append(line if keep else "")
    return "\n".join(out) + "\n"


def load_pycell_library(flavour: str) -> str:
    """Make ``<flavour>_pycell_lib`` importable without running its ``__init__``.

    Returns the package name the PyCell modules are reachable under.
    """
    package = f"{flavour}_pycell_lib"
    if package in sys.modules:
        return package
    root = REPO / "ihp" / "refs" / package
    os.environ.setdefault(
        "KLAYOUT_LYP_FILE",
        str(REPO / "ihp" / flavour / "klayout" / "tech" / f"{flavour}.lyp"),
    )
    stub = types.ModuleType(package)
    stub.__path__ = [str(root)]
    sys.modules[package] = stub
    importlib.import_module(f"{package}.sg13_tech")  # registers the Tech
    return package


def load_pycell(flavour: str, device: str, module: str | None = None) -> type:
    """Return the upstream PyCell class ``device`` (e.g. ``nmos``).

    ``module`` is the ``<module>_code.py`` defining it, when that is not
    ``device`` (``schottky_nbl1`` lives in ``schottky_code.py``).
    """
    package = load_pycell_library(flavour)
    module = module or device
    name = f"{package}.ihp.{module}_code"
    if name not in sys.modules:
        importlib.import_module(f"{package}.ihp")
        path = REPO / "ihp" / "refs" / package / "ihp" / f"{module}_code.py"
        module = types.ModuleType(name)
        module.__file__ = str(path)
        module.__package__ = f"{package}.ihp"
        sys.modules[name] = module
        source = preprocess_ifdefs(path.read_text(), {"KLAYOUT"})
        exec(compile(source, str(path), "exec"), module.__dict__)  # noqa: S102
    return getattr(sys.modules[name], device)


def generate_reference(
    flavour: str, device: str, params: dict, module: str | None = None
) -> tuple[kdb.Layout, dict]:
    """Run PyCell ``device`` with ``params`` (upstream naming) into a new layout.

    Parameters not given take the PyCell's declared defaults. Returns the
    layout and the full parameter set used. Unlike ``PCellWrapper.produce``
    this lets PyCell exceptions propagate.
    """
    impl = load_pycell(
        flavour, device, module
    )()  # first, so the vendored Tech is registered
    tech = Tech.get(TECH_NAMES[flavour])
    wrapper = PCellWrapper(impl, tech)
    unknown = set(params) - {d.name for d in wrapper.param_decls}
    if unknown:
        raise ValueError(f"{device}: unknown upstream params {sorted(unknown)}")
    values = {d.name: params.get(d.name, d.default) for d in wrapper.param_decls}

    layout = kdb.Layout()
    layout.dbu = tech.dataBaseUnits
    cell = layout.create_cell(device)
    with PyCellContext(tech, cell, impl):
        impl.addCellContext(cell)
        impl.setupParams(values)
        impl.genLayout()
    if cell.bbox().empty():
        raise RuntimeError(f"{device} {params}: PyCell produced no geometry")
    return layout, values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--flavour", choices=sorted(TECH_NAMES), default="sg13g2")
    parser.add_argument("sweeps", nargs="*", help="limit to these sweep ids")
    args = parser.parse_args()

    out_dir = REPO / "tests" / "xor_ref" / args.flavour
    out_dir.mkdir(parents=True, exist_ok=True)
    params_path = out_dir / "params.json"
    record = json.loads(params_path.read_text()) if params_path.exists() else {}

    options = kdb.SaveLayoutOptions()
    options.format = "OASIS"
    for name, sweep in FLAVOUR_SWEEPS[args.flavour].items():
        if args.sweeps and name not in args.sweeps:
            continue
        for path in out_dir.glob(f"{name}_*.oas"):
            if path.stem.removeprefix(
                f"{name}_"
            ).isdigit():  # not e.g. dantenna_guard_ring_0
                path.unlink()
        record[name] = []
        for i, params in enumerate(sweep["params"]):
            pycell = sweep.get("pycell", name)
            layout, values = generate_reference(
                args.flavour, pycell, params, sweep.get("module")
            )
            path = out_dir / f"{name}_{i}.oas"
            layout.write(str(path), options)
            record[name].append(values)
            print(f"wrote {path.relative_to(REPO)} ({path.stat().st_size} B)")

    params_path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
