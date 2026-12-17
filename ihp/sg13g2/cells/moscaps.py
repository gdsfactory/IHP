"""MOS capacitors (ports of the upstream ``moscap_n``/``moscap_p`` PyCells)."""

import gdsfactory as gf
from kfactory.schematic import DSchematic

from ihp.sg13g2.cells.antennas import GridFix, add_box, add_metal1_port
from ihp.sg13g2.cells.geometry import contact_array

_XS = "metal1_routing"

# Upstream rule values used by both MOS capacitors.
CONT = 0.16  # Cnt_a
CONT_SPACE = 0.18  # Cnt_b
CONT_SPACE_BIG = 0.2  # Cnt_b1
CONT_ACTIV_ENC = 0.07  # Cnt_c
CONT_POLY_ENC = 0.07  # Cnt_d
CONT_POLY_TO_ACTIV = 0.14  # Cnt_e
CONT_ACTIV_TO_POLY = 0.11  # Cnt_f
M1_ENDCAP = 0.05  # M1_c1
M1_SPACE = 0.22  # M1_e
M1_SPACE_WIDE = 0.6  # M1_f
M1_LONG = 10.0  # M1_f_cr
GAT_ACTIV_OVER = 0.18  # Gat_c
GAT_ACTIV_DIST = 0.07  # Gat_d
ACTIV_GATE_OVER = 0.23  # Act_c
ACTIV_SPACE = 0.21  # Act_b
MOSCAP_MIN, MOSCAP_MAX = 1.0, 30.0


def schematic_for_moscap(name: str, bulk: str) -> DSchematic:
    s = DSchematic()
    s.info["ports"] = [
        {"name": "G", "side": "top", "type": "electric"},
        {"name": bulk, "side": "bottom", "type": "electric"},
    ]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": f"sg13_{name}",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/cornerMOSCAP.lib",
            "sections": ["moscap_tt"],
            "port_order": ["G", bulk],
            "params": {"w": "width * 1e-6", "l": "length * 1e-6"},
        },
    ]
    s.create_port(name="G", cross_section=_XS, x=0, y=1, orientation=90)
    s.create_port(name=bulk, cross_section=_XS, x=0, y=-1, orientation=270)
    return s


def moscap_n_schematic(width: float = 1.0, length: float = 1.0) -> DSchematic:
    return schematic_for_moscap("moscap_n", "SUB")


def moscap_p_schematic(width: float = 1.0, length: float = 1.0) -> DSchematic:
    return schematic_for_moscap("moscap_p", "NW")


def check_size(name: str, width: float, length: float) -> None:
    for label, value in (("width", width), ("length", length)):
        if not MOSCAP_MIN <= value <= MOSCAP_MAX:
            raise ValueError(
                f"{name} {label}={value} out of range [{MOSCAP_MIN}, {MOSCAP_MAX}]"
            )


def cont_row(c: gf.Component, x1: float, y1: float, x2: float, y2: float) -> None:
    contact_array(c, "Contdrawing", x1, y1, x2, y2, 0, 0, CONT, CONT_SPACE)


def gate_stack(c: gf.Component, cap_l: float, cap_w: float):
    """Gate contacts, their Metal1, the GatPoly and the core Activ.

    Returns the values both moscaps reuse (upstream variable names).
    """
    gate_cont_left = CONT_POLY_ENC
    gate_cont_right = cap_l - CONT_POLY_ENC
    top_cont_bottom = cap_w + CONT_POLY_TO_ACTIV
    top_cont_top = top_cont_bottom + CONT
    cont_row(c, gate_cont_left, top_cont_bottom, gate_cont_right, top_cont_top)
    bottom_cont_top = -CONT_POLY_TO_ACTIV
    bottom_cont_bottom = bottom_cont_top - CONT
    cont_row(c, gate_cont_left, bottom_cont_bottom, gate_cont_right, bottom_cont_top)

    gate_m1 = (
        gate_cont_left - M1_ENDCAP,
        top_cont_bottom - M1_ENDCAP,
        gate_cont_right + M1_ENDCAP,
        top_cont_top + M1_ENDCAP,
    )
    bottom_m1 = (
        gate_m1[0],
        bottom_cont_bottom - M1_ENDCAP,
        gate_m1[2],
        bottom_cont_top + M1_ENDCAP,
    )
    add_box(c, "Metal1drawing", *gate_m1)
    add_box(c, "Metal1drawing", *bottom_m1)

    gate_ext = max(CONT_POLY_TO_ACTIV + CONT + CONT_POLY_ENC, GAT_ACTIV_OVER)
    add_box(c, "GatPolydrawing", 0, -gate_ext, cap_l, cap_w + gate_ext)

    active_ext = max(CONT_ACTIV_TO_POLY + CONT + CONT_ACTIV_ENC, ACTIV_GATE_OVER)
    add_box(c, "Activdrawing", -active_ext, 0, cap_l + active_ext, cap_w)
    return gate_m1, bottom_m1, gate_ext, active_ext


