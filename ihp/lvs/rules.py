"""gflvs LVS rules for the IHP SG13G2 PDK.

Usage::

    import gflvs
    from ihp.lvs.rules import DEFAULT_LVS_CONFIG

    ok, extracted, l2n, report = gflvs.lvs(
        netlist, lib, DEFAULT_LVS_CONFIG, topcell=component.name
    )

An empty topcell picks gdsfactory's ``$$$CONTEXT_INFO$$$`` cell (doplaydo/gflvs#137), so pass it.

Flip the flags below and call ``build_lvs_config()`` for a variant config.

Targets the gflvs ``dev`` API (``gflvs.gflvs_refactor``: ``LvsConfig``, ``NetlistTracerConfig``,
``ElectricalDeviceExtractionConfig``) with templates built from ``gflvs.gflvs_schema`` protos.

gflvs extracts a device only from the polygons a cell draws itself (``depth=0``), so every device
PCell matched here must be flat.
"""

from __future__ import annotations

import operator
from collections.abc import Callable, Iterable
from functools import reduce
from typing import Any, cast

import gdstk
from gflvs import (
    LVS_EQUIVALENT_TERMINALS_PROPERTY,
    ElectricalDeviceExtractionConfig,
    LvsConfig,
    NetlistTracerConfig,
    WaveguideDeviceExtractionConfig,
    as_computed_layer,
    bjt,
    capacitor,
    device_template,
    device_with_body,
    diode,
    electrical_pin,
    grow,
    layer,
    layer_connectivity,
    mom_capacitor,
    mosfet,
    on_routing_layer,
    parameter,
    resistor,
    template_layers,
)
from gflvs.gflvs_schema import (
    ComputedLayer,
    DeviceParameterTemplate,
    DeviceTemplate,
    LayerRef,
    LvsRunMode,
)

from ihp import connectivity as pdk_connectivity
from ihp.cells import inductor2
from ihp.tech import LAYER

# ── Flags ───────────────────────────────────────────────────────────
ENABLE_ELECTRICAL_TRACING = (
    True  # trace metal/via nets; False → tracer galvanic layers empty
)
ENABLE_DEVICE_EXTRACTION = True  # use DEVICE_TEMPLATES; False → connectivity-only LVS
ENABLE_MOSFET_TEMPLATES = True  # False → drop nmos/pmos(_hv)
ENABLE_RF_MOSFET_TEMPLATES = (
    False  # True → add rfnmos/rfpmos(_hv); they then double-match MOS (no RF layer)
)
ENABLE_BJT_TEMPLATES = True  # False → drop npn13G2/L/V and pnpMPA
ENABLE_RESISTOR_TEMPLATES = True  # False → drop rsil/rppd/rhigh
ENABLE_CAPACITOR_TEMPLATES = True  # False → drop cmim/rfcmim/cmom
ENABLE_VARACTOR_TEMPLATES = True  # False → drop svaricap
ENABLE_ESD_TEMPLATES = True  # False → drop esd_nmos
ENABLE_INDUCTOR_TEMPLATES = True  # False → drop inductor2/inductor3
ENABLE_PAD_TEMPLATES = True  # False → drop bondpad
ENABLE_DIODE_TEMPLATES = True  # False → drop dantenna/dpantenna
ENABLE_PARAMETER_CHECK = (
    True  # False → every template blackboxed (topology only, e.g. the bandpass demo)
)
HIERARCHICAL_RUN = False  # True → LVS_RUN_MODE_HIERARCHICAL, else FLAT
VERBOSE = False  # True → LvsConfig.verbose=1
PARAMETER_RELATIVE_TOLERANCE = 1e-3  # relative tolerance for parameter comparison

# ── Helpers ─────────────────────────────────────────────────────────
LayerKey = tuple[int, int]
# an extractor may also take `geometry_by_layer`: the cell's polygons by layer (gflvs passes it by keyword)
Extractor = Callable[..., float]


