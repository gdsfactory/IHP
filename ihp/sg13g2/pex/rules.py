"""Default gfpex parasitic-extraction rules for IHP SG13G2, computed from the vendored typical ITF.

Usage::

    import gfpex
    from ihp.sg13g2.pex import DEFAULT_PEX_RULES_CONFIG

    circuit, report = gfpex.ParasiticExtractor().extract(
        reference_circuit, layout_to_netlist, DEFAULT_PEX_RULES_CONFIG
    )

``layout_to_netlist`` is gflvs' (``ihp.sg13g2.lvs``): its MOS terminals name the contact landing layers
(``nsd_fet``, ``psd_fet``, ``poly_con``) priced here. :func:`build_pex_rules` builds the rules of any flavour from
its ITF (``ihp.sg13cmos5l.pex`` reuses it); every number is read from the ITF at import, not copied.

Provenance tags (gf180mcu/gpdk convention; a tag on a block comment applies to every number in the block):
    FOUNDRY <source>   value stated by a foundry file (here ``<flavour>_typ.itf``, StarRC ITF of IHP-Open-PDK)
    DERIVED <formula>  computed from FOUNDRY values (C = ε0·k/t aF/µm², series t/k, ...)
    ASSUMED <source>   not in the ITF: taken from the named source
    PALACE-FIT         fitted with gf-pex benchmarks/palace_benchmark.py (pending: TODO(palace))

Units (gfpex techfile): µm; sheet resistance mΩ/sq; contact/via resistance mΩ/cut; area, overlap and substrate
capacitance aF/µm²; perimeter and side-overlap aF/µm; sidewall in Magic form, ``capacitance`` aF/µm at a 1 µm
reference spacing, C = capacitance·L/(s + offset) (a parallel plate gives ε0·k·t with offset 0).

Not modelled: the MIM (the ITF has no MIM plate; cmim/rfcmim are LVS devices with their own SPICE model) and the
wells (the ITF has none; a well is a junction, the device models carry it).
"""

from __future__ import annotations

import math
from itertools import combinations
from pathlib import Path

from gfschema import (
    CapacitanceInfo,
    ComputedLayer,
    LayerGds,
    LayerInfo,
    LayerRef,
    ProcessStackInfo,
    ResistanceInfo,
    Technology,
)

from ihp.common.stack import ItfConductor, ItfDielectric, ItfStack, read_itf
from ihp.sg13g2.layer_stack import ITF
from ihp.sg13g2.tech import LAYER

__all__ = ["DEFAULT_PEX_RULES_CONFIG", "build_pex_rules"]

OHM_TO_MILLIOHM = 1e3
VACUUM_PERMITTIVITY_AF_PER_UM = 8.854  # ε0 = 8.854e-12 F/m = 8.854 aF/µm
# ASSUMED gf-pex/KPEX side halo (gf180mcuD.py:830, also the IHP KPEX tech): lateral coupling search distance
SIDE_HALO_UM = 8.0
# ASSUMED literature, Sakurai-Tamaru fringe of a wire edge over a plane: C/L = ε·1.40·(t/h)^0.222 per edge
# (gpdk.pex.rules uses the same). TODO(palace): fit fringe, sidewall and side-overlap terms
SAKURAI_FRINGE_COEFFICIENT_PER_EDGE = 1.40
SAKURAI_FRINGE_EXPONENT = 0.222
# ASSUMED SG13G2 DRM cut spacing / metal border (Cnt.b, V1.b, TV1.b, TV2.b; via KPEX's IHP tech): the ITF gives
# only the cut area. Keyed by the ITF via name.
CUT_SPACING_UM = {
    "Cont": 0.18,
    "ContIntActiv": 0.18,
    "Via1": 0.22,
    "Via2": 0.22,
    "Via3": 0.22,
    "Via4": 0.22,
    "TopVia1": 0.42,
    "TopVia2": 1.06,
}
CUT_BORDER_UM = {"TopVia1": 0.005, "TopVia2": 0.5}

