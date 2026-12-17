"""Both flavours' LayerStack and material cards against the vendored upstream files.

ITF (`parasitics/*_typ.itf`) is canonical for thickness, permittivity and
sheet resistance, the lyd25 2.5D script for z, and the gds2palace XML
(`em_stack/*.xml`) for conductivity and the EPI/substrate.
"""

from __future__ import annotations

import pytest
from pdk_schema import ScalarValue

import ihp.sg13cmos5l
import ihp.sg13g2
from ihp.common.stack import (
    ItfConductor,
    ItfDielectric,
    read_itf,
    read_lyd25,
    read_palace_xml,
)

NM = 1e-3
FLAVOURS = {
    "sg13g2": (ihp.sg13g2, "SG13G2_FEM_200um.xml"),
    "sg13cmos5l": (ihp.sg13cmos5l, "SG13CMOS5L_200um.xml"),
}


def upstream(flavour: str):
    """PDK, ITF, lyd25 and EM XML of a flavour."""
    package, xml = FLAVOURS[flavour]
    root = package.PATH.module
    itf = read_itf(root / "parasitics" / f"{flavour}_typ.itf")
    lyd25 = read_lyd25(root / "klayout" / "tech" / "d25" / f"{flavour}_beol.lyd25")
    em = read_palace_xml(root / "em_stack" / xml)
    return package.PDK, itf, lyd25, em


@pytest.fixture(params=FLAVOURS)
def flavour(request):
    return upstream(request.param)


def level_z(level) -> tuple[float, float]:
    return level.zmin, level.zmin + level.thickness


# --- parsers ---------------------------------------------------------------

ITF_SNIPPET = """\
$ comment
TECHNOLOGY = demo
DIELECTRIC air  { THICKNESS=5.0 ER=1.0 }
DIELECTRIC ox2  { THICKNESS=1.0 ER=4.1 }
CONDUCTOR  M2   { THICKNESS=0.5 WMIN=0.2 SMIN=0.21 RPSQ=0.088 }
DIELECTRIC ox1  { THICKNESS=0.9 ER=4.1 }
CONDUCTOR  M1   { THICKNESS=0.4 WMIN=0.16 SMIN=0.18 RPSQ=0.110 }
DIELECTRIC fox  { THICKNESS=0.3 ER=3.95 }
CONDUCTOR  Act  { THICKNESS=0.3 RPSQ=1 LAYER_TYPE=DIFFUSION }
DIELECTRIC sub  { THICKNESS=0.4 ER=8.85 }
VIA        V1   { FROM=M1 TO=M2 AREA=0.0361 RPV=9 }
"""


def test_read_itf(tmp_path):
    path = tmp_path / "demo.itf"
    path.write_text(ITF_SNIPPET)
    itf = read_itf(path)
    assert itf.technology == "demo"
    assert itf.conductors["M1"] == ItfConductor(
        name="M1", thickness=0.4, rpsq=0.110, wmin=0.16, smin=0.18, layer_type=None
    )
    assert itf.conductors["Act"].layer_type == "DIFFUSION"
    assert itf.dielectrics["fox"] == ItfDielectric(name="fox", thickness=0.3, er=3.95)
    (via,) = itf.vias
    assert (via.name, via.from_layer, via.to_layer, via.rpv) == ("V1", "M1", "M2", 9)
    z = itf.z()
    # The lowest conductor is the z origin; `sub` lies below it.
    assert z["Act"] == (0.0, 0.3)
    assert z["sub"] == (-0.4, 0.0)
    assert z["fox"] == (0.0, 0.3)
    assert z["M1"] == (0.3, 0.7)  # on top of fox, inside ox1
    assert z["ox1"] == (0.3, 1.2)
    assert z["M2"] == (1.2, 1.7)
    assert z["air"] == (2.2, 7.2)


