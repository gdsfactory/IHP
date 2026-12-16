# IHP PDK gap analysis and EM tool interfaces

Date: 2026-12-13. Every claim cites its primary source; keys below.

## Pinned sources (citation keys)

| Key | Source | Pin |
|---|---|---|
| `U` | https://github.com/IHP-GmbH/IHP-Open-PDK | `e73adb4045731ddec21634146d536380057f6a26` (main, 2026-11-10) |
| `PAL-XML` | https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2 (submodule `U:ihp-sg13g2/libs.tech/palace`) | `c8abeadc6ef8e4126d82f02a6adfd58c5b893c50` |
| `OEMS` | https://github.com/VolkerMuehlhaus/openems_ihp_sg13g2 (submodule `U:ihp-sg13g2/libs.tech/openems`) | `74e612e819e77bc38c92e19c1143049528e0c147` |
| `PAL` | https://github.com/awslabs/palace, latest release v0.20.0 (2026-11-23) | `517fb78665f824d9603a1efd0a5f2f494685f924` |
| `FC2` | https://github.com/ediloren/FastCap2 | `ec3479ebdbfe0e6dbc6eda33ca170d525a7423ee` |
| `FCR` | https://github.com/ediloren/FasterCap (LGPL-2.1) | `b42179a8fdd25ab42fe45527282b4a738d7e7f87` |
| `FH` | https://github.com/ediloren/FastHenry2 | `363e43ed57ad3b9affa11cba5a86624fad0edaa9` |
| `ELMER` | https://github.com/ElmerCSC/elmerfem (devel) | `d1f64dd24c1f0302fb3a918a9baa8dc24404ff80` |
| `SP` | installed packages (`site-packages`) | gsim 0.8.0, gplugins 2.1.0, gflvs 0.3.2, gfschema 0.2.0, scikit-rf 1.12.0, sax 0.17.0, jax 0.8.3 |
| `L` | this repo (branch `dev/gflvs-config`, HEAD `a8ddf58`) | — |

---

## A. PDK gap analysis

### A.1 Devices / PCells

Upstream pycells: 41 `*_code.py` files for sg13g2 (38 cells plus the bases `device_base`, `res_base` and `rfmosfet_base`) and 31 for cmos5l (28 plus the same 3 bases). Source: the tree listing of `U:ihp-sg13{g2,cmos5l}/libs.tech/klayout/python/*_pycell_lib/ihp/`. Local cells come from `PDK.cells`, which lists 147 cells: 84 `sg13g2_*` stdcells plus 63 others (`L:ihp/cells/*.py`).

| Upstream pycell (sg13g2) | in cmos5l? | Local status | Action |
|---|---|---|---|
| nmos, pmos, nmosHV, pmosHV | yes | present (`nmos`, `pmos`, `nmos_hv`, `pmos_hv`); XOR test exists (`L:tests/test_xor_pcells.py`) | keep |
| rfnmos, rfpmos, rfnmosHV, rfpmosHV | yes | present | add XOR versus pycell |
| npn13G2, npn13G2L, npn13G2V | no | present | add XOR |
| pnpMPA | yes | present | add XOR |
| cmim, rfcmim | no | present | add XOR |
| cmomi, cmomf (cmos5l names: `cap_cmomi`, `cap_cmomf`) | yes | a single `cmom` cell only (`L:ihp/cells/capacitors.py:64`) | **add** cmomi/cmomf; their models are also missing (A.4) |
| rsil, rppd, rhigh | yes | present | add XOR |
| SVaricap | yes | present (`svaricap`) | add XOR |
| moscap_n, moscap_p | yes | **missing** (no match in `L:ihp/cells`) | **add** with the moscap models |
| schottky | no | **missing** | **add** (dschottky_nbl1 models already exist locally) |
| isolbox | no | fixed GDS only (`L:ihp/gds/isolbox.gds`), no PCell | add PCell |
| esd | yes | `esd_nmos`, diodevdd/vss_2kv/4kv (fixed) | check parameters against the pycell |
| inductor2, inductor3, inductors | no | `inductor2`, `inductor3` present | `inductors_code` (generic) missing; low priority |
| dantenna, dpantenna | yes | present | add XOR |
| ntap1, ptap1, guard_ring, sealring, via_stack | yes | present | add XOR |
| bondpad | yes | present | — |
| chipText | yes | `text_rectangular*` | optional |
| NoFillerStack | yes | fixed GDS only | optional |
| **all 28 cmos5l pycells** | — | **none** (no cmos5l flavour locally) | create an `ihp.cmos5l` PDK variant (see C) |

### A.2 Fixed-cell libraries (`libs.ref`)

| Upstream path | Local status | Action |
|---|---|---|
| `U:ihp-sg13g2/libs.ref/sg13g2_stdcell/{gds,lef,lib,cdl,spice,verilog,sch,sym,doc}` | GDS only (`L:ihp/gds/sg13g2_stdcell.gds`, 84 cells); no LEF/Liberty/CDL | add CDL/SPICE for LVS; add LEF/Liberty if digital flow is in scope |
| `U:ihp-sg13g2/libs.ref/sg13g2_io/{gds,lef,lib,cdl,spice,verilog,sch,sym,doc}` (22 top cells, from the prior inventory, not re-counted) | **missing** | add as fixed cells plus CDL |
| `U:ihp-sg13g2/libs.ref/sg13g2_sram/gds/RM_IHPSG13_*.gds`: **30 GDS** (re-counted at `U`) | **missing** | add as gf.import_gds fixed cells; a large download |
| `U:ihp-sg13g2/libs.ref/sg13g2_pr/gds/sg13g2_pr.gds` | partly covered by the per-device GDS in `L:ihp/gds` (59 files) | diff the cell list against the 56 structures |
| `U:ihp-sg13g2/libs.ref/sg13bs.ref` | missing | check what it is (UNVERIFIED) |
| `U:ihp-sg13cmos5l/libs.ref/sg13cmos5l_{stdcell,io}` | missing | cmos5l variant |
| `U:ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram` | dir exists, **no `gds/` file at `U`** | nothing to import yet |

