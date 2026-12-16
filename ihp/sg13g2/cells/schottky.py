"""Schottky diode (port of the upstream ``schottky_nbl1`` PyCell)."""

import gdsfactory as gf
from kfactory.schematic import DSchematic

from ihp.sg13g2.cells.antennas import GridFix, add_box, add_metal1_port
from ihp.sg13g2.cells.geometry import build_cont, metal_cont

_XS = "metal1_routing"


def schottky_nbl1_schematic(
    width: float = 1.0,
    length: float = 0.3,
    Nx: int = 1,
    Ny: int = 1,
) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "PLUS", "side": "top", "type": "electric"},
        {"name": "MINUS", "side": "bottom", "type": "electric"},
        {"name": "TIE", "side": "left", "type": "electric"},
    ]
    params = {
        "w": "width * 1e-6",
        "l": "length * 1e-6",
        "Nx": "Nx",
        "Ny": "Ny",
    }
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "schottky_nbl1",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerDIO.lib",
            "sections": ["dio_tt", "dio_ss", "dio_ff"],
            "port_order": ["PLUS", "MINUS", "TIE"],
            "params": params,
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "schottky_nbl1",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/cornerDIO.lib",
            "sections": ["dio_tt", "dio_ss", "dio_ff"],
            "port_order": ["PLUS", "MINUS", "TIE"],
            "params": params,
        },
    ]
    s.create_port(name="PLUS", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name="MINUS", cross_section=_XS, x=0, y=-1, orientation=270)
    s.create_port(name="TIE", cross_section=_XS, x=-1, y=0, orientation=180)
    return s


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
    n = 0.45  # nsdbOcont
    step_x, step_y = l + 2, w + 1.7
    psd_w, gox_psd, nw_cont, activ_w, psd_activ = 0.5, 0.17, 0.25, 0.3, 0.1
    cont_w, cont_s = 0.16, 0.18
    met_w = cont_w + 0.14
    via_w = 0.19
    via_s = 0.22 if w < 1.52 else 0.29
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
    add_metal1_port(c, "MINUS", *minus)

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
    add_metal1_port(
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
    add_metal1_port(c, "PLUS", *plus, layer_metal1_pin="Metal2pin")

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
