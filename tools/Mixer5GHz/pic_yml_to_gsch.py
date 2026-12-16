"""Write Mixer5GHz.gsch, the GDSFactory+ schematic, from the xschem export.

Instances, sizes and top-level port names come from ``Mixer5GHz.pic.yml``. The
drawing below follows the xschem schematic (docs/mixer5ghz/_static): the LO
oscillator, the Gilbert mixer and the second oscillator, wired on the editor's
grid. Each device's ``nets`` is what the editor derives from those wires, and
the test checks it against the SPICE netlist (the pic.yml keeps at most three
pins per net, so it cannot be the reference).

    uv run python tools/Mixer5GHz/pic_yml_to_gsch.py
"""

from __future__ import annotations

import inspect
import json
from collections import defaultdict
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
UM_PER_GRID = 25.0  # layout placement: one schematic grid step in microns


def _nmos(s: dict) -> dict:
    # The cell caps the total width at 10 um: the mixer's ng fingers of w/ng
    # become ng one-finger devices in parallel (m), the same device in SPICE.
    ng = int(s["ng"])
    return {"width": s["w"] / ng, "length": s["l"], "nf": 1, "m": ng * int(s["m"])}


# pic.yml component -> (PDK cell, editor symbol, settings).
DEVICES = {
    "sg13_lv_nmos": ("nmos", "nmos", _nmos),
    "rppd": ("rppd", "ckt", lambda s: {"dx": s["w"], "dy": s["l"]}),
    "cap_cmim": ("cmim", "ckt", lambda s: {"width": s["w"], "length": s["l"]}),
    # pic.yml stores inductance in uH; the cell's geometry stays the default.
    "ind": ("inductor2", "ckt", lambda s: {"inductance": s["value"] * 1e-6}),
}
# Pin cells of each symbol, unrotated, from its top-left grid point (Mosaic:
# the built-in mosfet shape; a cell's ports spread over the sides it declares).
PINS = {
    "nmos": {"D": (1, 0), "G": (0, 1), "B": (1, 1), "S": (1, 2)},
    "rppd": {"P1": (1, 0), "P2": (1, 2), "BN": (2, 1)},
    "cmim": {"MINUS": (0, 1), "PLUS": (2, 1)},
    "inductor2": {"P1": (1, 0), "P2": (1, 2)},
}
CELLS = {
    name: DEVICES[inst["component"]][0]
    for name, inst in yaml.safe_load(PIC_YML.read_text())["instances"].items()
    if inst["component"] in DEVICES  # lab_wire: xschem net labels, not devices
}
TRANSFORMS = {
    "": [1, 0, 0, 1, 0, 0],
    "flip": [-1, 0, 0, 1, 0, 0],  # gate on the right
    "r180": [-1, 0, 0, -1, 0, 0],  # resistor P2 (supply) on top
    "up": [0, -1, 1, 0, 0, 0],  # capacitor PLUS (supply) on top
}

# name: (x, y, transform)
PLACEMENTS = {
    # LO oscillator: LC tanks from VDC, cross-coupled M11/M12, tail M10 mirrored from M9
    "C1": (0, 2, "up"), "L1": (4, 2, ""), "R1": (8, 2, "r180"),
    "C2": (14, 2, "up"), "L2": (18, 2, ""), "R2": (22, 2, "r180"),
    "M11": (4, 10, ""), "M12": (18, 10, "flip"),
    "M9": (6, 15, "flip"), "M10": (11, 15, ""),
    # Gilbert mixer: loads, LO switching quad, IF pair, tail M1 mirrored from M2
    "RL1": (32, 2, "r180"), "RL2": (47, 2, "r180"),
    "M5": (32, 9, ""), "M6": (37, 9, "flip"), "M7": (42, 9, ""), "M8": (47, 9, "flip"),
    "M3": (34, 15, ""), "M4": (45, 15, "flip"),
    "M2": (35, 20, "flip"), "M1": (40, 20, ""),
    # Oscillator: LC tanks from VCC, cross-coupled M13/M14, tail M16 mirrored from M15
    "C3": (60, 2, "up"), "L3": (64, 2, ""), "R3": (68, 2, "r180"),
    "C4": (74, 2, "up"), "L4": (78, 2, ""), "R4": (82, 2, "r180"),
    "M13": (64, 10, ""), "M14": (78, 10, "flip"),
    "M15": (66, 15, "flip"), "M16": (71, 15, ""),
}  # fmt: skip