### A.3 Layer stack: upstream numbers versus local

**Upstream sg13g2.** All three upstream sources agree. ITF z values are derived by stacking dielectrics from z=0, with Trench below z=0 (`fox`+`nitride`+`dummyOx` = 1.04 = Metal1 bottom).

| Layer | ITF typ: t, ρ□ (`U:.../parasitics/itf/sg13g2_typ.itf:20-51`) | lyd25 zstart/height (`U:.../d25/sg13g2_beol.lyd25:76-97`) | Palace/openEMS XML z, σ S/m (`PAL-XML:XML_stackup/legacy/SG13G2_200um.xml:8-61`) | **Local** `get_layer_stack()` z, material (`L:ihp/tech.py:474-790`) |
|---|---|---|---|---|
| Activ | 0.398, 1 Ω□ | 0.000 / 0.400 | 0–0.4, 3.57e5 | 0–0.201, `si` |
| GatPoly | 0.160, 7.0 Ω□ (min 0.150/max 0.170) | 0.400 / 0.140 | — | 0.20–0.36, `poly_si` |
| Cont | Cont/ContIntActiv RPV 15/17 Ω | 0.40 / 0.64 | 0.40–1.04, 2.39e6 | 0.20–0.84 |
| Metal1 | 0.420, 0.110 Ω□ | 1.040 / 0.420 | 1.04–1.46, 2.164e7 | **0.84–1.26** |
| Via1..4 | RPV 9 Ω | 0.540 thick | 1.66e6 | 0.54 thick |
| Metal2..5 | 0.490, 0.088 Ω□ | M2 2.000, M3 3.030, M4 4.060, M5 5.090 | 2.319e7 | **M2 1.80, M3 2.83, M4 3.86, M5 4.89** |
| MIM | — | 5.604 / 0.150 | 5.6043–5.754, 5e5 | 5.42–5.57 (+ `mim_diel` 0.04 `sin` at 5.38) |
| Vmim | — | 5.754 / 0.676 | 5.754–6.4303, 2.191e6 | 5.57–6.23 |
| TopVia1 | RPV 2.2 Ω | 5.580 / 0.850 | 5.58–6.4303, 2.191e6 | 5.38–6.23 |
| TopMetal1 | 2.0, 0.018 Ω□ | 6.430 / 2.000 | 6.4303–8.4303, 2.78e7 | **6.23–8.23** |
| TopVia2 | RPV 1.1 Ω | 8.430 / 2.800 | 8.4303–11.2303, 3.143e6 | 8.23–11.03 |
| TopMetal2 | 3.0, 0.011 Ω□ | 11.230 / 3.000 | 11.2303–14.2303, 3.03e7 | **11.03–14.03** |
| Dielectrics | fox 0.4 εr 3.95; nitride 0.05 εr 6.5; dummyOx/ox1-5/oxTM1/oxTM2 εr 4.1 (min 4.0/max 4.2); nitTop 0.4 εr 6.6; air 5.0 | not modelled | SiO2 15.7303 εr 4.1; Passive 0.4 εr 6.6; EPI 3.75 εr 11.9 σ 5; Substrate εr 11.9 σ 2 (legacy: 180 µm; latest: `total_thickness-19.88`, `PAL-XML:XML_stackup/latest/IHP/SG13G2_FEM_200um.xml:8-60`) | **none**; `passiv` = 1.9 µm of `sin` at 14.03–15.93 |

**Upstream sg13cmos5l.** Same FEOL and M1–M4 numbers as sg13g2. Sources: ITF (`U:ihp-sg13cmos5l/libs.tech/parasitics/itf/sg13cmos5l_typ.itf:20-45`), lyd25 (`U:ihp-sg13cmos5l/libs.tech/klayout/tech/d25/sg13cmos5l_beol.lyd25:70-85`) and XML (`PAL-XML:XML_stackup/legacy/SG13CMOS5L_200um.xml:8-48`, `OEMS:XML_stackup/latest/IHP/SG13CMOS5L_FDTD_300um.xml`):
- ox4 is 1.34 µm.
- TopVia1 runs 4.55–5.40.
- **TopMetal1 runs 5.40–7.40** (thickness 2.0, 0.018 Ω□).
- oxTopMetal1 is 3.5 µm, and SiO2 totals 8.9 µm.
- Passive is 0.4 µm.
- There is no Metal5, MIM, TopVia2 or TopMetal2.

