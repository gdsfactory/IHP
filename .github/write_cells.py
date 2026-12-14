import base64
import functools
import importlib
import inspect
import pkgutil
import warnings

import kwasm.embed
import matplotlib as mpl
import matplotlib.pyplot as plt
from gdsfactory.get_factories import get_cells

import ihp.sg13cmos5l
import ihp.sg13g2
from ihp.sg13g2.config import PATH

mpl.use("Agg")
warnings.filterwarnings("ignore", category=DeprecationWarning)

filepath_3d = PATH.repo / "docs" / "_static" / "3d"
filepath_3d.mkdir(parents=True, exist_ok=True)

kwasm_dir = PATH.repo / "docs" / "kwasm"
gds_dir = kwasm_dir / "gds"

skip = {
    "LIBRARY",
    "circuit_names",
    "component_factory",
    "component_names",
    "container_names",
    "component_names_test_ports",
    "component_names_skip_test",
    "component_names_skip_test_ports",
    "dataclasses",
    "library",
    "waveguide_template",
    # utilities, not cells
    "import_gds",
}

skip_plot: tuple[str, ...] = ("",)
skip_settings: tuple[str, ...] = ("flatten", "safe_cell_names")


def _setup_kwasm_viewer() -> None:
    gds_dir.mkdir(parents=True, exist_ok=True)
    viewer_path = kwasm_dir / "viewer.html"
    if viewer_path.exists():
        return
    template = kwasm.embed._read_artifacts()
    template = template.replace("KWASM_GDS_B64", "")
    lyp_path = PATH.lyp
    if lyp_path.exists():
        lyp_b64 = base64.b64encode(lyp_path.read_bytes()).decode("ascii")
        template = template.replace("KWASM_LYP_B64", lyp_b64)
    else:
        template = template.replace("KWASM_LYP_B64", "")
    template = template.replace("KWASM_LYRDB_B64", "")
    template = template.replace("KWASM_NETLIST_B64", "")
    viewer_path.write_text(template)


def make_3d_glb(name, cell_dict, package, prefix=""):
    """Export a cell's 3D scene as a binary GLB file.

    Returns the filename relative to _static/3d/, or None on failure.
    """
    if name in get_cells(package.cells.io) or name in get_cells(package.cells.sram):
        return None  # the IO/SRAM macros take hours to extrude; their 2D views stay
    try:
        cell_fn = cell_dict[name]
        sig = inspect.signature(cell_fn)
        params = {}
        for p in sig.parameters:
            default = sig.parameters[p].default
            if (
                isinstance(default, int | float | str | tuple)
                and p not in skip_settings
            ):
                params[p] = default
        c = cell_fn(**params)
        scene = c.to_3d(
            layer_views=package.LAYER_VIEWS, layer_stack=package.LAYER_STACK
        )
        filename = f"{prefix}{name}.glb"
        scene.export(str(filepath_3d / filename))
        return filename
    except Exception as e:
        print(f"  [3D skip] {name}: {e}")
        return None


def reference(name, cell_dict, module_path) -> str:
    """The mkdocstrings directive of a cell; a ``partial`` (griffe cannot resolve it) is described instead."""
    cell = cell_dict[name]
    if isinstance(cell, functools.partial):
        settings = ", ".join(f"{k}={v!r}" for k, v in cell.keywords.items())
        return f"`{name}` is `{cell.func.__module__}.{cell.func.__name__}({settings})`."
    return f"::: {module_path}.{name}"


def write_cell_entry(f, name, cell_dict, package, module_path, prefix=""):
    """Write a single cell's entry (autofunction + plot + 3D viewer); output files are named ``<prefix><name>``."""
    sig = inspect.signature(cell_dict[name])
    kwargs = ", ".join(
        [
            f"{p}={repr(sig.parameters[p].default)}"
            for p in sig.parameters
            if isinstance(sig.parameters[p].default, int | float | str | tuple)
            and p not in skip_settings
        ]
    )
    if name in skip_plot:
        f.write(
            f"""

## {name}


{reference(name, cell_dict, module_path)}

"""
        )
    else:
        f.write(
            f"""

## {name}


{reference(name, cell_dict, module_path)}

"""
        )

        # Generate 3D GLB before writing tabs
        glb_file = make_3d_glb(name, cell_dict, package, prefix)

        # Write GDS and save PNG for Static/Dynamic/3D tabs
        try:
            c = cell_dict[name]()
            c.write_gds(gds_dir / f"{prefix}{name}.gds")
            c.plot()
            plt.savefig(gds_dir / f"{prefix}{name}.png")
            plt.close()

            f.write('=== "Static"\n\n')
            f.write(f"    ![{name}](kwasm/gds/{prefix}{name}.png)\n\n")
            f.write('=== "Dynamic"\n\n')
            f.write(
                f'    <iframe src="kwasm/viewer.html?url=gds/{prefix}{name}.gds"'
                f' loading="lazy" width="100%" height="400"'
                f' style="border:none"></iframe>\n\n'
            )
            if glb_file:
                f.write('=== "3D"\n\n')
                f.write(
                    f'    <iframe class="viewer-3d"'
                    f' src="_static/3d/viewer.html?file={glb_file}"'
                    f' width="100%" height="500px" frameborder="0"'
                    f' loading="lazy"></iframe>\n\n'
                )
        except Exception as e:
            print(f"  [kwasm skip] {name}: {e}")

        f.write(
            f"""```python
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)

import {package.__name__} as pdk

pdk.PDK.activate()

c = pdk.cells.{name}({kwargs}).copy()
c.draw_ports()
c.plot()
```
"""
        )


_setup_kwasm_viewer()


# One parametric cells page per flavour.
PAGES = [
    (ihp.sg13g2, "cells.md", "SG13G2", ""),
    (ihp.sg13cmos5l, "cells_sg13cmos5l.md", "SG13CMOS5L", "sg13cmos5l_"),
]


def defining_modules(package) -> dict[str, str]:
    """Cell name -> the ``<package>.cells.<module>`` that defines it (mkdocstrings cannot follow every
    re-export of the cells package, e.g. SG13CMOS5L's ``partial`` cells)."""
    found = {}
    for info in pkgutil.iter_modules(package.cells.__path__):
        module = importlib.import_module(f"{package.cells.__name__}.{info.name}")
        for name in get_cells(module):
            found.setdefault(name, module.__name__)
    return found


for package, page, title, prefix in PAGES:
    package.PDK.activate()
    cells = package.PDK.cells
    modules = defining_modules(package)
    with open(PATH.repo / "docs" / page, "w+") as f:
        f.write(
            f"""

{title} Parametric Cells
=============================

Here are the parametric components available in the `{package.__name__}` PDK.
"""
        )
        for name in sorted(cells.keys()):
            if name in skip or name.startswith("_"):
                continue
            print(title, name)
            write_cell_entry(
                f,
                name,
                cells,
                package,
                modules.get(name, f"{package.__name__}.cells"),
                prefix,
            )