# ── Layers ──────────────────────────────────────────────────────────
# NB: python precedence is `-` before `&` before `|`; the LEFTMOST operand is the terminal's net layer.
Activ, GatPoly, Cont = (
    layer(LAYER.Activdrawing),
    layer(LAYER.GatPolydrawing),
    layer(LAYER.Contdrawing),
)
nSD, nSDblock, pSD = (
    layer(LAYER.nSDdrawing),
    layer(LAYER.nSDblock),
    layer(LAYER.pSDdrawing),
)
Metal1, Metal1pin, Metal2 = (
    layer(LAYER.Metal1drawing),
    layer(LAYER.Metal1pin),
    layer(LAYER.Metal2drawing),
)
Metal3, Metal4 = layer(LAYER.Metal3drawing), layer(LAYER.Metal4drawing)
Metal5, TopMetal1, TopMetal2 = (
    layer(LAYER.Metal5drawing),
    layer(LAYER.TopMetal1drawing),
    layer(LAYER.TopMetal2drawing),
)
RES, TRANS, HeatTrans = (
    layer(LAYER.RESdrawing),
    layer(LAYER.TRANSdrawing),
    layer(LAYER.HeatTransdrawing),
)
IND, INDpin, SalBlock = (
    layer(LAYER.INDdrawing),
    layer(LAYER.INDpin),
    layer(LAYER.SalBlockdrawing),
)
NWell, nBuLay, PWellblock = (
    layer(LAYER.NWelldrawing),
    layer(LAYER.nBuLaydrawing),
    layer(LAYER.PWellblock),
)
EmWind, EmWiHV, MIM = (
    layer(LAYER.EmWinddrawing),
    layer(LAYER.EmWiHVdrawing),
    layer(LAYER.MIMdrawing),
)
dfpad, ThickGateOx, EXTBlock = (
    layer(LAYER.dfpaddrawing),
    layer(LAYER.ThickGateOxdrawing),
    layer(LAYER.EXTBlockdrawing),
)
MemCap, Varicap, PolyRes = (
    layer(LAYER.MemCapdrawing),
    layer(LAYER.Varicapdrawing),
    layer(LAYER.PolyResdrawing),
)
Recogesd, Recogdiode = layer(LAYER.Recogesd), layer(LAYER.Recogdiode)
Activmask, Substrate = layer(LAYER.Activmask), layer(LAYER.Substratedrawing)

# device marker / recognition / pin layers a terminal op may gate on
MARKER_LAYERS: frozenset[LayerKey] = frozenset(
    {
        (marker.layer, marker.datatype)
        for marker in cast(Iterable[Any], LAYER)
        if marker.name.startswith("Recog")
    }
    | {
        (marker.layer, marker.datatype)
        for marker in (
            LAYER.HeatTransdrawing,
            LAYER.TRANSdrawing,
            LAYER.RESdrawing,
            LAYER.MemCapdrawing,
            LAYER.MIMdrawing,
            LAYER.Varicapdrawing,
            LAYER.INDdrawing,
            LAYER.INDpin,
            LAYER.dfpaddrawing,
            LAYER.EXTBlockdrawing,
            LAYER.Metal1pin,
        )
    }
)

# Grow distances, measured on the PCells in tests/test_lvs_rules.py.
# ponytail: tuned on PCell geometry; re-measure if PCell rules change
# NB: every reach grow feeds gflvs' bbox device grouping (G2: neighbours merge); keep them minimal.
MOS_SD_REACH = 0.5  # S/D Metal1 pads and gate endcaps sit next to the channel
MOS_TAP_REACH = 1.2  # channel to the bulk tap under its rail (the MOS reach region)
RF_GATE_REACH = 1.0  # RF MOS Metal1 gate ring around the channel
RF_TIE_REACH = 1.5  # RF MOS guard ring around the channel
BJT_REACH = 1.5  # collector/base Metal1 around the emitter window
BJT_EMITTER_KEEPOUT = 0.3  # cut the emitter metal out of the collector op
BJT_E_REACH = (
    1.0  # Metal2 E strap between emitters (pitch 1.85, gap 1.15) and over the E port
)
PNP_BASE_REACH = 1.0  # pnpMPA MINUS (base) pin from the emitter (max 0.72)
PNP_TIE_REACH = 2.5  # pnpMPA TIE (collector) pin from the emitter (max 2.01)
PNP_POLY_KEEPOUT = (
    3.0  # p+ diffusion this close to GatPoly is MOS S/D, not a pnp emitter
)
# ponytail: a real pnp emitter within 3 um of any GatPoly won't extract; the deck instead requires
# base/collector rings around it (pnp_mpa_e), which needs gflvs "interacting" selection
RES_REACH = 0.3  # Metal1 head pads to the PolyRes body (max 0.15: rhigh)
CAP_PLATE_REACH = (
    0.6  # Metal5 bottom plate overhang beyond MIM, MINUS port inside it (0.6)
)
CAP_TIE_REACH = 6.0  # rfcmim TIE_LOW guard ring around the MIM
VARICAP_REACH = 1.5  # svaricap Metal1 pads around the channel
VARICAP_PGATE_REACH = (
    0.3  # pSD-covered gate ends of official svaricaps (0.25 deep), not pmos
)
ESD_REACH = 2.0  # esd_nmos Metal2 PAD strip from the gate (max 2.0)
IND_TAP_REACH = 10.0  # inductor3 TopMetal2 centre tap near the TopMetal1 pins