def test_read_lyd25(tmp_path):
    path = tmp_path / "demo.lyd25"
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<klayout-macro><text>'
        '# z(Commented, name: "no", zstart: 9, height: 9)\n'
        "M1 = input(8, 0)\n"
        'z(M1, name:"Metal1",  zstart: 1.040, height: 0.420, color: 0x39bfff)\n'
        'z(C, name:"Cont-&gt;Activ", zstart: 0.400, height: 0.640, color: 0)\n'
        "</text></klayout-macro>\n"
    )
    assert read_lyd25(path) == {"Metal1": (1.04, 1.46), "Cont->Activ": (0.4, 1.04)}


def test_read_palace_xml(tmp_path):
    path = tmp_path / "demo.xml"
    path.write_text(
        """<Stackup>
  <Variables>
    <Variable Name="total" Value="200" />
    <Variable Name="bulk" Value="=total-19.88" />
  </Variables>
  <Materials>
    <Material Name="Metal1" Type="Conductor" Conductivity="21640000.0" />
    <Material Name="SiO2" Type="Dielectric" Permittivity="4.1" DielectricLossTangent="0.0" />
    <Material Name="EPI" Type="Semiconductor" Permittivity="11.9" Conductivity="5.0" />
    <Material Name="RSIL" Type="Resistor" Rs="7" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="SiO2" Reference="EPI" Material="SiO2" Thickness="15.7303" />
      <Dielectric Name="EPI" Reference="Substrate" Material="EPI" Thickness="3.75" />
      <Dielectric Name="Substrate" Material="EPI" Thickness="=bulk / 2 + -1" />
    </Dielectrics>
  </ELayers>
</Stackup>"""
    )
    em = read_palace_xml(path)
    metal = em.materials["Metal1"]
    assert (metal.type, metal.conductivity, metal.permittivity) == (
        "Conductor",
        21640000.0,
        None,
    )
    assert em.materials["SiO2"].loss_tangent == 0.0
    assert em.materials["EPI"].conductivity == 5.0
    assert em.materials["RSIL"].sheet_resistance == 7.0
    assert list(em.dielectrics) == ["SiO2", "EPI", "Substrate"]
    assert em.dielectrics["SiO2"].thickness == 15.7303
    assert em.dielectrics["Substrate"].thickness == pytest.approx(180.12 / 2 - 1)


# --- stack against upstream ------------------------------------------------


def test_spot_values_from_gap_analysis():
    g2 = ihp.sg13g2.PDK.layer_stack.layers
    assert (g2["metal1"].zmin, g2["metal1"].thickness) == (1.04, 0.42)
    assert (g2["topmetal2"].zmin, g2["topmetal2"].thickness) == (11.23, 3.0)
    assert (g2["active"].zmin, g2["active"].thickness) == (0.0, 0.4)
    assert (g2["poly"].zmin, g2["poly"].thickness) == (0.4, 0.16)
    assert (g2["cont"].zmin, g2["cont"].thickness) == (0.4, 0.64)
    cmos5l = ihp.sg13cmos5l.PDK.layer_stack.layers
    assert (cmos5l["topvia1"].zmin, cmos5l["topvia1"].thickness) == (4.55, 0.85)
    assert (cmos5l["topmetal1"].zmin, cmos5l["topmetal1"].thickness) == (5.40, 2.0)


def test_metals_match_itf(flavour):
    pdk, itf, _, _ = flavour
    levels = pdk.layer_stack.layers
    z = itf.z()
    metals = [n for n in itf.conductors if n.startswith(("Metal", "TopMetal"))]
    assert metals
    for name in [*metals, "GatPoly"]:
        level = levels["poly" if name == "GatPoly" else name.lower()]
        assert level.zmin == z[name][0], name
        assert level.thickness == itf.conductors[name].thickness, name


