"""Nominal RF material cards of an IHP flavour, from its vendored upstream files.

Conductivity (metals, vias, Activ, Cont, MIM, EPI, substrate) comes from the
gds2palace EM stack (``em_stack/*.xml``); relative permittivity and sheet
resistance from the typical-corner ITF (``parasitics/*_typ.itf``), the
EPI/substrate permittivity and the poly-resistor sheet resistances from the
XML (the ITF has neither). Card keys are :func:`ihp.common.stack.material_key`.

These are effective EM model values, not bulk elemental constants or a
broadband/temperature qualification. No optical models are supplied. The
schema has no sheet-resistance field: resistor cards carry it as a
``ScalarValue`` dump (unit ``ohm/sq``) in ``card.rf.info["sheet_resistance"]``.
"""

from __future__ import annotations

from pathlib import Path

from pdk_schema import MaterialCard, Permittivity, Provenance, Regime, ScalarValue

from ihp.common.stack import material_key, read_itf, read_palace_xml

__all__ = [
    "BEOL_COMPOSITION_URL",
    "EM_REVISION",
    "IHP_REVISION",
    "PROCESS_SPEC_URL",
    "get_material_cards",
    "material_card",
]

# Upstream revisions of the vendored files (scripts/upstream_manifest.json).
IHP_REVISION = "e73adb4045731ddec21634146d536380057f6a26"
EM_REVISION = "c8abeadc6ef8e4126d82f02a6adfd58c5b893c50"
# SG13CMOS5L shares the SG13G2 FEOL and lower BEOL.
PROCESS_SPEC_URL = (
    f"https://github.com/IHP-GmbH/IHP-Open-PDK/blob/{IHP_REVISION}"
    "/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf"
)
BEOL_COMPOSITION_URL = "https://doi.org/10.1109/TCPMT.2022.3172502"

ALCU_NOTE = (
    "Film order is bottom to top. AlCu is an aluminum-copper alloy; Ti and TiN "
    "are titanium and titanium nitride. Alloy fraction and individual film "
    "thicknesses are not assigned by this card. Conductivity represents the "
    "complete stack, not bulk aluminum."
)
TUNGSTEN_NOTE = (
    "Tungsten fill with titanium/titanium-nitride liners. Conductivity is the "
    "published effective plug parameter, not bulk tungsten."
)
UNVERIFIED_NOTE = (
    "Composition has not been verified for this region. The layer-specific "
    "effective RF model is retained without assigning bulk material chemistry."
)
# XML/ITF name -> (composition, composition source URL, note).
COMPOSITIONS = {
    "SiO2": ("SiO2 (silicon dioxide)", BEOL_COMPOSITION_URL, None),
    "Substrate": ("Si (silicon substrate)", PROCESS_SPEC_URL, None),
    "EPI": ("Si (epitaxial silicon)", PROCESS_SPEC_URL, None),
    "Activ": (
        "Si (doped active silicon)",
        PROCESS_SPEC_URL,
        "Effective conductivity of the EM stack's Activ region.",
    ),
    "Passive": (
        "Si3N4 (silicon nitride)",
        BEOL_COMPOSITION_URL,
        "The 0.4 um nitride cap of the passivation; the 1.5 um oxide under it "
        "uses the SiO2 card.",
    ),
    "AIR": ("Air", None, "Idealized surrounding medium, relative permittivity 1."),
    "fox": ("SiO2 (field oxide)", None, "ITF `fox` dielectric around Activ."),
    "nitride": ("SiN (silicon nitride)", None, "ITF `nitride` film over GatPoly."),
    "GatPoly": (
        "Si (polycrystalline silicon)",
        PROCESS_SPEC_URL,
        "Conductivity is 1 / (RPSQ * THICKNESS) of the ITF GatPoly conductor.",
    ),
}