**Findings (local versus upstream):**
1. **The whole local BEOL sits 0.2 µm too low.** Local `z_active_top = 0.2` (`L:ihp/tech.py:508`), so Metal1 is at 0.84 against the upstream 1.04. Every metal is offset by −0.2 µm. Thicknesses match.
2. Local Activ is 0.201 µm thick; upstream is 0.4.
3. **There are no dielectric layers locally.** gsim's `get_stack()` therefore synthesizes an "oxide" background (`SP:gsim/common/stack/extractor.py:331-351,668`).
4. **The passivation is wrong.** Local `passiv` is 1.9 µm of `sin`, which gsim maps to Si3N4 with **εr 7.5** (`SP:gsim/common/stack/materials.py:936-937,1114`). Upstream has 1.5 µm SiO2 (εr 4.1) plus 0.4 µm nitride (εr 6.6).
5. **MIM placement differs.** Local has a 0.04 dielectric and puts the MIM bottom at M5top+0.04. Upstream lyd25 and XML put it at M5top+0.0243 (5.6043).
6. **The stack uses material names that have no card.** `get_layer_stack()` uses `TiN`, `poly_si`, `si`, `sin`, none of which exist in `MATERIAL_CARDS` (`L:ihp/material_cards.py`; checked at runtime).
7. **The material cards pin an older upstream revision.** `L:ihp/material_cards.py:9-14` pins IHP `5e6d592e…` and the EM XML `df29aa60…`, against the current `e73adb40…`/`c8abead…`. The values are unchanged in the files read above.
8. **There is no cmos5l stack at all.**

| Upstream path | Local status | Action |
|---|---|---|
| `U:*/parasitics/itf/*_{min,typ,max}.itf` (both flavours) | not used | parse ITF to generate stacks; this also gives min/max corners (εr 4.0/4.2, ρ□ ranges) |
| `U:*/klayout/tech/d25/*.lyd25` | not shipped | regenerate from `get_layer_stack()` or ship upstream |
| `U:*/klayout/tech/xsect/*_for_EM.xs` | only cited in a comment (`L:ihp/tech.py:480`) | optional |
| `PAL-XML:XML_stackup/{latest,legacy}/*`, `OEMS:XML_stackup/*` | material σ/εr copied into `material_cards.py`; geometry not used | **fix z offset, add dielectric layers (SiO2 / Passive / EPI / Substrate), add cmos5l** |

### A.4 Models

| Simulator | Upstream sg13g2 (`U:ihp-sg13g2/libs.tech/…`) | Upstream cmos5l | Local (`L:ihp/<flavour>/models/…`) | Action |
|---|---|---|---|---|
| ngspice | 38 `.lib` in `ngspice/models` | 33 (adds `cornerPNP`, `sg13cmos5l_pnpMPA_{mod,stat}`; no HBT/schottky/capacitors_mod) | 33: missing **`cap_cmomf.lib`, `cap_cmomi.lib`, `cornerMOSCAP.lib`, `sg13g2_moscap_mod.lib`, `sg13g2_moscap_mismatch.lib`, `sg13g2_moscap_mod_mismatch.lib`, `sg13g2_moscap_parm.lib`, `sg13g2_moscap_stat.lib`**; local-only `ihp_inductor_rl.lib`, `resistors_mod_mismatch.lib`, `sg13g2_hbt_mod_mismatch.lib` | sync from `U`; check the 3 local-only files are intentional |
| Xyce | 30 `.lib` | 25 | 25: missing **`cornerMOSCAP.lib`, `sg13g2_moscap_*` (5)**; local-only `resistors.lib` | sync |
| Verilog-A | `verilog-a/{psp103,r3_cmc,mosvar,vbic_1p3,cap_cmomi,cap_cmomf}` + compile scripts | same minus vbic | `ngspice/va/{mosvar,psp103,r3_cmc}` | add `cap_cmomi`/`cap_cmomf` (and vbic if HBT VA is needed) |
| Gnucap | `gnucap/models` 34 `.va` | 15 | none | out of scope unless requested |
| VACASK | not upstream | — | 18 `.lib` (local addition) | keep |
| Qucs-S | `qucs-s/` | — | none | skip |

### A.5 Tool configs

| Upstream path (sg13g2; cmos5l has the same set except openroad, openems, palace, qucs-s, gdsfactory) | Local status | Action |
|---|---|---|
| `klayout/tech/drc/**` | copy in `L:ihp/klayout/tech/drc`; **40 of 43 blobs differ from `U`** and 2 are missing (git blob-SHA comparison) | resync, and record the source SHA |
| `klayout/tech/lvs/{sg13g2.lvs,run_lvs.py,rule_decks}` | replaced by gflvs rules `L:ihp/lvs/rules.py`; `L:tests/lvs_official` exists | keep; use upstream LVS only as a golden reference |
| `klayout/tech/{sg13g2.lyp,.lyt,.map}` | `L:ihp/klayout/tech/{layers.lyp,sg13g2.lyt,tech.lyt}` | diff (not done) |
| `magic/*` (tech, drc, extract, cif, tcl device generators) | none | skip unless a magic flow is wanted |
| `netgen/ihp-sg13g2_setup.tcl` | none | skip |
| `librelane/{config.tcl,*_stdcell/*,*_io/*,IHP_rcx_patterns.rules}` | none | needed only with LEF/Liberty (A.2) |
| `openroad/{export.yml,generate.py}` | none | skip |
| `parasitics/itf/*` | none | use as the stack source (A.3) |
| `gdsfactory/README.md` (upstream points at this repo) | n/a | — |

---

## B. EM tool interfaces

### B.1 FastCap2 / FasterCap (capacitance)

