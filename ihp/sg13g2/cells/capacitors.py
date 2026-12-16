"""Capacitor components for IHP PDK."""

import math
import warnings
from typing import Literal

import gdsfactory as gf
from gdsfactory import Component
from gdsfactory.add_pins import add_electrical_pins
from gdsfactory.typings import LayerSpec
from kfactory.schematic import DSchematic

from ihp.common.circulax import with_circulax_models
from ihp.sg13g2 import tech
from ihp.sg13g2.cells.antennas import GridFix, add_box, add_metal1_port
from ihp.sg13g2.cells.bjt_transistors import contactArray
from ihp.sg13g2.tech import CbCapCalc

_XS = "metal1_routing"


def snap_to_grid(p, grid: float = 0.005):
    return round(p / grid) * grid


# TODO: snap dims to grid


MOM_METALS = {m: f"Metal{m}" for m in range(1, 6)}
MOM_VIAS = {v: f"Via{v}" for v in range(1, 5)}


def mom_check_metals(name: str, mmin: int, mmax: int) -> int:
    """Validate the metal range; like upstream, mmax < mmin becomes mmin."""
    for label, m in (("mmin", mmin), ("mmax", mmax)):
        if m not in MOM_METALS:
            raise ValueError(f"{name} {label}={m} not in 1..5")
    return max(mmin, mmax)


def schematic_for_mom(model: str, params: dict[str, str]) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "PLUS", "side": "left", "type": "electric"},
        {"name": "MINUS", "side": "right", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": model,
            "spice_type": "SUBCKT",
            "library": f"ihp/sg13g2/models/spice/ngspice/{model}.lib",
            "sections": [],
            "port_order": ["PLUS", "MINUS"],
            "params": {
                "w": "width * 1e-6",
                "l": "length * 1e-6",
                "mmin": "mmin",
                "mmax": "mmax",
                "subblock": "int(subblock)",
            }
            | params,
        },
    ]
    s.create_port(name="PLUS", cross_section=_XS, x=-1, y=0, orientation=180)
    s.create_port(name="MINUS", cross_section=_XS, x=1, y=0, orientation=0)
    return s


def cmomi_schematic(
    width: float = 5.0,
    length: float = 5.0,
    mmin: int = 1,
    mmax: int = 5,
    feed: Literal["double", "same", "none"] = "double",
    subblock: bool = False,
) -> DSchematic:
    return schematic_for_mom("cap_cmomi", {"feed": "feed"})


# Upstream cmomi geometry (um)
CMOMI_UC_X, CMOMI_UC_Y = 0.84, 0.89  # unit cell
CMOMI_FINGER_W = CMOMI_T_BAR = 0.21  # finger and bar width
CMOMI_VIA = 0.19  # V1_a
CMOMI_TOOTH_VIA_OFF = CMOMI_VIA + 0.22  # V1_a + V1_b
CMOMI_TOOTH_EXT = CMOMI_UC_Y - CMOMI_T_BAR / 2.0 - 0.21  # - Mn_b
CMOMI_X_DOWN = 0.42
CMOMI_BAR_OVERHANG = 0.05
CMOMI_FEED_GAP, CMOMI_FEED_PAD_W = 0.30, 0.60
CMOMI_FEED_EXT = CMOMI_FEED_GAP + CMOMI_FEED_PAD_W
CMOMI_LANDING_PAD = 0.31
CMOMI_SAME_PAD_GAP, CMOMI_SAME_PAD_W = 0.30, 0.90
CMOMI_FEED_EXT_SAME = CMOMI_SAME_PAD_GAP + CMOMI_SAME_PAD_W
MOM_PIN_W = 0.2  # Mn_a