# The ITF's contacts land on device layers: computed layers named like the LVS terminals' contact landing layers
# (ihp.sg13g2.lvs.rules pin(..., landing)), each with the drawn layer it derives from.
# (contact name, ITF via, landing computed layer, drawn landing layer)
DEVICE_CONTACTS = (
    ("cont_nsd_con", "ContIntActiv", "nsd_fet", "nSD"),
    ("cont_psd_con", "ContIntActiv", "psd_fet", "pSD"),
    ("cont_poly_con", "Cont", "poly_con", "GatPoly"),
)


def gds_pair(name: str) -> LayerGds | None:
    """The GDS pair of a ``LAYER`` entry, None if the PDK has none."""
    layer = getattr(LAYER, name, None)
    return (
        None
        if layer is None
        else LayerGds(layer=int(layer.layer), datatype=int(layer.datatype))
    )


def series_capacitance(stack: ItfStack, bottom: float, top: float) -> float:
    """Parallel-plate capacitance (aF/µm²) between the planes z = *bottom* and z = *top*: DERIVED
    ε0 / Σ t_i/k_i over the ITF dielectric slices between them."""
    spans = stack.z()
    t_over_k = sum(
        (min(z_top, top) - max(z_bottom, bottom)) / dielectric.er
        for name, dielectric in stack.dielectrics.items()
        for z_bottom, z_top in [spans[name]]
        if z_top > bottom and z_bottom < top
    )
    return VACUUM_PERMITTIVITY_AF_PER_UM / t_over_k


def embedding_permittivity(stack: ItfStack, conductor: str) -> float:
    """ε0·k (aF/µm) of the dielectric a conductor is embedded in: the one listed above it in the ITF."""
    index = [layer.name for layer in stack.layers].index(conductor)
    above = next(
        layer
        for layer in reversed(stack.layers[:index])
        if isinstance(layer, ItfDielectric)
    )
    return VACUUM_PERMITTIVITY_AF_PER_UM * above.er


def fringe_capacitance(permittivity: float, thickness: float, height: float) -> float:
    """DERIVED Sakurai-Tamaru fringe (aF/µm) of one edge of a wire *thickness* thick, *height* above a plane."""
    return (
        permittivity
        * SAKURAI_FRINGE_COEFFICIENT_PER_EDGE
        * (thickness / height) ** SAKURAI_FRINGE_EXPONENT
    )