**Generic panel file (`.qui` or any name),** per FastCap2 UG (`FC2:doc/ug-all.tex:333-392`):
```
0 <title>                                   # first line must start with 0
Q <cond> x1 y1 z1 x2 y2 z2 x3 y3 z3 x4 y4 z4 # planar quad, corners in cw/ccw order
T <cond> x1 y1 z1 x2 y2 z2 x3 y3 z3          # triangle
N <old cond> <new cond>                      # rename conductor
*  comment
```
- A non-planar Q is split into 2 triangles (`FC2:doc/ug-run.tex:342-344`).
- FasterCap adds an optional per-panel reference point `[xref yref zref]` for dielectric panels (`FCR:hlp/InputFile/3D/InputFile_3D_ch06.htm`). On a dielectric panel the `<cond>` field is ignored.
- Parser: `FC2:src/quickif.c:311,354,392`.

**List file (`.lst`)** (`FC2:doc/ug-listif.tex:50-148`):
```
G <group name>
C <file> <outperm> <xt> <yt> <zt> [+]                              # conductor surface in dielectric outperm
D <file> <outperm> <inperm> <xt> <yt> <zt> <xref> <yref> <zref> [-] # dielectric/dielectric interface
B <file> <outperm> <inperm> <xt> <yt> <zt> <xref> <yref> <zref> [-][+] # interface + thin conductor
```
- The reference point lies on the `outperm` side, or on the `inperm` side when `-` is given.
- A trailing `+` merges same-named conductors with those on the next C/B line.
- Conductor names become `<name>%<GROUP>`, for example `1%GROUP1`.
- In FasterCap, `outperm` may be complex (`3.0-j0.02`), and a single-file mode embeds the sub-files as `File <name> … End` blocks (`FCR:hlp/InputFile/InputFile_single_file.htm`, `…/3D/InputFile_3D_ch03.htm`).
- **Run:** `fastcap -l<file>.lst` (`FC2:doc/ug-run.tex:9-11`).

**Output:**
- **FastCap2** prints `CAPACITANCE MATRIX, <unit>farads`, with the unit auto-scaled to micro/nano/pico/femto (`FC2:src/mulDisplay.c:1157-1176`). It then prints a header row of column indices and one row per conductor, `<name>%GROUP<n> <i>  c_i1 c_i2 …` (`FC2:doc/ug-run.tex:380-388`).
- **FasterCap** prints `Capacitance matrix is:` / `Dimension N x N` / `g<k>_<name> c… ` in farads, with unscaled SI values (`FCR:hlp/Output/Output_ch01.htm`). The `-e` flag writes the matrix to a file (`FCR:FasterCapConsole.cpp:114`).
- Both give the Maxwell matrix: diagonal positive, off-diagonals negative.
- Units follow the input coordinates, with no unit card (SI metres in the FasterCap examples). UNVERIFIED: whether FastCap2 assumes metres. The UG examples are dimensionless.

### B.2 FastHenry (inductance / resistance)

Input `.inp`, per the source parser (`FH:src/fasthenry/readGeom.c`) and the examples (`FH:examples/30pin.inp`, `template.inp`):
```
* comment (first line is title)
.units {um|mm|cm|m|in|mil|km}           # readGeom.c:128-150 (um -> 1e-6 m)
.default sigma=<S per length-unit> nhinc=… nwinc=… rw=… rh=… # readGeom.c:415-442
N<name> x=… y=… z=…                      # node
E<name> N<a> N<b> w=… h=… [sigma=…|rho=…] [nhinc=… nwinc=… rw=… rh=…] [wx= wy= wz=]
                                         # segment; readGeom.c:601-667
g<name> x1=… … x3=… thick=… seg1=… seg2=… … (ground plane; template.inp)
.equiv N<a> N<b> …                       # short nodes, readGeom.c:337-367
.external N<a> N<b> [portname]           # one port per line, readGeom.c:160-247
.freq fmin=… fmax=… [ndec=…]             # readGeom.c:266-315
.end
```
- **sigma is per length unit:** internally `sigma_SI = sigma_input / units` (`readGeom.c:421-422,662`). With `.units um`, copper is `sigma=58` (S/µm), not 5.8e7.
- `rho` is the inverse (`readGeom.c:415-417`).
- `nhinc`/`nwinc` set the filament counts across h/w; `rh`/`rw` set the ratio of adjacent filaments.

**Output `Zc<suffix>.mat`** (`FH:src/fasthenry/induct.c:226-243,789`; sample `FH:examples/Zc_pin_con7.mat`):
```
Row 1:  n15end1  to  n15end2[, port name: X]
…
Impedance matrix for frequency = <f> N x N
 <re> +<im>j  <re> +<im>j …     # one line per row, Z = R + jωL in ohms
```
Per frequency, R = Re(Z) and L = Im(Z)/(2πf). The `Row` header lines appear in reverse order in the sample. Parse them by the row number.

### B.3 Palace (awslabs/palace v0.20.0, `PAL`)

Schema: `PAL:scripts/schema/config-schema.json` (top-level `Problem, Model, Domains, Boundaries, Solver`).

