"""Nets of a layout for the EM tools: gflvs' extraction, per net and conducting layer, in µm.

Example::

    import ihp.sg13g2
    from tools.common.nets import extract_nets

    ihp.sg13g2.PDK.activate()
    nets = extract_nets(ihp.sg13g2.cells.inductor2(), "sg13g2")
    nets.nets  # {"P2": {"TopMetal2drawing": [Polygon, ...]}}
    nets.terminals  # {"P1": Terminal(net="P2", layer="TopMetal2drawing", position=(-2.05, -1.0)), ...}
"""

from __future__ import annotations

import importlib
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import gdsfactory as gf
import gflvs
import shapely
from shapely.geometry import Point, Polygon

__all__ = [
    "Nets",
    "Terminal",
    "drawing_layer",
    "extract_nets",
    "flavour_package",
    "layer_name",
]

# a port this close (µm) to a net's polygons lands on it: ports sit on polygon edges
PORT_TOLERANCE_UM = 1e-3
# half width (µm) of the pin box drawn under each port: gflvs keeps only nets that reach a pin or a device
PIN_HALF_WIDTH_UM = 5e-3


@dataclass(frozen=True)
class Terminal:
    """Where a port lands: its net, the drawing layer it is on, and its centre in µm."""

    net: str
    layer: str
    position: tuple[float, float]


@dataclass(frozen=True)
class Nets:
    """Net name -> drawing layer name -> polygons in µm, and port name -> :class:`Terminal`."""

    nets: dict[str, dict[str, list[Polygon]]]
    terminals: dict[str, Terminal]


def flavour_package(flavour: str) -> ModuleType:
    """The PDK package ``ihp.<flavour>`` (``"sg13g2"`` or ``"sg13cmos5l"``)."""
    return importlib.import_module(f"ihp.{flavour}")


def layer_name(layer_info, flavour: str) -> str:
    """The ``ihp.<flavour>.LAYER`` name of *layer_info* (a port's ``layer_info``).

    Raises:
        ValueError: *layer_info* is not in ``ihp.<flavour>.LAYER``.
    """
    key = (layer_info.layer, layer_info.datatype)
    name = next(
        (
            x.name
            for x in flavour_package(flavour).LAYER
            if (int(x.layer), int(x.datatype)) == key
        ),
        None,
    )
    if name is None:
        raise ValueError(f"layer {key} is not in ihp.{flavour}.LAYER")
    return name


def drawing_layer(layer_info, flavour: str) -> str:
    """The drawing layer a port on *layer_info* lands on: ``Metal1pin`` -> ``Metal1drawing``."""
    name = layer_name(layer_info, flavour)
    return name.removesuffix("pin") + "drawing" if name.endswith("pin") else name


def extract_nets(component: gf.Component, flavour: str) -> Nets:
    """The nets of *component* under the gflvs rules of *flavour* (``"sg13g2"`` or ``"sg13cmos5l"``).

    The component is flattened (gflvs then traces every polygon, also those of device and via cells) and each port
    on a pin layer gets a small pin box and a label there, so the nets the ports reach carry their names (other
    nets keep gflvs' numbering); a net that reaches no port and no device is not extracted.
    It runs ``ihp.<flavour>.lvs.PIN_NAMED_LVS_CONFIG`` (the opt-in pin-named nets, hence the labels). The layers
    are the traced drawing layers of ``ihp.<flavour>.lvs.LAYER_CONNECTIVITY`` (metals, vias, Cont, GatPoly): Activ
    is not traced, so a port on it (isolbox) lands on no net and has no terminal.

    *flavour*'s PDK must be the active one, the one *component* was built under: activating the other flavour
    clears gdsfactory's cell cache, so this never switches it.

    Raises:
        ValueError: *flavour*'s PDK is not the active PDK.
    """
    package = flavour_package(flavour)
    active = gf.get_active_pdk().name
    if active != package.PDK.name:
        raise ValueError(
            f"extract_nets({flavour!r}) needs {package.PDK.name} active, not {active}: "
            f"call ihp.{flavour}.PDK.activate() before building the component"
        )
    lvs = importlib.import_module(f"ihp.{flavour}.lvs")
    name_by_key = {
        (int(layer.layer), int(layer.datatype)): layer.name for layer in package.LAYER
    }

    flat = gf.Component()
    reference = flat.add_ref(component)
    flat.add_ports(reference.ports)
    flat.flatten()
    for port in flat.ports:
        if layer_name(port.layer_info, flavour).endswith("pin"):
            x, y = port.center
            h = PIN_HALF_WIDTH_UM
            flat.add_polygon(
                [(x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h)],
                layer=port.layer,
            )
    with tempfile.TemporaryDirectory() as directory:
        library = lvs.label_ports(
            gflvs.layout_component_to_gdstk_library(flat, Path(directory)), flat
        )
        _, layout_to_netlist, _ = gflvs.layout_to_netlist(
            library, replace(lvs.PIN_NAMED_LVS_CONFIG, topcell=flat.name)
        )

    prefix = f"{flat.name}/"
    nets: dict[str, dict[str, list[Polygon]]] = {}
    geometry_by_layer: dict[str, dict[str, Any]] = {}
    for key in lvs.LAYER_CONNECTIVITY:
        layer = name_by_key[key]
        net_geometry = gflvs.layout_to_netlist_net_polygons(
            layout_to_netlist, layer=key
        )
        for net, geometry in net_geometry.items():
            if geometry.is_empty:
                continue
            net = net.removeprefix(prefix)
            geometry_by_layer.setdefault(layer, {})[net] = geometry
            nets.setdefault(net, {})[layer] = [
                part
                for part in shapely.get_parts(geometry)
                if isinstance(part, Polygon)
            ]

    terminals = {}
    for port in flat.ports:
        layer = drawing_layer(port.layer_info, flavour)
        center = Point(port.center)
        net = next(
            (
                net
                for net, geometry in geometry_by_layer.get(layer, {}).items()
                if geometry.distance(center) <= PORT_TOLERANCE_UM
            ),
            None,
        )
        if net is not None:
            terminals[port.name] = Terminal(net, layer, tuple(port.center))
    return Nets(nets, terminals)
