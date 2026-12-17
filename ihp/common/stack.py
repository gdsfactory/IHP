"""Layer stack of an IHP flavour from its vendored upstream files.

Three upstream sources, each canonical for part of the stack:

- the StarRC ITF (``parasitics/<flavour>_typ.itf``): thickness, permittivity,
  sheet resistance and via resistance (also the PEX source);
- the KLayout 2.5D script (``klayout/tech/d25/<flavour>_beol.lyd25``): z of
  every drawn level, and of the MIM, which the ITF does not model;
- the gds2palace EM stack (``em_stack/*.xml``): conductivity of metals and
  vias, and the EPI/substrate below the ITF stack.

:func:`build_layer_stack` assembles the gdsfactory ``LayerStack`` of a flavour
from these; :func:`material_key` names the material card of every level.
"""

from __future__ import annotations

import ast
import operator
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gdsfactory.technology import LayerLevel, LayerStack

__all__ = [
    "ItfConductor",
    "ItfDielectric",
    "ItfStack",
    "ItfVia",
    "PalaceDielectric",
    "PalaceMaterial",
    "PalaceStack",
    "build_layer_stack",
    "material_key",
    "read_itf",
    "read_lyd25",
    "read_palace_xml",
    "xml_value",
]

# ---------------------------------------------------------------------------
# ITF


@dataclass(frozen=True)
class ItfConductor:
    """ITF ``CONDUCTOR``: thickness in um, sheet resistance in ohm/sq."""

    name: str
    thickness: float
    rpsq: float | None
    wmin: float | None
    smin: float | None
    layer_type: str | None


@dataclass(frozen=True)
class ItfDielectric:
    """ITF ``DIELECTRIC``: thickness in um, relative permittivity."""

    name: str
    thickness: float
    er: float


@dataclass(frozen=True)
class ItfVia:
    """ITF ``VIA`` between two conductors: area in um^2, ohm per via."""

    name: str
    from_layer: str
    to_layer: str
    area: float | None
    rpv: float | None


@dataclass(frozen=True)
class ItfStack:
    """An ITF file: ``layers`` top to bottom, as listed."""

    technology: str
    layers: tuple[ItfConductor | ItfDielectric, ...]
    vias: tuple[ItfVia, ...]

    @property
    def conductors(self) -> dict[str, ItfConductor]:
        return {x.name: x for x in self.layers if isinstance(x, ItfConductor)}

    @property
    def dielectrics(self) -> dict[str, ItfDielectric]:
        return {x.name: x for x in self.layers if isinstance(x, ItfDielectric)}

    def z(self) -> dict[str, tuple[float, float]]:
        """(zmin, zmax) in um of every conductor and dielectric.

        ITF semantics: dielectrics stack bottom to top; a conductor sits on
        the top of the dielectric listed below it and is embedded in the one
        above. z = 0 is the bottom of the lowest conductor (Activ), as in the
        lyd25 and the EM XML; dielectrics under it get negative z.
        """
        z = 0.0
        spans: dict[str, tuple[float, float]] = {}
        for layer in reversed(self.layers):
            top = z + layer.thickness
            spans[layer.name] = (z, top)
            if isinstance(layer, ItfDielectric):
                z = top
        origin = min(spans[name][0] for name in self.conductors)
        return {
            name: (round(zmin - origin, 6), round(zmax - origin, 6))
            for name, (zmin, zmax) in spans.items()
        }