| Item | Config | Output | Source |
|---|---|---|---|
| Problem types | `"Problem":{"Type": Eigenmode / Driven / Transient / Electrostatic / Magnetostatic / BoundaryMode}` | — | schema `$defs.ProblemType` |
| Electrostatic | `Boundaries.Terminal:[{Index, Attributes}]`, `Boundaries.Ground:{Attributes}`, optional `ZeroCharge`; `Solver.Electrostatic:{Save}` | `terminal-C.csv` (Maxwell), `terminal-Cinv.csv`, `terminal-Cm.csv` (mutual) | `PAL:docs/src/guide/problem.md:194-208` |
| Magnetostatic | `Boundaries.SurfaceCurrent:[{Index, Attributes, Direction ("+X"…/"+R"/vector), CoordinateSystem, InactiveMode}]` (or `Elements` form), conductors as `PEC`; `Solver.Magnetostatic:{Save, InactivePorts: "Open" (default) / "Short"}`; flux-loop excitations since v0.18 | `terminal-M.csv`, `terminal-Minv.csv`, `terminal-Mm.csv`; mutuals with a `"Short"` port are `NaN` | `PAL:docs/src/guide/problem.md:210-314`; example `PAL:examples/cavity2d/cavity2d_magnetostatic.json`; CHANGELOG v0.16.0 (Terminal/SurfaceCurrent now mandatory, PR 624) |
| Driven | `Solver.Driven` (Samples; MinFreq/MaxFreq deprecated), `LumpedPort`/`WavePort`/`SurfaceCurrent` | `port-S.csv`, `port-V.csv`, `port-I.csv`, `surface-I.csv` | `PAL:docs/src/guide/problem.md:108-153` |
| **Far field** | `Boundaries.Postprocessing.FarField:{Attributes (closed surface), NSample, ThetaPhis:[[θ,φ]…]}`; Driven or Eigenmode only | `farfield-rE.csv`: `f (GHz), exc, theta, phi, r*Re/Im{E_x,y,z}` (V) | added in **v0.15.0** (PR 449); interior-surface support in v0.20.0; units fixed in v0.18.1 (CHANGELOG lines 51, 1209, 1663); `PAL:docs/src/features/farfield.md:10-120` |
| Open boundary | `Boundaries.Absorbing:{Attributes, Order:1/2}` (order 2 frequency-domain only) | — | schema `$defs.Absorbing` |
| **PML** | **not implemented** | — | `PAL:docs/src/guide/boundaries.md:91-95` |
| **DC conduction / IR drop** | **no such Problem.Type.** `Material.Conductivity` only activates Ohmic loss in Driven/Eigenmode/Transient | — | schema `$defs.ProblemType`, `$defs.Material` |
| Near-DC best option | Driven at a low frequency with `Domains.Materials[].Conductivity` on meshed metals and LumpedPorts gives Re(Z) → R. This is a workaround and not a validated DC solve (UNVERIFIED accuracy at very low f). Magnetostatic gives L only, not R. | | inference |

Example decks worth copying: `PAL:examples/antenna/antenna_halfwave_dipole{,_surfacecurrent}.json` (far field), `PAL:examples/coaxial/coaxial_magnetostatic_pec.json`.

### B.4 gsim 0.8.0 (installed)

The local `L:pyproject.toml` pins `gsim~=0.7`, but 0.8.0 is installed. Fix the pin.

| Need | API | Source |
|---|---|---|
| Capacitance | `ElectrostaticSim()`, then `.set_geometry(c)`, `.set_stack()`, `.set_airbox(margin_x=, margin_above=, margin_below=)`, `.add_terminal(name, layer=/net=/region=/floating=)`, `.set_unassigned_conductors("ground" or "floating")`, `.set_electrostatic(save_fields=)`, `.set_output_dir()`, `.mesh(preset=)`, `.run()` returns a `dict[str, Path]` with `terminal-C.csv` | `SP:gsim/palace/electrostatic.py:33-60,102-163,323-338` |
| S-params | `DrivenSim`: `.set_driven()`, `.add_port/add_cpw_port/add_two_terminal_port/add_wave_port` | `SP:gsim/palace/driven.py:29,135`; `SP:gsim/palace/base.py:2509-2672` |
| Mesh | `generate_mesh(component, stack, ports, output_dir, …, simulation_type, absorbing_boundary=True, planar_conductors=, …)` (gmsh) | `SP:gsim/palace/mesh/generator.py:1196-1230` |
| Config | `generate_palace_config(...)` / `write_config`; type map **driven, eigenmode, boundarymode, electrostatic only**; adds `Boundaries.Absorbing{Order:2}` | `SP:gsim/palace/mesh/config_generator.py:269,409-415,793-796` |
| Nets | `extract_nets(geometry, stack, ports) -> Nets` (`Net.name` = port names joined by `+` or `net<k>`; `.members` = (layer, polygon idx)) | `SP:gsim/palace/mesh/nets.py:41-75,238-256` |
| Stack | `get_stack(yaml_path=None, substrate_thickness=2.0, include_substrate=False, add_oxide_dielectric=True)`, `extract_from_pdk`, `load_stack_yaml`, `load_emx_proc`, `load_portable_stackup_json` | `SP:gsim/common/stack/__init__.py:90-149`; `…/extractor.py:331-351,739`; `…/emx.py:1020,1053` |
| 3D geometry | `LayeredComponentBase(component, layer_stack, …)`: polygons, z, bbox, ports, with no solver dependency | `SP:gsim/common/layered_component.py:34-60` |
| Viz | `plot_fields_2d`, `extract_streamplot_inputs_2d`, `plot_volume_slice`, `plot_mesh`, `plot_stack`; `gsim.common.viz.render3d_{pyvista,open3d}` | `SP:gsim/palace/field_viz.py:396,593`; `SP:gsim/palace/__init__.py:214-330` |
| **Magnetostatic** | **Only a `MagnetostaticConfig` model** (`Save`); there is no `MagnetostaticSim`, and the config generator's type map has no "magnetostatic". **Absent.** | `SP:gsim/palace/models/problems.py:438-453`; `config_generator.py:409-415` |
| **Far field** | **Absent**: no `FarField` or far-field string anywhere in `gsim/` (grep) | grep over `SP:gsim` |

### B.5 gplugins 2.1.0 (installed)

