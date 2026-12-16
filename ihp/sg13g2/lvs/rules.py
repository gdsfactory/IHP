"""gflvs LVS rules for the IHP SG13G2 PDK.

Usage::

    import gflvs
    from ihp.sg13g2.lvs.rules import DEFAULT_LVS_CONFIG

    ok, extracted, l2n, report = gflvs.run_lvs(
        netlist, lib, DEFAULT_LVS_CONFIG, topcell=component.name
    )

An empty topcell picks gdsfactory's ``$$$CONTEXT_INFO$$$`` cell (doplaydo/gflvs#137), so pass it.

Which config:

- ``DEFAULT_LVS_CONFIG``: nets are numbered (``electrical_Net$k``). Use it for LVS, also of flattened layouts
  (the route to a MOS bulk on a tap, IHP#302): a flattened PCell's pin polygons are just geometry.
- ``PIN_NAMED_LVS_CONFIG`` (``build_lvs_config(name_nets_from_pins=True)``): every metal pin polygon (datatype
  2) of the top cell is a pin named by the label inside it (on any datatype of the metal's layer number), lands
  on the metal under it and names its net. gflvs reports an unlabelled top-level pin polygon as an error, which
  fails ``run_lvs``; PCells draw pin polygons without text, so label the top cell's ports with
  :func:`label_ports` first, and don't flatten PCells into it. Use it when the net names matter (EM net
  extraction, ``tools/common/nets.py``).

Either way gflvs anchors the reference's top-level ports to the layout's pins: a schematic port with no
labelled pin is ``LVS/missing_pin``, a pin with no schematic port ``LVS/extra_pin``. Under
``DEFAULT_LVS_CONFIG`` the layout has no pins, so the schematic declares no top-level ports.

Flip the flags below and call ``build_lvs_config()`` for a variant config.

Targets gflvs 0.4 (``LvsConfig``, ``NetlistTracerConfig``, ``ElectricalConnectivityPolicies`` with
``PdkLayer`` pin rows, ``ElectricalDeviceExtractionConfig``) with templates built from ``gfschema`` protos. Verbosity is
global: ``gflvs.set_verbosity("info")``.

gflvs extracts a device only from the polygons a cell draws itself (``depth=0``), so every device
PCell matched here must be flat.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from itertools import pairwise
from typing import Any, cast

import gdstk
import shapely
from gflvs import (
    DEVICE_TEMPLATE_BLACKBOX_PROPERTY,
    ElectricalConnectivityPolicies,
    ElectricalDeviceExtractionConfig,
    LayerPurpose,
    LvsConfig,
    LvsRunMode,
    NetlistTracerConfig,
    PdkLayer,
    passthrough_template_from_name,
)
from gfschema import (
    ComputedLayer,
    DeviceParameterTemplate,
    DeviceTemplate,
    DeviceTerminalTemplate,
    DeviceTerminalType,
    LayerGds,
    LayerOffsetOperation,
    LayerRef,
)
from shapely.geometry import Polygon

from ihp.sg13g2 import connectivity as pdk_connectivity
from ihp.sg13g2.tech import LAYER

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
ENABLE_CAPACITOR_TEMPLATES = True  # False → drop cmim/rfcmim/cmomi/cmomf
ENABLE_VARACTOR_TEMPLATES = True  # False → drop svaricap
ENABLE_ESD_TEMPLATES = True  # False → drop esd_nmos
ENABLE_INDUCTOR_TEMPLATES = True  # False → drop inductor2/inductor3
ENABLE_PAD_TEMPLATES = True  # False → drop bondpad
ENABLE_DIODE_TEMPLATES = True  # False → drop dantenna/dpantenna/schottky_nbl1/isolbox
ENABLE_PARAMETER_CHECK = True  # False → every template blackboxed (topology only)
HIERARCHICAL_RUN = False  # True → LVS_RUN_MODE_HIERARCHICAL, else FLAT
PARAMETER_RELATIVE_TOLERANCE = 1e-3  # relative tolerance for parameter comparison

# ── Helpers ─────────────────────────────────────────────────────────
# ponytail: duplicated per PDK repo; move to gflvs when it ships helpers
LayerKey = tuple[int, int]
# an extractor takes the region's Shapely polygons (dbu) and returns µm; it may also take `geometry_by_layer`
# (the cell's galvanic polygons by layer, dbu) and `dbu`, which gflvs passes by keyword
Extractor = Callable[..., float]
DBU = 1e-3  # µm per database unit (gflvs' default)
PIN = DeviceTerminalType.DEVICE_TERMINAL_TYPE_PIN


def layer_key(layer: Any) -> LayerKey:
    return (int(layer.layer), int(layer.datatype))


def L(layer: Any) -> LayerRef:  # noqa: N802
    """LayerRef for a PDK ``LAYER`` entry."""
    return LayerRef(
        layer=LayerGds(layer=int(layer.layer), datatype=int(layer.datatype))
    )


def op(x: LayerRef | ComputedLayer) -> ComputedLayer:
    """Wrap a bare LayerRef as a ComputedLayer."""
    return x if isinstance(x, ComputedLayer) else ComputedLayer(layer_ref_left=x)


def grow(x: LayerRef | ComputedLayer, d: float) -> ComputedLayer:
    """Isotropic sizing by ``d`` µm (the evaluator reads offset_x only)."""
    side = "layer_ref_left" if isinstance(x, LayerRef) else "computed_layer_left"
    return ComputedLayer(
        **{side: x}, offset_op=LayerOffsetOperation(offset_x=d, offset_y=d)
    )


def pin(
    name: str, x: LayerRef | ComputedLayer, landing: str = ""
) -> DeviceTerminalTemplate:
    """Electrical terminal; the leftmost operand of ``x`` is the net layer. ``landing`` names the PEX contact
    device layer (ihp.pex.rules) its contacts land on, so gfpex can price them."""
    return DeviceTerminalTemplate(
        terminal_name=name,
        terminal_type=PIN,
        computed_layer=op(x),
        contact_landing_layer=landing,
    )


def par(
    name: str, x: LayerRef | ComputedLayer, extractor: str = "count"
) -> DeviceParameterTemplate:
    """Parameter region; ``extractor`` is the built-in fallback when PARAMETER_EXTRACTORS has no entry."""
    return DeviceParameterTemplate(
        name=name, computed_layer=op(x), properties={"extractor": extractor}
    )


def tpl(
    name: str,
    terms: list[DeviceTerminalTemplate],
    params: Iterable[DeviceParameterTemplate] = (),
) -> DeviceTemplate:
    """Device template; ``name`` is the PCell function name, which gflvs reads as the device class."""
    return DeviceTemplate(
        device_name=name,
        device_terminal_template=terms,
        device_parameter_template=list(params),
    )


# custom extractors: PCell-frame axes are valid because extraction runs per cell in its own frame
def polygon_boxes(polys: Iterable[Polygon]) -> list[Any]:
    """((x_min, y_min), (x_max, y_max)) in µm of each dbu polygon."""
    return [
        ((x0 * DBU, y0 * DBU), (x1 * DBU, y1 * DBU))
        for x0, y0, x1, y1 in (p.bounds for p in polys)
    ]


def polygons_bbox(polys: Iterable[Polygon]) -> Any:
    """((x_min, y_min), (x_max, y_max)) in µm of all dbu polygons."""
    x0, y0, x1, y1 = shapely.total_bounds(list(polys)) * DBU
    return (x0, y0), (x1, y1)


def dx_max(polys: list[Polygon]) -> float:
    """Widest single polygon in x."""
    return float(
        max((b[1][0] - b[0][0] for b in polygon_boxes(polys)), default=float("nan"))
    )


def dy_max(polys: list[Polygon]) -> float:
    """Tallest single polygon in y."""
    return float(
        max((b[1][1] - b[0][1] for b in polygon_boxes(polys)), default=float("nan"))
    )


def dx_sum(polys: list[Polygon]) -> float:
    """Summed x extent (total width over fingers)."""
    return (
        float(sum(b[1][0] - b[0][0] for b in polygon_boxes(polys)))
        if polys
        else float("nan")
    )


def dy_sum(polys: list[Polygon]) -> float:
    """Summed y extent (total width over fingers)."""
    return (
        float(sum(b[1][1] - b[0][1] for b in polygon_boxes(polys)))
        if polys
        else float("nan")
    )


def n_columns(polys: list[Polygon]) -> float:
    """Number of distinct polygon x-centres."""
    if not polys:
        return float("nan")
    return float(len({round((b[0][0] + b[1][0]) / 2, 3) for b in polygon_boxes(polys)}))


def x_gap(polys: list[Polygon]) -> float:
    """Smallest x gap between polygons in x order; NaN (a bound error in gflvs) without two."""
    boxes = sorted(polygon_boxes(polys), key=lambda box: box[0][0])
    return float(
        min(
            (right[0][0] - left[1][0] for left, right in pairwise(boxes)),
            default=float("nan"),
        )
    )


def leaf_layers(operation: ComputedLayer) -> Iterator[LayerKey]:
    for side in ("left", "right"):
        field = operation.WhichOneof(f"layer_{side}")
        if field is None:
            continue
        if field.startswith("layer_ref"):
            yield layer_key(getattr(operation, field).layer)
        else:
            yield from leaf_layers(getattr(operation, field))


def connectivity(
    chains: Iterable[tuple[LayerKey, LayerKey, LayerKey]],
) -> dict[LayerKey, list[LayerKey]]:
    """Symmetric adjacency from ``(a, via, b)`` chains."""
    c: dict[LayerKey, list[LayerKey]] = defaultdict(list)
    for a, v, b in chains:
        for x, y in ((a, v), (v, a), (v, b), (b, v)):
            if y not in c[x]:
                c[x].append(y)
    return dict(c)


# ── Layers ──────────────────────────────────────────────────────────
# NB: python precedence is `-` before `&` before `|`; the LEFTMOST operand is the terminal's net layer.
Activ, GatPoly, Cont = (
    L(LAYER.Activdrawing),
    L(LAYER.GatPolydrawing),
    L(LAYER.Contdrawing),
)
nSD, nSDblock, pSD = L(LAYER.nSDdrawing), L(LAYER.nSDblock), L(LAYER.pSDdrawing)
Metal1, Metal1pin, Metal2 = (
    L(LAYER.Metal1drawing),
    L(LAYER.Metal1pin),
    L(LAYER.Metal2drawing),
)
Metal3, Metal4 = L(LAYER.Metal3drawing), L(LAYER.Metal4drawing)
Metal5, TopMetal1, TopMetal2 = (
    L(LAYER.Metal5drawing),
    L(LAYER.TopMetal1drawing),
    L(LAYER.TopMetal2drawing),
)
RES, TRANS, HeatTrans = (
    L(LAYER.RESdrawing),
    L(LAYER.TRANSdrawing),
    L(LAYER.HeatTransdrawing),
)
IND, INDpin, SalBlock = L(LAYER.INDdrawing), L(LAYER.INDpin), L(LAYER.SalBlockdrawing)
NWell, nBuLay, PWellblock = (
    L(LAYER.NWelldrawing),
    L(LAYER.nBuLaydrawing),
    L(LAYER.PWellblock),
)
EmWind, EmWiHV, MIM = (
    L(LAYER.EmWinddrawing),
    L(LAYER.EmWiHVdrawing),
    L(LAYER.MIMdrawing),
)
dfpad, ThickGateOx, EXTBlock = (
    L(LAYER.dfpaddrawing),
    L(LAYER.ThickGateOxdrawing),
    L(LAYER.EXTBlockdrawing),
)
MemCap, Varicap, PolyRes = (
    L(LAYER.MemCapdrawing),
    L(LAYER.Varicapdrawing),
    L(LAYER.PolyResdrawing),
)
Recogesd, Recogdiode = L(LAYER.Recogesd), L(LAYER.Recogdiode)
Recogmom, Recogmomf, Passiv = (
    L(LAYER.Recogmom),
    L(LAYER.Recogmomf),
    L(LAYER.Passivdrawing),
)
Activmask, Substrate = L(LAYER.Activmask), L(LAYER.Substratedrawing)

# device marker / recognition / pin layers a terminal op may gate on
MARKER_LAYERS: frozenset[LayerKey] = frozenset(
    {
        layer_key(layer)
        for layer in cast(Iterable[Any], LAYER)
        if layer.name.startswith("Recog")
    }
    | {
        layer_key(layer)
        for layer in (
            LAYER.HeatTransdrawing,
            LAYER.TRANSdrawing,
            LAYER.RESdrawing,
            LAYER.MemCapdrawing,
            LAYER.MIMdrawing,
            LAYER.Varicapdrawing,
            LAYER.INDdrawing,
            LAYER.INDpin,
            LAYER.dfpaddrawing,
            LAYER.Passivdrawing,
            LAYER.EXTBlockdrawing,
            LAYER.Metal1pin,
        )
    }
)

# Grow distances, measured on the PCells in tests/test_lvs_rules.py.
# ponytail: tuned on PCell geometry; re-measure if PCell rules change
# NB: every glue grow feeds gflvs' bbox device grouping (G2: neighbours merge); keep them minimal.
MOS_SD_REACH = 0.5  # S/D Metal1 pads and gate endcaps sit next to the channel
MOS_TAP_REACH = 1.2  # channel to the bulk tap (ptap1/ntap1) beside it
MOS_ENDCAP_PROBE = 0.01  # gate-end probe strip (needs gate endcap > 0.02; IHP min 0.18)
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
CAP_TIE_REACH = 6.0  # rfcmim BN guard ring around the MIM
VARICAP_REACH = 1.5  # svaricap Metal1 pads around the channel
VARICAP_GATE_KEEPOUT = (
    0.1  # the W pad's Metal1 is 0.24 um from the gate poly; the G1/G2 Metal1 lies on it
)
VARICAP_PGATE_REACH = (
    0.3  # pSD-covered gate ends of official svaricaps (0.25 deep), not pmos
)
ESD_REACH = 2.0  # esd_nmos Metal2 PAD strip from the gate (max 2.0)
IND_TAP_REACH = 10.0  # inductor3 TopMetal2 centre tap near the TopMetal1 pins
BONDPAD_REACH = 10.5  # pad metal beyond the passivation opening (2.1 um, 10 um flip chip, probepad pass_encl)
SCHOTTKY_REACH = (
    1.0  # schottky_nbl1 Metal2 anode / Metal1 n-ring around the Schottky window
)
SCHOTTKY_TIE_REACH = (
    2.5  # schottky_nbl1 TIE Metal1 strips on the p+ guard ring (2.35 um away)
)


def pin_layers(layers: Iterable[LayerKey]) -> tuple[PdkLayer, ...]:
    """The gflvs pin rows (datatype 2) of the metals among the drawing layers *layers*: those with a pin and a
    text (datatype 25) layer, Metal1..TopMetal2. GatPoly has a pin layer but no text layer: a gate pin stays
    geometry and names no net."""
    keys = set(layers)
    found = []
    for layer in cast(Iterable[Any], LAYER):
        base = layer.name.removesuffix("drawing")
        pin_layer = getattr(LAYER, f"{base}pin", None)
        if (
            layer.name.endswith("drawing")
            and layer_key(layer) in keys
            and pin_layer
            and getattr(LAYER, f"{base}text", None)
        ):
            found.append(PdkLayer(*layer_key(pin_layer), LayerPurpose.PIN))
    return tuple(found)


def label_ports(library: gdstk.Library, component: Any) -> gdstk.Library:
    """*library* with each port of *component* on a metal pin layer labelled on that metal's text layer
    (``<Metal>text``, datatype 25) in the top cell: IHP's convention, that of the fixed cells and the KLayout deck
    (gflvs reads a pin's label on any datatype of its layer number).

    Under ``PIN_NAMED_LVS_CONFIG`` gflvs reports an unlabelled top-level pin polygon as an error, which fails
    ``run_lvs``, and a PCell draws pin polygons but no labels: labelling its ports makes a bare PCell LVS-able
    there, with its nets named after the ports.
    """
    (top,) = [cell for cell in library.cells if cell.name == component.name]
    layers = cast(Iterable[Any], LAYER)
    rows = set(pin_layers(layer_key(layer) for layer in layers))
    text_by_pin = {
        layer_key(layer): layer_key(
            getattr(LAYER, layer.name.removesuffix("pin") + "text")
        )
        for layer in layers
        if PdkLayer(*layer_key(layer), LayerPurpose.PIN) in rows
    }
    for port in component.ports:
        info = component.kcl.get_info(port.layer)
        text_layer = text_by_pin.get((info.layer, info.datatype))
        if text_layer:
            top.add(
                gdstk.Label(
                    port.name, port.center, layer=text_layer[0], texttype=text_layer[1]
                )
            )
    return library


def tracer_connectivity(
    chains: Iterable[Iterable[str]],
) -> dict[LayerKey, list[LayerKey]]:
    """Tracer connectivity of a PDK ``connectivity`` (layer-name chains): every 3-chain without Activ."""
    return connectivity(
        tuple(layer_key(getattr(LAYER, name)) for name in chain)
        for chain in map(tuple, chains)
        # ponytail: 2-tuple (direct conductor-conductor) specs are skipped; ihp declares none
        if len(chain) == 3 and "Activdrawing" not in chain
    )


# Tracer connectivity: the PDK's own `connectivity`, minus Activ.
# Activ not traced: S/D would short through the channel (and C/E/B through bipolar diffusions).
# GatPoly kept: MOS gates are GatPoly terminals (poly-resistor heads are Metal1 pads).
# An inductor spiral is one continuous metal path between its pins, so the tracer puts P1/P2 (inductor2) and
# P1/P2/P3 (inductor3) on one net: it is a DC short, as in the deck, which reads the inductor as a device.
LAYER_CONNECTIVITY: dict[LayerKey, list[LayerKey]] = tracer_connectivity(
    pdk_connectivity
)

# ── Templates ───────────────────────────────────────────────────────
PARAMETER_EXTRACTORS: dict[tuple[str, str], Extractor] = {}


def with_extractors(
    templates: list[DeviceTemplate], **fns: Extractor
) -> list[DeviceTemplate]:
    PARAMETER_EXTRACTORS.update(
        {(t.device_name, k): f for t in templates for k, f in fns.items()}
    )
    return templates


def minus_layers(o: LayerRef | ComputedLayer, *layers: LayerRef) -> ComputedLayer:
    for layer in layers:
        o = o - layer
    return op(o)


# IHP deck `mos_exclude`: a gate under any of these is another device, not a MOS.
MOS_EXCLUDE: tuple[LayerRef, ...] = (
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
MOS_EXCLUDE += (Activmask, Recogdiode, Recogesd, IND, INDpin, Substrate, nSDblock)
# svaricap core (deck varicap_core): an n-gate inside NWell over nBuLay (the deck's nwell_iso); see
# VARACTOR_TEMPLATES. SG13CMOS5L, which has no nBuLay, keys it on ThickGateOx instead.
nwell_ngate = minus_layers(
    Activ & GatPoly & NWell, pSD, nSDblock, PWellblock, Recogesd, Recogdiode, Substrate
)


# LV/HV MOS: the deck's gate = Activ & GatPoly minus `mos_exclude`, split by pSD and ThickGateOx.
# nmos also excludes NWell (an n-gate in NWell is the svaricap). Matches std cells and official layouts.
# CONFIDENCE: HIGH
# TODO(https://github.com/gdsfactory/IHP/issues/302): the bulk pin is never drawn: B comes from a ptap1/ntap1 beside the channel.
# TODO(https://github.com/gdsfactory/IHP/issues/302): finger width is rounded to the grid (width=0.5, nf=3 draws 0.495).
# TODO(https://github.com/gdsfactory/IHP/issues/302): multi-finger nmos/pmos(_hv) leave S/D fingers unstrapped (P5; gflvs G1 hides it).
# TODO(gflvs): moscap_n/p are told apart from MOS by a 63/0 text; gflvs can't key on text, so they extract as MOS.
def with_implant(o: ComputedLayer, p: bool, hv: bool) -> ComputedLayer:
    o = (o & pSD) if p else (o - pSD - NWell)
    return (o & ThickGateOx) if hv else (o - ThickGateOx)


def mos_template(name: str, p: bool, hv: bool) -> DeviceTemplate:
    # official svaricaps put pSD over their gate ends: a p-gate touching a varicap core is not a pmos
    # (unclipped core: the official gate ends lie past nBuLay)
    chan = with_implant(minus_layers(Activ & GatPoly, *MOS_EXCLUDE), p, hv) - grow(
        nwell_ngate, VARICAP_PGATE_REACH
    )
    # gates plus thin GatPoly strips just past each gate end, which show the W axis (rf PCells turn gates)
    probe = (GatPoly & grow(chan, 2 * MOS_ENDCAP_PROBE)) - grow(Activ, MOS_ENDCAP_PROBE)
    wl = chan | probe
    # the opposite-type tap: p+ outside the n-well for an nmos, n+ (no pSD) inside it for a pmos
    tap = ((Activ & NWell) - pSD) if p else ((Activ & pSD) - NWell)
    diffusion, tap_diffusion = ("psd_fet", "nsd_fet") if p else ("nsd_fet", "psd_fet")
    return tpl(
        name,
        [
            pin(
                "S/D",
                with_implant(
                    (Metal1 & Activ & grow(chan, MOS_SD_REACH)) - GatPoly, p, hv
                ),
                diffusion,
            ),  # x-ordered S,D,S..
            # GatPoly is traced; the region covers the channel, where the G port sits
            pin("G", GatPoly & grow(chan, MOS_SD_REACH), "poly_con"),
            # the bulk: Metal1 on a ptap1/ntap1 within MOS_TAP_REACH of the channel; none without a tap
            pin("B", Metal1 & tap & grow(chan, MOS_TAP_REACH), tap_diffusion),
        ],
        [
            par("width", wl),
            par("length", wl),
            par("nf", chan),
            # reaches the tap, so B joins the device
            # TODO(gflvs): bbox grouping then merges same-type transistors within 2 * MOS_TAP_REACH
            # (sg13g2_dfrbp_1: 4 nmos + 4 pmos become 1 + 1); needs tap-to-channel "interacting" selection.
            par("glue", grow(chan, MOS_TAP_REACH)),
        ],
    )


def mos_width_length(polys: list[Polygon]) -> tuple[float, float]:
    """(total W, L) from gate fingers plus the thin GatPoly probes past each gate end (W axis)."""
    dims = [(b[1][0] - b[0][0], b[1][1] - b[0][1]) for b in polygon_boxes(polys)]
    probes = [d for d in dims if min(d) < 2 * MOS_ENDCAP_PROBE]
    gates = [d for d in dims if min(d) >= 2 * MOS_ENDCAP_PROBE]
    if not gates:
        return float("nan"), float("nan")
    if not probes:  # no endcap seen: vertical gates (W along y), the IHP default
        return float(sum(dy for _, dy in gates)), float(max(dx for dx, _ in gates))
    length = max(max(d) for d in probes)
    width = sum(dy if abs(dx - length) <= abs(dy - length) else dx for dx, dy in gates)
    return float(width), float(length)


def mos_width(polys: list[Polygon]) -> float:
    """Total gate width over fingers, in either gate orientation."""
    return mos_width_length(polys)[0]


def mos_length(polys: list[Polygon]) -> float:
    """Gate length, in either gate orientation."""
    return mos_width_length(polys)[1]


MOSFET_TEMPLATES = with_extractors(
    [
        mos_template("nmos", False, False),
        mos_template("pmos", True, False),
        mos_template("nmos_hv", False, True),
        mos_template("pmos_hv", True, True),
    ],
    width=mos_width,  # total W over fingers; nf = count
    length=mos_length,
)


# RF MOS: S/D stacked in y; Metal1 gate ring; TIE = guard ring (bulk B).
# Off by default (ENABLE_RF_MOSFET_TEMPLATES): no geometric layer tells RF MOS from MOS.
# TODO(gflvs): the deck recognises RF MOS by a 63/0 "rfnmos"/"rfpmos"(HV) text in the guard ring; gflvs can't
# key on text, so RF MOS extract as nmos/pmos (as KLayout does for our rf PCells, which lack that text).
# TODO(https://github.com/gdsfactory/IHP/issues/302): rfnmos/rfpmos(_hv) PCells don't draw the 63/0 RF text (P2), so the deck reads them as MOS.
# CONFIDENCE: MEDIUM
def rf_region(o: ComputedLayer, p: bool, hv: bool) -> ComputedLayer:
    o = minus_layers(o, *MOS_EXCLUDE, Varicap)
    o = (o & pSD & NWell) if p else (o - pSD - NWell)
    return (o & ThickGateOx) if hv else (o - ThickGateOx)


def rfmos_template(name: str, p: bool, hv: bool) -> DeviceTemplate:
    chan = rf_region(Activ & GatPoly, p, hv)
    sd = (Metal1 & Activ & grow(chan, MOS_SD_REACH)) - GatPoly
    tie = Metal1 & Activ & grow(chan, RF_TIE_REACH)
    return tpl(
        name,
        [
            pin("S/D", (sd & pSD) if p else (sd - pSD)),
            pin("G", (Metal1 & GatPoly & grow(chan, RF_GATE_REACH)) - Activ),
            pin("TIE", (tie - pSD) if p else (tie & pSD)),
        ],
        [
            par("width", chan),
            par("length", chan),
            par("nf", chan),
            par("glue", grow(chan, RF_TIE_REACH)),
        ],
    )


RF_MOSFET_TEMPLATES = with_extractors(
    [
        rfmos_template("rfnmos", False, False),
        rfmos_template("rfpmos", True, False),
        rfmos_template("rfnmos_hv", False, True),
        rfmos_template("rfpmos_hv", True, True),
    ],
    width=dx_sum,
    length=dy_max,
)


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
def npn_template(name: str, seed: ComputedLayer) -> DeviceTemplate:
    return tpl(
        name,
        [
            pin("E", Metal2 & grow(seed, BJT_E_REACH)),
            pin(
                "C",
                (Metal1 & Activ & grow(seed, BJT_REACH))
                - pSD
                - grow(seed, BJT_EMITTER_KEEPOUT),
            ),
            pin("B", (Metal1 & Cont & grow(seed, BJT_REACH)) - Activ),
        ],
        [
            par("emitter_width", seed),
            par("emitter_length", seed),
            par("Nx", seed),
            par("glue", grow(seed, BJT_REACH)),
        ],
    )


def pnp_template(emitter: ComputedLayer, base: ComputedLayer) -> DeviceTemplate:
    """pnpMPA on *emitter* (p+ Activ in the well) with its base on *base* (n+ Activ in the well): PLUS on the
    emitter, MINUS on the base ring, TIE on the p+ collector ring outside the well."""
    return tpl(
        "pnpMPA",
        [
            pin("PLUS", Metal1 & Metal1pin & emitter),
            pin(
                "MINUS",
                (Metal1 & Metal1pin & base & grow(emitter, PNP_BASE_REACH)) - pSD,
            ),
            pin(
                "TIE",
                (Metal1 & Metal1pin & Activ & pSD & grow(emitter, PNP_TIE_REACH))
                - NWell,
            ),
        ],
        [
            par("width", emitter),
            par("length", emitter),
            par("glue", grow(emitter, PNP_TIE_REACH)),
        ],
    )


def pnp_emitter(well: LayerRef | ComputedLayer) -> ComputedLayer:
    """The deck's pnp_mpa_e: p+ Activ in *well*, away from any gate and outside `pnp_exclude`."""
    return minus_layers(
        Activ & pSD & well,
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


HBT_TEMPLATES = with_extractors(
    [
        npn_template("npn13G2", EmWind & Activmask & nSDblock & TRANS),
        npn_template("npn13G2L", (EmWind & Activ & TRANS) - Activmask - nSDblock),
        npn_template("npn13G2V", (EmWiHV & Activ & TRANS) - Activmask - nSDblock),
    ],
    emitter_width=dx_max,
    emitter_length=dy_max,
    Nx=n_columns,
)
# pnpMPA, keyed like the deck's pnp_mpa_e: p+ Activ in NWell & nBuLay, away from any gate and outside
# the deck's `pnp_exclude` layers. Metal1pin gates the terminals (no other marker drawn).
# CONFIDENCE: HIGH
PNP_TEMPLATES = with_extractors(
    [pnp_template(pnp_emitter(NWell & nBuLay), Activ & nBuLay)],
    width=dx_max,
    length=dy_max,
)
BJT_TEMPLATES = HBT_TEMPLATES + PNP_TEMPLATES


# Poly resistors: P1/P2 are the Metal1 pads on the GatPoly heads (ports sit on Metal1pin);
# dy/dx are measured on the PolyRes body between the heads. y-ordered: lower = P2, upper = P1.
# CONFIDENCE: HIGH
# TODO(https://github.com/gdsfactory/IHP/issues/302): the BN (substrate) pin is never drawn.
RESISTOR_TEMPLATES = with_extractors(
    [
        tpl(
            name,
            [pin("P2/P1", Metal1 & head)],
            [
                par("dy", body - GatPoly),
                par("dx", body - GatPoly),
                par("glue", grow(body - GatPoly, RES_REACH)),
            ],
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
    ],
    dy=dy_max,
    dx=dx_max,
)


# MIM caps, keyed like the deck (cap_derivations.lvs): MIM between TopMetal1 and Metal5, rfcmim when
# PWellblock covers it, never under IND/INDpin. w/l are the MIM extents (deck `calc_cmim_params`):
# cmim w = x, l = y; rfcmim swaps them (l = x, w = y).
# cmim CONFIDENCE: HIGH; rfcmim CONFIDENCE: MEDIUM (the PCell is flattened, so gflvs sees its cmim core)
# TODO(https://github.com/gdsfactory/IHP/issues/302): the PCell draws MIM 0.72 um larger than its width/length arguments (P4).
def mim_template(name: str, seed: ComputedLayer) -> DeviceTemplate:
    terms = [
        pin("PLUS", TopMetal1 & seed),
        # the MINUS port sits on the Metal5 overhang outside MIM
        pin("MINUS", Metal5 & grow(seed, CAP_PLATE_REACH)),
    ]
    if name == "rfcmim":
        terms.append(pin("BN", Metal1 & Activ & pSD & grow(seed, CAP_TIE_REACH)))
    return tpl(
        name,
        terms,
        [
            par("width", seed),
            par("length", seed),
            par(
                "glue",
                grow(seed, CAP_TIE_REACH if name == "rfcmim" else CAP_PLATE_REACH),
            ),
        ],
    )


MIM_SEED = MIM - IND - INDpin
MIM_TEMPLATES = with_extractors(
    [mim_template("cmim", MIM_SEED - PWellblock)], width=dx_max, length=dy_max
) + with_extractors(
    [mim_template("rfcmim", MIM_SEED & PWellblock)], width=dy_max, length=dx_max
)


def mom_templates(top_metal: LayerRef) -> list[DeviceTemplate]:
    """cmomi (Recog.mom) and cmomf (Recog.momf): PLUS/MINUS are the two combs on *top_metal*, x-ordered
    (PLUS on the left), where the PyCell puts its pins. Below the top metal each comb row is its own piece,
    joined to the top comb by vias, so only the top metal names the terminals."""
    # ponytail: keyed on the PCell's default top metal; a cmomi/cmomf with a lower `topmetal` extracts
    # without terminals. Key every metal (one template per top metal) if such caps show up.
    return [
        tpl(
            name,
            [pin("PLUS/MINUS", top_metal & marker)],
            [par("glue", marker)],
        )
        for name, marker in (("cmomi", Recogmom), ("cmomf", Recogmomf))
    ]


# MOM caps, keyed like the deck's cap_cmomi/cap_cmomf markers (Recog.mom 99/39, Recog.momf 99/40).
# CONFIDENCE: MEDIUM (top-metal combs only)
MOM_TEMPLATES = mom_templates(Metal5)
CAPACITOR_TEMPLATES = MIM_TEMPLATES + MOM_TEMPLATES


def svaricap_template(channel: ComputedLayer) -> DeviceTemplate:
    """svaricap on *channel*, the deck's varicap_core: G1/G2 are the Metal1 gate straps below/above the
    channel (y-ordered), W the Metal1 well-contact pad beside it, as the PyCell's pins. The ``bn`` substrate pin
    of ``sg13_hv_svaricap`` is not drawn (gflvs has no substrate net, R6)."""
    pads = Metal1 & Metal1pin & grow(channel, VARICAP_REACH)
    return tpl(
        "svaricap",
        [
            pin("G1/G2", pads & GatPoly),
            pin("W", pads - grow(GatPoly, VARICAP_GATE_KEEPOUT)),
        ],
        [
            par("width", channel),
            par("length", channel),
            par("nf", channel),
            par("glue", grow(channel, VARICAP_REACH)),
        ],
    )


# svaricap, keyed like the deck's varicap_core: an n-gate (Activ & GatPoly, no pSD) inside NWell & nBuLay.
# CONFIDENCE: MEDIUM
# TODO(gflvs): the deck measures on the 63/0 "SVaricap" text region; gflvs can't key on text.
VARACTOR_TEMPLATES = with_extractors(
    [svaricap_template(nwell_ngate & nBuLay)], width=dy_sum, length=dx_max
)


# ESD clamp, keyed like the deck's nmoscl (esd_derivations.lvs): gates inside Recogesd. ESD diodes have
# Recogesd but no gate. PAD on Metal2 (-> VDD), GND on Metal1 (-> VSS).
# CONFIDENCE: LOW (length not drawn)
# TODO(https://github.com/gdsfactory/IHP/issues/302): GatPoly covers all of Activ, one Metal1 spans S and D, and the Metal2 PAD has no Via1;
# no 63/0 "nmoscl_2" text, so the deck skips it (P3).
# TODO(gflvs): the deck tells nmoscl_2/_4 apart by a 63/0 text; gflvs can't key on text.
ESD_GATE = Activ & GatPoly & Recogesd
ESD_TEMPLATES = with_extractors(
    [
        tpl(
            "esd_nmos",
            [
                pin("PAD", Metal2 & Recogesd & grow(ESD_GATE, ESD_REACH)),
                pin("GND", Metal1 & Recogesd & grow(ESD_GATE, ESD_REACH)),
            ],
            [
                par("width", ESD_GATE),
                par("nf", ESD_GATE),
                par("glue", grow(ESD_GATE, ESD_REACH)),
            ],
        )
    ],
    width=dy_sum,
)


# Inductors: pins are TopMetal1/TopMetal2 & INDpin & IND. Both PCells are the upstream octagon spirals (XOR 0):
# inductor2 puts P1/P2 on its TopMetal2 feeds, inductor3 P1/P2 on TopMetal1 feeds and its P3 centre tap on
# TopMetal2; both draw the LA/LB(/LC) texts on IND.text (27/25).
# inductor2 CONFIDENCE: LOW (turns=1 only); inductor3 CONFIDENCE: MEDIUM
# TODO(https://github.com/gdsfactory/IHP/issues/302): inductor2(turns=2) draws the same three-port geometry as inductor3 and is classified as it.
# TODO(gflvs): the deck tells inductor2 from inductor3 by the LA/LB/LC texts; gflvs can't key on text, so
# inductor3 also matches inductor2 (an inductor2 part with NaN width/space, R3, not fixed).
TM1_PINS = TopMetal1 & INDpin & IND
IND2_PINS = (TopMetal2 & INDpin & IND) - grow(TM1_PINS, IND_TAP_REACH)
# inductor2 (turns=1) parameters are measured on the PCell geometry: its P1/P2 pins are width x width squares
# `space` apart, and the spiral's TopMetal2 ring spans diameter + 2 * width across its vertical flat sides.
IND_RING_PROBE = (
    0.001  # half-width of the vertical cut through the ring's top flat side
)


def ind_diameter(polys: list[Polygon]) -> float:
    """Inner diameter: the ring's x extent minus its two sides, each as thick as its top flat side."""
    x_min, y_min, x_max, y_max = shapely.total_bounds(polys)
    x_mid, probe = (x_min + x_max) / 2, IND_RING_PROBE / DBU
    # the cut misses the leads, which leave the gap `space` at the ring's centre line
    cut = shapely.union_all(polys) & shapely.box(
        x_mid - probe, y_min, x_mid + probe, y_max
    )
    return (x_max - x_min) * DBU - 2 * dy_max(list(shapely.get_parts(cut)))


INDUCTOR_TEMPLATES = with_extractors(
    [
        tpl(
            "inductor2",
            [pin("P1/P2", IND2_PINS)],
            [
                par("width", IND2_PINS),
                par("space", IND2_PINS),
                par("diameter", TopMetal2 & IND),
            ],
        )
    ],
    width=dx_max,
    space=x_gap,
    diameter=ind_diameter,
) + [
    tpl(
        "inductor3",
        [
            pin("P3", TopMetal2 & INDpin & IND & grow(TM1_PINS, IND_TAP_REACH)),
            pin("P1/P2", TM1_PINS),
        ],
        [par("glue", grow(TM1_PINS, IND_TAP_REACH))],
    ),
]


def pad_diameter(
    polys: list[Polygon], geometry_by_layer: dict[LayerKey, Any] | None = None
) -> float:
    """A pad's diameter: the smaller bbox side of its dfpad / dfpad.sbump (from the cell's galvanic polygons,
    those touching *polys*) where drawn, else of *polys*, the pad metal near the opening. The smaller side keeps a
    lead along one axis from widening a dfpad-less pad."""
    # ponytail: a dfpad-less pad (circle, probepad) still widens under a lead along its short side or leads on
    # both axes within BONDPAD_REACH of the opening; measure the opening's inscribed box if such layouts show up
    if not polys:
        return float("nan")
    region = shapely.union_all(polys)
    markers = [
        polygon
        for layer in (layer_key(LAYER.dfpaddrawing), layer_key(LAYER.dfpadsbump))
        for polygon in (geometry_by_layer or {}).get(layer, ())
        if polygon.intersects(region)
    ]
    (x0, y0), (x1, y1) = polygons_bbox(markers or polys)
    return float(min(x1 - x0, y1 - y0))


def bondpad_templates(top_metal: LayerRef) -> list[DeviceTemplate]:
    """bondpad: PAD is *top_metal* under the passivation opening, which every shape draws (a circle pad
    draws no dfpad, as upstream).

    Its diameter (:func:`pad_diameter`) is the smaller bbox side of the dfpad / dfpad.sbump where drawn, else of
    the pad metal within BONDPAD_REACH of the opening (circle and probe pads draw no dfpad; every enclosure, 2.1
    um, 10 um flip chip or a probepad's ``pass_encl``, is inside the reach). The parameter region also reads the
    dfpad layers so that they are among the galvanic polygons the extractor gets.

    It keys on *top_metal* & Passiv alone, so any other passivation opening over the top metal (a user's probe
    window) also extracts as a bondpad.
    """
    pad_extent = (
        L(LAYER.dfpaddrawing)
        | L(LAYER.dfpadsbump)
        | (top_metal & grow(Passiv, BONDPAD_REACH))
    )
    return with_extractors(
        [
            tpl(
                "bondpad",
                [pin("PAD", top_metal & Passiv)],
                [par("diameter", pad_extent)],
            )
        ],
        diameter=pad_diameter,
    )


# Bondpad: pad on TopMetal2 (-> PAD).
# CONFIDENCE: MEDIUM
PAD_TEMPLATES = bondpad_templates(TopMetal2)


# Antenna diodes, keyed like the deck's antenna_d_mk: Recogdiode minus `antenna_d_exc` (schottky draws
# nSDblock/SalBlock/PWellblock, ESD diodes draw Recogesd). No ports in the PCells; terminal named by SPICE
# pin, the other pin is the implicit substrate (dantenna) or well (dpantenna).
# CONFIDENCE: MEDIUM
ANTENNA_REGION = minus_layers(
    Activ & Recogdiode,
    *(PWellblock, SalBlock, nSDblock, GatPoly, nSD, TRANS, EmWind, EmWiHV, PolyRes),
    *(EXTBlock, RES, Activmask, Recogesd, IND, INDpin, Substrate),
)
DANTENNA_REGION = ANTENNA_REGION - pSD - NWell
DPANTENNA_REGION = ANTENNA_REGION & pSD & NWell
ANTENNA_TEMPLATES = with_extractors(
    [
        tpl(
            "dantenna",
            [pin("2", Metal1 & DANTENNA_REGION)],
            [par("width", DANTENNA_REGION), par("length", DANTENNA_REGION)],
        ),
        tpl(
            "dpantenna",
            [pin("1", Metal1 & DPANTENNA_REGION)],
            [par("width", DPANTENNA_REGION), par("length", DPANTENNA_REGION)],
        ),
    ],
    width=dx_max,
    length=dy_max,
)

# schottky_nbl1, keyed like the deck's schottky_mk: the Schottky window (Recogdiode & ThickGateOx & PWellblock &
# nBuLay & SalBlock & nSDblock). PLUS = the Metal2 anode strap over it, MINUS = the Metal1 n+ ring in the
# NWell around it, TIE = the Metal1 strips on the p+ guard ring outside the NWell (the PyCell's pins).
# CONFIDENCE: MEDIUM
schottky_window = Recogdiode & ThickGateOx & PWellblock & nBuLay & SalBlock & nSDblock
SCHOTTKY_TEMPLATES = [
    tpl(
        "schottky_nbl1",
        [
            pin("PLUS", Metal2 & grow(schottky_window, SCHOTTKY_REACH)),
            pin(
                "MINUS",
                (Metal1 & Activ & NWell & grow(schottky_window, SCHOTTKY_REACH))
                - nSDblock,
            ),
            pin(
                "TIE",
                (Metal1 & Activ & pSD & grow(schottky_window, SCHOTTKY_TIE_REACH))
                - NWell,
            ),
        ],
        [par("glue", grow(schottky_window, SCHOTTKY_TIE_REACH))],
    )
]

# isolbox, keyed like the deck's isolbox_1: an n+ Activ ring in NWell over nBuLay inside Recogdiode, minus
# the Schottky window. I is the ring (the PyCell's Activ pin; the deck's I = nBuLay). The deck's S (isolated
# p-well) and BN (substrate) are not drawn as ports, so the template has only I; Activ is not traced, so I
# lands on no net.
# CONFIDENCE: LOW
isolbox_ring = (
    minus_layers(
        Activ & NWell & nBuLay & Recogdiode, pSD, ThickGateOx, SalBlock, nSDblock
    )
    - PWellblock
)
ISOLBOX_TEMPLATES = [
    tpl("isolbox", [pin("I", isolbox_ring)], [par("glue", isolbox_ring)])
]
DIODE_TEMPLATES = ANTENNA_TEMPLATES + SCHOTTKY_TEMPLATES + ISOLBOX_TEMPLATES

# Templates whose terminals cannot gate on a marker, with the reason.
NO_MARKER_TEMPLATES: frozenset[str] = frozenset(
    # RF MOS draw no marker, and Metal1pin covers only the port fingers (nf>1 would lose S/D fingers)
    {"rfnmos", "rfpmos", "rfnmos_hv", "rfpmos_hv"}
    # the deck keys MOS on the gate itself (Activ & GatPoly), not on HeatTrans; std cells draw no marker
    | {"nmos", "pmos", "nmos_hv", "pmos_hv"}
)

# via cells are nets, never devices: gflvs names a cell's class by its kfactory function name
PASSTHROUGH_TEMPLATES: list[DeviceTemplate] = [
    passthrough_template_from_name(name)
    for name in ("via_stack", "via_array", "via_stack_with_pads")
]


def template_groups() -> list[tuple[bool, list[DeviceTemplate]]]:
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


# the default-enabled templates (DEFAULT_LVS_CONFIG's), passthroughs last
DEVICE_TEMPLATES: list[DeviceTemplate] = [
    t for on, group in template_groups() if on for t in group
] + PASSTHROUGH_TEMPLATES


def template_layers(templates: Iterable[DeviceTemplate]) -> frozenset[LayerKey]:
    """Every leaf layer read by any terminal or parameter op of ``templates``."""
    return frozenset(
        layer
        for t in templates
        for x in (*t.device_terminal_template, *t.device_parameter_template)
        for layer in leaf_layers(x.computed_layer)
    )


def build_lvs_config(
    templates: list[DeviceTemplate] | None = None,
    layer_connectivity: dict[LayerKey, list[LayerKey]] | None = None,
    name_nets_from_pins: bool = False,
) -> LvsConfig:
    """Build an LvsConfig from the module flags, read at call time.

    Args:
        templates: device templates (passthroughs excluded) instead of the
            flag-enabled groups; another flavour passes its own.
        layer_connectivity: tracer connectivity instead of ``LAYER_CONNECTIVITY``.
        name_nets_from_pins: declare the metal pin layers (:func:`pin_layers`), so the top cell's labelled
            pins name their nets; every top-level pin polygon then needs a label (:func:`label_ports`). No
            effect with ``ENABLE_ELECTRICAL_TRACING`` off: a pin lands only on a traced metal.
    """
    if templates is None:
        templates = [t for on, group in template_groups() if on for t in group]
    if layer_connectivity is None:
        layer_connectivity = LAYER_CONNECTIVITY
    # pin layers are logical: they stay out of galvanic_layers and layer_connectivity, and land on the traced
    # metal of their number, so with tracing off there is nothing to declare (gflvs would raise ValueError)
    declared_pins = (
        pin_layers(layer_connectivity)
        if name_nets_from_pins and ENABLE_ELECTRICAL_TRACING
        else ()
    )
    templates = (
        list(templates) if ENABLE_DEVICE_EXTRACTION else []
    ) + PASSTHROUGH_TEMPLATES
    if not ENABLE_PARAMETER_CHECK:
        blackboxed = []
        for t in templates:
            t2 = DeviceTemplate()
            t2.CopyFrom(t)
            t2.properties[DEVICE_TEMPLATE_BLACKBOX_PROPERTY] = "true"
            blackboxed.append(t2)
        templates = blackboxed
    # routing metals, vias and GatPoly only: Activ/PolyRes/plates stay out or they short devices
    galvanic_layers = (
        frozenset(layer_connectivity) if ENABLE_ELECTRICAL_TRACING else frozenset()
    )
    return LvsConfig(
        device_templates=templates,
        # TODO(gflvs): no substrate net (R6). The deck puts bulk/BN/TIE on one substrate net; here
        # `net_to_computed_layer_map` stays empty: only MOS have a bulk terminal (B), and only beside a drawn tap.
        # gflvs requires the same layer_connectivity on the tracer and the electrical policies
        netlist_tracer_config=NetlistTracerConfig(
            layer_connectivity=layer_connectivity
        ),
        # declared pin layers (datatype 2) name the nets from their labels, else gflvs numbers them
        electrical_connectivity_policies=ElectricalConnectivityPolicies(
            galvanic_layers=galvanic_layers,
            layer_connectivity=layer_connectivity,
            pin_layers=declared_pins,
        ),
        electrical_device_extraction_config=ElectricalDeviceExtractionConfig(
            galvanic_drawing_layers=template_layers(templates),
            parameter_extractors=PARAMETER_EXTRACTORS,
            dbu=DBU,
        ),
        parameter_relative_tolerance=PARAMETER_RELATIVE_TOLERANCE,
        run_mode=LvsRunMode.LVS_RUN_MODE_HIERARCHICAL
        if HIERARCHICAL_RUN
        else LvsRunMode.LVS_RUN_MODE_FLAT,
        database_units=DBU,
    )


DEFAULT_LVS_CONFIG = build_lvs_config()
PIN_NAMED_LVS_CONFIG = build_lvs_config(name_nets_from_pins=True)