# Tracer connectivity: the PDK's own `connectivity`, minus Activ.
# Activ not traced: S/D would short through the channel (and C/E/B through bipolar diffusions).
# GatPoly kept: MOS gates are GatPoly terminals (poly-resistor heads are Metal1 pads).
# TODO(https://github.com/gdsfactory/IHP/issues/302): inductor spirals are one continuous metal path between their pins, so the tracer
# shorts P1/P2 (inductor2) and P1/P2/P3 (inductor3).
LAYER_CONNECTIVITY: dict[LayerKey, list[LayerKey]] = layer_connectivity(
    [getattr(LAYER, name) for name in chain]
    for chain in pdk_connectivity
    if "Activdrawing" not in chain
)


# ── Templates ───────────────────────────────────────────────────────
def _minus(o: LayerRef | ComputedLayer, *layers: LayerRef) -> ComputedLayer:
    return as_computed_layer(reduce(operator.sub, layers, o))


# IHP deck `mos_exclude`: a gate under any of these is another device, not a MOS.
_MOS_EXCLUDE: tuple[LayerRef, ...] = (
    PWellblock,
    nSD,
    TRANS,
    EmWind,
    EmWiHV,
    SalBlock,
    PolyRes,
    EXTBlock,
    RES,
)
_MOS_EXCLUDE += (Activmask, Recogdiode, Recogesd, IND, INDpin, Substrate, nSDblock)
# svaricap core (deck varicap_core): an n-gate inside NWell, gated by Varicap (our PCell) or nBuLay
# (official layouts draw nBuLay, the deck's nwell_iso, and no Varicap); see VARACTOR_TEMPLATES
_nwell_ngate = _minus(
    Activ & GatPoly & NWell, pSD, nSDblock, PWellblock, Recogesd, Recogdiode, Substrate
)
_vchan = _nwell_ngate & (Varicap | nBuLay)


# LV/HV MOS: the deck's gate = Activ & GatPoly minus `mos_exclude`, split by pSD and ThickGateOx.
# nmos also excludes NWell (an n-gate in NWell is the svaricap). Matches std cells and official layouts.
# CONFIDENCE: HIGH
# TODO(https://github.com/gdsfactory/IHP/issues/302): the bulk pin is never drawn (no B terminal).
# TODO(https://github.com/gdsfactory/IHP/issues/302): finger width is rounded to the grid (width=0.5, nf=3 draws 0.495).
# TODO(https://github.com/gdsfactory/IHP/issues/302): multi-finger nmos/pmos(_hv) leave S/D fingers unstrapped (P5; gflvs G1 hides it).
# TODO(gflvs): moscap_n/p are told apart from MOS by a 63/0 text; gflvs can't key on text, so they extract as MOS.
def _implant(o: ComputedLayer, p: bool, hv: bool) -> ComputedLayer:
    o = (o & pSD) if p else (o - pSD - NWell)
    return (o & ThickGateOx) if hv else (o - ThickGateOx)


def _mos(name: str, p: bool, hv: bool) -> DeviceTemplate:
    # official svaricaps put pSD over their gate ends: a p-gate touching a varicap core is not a pmos
    # (unclipped core: the official gate ends lie past nBuLay)
    chan = _implant(_minus(Activ & GatPoly, *_MOS_EXCLUDE), p, hv) - grow(
        _nwell_ngate, VARICAP_PGATE_REACH
    )
    # the S/D diffusion beside the channel: its facing edges give W, their gap L, in either gate orientation
    source_drain = _implant((Activ & grow(chan, MOS_SD_REACH)) - GatPoly, p, hv)
    # the opposite-type tap: p+ outside the n-well for an nmos, n+ (no pSD) inside it for a pmos
    tap = (Activ & NWell) - pSD if p else (Activ & pSD) - NWell
    return mosfet(
        name,
        chan,
        # x-ordered S,D,S..; keyed on the Metal1 over it
        electrical_pin(
            "S/D",
            on_routing_layer(Metal1, source_drain),
            "psd_fet" if p else "nsd_fet",
            # routes connect through the Metal1 over the S/D, not wherever they cross the active
            bound_through=Metal1 & source_drain,
        ),
        # GatPoly is traced; the region covers the channel, where the G port sits
        electrical_pin("G", GatPoly & grow(chan, MOS_SD_REACH), "poly_con"),
        # the bulk: Metal1 on the tap under the rail, within MOS_TAP_REACH of the channel
        electrical_pin(
            "B", Metal1 & tap & grow(chan, MOS_TAP_REACH), "nsd_fet" if p else "psd_fet"
        ),
        reach_um=MOS_TAP_REACH,
    )


MOSFET_TEMPLATES = [
    # named by SPICE model: the one name a schematic device and its template share
    _mos("sg13_lv_nmos", False, False),
    _mos("sg13_lv_pmos", True, False),
    _mos("sg13_hv_nmos", False, True),
    _mos("sg13_hv_pmos", True, True),
]


