# IHP GDSFactory PDK

IHP's SG13G2 is an open-source 130nm SiGe BiCMOS technology for RF/mmWave electronics.

<!-- BADGES:START -->
[![Docs](https://github.com/gdsfactory/ihp/actions/workflows/pages.yml/badge.svg)](https://github.com/gdsfactory/ihp/actions/workflows/pages.yml)
[![Tests](https://github.com/gdsfactory/ihp/actions/workflows/test_code.yml/badge.svg)](https://github.com/gdsfactory/ihp/actions/workflows/test_code.yml)
[![DRC](https://github.com/gdsfactory/ihp/raw/badges/drc.svg)](https://github.com/gdsfactory/ihp/actions/workflows/drc.yml)
[![Model Regression](https://github.com/gdsfactory/ihp/actions/workflows/model_regression.yml/badge.svg)](https://github.com/gdsfactory/ihp/actions/workflows/model_regression.yml)
[![Test Coverage](https://github.com/gdsfactory/ihp/raw/badges/coverage.svg)](https://github.com/gdsfactory/ihp/actions/workflows/test_coverage.yml)
[![Model Coverage](https://github.com/gdsfactory/ihp/raw/badges/model_coverage.svg)](https://github.com/gdsfactory/ihp/actions/workflows/model_coverage.svg)
[![Issues](https://github.com/gdsfactory/ihp/raw/badges/issues.svg)](https://github.com/gdsfactory/ihp/issues)
[![PRs](https://github.com/gdsfactory/ihp/raw/badges/prs.svg)](https://github.com/gdsfactory/ihp/pulls)
<!-- BADGES:END -->


[![Test code](https://github.com/gdsfactory/ihp/actions/workflows/test_code.yml/badge.svg)](https://github.com/gdsfactory/ihp/actions/workflows/test_code.yml)
[![Build docs](https://github.com/gdsfactory/ihp/actions/workflows/pages.yml/badge.svg)](https://github.com/gdsfactory/ihp/actions/workflows/pages.yml)
[![PyPI](https://img.shields.io/pypi/v/ihp-gdsfactory)](https://pypi.org/project/ihp-gdsfactory/)
[![Python](https://img.shields.io/pypi/pyversions/ihp-gdsfactory)](https://pypi.org/project/ihp-gdsfactory/)
[![License](https://img.shields.io/github/license/gdsfactory/ihp)](https://github.com/gdsfactory/ihp/blob/main/LICENSE)

A [GDSFactory](https://gdsfactory.github.io/gdsfactory/)-based Process Design Kit for the [IHP Open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK) 130 nm technologies. It provides parametric layout cells ported line by line from the upstream PyCells, the upstream fixed-cell libraries, simulation models, LVS rules, a layer stack for 3D/EM work and example designs.

## Flavours

| package | process | cells |
|---|---|---|
| `ihp.sg13g2` | SG13G2: SiGe BiCMOS, 7 metals (Metal1-5, TopMetal1-2), HBTs, MIM, inductors | 219 |
| `ihp.sg13cmos5l` | SG13CMOS5L: 5-metal CMOS (Metal1-4, TopMetal1), no HBT, MIM, Metal5, TopMetal2 or nBuLay | 181 |

`import ihp` is the SG13G2 flavour (a backwards-compatible shim: `ihp.cells`, `ihp.tech`, `ihp.PDK`, ... are the `ihp.sg13g2` objects). Activate the flavour you design in; activating the other one clears gdsfactory's cell cache.

## Quick start

Use Python 3.12. We recommend [VSCode](https://code.visualstudio.com/) as an IDE.

```
uv pip install ihp-gdsfactory --upgrade
```

Then restart KLayout so the new technology appears.

```python
import ihp.sg13g2

ihp.sg13g2.PDK.activate()
c = ihp.sg13g2.cells.nmos(width=1.0, length=0.13, nf=4)
c.write_gds("my_nmos.gds")
c.show()  # opens in KLayout

import ihp.sg13cmos5l

ihp.sg13cmos5l.PDK.activate()
inv = ihp.sg13cmos5l.cells.sg13cmos5l_inv_1()
```

`ihp.<flavour>.samples.die_showcase.die_showcase()` builds a tapeout-style die with every cell of a flavour (see the *Showcase* notebooks in the docs).

## Available devices

The PCells follow the upstream PyCells (`ihp/refs/<flavour>_pycell_lib`): `tests/test_xor_pcells.py` XORs each against the upstream layout over a parameter sweep, for both flavours.

| Category | Cells | SG13CMOS5L |
|---|---|---|
| **FET** | `nmos`, `pmos`, `nmos_hv`, `pmos_hv` | yes |
| **RF FET** | `rfnmos`, `rfpmos`, `rfnmos_hv`, `rfpmos_hv` | yes |
| **Bipolar** | `npn13G2`, `npn13G2L`, `npn13G2V`, `pnpMPA` | `pnpMPA` only |
| **Resistor** | `rsil`, `rppd`, `rhigh` | yes |
| **Capacitor** | `cmim`, `rfcmim` (MIM); `cmomi`, `cmomf` (MOM); `moscap_n`, `moscap_p` | no MIM |
| **Inductor** | `inductor2`, `inductor3` | no |
| **Varicap / ESD / taps** | `svaricap`, `esd_nmos`, `ntap1`, `ptap1`, `guard_ring`, `isolbox` | no `isolbox` |
| **Diode** | `diodevdd_2kv`, `diodevdd_4kv`, `diodevss_2kv`, `diodevss_4kv`, `schottky_nbl1`, `dantenna`, `dpantenna` | no `schottky_nbl1` |
| **Pads, rings, text** | `bondpad`, `bondpad_array`, `CuPillarPad`, `sealring`, `NoFillerStack`, `chipText` | `bondpad`, `sealring`, `NoFillerStack`, `chipText` |
| **Routing** | `via_stack`, `via_array`, `straight_metal`, `bend_metal`, `wire_corner`, ... | yes |
| **RF extras (gdsfactory only)** | `tline`, `coupler_tline`, `wilkinson_power_divider`, `branch_line_coupler`, ... | no (TopMetal2) |

`cmom` is a deprecated alias of `cmomi`: it warns on every call.

## Fixed-cell libraries

The upstream `libs.ref` layouts are vendored as OASIS (`ihp/<flavour>/gds/`) and wrapped as cells by `scripts/generate_fixed_cells.py` (one `fixed.import_fixed` call per cell, ports from the pin labels):

| module | content |
|---|---|
| `cells/stdcells.py` | the 84 standard cells (`<flavour>_*`), with LEF (`ihp/<flavour>/lef/`) |
| `cells/io.py` | IO pads, corner and fillers (`<flavour>_IOPad*`, `_Corner`, `_Filler*`) |
| `cells/sram.py` | the 30 `RM_IHPSG13_*` SRAM macros (SG13CMOS5L re-exports SG13G2's) |
| `cells/pr.py` | SG13G2 `sg13g2_pr` fixed primitives without an upstream PyCell |

## Project structure

```
ihp/
├── __init__.py             # shim: import ihp == ihp.sg13g2
├── common/                 # shared by both flavours: PDK class, layer-stack readers, fixed-cell import, showcase die
├── sg13g2/
│   ├── cells/              # PCells (ports of the upstream PyCells) and generated fixed-cell wrappers
│   ├── gds/  lef/          # vendored upstream layouts (OASIS) and LEF
│   ├── klayout/            # vendored DRC/LVS decks and tech files
│   ├── lvs/  pex/          # gflvs rules, gfpex technology
│   ├── models/             # ngspice/Xyce/VACASK libs, Verilog-A, SAX models (see models/README.md)
│   ├── em_stack/  parasitics/  # vendored EM stack XML and ITF
│   ├── layers.py  tech.py  layer_stack.py  material_cards.py
│   └── samples/            # die_showcase and examples
├── sg13cmos5l/             # same layout; derived cells reuse the SG13G2 code without the missing layers
└── refs/                   # vendored upstream PyCells (XOR references; not in the wheel)
tools/                      # EM solvers (not in the wheel): common, fastcap, fasthenry, palace, jaxfmm, antenna, viz
scripts/                    # sync_upstream, generate_fixed_cells, generate_xor_refs, convert_vacask_models, spice_to_veriloga
tests/                      # regression (GDS/settings refs), XOR, LVS, models, EM tool tests
docs/                       # zensical site and notebooks
```

## Simulation models

`ihp/<flavour>/models/` holds the upstream ngspice and Xyce libs, the VACASK libs converted from them and the upstream Verilog-A sources (PSP103 103.8.2, r3_cmc, mosvar, cap_cmomi/cmomf). Build the OSDI modules that ngspice and VACASK load with OpenVAF:

```bash
make osdi            # ihp/<flavour>/models/vacask/osdi/*.osdi (needs openvaf-r)
make vacask-models   # regenerate the VACASK libs (needs a VACASK checkout in VACASK_DIR)
```

Every schematic carries an NgSpice and a VACASK model entry. The SG13CMOS5L-only libs (`cornerMOSCAP`, `cornerPNP`, moscap, pnpMPA) have no VACASK conversion yet. SAX S-parameter models live in `ihp.sg13g2.models`. Details: [`ihp/sg13g2/models/README.md`](https://github.com/gdsfactory/ihp/blob/main/ihp/sg13g2/models/README.md).

## EM simulation tools

`tools/` (repository only, `uv sync --extra em`) runs open-source field solvers on PDK layouts through one pipeline: gflvs nets, a gmsh model on `ihp.<flavour>.LAYER_STACK`, a meshio mesh.

| tool | computes | README |
|---|---|---|
| FasterCap / FastCap2 | capacitance matrix | [`tools/fastcap`](https://github.com/gdsfactory/ihp/blob/main/tools/fastcap/README.md) |
| FastHenry | R/L(f) matrix | [`tools/fasthenry`](https://github.com/gdsfactory/ihp/blob/main/tools/fasthenry/README.md) |
| Palace | capacitance, loop inductance, IR drop, S-parameters | [`tools/palace`](https://github.com/gdsfactory/ihp/blob/main/tools/palace/README.md) |
| jaxFMM | capacitance (panel BEM), DC partial/loop inductance (PEEC) | [`tools/jaxfmm`](https://github.com/gdsfactory/ihp/blob/main/tools/jaxfmm/README.md) |
| Palace + skrf/SAX | on-chip antenna pattern, S11, matching | [`tools/antenna`](https://github.com/gdsfactory/ihp/blob/main/tools/antenna/README.md) |
| pyvista | mesh and field plots | [`tools/viz`](https://github.com/gdsfactory/ihp/blob/main/tools/viz/README.md) |

Binaries are found on `PATH` or through `FASTERCAP_BIN`, `FASTHENRY_BIN`, `PALACE_BIN` (`tools/install_solvers.sh`). The *EM simulation* notebooks run the same geometries through every tool.

## Dependencies

`gdsfactoryplus` is an opt-in extra (`pip install ihp-gdsfactory[gdsfactoryplus]`); GDSFactory+ CI opts in explicitly (`uv sync --extra gdsfactoryplus` runs `gfp` locally), and a plain install never pulls it or `gsim`; no private index is needed. `gflvs`, `gfschema`, `oxymorph` and `gfpex` (LVS, schematics, SPICE to Verilog-A, parasitic extraction) are mandatory core dependencies, installed from public PyPI. Licences: `gflvs` and `oxymorph` Apache-2.0, `gfpex` GPL-3.0-or-later; `gfschema` 0.2.0 declares none. `gflvs` and `gfpex` ship compiled wheels only, and their source repositories are not public.

## Upstream sync

`scripts/sync_upstream.py` vendors the pinned IHP-Open-PDK commit (and the gds2palace stack XML) and records every file with its SHA-256 in `scripts/upstream_manifest.json`; never edit those files by hand.

```bash
python scripts/sync_upstream.py --check   # verify the vendored files against the manifest
python scripts/sync_upstream.py           # re-vendor after changing UPSTREAM_SHA
python scripts/generate_fixed_cells.py --flavour sg13g2   # then regenerate the fixed-cell wrappers
python scripts/generate_xor_refs.py --flavour sg13g2      # and the XOR references
```

## Known limitations

- gflvs cannot tell `moscap_n`/`moscap_p` from `nmos`/`pmos` (the deck keys on a text layer): they extract as MOS (strict xfail in `tests/test_lvs_rules.py`, doplaydo/gflvs#150).
- gfpex R and R+C extraction fails on top-level pins drawn on `Metal1pin`; C/CC modes work (doplaydo/gfpex#140).
- Licensing: `gfpex` is GPL-3.0-or-later, while this PDK is Apache-2.0. It is a mandatory core dependency, so an install of `ihp-gdsfactory` pulls in GPL code.
- The vendored `klayout/lvs/run_lvs.py` reads an upstream `versions.txt` that is not vendored; run the deck directly (see `tests/test_klayout_lvs.py`).
- The upstream circle `bondpad` PyCell draws no `dfpad` layer; the port matches it.
- Palace's PEC loop inductance of `inductor2` is about 15 % below FastHenry at 100 GHz (30.6 pH vs 35.9 pH): FastHenry staircases its 45° sides.
- Palace 0.16 writes the far field off the SI scale; `tools/antenna` takes the gain from the Poynting flux instead.

## Installation

We recommend `uv`

```bash
# On macOS and Linux.
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
# On Windows.
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### Core dependencies

`gflvs`, `gfschema`, `oxymorph` and `gfpex` (LVS and parasitic extraction) are mandatory dependencies, installed with the package from public PyPI.

`gdsfactoryplus` (proprietary) is an opt-in extra (`pip install ihp-gdsfactory[gdsfactoryplus]`); GDSFactory+ CI opts in explicitly, and a plain install never pulls it or `gsim`.

```bash
pip install ihp-gdsfactory                    # the PDK; never installs gdsfactoryplus
pip install "ihp-gdsfactory[gdsfactoryplus]"  # opt-in: GDSFactory+ integration (proprietary SDK, Python 3.12 wheels)
```

### Installation for contributors

```bash
git clone https://github.com/gdsfactory/ihp.git
cd ihp
uv venv --python 3.12
uv sync --extra docs --extra dev --extra em
python install_tech.py
```

`uv sync` and `make install` do not install `gdsfactoryplus`; use `uv sync --extra gdsfactoryplus` to run `gfp` locally.

## Running tests

```bash
make test              # run full test suite
make test-force        # run tests and regenerate reference GDS files
```

To run specific test subsets:

```bash
uv run pytest tests/test_cells.py -v          # GDS regression + settings tests
```

## Documentation

- [Gap analysis against upstream](https://github.com/gdsfactory/ihp/blob/main/docs/gap_analysis.md) (status after the refactor at the end)
- [RF material cards and sources](https://github.com/gdsfactory/ihp/blob/main/docs/materials.md)
- [gdsfactory docs](https://gdsfactory.github.io/gdsfactory/)
- [IHP docs from GDSFactory](https://gdsfactory.github.io/IHP/) and [code](https://github.com/gdsfactory/ihp)
- [IHP documentation](https://ihp-open-pdk-docs.readthedocs.io/en/latest/#)
- [IHP component diagrams](https://ihp-open-pdk-docs.readthedocs.io/en/latest/verification/lvs/04_01_fets.html)

## License

[Apache 2.0](https://github.com/gdsfactory/ihp/blob/main/LICENSE)

## Pre-commit

Pre-commit hooks are centrally maintained in [pdk-ci-workflow-public](https://github.com/doplaydo/pdk-ci-workflow-public). `make dev` fetches the canonical config and installs the git hook.

```bash
make dev
```

## Release

1. Bump the version:

    ```bash
    tbump 3.0.1
    ```

2. Push the tag:

    ```bash
    git push --tags
    ```
    This triggers the release workflow that builds wheels and uploads them.

3. Create a pull request with the updated changelog since last release.
