"""Schottky diode (port of the upstream ``schottky_nbl1`` PyCell)."""

import gdsfactory as gf
from kfactory.schematic import DSchematic

from ihp.sg13g2.cells.geometry import (
    GridFix,
    add_box,
    add_pin_port,
    build_cont,
    metal_cont,
    schematic_for_device,
)

# Rule values of the upstream PyCell, named as there (schottky_code.py:84-99,
# genLayout). The other literals below are upstream's inline offsets
# (schottky_code.py:107-145), kept as written so the port reads line by line.
NSDB_OVER_CONT = 0.45  # nsdbOcont
STEP_X_GAP, STEP_Y_GAP = 2, 1.7  # pcStepX = l + 2, pcStepY = w + 1.7
PSD_WIDTH = 0.5  # psdWidth
GATE_OX_OVER_PSD = 0.17  # gateOxOpsd
NWELL_OVER_CONT = 0.25  # nwellScont
ACTIV_WIDTH = 0.3  # activWidth
PSD_OVER_ACTIV = 0.1  # psdOactiv
CONT_WIDTH, CONT_SPACE = 0.16, 0.18  # contW, contS
MET_OVER_CONT = 0.14  # metWidth = contW + 0.14
VIA_WIDTH = 0.19  # viaW
VIA_SPACE, VIA_SPACE_WIDE, VIA_SPACE_WIDE_FROM = 0.22, 0.29, 1.52  # viaS (w >= 1.52)


def schottky_nbl1_schematic(
    width: float = 1.0,
    length: float = 0.3,
    Nx: int = 1,
    Ny: int = 1,
) -> DSchematic:
    return schematic_for_device(
        model="schottky_nbl1",
        library="cornerDIO.lib",
        ports={"PLUS": "top", "MINUS": "bottom", "TIE": "left"},
        params={"w": "width * 1e-6", "l": "length * 1e-6", "Nx": "Nx", "Ny": "Ny"},
        sections=["dio_tt", "dio_ss", "dio_ff"],
    )