# RF MOS: S/D stacked in y; Metal1 gate ring; TIE = guard ring (bulk B).
# Off by default (ENABLE_RF_MOSFET_TEMPLATES): no geometric layer tells RF MOS from MOS.
# TODO(gflvs): the deck recognises RF MOS by a 63/0 "rfnmos"/"rfpmos"(HV) text in the guard ring; gflvs can't
# key on text, so RF MOS extract as nmos/pmos (as KLayout does for our rf PCells, which lack that text).
# TODO(https://github.com/gdsfactory/IHP/issues/302): rfnmos/rfpmos(_hv) PCells don't draw the 63/0 RF text (P2), so the deck reads them as MOS.
# CONFIDENCE: MEDIUM
def _rf(o: ComputedLayer, p: bool, hv: bool) -> ComputedLayer:
    o = _minus(o, *_MOS_EXCLUDE, Varicap)
    o = (o & pSD & NWell) if p else (o - pSD - NWell)
    return (o & ThickGateOx) if hv else (o - ThickGateOx)


def _rfmos(name: str, p: bool, hv: bool) -> DeviceTemplate:
    chan = _rf(Activ & GatPoly, p, hv)
    source_drain = (Activ & grow(chan, MOS_SD_REACH)) - GatPoly
    tie = Metal1 & Activ & grow(chan, RF_TIE_REACH)
    return mosfet(
        name,
        chan,
        electrical_pin(
            "S/D",
            on_routing_layer(
                Metal1, (source_drain & pSD) if p else (source_drain - pSD)
            ),
        ),
        electrical_pin("G", (Metal1 & GatPoly & grow(chan, RF_GATE_REACH)) - Activ),
        electrical_pin("TIE", (tie - pSD) if p else (tie & pSD)),
        reach_um=RF_TIE_REACH,
        # the RF PCells' names: total width over the fingers, gate length
        sizes=(("width", "total_width"), ("length", "length"), ("nf", "count")),
    )


RF_MOSFET_TEMPLATES = [
    _rfmos("rfnmos", False, False),
    _rfmos("rfpmos", True, False),
    _rfmos("rfnmos_hv", False, True),
    _rfmos("rfpmos_hv", True, True),
]


# NPN HBTs: positive keys like the deck's emitter windows (bjt_derivations.lvs); exclusions partial
# (the deck also drops Activ/EmWiHV/npn_exclude from npn13G2 and EmWind/EmWiHV/npn_exclude from L/V):
#   npn13G2 = EmWind & Activmask & nSDblock; npn13G2L = EmWind & Activ, not Activmask/nSDblock;
#   npn13G2V = EmWiHV & Activ, not Activmask/nSDblock. All inside TRANS. (HeatTrans is on all three.)
# E sits on the Metal2 strap over the emitters, where the E port is.
# CONFIDENCE: HIGH
# TODO(https://github.com/gdsfactory/IHP/issues/302): npn13G2 ignores `Ny` (one emitter window row only).
# TODO(https://github.com/gdsfactory/IHP/issues/302): the BN (substrate) pin is never drawn.
# TODO(https://github.com/gdsfactory/IHP/issues/302): npn13G2 draws a 0.7 um emitter; the deck needs 0.07-0.9 um bbox, 0.063 um2 (P1).
# TODO(gflvs): the B and C ports sit on Metal1 straps outside these clipped regions, so a route landing there
# stays open (G3: device-cell metal is never traced). Covering them needs whole-polygon selection or G3.
def _npn(name: str, seed: ComputedLayer) -> DeviceTemplate:
    return bjt(
        name,
        seed,
        electrical_pin("E", Metal2 & grow(seed, BJT_E_REACH)),
        electrical_pin("B", (Metal1 & Cont & grow(seed, BJT_REACH)) - Activ),
        electrical_pin(
            "C",
            (Metal1 & Activ & grow(seed, BJT_REACH))
            - pSD
            - grow(seed, BJT_EMITTER_KEEPOUT),
        ),
        reach_um=BJT_REACH,
        # each emitter window's size, and their count (Nx; the PCells draw one row)
        sizes=(
            ("emitter_width", "polygon_width"),
            ("emitter_length", "polygon_length"),
            ("Nx", "count"),
        ),
    )