def read_itf(path: Path | str) -> ItfStack:
    """Parse the ``TECHNOLOGY``, ``DIELECTRIC``, ``CONDUCTOR`` and ``VIA`` statements."""
    text = re.sub(r"\$.*", "", Path(path).read_text())  # `$` starts a comment
    technology = re.search(r"TECHNOLOGY\s*=\s*(\S+)", text)
    layers: list[ItfConductor | ItfDielectric] = []
    vias = []
    for kind, name, body in re.findall(
        r"\b(DIELECTRIC|CONDUCTOR|VIA)\s+(\S+)\s*\{([^}]*)\}", text
    ):
        p = dict(re.findall(r"(\w+)\s*=\s*(\S+)", body))

        def number(key: str, p: dict[str, str] = p) -> float | None:
            return float(p[key]) if key in p else None

        if kind == "DIELECTRIC":
            layers.append(ItfDielectric(name, float(p["THICKNESS"]), float(p["ER"])))
        elif kind == "CONDUCTOR":
            layers.append(
                ItfConductor(
                    name,
                    float(p["THICKNESS"]),
                    number("RPSQ"),
                    number("WMIN"),
                    number("SMIN"),
                    p.get("LAYER_TYPE"),
                )
            )
        else:
            vias.append(ItfVia(name, p["FROM"], p["TO"], number("AREA"), number("RPV")))
    return ItfStack(
        technology.group(1) if technology else "", tuple(layers), tuple(vias)
    )


# ---------------------------------------------------------------------------
# lyd25


def read_lyd25(path: Path | str) -> dict[str, tuple[float, float]]:
    """(zstart, zstart + height) in um of every ``z(...)`` statement, by its ``name:``."""
    text = ET.parse(path).getroot().findtext("text") or ""
    text = re.sub(r"#.*", "", text)
    return {
        name: (float(zstart), round(float(zstart) + float(height), 6))
        for name, zstart, height in re.findall(
            r'z\(\s*\w+\s*,\s*name:\s*"([^"]+)"\s*,\s*zstart:\s*([-\d.]+)\s*,'
            r"\s*height:\s*([-\d.]+)",
            text,
        )
    }


# ---------------------------------------------------------------------------
# gds2palace XML


@dataclass(frozen=True)
class PalaceMaterial:
    """A ``<Material>``: conductivity in S/m, sheet resistance (``Rs``) in ohm/sq."""

    name: str
    type: str
    conductivity: float | None
    permittivity: float | None
    loss_tangent: float | None
    sheet_resistance: float | None


@dataclass(frozen=True)
class PalaceDielectric:
    """A ``<Dielectric>`` slab, thickness in um."""

    name: str
    material: str
    thickness: float


@dataclass(frozen=True)
class PalaceStack:
    """Materials and the dielectric slabs (top to bottom, as listed) of an EM XML."""

    materials: dict[str, PalaceMaterial]
    dielectrics: dict[str, PalaceDielectric]


BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def xml_value(text: str, variables: dict[str, float]) -> float:
    """A number, or a ``=`` arithmetic expression over ``variables``."""
    if not text.startswith("="):
        return float(text)

    def evaluate(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return float(node.value)
        if isinstance(node, ast.Name):
            return variables[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -evaluate(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPERATORS:
            return BINARY_OPERATORS[type(node.op)](
                evaluate(node.left), evaluate(node.right)
            )
        raise ValueError(f"unsupported expression {text!r}")

    return evaluate(ast.parse(text[1:], mode="eval").body)


def read_palace_xml(path: Path | str) -> PalaceStack:
    """Parse the materials and dielectric slabs of a gds2palace stackup XML."""
    root = ET.parse(path).getroot()
    variables: dict[str, float] = {}
    for variable in root.iter("Variable"):
        variables[variable.get("Name", "")] = xml_value(
            variable.get("Value", ""), variables
        )

    def number(element: ET.Element, key: str) -> float | None:
        value = element.get(key)
        return None if value is None else xml_value(value, variables)

    materials = {
        m.get("Name", ""): PalaceMaterial(
            name=m.get("Name", ""),
            type=m.get("Type", ""),
            conductivity=number(m, "Conductivity"),
            permittivity=number(m, "Permittivity"),
            loss_tangent=number(m, "DielectricLossTangent"),
            sheet_resistance=number(m, "Rs"),
        )
        for m in root.iter("Material")
    }
    dielectrics = {
        d.get("Name", ""): PalaceDielectric(
            name=d.get("Name", ""),
            material=d.get("Material", ""),
            thickness=xml_value(d.get("Thickness", ""), variables),
        )
        for d in root.iter("Dielectric")
    }
    return PalaceStack(materials=materials, dielectrics=dielectrics)


# ---------------------------------------------------------------------------
# LayerStack


def material_key(process: str, source: str) -> str:
    """Material card key of an ITF/XML layer or material name of ``process``."""
    name = source.lower()
    if name.startswith(("metal", "topmetal")):
        return f"alcu_{process}_{name}"
    if name.startswith(("via", "topvia")):
        return f"tungsten_{process}_{name}"
    if name.startswith("ox") or name in ("dummyox", "sio2"):
        return "sio2"
    return {
        "air": "air",
        "substrate": "silicon",
        "epi": f"silicon_{process}_epi",
        "activ": f"silicon_{process}_activ",
        "gatpoly": f"polysilicon_{process}_gatpoly",
        "fox": f"sio2_{process}_fox",
        "nitride": f"si3n4_{process}_nitride",
        "nittop": f"si3n4_{process}_passivation",
        "passive": f"si3n4_{process}_passivation",
        "tin": "tin",
    }.get(name, f"{process}_{name}")  # cont, vmim, mim, rsil, rppd, rhigh


# ITF dielectrics not in the EM stack: `Trench` lies under Activ, where the
# XML EPI is; `air` is the EM tool's background.
ITF_DIELECTRICS_SKIPPED = ("Trench", "air")


def build_layer_stack(
    layer_map: Any, process: str, itf: ItfStack, lyd25: dict, em: PalaceStack
) -> LayerStack:
    """Return the LayerStack of a flavour from its ITF, lyd25 and EM XML.

    Drawn levels extrude their mask layer. Dielectric levels are
    ``background`` levels on ``layer_map.WAFER``: gdsfactory extrudes them
    across the component bounding box, gplugins' meshwell over the padded
    ``WAFER`` layer. So ``Component.to_3d()`` shows the dielectric block
    unless layer ``WAFER`` (999/0) is excluded. The passivation levels set
    ``background_exclude_layers`` to the pad openings (``Passiv``); gplugins'
    meshwell ignores that field, so its meshes fill the openings.

    Key order: dielectrics bottom to top, then the drawn levels bottom to
    top. ``mesh_order`` (lower wins where levels overlap): drawn devices and
    interconnect first, then wells and implants, then the dielectrics.

    Args:
        layer_map: the flavour's LayerMap (``<Name>drawing`` layers and WAFER).
        process: card-key prefix, e.g. ``"sg13g2"``.
        itf: typical-corner ITF.
        lyd25: the 2.5D script's z table (:func:`read_lyd25`).
        em: the gds2palace EM stack.
    """
    z = itf.z()

    def level(layer: Any, zmin: float, zmax: float, source: str, kind: str, **kw):
        return LayerLevel(
            layer=layer,
            zmin=round(zmin, 6),
            thickness=round(zmax - zmin, 6),
            material=material_key(process, source),
            info={"layer_type": kind},
            **kw,
        )

    def drawn(name: str) -> Any:
        return getattr(layer_map, f"{name}drawing")

    # FEOL. Activ height from lyd25 (0.40; the ITF says 0.398), GatPoly from
    # the ITF (0.16; lyd25 draws 0.14). Implant and marker levels have no
    # upstream z and keep their previous thicknesses on the silicon surface.
    active_top = lyd25["Activ"][1]
    poly_bottom, poly_top = z["GatPoly"]
    feol = {
        "pwell": level(drawn("PWell"), -1.32, 0.18, "EPI", "semiconductor"),
        "nwell": level(drawn("NWell"), -1.30, 0.20, "EPI", "semiconductor"),
        "active": level(drawn("Activ"), 0.0, active_top, "Activ", "conductor"),
        "nsd": level(drawn("nSD"), 0.0, 0.2, "Activ", "semiconductor"),
        "psd": level(drawn("pSD"), 0.0, 0.199, "Activ", "semiconductor"),
        "salblock": level(
            drawn("SalBlock"), active_top, active_top + 0.02, "nitride", "dielectric"
        ),
        "thickgateox": level(
            drawn("ThickGateOx"), active_top, active_top + 0.0073, "SiO2", "dielectric"
        ),
        "poly": level(drawn("GatPoly"), poly_bottom, poly_top, "GatPoly", "conductor"),
        "polyres": level(
            drawn("PolyRes"), poly_bottom, poly_top, "GatPoly", "conductor"
        ),
        "extblock": level(
            drawn("EXTBlock"), poly_top, poly_top + 0.02, "nitride", "dielectric"
        ),
        "emwind": level(
            drawn("EmWind"), poly_top, poly_top + 0.03, "GatPoly", "conductor"
        ),
        "emwihv": level(
            drawn("EmWiHV"), poly_top, poly_top + 0.03, "GatPoly", "conductor"
        ),
        "heattrans": level(
            drawn("HeatTrans"), poly_top, poly_top + 0.05, "TiN", "conductor"
        ),
        "heatres": level(
            drawn("HeatRes"), poly_top, poly_top + 0.05, "TiN", "conductor"
        ),
        "cont": level(drawn("Cont"), active_top, z["Metal1"][0], "Cont", "via"),
    }

    # MIM (lyd25 only): the top plate over a dielectric on the metal below it.
    # The EM XML models that dielectric as its SiO2 (4.1 x 24.3 nm gives the
    # specified 1.5 fF/um^2).
    mim = {}
    if "MIM" in lyd25:
        mim_bottom, mim_top = lyd25["MIM"]
        plate = max(z[n][1] for n in itf.conductors if z[n][1] <= mim_bottom)
        mim = {
            "mim_diel": level(drawn("MIM"), plate, mim_bottom, "SiO2", "dielectric"),
            "mim": level(drawn("MIM"), mim_bottom, mim_top, "MIM", "conductor"),
            "vmim": level(drawn("Vmim"), *lyd25["Vmim"], "Vmim", "via"),
        }

    # BEOL: metals at their ITF z, each via from its FROM top to its TO
    # bottom, the MIM right after the metal it sits on.
    beol = {}
    vias = {v.to_layer: v for v in itf.vias if not v.name.startswith("Cont")}
    for name in reversed(list(itf.conductors)):
        if not name.startswith(("Metal", "TopMetal")):
            continue
        if via := vias.get(name):
            beol[via.name.lower()] = level(
                drawn(via.name), z[via.from_layer][1], z[name][0], via.name, "via"
            )
        beol[name.lower()] = level(drawn(name), *z[name], name, "conductor")
        if mim and z[name][1] == mim["mim_diel"].zmin:
            beol |= mim

    # Dielectrics: XML substrate and EPI under z = 0, then the ITF dielectrics.
    # The top oxide is split at the top metal's top: above it lies the
    # passivation oxide, under the ITF's passivation nitride (nitTop).
    def background(zmin: float, zmax: float, source: str, **kw) -> LayerLevel:
        return level(
            layer_map.WAFER, zmin, zmax, source, "dielectric", background=True, **kw
        )

    epi = em.dielectrics["EPI"].thickness
    substrate = em.dielectrics["Substrate"].thickness
    dielectrics = {
        "substrate": background(-epi - substrate, -epi, "Substrate"),
        "epi": background(-epi, 0.0, "EPI"),
    }
    metal_top = max(x.zmin + x.thickness for x in beol.values())
    opening = {"background_exclude_layers": (drawn("Passiv"),)}
    passivation = {}
    for name in reversed(list(itf.dielectrics)):
        if name in ITF_DIELECTRICS_SKIPPED:
            continue
        zmin, zmax = z[name]
        if name == "nitTop":
            passivation["passivation_nitride"] = background(zmin, zmax, name, **opening)
        elif zmin < metal_top < zmax:
            dielectrics[name.lower()] = background(zmin, metal_top, name)
            passivation["passivation_oxide"] = background(
                metal_top, zmax, name, **opening
            )
        else:
            dielectrics[name.lower()] = background(zmin, zmax, name)

    dielectrics |= passivation
    implants = ("nwell", "pwell", "nsd", "psd")
    devices = [n for n in feol | beol if n not in implants]
    ranked = [*devices, *implants, *dielectrics]
    levels = {**dielectrics, **feol, **beol}
    return LayerStack(
        layers={
            name: level.model_copy(update={"mesh_order": ranked.index(name) + 1})
            for name, level in levels.items()
        }
    )
