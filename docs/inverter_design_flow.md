# Inverter design flow: IHP SG13G2

This tutorial takes one inverter from schematic to signed-off layout, using only the gdsfactory tools.
It follows the classic full-custom flow: schematic, testbench, simulation, layout, DRC, LVS,
parasitic extraction and post-layout simulation.

| Step | Tool |
|---|---|
| Schematic and testbench | [oxymorph](https://github.com/gdsfactory/oxymorph) |
| Circuit simulation | ngspice and [circulax](https://github.com/gdsfactory/circulax) |
| Layout | gdsfactory, viewed with [kweb](https://github.com/gdsfactory/kweb) |
| Design rule check (DRC) | drcgen, run locally |
| Layout versus schematic (LVS) | gflvs |
| Parasitic extraction (PEX) | gfpex |

To run it: `uv sync --extra tutorial`, ngspice on the PATH, the compiled PSP103 model
(`psp103.osdi`, e.g. from `ciel enable ihp-sg13g2`; set `PSP103_OSDI`) and a checkout of
[doplaydo/drctesting](https://github.com/doplaydo/drctesting) for DRC (set `DRCTESTING_PROJECT`).
On macOS, start Jupyter with `DYLD_FALLBACK_LIBRARY_PATH=/usr/lib` so circulax can load the
PSP103 model (the bosdi wheel looks for `libc++` in the wrong place).
The code on this page is `notebooks/inverter_design_tutorial.ipynb`, with its outputs as committed.

## 1. Process setup

Everything that depends on the process sits in this one cell.
The transistors use the minimum 1.2 V gate length; the NMOS is as narrow as a contacted
drain allows, and the PMOS is twice as wide to balance its lower hole mobility.


```python
import json
import os
import subprocess
from pathlib import Path

import gdsfactory as gf
import ihp
import matplotlib.pyplot as plt
import numpy as np
import oxymorph
import pandas as pd
from ihp.cells import nmos, ntap1, pmos, ptap1
from IPython.display import IFrame, display

ihp.PDK.activate()

SUPPLY_VOLTAGE = 1.2  # V, the SG13G2 core supply
GATE_LENGTH = 0.13  # um, minimum (Gat.a1)
NMOS_WIDTH = 0.30  # um: one 0.16 um contact plus 0.07 um Activ on each side
PMOS_WIDTH = 0.60  # um
LOAD_CAPACITANCE = 10e-15  # F, the tutorial's 0.01 pF output load
NMOS_MODEL, PMOS_MODEL = "sg13_lv_nmos", "sg13_lv_pmos"
MODEL_DIR = Path(ihp.__file__).parent / "models/ngspice/models"
PSP103_OSDI = Path(
    os.environ.get(
        "PSP103_OSDI",
        Path.home() / ".ciel/ihp-sg13g2/libs.tech/ngspice/osdi/psp103.osdi",
    )
)
SPICE_LIBRARY = f".lib '{MODEL_DIR / 'cornerMOSlv.lib'}' mos_tt"
DRC_RULE_SET = "ihp"
DRCTESTING_PROJECT = Path(
    os.environ.get(
        "DRCTESTING_PROJECT", Path.home() / "Documents/GF_Software/drctesting"
    )
)

BUILD = Path("build/inverter_tutorial").resolve()
BUILD.mkdir(parents=True, exist_ok=True)
signoff = {}
```

## 2. Schematic

The inverter is one NMOS pull-down and one PMOS pull-up with shared gates and drains.
We describe it with oxymorph and wrap it as a subcircuit, the *device under test* (DUT).
IHP's transistors are SPICE subcircuits (`X` instances) that take sizes in metres;
we give them in micrometres with the `u` prefix, which LVS reads back in micrometres.


```python
MOS_TERMINALS = ["D", "G", "S", "B"]  # SPICE order d g s b


def inverter_schematic(nmos_width: float = NMOS_WIDTH) -> oxymorph.Circuit:
    inverter = oxymorph.module("inverter")
    inverter.ports.extend(
        oxymorph.port(name) for name in ("in", "out", "vdd", "gnd")
    )
    inverter.add(
        oxymorph.module_reference(
            "XN1", NMOS_MODEL, w=f"{nmos_width}u", l=f"GATE_LENGTHu"
        ),
        oxymorph.module_reference(
            "XP1", PMOS_MODEL, w=f"PMOS_WIDTHu", l=f"GATE_LENGTHu"
        ),
    )
    inverter.connect("in", ("", "in"), ("XN1", "G"), ("XP1", "G"))
    inverter.connect("out", ("", "out"), ("XN1", "D"), ("XP1", "D"))
    inverter.connect("vdd", ("", "vdd"), ("XP1", "S"), ("XP1", "B"))
    inverter.connect("gnd", ("", "gnd"), ("XN1", "S"), ("XN1", "B"))
    circuit = oxymorph.Circuit(name="inverter", top_module="inverter")
    circuit.add(inverter)
    for model in (NMOS_MODEL, PMOS_MODEL):
        terminals = [oxymorph.port(name) for name in MOS_TERMINALS]
        circuit.add_ext(
            oxymorph.ext_module(
                model, ports=terminals, properties={"spice_prefix": "X"}
            )
        )
    return circuit


schematic = inverter_schematic()
print(oxymorph.write_spice(schematic))
```

    * inverter
    .subckt inverter in out vdd gnd
    XN1 out in gnd gnd sg13_lv_nmos w=0.3u l=0.13u
    XP1 out in vdd vdd sg13_lv_pmos w=0.6u l=0.13u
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
SQUARE_WAVE = f"0 SUPPLY_VOLTAGE 0 100p 100p 900p 2n"
ANALYSES = {
    "dc": [f"dc VIN 0 SUPPLY_VOLTAGE 0.002", "wrdata dc.txt v(out)"],
    "tran": [
        f"alter @VIN[pulse] = [ SQUARE_WAVE ]",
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
        + f"SPICE_LIBRARY\n.control\npre_osdi {PSP103_OSDI}\n"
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
    XN1 out in gnd gnd sg13_lv_nmos w=0.3u l=0.13u
    XP1 out in vdd vdd sg13_lv_pmos w=0.6u l=0.13u
    .ends inverter
    .lib 'ihp/models/ngspice/models/cornerMOSlv.lib' mos_tt
    .control
    pre_osdi ~/.ciel/ihp-sg13g2/libs.tech/ngspice/osdi/psp103.osdi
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
    run = subprocess.run(
        ["ngspice", "-b", f"{label}_{analysis}.cir"],
        cwd=BUILD,
        capture_output=True,
        text=True,
    )
    if run.returncode != 0:
        raise RuntimeError(run.stdout[-2000:] + run.stderr[-2000:])
    return np.loadtxt(BUILD / f"{analysis}.txt")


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


plot_waveforms({"ngspice": pre_layout_waveforms})
assert 0.3 * SUPPLY_VOLTAGE < pre_layout["trip_point_v"] < 0.7 * SUPPLY_VOLTAGE
assert pre_layout["swing_v"] > 0.9 * SUPPLY_VOLTAGE
```


    
![png](inverter_design_flow_files/inverter_design_flow_9_0.png)
    


### The same testbench in circulax

circulax is a differentiable circuit simulator written in JAX.
It runs the same compiled PSP103 model as ngspice, through its OSDI interface,
with the model cards read from the PDK's ngspice library for the typical corner.


```python
import re

import jax
import jax.numpy as jnp
from circulax import compile_circuit, osdi_component
from circulax.components.electronic import (
    Capacitor,
    PulseVoltageSource,
    VoltageSource,
)

jax.config.update("jax_enable_x64", True)

DRAIN_EXTENSION = 0.34e-6  # m, z1 in the IHP subcircuit: drain/source length


def psp103_card(model: str, width_um: float) -> dict[str, float]:
    """Read a PSP103 `.model` card and evaluate it for the typical corner.

    A few entries depend on the instance size, so the card is per size.
    """
    corner = (MODEL_DIR / "cornerMOSlv.lib").read_text()
    typical = corner.split(".LIB mos_tt")[1].split(".ENDL")[0]
    values = {
        name: float(value)
        for name, value in re.findall(r"\.param\s+(\w+)\s*=\s*(\S+)", typical)
    }
    values |= {"pre_layout": 1, "SWSOA": 0, "ng": 1}
    values |= {"w": width_um * 1e-6, "l": GATE_LENGTH * 1e-6}
    cards = (MODEL_DIR / "sg13g2_moslv_parm.lib").read_text()
    card = cards.split(f".model {model} ")[1].split("\n\n")[0]
    entries = re.findall(
        r"(\w+)\s*=\s*('[^']*'|\S+)", card.replace("\n+", " ")
    )
    # entries like '2.24e-09*sg13g2_lv_nmos_toxo' are plain arithmetic
    no_builtins = {"__builtins__": {}}
    return {
        name.upper(): float(eval(value.strip("'"), no_builtins, values))
        for name, value in entries
        if name != "level"
    }


def psp103_geometry(width_um: float) -> dict[str, float]:
    """What the IHP subcircuit passes to PSP103 for one finger."""
    width = width_um * 1e-6
    junction_area = width * DRAIN_EXTENSION
    junction_perimeter = 2 * (width + DRAIN_EXTENSION)
    return {
        "W": width,
        "L": GATE_LENGTH * 1e-6,
        "NF": 1.0,
        "MULT": 1.0,
        "NGCON": 2.0,
        "AS": junction_area,
        "AD": junction_area,
        "PS": junction_perimeter,
        "PD": junction_perimeter,
    }


sizes = {NMOS_MODEL: NMOS_WIDTH, PMOS_MODEL: PMOS_WIDTH}
psp103_cards = {
    NMOS_MODEL: psp103_card("sg13g2_lv_nmos_psp", NMOS_WIDTH),
    PMOS_MODEL: psp103_card("sg13g2_lv_pmos_psp", PMOS_WIDTH),
}
pd.DataFrame(psp103_cards).loc[["TYPE", "TOXO", "VFBO", "UO", "IGINVLW"]]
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
      <th>sg13_lv_nmos</th>
      <th>sg13_lv_pmos</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th>TYPE</th>
      <td>1.000000e+00</td>
      <td>-1.000000e+00</td>
    </tr>
    <tr>
      <th>TOXO</th>
      <td>2.240400e-09</td>
      <td>1.970400e-09</td>
    </tr>
    <tr>
      <th>VFBO</th>
      <td>-9.431200e-01</td>
      <td>-8.870300e-01</td>
    </tr>
    <tr>
      <th>UO</th>
      <td>4.558200e-02</td>
      <td>1.723200e-02</td>
    </tr>
    <tr>
      <th>IGINVLW</th>
      <td>3.274523e+05</td>
      <td>5.063984e+03</td>
    </tr>
  </tbody>
</table>
</div>


circulax reads a netlist as a dictionary of instances and connections.
`circulax_netlist` (in `tool_bridges.py`, in `notebooks/`) builds it from the same oxymorph testbench,
so both simulators see the same circuit.


```python
from tool_bridges import circulax_netlist

CIRCULAX_MODELS = {
    "ground": lambda: 0,
    "vsource": VoltageSource,
    "vpulse": PulseVoltageSource,
    "capacitor": Capacitor,
} | {
    model: osdi_component(
        osdi_path=str(PSP103_OSDI),
        ports=tuple(MOS_TERMINALS),
        default_params=card,
    )
    for model, card in psp103_cards.items()
}


def simulate_with_circulax(dut: oxymorph.Circuit) -> dict[str, np.ndarray]:
    geometry = {model: psp103_geometry(w) for model, w in sizes.items()}
    netlist = circulax_netlist(inverter_testbench(dut), geometry)
    sweep_v = jnp.linspace(0.0, SUPPLY_VOLTAGE, 601)
    dc_circuit = compile_circuit(netlist, CIRCULAX_MODELS)
    dc_solution = dc_circuit.dc(params={"VIN.V": sweep_v})
    dc_out = dc_circuit.port(dc_solution, "out")
    square_wave = {"v1": 0.0, "v2": SUPPLY_VOLTAGE, "td": 0.0}
    square_wave |= {"tr": 100e-12, "tf": 100e-12, "pw": 900e-12, "per": 2e-9}
    netlist["instances"]["VIN"] = {
        "component": "vpulse",
        "settings": square_wave,
    }
    tran_circuit = compile_circuit(netlist, CIRCULAX_MODELS)
    times = jnp.linspace(0.0, 15e-9, 1501)
    solution = tran_circuit.transient(
        t0=0.0, t1=15e-9, dt0=10e-12, saveat=times, max_steps=100_000
    )
    tran_in = tran_circuit.port(solution.ys, "in")
    tran_out = tran_circuit.port(solution.ys, "out")
    return {
        "dc": np.column_stack([sweep_v, dc_out]),
        "tran": np.column_stack([times, tran_in, times, tran_out]),
    }


circulax_waveforms = simulate_with_circulax(schematic)
circulax_dc = circulax_waveforms["dc"]
circulax_trip_point_v = float(
    np.interp(
        0.0,
        (circulax_dc[:, 1] - circulax_dc[:, 0])[::-1],
        circulax_dc[::-1, 0],
    )
)
print(f"trip point, ngspice:  {pre_layout['trip_point_v']:.3f} V")
print(f"trip point, circulax: {circulax_trip_point_v:.3f} V")
```

    trip point, ngspice:  0.619 V
    trip point, circulax: 0.619 V


```python
figure, (dc_axis, tran_axis) = plt.subplots(1, 2, figsize=(10, 3.6))
simulators = {
    "ngspice": pre_layout_waveforms,
    "circulax": circulax_waveforms,
}
for label, data in simulators.items():
    dc_axis.plot(data["dc"][:, 0], data["dc"][:, 1], label=label)
    tran_axis.plot(data["tran"][:, 0] * 1e9, data["tran"][:, 3], label=label)
dc_axis.set(title="DC transfer", xlabel="in (V)", ylabel="out (V)")
tran_axis.set(
    title="Square-wave response",
    xlabel="time (ns)",
    ylabel="out (V)",
    xlim=(0, 6),
)
for axis in (dc_axis, tran_axis):
    axis.grid(alpha=0.3)
    axis.legend()
figure.tight_layout()
```


    
![png](inverter_design_flow_files/inverter_design_flow_14_0.png)
    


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
    c = gf.Component()
    # transistors, gates on x = 0, drains to the right
    nfet = c.add_ref(nmos(width=NMOS_WIDTH, length=GATE_LENGTH))
    pfet = c.add_ref(pmos(width=PMOS_WIDTH, length=GATE_LENGTH))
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
        c.add_ref(tap(width=TAP_HEIGHT, length=tap_length, cols=4)).dmovey(y)
        rail = (-CELL_HALF_WIDTH, y - RAIL_HEIGHT / 2)
        rail += (CELL_HALF_WIDTH, y + RAIL_HEIGHT / 2)
        rectangle(c, rail, "Metal1drawing")
    nwell_bottom = pmos_bottom - NWELL_ENCLOSURE_OF_ACTIV
    nwell_top = vdd_y + TAP_HEIGHT / 2 + NWELL_ENCLOSURE_OF_ACTIV
    nwell = (-CELL_HALF_WIDTH, nwell_bottom, CELL_HALF_WIDTH, nwell_top)
    rectangle(c, nwell, "NWelldrawing")

    # sources to the rails (left), drains joined by the output strap (right)
    source_x = nfet.ports["S"].dcenter[0]
    drain_x = nfet.ports["D"].dcenter[0]
    half = CONTACT_SIZE / 2
    gnd_strap = (source_x - half, gnd_y, source_x + half, NMOS_WIDTH)
    vdd_strap = (source_x - half, pmos_bottom, source_x + half, vdd_y)
    out_strap = (drain_x - half, 0, drain_x + half, pmos_top)
    for strap in (gnd_strap, vdd_strap, out_strap):
        rectangle(c, strap, "Metal1drawing")

    # shared poly gate and the input contact on its left
    gate = (-GATE_LENGTH / 2, NMOS_WIDTH + GATE_ENDCAP)
    gate += (GATE_LENGTH / 2, pmos_bottom - GATE_ENDCAP)
    rectangle(c, gate, "GatPolydrawing")
    input_y = (NMOS_WIDTH + pmos_bottom) / 2
    pad = CONTACT_SIZE / 2 + POLY_ENCLOSURE_OF_CONTACT
    input_x = -GATE_LENGTH / 2 - pad
    poly_pad = (input_x - pad, input_y - pad, 0, input_y + pad)
    rectangle(c, poly_pad, "GatPolydrawing")
    contact = (input_x - half, input_y - half, input_x + half, input_y + half)
    rectangle(c, contact, "Contdrawing")
    # the input pin sits on a metal-1 tab left of the contact
    tab = half + METAL1_ENDCAP
    input_tab = (-CELL_HALF_WIDTH, input_y - tab, input_x + tab, input_y + tab)
    rectangle(c, input_tab, "Metal1drawing")

    # pins: label + port on metal1 for each terminal
    pins = {
        "vdd": (0, vdd_y),
        "gnd": (0, gnd_y),
        "in": (-CELL_HALF_WIDTH + METAL1_PAD / 2, input_y),
        "out": (drain_x, input_y),
    }
    for name, center in pins.items():
        c.add_label(name, position=center, layer="Metal1text")
        c.add_port(
            name,
            center=center,
            width=0.2,
            orientation=90,
            layer="Metal1drawing",
            port_type="electrical",
        )
    c.flatten()
    return c


layout = inverter_layout()
gds_path = layout.write_gds(BUILD / "inverter.gds")
layout.plot()
plt.savefig(BUILD / "inverter.png", dpi=200)
print(f"cell size: {layout.dxsize:.2f} um x {layout.dysize:.2f} um")
```

    cell size: 2.40 um x 4.17 um


    
![png](inverter_design_flow_files/inverter_design_flow_16_1.png)
    


kweb serves the layout to an interactive viewer when you run the notebook (pan, zoom, toggle layers).
The static picture above is what ends up in the PDF.


```python
os.environ["KWEB_FILESLOCATION"] = str(BUILD)  # kweb reads it on import
from kweb.server_jupyter import start as start_kweb  # noqa: E402

start_kweb()
IFrame(
    "http://localhost:8081/view?file=inverter.gds", width="100%", height=500
)
```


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


drc_violations = run_drc(gds_path)
signoff["DRC clean"] = not drc_violations
print("DRC violations:", drc_violations or "none")
IFrame(
    "http://localhost:8081/view?file=inverter.gds&rdb=inverter.lyrdb",
    width="100%",
    height=500,
)
```

    DRC violations: none


### What a failing DRC run looks like

Here is the same inverter with two common mistakes: a metal-1 line half the 0.16 um minimum width,
and the output strap stretched to 0.1 um from the VDD rail (the minimum metal-1 spacing is 0.18 um).
DRC names the broken rule for each, and kweb marks where it is; open the marker browser to step through them.


```python
@gf.cell
def inverter_with_drc_errors() -> gf.Component:
    c = gf.Component()
    c.add_ref(inverter_layout())
    drain_x = layout.ports["out"].dcenter[0]
    vdd_y = layout.ports["vdd"].dcenter[1]
    gnd_y = layout.ports["gnd"].dcenter[1]
    # metal-1 line 0.08 um wide, below the GND rail (rule M1.a)
    thin_line = (-CELL_HALF_WIDTH, gnd_y - 1, CELL_HALF_WIDTH, gnd_y - 0.92)
    rectangle(c, thin_line, "Metal1drawing")
    # output strap ending 0.1 um below the VDD rail (rule M1.b)
    strap_half_width = CONTACT_SIZE / 2
    vdd_rail_bottom = vdd_y - RAIL_HEIGHT / 2
    long_strap = (drain_x - strap_half_width, 0)
    long_strap += (drain_x + strap_half_width, vdd_rail_bottom - 0.1)
    rectangle(c, long_strap, "Metal1drawing")
    return c


broken_drc_layout = inverter_with_drc_errors()
broken_drc_violations = run_drc(
    broken_drc_layout.write_gds(BUILD / "inverter_drc_errors.gds")
)
# if these are not caught, the clean result above means nothing
assert {"M1.a", "M1.b"} <= broken_drc_violations.keys(), broken_drc_violations
display(
    pd.Series(broken_drc_violations, name="violations").rename_axis("rule")
)
IFrame(
    "http://localhost:8081/view?file=inverter_drc_errors.gds"
    "&rdb=inverter_drc_errors.lyrdb",
    width="100%",
    height=500,
)
```


    rule
    M1.a    1
    M1.b    1
    Name: violations, dtype: int64


![inverter_drc_errors: DRC markers in red](inverter_design_flow_files/inverter_drc_errors.png)


## 7. Layout versus schematic (LVS)

gflvs extracts the transistors and nets from the layout and compares them with the oxymorph schematic.
The rules are the PDK's defaults, `ihp.lvs.rules.DEFAULT_LVS_CONFIG`. Its transistors use gflvs's `mosfet`
base template: drain, source, gate and the bulk (the P+ tap outside the n-well for the NMOS, the N+ tap inside it
for the PMOS), within a "reach" of the gate that also ties the tap under the rail to its transistor.
The size parameters have their SPICE names (`w`, `l`); drain and source are interchangeable.


```python
import gflvs
from ihp.lvs.rules import DEFAULT_LVS_CONFIG

lvs_clean, extracted_netlist, layout_to_netlist, lvs_report = gflvs.lvs(
    schematic, layout, DEFAULT_LVS_CONFIG
)
signoff["LVS clean"] = lvs_clean
print("LVS:", "the netlists match" if lvs_clean else "MISMATCH")
categories = [item.category for item in lvs_report.items]
print(pd.Series(categories, dtype=str).value_counts().to_string())
```

    LVS: the netlists match
    ERC/open    6


```python
devices = [
    reference
    for device in layout_to_netlist.devices
    for reference in device.device_references
]
classes = [device.class_name for device in devices]
# the same summary as the tutorial's "Net-list summary"
lvs_summary = pd.DataFrame(
    {
        "layout": [
            len(layout_to_netlist.nets),
            classes.count(PMOS_MODEL),
            classes.count(NMOS_MODEL),
        ],
        "schematic": [4, 1, 1],
    },
    index=["nets", "pmos", "nmos"],
)
assert all(
    any(t.name == "B" for t in device.terminals) for device in devices
), "a transistor has no bulk tap"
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
gflvs names each problem; the table lists only errors, because the `ERC/open` warnings also show up on the clean run above.


```python
from gflvs.gflvs_schema import LvsErrorSeverity


def lvs_errors(report) -> pd.DataFrame:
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


@gf.cell
def inverter_with_short() -> gf.Component:
    c = gf.Component()
    c.add_ref(inverter_layout())
    drain_x = layout.ports["out"].dcenter[0]
    vdd_y = layout.ports["vdd"].dcenter[1]
    # the output strap runs on into the VDD rail
    strap_half_width = CONTACT_SIZE / 2
    bridge = (drain_x - strap_half_width, 0, drain_x + strap_half_width, vdd_y)
    rectangle(c, bridge, "Metal1drawing")
    c.add_ports(layout.ports)
    c.flatten()
    return c


shorted_layout = inverter_with_short()
shorted_clean, *_, shorted_report = gflvs.lvs(
    schematic, shorted_layout, DEFAULT_LVS_CONFIG
)
print("output shorted to VDD:")
print(lvs_errors(shorted_report).to_string(index=False))

wrong_size_clean, *_, wrong_size_report = gflvs.lvs(
    inverter_schematic(nmos_width=2 * NMOS_WIDTH), layout, DEFAULT_LVS_CONFIG
)
print("schematic NMOS twice as wide as the layout:")
print(lvs_errors(wrong_size_report).to_string(index=False))
assert not shorted_clean and not wrong_size_clean
```

    output shorted to VDD:
                  category                                         message
    LVS/net_count_mismatch net:electrical: 4 in the reference, 3 in layout
    schematic NMOS twice as wide as the layout:
                  category                                                                                  message
    LVS/parameter_mismatch inverter_layout/inverter_layout/sg13_lv_nmos_0: w is 0.6 in the reference, 0.3 in layout


## 8. Parasitic extraction (PEX)

gfpex computes the resistance of every wire and contact and the capacitance of every net, to the substrate and
between nets, from the PDK's process stack (`DEFAULT_PEX_RULES_CONFIG`).
It reads the record gflvs wrote as is: LVS's cross-reference names everything after the schematic,
and the pins come from the layout's ports.


```python
import gfpex
from ihp.pex.rules import DEFAULT_PEX_RULES_CONFIG
```

gflvs does not record which contacts land on diffusion and which on poly, so we leave the
diffusion contacts out (a few ohms each) and keep the input contact, the only path from the
metal-1 input pin to the poly gates, priced as a poly contact.


```python
contact_layer = (6, 0)  # Cont
extracted_inverter, pex_report = gfpex.ParasiticExtractor().extract(
    schematic,
    layout_to_netlist,
    DEFAULT_PEX_RULES_CONFIG,
    gfpex.PexConfig(
        mode=gfpex.PexExtractionMode.R_C_CC,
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
display(pex_report.resistance_table.round(2))
capacitance = pex_report.capacitance_table.groupby("net")["capacitance_ff"]
display(capacitance.sum().round(3).to_frame("total capacitance (fF)"))
```

    * inverter
    .subckt inverter in out vdd gnd
    XN1 XN1/D XN1/G XN1/S XN1/B sg13_lv_nmos w=0.3u l=0.13u
    XP1 XP1/D XN1/G XP1/S XP1/B sg13_lv_pmos w=0.6u l=0.13u
    Rin_0 in XN1/G 16.1708
    Rgnd_0 gnd XN1/B 4.28252
    Rgnd_1 gnd XN1/S 17.4908
    Rgnd_2 XN1/B XN1/S 12885.1
    Rout_0 out XN1/D 17.2465
    Rout_1 out XP1/D 17.354
    Rvdd_0 vdd XP1/B 4.28251
    Rvdd_1 vdd XP1/S 17.5844 
    ...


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
      <td>in</td>
      <td>in</td>
      <td>XN1/G</td>
      <td>16.17</td>
    </tr>
    <tr>
      <th>1</th>
      <td>gnd</td>
      <td>gnd</td>
      <td>XN1/B</td>
      <td>4.28</td>
    </tr>
    <tr>
      <th>2</th>
      <td>gnd</td>
      <td>gnd</td>
      <td>XN1/S</td>
      <td>17.47</td>
    </tr>
    <tr>
      <th>3</th>
      <td>gnd</td>
      <td>XN1/B</td>
      <td>XN1/S</td>
      <td>21.74</td>
    </tr>
    <tr>
      <th>4</th>
      <td>out</td>
      <td>out</td>
      <td>XN1/D</td>
      <td>17.25</td>
    </tr>
    <tr>
      <th>5</th>
      <td>out</td>
      <td>out</td>
      <td>XP1/D</td>
      <td>17.35</td>
    </tr>
    <tr>
      <th>6</th>
      <td>out</td>
      <td>XN1/D</td>
      <td>XP1/D</td>
      <td>34.60</td>
    </tr>
    <tr>
      <th>7</th>
      <td>vdd</td>
      <td>vdd</td>
      <td>XP1/B</td>
      <td>4.28</td>
    </tr>
    <tr>
      <th>8</th>
      <td>vdd</td>
      <td>vdd</td>
      <td>XP1/S</td>
      <td>17.56</td>
    </tr>
    <tr>
      <th>9</th>
      <td>vdd</td>
      <td>XP1/B</td>
      <td>XP1/S</td>
      <td>21.83</td>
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
      <td>0.288</td>
    </tr>
    <tr>
      <th>in</th>
      <td>0.617</td>
    </tr>
    <tr>
      <th>out</th>
      <td>0.145</td>
    </tr>
    <tr>
      <th>vdd</th>
      <td>0.228</td>
    </tr>
  </tbody>
</table>
</div>


## 9. Simulation after layout

The extracted inverter drops into the same testbench as the schematic one.
We compare trip point, output swing and bandwidth; each must stay within 10% of the pre-layout value.


```python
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
      <td>98.929</td>
      <td>-3.039</td>
    </tr>
    <tr>
      <th>fall_delay_ps</th>
      <td>92.015</td>
      <td>95.208</td>
      <td>3.470</td>
    </tr>
    <tr>
      <th>rise_delay_ps</th>
      <td>86.083</td>
      <td>89.154</td>
      <td>3.568</td>
    </tr>
  </tbody>
</table>
</div>


    
![png](inverter_design_flow_files/inverter_design_flow_33_1.png)
    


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