@gf.cell(schematic_function=moscap_n_schematic, tags=["IHP", "capacitor", "moscap"])
def moscap_n(width: float = 1.0, length: float = 1.0) -> gf.Component:
    """Upstream ``moscap_n`` PCell: NMOS capacitor with a p-substrate tap U.

    Gate (GatPoly) over N+ Activ; source and drain are strapped to the
    p-substrate tap. Origin is the lower-left corner of the gate/Activ core.

    Args:
        width: gate width (Y) in um, 1..30.
        length: gate length (X) in um, 1..30.

    Note:
        Port ``G`` is on the top gate Metal1, ``SUB`` on the bottom tap.
    """
    check_size("moscap_n", width, length)
    c = gf.Component()
    cap_w, cap_l = GridFix(width), GridFix(length)
    m1_space = M1_SPACE_WIDE if cap_w >= M1_LONG else M1_SPACE
    psd_activ_over = 0.03  # pSD_c1
    psd_gate_space = 0.3  # pSD_j
    psd_pactiv_pwell_space = 0.18  # pSD_d

    gate_m1, bottom_m1, gate_ext, active_ext = gate_stack(c, cap_l, cap_w)
    add_metal1_port(c, "G", *gate_m1)
    gate_bottom = -gate_ext
    bottom_gate_cont_top_m1 = bottom_m1[3]

    # N+ contacts, left and right of the gate
    v_offset = max(m1_space - (0 - bottom_gate_cont_top_m1) + M1_ENDCAP, CONT_ACTIV_ENC)
    act_cont_bottom, act_cont_top = v_offset, cap_w - v_offset
    right_cont_left = cap_l + CONT_ACTIV_TO_POLY
    left_cont_right = -CONT_ACTIV_TO_POLY
    cont_row(c, right_cont_left, act_cont_bottom, right_cont_left + CONT, act_cont_top)
    cont_row(c, left_cont_right - CONT, act_cont_bottom, left_cont_right, act_cont_top)
    act_m1_top = act_cont_top + M1_ENDCAP
    act_m1_bottom = act_cont_bottom - M1_ENDCAP
    right_act_m1_left = right_cont_left - M1_ENDCAP
    right_act_m1_right = right_cont_left + CONT + M1_ENDCAP
    left_act_m1_right = left_cont_right + M1_ENDCAP

    active_left, active_right = -active_ext, cap_l + active_ext

    # Substrate tap U: left, right and bottom
    side_offset = max(
        ACTIV_SPACE - (active_right - cap_l),
        (psd_gate_space + psd_activ_over) - (active_right - cap_l),
        psd_activ_over + psd_pactiv_pwell_space,
        m1_space
        - (active_right - right_act_m1_right)
        - abs(CONT_ACTIV_ENC - M1_ENDCAP),
    )
    bottom_offset = max(
        psd_gate_space + psd_activ_over,
        m1_space
        - abs(gate_bottom - right_act_m1_right)
        - abs(CONT_ACTIV_ENC - M1_ENDCAP),
    )
    tap = 2 * CONT_ACTIV_ENC + CONT
    bottom_tap_top = gate_bottom - bottom_offset
    bottom_tap_bottom = bottom_tap_top - tap
    right_tap_left = active_right + side_offset
    right_tap_right = right_tap_left + tap
    left_tap_right = active_left - side_offset
    left_tap_left = left_tap_right - tap
    o = psd_activ_over
    for x1, y1, x2, y2 in (
        (right_tap_left, bottom_tap_bottom, right_tap_right, cap_w),
        (left_tap_left, bottom_tap_bottom, left_tap_right, cap_w),
        (left_tap_left, bottom_tap_bottom, right_tap_right, bottom_tap_top),
    ):
        add_box(c, "Activdrawing", x1, y1, x2, y2)
        add_box(c, "pSDdrawing", x1 - o, y1 - o, x2 + o, y2 + o)

    tap_cont_left = left_tap_left + CONT_ACTIV_ENC
    tap_cont_right = right_tap_right - CONT_ACTIV_ENC
    tap_cont_top = bottom_tap_top - CONT_ACTIV_ENC
    tap_cont_bottom = tap_cont_top - CONT
    cont_row(c, tap_cont_left, tap_cont_bottom, tap_cont_right, tap_cont_top)
    sub_m1 = (
        tap_cont_left - M1_ENDCAP,
        tap_cont_bottom - M1_ENDCAP,
        tap_cont_right + M1_ENDCAP,
        tap_cont_top + M1_ENDCAP,
    )
    add_box(c, "Metal1drawing", *sub_m1)
    add_metal1_port(c, "SUB", *sub_m1)

    side_cont_bottom = tap_cont_top + CONT_SPACE_BIG
    left_cont_right2 = left_tap_right - CONT_ACTIV_ENC
    right_cont_left2 = right_tap_left + CONT_ACTIV_ENC
    cont_row(c, tap_cont_left, side_cont_bottom, left_cont_right2, act_cont_top)
    cont_row(c, right_cont_left2, side_cont_bottom, tap_cont_right, act_cont_top)
    e = M1_ENDCAP
    for box in (
        (
            tap_cont_left - e,
            tap_cont_bottom - e,
            left_cont_right2 + e,
            act_cont_top + e,
        ),
        (
            right_cont_left2 - e,
            tap_cont_bottom - e,
            tap_cont_right + e,
            act_cont_top + e,
        ),
        # straps from the N+ contacts to the taps
        (tap_cont_left - e, act_m1_bottom, left_act_m1_right, act_m1_top),
        (right_act_m1_left, act_m1_bottom, tap_cont_right + e, act_m1_top),
    ):
        add_box(c, "Metal1drawing", *box)

    c.add_label("moscap_n", position=(cap_l / 2, cap_w / 2), layer="TEXTdrawing")
    c.info["width"] = width
    c.info["length"] = length
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