# pnpMPA, keyed like the deck's pnp_mpa_e: p+ Activ in NWell & nBuLay, away from any gate and outside
# the deck's `pnp_exclude` layers. Metal1pin gates the terminals (no other marker drawn).
# CONFIDENCE: HIGH
_emitter = _minus(
    Activ & pSD & NWell & nBuLay,
    *(
        TRANS,
        EmWind,
        EmWiHV,
        nSDblock,
        PWellblock,
        nSD,
        SalBlock,
        PolyRes,
        EXTBlock,
        RES,
    ),
    *(Recogdiode, Recogesd, IND, INDpin, Substrate),
) - grow(GatPoly, PNP_POLY_KEEPOUT)
BJT_TEMPLATES = [
    _npn("npn13G2", EmWind & Activmask & nSDblock & TRANS),
    _npn("npn13G2L", (EmWind & Activ & TRANS) - Activmask - nSDblock),
    _npn("npn13G2V", (EmWiHV & Activ & TRANS) - Activmask - nSDblock),
    bjt(
        "pnpMPA",
        _emitter,
        electrical_pin("PLUS", Metal1 & Metal1pin & _emitter),
        electrical_pin(
            "MINUS",
            (Metal1 & Metal1pin & Activ & nBuLay & grow(_emitter, PNP_BASE_REACH))
            - pSD,
        ),
        electrical_pin(
            "TIE",
            (Metal1 & Metal1pin & Activ & pSD & grow(_emitter, PNP_TIE_REACH)) - NWell,
        ),
        reach_um=PNP_TIE_REACH,
        sizes=(("width", "bounding_box_width"), ("length", "bounding_box_length")),
    ),
]


# Poly resistors: P1/P2 are the Metal1 pads on the GatPoly heads (ports sit on Metal1pin);
# dy/dx are measured on the PolyRes body between the heads. y-ordered: lower = P2, upper = P1.
# CONFIDENCE: HIGH
# TODO(https://github.com/gdsfactory/IHP/issues/302): the BN (substrate) pin is never drawn.
RESISTOR_TEMPLATES = [
    resistor(
        name,
        body - GatPoly,
        # the GatPoly heads abut the body: their facing edges give dx, their gap dy; keyed on their Metal1
        electrical_pin("P2/P1", on_routing_layer(Metal1, head)),
        reach_um=RES_REACH,
        sizes=(("dx", "width"), ("dy", "length")),
    )
    for name, body, head in [
        ("rsil", (PolyRes & RES) - pSD - nSD, (GatPoly & EXTBlock) - pSD - nSD),
        (
            "rppd",
            (PolyRes & pSD & SalBlock) - nSD,
            (GatPoly & EXTBlock & pSD) - nSD,
        ),
        ("rhigh", PolyRes & pSD & nSD & SalBlock, GatPoly & EXTBlock & pSD & nSD),
    ]
]


# MIM caps, keyed like the deck (cap_derivations.lvs): MIM between TopMetal1 and Metal5, rfcmim when
# PWellblock covers it, never under IND/INDpin. w/l are the MIM extents (deck `calc_cmim_params`):
# cmim w = x, l = y; rfcmim swaps them (l = x, w = y).
# cmim CONFIDENCE: HIGH; rfcmim CONFIDENCE: MEDIUM (the PCell is flattened, so gflvs sees its cmim core)
# TODO(https://github.com/gdsfactory/IHP/issues/302): the PCell draws MIM 0.72 um larger than its width/length arguments (P4).
_mim_seed = MIM - IND - INDpin
X_Y_SIZES = (("width", "bounding_box_width"), ("length", "bounding_box_length"))
CAPACITOR_TEMPLATES = [
    capacitor(
        "cmim",
        _mim_seed - PWellblock,
        electrical_pin("PLUS", TopMetal1 & (_mim_seed - PWellblock)),
        # the MINUS port sits on the Metal5 overhang outside MIM
        electrical_pin("MINUS", Metal5 & grow(_mim_seed - PWellblock, CAP_PLATE_REACH)),
        reach_um=CAP_PLATE_REACH,
        sizes=X_Y_SIZES,
    ),
    capacitor(
        "rfcmim",
        _mim_seed & PWellblock,
        electrical_pin("PLUS", TopMetal1 & (_mim_seed & PWellblock)),
        electrical_pin("MINUS", Metal5 & grow(_mim_seed & PWellblock, CAP_PLATE_REACH)),
        electrical_pin(
            "TIE_LOW",
            Metal1 & Activ & pSD & grow(_mim_seed & PWellblock, CAP_TIE_REACH),
        ),
        reach_um=CAP_TIE_REACH,
        # rfcmim swaps them: l = x, w = y
        sizes=(("width", "bounding_box_length"), ("length", "bounding_box_width")),
    ),
]


