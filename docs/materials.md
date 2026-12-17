# RF material cards

`ihp.PDK.material_cards` (also exported as `ihp.MATERIAL_CARDS`) contains
`pdk_schema.MaterialCard` objects for SG13G2 RF simulation, one for every
layer-stack material. Known materials
appear in the card name and layer-stack key: `alcu_sg13g2_metal1`,
`tungsten_sg13g2_via1`, `silicon_sg13g2_epi`, and
`si3n4_sg13g2_passivation`, for example. `card.info` provides a readable
`display_name`, the physical `composition`, its `composition_source_url`, and
any `composition_note`.

The SG13G2 layer suffix distinguishes effective electrical models: Metal1
and TopMetal2 have the same constituent materials but different conductivities.
Consumers must resolve each key through the PDK cards; a generic bulk material
would discard these process-specific values. The schema requires `card.name`
to match its registry key.

Physical compositions come from the standard BEOL description in Section II of
the [IHP-authored SG13G2 paper](https://doi.org/10.1109/TCPMT.2022.3172502),
before its MEMS-specific process modifications:

| Regions | Physical composition |
| --- | --- |
| Metal1–5, TopMetal1–2 | Ti/TiN/AlCu/Ti/TiN, bottom to top; aluminum-copper alloy with titanium/titanium-nitride films |
| Via1–4, TopVia1–2 | Tungsten (W) with Ti/TiN liners |
| Interlayer oxide | Silicon dioxide (SiO₂), with region-specific deposition recipes |
| Passivation | 1.5 µm SiO₂ under a 0.4 µm silicon-nitride (Si₃N₄) cap |

The exact SG13G2 compositions of `Cont`, `Vmim`, and the MIM top electrode
have **not been verified in the cited sources**. Only those conductor cards
retain opaque `sg13g2_*` names, with `composition=None` and an explicit
“composition unverified” display name. This is not a claim that IHP withholds
their compositions. Intermetal-via chemistry is not automatically assigned to
FEOL contacts or MIM-specific structures.

Values are read at import from the vendored upstream files of each flavour
(`ihp/<flavour>/em_stack/*.xml`, the
[gds2palace EM stack](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/c8abeadc6ef8e4126d82f02a6adfd58c5b893c50/XML_stackup/latest/IHP),
for conductivity, and `ihp/<flavour>/parasitics/*_typ.itf`, the
[IHP-Open-PDK](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26)
ITF, for permittivity and sheet resistance). `ihp.sg13cmos5l.PDK.material_cards`
holds the same cards for SG13CMOS5L under `*_sg13cmos5l_*` keys. Each card's
`rf.provenance.data_url` is the upstream file it comes from.

| Material | Conductivity (S/m) |
| --- | ---: |
| Metal1 | 21,640,000 |
| Metal2–5 | 23,190,000 |
| TopMetal1 | 27,800,000 |
| TopMetal2 | 30,300,000 |
| Contact | 2,390,000 |
| Via1–4 | 1,660,000 |
| TopVia1 / Vmim | 2,191,000 |
| TopVia2 | 3,143,000 |
| MIM electrode | 500,000 |
| Activ | 357,141 |
| GatPoly (`polysilicon_*_gatpoly`, ITF 7 Ω/□ at 0.16 µm) | 892,857 |

Metal conductivities agree, within published rounding, with `1 / (R_sheet * t)`
from the nominal sheet resistances and thicknesses in §§2.13 and 2.16 of the
[SG13G2 process specification](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf).
Via/contact numbers are effective EM parameters, not bulk tungsten constants.

| Dielectric card | εr | Source |
| --- | ---: | --- |
| `sio2` (ILD, passivation oxide, MIM dielectric) | 4.1 | ITF `ox*`, `dummyOx` |
| `sio2_*_fox` (field oxide) | 3.95 | ITF `fox` |
| `si3n4_*_nitride` (nitride over GatPoly; SalBlock/EXTBlock) | 6.5 | ITF `nitride` |
| `si3n4_*_passivation` (0.4 µm cap) | 6.6 | ITF `nitTop` (= XML `Passive`) |
| `silicon_*_epi` (σ 5 S/m) / `silicon` substrate (σ 2 S/m) | 11.9 | XML `EPI` / `Substrate` |
| `air` | 1.0 | XML `AIR` |

The substrate conductivity corresponds to the specified 50 ohm cm resistivity.
The MIM dielectric uses `sio2` over 24.3 nm, as the EM XML does; that gives
the specified 1.5 fF/µm².

The schema has no sheet-resistance field. The poly-resistor cards
`<flavour>_rsil` (7 Ω/□), `<flavour>_rppd` (260 Ω/□) and `<flavour>_rhigh`
(1360 Ω/□), from the XML, carry it as a `ScalarValue` dump with unit `ohm/sq`
in `card.rf.info["sheet_resistance"]`.

The `tin` card of the HeatTrans/HeatRes levels names a material only: no
vendored upstream file states their material or an electrical model.

These are constant, nominal RF models. The source assumes zero dielectric loss
tangent and supplies no frequency validity band or temperature dependence.
They are not optical models or a foundry qualification of broadband accuracy.
Do not substitute the bulk substrate card for doped device regions.