| Function | Inputs | Notes | Source |
|---|---|---|---|
| `gplugins.palace.run_capacitive_simulation_palace` | `component, n_processes, layer_stack, material_spec (RFMaterialSpec), simulation_folder, solver_config, mesh_parameters (meshwell), mesh_file` | Conductors are split by the **ports** they touch (`get_component_with_net_layers`, delimiter `@`). **The defaults are generic-PDK layers `core/substrate/box` and `sio2` εr = 1**, so always pass `layer_stack` and `material_spec` | `SP:gplugins/palace/get_capacitance.py:213-300` |
| `gplugins.palace.run_scattering_simulation_palace` | `component, element_order, n_processes, layer_stack, material_spec, simulation_folder, simulator_params, driven_settings, mesh_refinement_levels, only_one_port, mesh_parameters, mesh_file` | Driven, using the template `driven.json` | `SP:gplugins/palace/get_scattering.py:291-304` |
| `gplugins.elmer.run_capacitive_simulation_elmer` | same pattern as Palace | Template uses only `StatElecSolve` (`Calculate Capacitance Matrix`) | `SP:gplugins/elmer/get_capacitance.py:164-174`; `SP:gplugins/elmer/electrostatic.sif.j2` |
| Elmer IR drop | **Not in gplugins.** Elmer itself ships `StatCurrentSolve.F90` / `StatCurrentSolveVec.F90` (static current conduction) | A new `.sif` template is needed (Potential Dirichlet on pads, Electric Conductivity per body); this is the only open-source FEM DC solver in reach | `ELMER:fem/src/modules/StatCurrentSolve*.F90` (existence verified; keyword syntax UNVERIFIED) |

### B.6 jaxfmm

- **It exists.** PyPI `jaxFMM` 0.6.0 (2026-10-22), first release 0.0.1 on 2025-04-15, 17 releases in total. It is MIT-licensed and classified "Development Status :: 4 - Beta".
- Maintainer: Robert Kraft (`robert.kraft@univie.ac.at`). Home: https://gitlab.com/jaxfmm/jaxfmm. Docs: https://jaxfmm.gitlab.io/jaxfmm. Paper: doi:10.1016/j.jcp.2026.115130. Requires Python ≥3.9 and `jax, numpy, scipy`, with an optional `jax[cuda]` extra. Source: https://pypi.org/pypi/jaxfmm/json.
- **Kernels:**
  - Laplace (1/r) on every engine.
  - The KIFMM engine accepts pluggable kernels, with Laplace and **Yukawa** built in.
  - There is **no Helmholtz kernel**. A third-party fork, `zhhdddd/HFMM0` ("Helmholtz extension of jaxFMM", MIT, 0 stars), adds one.
- **Engines:**
  - `jaxfmm.flex`: adaptive.
  - `jaxfmm.kifmm`: potentials and fields.
  - `jaxfmm.uniform`.
  - `jaxfmm.fem.cubic`: P0 volume and P1 surface charge with Duffy self-term.
- **API:** `jaxfmm.plan(pts, err_tol=1e-3)(chrgs) -> pot`, or `kifmm.setup(pts, p=3)` followed by `kifmm.compile_evaluator(s)`.
- **Capabilities:** autodiff through charges and geometry, periodic BCs, and `jaxfmm.apps.mag.oersted` (fields from currents).
- **Fit:** it suits a FastCap-style Laplace BEM matrix-vector product for capacitance. It has no built-in BEM panel integration for flat triangles beyond the P1 FEM-surface route. Compatibility with the installed jax 0.8.3 is UNVERIFIED (jaxfmm declares `jax` unpinned).
- **Alternatives:**

  | Package | Kind | Version / licence | Fit |
  |---|---|---|---|
  | `fmm3dpy` (Flatiron FMM3D) | not JAX | 2.1.0, Apache-2.0 | Laplace, Helmholtz, Stokes and Maxwell; the robust baseline |
  | `pyfmmlib` | not JAX | 2026.1, MIT/BSD-3 | — |
  | `pykeops` | not FMM | 2.3 | GPU brute-force kernel sums with autodiff |
  | `bempp-cl` | not JAX | 0.4.2 | full Laplace/Helmholtz/Maxwell BEM |

  `jax-fmm`, `jax_fmm` and `exafmm` are not on PyPI.

### B.7 scikit-rf 1.12.0 and SAX 0.17.0 (installed)

**skrf:**
- Builds networks with `Frequency(start, stop, npoints, unit, sweep_type)` / `Frequency.from_f(f, unit)` (`SP:skrf/frequency.py:94,242`) and `Network(file=…)` / `Network.from_z` (`SP:skrf/network.py:360,528`).
- Composes them with `connect(A,k,B,l,num)`, `innerconnect`, `cascade`, `concat_ports`, `subnetwork` and `renormalize(z_new)` (`SP:skrf/network.py:3448,5157,5614,5710,5928,6234`), and with `skrf.Circuit` (`SP:skrf/circuit.py:114`).
- Matching: `media.match`, `media.impedance_mismatch` (`SP:skrf/media/media.py:458,793`).
- Antenna-array metrics: `Network.s_active`, `z_active`, `vswr_active` (`SP:skrf/network.py:4485-4588`).
- **No far-field or radiation-pattern helpers.** The only antenna hits are the active-impedance docstrings citing Pozar.