# MOM caps: two interdigitated combs under MemCap, drawn on every metal from botmetal to topmetal. In the PCell
# frame the 2 * nfingers + 1 fingers run along y, each comb a finger set plus its pad bar; PLUS is the top comb,
# MINUS the bottom one. The bars are the terminals: an opening by MOM_BAR_OPENING removes the 0.14 um fingers
# and restores the 0.42 um bars, and the fingers are the combs minus the bars. Metals are numbered 1-5
# (Metal1-Metal5). MIM caps draw MemCap too: their plates and tie rings (within CAP_TIE_REACH) are cut out.
# CONFIDENCE: MEDIUM (measured on the PCell; official layouts untested)
MOM_BAR_OPENING = 0.1  # > half a finger (0.14), < half a bar (0.42)
_MOM_METALS = (Metal1, Metal2, Metal3, Metal4, Metal5)
_mom_marker = MemCap - grow(MIM, CAP_TIE_REACH)
CAPACITOR_TEMPLATES += [
    mom_capacitor(
        "cmom",
        (Metal1 | Metal2 | Metal3 | Metal4 | Metal5) & _mom_marker,
        # one terminal op per metal: an OR of metals would put every bar on Metal1, which routing may not touch;
        # same-named pieces merge, so PLUS / MINUS hold the bar on every metal
        [
            electrical_pin(
                "MINUS/PLUS",
                grow(grow(metal & _mom_marker, -MOM_BAR_OPENING), MOM_BAR_OPENING),
            )
            for metal in _MOM_METALS
        ],
        metals=_MOM_METALS,
        finger_count="nfingers",
        finger_length="length",
        finger_spacing="spacing",
    )
]


def mom_nfingers(fingers: list[gdstk.Polygon]) -> float:
    """PCell nfingers: the combs draw 2 * nfingers + 1 fingers."""
    return (len(fingers) - 1) / 2


# svaricap, keyed like the deck's varicap_core: an n-gate (Activ & GatPoly, no pSD) inside NWell.
# Our PCell also draws Varicap; official layouts draw nBuLay instead. G = left pad, B = right pad (Metal1).
# CONFIDENCE: LOW
# TODO(https://github.com/gdsfactory/IHP/issues/302): pads don't touch the contacts, the gate has no contact, and ports (G, B)
# don't match the SPICE pins (G1, W, G2, BN); no 63/0 "SVaricap" text, so the deck skips it (P3).
# TODO(gflvs): the deck measures on the 63/0 "SVaricap" text region; gflvs can't key on text.
VARACTOR_TEMPLATES = [
    device_with_body(
        "svaricap",
        _vchan,
        [electrical_pin("G/B", Metal1 & grow(_vchan, VARICAP_REACH))],
        # per finger: each gate's y extent and x extent
        (("width", "polygon_length"), ("length", "polygon_width"), ("nf", "count")),
        reach_um=VARICAP_REACH,
    )
]


# ESD clamp, keyed like the deck's nmoscl (esd_derivations.lvs): gates inside Recogesd. ESD diodes have
# Recogesd but no gate. PAD on Metal2 (-> VDD), GND on Metal1 (-> VSS).
# CONFIDENCE: LOW (length not drawn)
# TODO(https://github.com/gdsfactory/IHP/issues/302): GatPoly covers all of Activ, one Metal1 spans S and D, and the Metal2 PAD has no Via1;
# no 63/0 "nmoscl_2" text, so the deck skips it (P3).
# TODO(gflvs): the deck tells nmoscl_2/_4 apart by a 63/0 text; gflvs can't key on text.
_esd_gate = Activ & GatPoly & Recogesd
ESD_TEMPLATES = [
    device_with_body(
        "esd_nmos",
        _esd_gate,
        [
            electrical_pin("PAD", Metal2 & Recogesd & grow(_esd_gate, ESD_REACH)),
            electrical_pin("GND", Metal1 & Recogesd & grow(_esd_gate, ESD_REACH)),
        ],
        (("width", "polygon_length"), ("nf", "count")),
        reach_um=ESD_REACH,
    )
]


# Inductors: pins are TopMetal1/TopMetal2 & INDpin & IND.
# inductor2 CONFIDENCE: LOW (turns=1 only); inductor3 CONFIDENCE: MEDIUM
# TODO(https://github.com/gdsfactory/IHP/issues/302): inductor2(turns=2) draws the same three-port geometry as inductor3 and is classified as it.
# TODO(https://github.com/gdsfactory/IHP/issues/302): our inductor2 puts its ports on TopMetal2; the deck's are on TopMetal1 (LA/LB), and
# neither PCell draws the 27/25 LA/LB/LC port texts (P3).
# TODO(gflvs): the deck tells inductor2 from inductor3 by those texts; gflvs can't key on text, so official
# inductor3 layouts also match inductor2 (R3, not fixed).
_tm1_pins = TopMetal1 & INDpin & IND
_ind2_pins = (TopMetal2 & INDpin & IND) - grow(_tm1_pins, IND_TAP_REACH)
# inductor2 is fitted to its PCell (gflvs waveguide device extraction): width, space and diameter are
# searched within their bounds until the PCell's TopMetal2 matches the drawn spiral; its P1/P2 pin op
# names the terminals.
INDUCTOR2_FIT_BOUNDS = {
    "width": (2.0, 30.0),
    "space": (2.1, 10.0),
    "diameter": (15.0, 500.0),
}
INDUCTOR2_FIT_LAYERS: frozenset[LayerKey] = frozenset(
    {(LAYER.TopMetal2drawing.layer, LAYER.TopMetal2drawing.datatype)}
)
FIT_GRID_UM = 0.001  # fitted PCell arguments snap to the database grid