@gf.cell(schematic_function=schottky_nbl1_schematic, tags=["IHP", "diode", "schottky"])
def schottky_nbl1(
    width: float = 1.0,
    length: float = 0.3,
    Nx: int = 1,
    Ny: int = 1,
) -> gf.Component:
    """Upstream ``schottky_nbl1`` PCell: Schottky diode array on nBuLay.

    ``Nx`` x ``Ny`` Schottky contacts of ``length`` (X) by ``width`` (Y) in a
    SalBlock/nSD.block window, with the NWell cathode ring and a p-substrate
    tie ring.

    Args:
        width: contact width (Y) in um.
        length: contact length (X) in um.
        Nx: columns, 1..10.
        Ny: rows, 1..10.

    Note:
        Ports: ``PLUS`` (anode, model ``A``) on the bottom Metal2 bar,
        ``MINUS`` (cathode, ``C``) on the top Metal1 bar and ``TIE``
        (substrate, ``S``) on the left tie; the right tie (upstream ``TIE2``)
        has a pin shape but no separate port.
    """
    for name, n in (("Nx", Nx), ("Ny", Ny)):
        if not 1 <= n <= 10:
            raise ValueError(f"schottky_nbl1 {name}={n} out of range [1, 10]")
    c = gf.Component()
    l, w = length, width  # noqa: E741
    n = NSDB_OVER_CONT
    step_x, step_y = l + STEP_X_GAP, w + STEP_Y_GAP
    psd_w, gox_psd, nw_cont = PSD_WIDTH, GATE_OX_OVER_PSD, NWELL_OVER_CONT
    activ_w, psd_activ = ACTIV_WIDTH, PSD_OVER_ACTIV
    cont_w, cont_s = CONT_WIDTH, CONT_SPACE
    met_w = cont_w + MET_OVER_CONT
    via_w = VIA_WIDTH
    via_s = VIA_SPACE if w < VIA_SPACE_WIDE_FROM else VIA_SPACE_WIDE
    top_y = (Ny - 1) * step_y
    right_x = (Nx - 1) * step_x

    for ix in range(Nx):
        dx = ix * step_x
        for iy in range(Ny):
            dy = iy * step_y
            add_box(c, "Contdrawing", n + dx, n + dy, n + l + dx, n + w + dy)
            add_box(
                c,
                "Metal1drawing",
                n - 0.05 + dx,
                n - 0.07 + dy,
                n + 0.05 + l + dx,
                n + 0.07 + w + dy,
            )
            for off in (-0.205, 0.205):
                build_cont(
                    c,
                    "Metal1drawing",
                    "Via1drawing",
                    via_w + 0.1,
                    via_w,
                    n + GridFix(l / 2 + off) + dx,
                    n - 0.07 + dy,
                    n + 0.07 + w + dy,
                    0.04,
                    0.05,
                    via_s,
                )
            for layer, x1, y1, x2, y2 in (
                ("nSDblock", 0.05, 0.05, 2 * n - 0.05 + l, 2 * n - 0.05 + w),
                ("SalBlockdrawing", 0, 0, 2 * n + l, 2 * n + w),
                ("Activdrawing", n - 1, n - 0.85, n + l + 1, n + w + 0.85),
                (
                    "NWelldrawing",
                    -1 + n - nw_cont,
                    n - nw_cont,
                    n - nw_cont,
                    n + nw_cont + w,
                ),
                (
                    "NWelldrawing",
                    n + l + nw_cont,
                    n - nw_cont,
                    n + l + nw_cont + 1,
                    n + nw_cont + w,
                ),
                (
                    "NWelldrawing",
                    -1 + n - nw_cont,
                    n + nw_cont + w,
                    n + l + nw_cont + 1,
                    n + nw_cont + w + 0.85,
                ),
                (
                    "NWelldrawing",
                    -1 + n - nw_cont,
                    n - nw_cont,
                    n + l + nw_cont + 1,
                    n - nw_cont - 0.85,
                ),
                (
                    "PWellblock",
                    n - nw_cont,
                    n - nw_cont,
                    n + l + nw_cont,
                    n + nw_cont + w,
                ),
            ):
                add_box(c, layer, x1 + dx, y1 + dy, x2 + dx, y2 + dy)

        y_lo, y_hi = n - 0.07 - 0.78, n + 0.07 + w + 0.78 + top_y
        for x in (-0.37 + dx, 2 * n + l + 0.37 + dx):
            metal_cont(
                c,
                x,
                y_lo,
                x,
                y_hi,
                "Metal1drawing",
                "Contdrawing",
                met_w - 0.02,
                cont_w,
                cont_w,
                0.09,
                cont_s,
            )
        add_box(
            c,
            "Metal2drawing",
            n + GridFix(l / 2 - 0.305) + dx,
            n - 1.145,
            n + GridFix(l / 2 + 0.305) + dx,
            n + w + 0.555 + top_y,
        )
        add_box(c, "Metal1drawing", -0.55 + dx, y_lo, -0.51 + dx, y_hi)
        add_box(
            c, "Metal1drawing", 2 * n + l + 0.51 + dx, y_lo, 2 * n + l + 0.55 + dx, y_hi
        )

    add_box(
        c,
        "Recogdiode",
        -1 + n - nw_cont,
        n - nw_cont - 0.85,
        n + l + nw_cont + 1 + right_x,
        n + nw_cont + w + 0.85 + top_y,
    )
    minus = (
        -0.55,
        n + 0.07 + w + 0.78 + top_y,
        2 * n + l + 0.55 + right_x,
        n + 0.07 + w + 0.78 + 1.055 + top_y,
    )
    add_box(c, "Metal1drawing", *minus)
    add_pin_port(c, "MINUS", *minus)

    tie_lo, tie_hi = -1.98 - psd_activ, 1.62 + psd_activ + 2 * n + w + top_y
    x_left = -1.9 - GridFix(psd_w / 2)
    x_right = l + 2 * n + 1.9 + GridFix(psd_w / 2) + right_x
    for x in (x_left, x_right):
        metal_cont(
            c,
            x,
            tie_lo,
            x,
            tie_hi,
            "Metal1drawing",
            "Contdrawing",
            met_w,
            cont_w,
            cont_w,
            0.09,
            cont_s,
        )
    add_pin_port(
        c,
        "TIE",
        -1.9 - GridFix((psd_w + met_w) / 2),
        tie_lo,
        -1.9 - GridFix((psd_w - met_w) / 2),
        tie_hi,
    )
    add_box(
        c,
        "Metal1pin",
        l + 2 * n + 1.9 + GridFix((psd_w - met_w) / 2) + right_x,
        tie_lo,
        l + 2 * n + 1.9 + GridFix((psd_w + met_w) / 2) + right_x,
        tie_hi,
    )
    plus = (n - 0.05 - 0.98, n - 1.145 - 1.12, n + 0.05 + l + 0.98 + right_x, n - 1.145)
    add_box(c, "Metal2drawing", *plus)
    add_pin_port(c, "PLUS", *plus, pin_layer="Metal2pin")

    r = l + 2 * n + 1.9 + right_x  # inner edge of the right tie
    t = 1.62 + 2 * n + w + top_y  # inner edge of the top tie
    for layer, o, wd in (
        ("pSDdrawing", 0, psd_w),
        ("Activdrawing", psd_activ, activ_w),
    ):
        add_box(c, layer, -1.9 - o - wd, -1.98 - o, -1.9 - o, t + o)
        add_box(c, layer, r + o, -1.98 - o, r + o + wd, t + o)
        add_box(c, layer, -1.9 - o - wd, t + o, r + o + wd, t + o + wd)
        add_box(c, layer, -1.9 - o - wd, -1.98 - o - wd, r + o + wd, -1.98 - o)
    add_box(
        c,
        "ThickGateOxdrawing",
        -1.9 - psd_w - gox_psd,
        -1.98 - psd_w - gox_psd,
        r + psd_w + gox_psd,
        t + psd_w + gox_psd,
    )
    add_box(
        c,
        "nBuLaydrawing",
        n - 1,
        n - 0.85 - 0.02,
        n + l + 1 + right_x,
        n + w + 0.85 + top_y + 0.02,
    )
    for x1, y1, x2, y2 in (
        (n - 2.08, n - 1.1, n - 1.25, n + w + 1.1 + top_y),
        (n + l + 1.25 + right_x, n - 1.1, n + l + 2.08 + right_x, n + w + 1.1 + top_y),
        (n - 2.08, n - 2.29, n + l + 2.08 + right_x, n - 1.1),
        (n - 2.08, n + w + 1.1 + top_y, n + l + 2.08 + right_x, n + w + 1.93 + top_y),
    ):
        add_box(c, "PWellblock", x1, y1, x2, y2)
    c.add_label("schottky_nbl1", position=(0.018, -0.59), layer="TEXTdrawing")

    c.info["width"] = width
    c.info["length"] = length
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