def build_pex_rules(itf_path: Path | str, name: str) -> Technology:
    """The gfpex rules of an IHP flavour from its ITF (*itf_path*).

    Layers: the ITF conductors (Activ, GatPoly, metals) and vias, with their drawn/pin/text GDS pairs, plus nSD/pSD
    (the diffusion implants the device contacts land on) and NWell. Stack: the ITF z, bottom to top.
    """
    stack = read_itf(itf_path)
    spans = stack.z()
    conductors = stack.conductors
    metals = [c for c in conductors.values() if c.layer_type is None]  # bottom-up below
    metals.sort(key=lambda conductor: spans[conductor.name][0])
    vias = {via.name: via for via in stack.vias}
    # the inter-metal vias by their lower metal; Cont/ContIntActiv are the DEVICE_CONTACTS
    via_above = {
        via.from_layer: via
        for via in stack.vias
        if via.from_layer in {metal.name for metal in metals}
    }
    tech = Technology(name=name)

    # ── layers ──
    purposes = [
        (LayerInfo.PURPOSE_NWELL, "NWell", "N-well"),
        (LayerInfo.PURPOSE_DIFF, "Activ", "Active (diffusion) area"),
        (LayerInfo.PURPOSE_N_IMPLANT, "nSD", "N+ source/drain implant"),
        (LayerInfo.PURPOSE_P_IMPLANT, "pSD", "P+ source/drain implant"),
        (LayerInfo.PURPOSE_METAL, "GatPoly", "Gate poly"),
        (LayerInfo.PURPOSE_CONTACT, "Cont", "Contact to Activ / GatPoly"),
        *((LayerInfo.PURPOSE_METAL, m.name, "Metal") for m in metals),
        *(
            (LayerInfo.PURPOSE_VIA, v.name, f"Via {v.from_layer} to {v.to_layer}")
            for v in stack.vias
            if v.name not in ("Cont", "ContIntActiv")
        ),
    ]
    for purpose, layer_name, description in purposes:
        info = LayerInfo(purpose=purpose, name=layer_name, description=description)
        for field, suffix in (
            ("drawing_gds_pair", "drawing"),
            ("pin_gds_pair", "pin"),
            ("label_gds_pair", "text"),
        ):
            pair = gds_pair(f"{layer_name}{suffix}")
            if pair is not None:
                getattr(info, field).CopyFrom(pair)
        tech.layers.append(info)
    for contact_name, _, landing, drawn in DEVICE_CONTACTS:
        for computed, source in ((contact_name, "Cont"), (landing, drawn)):
            if computed not in {c.name for c in tech.computed_layers}:
                tech.computed_layers.append(
                    ComputedLayer(name=computed, layer_ref_left=LayerRef(name=source))
                )

    # ── process stack (FOUNDRY ITF z, thickness and ER) ──
    def cut(
        contact_name: str, via_name: str, below: str, above: str, z_bottom: float
    ) -> ProcessStackInfo.Contact:
        via = vias[via_name]
        return ProcessStackInfo.Contact(
            name=contact_name,
            layer_below=below,
            metal_above=above,
            thickness=spans[above][0] - z_bottom,
            width=math.sqrt(via.area),  # FOUNDRY ITF AREA (square cut)
            spacing=CUT_SPACING_UM[via_name],
            border=CUT_BORDER_UM.get(via_name, 0.0),
        )

    layers = tech.process_stack.layers
    activ = conductors["Activ"]
    activ_z = spans[activ.name][0]
    fox = next(
        d
        for d in stack.dielectrics.values()
        if spans[d.name][0] <= activ_z < spans[d.name][1]
    )
    layers.append(
        ProcessStackInfo.LayerInfo(
            name="subs",
            layer_type=ProcessStackInfo.LAYER_TYPE_SUBSTRATE,
            # ASSUMED KPEX IHP tech (gf-pex gfpexconfg/ihp_sg13g2.py): the ITF stops at the trench
            substrate_layer=ProcessStackInfo.SubstrateLayer(
                height=0.0, thickness=0.28, reference=fox.name
            ),
        )
    )
    for contact_name, via_name, landing, drawn in DEVICE_CONTACTS[:2]:
        layers.append(
            ProcessStackInfo.LayerInfo(
                name=drawn,
                layer_type=ProcessStackInfo.LAYER_TYPE_DIFFUSION,
                diffusion_layer=ProcessStackInfo.DiffusionLayer(
                    z=activ_z,
                    reference=fox.name,
                    contact_above=cut(
                        contact_name, via_name, landing, metals[0].name, activ_z
                    ),
                ),
            )
        )
    layers.append(
        ProcessStackInfo.LayerInfo(
            name=fox.name,
            layer_type=ProcessStackInfo.LAYER_TYPE_FIELD_OXIDE,
            field_oxide_layer=ProcessStackInfo.FieldOxideLayer(dielectric_k=fox.er),
        )
    )
    reference = fox.name
    for layer in reversed(stack.layers):  # bottom-up
        z_bottom, z_top = spans[layer.name]
        if isinstance(layer, ItfDielectric):
            if z_top <= spans[fox.name][1]:
                continue  # the trench and fox are below the stack's field oxide
            layers.append(
                ProcessStackInfo.LayerInfo(
                    name=layer.name,
                    layer_type=ProcessStackInfo.LAYER_TYPE_SIMPLE_DIELECTRIC,
                    simple_dielectric_layer=ProcessStackInfo.SimpleDielectricLayer(
                        dielectric_k=layer.er, reference=reference
                    ),
                )
            )
            reference = layer.name
        elif layer.name != activ.name:
            metal = ProcessStackInfo.MetalLayer(z=z_bottom, thickness=layer.thickness)
            if layer.name == "GatPoly":
                contact = DEVICE_CONTACTS[2]
                metal.contact_above.CopyFrom(
                    cut(contact[0], contact[1], contact[2], metals[0].name, z_top)
                )
            elif layer.name in via_above:
                via = via_above[layer.name]
                metal.contact_above.CopyFrom(
                    cut(via.name, via.name, layer.name, via.to_layer, z_top)
                )
            layers.append(
                ProcessStackInfo.LayerInfo(
                    name=layer.name,
                    layer_type=ProcessStackInfo.LAYER_TYPE_METAL,
                    metal_layer=metal,
                )
            )

    # ── parasitics ──
    parasitics = tech.process_parasitics
    parasitics.side_halo = SIDE_HALO_UM
    resistance = parasitics.resistance
    # FOUNDRY <flavour>_typ.itf: sheet RPSQ (Ω/sq), via RPV (Ω/cut), in mΩ
    for conductor in conductors.values():
        if conductor.rpsq is not None:
            resistance.layers.append(
                ResistanceInfo.LayerResistance(
                    layer_name=conductor.name,
                    resistance=conductor.rpsq * OHM_TO_MILLIOHM,
                )
            )
    for contact_name, via_name, landing, _ in DEVICE_CONTACTS:
        resistance.contacts.append(
            ResistanceInfo.ContactResistance(
                contact_name=contact_name,
                device_layer_name=landing,
                layer_above=metals[0].name,
                resistance=vias[via_name].rpv * OHM_TO_MILLIOHM,
            )
        )
    for via in via_above.values():
        resistance.vias.append(
            ResistanceInfo.ViaResistance(
                via_name=via.name, resistance=via.rpv * OHM_TO_MILLIOHM
            )
        )

    capacitance = parasitics.capacitance
    plates: list[ItfConductor] = [conductors["GatPoly"], *metals]
    for conductor in plates:
        z_bottom, _ = spans[conductor.name]
        permittivity = embedding_permittivity(stack, conductor.name)
        capacitance.substrates.append(
            CapacitanceInfo.SubstrateCapacitance(
                layer_name=conductor.name,
                # DERIVED ε0 / Σ t/k from the substrate (Activ bottom) up to the conductor
                area_capacitance=series_capacitance(stack, activ_z, z_bottom),
                # DERIVED Sakurai-Tamaru fringe, h = height over the substrate (TODO(palace))
                perimeter_capacitance=fringe_capacitance(
                    permittivity, conductor.thickness, z_bottom - activ_z
                ),
            )
        )
        capacitance.sidewalls.append(
            CapacitanceInfo.SidewallCapacitance(
                # DERIVED parallel plate ε0·k·t at 1 µm, k of the embedding dielectric (TODO(palace))
                layer_name=conductor.name,
                capacitance=permittivity * conductor.thickness,
                offset=0.0,
            )
        )
    for lower, upper in combinations([activ, *plates], 2):
        gap_bottom, gap_top = spans[lower.name][1], spans[upper.name][0]
        # GatPoly over Activ is the MOS gate (its model holds it; the ITF leaves a 2 nm gap)
        if gap_top <= gap_bottom or (lower, upper) == (activ, conductors["GatPoly"]):
            continue
        capacitance.overlaps.append(
            CapacitanceInfo.OverlapCapacitance(
                top_layer_name=upper.name,
                bottom_layer_name=lower.name,
                # DERIVED ε0 / Σ t/k between the two plates
                capacitance=series_capacitance(stack, gap_bottom, gap_top),
            )
        )
        for edge, plane in ((upper, lower), (lower, upper)):
            if edge is activ:
                continue
            capacitance.sideoverlaps.append(
                CapacitanceInfo.SideOverlapCapacitance(
                    in_layer_name=edge.name,
                    out_layer_name=plane.name,
                    # DERIVED Sakurai-Tamaru fringe of the edge onto the other plate (TODO(palace))
                    capacitance=fringe_capacitance(
                        embedding_permittivity(stack, edge.name),
                        edge.thickness,
                        gap_top - gap_bottom,
                    ),
                )
            )
    return tech


DEFAULT_PEX_RULES_CONFIG = build_pex_rules(ITF, "sg13g2")