def generate_inductor2(width: float, space: float, diameter: float) -> gdstk.Cell:
    """One-turn inductor2 as a flat gdstk cell, its arguments snapped to the grid."""
    # ponytail: every distinct argument set adds a cached PCell to the layout; bounded by the fit's evaluations
    component = inductor2(
        **{
            name: round(value / FIT_GRID_UM) * FIT_GRID_UM
            for name, value in {
                "width": width,
                "space": space,
                "diameter": diameter,
            }.items()
        },
        turns=1,
    )
    cell = gdstk.Cell("inductor2_fit")
    for (layer_number, datatype), points in component.get_polygons_points(
        by="tuple"
    ).items():
        cell.add(
            *(gdstk.Polygon(p, layer=layer_number, datatype=datatype) for p in points)
        )
    return cell


# demo: the inductor2 PCell fit costs ~4 min per distinct inductor cell (~2400 PCell builds at 55 ms); the
# bandpass demo blackboxes inductor2 instead (topology checked, parameters not compared)
ENABLE_INDUCTOR2_FIT = False
IND_GLUE = 5.0  # inductor2 pin glue when not fitted (pins are 2 x diameter apart)

PCELL_GENERATORS: dict[str, Callable[..., gdstk.Cell]] = (
    {"inductor2": generate_inductor2} if ENABLE_INDUCTOR2_FIT else {}
)

_inductor2 = device_template(
    "inductor2",
    [electrical_pin("P1/P2", _ind2_pins)],
    [
        DeviceParameterTemplate(name=name, param_bound_min=low, param_bound_max=high)
        for name, (low, high) in INDUCTOR2_FIT_BOUNDS.items()
    ]
    if ENABLE_INDUCTOR2_FIT
    else [parameter("reach", grow(_ind2_pins, IND_GLUE), "count")],
    blackbox=not ENABLE_INDUCTOR2_FIT,
)

INDUCTOR_TEMPLATES = [
    _inductor2,
    device_template(
        "inductor3",
        [
            electrical_pin(
                "P1", TopMetal2 & INDpin & IND & grow(_tm1_pins, IND_TAP_REACH)
            ),
            electrical_pin("P2/P3", _tm1_pins),
        ],
        [parameter("reach", grow(_tm1_pins, IND_TAP_REACH), "count")],
    ),
]


# Bondpad: pad on TopMetal2 (-> PAD).
# CONFIDENCE: MEDIUM
PAD_TEMPLATES = [
    device_template(
        "bondpad",
        [electrical_pin("pad", TopMetal2 & dfpad)],
        [parameter("diameter", dfpad, "bounding_box_width")],
    )
]


# Antenna diodes, keyed like the deck's antenna_d_mk: Recogdiode minus `antenna_d_exc` (schottky draws
# nSDblock/SalBlock/PWellblock, ESD diodes draw Recogesd). No ports in the PCells; terminal named by SPICE
# pin, the other pin is the implicit substrate (dantenna) or well (dpantenna).
# CONFIDENCE: MEDIUM
_antenna = _minus(
    Activ & Recogdiode,
    *(PWellblock, SalBlock, nSDblock, GatPoly, nSD, TRANS, EmWind, EmWiHV, PolyRes),
    *(EXTBlock, RES, Activmask, Recogesd, IND, INDpin, Substrate),
)
_dn = _antenna - pSD - NWell
_dp = _antenna & pSD & NWell
DIODE_TEMPLATES = [
    diode("dantenna", _dn, electrical_pin("2", Metal1 & _dn), sizes=X_Y_SIZES),
    diode("dpantenna", _dp, electrical_pin("1", Metal1 & _dp), sizes=X_Y_SIZES),
]

# Templates whose terminals cannot gate on a marker, with the reason.
NO_MARKER_TEMPLATES: frozenset[str] = frozenset(
    # RF MOS draw no marker, and Metal1pin covers only the port fingers (nf>1 would lose S/D fingers)
    {"rfnmos", "rfpmos", "rfnmos_hv", "rfpmos_hv"}
    # the deck keys MOS on the gate itself (Activ & GatPoly), not on HeatTrans; std cells draw no marker
    | {"sg13_lv_nmos", "sg13_lv_pmos", "sg13_hv_nmos", "sg13_hv_pmos"}
)