@gf.cell(schematic_function=moscap_p_schematic, tags=["IHP", "capacitor", "moscap"])
def moscap_p(width: float = 1.0, length: float = 1.0) -> gf.Component:
    """Upstream ``moscap_p`` PCell: PMOS capacitor in an NWell with an N+ tap.

    Gate (GatPoly) over P+ Activ; source and drain are strapped to the
    inverted-U NWell tap. Origin is the lower-left corner of the core.

    Args:
        width: gate width (Y) in um, 1..30.
        length: gate length (X) in um, 1..30.

    Note:
        Port ``G`` is on the bottom gate Metal1, ``NW`` on the top tap.
    """
    check_size("moscap_p", width, length)
    c = gf.Component()
    cap_w, cap_l = GridFix(width), GridFix(length)
    m1_space = M1_SPACE_WIDE if cap_w >= M1_LONG else M1_SPACE
    psd_activ_over = 0.18  # pSD_c
    psd_gate_over = 0.3  # pSD_i
    nwell_activ_enc = 0.24  # NW_e
    nwell_activ_dist = 0.31  # NW_c
    psd_nactiv_nwell_space = 0.03  # pSD_d1

    gate_m1, bottom_m1, gate_ext, active_ext = gate_stack(c, cap_l, cap_w)
    add_metal1_port(c, "G", *bottom_m1)
    gate_top = cap_w + gate_ext
    top_gate_m1_bottom, top_gate_m1_top = gate_m1[1], gate_m1[3]
    bottom_gate_cont_top = bottom_m1[3]

    # P+ contacts, left and right of the gate
    act_cont_bottom = m1_space - (0 - bottom_gate_cont_top) + CONT_ACTIV_ENC
    act_cont_top = cap_w - (m1_space - (top_gate_m1_bottom - cap_w)) - CONT_ACTIV_ENC
    right_cont_left = cap_l + CONT_ACTIV_TO_POLY
    left_cont_right = -CONT_ACTIV_TO_POLY
    cont_row(c, right_cont_left, act_cont_bottom, right_cont_left + CONT, act_cont_top)
    cont_row(c, left_cont_right - CONT, act_cont_bottom, left_cont_right, act_cont_top)
    act_m1_top = act_cont_top + M1_ENDCAP
    right_act_m1_left = right_cont_left - M1_ENDCAP
    right_act_m1_right = right_cont_left + CONT + M1_ENDCAP
    left_act_m1_right = left_cont_right + M1_ENDCAP

    active_left, active_right = -active_ext, cap_l + active_ext
    psd_left = -max(0 - active_left + psd_activ_over, psd_gate_over)
    psd_right = cap_l + max(active_right - cap_l + psd_activ_over, psd_gate_over)
    add_box(c, "pSDdrawing", psd_left, -psd_gate_over, psd_right, cap_w + psd_gate_over)

    # NWell tap: inverted U (left, right and top)
    side_offset = max(
        psd_nactiv_nwell_space,
        ACTIV_SPACE - (psd_right - active_right),
        m1_space
        - ((psd_right - active_right) + (active_right - right_act_m1_right))
        - abs(CONT_ACTIV_ENC - M1_ENDCAP),
    )
    top_offset = max(
        ACTIV_SPACE - (gate_top - cap_w),
        GAT_ACTIV_DIST,
        psd_nactiv_nwell_space,
        m1_space - (gate_top - top_gate_m1_top) - abs(CONT_ACTIV_ENC - M1_ENDCAP),
    )
    tap = 2 * CONT_ACTIV_ENC + CONT
    top_tap_bottom = gate_top + top_offset
    top_tap_top = top_tap_bottom + tap
    right_tap_left = psd_right + side_offset
    right_tap_right = right_tap_left + tap
    left_tap_right = psd_left - side_offset
    left_tap_left = left_tap_right - tap
    add_box(c, "Activdrawing", right_tap_left, 0, right_tap_right, top_tap_top)
    add_box(c, "Activdrawing", left_tap_left, 0, left_tap_right, top_tap_top)
    add_box(
        c, "Activdrawing", left_tap_left, top_tap_bottom, right_tap_right, top_tap_top
    )

    side_cont_bottom = act_cont_bottom
    side_cont_top = top_tap_bottom + CONT_ACTIV_ENC - CONT_SPACE_BIG
    left_side_cont_right = left_tap_right - CONT_ACTIV_ENC
    left_side_cont_left = left_side_cont_right - CONT
    right_side_cont_left = right_tap_left + CONT_ACTIV_ENC
    right_side_cont_right = right_side_cont_left + CONT
    cont_row(
        c, left_side_cont_left, side_cont_bottom, left_side_cont_right, side_cont_top
    )
    cont_row(
        c, right_side_cont_left, side_cont_bottom, right_side_cont_right, side_cont_top
    )
    top_cont_bottom = top_tap_bottom + CONT_ACTIV_ENC
    top_cont_top = top_cont_bottom + CONT
    top_cont_left = left_tap_left + CONT_ACTIV_ENC
    top_cont_right = right_tap_right - CONT_ACTIV_ENC
    cont_row(c, top_cont_left, top_cont_bottom, top_cont_right, top_cont_top)

    e = M1_ENDCAP
    side_m1_bottom = side_cont_bottom - e
    side_m1_top = top_cont_top + e
    left_m1 = (left_side_cont_left - e, left_side_cont_right + e)
    right_m1 = (right_side_cont_left - e, right_side_cont_right + e)
    for box in (
        (left_m1[0], side_m1_bottom, left_m1[1], side_m1_top),
        (right_m1[0], side_m1_bottom, right_m1[1], side_m1_top),
        (left_m1[0], top_cont_bottom - e, right_m1[1], side_m1_top),
        # straps from the P+ contacts to the taps
        (left_m1[0], side_m1_bottom, left_act_m1_right, act_m1_top),
        (right_act_m1_left, side_m1_bottom, right_m1[1], act_m1_top),
    ):
        add_box(c, "Metal1drawing", *box)
    add_metal1_port(
        c,
        "NW",
        top_cont_left - e,
        top_cont_bottom - e,
        top_cont_right + e,
        top_cont_top + e,
    )

    add_box(
        c,
        "NWelldrawing",
        left_tap_left - nwell_activ_enc,
        0 - 2 * nwell_activ_dist,
        right_tap_right + nwell_activ_enc,
        top_tap_top + nwell_activ_enc,
    )

    c.add_label("moscap_p", position=(cap_l / 2, cap_w / 2), layer="TEXTdrawing")
    c.info["width"] = width
    c.info["length"] = length
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c