@gf.cell(schematic_function=cmomi_schematic, tags=["IHP", "capacitor", "mom"])
def cmomi(
    width: float = 5.0,
    length: float = 5.0,
    mmin: int = 1,
    mmax: int = 5,
    feed: Literal["double", "same", "none"] = "double",
    subblock: bool = False,
) -> Component:
    """Upstream ``cmomi`` PCell: interdigitated MoM capacitor (``cap_cmomi``).

    Brick-staggered teeth on a 0.84 x 0.89 um unit cell, drawn on every metal
    ``mmin``..``mmax`` and via-stacked; the cell is centred on the origin.

    Args:
        width: requested Y extent in um; drawn as rows of 0.89 um.
        length: requested X extent (finger length) in um; drawn in 0.84 um steps.
        mmin: bottom metal, 1..5.
        mmax: top metal, 1..5 (raised to ``mmin`` when lower).
        feed: ``"double"`` (PLUS pad left, MINUS pad right), ``"same"``
            (stacked left pads on ``mmax`` and the metal below; needs
            ``mmax > mmin``) or ``"none"`` (bare array, not a 2-terminal
            device).
        subblock: add a PWell.block substrate isolation box.

    Note:
        Ports ``PLUS``/``MINUS`` sit on upstream's pin boxes on the top
        metal (``same``: MINUS on the metal below it).
    """
    m_top = mom_check_metals("cmomi", mmin, mmax)
    m_bot = mmin
    if feed not in ("double", "same", "none"):
        raise ValueError(f"cmomi feed={feed!r} not in double/same/none")
    nx = max(1, int(length / CMOMI_UC_X + 1e-6))
    ny = max(1, int(width / CMOMI_UC_Y + 1e-6) - 1) + 1
    dev_w = GridFix(nx * CMOMI_UC_X)
    dev_l = GridFix(ny * CMOMI_UC_Y)
    oy = -(ny * CMOMI_UC_Y) / 2.0
    if feed == "same":
        ox = -((-CMOMI_FEED_EXT_SAME) + (dev_w + CMOMI_BAR_OVERHANG)) / 2.0
    else:
        ox = -dev_w / 2.0
    sub = m_top - 1 if m_top > m_bot else m_top
    c = Component()

    def fixed(x0: float, y0: float, x1: float, y1: float):
        return GridFix(x0 + ox), GridFix(y0 + oy), GridFix(x1 + ox), GridFix(y1 + oy)

    def paint(layer: str, x0: float, y0: float, x1: float, y1: float) -> None:
        add_box(c, f"{layer}drawing", *fixed(x0, y0, x1, y1))

    def bar_x_range(m: int, j: int) -> tuple[float, float]:
        if feed == "double":
            if j % 2 == 0:
                return -CMOMI_FEED_EXT, dev_w + CMOMI_BAR_OVERHANG
            return -CMOMI_BAR_OVERHANG, dev_w + CMOMI_FEED_EXT
        if feed == "same" and (
            (j % 2 == 0 and m == m_top) or (j % 2 == 1 and m == sub)
        ):
            return -CMOMI_FEED_EXT_SAME, dev_w + CMOMI_BAR_OVERHANG
        return -CMOMI_BAR_OVERHANG, dev_w + CMOMI_BAR_OVERHANG

    half_bar = CMOMI_T_BAR / 2.0
    for m in range(m_bot, m_top + 1):
        metal = MOM_METALS[m]
        for j in range(ny + 1):
            yc = j * CMOMI_UC_Y
            x_l, x_r = bar_x_range(m, j)
            paint(metal, x_l, yc - half_bar, x_r, yc + half_bar)
        for i in range(nx):
            for j in range(ny):
                x_l = i * CMOMI_UC_X
                paint(
                    metal,
                    x_l,
                    j * CMOMI_UC_Y,
                    x_l + CMOMI_FINGER_W,
                    j * CMOMI_UC_Y + CMOMI_TOOTH_EXT,
                )
                x_l = i * CMOMI_UC_X + CMOMI_X_DOWN
                paint(
                    metal,
                    x_l,
                    (j + 1) * CMOMI_UC_Y - CMOMI_TOOTH_EXT,
                    x_l + CMOMI_FINGER_W,
                    (j + 1) * CMOMI_UC_Y,
                )

    half_via = CMOMI_VIA / 2.0

    def via(layer: str, xc: float, yc: float) -> None:
        paint(layer, xc - half_via, yc - half_via, xc + half_via, yc + half_via)

    half_fw = CMOMI_FINGER_W / 2.0
    for v in range(m_bot, m_top):
        for i in range(nx):
            for j in range(ny):
                xc = i * CMOMI_UC_X + half_fw
                via(MOM_VIAS[v], xc, j * CMOMI_UC_Y)
                via(MOM_VIAS[v], xc, j * CMOMI_UC_Y + CMOMI_TOOTH_VIA_OFF)
                xc = i * CMOMI_UC_X + CMOMI_X_DOWN + half_fw
                via(MOM_VIAS[v], xc, (j + 1) * CMOMI_UC_Y)
                via(MOM_VIAS[v], xc, (j + 1) * CMOMI_UC_Y - CMOMI_TOOTH_VIA_OFF)

    pad_y = None
    plus_cx = (-CMOMI_FEED_EXT + -CMOMI_FEED_GAP) / 2.0
    minus_cx = dev_w + (CMOMI_FEED_GAP + CMOMI_FEED_EXT) / 2.0
    if feed == "double":
        feed_width = ny * CMOMI_UC_Y + 0.64
        mid = (ny * CMOMI_UC_Y) / 2.0
        pad_y = (mid - feed_width / 2.0, mid + feed_width / 2.0)
        top = MOM_METALS[m_top]
        paint(top, -CMOMI_FEED_EXT, pad_y[0], -CMOMI_FEED_GAP, pad_y[1])
        paint(top, dev_w + CMOMI_FEED_GAP, pad_y[0], dev_w + CMOMI_FEED_EXT, pad_y[1])
        half_lp = CMOMI_LANDING_PAD / 2.0
        for j in range(ny + 1):
            xc = plus_cx if j % 2 == 0 else minus_cx
            yc = j * CMOMI_UC_Y
            for v in range(m_bot, m_top):
                via(MOM_VIAS[v], xc, yc)
            for m in range(m_bot, m_top):
                paint(
                    MOM_METALS[m],
                    xc - half_lp,
                    yc - half_lp,
                    xc + half_lp,
                    yc + half_lp,
                )
    elif feed == "same":
        pad_y = (-CMOMI_T_BAR, ny * CMOMI_UC_Y + CMOMI_T_BAR)
        for m in (m_top, sub):
            paint(
                MOM_METALS[m],
                -CMOMI_FEED_EXT_SAME,
                pad_y[0],
                -CMOMI_SAME_PAD_GAP,
                pad_y[1],
            )

    y_lo, y_hi = 0.0, dev_l
    if feed == "double":
        x_lo, x_hi = -CMOMI_FEED_EXT, dev_w + CMOMI_FEED_EXT
    elif feed == "same":
        x_lo, x_hi = -CMOMI_FEED_EXT_SAME, dev_w + CMOMI_BAR_OVERHANG
    else:
        x_lo, x_hi = -CMOMI_BAR_OVERHANG, dev_w + CMOMI_BAR_OVERHANG
    if pad_y is not None:
        y_lo, y_hi = min(y_lo, pad_y[0]), max(y_hi, pad_y[1])
    for layer in ("Recogmom", "NoMetFillerdrawing") + (
        ("PWellblock",) if subblock else ()
    ):
        add_box(c, layer, *fixed(x_lo, y_lo, x_hi, y_hi))

    top_pin = f"{MOM_METALS[m_top]}pin"
    h = CMOMI_T_BAR / 2.0
    p = MOM_PIN_W / 2.0
    if feed == "double":
        cy = (pad_y[0] + pad_y[1]) / 2.0
        add_metal1_port(
            c, "PLUS", *fixed(plus_cx - p, cy - h, plus_cx + p, cy + h), top_pin
        )
        add_metal1_port(
            c, "MINUS", *fixed(minus_cx - p, cy - h, minus_cx + p, cy + h), top_pin
        )
    elif feed == "same":
        cx = (-CMOMI_FEED_EXT_SAME + -CMOMI_SAME_PAD_GAP) / 2.0
        cy = (ny * CMOMI_UC_Y) / 2.0
        box = fixed(cx - p, cy - h, cx + p, cy + h)
        add_metal1_port(c, "PLUS", *box, top_pin)
        add_metal1_port(c, "MINUS", *box, f"{MOM_METALS[sub]}pin")
    else:
        add_metal1_port(c, "PLUS", *fixed(0.0, -h, MOM_PIN_W, h), top_pin)
        add_metal1_port(
            c,
            "MINUS",
            *fixed(dev_w - MOM_PIN_W, ny * CMOMI_UC_Y - h, dev_w, ny * CMOMI_UC_Y + h),
            top_pin,
        )
    c.add_label(
        "cap_cmomi",
        position=(GridFix(dev_w / 2.0 + ox), GridFix(ny * CMOMI_UC_Y / 2.0 + oy)),
        layer="TEXTdrawing",
    )
    c.info["model"] = "cap_cmomi"
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