# via_stack_*, via_array_*, via_stack_with_pads_* (matched as a lowercase cell-name prefix)
PASSTHROUGH_DEVICE_CLASS_NAMES: tuple[str, ...] = ("via",)


def _groups() -> list[tuple[bool, list[DeviceTemplate]]]:
    return [
        (ENABLE_MOSFET_TEMPLATES, MOSFET_TEMPLATES),
        (ENABLE_RF_MOSFET_TEMPLATES, RF_MOSFET_TEMPLATES),
        (ENABLE_BJT_TEMPLATES, BJT_TEMPLATES),
        (ENABLE_RESISTOR_TEMPLATES, RESISTOR_TEMPLATES),
        (ENABLE_CAPACITOR_TEMPLATES, CAPACITOR_TEMPLATES),
        (ENABLE_VARACTOR_TEMPLATES, VARACTOR_TEMPLATES),
        (ENABLE_ESD_TEMPLATES, ESD_TEMPLATES),
        (ENABLE_INDUCTOR_TEMPLATES, INDUCTOR_TEMPLATES),
        (ENABLE_PAD_TEMPLATES, PAD_TEMPLATES),
        (ENABLE_DIODE_TEMPLATES, DIODE_TEMPLATES),
    ]


# the default-enabled templates (DEFAULT_LVS_CONFIG's)
DEVICE_TEMPLATES: list[DeviceTemplate] = [
    t for on, group in _groups() if on for t in group
]


# cmom's nfingers is the PCell's: (fingers - 1) / 2
PARAMETER_EXTRACTORS: dict[tuple[str, str], Extractor] = {
    ("cmom", "nfingers"): mom_nfingers
}


# gflvs >= 0.2 compares terminal names, and a SPICE reference names an X instance's terminals
# by position (p0, p1, ...): these symmetric devices accept either name on each terminal
POSITIONAL_TERMINALS = {
    "cmom": "minus,plus,p0,p1",
    "inductor2": "p1,p2,p0",
    "bondpad": "pad,p0",
}


def build_lvs_config() -> LvsConfig:
    """Build an LvsConfig from the module flags, read at call time."""
    templates = (
        [t for on, group in _groups() if on for t in group]
        if ENABLE_DEVICE_EXTRACTION
        else []
    )
    for t in templates:
        if t.device_name in POSITIONAL_TERMINALS:
            t.properties[LVS_EQUIVALENT_TERMINALS_PROPERTY] = POSITIONAL_TERMINALS[
                t.device_name
            ]
    if not ENABLE_PARAMETER_CHECK:
        blackboxed = []
        for t in templates:
            t2 = DeviceTemplate()
            t2.CopyFrom(t)
            t2.properties["blackbox"] = "true"
            blackboxed.append(t2)
        templates = blackboxed
    return LvsConfig(
        device_templates=templates,
        # TODO(gflvs): no substrate net (R6). The deck puts bulk/BN/TIE on one substrate net; here
        # `net_to_computed_layer_map` stays empty because no template has a bulk terminal to hang on it.
        netlist_tracer_config=NetlistTracerConfig(
            layer_connectivity=LAYER_CONNECTIVITY,
            # routing metals, vias and GatPoly only: Activ/PolyRes/plates stay out or they short devices
            galvanic_drawing_layers=frozenset(LAYER_CONNECTIVITY)
            if ENABLE_ELECTRICAL_TRACING
            else frozenset(),
            passthrough_device_class_names=PASSTHROUGH_DEVICE_CLASS_NAMES,
        ),
        electrical_device_extraction_config=ElectricalDeviceExtractionConfig(
            galvanic_drawing_layers=template_layers(templates),
            parameter_extractors=PARAMETER_EXTRACTORS,
        ),
        waveguide_device_extraction_config=WaveguideDeviceExtractionConfig(
            pcell_generators={
                name: generator
                for name, generator in PCELL_GENERATORS.items()
                if any(t.device_name == name for t in templates)
            },
            waveguide_layers=INDUCTOR2_FIT_LAYERS,
            # extraction runs in the device cell's own frame, where a PCell is never rotated
            rotation_bounds_degrees=(0.0, 0.0),
            # the inductor PCells snap width and diameter to 0.01 um: report the fit on that grid
            parameter_decimal_places=2,
        ),
        parameter_relative_tolerance=PARAMETER_RELATIVE_TOLERANCE,
        run_mode=LvsRunMode.LVS_RUN_MODE_HIERARCHICAL
        if HIERARCHICAL_RUN
        else LvsRunMode.LVS_RUN_MODE_FLAT,
        verbose=1 if VERBOSE else 0,
    )


DEFAULT_LVS_CONFIG = build_lvs_config()