def material_card(
    name: str,
    process: str,
    source_material: str,
    data_url: str | None,
    *,
    conductivity: float | None = None,
    permittivity: float | None = None,
    sheet_resistance: float | None = None,
    composition: str | None = None,
    composition_source_url: str | None = None,
    composition_note: str | None = None,
) -> MaterialCard:
    """One RF card; physical identity kept apart from the effective model.

    Args:
        name: card key.
        process: e.g. ``"sg13g2"``.
        source_material: the material/layer name in the upstream file.
        data_url: the upstream file the values come from; None for a card
            no upstream file backs (no electrical model is then given).
        conductivity: S/m.
        permittivity: relative permittivity; with it, ``conductivity`` is the
            dielectric's conductivity.
        sheet_resistance: ohm/sq, stored in ``rf.info["sheet_resistance"]``.
        composition: physical composition, None if unverified.
        composition_source_url: where the composition is stated.
        composition_note: free-text caveat.
    """
    sigma = (
        None if conductivity is None else ScalarValue(value=conductivity, unit="S/m")
    )
    model = (
        None
        if permittivity is None
        else Permittivity(
            eps_real=ScalarValue(value=permittivity, unit=""),
            eps_imag=None,
            conductivity=sigma,
            validity=None,
            variation=None,
        )
    )
    info: dict = {"model": "constant RF effective material"}
    if sheet_resistance is not None:
        info["sheet_resistance"] = ScalarValue(
            value=sheet_resistance, unit="ohm/sq"
        ).model_dump()
    upper = process.upper()
    return MaterialCard(
        name=name,
        optical=None,
        rf=Regime(
            temperature_ref=None,
            provenance=Provenance(
                source="literature" if data_url else "gdsfactory",
                label=(
                    f"IHP {upper} upstream stack ({Path(data_url).name})"
                    if data_url
                    else f"IHP {upper} placeholder (no upstream source)"
                ),
                maturity=None,
                citations=[],
                comment=(
                    "Nominal effective EM parameters read from the vendored "
                    "upstream file. The source assumes constant values and zero "
                    "dielectric loss tangent; it does not specify temperature "
                    "or a validity band."
                    if data_url
                    else "Material name only; no upstream electrical data."
                ),
                url=(
                    f"https://github.com/IHP-GmbH/IHP-Open-PDK/tree/{IHP_REVISION}"
                    f"/ihp-{process}"
                ),
                data_url=data_url,
                info={
                    "ihp_revision": IHP_REVISION,
                    "em_revision": EM_REVISION,
                    "source_material": source_material,
                    "process_spec_url": PROCESS_SPEC_URL,
                },
            ),
            permittivity=model,
            conductivity=sigma if model is None else None,
            permeability=None,
            perturbations=[],
            info=info,
        ),
        info={
            "process": upper,
            "source_material": source_material,
            "display_name": (
                f"{composition} ({upper} {source_material}; effective RF model)"
                if composition is not None
                else f"{upper} {source_material} (composition unverified)"
            ),
            "composition": composition,
            "composition_source_url": composition_source_url,
            "composition_note": composition_note,
        },
    )


def get_material_cards(
    process: str, itf_path: Path, em_path: Path
) -> dict[str, MaterialCard]:
    """Every card the flavour's LayerStack uses, plus air and the resistor sheets."""
    itf = read_itf(itf_path)
    em = read_palace_xml(em_path)
    itf_url = (
        f"https://github.com/IHP-GmbH/IHP-Open-PDK/blob/{IHP_REVISION}"
        f"/ihp-{process}/libs.tech/parasitics/itf/{Path(itf_path).name}"
    )
    em_url = (
        f"https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/{EM_REVISION}"
        f"/XML_stackup/latest/IHP/{Path(em_path).name}"
    )
    # Permittivity: the ITF where it has the dielectric (ox*, nitTop).
    itf_er = {
        "SiO2": itf.dielectrics["ox1"].er,
        "Passive": itf.dielectrics["nitTop"].er,
    }
    cards: dict[str, MaterialCard] = {}

    def add(source: str, data_url: str, **values) -> None:
        name = material_key(process, source)
        if source.startswith(("Metal", "TopMetal")):
            composition = ("Ti/TiN/AlCu/Ti/TiN", BEOL_COMPOSITION_URL, ALCU_NOTE)
        elif source.startswith(("Via", "TopVia")):
            composition = ("W with Ti/TiN liners", BEOL_COMPOSITION_URL, TUNGSTEN_NOTE)
        else:
            composition = COMPOSITIONS.get(source, (None, None, UNVERIFIED_NOTE))
        cards[name] = material_card(
            name,
            process,
            source,
            data_url,
            composition=composition[0],
            composition_source_url=composition[1],
            composition_note=composition[2],
            **values,
        )

    for m in em.materials.values():
        if m.type == "Resistor":
            add(m.name, em_url, sheet_resistance=m.sheet_resistance)
        elif m.type == "Conductor":
            add(m.name, em_url, conductivity=m.conductivity)
        else:
            add(
                m.name,
                itf_url if m.name in itf_er else em_url,
                conductivity=m.conductivity or 0.0,
                permittivity=itf_er.get(m.name, m.permittivity),
            )
    for name in ("fox", "nitride"):
        add(name, itf_url, conductivity=0.0, permittivity=itf.dielectrics[name].er)
    poly = itf.conductors["GatPoly"]
    add("GatPoly", itf_url, conductivity=1 / (poly.rpsq * poly.thickness * 1e-6))
    # HeatTrans/HeatRes: no upstream file gives their material or a model.
    cards["tin"] = material_card(
        "tin",
        process,
        "HeatTrans/HeatRes",
        None,
        composition="TiN (titanium nitride)",
        composition_note=(
            "Carried over from the previous stack; no vendored upstream file "
            "states the heater material or an electrical model, so none is set."
        ),
    )
    return cards
