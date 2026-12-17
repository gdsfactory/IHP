"""Ports of the upstream IHP PyCell geometry helpers (``ihp/geometry.py``).

They draw the same shapes as their upstream namesakes, so cells ported from
the PyCells can follow the upstream code line by line.
"""

import math

import gdsfactory as gf
from gdsfactory.typings import LayerSpec

from ihp.sg13g2.cells.antennas import GridFix, add_box
from ihp.sg13g2.tech import TECH


def contact_array(
    c: gf.Component,
    layer: LayerSpec,
    xl: float,
    yl: float,
    xh: float,
    yh: float,
    ox: float,
    oy: float,
    ws: float,
    ds: float,
) -> None:
    """Upstream ``contactArray``: as many ``ws`` squares in the box as fit.

    The spacing is stretched so the outer contacts keep ``ox``/``oy`` from
    the box sides; a single row or column is centred.
    """
    w, h = xh - xl, yh - yl
    nx = math.floor((w - ox * 2 + ds) / (ws + ds) + TECH.epsilon)
    ny = math.floor((h - oy * 2 + ds) / (ws + ds) + TECH.epsilon)
    if nx <= 0 or ny <= 0:
        return
    dsx = 0 if nx == 1 else (w - ox * 2 - ws * nx) / (nx - 1)
    dsy = 0 if ny == 1 else (h - oy * 2 - ws * ny) / (ny - 1)
    x = (w - ws) / 2 if nx == 1 else ox
    for _ in range(nx):
        y = (h - ws) / 2 if ny == 1 else oy
        for _ in range(ny):
            add_box(
                c,
                layer,
                xl + GridFix(x),
                yl + GridFix(y),
                xl + GridFix(x + ws),
                yl + GridFix(y + ws),
            )
            y += ws + dsy
        x += ws + dsx


def metal_cont(
    c: gf.Component,
    p1_x: float,
    p1_y: float,
    p2_x: float,
    p2_y: float,
    layer_metal: LayerSpec,
    layer_cont: LayerSpec,
    width: float,
    cont_w: float,
    cont_l: float,
    offset: float,
    cont_space: float,
) -> None:
    """Upstream ``MetalCont``: a metal bar from p1 to p2 filled with a cut row.

    The bar is ``width`` wide; cuts of ``cont_w`` x ``cont_l`` keep ``offset``
    from both bar ends and at least ``cont_space`` between each other.
    """
    vertical = p1_x == p2_x
    if not vertical and p1_y != p2_y:
        return
    if vertical:
        lo, hi, mid = min(p1_y, p2_y), max(p1_y, p2_y), p1_x
    else:
        lo, hi, mid = min(p1_x, p2_x), max(p1_x, p2_x), p1_y

    def cut(a: float) -> None:
        b = a + cont_l
        s1, s2 = mid - cont_w / 2, mid + cont_w / 2
        if vertical:
            add_box(c, layer_cont, GridFix(s1), GridFix(a), GridFix(s2), GridFix(b))
        else:
            add_box(c, layer_cont, GridFix(a), GridFix(s1), GridFix(b), GridFix(s2))

    span = hi - lo - 2 * offset
    n = math.floor((span + cont_space) / (cont_l + cont_space))
    if n > 1:
        space = (span - n * cont_l) / (n - 1)
        a = lo + offset
        while a + cont_l <= hi - offset + 0.0001:
            cut(a)
            a += cont_l + space
    elif n == 1:
        cut((hi + lo - cont_l) / 2)

    if vertical:
        x1, y1, x2, y2 = mid - width / 2, lo, mid + width / 2, hi
    else:
        x1, y1, x2, y2 = lo, mid - width / 2, hi, mid + width / 2
    add_box(c, layer_metal, GridFix(x1), GridFix(y1), GridFix(x2), GridFix(y2))


def build_cont(
    c: gf.Component,
    layer_metal: LayerSpec,
    layer_via: LayerSpec,
    width: float,
    via_size: float,
    x: float,
    y_bottom: float,
    y_top: float,
    enclosure: float,
    offset: float,
    via_space: float,
) -> tuple[float, float, float, float]:
    """Upstream ``ihpBuildCont`` (three-layer case): a ``width`` wide metal
    bar centred on ``x`` from ``y_bottom`` to ``y_top``, filled with vias.

    Like upstream, only ``layer_metal`` and the vias are drawn (the first
    upstream layer is not). Returns the bar box.
    """
    x1, x2 = x - width / 2, x + width / 2
    add_box(c, layer_metal, x1, y_bottom, x2, y_top)
    contact_array(
        c, layer_via, x1, y_bottom, x2, y_top, enclosure, offset, via_size, via_space
    )
    return x1, y_bottom, x2, y_top


def add_polygon(
    c: gf.Component, layer: LayerSpec, points: list[tuple[float, float]]
) -> None:
    """Upstream ``dbCreatePolygon``: insert ``points`` as drawn (raw simple
    polygon), so keyhole outlines merge exactly like upstream's."""
    c.shapes(gf.get_layer(layer)).insert(
        gf.kdb.DSimplePolygon([gf.kdb.DPoint(x, y) for x, y in points], True)
    )