def cmomf_schematic(
    width: float = 5.0,
    length: float = 5.0,
    mmin: int = 1,
    mmax: int = 5,
    subblock: bool = False,
) -> DSchematic:
    return schematic_for_mom("cap_cmomf", {})


# Upstream cmomf per-metal rules: min width, min space, wide-metal threshold,
# extra space for wide metal.
CMOMF_RULES = {
    1: (0.16, 0.18, 0.30, 0.04),
    2: (0.20, 0.21, 0.39, 0.03),
    3: (0.20, 0.21, 0.39, 0.03),
    4: (0.20, 0.21, 0.39, 0.03),
    5: (0.20, 0.21, 0.39, 0.03),
}
CMOMF_VIA, CMOMF_VIA_SPACE = 0.19, 0.22  # V1_a, V1_b
CMOMF_VIA_WIDTH = 0.20  # via cut + 2 * Mn_c
CMOMF_VIA1_BOT_ENC = 0.005  # V1_c - Mn_c


def cmomf_via_array(
    c: Component, layer: str, llx: float, lly: float, urx: float, ury: float
) -> None:
    """Upstream ``cmomf._paint_via_array``: centred via array in the box."""
    pitch = CMOMF_VIA + CMOMF_VIA_SPACE
    w, h = urx - llx, ury - lly
    if w < CMOMF_VIA or h < CMOMF_VIA:
        return
    nx = max(1, int((w - CMOMF_VIA) / pitch) + 1)
    ny = max(1, int((h - CMOMF_VIA) / pitch) + 1)
    x0 = llx + (w - ((nx - 1) * pitch + CMOMF_VIA)) / 2.0
    y0 = lly + (h - ((ny - 1) * pitch + CMOMF_VIA)) / 2.0
    for i in range(nx):
        for j in range(ny):
            vx = GridFix(x0 + i * pitch)
            vy = GridFix(y0 + j * pitch)
            add_box(c, layer, vx, vy, GridFix(vx + CMOMF_VIA), GridFix(vy + CMOMF_VIA))