**SAX:**
- `sax.circuit(netlist, models, backend=…) -> (SDictModel, info)` (`SP:sax/circuits.py:44-53`).
- Converters: `sdict`, `scoo`, `sdense`, `get_ports`, `reciprocal` (`SP:sax/s.py`).
- Touchstone goes through skrf: `sax.parsers.touchstone.parse_touchstone` / `write_touchstone` (`SP:sax/parsers/touchstone.py:14,23,98`).
- **Plan:** Palace `port-S.csv` → skrf `Network` → matching network in skrf, or wrap it as a SAX model to cascade with `ihp/models/sax/*`.

### B.8 gflvs 0.3.2: per-net polygons for conductor labelling

Pre-refactor snapshot (gflvs 0.3.2); item 4 notes the gflvs 0.4 pin API.

1. Extract: `extracted, l2n, report = gflvs.layout_to_netlist(gdstk_lib, config)` (`SP:gflvs/lvs.py:940-958`). `run_lvs` returns the same `l2n` (`lvs.py:1014-1028`).
2. Get polygons per net: `gflvs.layout_to_netlist_net_polygons(l2n, dbu=1e-3, layer=(L, D) or None) -> dict[net_name, shapely geometry in µm]`. It covers the net's connected shapes plus any passthrough-cell polygons (`SP:gflvs/report.py:167-201`). Call it once per conductor layer to get per-layer z extrusion.
3. Raw access: `l2n.nets[i].{name, connected_shapes (Shape.polygon.layer/points), connected_terminals, connected_passthrough_devices, net_type, tied_net_name}` (`SP:gfschema/layout_to_netlist_pb2.pyi:84-109`).
4. **Net names.** Nets are auto-named `<cell>/<net_name_prefix><index>` (`SP:gflvs/tracer.py:734`). Top-level names come only from declared pin layers; since gflvs 0.4 these are `ElectricalConnectivityPolicies(pin_layers=(PdkLayer(layer, datatype, LayerPurpose.PIN), ...))`: a pin polygon on such a layer is named by a label inside it (any datatype of its layer number) and lands on the traced metal of that number. At the snapshot **`L:ihp/lvs/rules.py` declared no `pin_layers`**, so nets came out anonymous; since PR 10, `PIN_NAMED_LVS_CONFIG` (`ihp/sg13g2/lvs/rules.py`) declares the metal pin layers as gflvs 0.4 `PdkLayer` PIN rows, so labelled pins name their nets.
5. **Schematic names.** `netlist_cross_reference_from_isomorphism(mapping, ref, l2n)` maps layout nets to schematic net names for flat references only (`SP:gflvs/lvs.py:869-890`).
6. Alternative without LVS: gsim `extract_nets` names nets by the ports on them (B.4).

---

## C. Recommendations

**PDK completion (in priority order):**
1. **Fix `get_layer_stack()`:**
   - Set `z_active_top` so that Metal1 starts at 1.04.
   - Make Activ 0.4 thick.
   - Add SiO2 / Passive (0.4, εr 6.6) / EPI (3.75, σ 5) / Substrate (σ 2) dielectric `LayerLevel`s from ITF/XML.
   - Split `passiv` into SiO2 (1.5) and nitride (0.4).
   - Re-check the MIM z (+0.0243).
   - Make every material name map to a `MATERIAL_CARDS` key.
   - Add a test against ITF-derived z (both flavours). Ideally generate the stack from `*_typ.itf` (with min/max as corners) rather than hand-coding it.
2. Sync the models (moscap and cmom libs plus the Verilog-A), then add the moscap_n/p, schottky, cmomi/cmomf and isolbox PCells, and extend the XOR tests beyond MOS.
3. Resync the DRC deck and record the upstream SHA in one place.
4. Add the IO/SRAM fixed cells with CDL if mixed-signal top-level work is in scope.
5. Do cmos5l as a separate PDK object that shares the FEOL code, with its own stack and cells. It is a large job; scope it separately.

**EM interface plan:**

| Goal | Tool | Interface | Risk |
|---|---|---|---|
| C matrix (fast, many nets) | FasterCap | write a `.lst` with `C`/`D` lines and generic Q/T panels from gflvs per-net polygons × stack z; parse the `Capacitance matrix is:` block | dielectric interface panelling for the layered stack is the hard part; FastCap has no layered Green's function, so every interface must be panelled |
| C matrix (FEM reference) | Palace via gsim `ElectrostaticSim` | `add_terminal(net=…)` | needs a correct stack (C.1) |
| L/R matrix (quasi-static) | FastHenry | segments from centre-line skeletons of per-net polygons; `sigma` in S/unit; parse `Zc.mat` | polygon → segment decomposition of arbitrary layouts; via modelling |
| L matrix (FEM) | Palace Magnetostatic | **write the missing gsim wrapper**: SurfaceCurrent on port faces, conductors as PEC, parse `terminal-M.csv` | gsim has only the config stub |
| Antenna / radiation | Palace Driven + `Postprocessing.FarField` + `Absorbing` (Order 2) | gsim `DrivenSim` plus a config post-patch to add `FarField`; parse `farfield-rE.csv`; matching in skrf/SAX | no PML in Palace; the absorbing boundary needs enough air (≥λ/4 rule of thumb, UNVERIFIED) |
| IR drop / DC R | Elmer `StatCurrentSolve` (new sif template) or a custom JAX resistive solver; Palace low-f Driven only as a cross-check | — | no Palace DC mode |
| Fast Laplace BEM in JAX | jaxFMM `kifmm` | point/panel charges → potential | beta, single maintainer, no Helmholtz |