# net: polylines on the grid. Same-named wires are one net (labels across blocks).
# Internal nets get names: the editor calls unwired pins net0, net1, ...
WIRES = {
    "VDC": [[(1, 0), (48, 0)], [(25, 0), (25, -2)]]
    + [[(x, 2), (x, 0)] for x in (1, 5, 9, 15, 19, 23, 33, 48)],
    "LOP": [[(1, 6), (9, 6)], [(5, 6), (5, 10)], [(20, 11), (22, 11), (22, 9), (5, 9)]]
    + [[(x, 4), (x, 6)] for x in (1, 5, 9)]
    + [[(32, 10), (30, 10)], [(49, 10), (51, 10)]],
    "LON": [[(15, 6), (23, 6)], [(19, 6), (19, 10)], [(4, 11), (2, 11), (2, 8), (19, 8)]]
    + [[(x, 4), (x, 6)] for x in (15, 19, 23)]
    + [[(39, 10), (42, 10)]],
    "LO_TAIL": [[(5, 12), (5, 13), (19, 13), (19, 12)], [(12, 13), (12, 15)]],
    "IDC": [[(11, 16), (8, 16)], [(7, 15), (7, 14), (9, 14), (9, 16)], [(7, 14), (4, 14)]]
    + [[(40, 21), (37, 21)], [(36, 20), (36, 19), (38, 19), (38, 21)], [(36, 19), (32, 19)]],
    "GND": [[(7, 17), (7, 18), (12, 18), (12, 17)], [(7, 18), (4, 18)]]
    + [[(36, 22), (36, 23), (41, 23), (41, 22)], [(38, 23), (38, 25)]]
    + [[(67, 17), (67, 18), (72, 18), (72, 17)], [(67, 18), (64, 18)]],
    "RFP": [[(33, 4), (33, 9)], [(43, 9), (43, 5), (33, 5)], [(33, 6), (30, 6)]],
    "RFN": [[(48, 4), (48, 9)], [(38, 9), (38, 7), (48, 7)], [(48, 6), (52, 6)]],
    "QUAD_L": [[(33, 11), (33, 12), (38, 12), (38, 11)], [(35, 12), (35, 15)]],
    "QUAD_R": [[(43, 11), (43, 12), (48, 12), (48, 11)], [(46, 12), (46, 15)]],
    "IFP": [[(34, 16), (31, 16)]],
    "IFN": [[(47, 16), (51, 16)]],
    "MIX_TAIL": [[(35, 17), (35, 18), (46, 18), (46, 17)], [(41, 18), (41, 20)]],
    "VCC": [[(61, 0), (83, 0)], [(72, 0), (72, -2)]]
    + [[(x, 2), (x, 0)] for x in (61, 65, 69, 75, 79, 83)],
    "OSCP": [[(61, 6), (69, 6)], [(65, 6), (65, 10)], [(61, 6), (58, 6)]]
    + [[(80, 11), (82, 11), (82, 9), (65, 9)]]
    + [[(x, 4), (x, 6)] for x in (61, 65, 69)],
    "OSCN": [[(75, 6), (83, 6)], [(79, 6), (79, 10)], [(83, 6), (86, 6)]]
    + [[(64, 11), (62, 11), (62, 8), (79, 8)]]
    + [[(x, 4), (x, 6)] for x in (75, 79, 83)],
    "OSC_TAIL": [[(65, 12), (65, 13), (79, 13), (79, 12)], [(72, 13), (72, 15)]],
    "ICC": [[(71, 16), (68, 16)], [(67, 15), (67, 14), (69, 14), (69, 16)]]
    + [[(67, 14), (63, 14)]],
}  # fmt: skip
# Top-level port markers, each at a wire end.
PORTS = {
    "VDC": (25, -2), "RFP": (30, 6), "RFN": (52, 6), "IFP": (31, 16), "IFN": (51, 16),
    "IDC": (32, 19), "GND": (38, 25), "VCC": (72, -2), "OSCP": (58, 6), "OSCN": (86, 6),
    "ICC": (63, 14),
}  # fmt: skip
VARIANTS = {"GND": "ground", "VDC": "supply", "VCC": "supply"}
TEXT = {
    (1, -4): "LO oscillator", (30, -4): "Gilbert mixer", (60, -4): "Oscillator",
    (10, 5): "LOP", (24, 5): "LON", (4, 14): "IDC", (1, 17): "GND",
    (27, 9): "LOP", (52, 9): "LOP", (39, 11): "LON", (61, 17): "GND",
}  # fmt: skip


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


def pin_cells(cell: str, x: int, y: int, transform: str) -> dict[str, tuple[int, int]]:
    """Grid point of each pin, rotated about the 3x3 symbol's centre (Mosaic)."""
    a, b, c, d, _, _ = TRANSFORMS[transform]
    return {
        pin: (x + 1 + a * (px - 1) + c * (py - 1), y + 1 + b * (px - 1) + d * (py - 1))
        for pin, (px, py) in PINS[cell].items()
    }