def cmomf_pin_box(
    rect: tuple[float, float, float, float], side: str
) -> tuple[float, float, float, float]:
    """Upstream ``cmomf._pin_box``: a pin box inside ``rect`` on ``side``."""
    llx, lly, urx, ury = rect
    w = min(MOM_PIN_W, urx - llx)
    h = min(MOM_PIN_W, ury - lly)
    if side == "left":
        x0, y0 = llx, (lly + ury) / 2.0 - h / 2.0
    else:
        x0, y0 = (llx + urx) / 2.0 - w / 2.0, ury - h
    x0 = max(llx, GridFix(x0))
    y0 = max(lly, GridFix(y0))
    return x0, y0, min(urx, GridFix(x0 + w)), min(ury, GridFix(y0 + h))


@gf.cell(schematic_function=cmomf_schematic, tags=["IHP", "capacitor", "mom"])
def cmomf(
    width: float = 5.0,
    length: float = 5.0,
    mmin: int = 1,
    mmax: int = 5,
    subblock: bool = False,
) -> Component:
    """Upstream ``cmomf`` PCell: fringe (finger) MoM capacitor (``cap_cmomf``).

    Every metal ``mmin``..``mmax`` carries a finger comb pair; the finger
    direction alternates per layer. Origin is the lower-left corner.

    Args:
        width: Y extent in um (snapped to the 5 nm grid).
        length: X extent in um (snapped to the 5 nm grid).
        mmin: bottom metal, 1..5.
        mmax: top metal, 1..5 (raised to ``mmin`` when lower).
        subblock: add a PWell.block substrate isolation box.

    Note:
        Ports on the top metal: ``PLUS`` on the left bar, ``MINUS`` on the top
        bar, as upstream's pins.
    """
    mmax = mom_check_metals("cmomf", mmin, mmax)
    dx, dy = GridFix(length), GridFix(width)
    c = Component()
    last = {"l": 0.0, "r": 0.0, "t": 0.0, "b": 0.0}
    orient = 0  # 0: fingers along Y, 1: fingers along X
    for m in range(mmin, mmax + 1):
        mw, ms, widem, extras = CMOMF_RULES[m]
        msxl = msxr = msxt = msxb = 0.0
        viaw1 = CMOMF_VIA_WIDTH
        viabe1 = CMOMF_VIA1_BOT_ENC if m == 2 else 0.0
        pitch = mw + ms
        if m == 1:
            edge = CMOMF_VIA_WIDTH + 2 * CMOMF_VIA1_BOT_ENC if mmax >= 2 else mw
        elif m == 2:
            edge = mw + viabe1 if mmin == 1 else CMOMF_VIA_WIDTH
        else:
            edge = CMOMF_VIA_WIDTH
        edgel = edger = edget = edgeb = edge

        if orient == 0:
            nf = max(0, int((dx - (edgel + edger + ms)) / pitch))
            delta = (dx - (nf * pitch + ms + edgel + edger)) / 2.0
            edgel += delta
            edger += delta
            if edgel > widem:
                msxl = extras
                edgel -= msxl
            if edger > widem:
                msxr = extras
                edger -= msxr
        else:
            nf = max(0, int((dy - (edget + edgeb + ms)) / pitch))
            delta = (dy - (nf * pitch + ms + edget + edgeb)) / 2.0
            edget += delta
            edgeb += delta
            if edget > widem:
                msxt = extras
                edget -= msxt
            if edgeb > widem:
                msxb = extras
                edgeb -= msxb

        if m > mmin:
            maxel, maxer = max(edgel, last["l"]), max(edger, last["r"])
            maxeb, maxet = max(edgeb, last["b"]), max(edget, last["t"])
            via = f"{MOM_VIAS[m - 1]}drawing"
            llx, urx = GridFix(maxel + pitch), GridFix(dx - (maxer + pitch))
            lly = GridFix(viabe1)
            if urx > llx:
                cmomf_via_array(c, via, llx, lly, urx, GridFix(lly + viaw1))
            lly, ury = GridFix(maxeb + ms), GridFix(dy - (maxet + pitch))
            llx = GridFix(viabe1)
            if ury - lly < viaw1:
                ury = GridFix(lly + viaw1)
            if ury > lly:
                cmomf_via_array(c, via, llx, lly, GridFix(llx + viaw1), ury)
            lly, ury = GridFix(maxeb + pitch), GridFix(dy - (maxet + ms))
            urx = GridFix(dx - viabe1)
            if ury > lly:
                cmomf_via_array(c, via, GridFix(urx - viaw1), lly, urx, ury)
            ury = GridFix(dy - viabe1)
            llx, urx = GridFix(maxel + pitch), GridFix(dx - (maxer + ms))
            if urx - llx < viaw1:
                urx = GridFix(llx + viaw1)
            if urx > llx:
                cmomf_via_array(c, via, llx, GridFix(ury - viaw1), urx, ury)

        met = f"{MOM_METALS[m]}drawing"
        if orient == 0:
            add_box(c, met, 0, 0, GridFix(edgel), dy)
            for x in range(nf):
                f_llx = GridFix(x * pitch + edgel + msxl + ms)
                f_lly, f_ury = 0.0, dy
                if x % 2 == 0:
                    f_ury = GridFix(dy - (edget + ms + msxt + viabe1))
                else:
                    f_lly = GridFix(edgeb + ms + msxb + viabe1)
                add_box(c, met, f_llx, f_lly, GridFix(f_llx + mw), f_ury)
            add_box(
                c,
                met,
                GridFix(nf * pitch + edgel + msxl + msxr + ms),
                0,
                GridFix(dx),
                dy,
            )
            add_box(c, met, 0, 0, GridFix(dx - (edger + ms + msxr)), GridFix(edgeb))
            tb_llx = GridFix(edgel + ms + msxl)
            add_box(c, met, tb_llx, GridFix(dy - edget), GridFix(dx), dy)
            plus_rect = (0.0, 0.0, GridFix(edgel), dy)
            minus_rect = (tb_llx, GridFix(dy - edget), GridFix(dx), dy)
        else:
            add_box(c, met, 0, 0, dx, GridFix(edgeb))
            for y in range(nf):
                f_llx, f_urx = 0.0, dx
                f_lly = GridFix(y * pitch + edgeb + ms + msxb)
                if y % 2 == 0:
                    f_llx = GridFix(edgel + ms + msxl + viabe1)
                else:
                    f_urx = GridFix(dx - (edger + ms + msxr + viabe1))
                add_box(c, met, f_llx, f_lly, f_urx, GridFix(f_lly + mw))
            te_lly = GridFix(nf * pitch + edgeb + ms + msxb + msxt)
            add_box(c, met, 0, te_lly, dx, dy)
            lb_ury = GridFix(dy - (edget + ms + msxt))
            add_box(c, met, 0, 0, GridFix(edgel), lb_ury)
            add_box(c, met, GridFix(dx - edger), GridFix(edgeb + ms + msxb), dx, dy)
            plus_rect = (0.0, 0.0, GridFix(edgel), lb_ury)
            minus_rect = (0.0, te_lly, GridFix(dx), dy)
        last = {"l": edgel, "r": edger, "t": edget, "b": edgeb}
        orient = 1 - orient

    for layer in ("Recogmomf", "NoMetFillerdrawing") + (
        ("PWellblock",) if subblock else ()
    ):
        add_box(c, layer, 0, 0, GridFix(dx), GridFix(dy))
    top_pin = f"{MOM_METALS[mmax]}pin"
    add_metal1_port(c, "PLUS", *cmomf_pin_box(plus_rect, "left"), top_pin)
    add_metal1_port(c, "MINUS", *cmomf_pin_box(minus_rect, "top"), top_pin)
    c.add_label("cap_cmomf", position=(0, GridFix(-0.5)), layer="TEXTdrawing")
    c.info["model"] = "cap_cmomf"
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


