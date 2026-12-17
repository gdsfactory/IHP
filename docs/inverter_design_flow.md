# Designing a CMOS inverter with gdsfactory: IHP SG13G2

This tutorial takes one inverter from schematic to signed-off layout, using only the gdsfactory tools.
It follows the classic full-custom flow: schematic, testbench, simulation, layout, DRC, LVS,
parasitic extraction and post-layout simulation.

| Step | Tool |
|---|---|
| Schematic and testbench | [oxymorph](https://github.com/gdsfactory/oxymorph) |
| Circuit simulation | ngspice, with the foundry PSP103 models |
| Layout | gdsfactory |
| Design rule check (DRC) | drcgen, run locally |
| Layout versus schematic (LVS) | gflvs |
| Parasitic extraction (PEX) | gfpex |

To run it: `uv sync --extra tutorial`, ngspice and [openvaf-r](https://github.com/OpenVAF/OpenVAF-Reloaded)
on the PATH, and a checkout of [doplaydo/drctesting](https://github.com/doplaydo/drctesting) for DRC
(set `DRCTESTING_PROJECT`).
To share it: `jupyter nbconvert --to webpdf --allow-chromium-download inverter_design_tutorial.ipynb`.

## 1. Process setup

Everything that depends on the process sits in this one cell.
The transistors use the minimum 1.2 V gate length; the NMOS is as narrow as a contacted
drain allows, and the PMOS is twice as wide to balance its lower hole mobility.
The PSP103 transistor model is compiled here from the Verilog-A source the PDK ships,
with openvaf-r, into an OSDI library that ngspice loads.


```python
import json
import os
import subprocess
from pathlib import Path

import gdsfactory as gf
import ihp
import klayout.db
import klayout.lay
import klayout.rdb
import matplotlib.pyplot as plt
import numpy as np
import oxymorph
import pandas as pd
import pytest
from ihp.cells import nmos, ntap1, pmos, ptap1
from ihp.cells.fet_transistors import nmos_schematic, pmos_schematic
from ihp.tech import LAYER
from IPython.display import Image, display

ihp.PDK.activate()

SUPPLY_VOLTAGE = 1.2  # V, the SG13G2 core supply
GATE_LENGTH = 0.13  # um, minimum (Gat.a1)
NMOS_WIDTH = 0.30  # um: one 0.16 um contact plus 0.07 um Activ on each side
PMOS_WIDTH = 0.60  # um
LOAD_CAPACITANCE = 10e-15  # F, the tutorial's 0.01 pF output load
NMOS_DEVICE, PMOS_DEVICE = (
    "nmos",
    "pmos",
)  # pcell names, also the schematic device names
# each pcell publishes its ngspice model: the PSP103 subcircuit, its library and the um -> m parameter mapping
NGSPICE_MODELS = {
    device: next(
        model
        for model in pcell_schematic().info["models"]
        if model["implementation"] == "NgSpice"
    )
    for device, pcell_schematic in (
        (NMOS_DEVICE, nmos_schematic),
        (PMOS_DEVICE, pmos_schematic),
    )
}
PDK_ROOT = Path(
    ihp.__file__
).parent.parent  # the model libraries are relative to it
PSP103_VA = Path(ihp.__file__).parent / "sg13g2/models/vacask/va/psp103/psp103.va"
DRC_RULE_SET = "ihp"
DRCTESTING_PROJECT = Path(
    os.environ.get(
        "DRCTESTING_PROJECT", Path.home() / "Documents/GF_Software/drctesting"
    )
)

BUILD = Path("build/inverter_tutorial").resolve()
BUILD.mkdir(parents=True, exist_ok=True)
signoff = {}

# PSP103 from the PDK's Verilog-A, compiled to an OSDI library for ngspice (again only when a source changed)
PSP103_OSDI = BUILD / "psp103.osdi"
newest_source = max(
    source.stat().st_mtime for source in PSP103_VA.parent.iterdir()
)
if not PSP103_OSDI.exists() or PSP103_OSDI.stat().st_mtime < newest_source:
    subprocess.run(
        ["openvaf-r", str(PSP103_VA), "-o", str(PSP103_OSDI)],
        check=True,
        capture_output=True,
    )
# each pcell becomes a subcircuit around its foundry model; width and length are in um, the layout's unit
model_libraries = {
    f".lib '{PDK_ROOT / model['library']}' mos_tt\n"
    for model in NGSPICE_MODELS.values()
}
SPICE_MODELS_AND_WRAPPERS = "".join(sorted(model_libraries)) + "".join(
    f".subckt {device} {' '.join(model['port_order'])} width=1 length=1 nf=1 m=1\n"
    f"X0 {' '.join(model['port_order'])} {model['name']} "
    + " ".join(
        f"{name}={{{expression}}}"
        for name, expression in model["params"].items()
    )
    + f"\n.ends {device}\n"
    for device, model in NGSPICE_MODELS.items()
)
```

## 2. Schematic

The inverter is one NMOS pull-down and one PMOS pull-up with shared gates and drains.
We describe it with oxymorph and wrap it as a subcircuit, the *device under test* (DUT).
Each transistor is the PDK pcell it will be drawn with (`nmos`, `pmos`), sized in micrometres,
the layout's unit, so LVS compares the schematic with the layout as is.
The simulation deck maps each pcell onto IHP's PSP103 subcircuit, which takes metres.


```python
MOS_TERMINALS = ["D", "G", "S", "B"]  # SPICE order d g s b


def inverter_schematic(nmos_width: float = NMOS_WIDTH) -> oxymorph.Circuit:
    inverter = oxymorph.module("inverter")
    inverter.ports.extend(
        oxymorph.port(name) for name in ("in", "out", "vdd", "gnd")
    )
    inverter.add(
        oxymorph.module_reference(
            "N1", NMOS_DEVICE, width=nmos_width, length=GATE_LENGTH, nf=1
        ),
        oxymorph.module_reference(
            "P1", PMOS_DEVICE, width=PMOS_WIDTH, length=GATE_LENGTH, nf=1
        ),
    )
    inverter.connect("in", ("", "in"), ("N1", "G"), ("P1", "G"))
    inverter.connect("out", ("", "out"), ("N1", "D"), ("P1", "D"))
    inverter.connect("vdd", ("", "vdd"), ("P1", "S"), ("P1", "B"))
    inverter.connect("gnd", ("", "gnd"), ("N1", "S"), ("N1", "B"))
    circuit = oxymorph.Circuit(name="inverter", top_module="inverter")
    circuit.add(inverter)
    for device in (NMOS_DEVICE, PMOS_DEVICE):
        terminals = [oxymorph.port(name) for name in MOS_TERMINALS]
        circuit.add_ext(
            oxymorph.ext_module(
                device, ports=terminals, properties={"spice_prefix": "X"}
            )
        )
    return circuit


schematic = inverter_schematic()
print(oxymorph.write_spice(schematic))
```

    * inverter
    .subckt inverter in out vdd gnd
    XN1 out in gnd gnd nmos width=0.3 length=0.13 nf=1
    XP1 out in vdd vdd pmos width=0.6 length=0.13 nf=1
    .ends inverter
    .end



## 3. Testbench

The testbench places the DUT between a supply, an input source and a load capacitor,
just like the tutorial's `inverter_test` schematic.
Each analysis then programs the input source: a DC sweep, a square wave or a small AC signal.


```python
def inverter_testbench(dut: oxymorph.Circuit) -> oxymorph.Circuit:
    two_terminals = [oxymorph.port("p"), oxymorph.port("n")]
    # oxymorph writes the instances of a module named __top__ at the top level
    bench = oxymorph.module("__top__")
    bench.add(
        oxymorph.module_reference("Xdut", dut.top_module),
        oxymorph.module_reference("VDD", "vsource", value=SUPPLY_VOLTAGE),
        oxymorph.module_reference("VIN", "vsource", value=0.0),
        oxymorph.module_reference(
            "CLOAD", "capacitor", value=LOAD_CAPACITANCE
        ),
    )
    bench.connect("in", ("Xdut", "in"), ("VIN", "p"))
    bench.connect("vdd", ("Xdut", "vdd"), ("VDD", "p"))
    bench.connect("out", ("Xdut", "out"), ("CLOAD", "p"))
    bench.connect(
        "0", ("Xdut", "gnd"), ("VDD", "n"), ("VIN", "n"), ("CLOAD", "n")
    )
    testbench = oxymorph.Circuit(
        name="inverter_testbench", top_module="__top__"
    ).add(bench)
    for module in dut.modules:
        testbench.add(module)
    for device in dut.ext_modules:
        testbench.add_ext(device)
    for source in ("vsource", "capacitor"):
        testbench.add_ext(
            oxymorph.ext_module(
                source, ports=two_terminals, properties={"spice_prefix": ""}
            )
        )
    return testbench


# square wave: v1 v2 delay rise fall width period
SQUARE_WAVE = f"0 {SUPPLY_VOLTAGE} 0 100p 100p 900p 2n"
ANALYSES = {
    "dc": [f"dc VIN 0 {SUPPLY_VOLTAGE} 0.002", "wrdata dc.txt v(out)"],
    "tran": [
        f"alter @VIN[pulse] = [ {SQUARE_WAVE} ]",
        "tran 10p 15n",
        "wrdata tran.txt v(in) v(out)",
    ],
    "ac": [
        "alter @VIN[dc] = {trip_point_v}",
        "alter @VIN[acmag] = 1",
        "ac dec 50 1k 100G",
        "wrdata ac.txt vm(out)",
    ],
}


def spice_deck(
    dut: oxymorph.Circuit, analysis: str, trip_point_v: float = 0.0
) -> str:
    netlist = oxymorph.write_spice(inverter_testbench(dut))
    commands = "\n".join(ANALYSES[analysis]).format(trip_point_v=trip_point_v)
    return (
        netlist.replace(".end\n", "")
        + f"{SPICE_MODELS_AND_WRAPPERS}.control\npre_osdi {PSP103_OSDI}\n"
        + f"{commands}\n.endc\n.end\n"
    )


print(spice_deck(schematic, "ac", trip_point_v=0.6))
```

    * inverter_testbench
    Xdut in out vdd 0 inverter
    VDD vdd 0 1.2
    VIN in 0 0
    CLOAD out 0 1e-14
    .subckt inverter in out vdd gnd
    XN1 out in gnd gnd nmos width=0.3 length=0.13 nf=1
    XP1 out in vdd vdd pmos width=0.6 length=0.13 nf=1
    .ends inverter
    .lib 'ihp/sg13g2/models/spice/ngspice/cornerMOSlv.lib' mos_tt
    .subckt nmos D G S B width=1 length=1 nf=1 m=1
    X0 D G S B sg13_lv_nmos w={width * 1e-6} l={length * 1e-6} ng={nf} m={m}
    .ends nmos
    .subckt pmos D G S B width=1 length=1 nf=1 m=1
    X0 D G S B sg13_lv_pmos w={width * 1e-6} l={length * 1e-6} ng={nf} m={m}
    .ends pmos
    .control
    pre_osdi notebooks/build/inverter_tutorial/psp103.osdi
    alter @VIN[dc] = 0.6
    alter @VIN[acmag] = 1
    ac dec 50 1k 100G
    wrdata ac.txt vm(out)
    .endc
    .end



## 4. Simulation before layout

ngspice runs the foundry PSP103 models in batch mode; each analysis writes a small text table.
From the DC sweep we read the trip point (where `out = in`) and the output swing.
The AC sweep, biased at the trip point, gives the small-signal bandwidth.


```python
def run_ngspice(deck: str, analysis: str, label: str) -> np.ndarray:
    (BUILD / f"{label}_{analysis}.cir").write_text(deck)
    waveform_file = BUILD / f"{analysis}.txt"
    # ngspice exits 0 even when a .control command fails and writes nothing:
    # never let such a run read the waveforms of the previous one
    waveform_file.unlink(missing_ok=True)
    run = subprocess.run(
        ["ngspice", "-b", f"{label}_{analysis}.cir"],
        cwd=BUILD,
        capture_output=True,
        text=True,
    )
    if run.returncode != 0 or not waveform_file.exists():
        raise RuntimeError(run.stdout[-2000:] + run.stderr[-2000:])
    return np.loadtxt(waveform_file)


def first_crossing(
    time: np.ndarray, signal: np.ndarray, level: float, rising: bool
) -> float:
    """When `signal` first crosses `level` (interpolated between samples)."""
    sign = 1 if rising else -1
    before, after = sign * (signal[:-1] - level), sign * (signal[1:] - level)
    index = np.flatnonzero((before < 0) & (after >= 0))[0]
    fraction = (level - signal[index]) / (signal[index + 1] - signal[index])
    return float(time[index] + fraction * (time[index + 1] - time[index]))


def measure_inverter(
    dut: oxymorph.Circuit, label: str
) -> tuple[dict[str, float], dict[str, np.ndarray]]:
    dc = run_ngspice(spice_deck(dut, "dc"), "dc", label)
    input_v, output_v = dc[:, 0], dc[:, 1]
    trip_point_v = float(
        np.interp(0.0, (output_v - input_v)[::-1], input_v[::-1])
    )
    ac = run_ngspice(spice_deck(dut, "ac", trip_point_v), "ac", label)
    frequency, gain = ac[:, 0], ac[:, 1]
    corner_gain = gain[0] / np.sqrt(2)
    if gain.min() >= corner_gain:
        raise ValueError("the AC gain never drops 3 dB")
    # interpolate the -3 dB point between sweep points (log frequency)
    log_corner = first_crossing(
        np.log10(frequency), gain, corner_gain, rising=False
    )
    tran = run_ngspice(spice_deck(dut, "tran"), "tran", label)
    time, input_wave, output_wave = tran[:, 0], tran[:, 1], tran[:, 3]
    half = SUPPLY_VOLTAGE / 2
    # input crossing VDD/2 to output crossing VDD/2
    fall_delay = first_crossing(
        time, output_wave, half, rising=False
    ) - first_crossing(time, input_wave, half, rising=True)
    rise_delay = first_crossing(
        time, output_wave, half, rising=True
    ) - first_crossing(time, input_wave, half, rising=False)
    metrics = {
        "trip_point_v": trip_point_v,
        "swing_v": float(output_v.max() - output_v.min()),
        "bandwidth_mhz": 10**log_corner / 1e6,
        "fall_delay_ps": fall_delay * 1e12,
        "rise_delay_ps": rise_delay * 1e12,
    }
    waveforms = {"dc": dc, "ac": ac, "tran": tran}
    return metrics, waveforms


pre_layout, pre_layout_waveforms = measure_inverter(schematic, "pre_layout")
pd.Series(pre_layout, name="pre-layout")
```




    trip_point_v       0.618674
    swing_v            1.200000
    bandwidth_mhz    102.029024
    fall_delay_ps     92.014582
    rise_delay_ps     86.082589
    Name: pre-layout, dtype: float64




```python
def plot_waveforms(waveforms: dict[str, dict[str, np.ndarray]]) -> None:
    figure, (dc_axis, tran_axis, ac_axis) = plt.subplots(
        1, 3, figsize=(13, 3.6)
    )
    for label, data in waveforms.items():
        dc_axis.plot(data["dc"][:, 0], data["dc"][:, 1], label=label)
        tran_axis.plot(
            data["tran"][:, 0] * 1e9, data["tran"][:, 3], label=label
        )
        ac_axis.semilogx(
            data["ac"][:, 0], 20 * np.log10(data["ac"][:, 1]), label=label
        )
    tran_axis.plot(
        data["tran"][:, 0] * 1e9, data["tran"][:, 1], "k:", label="input"
    )
    dc_axis.set(title="DC transfer", xlabel="in (V)", ylabel="out (V)")
    tran_axis.set(
        title="Square-wave response",
        xlabel="time (ns)",
        ylabel="V",
        xlim=(0, 6),
    )
    ac_axis.set(
        title="Small-signal gain at the trip point",
        xlabel="frequency (Hz)",
        ylabel="gain (dB)",
    )
    for axis in (dc_axis, tran_axis, ac_axis):
        axis.grid(alpha=0.3)
        axis.legend()
    figure.tight_layout()


plot_waveforms({"ngspice (PSP103)": pre_layout_waveforms})
assert 0.3 * SUPPLY_VOLTAGE < pre_layout["trip_point_v"] < 0.7 * SUPPLY_VOLTAGE
assert pre_layout["swing_v"] > 0.9 * SUPPLY_VOLTAGE
# the PSP103 compiled above gives the trip point of the prebuilt PDK OSDI (0.619 V)
assert pre_layout["trip_point_v"] == pytest.approx(0.619, rel=0.01)
```



![png](inverter_design_flow_files/inverter_design_flow_9_0.png)



## 5. Layout

The layout follows the tutorial's floorplan, from top to bottom:
a VDD metal-1 rail over an N+ well tap, the PMOS in its n-well, one vertical poly gate shared by both
transistors with the input contact on its left, the NMOS, and a GND rail over a P+ substrate tap.
The two drains are joined by a metal-1 strap on the right: the output.

The transistors and the taps (`ptap1`, `ntap1`) come from the PDK; the IHP transistors already
have their drain on the right. The spacings below are the design rules that set the cell height.


```python
CONTACT_SIZE = 0.16  # Cnt.a
POLY_ENCLOSURE_OF_CONTACT = 0.07  # Cnt.d
METAL1_ENDCAP = 0.05  # metal 1 past a contact at a line end
GATE_ENDCAP = 0.18  # how far the PDK gates reach past their Activ
# NWell over the PMOS Activ (NW.c 0.31) + NWell to the NMOS Activ (NW.d 0.31)
ACTIV_GAP_BETWEEN_TRANSISTORS = 0.7
TAP_GAP = 0.3  # transistor Activ to tap Activ, >= Act.b 0.21
TAP_HEIGHT = 0.78  # smallest ptap1/ntap1
NWELL_ENCLOSURE_OF_ACTIV = 0.31  # NW.c, as drawn by ntap1
RAIL_HEIGHT = 0.5
CELL_HALF_WIDTH = 1.2
METAL1_PAD = 0.40


def rectangle(
    component: gf.Component,
    corners: tuple[float, float, float, float],
    layer_name: str,
) -> None:
    x0, y0, x1, y1 = corners
    points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    component.add_polygon(points, layer=layer_name)


@gf.cell
def inverter_layout() -> gf.Component:
    component = gf.Component()
    # transistors, gates on x = 0, drains to the right
    nfet = component.add_ref(nmos(width=NMOS_WIDTH, length=GATE_LENGTH))
    pfet = component.add_ref(pmos(width=PMOS_WIDTH, length=GATE_LENGTH))
    gate_x = nfet.ports["G"].dcenter[0]
    pmos_bottom = NMOS_WIDTH + ACTIV_GAP_BETWEEN_TRANSISTORS
    nfet.dmove((-gate_x, 0))
    pfet.dmove((-gate_x, pmos_bottom))
    pmos_top = pmos_bottom + PMOS_WIDTH

    # taps under the rails, one n-well over the PMOS and its tap
    vdd_y = pmos_top + TAP_GAP + TAP_HEIGHT / 2
    gnd_y = -TAP_GAP - TAP_HEIGHT / 2
    tap_length = 2 * (CELL_HALF_WIDTH - NWELL_ENCLOSURE_OF_ACTIV)
    for tap, y in ((ntap1, vdd_y), (ptap1, gnd_y)):
        # the tap's Activ starts at (0, 0): centre it on x = 0 and on the rail
        component.add_ref(tap(width=tap_length, length=TAP_HEIGHT)).dmove(
            (-tap_length / 2, y - TAP_HEIGHT / 2)
        )
        rail = (-CELL_HALF_WIDTH, y - RAIL_HEIGHT / 2)
        rail += (CELL_HALF_WIDTH, y + RAIL_HEIGHT / 2)
        rectangle(component, rail, "Metal1drawing")
    nwell_bottom = pmos_bottom - NWELL_ENCLOSURE_OF_ACTIV
    nwell_top = vdd_y + TAP_HEIGHT / 2 + NWELL_ENCLOSURE_OF_ACTIV
    nwell = (-CELL_HALF_WIDTH, nwell_bottom, CELL_HALF_WIDTH, nwell_top)
    rectangle(component, nwell, "NWelldrawing")

    # sources to the rails (left), drains joined by the output strap (right)
    source_x = nfet.ports["S"].dcenter[0]
    drain_x = nfet.ports["D"].dcenter[0]
    half = CONTACT_SIZE / 2
    gnd_strap = (source_x - half, gnd_y, source_x + half, NMOS_WIDTH)
    vdd_strap = (source_x - half, pmos_bottom, source_x + half, vdd_y)
    out_strap = (drain_x - half, 0, drain_x + half, pmos_top)
    for strap in (gnd_strap, vdd_strap, out_strap):
        rectangle(component, strap, "Metal1drawing")

    # shared poly gate and the input contact on its left
    gate = (-GATE_LENGTH / 2, NMOS_WIDTH + GATE_ENDCAP)
    gate += (GATE_LENGTH / 2, pmos_bottom - GATE_ENDCAP)
    rectangle(component, gate, "GatPolydrawing")
    input_y = (NMOS_WIDTH + pmos_bottom) / 2
    pad = CONTACT_SIZE / 2 + POLY_ENCLOSURE_OF_CONTACT
    input_x = -GATE_LENGTH / 2 - pad
    poly_pad = (input_x - pad, input_y - pad, 0, input_y + pad)
    rectangle(component, poly_pad, "GatPolydrawing")
    contact = (input_x - half, input_y - half, input_x + half, input_y + half)
    rectangle(component, contact, "Contdrawing")
    # the input pin sits on a metal-1 tab left of the contact
    tab = half + METAL1_ENDCAP
    input_tab = (-CELL_HALF_WIDTH, input_y - tab, input_x + tab, input_y + tab)
    rectangle(component, input_tab, "Metal1drawing")

    # the transistors' own pin boxes are not the cell's pins: gflvs would read them as unnamed top-level pins
    component.flatten()
    component.remove_layers(["GatPolypin", "Metal1pin"])

    # pins: a metal-1 pin box, its label and a port for each terminal
    pins = {
        "vdd": (0, vdd_y),
        "gnd": (0, gnd_y),
        "in": (-CELL_HALF_WIDTH + METAL1_PAD / 2, input_y),
        "out": (drain_x, input_y),
    }
    # each pin box as large as its metal allows (Pin.e: the metal encloses it), so gfpex prices the
    # wire next to it: the rails, the input tab, the 0.16 um output strap
    pin_half_sizes = {"vdd": 0.2, "gnd": 0.2, "in": 0.12, "out": 0.07}
    for name, (x, y) in pins.items():
        pin_half = pin_half_sizes[name]
        pin_box = (x - pin_half, y - pin_half, x + pin_half, y + pin_half)
        rectangle(component, pin_box, "Metal1pin")
        center = (x, y)
        component.add_label(name, position=center, layer="Metal1text")
        component.add_port(
            name,
            center=center,
            width=0.2,
            orientation=90,
            layer="Metal1drawing",
            port_type="electrical",
        )
    return component


layout = inverter_layout()
gds_path = layout.write_gds(BUILD / "inverter.gds")
layout.plot()
plt.savefig(BUILD / "inverter.png", dpi=200)
print(f"cell size: {layout.dxsize:.2f} um x {layout.dysize:.2f} um")
```

    cell size: 2.40 um x 4.10 um




![png](inverter_design_flow_files/inverter_design_flow_11_1.png)



## 6. Design rule check (DRC)

DRC runs locally with drcgen, gdsfactory's Python port of the IHP SG13G2 open rule deck.
drcgen pins its own dependencies, so it runs in its own environment from a
[doplaydo/drctesting](https://github.com/doplaydo/drctesting) checkout.
`run_drcgen.py` saves a KLayout marker database and prints the violation count per rule.


```python
def run_drc(gds: Path) -> dict[str, int]:
    report = gds.with_suffix(".lyrdb")
    command = ["uv", "run", "--project", str(DRCTESTING_PROJECT), "python"]
    command += ["run_drcgen.py", DRC_RULE_SET, str(gds), str(report)]
    result = subprocess.run(
        command, capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout.splitlines()[-1])


def plot_drc_markers(gds: Path) -> None:
    """Show the layout and, as red boxes named by their rule,
    every marker of the DRC report next to it (`.lyrdb`)."""
    view = klayout.lay.LayoutView()
    view.load_layout(str(gds))
    view.max_hier()
    layer_properties = gds.with_suffix(".lyp")
    gf.get_active_pdk().layer_views.to_lyp(layer_properties)
    view.load_layer_props(str(layer_properties))
    view.zoom_fit()
    view.zoom_out()  # room for the markers past the layout edge
    report = klayout.rdb.ReportDatabase("")
    report.load(str(gds.with_suffix(".lyrdb")))
    rule_names = {
        category.rdb_id(): category.name()
        for category in report.each_category()
    }
    markers = []  # a marker is drawn only while it is referenced
    for item in report.each_item():
        for value in item.each_value():
            if value.is_string():
                continue
            shape = next(
                getattr(value, kind)()
                for kind in ("box", "polygon", "edge_pair", "edge", "path")
                if getattr(value, f"is_{kind}")()
            )
            for marker_shape in (
                shape.bbox().enlarged(0.05),
                klayout.db.DText(
                    rule_names[item.category_id()],
                    shape.bbox().right + 0.1,
                    shape.bbox().top,
                ),
            ):
                marker = klayout.lay.Marker(view)
                marker.set(marker_shape)
                marker.color = 0xFF0000
                marker.line_width = 2
                markers.append(marker)
    display(Image(view.get_pixels_with_options(800, 600).to_png_data()))


drc_violations = run_drc(gds_path)
signoff["DRC clean"] = not drc_violations
print("DRC violations:", drc_violations or "none")
plot_drc_markers(gds_path)
```

    DRC violations: none




![png](inverter_design_flow_files/inverter_design_flow_13_1.png)



### What a failing DRC run looks like

Here is the same inverter with two common mistakes: a metal-1 line half the 0.16 um minimum width,
and the output strap stretched to 0.1 um from the VDD rail (the minimum metal-1 spacing is 0.18 um).
DRC names the broken rule for each, and the plot draws each marker as a red box labelled with its rule.


```python
@gf.cell
def inverter_with_drc_errors() -> gf.Component:
    component = gf.Component()
    component.add_ref(inverter_layout())
    drain_x = layout.ports["out"].dcenter[0]
    vdd_y = layout.ports["vdd"].dcenter[1]
    gnd_y = layout.ports["gnd"].dcenter[1]
    # metal-1 line 0.08 um wide, below the GND rail (rule M1.a)
    thin_line = (-CELL_HALF_WIDTH, gnd_y - 1, CELL_HALF_WIDTH, gnd_y - 0.92)
    rectangle(component, thin_line, "Metal1drawing")
    # output strap ending 0.1 um below the VDD rail (rule M1.b)
    strap_half_width = CONTACT_SIZE / 2
    vdd_rail_bottom = vdd_y - RAIL_HEIGHT / 2
    long_strap = (drain_x - strap_half_width, 0)
    long_strap += (drain_x + strap_half_width, vdd_rail_bottom - 0.1)
    rectangle(component, long_strap, "Metal1drawing")
    return component


broken_drc_layout = inverter_with_drc_errors()
broken_drc_violations = run_drc(
    broken_drc_layout.write_gds(BUILD / "inverter_drc_errors.gds")
)
# if these are not caught, the clean result above means nothing
assert {"M1.a", "M1.b"} <= broken_drc_violations.keys(), broken_drc_violations
display(
    pd.Series(broken_drc_violations, name="violations").rename_axis("rule")
)
plot_drc_markers(BUILD / "inverter_drc_errors.gds")
```


    rule
    M1.a    1
    M1.b    1
    Name: violations, dtype: int64




![png](inverter_design_flow_files/inverter_design_flow_15_1.png)



## 7. Layout versus schematic (LVS)

gflvs extracts the transistors and nets from the layout and compares them with the oxymorph schematic.
The rules are the PDK's defaults, `ihp.lvs.rules.DEFAULT_LVS_CONFIG`:
a device template per pcell (`nmos`, `pmos`) says which layer shapes form the transistor and its drain,
source, gate and bulk; the connectivity says which layers touch electrically.
The bulk is the P+ tap (`ptap1`) outside the n-well for the NMOS and the N+ tap (`ntap1`) inside it for the PMOS,
within a "reach" of the gate that ties the tap under the rail to its transistor.
The size parameters have the pcell's names (`width`, `length`, `nf`); drain and source are interchangeable.

gflvs builds the circuit's top-level pins from the layout, not from the component's ports: each `Metal1pin` box that holds a metal-1 label is a pin named by that label, on the metal-1 net under it. Every schematic port needs such a pin, and every pin a schematic port.


```python
import gflvs
import gfschema
from gflvs.gflvs_schema import LvsErrorSeverity, ReportDatabase
from ihp.lvs.rules import DEFAULT_LVS_CONFIG


def lvs_errors(report: ReportDatabase) -> pd.DataFrame:
    errors = [
        item
        for item in report.items
        if item.severity == LvsErrorSeverity.LVS_ERROR_SEVERITY_ERROR
    ]
    return pd.DataFrame(
        {
            "category": [error.category for error in errors],
            "message": [error.comment for error in errors],
        }
    )


def run_inverter_lvs(
    reference: oxymorph.Circuit, layout_component: gf.Component
) -> tuple[bool, oxymorph.Circuit, gfschema.LayoutToNetlist, ReportDatabase]:
    library = gflvs.layout_component_to_gdstk_library(layout_component, BUILD)
    return gflvs.run_lvs(reference, library, DEFAULT_LVS_CONFIG)


lvs_clean, extracted_netlist, layout_to_netlist, lvs_report = run_inverter_lvs(
    schematic, layout
)
signoff["LVS clean"] = lvs_clean
print("LVS:", "the netlists match" if lvs_clean else "MISMATCH")
display(lvs_errors(lvs_report))
assert lvs_clean
```

    LVS: the netlists match



<div>
<style scoped>
    .dataframe tbody tr th:only-of-type {
        vertical-align: middle;
    }

    .dataframe tbody tr th {
        vertical-align: top;
    }

    .dataframe thead th {
        text-align: right;
    }
</style>
<table border="1" class="dataframe">
  <thead>
    <tr style="text-align: right;">
      <th></th>
      <th>category</th>
      <th>message</th>
    </tr>
  </thead>
  <tbody>
  </tbody>
</table>
</div>



```python
extracted_devices = [
    reference.module_name
    for module in extracted_netlist.modules
    for reference in module.module_references
]
# the same summary as the tutorial's "Net-list summary"
lvs_summary = pd.DataFrame(
    {
        "layout": [
            len(layout_to_netlist.nets),
            extracted_devices.count(PMOS_DEVICE),
            extracted_devices.count(NMOS_DEVICE),
        ],
        "schematic": [4, 1, 1],
    },
    index=["nets", "pmos", "nmos"],
)
device_terminals = {
    device_reference.name: {
        terminal.name for terminal in device_reference.terminals
    }
    for device in layout_to_netlist.devices
    for device_reference in device.device_references
}
assert all("B" in terminals for terminals in device_terminals.values()), (
    f"a transistor has no bulk tap: {device_terminals}"
)
lvs_summary
```




<div>
<style scoped>
    .dataframe tbody tr th:only-of-type {
        vertical-align: middle;
    }

    .dataframe tbody tr th {
        vertical-align: top;
    }

    .dataframe thead th {
        text-align: right;
    }
</style>
<table border="1" class="dataframe">
  <thead>
    <tr style="text-align: right;">
      <th></th>
      <th>layout</th>
      <th>schematic</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th>nets</th>
      <td>4</td>
      <td>4</td>
    </tr>
    <tr>
      <th>pmos</th>
      <td>1</td>
      <td>1</td>
    </tr>
    <tr>
      <th>nmos</th>
      <td>1</td>
      <td>1</td>
    </tr>
  </tbody>
</table>
</div>



### What a failing LVS run looks like

Two classic mistakes: a metal-1 bridge that shorts the output to VDD,
and a schematic whose NMOS is twice as wide as the one drawn.
gflvs names each problem.


```python
@gf.cell
def inverter_with_short() -> gf.Component:
    component = gf.Component()
    component.add_ref(inverter_layout())
    drain_x = layout.ports["out"].dcenter[0]
    vdd_y = layout.ports["vdd"].dcenter[1]
    # the output strap runs on into the VDD rail
    strap_half_width = CONTACT_SIZE / 2
    bridge = (drain_x - strap_half_width, 0, drain_x + strap_half_width, vdd_y)
    rectangle(component, bridge, "Metal1drawing")
    component.add_ports(layout.ports)
    component.flatten()
    return component


shorted_layout = inverter_with_short()
shorted_clean, *_, shorted_report = run_inverter_lvs(schematic, shorted_layout)
print("output shorted to VDD:")
print(lvs_errors(shorted_report).to_string(index=False))

wrong_size_clean, *_, wrong_size_report = run_inverter_lvs(
    inverter_schematic(nmos_width=2 * NMOS_WIDTH), layout
)
print("schematic NMOS twice as wide as the layout:")
print(lvs_errors(wrong_size_report).to_string(index=False))
assert not shorted_clean and not wrong_size_clean
```

    output shorted to VDD:
                  category                                         message
    LVS/net_count_mismatch net:electrical: 4 in the reference, 3 in layout
    schematic NMOS twice as wide as the layout:
                  category                                                                    message
    LVS/parameter_mismatch inverter_layout/nmos_0<nmos>: width is 0.6 in the reference, 0.3 in layout


## 8. Parasitic extraction (PEX)

gfpex computes the resistance of every wire and contact and the capacitance of every net, to the substrate and
between nets, from the PDK's process stack (`DEFAULT_PEX_RULES_CONFIG`).
It reads the record gflvs wrote as is: LVS's cross-reference names everything after the schematic,
and the pins are the ones LVS read from the layout's labels.



```python
import gfpex
from ihp.pex.rules import DEFAULT_PEX_RULES_CONFIG
```

Extraction, then back-annotation: every transistor terminal becomes a node of the extracted RC network,
and the result is a SPICE subcircuit with the same pins as the schematic.
Each LVS terminal names the diffusion or poly its contacts land on, so gfpex prices every contact.
The contacts are 0.16 um squares; we raster the contact layer at that size so each counts as one cut.


```python
signoff["PEX done"] = False  # until the extraction below succeeds
contact_layer = tuple(LAYER.Contdrawing)
# the LVS pins are Metal1pin boxes: price them as the metal-1 they sit on
layer_map = gfpex.techfile_build_layer_map(DEFAULT_PEX_RULES_CONFIG)
layer_map[tuple(LAYER.Metal1pin)] = layer_map[tuple(LAYER.Metal1drawing)]
extracted_inverter, pex_report = gfpex.ParasiticExtractor().extract(
    schematic,
    layout_to_netlist,
    DEFAULT_PEX_RULES_CONFIG,
    gfpex.PexConfig(
        mode=gfpex.PexExtractionMode.R_C_CC,
        layer_map=layer_map,
        # one raster box per contact, so it counts as one cut
        minimum_feature_width_by_layer={contact_layer: CONTACT_SIZE},
    ),
)
post_layout_spice = oxymorph.write_spice(extracted_inverter)
(BUILD / "inverter_post_layout.spice").write_text(post_layout_spice)
elements = {
    line.split()[0][0].upper()
    for line in post_layout_spice.splitlines()
    if line and line[0].isalpha()
}
signoff["PEX done"] = {"R", "C"} <= elements
print("\n".join(post_layout_spice.splitlines()[:12]), "\n...")
print("gfpex warnings:", *pex_report.warnings or ["none"], sep="\n  ")
display(pex_report.resistance_table.round(2))
capacitance = pex_report.capacitance_table.groupby("net")["capacitance_ff"]
display(capacitance.sum().round(3).to_frame("total capacitance (fF)"))
```

    * inverter
    .subckt inverter in out vdd gnd
    XN1 N1/D N1/G N1/S gnd nmos width=0.3 length=0.13 nf=1
    XP1 P1/D N1/G P1/S vdd pmos width=0.6 length=0.13 nf=1
    Rgnd_0 gnd N1/S 17.39853180981358
    Rin_0 in N1/G 16.140366070752506
    Rout_0 out N1/D 17.262886084527864
    Rout_1 out P1/D 17.38495565816476
    Rvdd_0 vdd P1/S 17.531673716412513
    C0 gnd 0 1.9621778638810772e-16
    C1 gnd in 1.3582715938517183e-17
    C2 gnd N1/G 1.6666343995236922e-17
    ...
    gfpex warnings:
      none


    .venv/lib/python3.12/site-packages/gfpex/pex.py:857: ChainedAssignmentError: A value is being set on a copy of a DataFrame or Series through chained assignment.
    Such chained assignment never works to update the original DataFrame or Series, because the intermediate object on which we are setting values always behaves as a copy (due to Copy-on-Write).

    Try using '.loc[row_indexer, col_indexer] = value' instead, to perform the assignment in a single step.

    See the documentation for a more detailed explanation: https://pandas.pydata.org/pandas-docs/stable/user_guide/copy_on_write.html#chained-assignment
    .venv/lib/python3.12/site-packages/gfpex/pex.py:858: ChainedAssignmentError: A value is being set on a copy of a DataFrame or Series through chained assignment.
    Such chained assignment never works to update the original DataFrame or Series, because the intermediate object on which we are setting values always behaves as a copy (due to Copy-on-Write).

    Try using '.loc[row_indexer, col_indexer] = value' instead, to perform the assignment in a single step.

    See the documentation for a more detailed explanation: https://pandas.pydata.org/pandas-docs/stable/user_guide/copy_on_write.html#chained-assignment
    .venv/lib/python3.12/site-packages/gfpex/profiling.py:118: ChainedAssignmentError: A value is being set on a copy of a DataFrame or Series through chained assignment.
    Such chained assignment never works to update the original DataFrame or Series, because the intermediate object on which we are setting values always behaves as a copy (due to Copy-on-Write).

    Try using '.loc[row_indexer, col_indexer] = value' instead, to perform the assignment in a single step.

    See the documentation for a more detailed explanation: https://pandas.pydata.org/pandas-docs/stable/user_guide/copy_on_write.html#chained-assignment



<div>
<style scoped>
    .dataframe tbody tr th:only-of-type {
        vertical-align: middle;
    }

    .dataframe tbody tr th {
        vertical-align: top;
    }

    .dataframe thead th {
        text-align: right;
    }
</style>
<table border="1" class="dataframe">
  <thead>
    <tr style="text-align: right;">
      <th></th>
      <th>net</th>
      <th>source</th>
      <th>sink</th>
      <th>resistance_ohm</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th>0</th>
      <td>gnd</td>
      <td>gnd</td>
      <td>N1/S</td>
      <td>17.40</td>
    </tr>
    <tr>
      <th>1</th>
      <td>in</td>
      <td>in</td>
      <td>N1/G</td>
      <td>16.14</td>
    </tr>
    <tr>
      <th>2</th>
      <td>out</td>
      <td>out</td>
      <td>N1/D</td>
      <td>17.26</td>
    </tr>
    <tr>
      <th>3</th>
      <td>out</td>
      <td>out</td>
      <td>P1/D</td>
      <td>17.38</td>
    </tr>
    <tr>
      <th>4</th>
      <td>out</td>
      <td>N1/D</td>
      <td>P1/D</td>
      <td>34.65</td>
    </tr>
    <tr>
      <th>5</th>
      <td>vdd</td>
      <td>vdd</td>
      <td>P1/S</td>
      <td>17.53</td>
    </tr>
  </tbody>
</table>
</div>



<div>
<style scoped>
    .dataframe tbody tr th:only-of-type {
        vertical-align: middle;
    }

    .dataframe tbody tr th {
        vertical-align: top;
    }

    .dataframe thead th {
        text-align: right;
    }
</style>
<table border="1" class="dataframe">
  <thead>
    <tr style="text-align: right;">
      <th></th>
      <th>total capacitance (fF)</th>
    </tr>
    <tr>
      <th>net</th>
      <th></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th>gnd</th>
      <td>0.321</td>
    </tr>
    <tr>
      <th>in</th>
      <td>0.410</td>
    </tr>
    <tr>
      <th>out</th>
      <td>0.141</td>
    </tr>
    <tr>
      <th>vdd</th>
      <td>0.213</td>
    </tr>
  </tbody>
</table>
</div>


## 9. Simulation after layout

The extracted inverter drops into the same testbench as the schematic one.
We compare trip point, output swing and bandwidth; each must stay within 10% of the pre-layout value.


```python
signoff["post-layout within 10%"] = False  # until both simulations compare
post_layout, post_layout_waveforms = measure_inverter(
    extracted_inverter, "post_layout"
)
comparison = pd.DataFrame(
    {"pre-layout": pre_layout, "post-layout": post_layout}
)
comparison["change (%)"] = 100 * (
    comparison["post-layout"] / comparison["pre-layout"] - 1
)
gated = ["trip_point_v", "swing_v", "bandwidth_mhz"]
signoff["post-layout within 10%"] = bool(
    (comparison.loc[gated, "change (%)"].abs() <= 10).all()
)
plot_waveforms(
    {"pre-layout": pre_layout_waveforms, "post-layout": post_layout_waveforms}
)
comparison.round(3)
```




<div>
<style scoped>
    .dataframe tbody tr th:only-of-type {
        vertical-align: middle;
    }

    .dataframe tbody tr th {
        vertical-align: top;
    }

    .dataframe thead th {
        text-align: right;
    }
</style>
<table border="1" class="dataframe">
  <thead>
    <tr style="text-align: right;">
      <th></th>
      <th>pre-layout</th>
      <th>post-layout</th>
      <th>change (%)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th>trip_point_v</th>
      <td>0.619</td>
      <td>0.619</td>
      <td>-0.000</td>
    </tr>
    <tr>
      <th>swing_v</th>
      <td>1.200</td>
      <td>1.200</td>
      <td>-0.000</td>
    </tr>
    <tr>
      <th>bandwidth_mhz</th>
      <td>102.029</td>
      <td>99.322</td>
      <td>-2.653</td>
    </tr>
    <tr>
      <th>fall_delay_ps</th>
      <td>92.015</td>
      <td>94.816</td>
      <td>3.044</td>
    </tr>
    <tr>
      <th>rise_delay_ps</th>
      <td>86.083</td>
      <td>88.791</td>
      <td>3.146</td>
    </tr>
  </tbody>
</table>
</div>





![png](inverter_design_flow_files/inverter_design_flow_26_1.png)



## 10. Sign-off summary


```python
summary = pd.Series(signoff, name="result").map({True: "PASS", False: "FAIL"})
display(summary.to_frame())
assert all(signoff.values()), signoff
```


<div>
<style scoped>
    .dataframe tbody tr th:only-of-type {
        vertical-align: middle;
    }

    .dataframe tbody tr th {
        vertical-align: top;
    }

    .dataframe thead th {
        text-align: right;
    }
</style>
<table border="1" class="dataframe">
  <thead>
    <tr style="text-align: right;">
      <th></th>
      <th>result</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th>DRC clean</th>
      <td>PASS</td>
    </tr>
    <tr>
      <th>LVS clean</th>
      <td>PASS</td>
    </tr>
    <tr>
      <th>PEX done</th>
      <td>PASS</td>
    </tr>
    <tr>
      <th>post-layout within 10%</th>
      <td>PASS</td>
    </tr>
  </tbody>
</table>
</div>