def straight_wires() -> list[tuple[str, tuple[int, int], tuple[int, int]]]:
    """Polylines as straight wires, split wherever a pin, port or wire end lies on
    one, as the editor splits them; connectivity is then end to end."""
    segments = [
        (net, p, q) for net, lines in WIRES.items() for line in lines
        for p, q in zip(line, line[1:])
    ]  # fmt: skip
    pins = {
        xy for name, (x, y, t) in PLACEMENTS.items()
        for xy in pin_cells(CELLS[name], x, y, t).values()
    }  # fmt: skip
    stops = pins | set(PORTS.values()) | {xy for _, p, q in segments for xy in (p, q)}
    wires = []
    for net, (x1, y1), (x2, y2) in segments:
        n = max(abs(x2 - x1), abs(y2 - y1))
        sx, sy = (x2 - x1) // n, (y2 - y1) // n
        points = [(x1 + i * sx, y1 + i * sy) for i in range(n + 1)]
        cuts = [p for p in points[1:-1] if p in stops]
        ends = [points[0], *cuts, points[-1]]
        wires += [(net, p, q) for p, q in zip(ends, ends[1:])]
    return wires


def editor_nets(wires) -> dict[tuple[str, str], str]:
    """``{(device, pin): net}`` as the editor derives it: pins joined by wires and
    port markers end to end; a net takes its port's name, else its wires' name,
    else ``net<n>`` (Mosaic build-wire-networks / build-netlist)."""
    pins_at = defaultdict(list)
    for name, (x, y, t) in PLACEMENTS.items():
        for pin, xy in pin_cells(CELLS[name], x, y, t).items():
            pins_at[xy].append((name, pin))
    edges = defaultdict(list)
    for net, p, q in wires:
        edges[p].append((q, net))
        edges[q].append((p, net))
    port_at = {xy: port for port, xy in PORTS.items()}
    nets, seen, index = {}, set(), 0
    for seed in sorted(pins_at):
        if seed in seen:
            continue
        cells, names, queue = [], [], [seed]
        seen.add(seed)
        while queue:
            cell = queue.pop()
            cells.append(cell)
            if cell in port_at:
                names.insert(0, port_at[cell])
            for other, net in edges[cell]:
                names.append(net)
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        net = names[0] if names else f"net{index}"
        index += 1
        for cell in cells:
            for device_pin in pins_at.get(cell, ()):
                nets[device_pin] = net
    return nets


def convert(schem: str = "Mixer5GHz") -> dict:
    pic = yaml.safe_load(PIC_YML.read_text())
    wires = straight_wires()
    nets = editor_nets(wires)
    docs: dict[str, dict] = {}

    for name, (x, y, transform) in PLACEMENTS.items():
        cell, symbol, settings = DEVICES[pic["instances"][name]["component"]]
        props = settings(pic["instances"][name]["settings"])
        bbox = gf.get_active_pdk().get_component(cell, settings=props).dbbox()
        docs[f"{schem}:{name}"] = {
            "type": symbol,
            "model": qualified_name(cell),
            "name": name,
            "props": props,
            "nets": {pin: nets[name, pin] for pin in PINS[cell]},
            "x": x,
            "y": y,
            "transform": TRANSFORMS[transform],
            "irl_x": x * UM_PER_GRID,
            "irl_y": y * UM_PER_GRID,
            "bbox_width": round(bbox.width(), 3),
            "bbox_height": round(bbox.height(), 3),
            "bbox_xmin": round(bbox.left, 3),
            "bbox_ymin": round(bbox.bottom, 3),
        }

    for i, (net, (x1, y1), (x2, y2)) in enumerate(wires, 1):
        docs[f"{schem}:W{i}"] = {
            "type": "wire", "name": net, "net": net, "variant": "hv",
            "x": x1, "y": y1, "rx": x2 - x1, "ry": y2 - y1,
        }  # fmt: skip

    assert set(PORTS) == set(pic["ports"]), sorted(set(PORTS) ^ set(pic["ports"]))
    for port, (x, y) in PORTS.items():
        device, pin = next(dp for dp, net in nets.items() if net == port)
        docs[f"{schem}:{port}"] = {
            "type": "port",
            "name": port,
            **({"variant": VARIANTS[port]} if port in VARIANTS else {}),
            "nature": "electric",
            "port_type": "electrical",
            "nets": {"P": port},
            "attached_port": {"component_id": f"{schem}:{device}", "port_name": pin},
            "x": x,
            "y": y,
            "transform": [1, 0, 0, 1, 0, 0],
            "irl_x": x * UM_PER_GRID,
            "irl_y": y * UM_PER_GRID,
        }

    for i, ((x, y), text) in enumerate(TEXT.items(), 1):
        docs[f"{schem}:T{i}"] = {
            "type": "text", "name": f"T{i}", "x": x, "y": y, "template": text,
        }  # fmt: skip
    return docs


if __name__ == "__main__":
    PDK.activate()
    text = json.dumps(convert(), indent=2) + "\n"
    for out in OUTPUTS:
        out.write_text(text)
        print(f"wrote {out}")