def test_vias_span_from_metal_to_metal(flavour):
    pdk, itf, lyd25, _ = flavour
    levels = pdk.layer_stack.layers
    z = itf.z()
    vias = [v for v in itf.vias if not v.name.startswith("Cont")]
    assert vias
    for via in vias:
        assert level_z(levels[via.name.lower()]) == pytest.approx(
            (z[via.from_layer][1], z[via.to_layer][0])
        )
        assert level_z(levels[via.name.lower()]) == pytest.approx(
            lyd25[via.name], abs=NM
        )
    assert level_z(levels["cont"]) == pytest.approx(lyd25["Cont->Activ"], abs=NM)


def test_itf_z_agrees_with_lyd25(flavour):
    _, itf, lyd25, _ = flavour
    z = itf.z()
    for name in itf.conductors:
        assert z[name][0] == pytest.approx(lyd25[name][0], abs=NM), name
        if name.startswith(("Metal", "TopMetal")):
            assert z[name][1] == pytest.approx(lyd25[name][1], abs=NM), name
    # Known upstream differences in height (not z start); the stack takes Activ
    # from lyd25 and GatPoly from the ITF. Fails if upstream reconciles them.
    assert itf.conductors["Activ"].thickness == 0.398
    assert lyd25["Activ"] == (0.0, 0.4)
    assert itf.conductors["GatPoly"].thickness == 0.16
    assert lyd25["GatPoly"] == (0.4, 0.54)


def test_dielectrics_have_no_gaps_or_overlaps(flavour):
    pdk, itf, _, em = flavour
    levels = pdk.layer_stack.layers
    names = sorted(
        (name for name, level in levels.items() if level.background),
        key=lambda name: levels[name].zmin,
    )
    assert names[:3] == ["substrate", "epi", "fox"]
    assert names[-2:] == ["passivation_oxide", "passivation_nitride"]
    for below, above in zip(names, names[1:], strict=False):
        assert level_z(levels[below])[1] == pytest.approx(
            levels[above].zmin, abs=1e-9
        ), above
    assert levels["epi"].thickness == em.dielectrics["EPI"].thickness
    assert levels["epi"].zmin + levels["epi"].thickness == 0
    assert levels["substrate"].thickness == em.dielectrics["Substrate"].thickness
    # ITF oxides from z=0 to the passivation nitride total the XML SiO2 block.
    oxide = levels["passivation_nitride"].zmin
    assert oxide == pytest.approx(em.dielectrics["SiO2"].thickness, abs=NM)
    assert (
        levels["passivation_nitride"].thickness == em.dielectrics["Passive"].thickness
    )
    assert levels["passivation_oxide"].thickness == pytest.approx(1.5)
    assert levels["passivation_nitride"].thickness == pytest.approx(0.4)
    top_metal = max(
        (level for level in levels.values() if not level.background),
        key=lambda level: level.zmin + level.thickness,
    )
    assert level_z(top_metal)[1] == levels["passivation_oxide"].zmin


def dielectric_permittivity(pdk, level_name: str) -> float:
    card = pdk.material_cards[pdk.layer_stack.layers[level_name].material]
    return card.rf.permittivity.eps_real.value


def test_dielectric_permittivity_from_itf(flavour):
    pdk, itf, _, em = flavour
    for name, dielectric in itf.dielectrics.items():
        if name in ("Trench", "air"):
            continue  # replaced by the XML EPI / left to the EM tool
        key = {"nitTop": "passivation_nitride"}.get(name, name.lower())
        assert dielectric_permittivity(pdk, key) == dielectric.er, name
    assert dielectric_permittivity(pdk, "passivation_oxide") == 4.1
    assert dielectric_permittivity(pdk, "fox") == 3.95
    # ITF and XML agree where both give a permittivity.
    assert itf.dielectrics["nitTop"].er == em.materials["Passive"].permittivity
    assert itf.dielectrics["ox1"].er == em.materials["SiO2"].permittivity


def test_every_material_has_a_card(flavour):
    pdk, *_ = flavour
    missing = {
        name: level.material
        for name, level in pdk.layer_stack.layers.items()
        if level.material not in pdk.material_cards
    }
    assert not missing


