"""Write Mixer5GHz.gsch, the GDSFactory+ schematic, from the xschem export.

Instances, sizes, placements and top-level port names come from
``Mixer5GHz.pic.yml``; nets come from the SPICE netlist it was generated from,
because the pic.yml keeps at most three pins per net and leaves the inductors,
the capacitors and M9 unconnected.

    uv run python tools/Mixer5GHz/pic_yml_to_gsch.py
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import gdsfactory as gf
import yaml

from ihp import PDK

HERE = Path(__file__).parent
XSCHEM = HERE / "design_data" / "xschem"
PIC_YML = XSCHEM / "Mixer5GHz.pic.yml"
SPICE = XSCHEM / "simulations" / "Mixer5GHz.spice"
OUTPUTS = (
    XSCHEM / "Mixer5GHz.gsch",
    HERE.parents[1]
    / "ihp-gdsfactory--sample-projects/ihp--public--project/myihp"
    / XSCHEM.relative_to(HERE.parent)
    / "Mixer5GHz.gsch",
)
UM_PER_UNIT = 50.0  # pic.yml placement unit -> layout microns (GDSFactory+ grid)


def _nmos(s: dict) -> dict:
    # The cell caps the total width at 10 um: the mixer's ng fingers of w/ng
    # become ng one-finger devices in parallel (m), the same device in SPICE.
    ng = int(s["ng"])
    return {"width": s["w"] / ng, "length": s["l"], "nf": 1, "m": ng * int(s["m"])}


# pic.yml component -> (PDK cell, SPICE pin order as cell ports, settings).
# The nmos bulk (4th pin, GND) has no port on the cell; it is not a net here.
DEVICES = {
    "sg13_lv_nmos": ("nmos", ("D", "G", "S", None), _nmos),
    "rppd": ("rppd", ("P1", "P2"), lambda s: {"dx": s["w"], "dy": s["l"]}),
    "cap_cmim": (
        "cmim",
        ("PLUS", "MINUS"),
        lambda s: {"width": s["w"], "length": s["l"]},
    ),
    # pic.yml stores inductance in uH; the cell's geometry stays the default.
    "ind": ("inductor2", ("P1", "P2"), lambda s: {"inductance": s["value"] * 1e-6}),
}


def spice_nets(path: Path) -> dict[str, list[str]]:
    """``{instance: [node, ...]}`` in pin order (``XM1`` -> ``M1``, ``L1`` -> ``L1``)."""
    nets = {}
    for line in path.read_text().splitlines():
        tokens = line.split()
        if not tokens or tokens[0][0] in "*.":
            continue
        name, *rest = tokens
        if name[0] == "X":  # subckt call: nodes, then the model, then params
            nodes = [t for t in rest if "=" not in t][:-1]
            name = name[1:]
        else:
            nodes = rest[:2]
        nets[name] = nodes
    return nets


def qualified_name(cell: str) -> str:
    factory = inspect.unwrap(gf.get_active_pdk().cells[cell])
    return f"{factory.__module__}.{factory.__name__}"


def convert(schem: str = "Mixer5GHz") -> dict:
    pic = yaml.safe_load(PIC_YML.read_text())
    nodes = spice_nets(SPICE)
    docs: dict[str, dict] = {}
    first_pin: dict[str, tuple[str, str]] = {}

    for name, inst in pic["instances"].items():
        if inst["component"] not in DEVICES:  # lab_wire: net labels, not devices
            continue
        cell, pins, settings = DEVICES[inst["component"]]
        props = settings(inst["settings"])
        bbox = gf.get_active_pdk().get_component(cell, settings=props).dbbox()
        place = pic["placements"][name]
        irl_x = place["x"] * UM_PER_UNIT
        irl_y = -place["y"] * UM_PER_UNIT  # GDSFactory+ stores y down
        nets = {pin: node for pin, node in zip(pins, nodes[name]) if pin}
        for pin, node in nets.items():
            first_pin.setdefault(node, (f"{schem}:{name}", pin))
        docs[f"{schem}:{name}"] = {
            "type": "ckt",
            "model": qualified_name(cell),
            "name": name,
            "props": props,
            "nets": nets,
            "x": round(irl_x / UM_PER_UNIT),
            "y": round(irl_y / UM_PER_UNIT),
            "transform": [1, 0, 0, 1, 0, 0],
            "irl_x": irl_x,
            "irl_y": irl_y,
            "bbox_width": round(bbox.width(), 3),
            "bbox_height": round(bbox.height(), 3),
            "bbox_xmin": round(bbox.left, 3),
            "bbox_ymin": round(bbox.bottom, 3),
        }

    for port in pic["ports"]:
        # The port is the net named after it, pinned to that net's first cell port
        # (the pic.yml's choice can be the nmos bulk, which the cell does not have).
        device, pin = first_pin[port]
        dev = docs[device]
        docs[f"{schem}:{port}"] = {
            "type": "port",
            "name": port,
            "nature": "electrical",
            "port_type": "electrical",
            "nets": {"P": port},
            "attached_port": {"component_id": device, "port_name": pin},
            "x": dev["x"],
            "y": dev["y"],
            "transform": [1, 0, 0, 1, 0, 0],
            "irl_x": dev["irl_x"],
            "irl_y": dev["irl_y"],
        }
    return docs


if __name__ == "__main__":
    PDK.activate()
    text = json.dumps(convert(), indent=2) + "\n"
    for out in OUTPUTS:
        out.write_text(text)
        print(f"wrote {out}")