**Open questions for the user:**
1. Is cmos5l in scope now, or only sg13g2 stack and model fixes?
2. Which stack is canonical for EM: ITF (extraction) or the Palace/openEMS XML? They agree on z, but the XML adds EPI and substrate σ and the ITF adds the min/max corners.
3. FastCap2 (MIT, free-space panels) or FasterCap (LGPL, complex εr, auto-refine)? Is a binary available on the target machines?
4. Should a `MagnetostaticSim` and far-field support go upstream into gsim, or stay local in this PDK?
5. For IR drop, is Elmer an acceptable dependency, or do you want a pure-Python/JAX solver?
6. Should top-level net names come from GDS pin labels (add `pin_layers` to `ihp/lvs/rules.py`) or from schematic cross-reference?
7. Bump the `gsim` pin in `pyproject.toml` to `~=0.8`?

---

## Status after the refactor (2026-12-14)

The sections above are the snapshot of 2026-12-13, before the 14-PR refactor; they are kept as written. This
section records what the refactor closed and what is still open.

**Paths since moved.** The snapshot's `L:` paths name the pre-refactor tree. The SG13G2 code now lives under
`ihp/sg13g2/` (`L:ihp/cells/…` → `ihp/sg13g2/cells/…`, `L:ihp/lvs/rules.py` → `ihp/sg13g2/lvs/rules.py`,
`L:ihp/tech.py` → `ihp/sg13g2/tech.py`, the layer map in `ihp/sg13g2/layers.py`, `L:ihp/gds` → `ihp/sg13g2/gds`,
`L:ihp/models/{ngspice,xyce,vacask}` → `ihp/sg13g2/models/{spice/ngspice,spice/xyce,vacask}`); `L:ihp/klayout/tech/drc`
is replaced by the vendored `ihp/sg13g2/klayout/drc`. `import ihp` still resolves the old module names.

**Closed.**

| Snapshot item | Now |
|---|---|
| A.1 missing PCells (cmomi, cmomf, moscap_n/p, schottky, isolbox, chipText, NoFillerStack) | ported from the upstream PyCells; every PCell is XOR-checked against its PyCell over a parameter sweep (`tests/test_xor_pcells.py`, XOR = 0, both flavours) |
| A.1 no SG13CMOS5L flavour | `ihp.sg13cmos5l`: 181 cells (derived from SG13G2 without nBuLay/Metal5/TopMetal2 where upstream does the same), its own stack, models, LVS |
| A.2 stdcell/IO/SRAM/pr fixed cells | vendored as OASIS from upstream `libs.ref` for both flavours, wrapped by `scripts/generate_fixed_cells.py` (ports from pin labels), LEF vendored |
| A.3 layer stack | built from the vendored ITF, lyd25 and Palace XML (`ihp/common/stack.py`), z checked against them in `tests/test_layer_stack.py`; material cards for every material |
| A.4 models | ngspice/Xyce libs and Verilog-A synced from upstream `e73adb40` (PSP103 103.6 → 103.8.2), moscap and cmom libs included; VACASK libs converted; `make osdi` |
| A.5 DRC deck drift | DRC/LVS decks vendored at the pinned SHA with a SHA-256 manifest (`scripts/upstream_manifest.json`, `scripts/sync_upstream.py --check`) |
| B / C EM plan | FasterCap/FastCap2, FastHenry, Palace (capacitance, loop inductance, IR drop, S-parameters, antenna far field) and jaxFMM (capacitance, PEEC inductance) in `tools/`, on gflvs nets; gsim dropped |
| C open questions 1–7 | cmos5l in scope (done); ITF/lyd25 for z, XML for σ; both FastCap2 and FasterCap supported; Magnetostatic and far field local in `tools/palace`; IR drop on Palace (no Elmer); net names from pin labels (`PIN_NAMED_LVS_CONFIG`); gsim removed |
| Public PyPI | `gflvs` 0.4.1, `gfschema` 0.2.0, `gfpex` 0.5.0 and `oxymorph` 0.1.1 resolve from public PyPI; the private index is gone; oxymorph keeps `.model` parameters since 0.1.1 |

**Still open.**

- gflvs cannot tell `moscap_n`/`moscap_p` from `nmos`/`pmos`: the deck keys on a text layer gflvs cannot read
  (strict xfail `test_moscap_extracts`, doplaydo/gflvs#150).
- gfpex R and R+C modes fail on top-level pins drawn on `Metal1pin` (not a techfile drawing layer); C/CC work
  (doplaydo/gfpex#140).
- `gfpex` is GPL-3.0-or-later and this PDK Apache-2.0; it stays a core dependency.
- The vendored `run_lvs.py` reads an upstream `versions.txt` that is not vendored; the deck runs directly.
- The upstream circle `bondpad` PyCell draws no `dfpad`.
- The SG13CMOS5L-only libs (`cornerMOSCAP`, `cornerPNP`, moscap, pnpMPA) have no VACASK conversion
  (`ng2vclib` tech file list); `make vacask-models` needs an external VACASK checkout (`VACASK_DIR`).
- EM: Palace's PEC loop L of `inductor2` is 15 % below FastHenry at 100 GHz (30.6 vs 35.9 pH; FastHenry
  staircases the 45° sides); Palace 0.16 writes the far field off the SI scale, so `tools/antenna` takes the gain
  from the Poynting flux; FastHenry multi-port row names are not parsed.
- Not ported on purpose: magic/netgen/OpenROAD/librelane configs, Liberty, Gnucap and Qucs-S models; the
  gdsfactory-only RF extras (`tline`, couplers, filters) have no SG13CMOS5L version (TopMetal2).