def test_conductivity_from_xml(flavour):
    pdk, itf, _, em = flavour
    levels = pdk.layer_stack.layers
    names = [n for n in em.materials if em.materials[n].type == "Conductor"]
    for name in names:
        key = {"Activ": "active"}.get(name, name.lower())
        card = pdk.material_cards[levels[key].material]
        assert card.rf.conductivity.value == em.materials[name].conductivity, name
    for name, key in (("EPI", "epi"), ("Substrate", "substrate")):
        card = pdk.material_cards[levels[key].material]
        assert (
            card.rf.permittivity.conductivity.value == em.materials[name].conductivity
        )
    # GatPoly: no XML material, sigma = 1 / (RPSQ * t) of the ITF.
    poly = itf.conductors["GatPoly"]
    card = pdk.material_cards[levels["poly"].material]
    assert card.rf.conductivity.value == pytest.approx(
        1 / (poly.rpsq * poly.thickness * 1e-6)
    )


@pytest.mark.parametrize(
    ("name", "ohm_sq"), [("rsil", 7), ("rppd", 260), ("rhigh", 1360)]
)
def test_resistor_sheet_resistance(flavour, name, ohm_sq):
    pdk, itf, *_ = flavour
    card = pdk.material_cards[f"{itf.technology}_{name}"]
    sheet = ScalarValue.model_validate(card.rf.info["sheet_resistance"])
    assert (sheet.value, sheet.unit) == (ohm_sq, "ohm/sq")


def test_mesh_order(flavour):
    """Lower mesh_order wins: devices over implants over dielectrics."""
    pdk, *_ = flavour
    levels = pdk.layer_stack.layers
    assert levels["active"].mesh_order < levels["pwell"].mesh_order
    assert levels["active"].mesh_order < levels["nwell"].mesh_order
    interconnect = [
        level.mesh_order
        for name, level in levels.items()
        if name.startswith(("metal", "via", "topmetal", "topvia", "cont"))
    ]
    background = [level.mesh_order for level in levels.values() if level.background]
    implants = [levels[n].mesh_order for n in ("nwell", "pwell", "nsd", "psd")]
    assert max(interconnect) < min(implants) <= max(implants) < min(background)
    assert len({level.mesh_order for level in levels.values()}) == len(levels)


def test_sg13g2_mim():
    levels = ihp.sg13g2.PDK.layer_stack.layers
    assert level_z(levels["mim_diel"]) == pytest.approx((5.58, 5.604))
    assert level_z(levels["mim"]) == pytest.approx((5.604, 5.754))
    assert level_z(levels["vmim"]) == pytest.approx((5.754, 6.43))


def test_sg13cmos5l_has_no_absent_levels():
    levels = ihp.sg13cmos5l.PDK.layer_stack.layers
    absent = {"via4", "metal5", "mim_diel", "mim", "vmim", "topvia2", "topmetal2"}
    assert not absent & levels.keys()
    assert not [n for n in ihp.sg13cmos5l.PDK.material_cards if "sg13g2" in n]


def test_waveguide_geometry_from_z():
    from ihp.sg13g2.cells.waveguides import (
        _calculate_width_from_Z0,
        _get_stack_geometry,
    )

    ihp.sg13g2.PDK.activate()
    # Metal1 top 1.46 to TopMetal2 bottom 11.23; the MIM is not counted.
    assert _get_stack_geometry("topmetal2_routing", "metal1_routing") == (
        pytest.approx(9.77),
        3.0,
    )
    # The wilkinson 70.71 ohm arm is out of the closed form's range.
    with pytest.warns(UserWarning, match=r"Z0=70.71 ohm.*'topmetal2_routing'"):
        width = _calculate_width_from_Z0(
            50 * 2**0.5, "topmetal2_routing", "topmetal1_routing"
        )
    assert width == pytest.approx(0.2)