@gf.cell(tags=["IHP", "capacitor", "mom"])
def cmom(**kwargs) -> Component:
    """Deprecated alias of :func:`cmomi` (takes ``cmomi`` arguments).

    The old gdsfactory-only ``cmom`` had no upstream PyCell; use ``cmomi``
    (interdigitated) or ``cmomf`` (fringe) instead.
    """
    warnings.warn(
        "cmom is deprecated, use cmomi (or cmomf)", DeprecationWarning, stacklevel=2
    )
    return cmomi(**kwargs)


# Upstream sg13g2_tech.json design rules used by the MIM PyCells.
MIM_RULES = {"Mim_c": 0.6, "Mim_d": 0.36, "TV1_a": 0.42, "TV1_d": 0.42, "TM1_a": 1.64}
VMIM_SPACE = 0.84  # hard-coded Vmim pitch spacing in cmim_code.generateVias


def grid_fix(x: float) -> float:
    """Upstream ``GridFix``: floor to the 5 nm grid."""
    grid = tech.TECH.grid
    return math.floor(x / grid + tech.TECH.epsilon) * grid


def mim_plates(
    c: Component,
    width: float,
    length: float,
    layer_metal5: LayerSpec,
    layer_mim: LayerSpec,
    layer_vmim: LayerSpec,
    layer_topmetal1: LayerSpec,
) -> gf.kdb.DBox:
    """Draw the MIM, Metal5, Vmim array and TopMetal1 of a MIM capacitor.

    Ports upstream ``cmim_code.genDeviceLayout``/``generateVias``. Returns
    the TopMetal1 box.
    """
    eps = tech.TECH.epsilon
    over, size, space = MIM_RULES["Mim_d"], MIM_RULES["TV1_a"], VMIM_SPACE

    nx = math.floor((width - 2 * over + space) / (size + space) + eps)
    xoffset = grid_fix((width - (nx * (size + space) - space + 2 * over)) / 2)
    ny = math.floor((length - 2 * over + space) / (size + space) + eps)
    yoffset = grid_fix((length - (ny * (size + space) - space + 2 * over)) / 2)

    y = over + yoffset
    while y + size + over <= length + eps:
        x = over + xoffset
        while x + size + over <= width + eps:
            c.add_polygon(
                gf.kdb.DPolygon(gf.kdb.DBox(x, y, x + size, y + size)), layer=layer_vmim
            )
            x += size + space
        y += size + space
    x2 = x + MIM_RULES["TV1_d"] - space
    y2 = y + MIM_RULES["TV1_d"] - space
    x1 = over - MIM_RULES["TV1_d"] + xoffset
    y1 = over - MIM_RULES["TV1_d"] + yoffset

    tm1 = MIM_RULES["TM1_a"]
    tm1_x1 = grid_fix((width - tm1) / 2)
    tm1_y1 = grid_fix((length - tm1) / 2)
    top = gf.kdb.DBox(
        min(x1, tm1_x1), min(y1, tm1_y1), max(x2, tm1_x1 + tm1), max(y2, tm1_y1 + tm1)
    )
    enc = MIM_RULES["Mim_c"]
    c.add_polygon(gf.kdb.DPolygon(gf.kdb.DBox(0, 0, width, length)), layer=layer_mim)
    c.add_polygon(
        gf.kdb.DPolygon(gf.kdb.DBox(-enc, -enc, width + enc, length + enc)),
        layer=layer_metal5,
    )
    c.add_polygon(gf.kdb.DPolygon(top), layer=layer_topmetal1)
    return top


def cmim_schematic(
    width: float = 6.0,
    length: float = 6.0,
    m: int = 1,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "MINUS", "side": "left", "type": "electric"},
        {"name": "PLUS", "side": "right", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "cap_cmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "m": "m"},
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "cap_cmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS"],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6", "m": "m"},
        },
    ]
    s.info["models"] = with_circulax_models(s.info["models"])
    s.create_port(name="PLUS", cross_section=_XS, x=1, y=0, orientation=0)
    s.create_port(name="MINUS", cross_section=_XS, x=-1, y=0, orientation=180)
    return s


@gf.cell(schematic_function=cmim_schematic, tags=["IHP", "capacitor", "mim"])
def cmim(
    width: float = 6.0,
    length: float = 6.0,
    layer_metal5: LayerSpec = "Metal5drawing",
    layer_mim: LayerSpec = "MIMdrawing",
    layer_vmim: LayerSpec = "Vmimdrawing",
    layer_topmetal1: LayerSpec = "TopMetal1drawing",
    layer_text: LayerSpec = "TEXTdrawing",
    layer_metal5pin: LayerSpec = "Metal5pin",
    layer_topmetal1pin: LayerSpec = "TopMetal1pin",
    model: str = "cmim",
    m: int = 1,
    **kwargs,
) -> Component:
    """Create a MIM (Metal-Insulator-Metal) capacitor (upstream ``cmim`` PyCell).

    The MIM layer spans (0, 0)-(width, length); Metal5 (MINUS) encloses it
    by Mim_c and TopMetal1 (PLUS) covers the Vmim array.

    Args:
        width: MIM width in micrometers.
        length: MIM length in micrometers.
        layer_metal5: Metal5 (bottom plate) layer.
        layer_mim: MIM layer.
        layer_vmim: Vmim (MIM-TopMetal1 via) layer.
        layer_topmetal1: TopMetal1 (top plate) layer.
        layer_text: TEXT layer.
        layer_metal5pin: Metal5 pin layer.
        layer_topmetal1pin: TopMetal1 pin layer.
        model: Device model name.
        m: Multiplier (number of parallel devices, netlist only).
        kwargs: Ignored; accepted for backwards compatibility.

    Returns:
        Component with MIM capacitor layout.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < tech.TECH.cmim_min_size or width > tech.TECH.cmim_max_size:
        raise ValueError(
            f"cmim width={width} out of range [{tech.TECH.cmim_min_size}, {tech.TECH.cmim_max_size}]"
        )
    if length < tech.TECH.cmim_min_size or length > tech.TECH.cmim_max_size:
        raise ValueError(
            f"cmim length={length} out of range [{tech.TECH.cmim_min_size}, {tech.TECH.cmim_max_size}]"
        )

    c = Component()
    top = mim_plates(
        c, width, length, layer_metal5, layer_mim, layer_vmim, layer_topmetal1
    )
    bottom_enc = MIM_RULES["Mim_c"]

    c.add_port(
        name="MINUS",
        center=(-bottom_enc + tech.TECH.metal5_width / 2, length / 2),
        width=tech.TECH.metal5_width,
        orientation=180,
        layer=layer_metal5pin,
        port_type="electrical",
    )
    c.add_port(
        name="PLUS",
        center=(top.right - tech.TECH.topmetal1_width / 2, top.center().y),
        width=tech.TECH.topmetal1_width,
        orientation=0,
        layer=layer_topmetal1pin,
        port_type="electrical",
    )

    capacitance = CbCapCalc("C", 0, length, width, model)
    c.add_label(text=model, position=(width / 2, length / 2), layer=layer_text)
    c.add_label(text=f"C = {capacitance} fF", position=(width / 2, 0), layer=layer_text)

    c.info["model"] = model
    c.info["width"] = width
    c.info["length"] = length
    c.info["capacitance_fF"] = capacitance
    c.info["area_um2"] = width * length

    add_electrical_pins(c, port_pin_mapping={"MINUS": ["MINUS"], "PLUS": ["PLUS"]})
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


def rfcmim_schematic(
    width: float = 7.0,
    length: float = 7.0,
    wfeed: float = 2.0,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "BN", "side": "bottom", "type": "electric"},
        {"name": "MINUS", "side": "left", "type": "electric"},
        {"name": "PLUS", "side": "right", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "cap_rfcmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS", "BN"],
            "params": {
                "l": "length * 1e-6",
                "w": "width * 1e-6",
                "wfeed": "wfeed * 1e-6",
            },
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "cap_rfcmim",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerCAP.lib",
            "sections": ["cap_typ", "cap_bcs", "cap_wcs"],
            "port_order": ["PLUS", "MINUS", "BN"],
            "params": {
                "l": "length * 1e-6",
                "w": "width * 1e-6",
                "wfeed": "wfeed * 1e-6",
            },
        },
    ]
    s.info["models"] = with_circulax_models(s.info["models"])
    s.create_port(name="PLUS", cross_section=_XS, x=1, y=0, orientation=0)
    s.create_port(name="MINUS", cross_section=_XS, x=-1, y=0, orientation=180)
    s.create_port(name="BN", cross_section=_XS, x=0, y=-1, orientation=270)
    return s


@gf.cell(schematic_function=rfcmim_schematic, tags=["IHP", "capacitor", "mim", "rf"])
def rfcmim(
    width: float = 7.0,
    length: float = 7.0,
    wfeed: float = 2.0,
    layer_pwellblock: LayerSpec = "PWellblock",
    layer_metal5: LayerSpec = "Metal5drawing",
    layer_mim: LayerSpec = "MIMdrawing",
    layer_vmim: LayerSpec = "Vmimdrawing",
    layer_topmetal1: LayerSpec = "TopMetal1drawing",
    layer_activ: LayerSpec = "Activdrawing",
    layer_cont: LayerSpec = "Contdrawing",
    layer_metal1: LayerSpec = "Metal1drawing",
    layer_psd: LayerSpec = "pSDdrawing",
    noqrc_layers: tuple[LayerSpec, ...] = (
        "Activnoqrc",
        "Metal1noqrc",
        "Metal2noqrc",
        "Metal3noqrc",
        "Metal4noqrc",
        "Metal5noqrc",
        "TopMetal1noqrc",
    ),
    layer_text: LayerSpec = "TEXTdrawing",
    layer_metal1pin: LayerSpec = "Metal1pin",
    layer_metal5pin: LayerSpec = "Metal5pin",
    layer_topmetal1pin: LayerSpec = "TopMetal1pin",
    model: str = "rfcmim",
) -> Component:
    """Create an RF MIM capacitor in a p+ ground ring (upstream ``rfcmim`` PyCell).

    The MIM spans (0, 0)-(length, width). PLUS is a TopMetal1 feed to the
    left, MINUS a Metal5 feed to the right, and BN (the ``cap_rfcmim`` subckt
    pin ``bn``) the bottom side of the Metal1/Activ/pSD ground ring.

    Args:
        width: MIM width (y) in micrometers.
        length: MIM length (x) in micrometers.
        wfeed: Width of the PLUS/MINUS feed lines in micrometers.
        layer_pwellblock: PWell block layer.
        layer_metal5: Metal5 (bottom plate) layer.
        layer_mim: MIM layer.
        layer_vmim: Vmim (MIM-TopMetal1 via) layer.
        layer_topmetal1: TopMetal1 (top plate) layer.
        layer_activ: Ground ring Activ layer.
        layer_cont: Ground ring contact layer.
        layer_metal1: Ground ring Metal1 layer.
        layer_psd: Ground ring pSD layer.
        noqrc_layers: Extraction-exclusion layers covering the device.
        layer_text: TEXT layer.
        layer_metal1pin: Metal1 pin layer.
        layer_metal5pin: Metal5 pin layer.
        layer_topmetal1pin: TopMetal1 pin layer.
        model: Device model name.

    Returns:
        Component with RF MIM capacitor layout.

    Raises:
        ValueError: If width or length is outside allowed range.
    """
    if width < tech.TECH.rfcmim_min_size or width > tech.TECH.rfcmim_max_size:
        raise ValueError(
            f"rfcmim width={width} out of range [{tech.TECH.rfcmim_min_size}, {tech.TECH.rfcmim_max_size}]"
        )
    if length < tech.TECH.rfcmim_min_size or length > tech.TECH.rfcmim_max_size:
        raise ValueError(
            f"rfcmim length={length} out of range [{tech.TECH.rfcmim_min_size}, {tech.TECH.rfcmim_max_size}]"
        )

    c = Component()
    dbu = c.kcl.dbu
    lu, wu, wf = grid_fix(length), grid_fix(width), grid_fix(wfeed)
    feedoy = grid_fix((wu - wf) / 2)
    via_over = MIM_RULES["Mim_d"]
    enc = MIM_RULES["Mim_c"]
    cont_size, cont_dist = tech.TECH.cont_size, tech.TECH.cont_spacing

    def box(layer: LayerSpec, x1: float, y1: float, x2: float, y2: float) -> None:
        c.add_polygon(gf.kdb.DPolygon(gf.kdb.DBox(x1, y1, x2, y2)), layer=layer)

    def ring(inner: float, outer: float) -> gf.kdb.Region:
        region = gf.kdb.Region(
            gf.kdb.DBox(-outer, -outer, lu + outer, wu + outer).to_itype(dbu)
        )
        return region - gf.kdb.Region(
            gf.kdb.DBox(-inner, -inner, lu + inner, wu + inner).to_itype(dbu)
        )

    o = via_over + MIM_RULES["TV1_d"]
    contactArray(c, lu, wu, layer_vmim, 0, 0, o, o, MIM_RULES["TV1_a"], 0.42)
    box(layer_mim, 0, 0, lu, wu)
    box(layer_topmetal1, via_over, via_over, lu - via_over, wu - via_over)
    box(layer_metal5, -enc, -enc, lu + enc, wu + enc)
    box(layer_pwellblock, -3, -3, lu + 3, wu + 3)
    box(layer_topmetal1, -5.6, feedoy, via_over, feedoy + wf)
    for layer in noqrc_layers:
        box(layer, -5.6, -5.6, lu + 5.6, wu + 5.6)
    box(layer_metal5, lu + 5.6, feedoy, lu + 0.6, feedoy + wf)

    # Ground ring, notched on the right where the Metal5 feed leaves
    notch = gf.kdb.Region(
        gf.kdb.DBox(lu + 3.6, feedoy, lu + 5.6, feedoy + wf).to_itype(dbu)
    )
    for layer in (layer_activ, layer_metal1):
        c.shapes(gf.get_layer(layer)).insert(ring(3.6, 5.6) ^ notch)
    c.shapes(gf.get_layer(layer_psd)).insert(ring(3.57, 5.63))
    for xl, yl, xh, yh in (
        (lu + 3.6, -3.6, lu + 5.6, feedoy),
        (lu + 3.6, feedoy + wf, lu + 5.6, wu + 3.6),
        (-5.6, -3.6, -3.6, wu + 3.6),
        (-5.6, wu + 3.6, lu + 5.6, wu + 5.6),
        (-5.6, -5.6, lu + 5.6, -3.6),
    ):
        contactArray(
            c, xh - xl, yh - yl, layer_cont, xl, yl, 0.36, 0.36, cont_size, cont_dist
        )

    ports = (
        ("PLUS", (-5.6, feedoy + wf / 2), wf, 180, layer_topmetal1pin),
        ("MINUS", (lu + 5.6, feedoy + wf / 2), wf, 0, layer_metal5pin),
        ("BN", (lu / 2, -5.6), lu + 11.2, 270, layer_metal1pin),
    )
    for name, center, port_width, orientation, layer in ports:
        c.add_port(
            name=name,
            center=center,
            width=port_width,
            orientation=orientation,
            layer=layer,
            port_type="electrical",
        )

    capacitance = CbCapCalc("C", 0, length, width, model)
    c.add_label(text=model, position=(lu / 2, wu + 2), layer=layer_text)
    c.add_label(text=f"C={capacitance}fF", position=(lu / 2, -2), layer=layer_text)
    c.info["model"] = "cap_rfcmim"
    c.info["width"] = width
    c.info["length"] = length
    c.info["capacitance_fF"] = capacitance

    add_electrical_pins(
        c,
        port_pin_mapping={"MINUS": ["MINUS"], "PLUS": ["PLUS"], "BN": ["BN"]},
    )
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
