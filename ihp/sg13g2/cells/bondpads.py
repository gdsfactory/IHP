"""Bondpad components for IHP PDK."""

import math
from collections.abc import Sequence
from typing import Literal

import gdsfactory as gf
from gdsfactory import Component
from gdsfactory.add_pins import add_electrical_pins
from kfactory.schematic import DSchematic

from ihp.common.circulax import with_circulax_models

from ..config import PATH
from .antennas import GridFix as tog
from .antennas import add_box
from .geometry import add_polygon, contact_array

_XS = "metal1_routing"


def bondpad_schematic(
    shape: Literal["octagon", "square", "circle"] = "octagon",
    diameter: float = 80.0,
) -> DSchematic:
    _shape_map = {"octagon": 0, "square": 1, "circle": 2}
    s = DSchematic()
    s.info["symbol"] = "pad"
    s.info["ports"] = [{"name": "PAD", "side": "top", "type": "electric"}]
    s.info["models"] = [
        {
            "language": "spice",
            "implementation": "NgSpice",
            "name": "bondpad",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/spice/ngspice/sg13g2_bondpad.lib",
            "sections": [],
            "port_order": ["PAD"],
            "params": {
                "size": "diameter * 1e-6",
                "shape": str(_shape_map[shape]),
                "padtype": "0",
            },
        },
        {
            "language": "spectre",
            "implementation": "VACASK",
            "name": "bondpad",
            "spice_type": "SUBCKT",
            "library": "ihp/sg13g2/models/vacask/sg13g2_bondpad.lib",
            "sections": [],
            "port_order": ["PAD"],
            "params": {
                "size": "diameter * 1e-6",
                "shape": str(_shape_map[shape]),
                "padtype": "0",
            },
        },
    ]
    s.info["models"] = with_circulax_models(s.info["models"])
    s.create_port(name="PAD", cross_section=_XS, x=0, y=1, orientation=90)
    return s


# Upstream sg13g2_tech.json rules used by the bondpad PyCell.
BONDPAD_VIAS = {  # cut name -> (size, distance)
    "Via1": (0.19, 0.22),  # V1_a, V1_b
    "Vn": (0.19, 0.22),  # Vn_a, Vn_b
    "TopVia1": (0.42, 0.42),  # TV1_a, TV1_b
    "TopVia2": (0.9, 1.06),  # TV2_a, TV2_b
}
BONDPAD_METALS = (
    "Metal1",
    "Metal2",
    "Metal3",
    "Metal4",
    "Metal5",
    "TopMetal1",
    "TopMetal2",
)
BONDPAD_CUTS = ("Via1", "Via2", "Via3", "Via4", "TopVia1", "TopVia2")
BONDPAD_MET_OVER = max(0.42, 1.4)  # TV1_d, Pad_gR


def octagon_points(rx: float, ry: float, off: float) -> list[tuple[float, float]]:
    """Upstream ``bondpadOctagonPoints``."""
    return [
        (-rx, -ry + off),
        (-rx, ry - off),
        (-rx + off, ry),
        (rx - off, ry),
        (rx, ry - off),
        (rx, -ry + off),
        (rx - off, -ry),
        (-rx + off, -ry),
    ]


def octagon_ring_points(
    rx: float, ry: float, off: float, rxi: float, ryi: float, offi: float
) -> list[tuple[float, float]]:
    """Upstream ``bondpadOctagonRingPoints``: octagon ring as a keyhole outline."""
    return [
        (-rx, 0), (-rx, ry - off), (-rx + off, ry), (rx - off, ry), (rx, ry - off),
        (rx, -ry + off), (rx - off, -ry), (-rx + off, -ry), (-rx, -ry + off), (-rx, 0),
        (-rxi, 0), (-rxi, -ryi + offi), (-rxi + offi, -ryi), (rxi - offi, -ryi),
        (rxi, -ryi + offi), (rxi, ryi - offi), (rxi - offi, ryi), (-rxi + offi, ryi),
        (-rxi, ryi - offi), (-rxi, 0),
    ]  # fmt: skip


def circle_region(r: float) -> gf.kdb.Region:
    """Upstream ``bondpadStretchedCircle`` for a round pad: a 64-point
    ellipse snapped to the 5 nm grid."""
    box = gf.kdb.DBox(-r, -r, r, r)
    return gf.kdb.Region(
        gf.kdb.DSimplePolygon.ellipse(box, 64).to_itype(0.001)
    ).snapped(5, 5)


def add_simple_polygons(c: gf.Component, layer: str, region: gf.kdb.Region) -> None:
    """Insert ``region`` as simple polygons, like upstream's boolean results
    (holes become keyhole cuts)."""
    shapes = c.shapes(gf.get_layer(layer))
    for polygon in region.each():
        shapes.insert(polygon.to_simple_polygon())


def add_bondpad(
    c: gf.Component,
    metals: Sequence[str],
    cuts: Sequence[tuple[str, float, float]],
    stripe: float,
    bottom_index: int,
    shape: str,
    diameter: float,
    stack: bool,
    flip_chip: bool,
    hwquota: float,
    add_filler_ex: bool,
    pad_type: str,
    pass_encl: float,
) -> None:
    """Draw the upstream ``bondpad`` PCell into ``c``, centred on the origin.

    The process-specific part is the metal stack: the pad is on
    ``metals[-1]``; with ``stack`` the metals from ``bottom_index`` (1-based,
    clamped below the pad) draw rings of width ``stripe``, and ring
    ``metals[i]`` connects to the next metal through ``cuts[i]`` =
    ``(cut layer, cut size, cut distance)``. Adds the ``PAD`` port (the upstream ``padPin`` and the ``bondpad PAD`` subckt pin). See
    :func:`bondpad` for the other arguments.
    """
    if shape not in ("octagon", "square", "circle"):
        raise ValueError(f"Unknown shape: {shape}")
    if shape == "circle" and hwquota != 1:
        raise ValueError("circle bondpads need hwquota=1 (upstream fails otherwise)")
    if flip_chip and shape == "square":
        raise ValueError("flip chip requires an octagon or circle bondpad")
    grid = 0.005
    met_over_pass = 2.1  # Pas_c
    pad_layer = "dfpaddrawing"
    if flip_chip:
        met_over_pass, pad_layer = 10.0, "dfpadsbump"
    if pad_type == "probepad":
        met_over_pass = tog(pass_encl)
    rad = tog(diameter / 2)
    radx = rady = rad
    if hwquota > 1 and rad * 2 / hwquota >= 10:
        radx = tog(rad / hwquota)
    elif hwquota < 1 and rad * 2 * hwquota >= 10:
        rady = tog(rad * hwquota)

    top_index = len(metals)
    bottom_index = min(max(bottom_index, 1), top_index - 1)
    nofill = ("Activ", "GatPoly", *metals)
    pad = f"{metals[-1]}drawing"

    def corners(x: float, y: float, vs: float, layer: str) -> None:
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            add_box(c, layer, sx * x, sy * y, sx * (x + vs), sy * (y + vs))

    def chamfer(rx: float, ry: float) -> float:
        return tog(min(rx, ry) * (1 - 1 / (math.sqrt(2) + 1)))

    if shape == "octagon":
        if add_filler_ex:
            ox, oy = radx + 10.0, rady + 10.0
            for layer in nofill:
                add_polygon(
                    c, f"{layer}nofill", octagon_points(ox, oy, chamfer(ox, oy))
                )
        offset = chamfer(radx, rady)
        outline = octagon_points(radx, rady + 0.005, offset)
        add_polygon(c, pad, outline)
        if pad_type == "bondpad":
            add_polygon(c, pad_layer, outline)
        ox, oy = radx - met_over_pass, rady - met_over_pass
        add_polygon(c, "Passivdrawing", octagon_points(ox, oy, chamfer(ox, oy)))
        if stack:
            ox, oy = radx - tog(stripe), rady - tog(stripe)
            ring = octagon_ring_points(
                radx, rady + 0.005, offset, ox, oy, chamfer(ox, oy)
            )
            for metal in range(bottom_index, top_index):
                add_polygon(c, f"{metals[metal - 1]}drawing", ring)
                cut, vs, vd = cuts[metal - 1]
                cut = f"{cut}drawing"
                off = offset + vd
                o = stripe * 0.5 - vd
                contact_array(
                    c, cut, -radx, -rady + off, -radx + stripe, rady - off, o, 0, vs, vd
                )
                contact_array(
                    c, cut, radx - stripe, -rady + off, radx, rady - off, o, 0, vs, vd
                )
                contact_array(
                    c, cut, -radx + off, rady - stripe, radx - off, rady, 0, o, vs, vd
                )
                contact_array(
                    c, cut, -radx + off, -rady, radx - off, -rady + stripe, 0, o, vs, vd
                )
                d = vs + tog(vd / math.sqrt(2) + grid)
                x, y = -radx + tog(stripe / math.sqrt(2)), rady - offset
                while y < rady - stripe * 0.5 - vs * 1.5 - vd:
                    corners(x, y, vs, cut)
                    x += d
                    y += d
    elif shape == "square":
        if add_filler_ex:
            for layer in nofill:
                add_box(
                    c, f"{layer}nofill", -radx - 10, -rady - 10, radx + 10, rady + 10
                )
        add_box(c, pad, -radx, -rady, radx, rady)
        if pad_type == "bondpad":
            add_box(c, pad_layer, -radx, -rady, radx, rady)
        ox, oy = radx - met_over_pass, rady - met_over_pass
        add_box(c, "Passivdrawing", -ox, -oy, ox, oy)
        if stack:
            ox, oy = radx - stripe, rady - stripe
            frame = [
                (-radx, -rady), (-radx, rady), (radx, rady), (radx, -rady), (-radx, -rady),
                (-ox, -oy), (ox, -oy), (ox, oy), (-ox, oy), (-ox, -oy),
            ]  # fmt: skip
            for metal in range(bottom_index, top_index):
                add_polygon(c, f"{metals[metal - 1]}drawing", frame)
                cut, vs, vd = cuts[metal - 1]
                cut = f"{cut}drawing"
                o = tog((stripe - vs) / 2)
                o2 = o + vs + vd + grid * 2
                contact_array(c, cut, -radx, rady - stripe, radx, rady, o, o, vs, vd)
                contact_array(c, cut, -radx, -rady, radx, -rady + stripe, o, o, vs, vd)
                contact_array(c, cut, -radx, -rady, -radx + stripe, rady, o, o2, vs, vd)
                contact_array(c, cut, radx - stripe, -rady, radx, rady, o, o2, vs, vd)
    else:
        if add_filler_ex:
            # upstream re-assigns the layer of copies, which does not move
            # them, so only Activ.nofill is drawn
            c.add_polygon(circle_region(rad + 10.0), layer=f"{nofill[0]}nofill")
        outline = circle_region(rad)
        c.add_polygon(outline, layer=pad)
        c.add_polygon(circle_region(rad - met_over_pass), layer="Passivdrawing")
        if stack:
            ring = outline ^ circle_region(rad - stripe)
            for metal in range(bottom_index, top_index):
                add_simple_polygons(c, f"{metals[metal - 1]}drawing", ring)
                cut, vs, vd = cuts[metal - 1]
                cut = f"{cut}drawing"
                n = math.floor(math.pi * (rad * 2 - stripe) / ((vs + vd) * 1.25))
                n = (n / 4) * 4
                w = math.pi * 2 / n
                r = rad - stripe / 2
                for i in range(int(n)):
                    x = tog(r * math.cos(w / 2 + i * w) - vs / 2)
                    y = tog(r * math.sin(w / 2 + i * w) - vs / 2)
                    add_box(c, cut, x, y, x + vs, y + vs)

    c.add_port(
        name="PAD",
        center=(0, 0),
        width=2 * radx,
        orientation=0,
        layer=f"{metals[-1]}pin",
        port_type="electrical",
    )


@gf.cell(schematic_function=bondpad_schematic, tags=["IHP", "bondpad"])
def bondpad(
    shape: Literal["octagon", "square", "circle"] = "octagon",
    diameter: float = 80.0,
    stack: bool = True,
    flip_chip: bool = False,
    hwquota: float = 1.0,
    top_metal: Literal["TM1", "TM2"] = "TM2",
    bottom_metal: Literal["1", "2", "3", "4", "5", "TM1"] = "3",
    add_filler_ex: bool = False,
    pad_type: Literal["bondpad", "probepad"] = "bondpad",
    pass_encl: float = 2.1,
) -> gf.Component:
    """Upstream ``bondpad`` PCell, centred on the origin.

    The pad sits on ``top_metal``; with ``stack`` every metal from
    ``bottom_metal`` up draws a ring connected by via rings.

    Args:
        shape: ``"octagon"``, ``"square"`` or ``"circle"``.
        diameter: pad size in um (across flats for octagon and square).
        stack: draw the metal/via ring stack below the pad.
        flip_chip: flip-chip pad (dfpad.sbump, 10 um passivation enclosure).
        hwquota: height/width ratio (stretched octagon or square pads; upstream
            fails on stretched circles, so circles need 1.0).
        top_metal: pad metal, ``"TM1"`` or ``"TM2"``.
        bottom_metal: lowest stacked metal, ``"1"``..``"5"`` or ``"TM1"``.
        add_filler_ex: add the nofill keep-out (pad + 10 um) on every layer.
        pad_type: ``"bondpad"`` (draws dfpad) or ``"probepad"``.
        pass_encl: probe pad passivation enclosure in um.

    Note:
        Upstream's ``fill`` option (fully filled stack metals) is not ported.
        Like upstream, the circle pad draws no dfpad shape and only the
        Activ.nofill keep-out: upstream copies the pad and re-assigns the
        copy's layer, which does not move the shape.
    """
    top_index = 6 if top_metal == "TM1" else 7
    tv2 = top_index == 7
    via_size = BONDPAD_VIAS["TopVia2" if tv2 else "TopVia1"][0]
    stripe = tog(BONDPAD_MET_OVER + math.sqrt(2) * via_size * 0.5) * (2 if tv2 else 1)
    cut_rules = {1: "Via1", 5: "TopVia1", 6: "TopVia2"}
    c = gf.Component()
    add_bondpad(
        c,
        BONDPAD_METALS[:top_index],
        [
            (BONDPAD_CUTS[m - 1], *BONDPAD_VIAS[cut_rules.get(m, "Vn")])
            for m in range(1, top_index)
        ],
        stripe,
        6 if bottom_metal == "TM1" else int(bottom_metal),
        shape=shape,
        diameter=diameter,
        stack=stack,
        flip_chip=flip_chip,
        hwquota=hwquota,
        add_filler_ex=add_filler_ex,
        pad_type=pad_type,
        pass_encl=pass_encl,
    )
    c.info["shape"] = shape
    c.info["diameter"] = diameter
    c.info["top_metal"] = top_metal
    add_electrical_pins(c, port_pin_mapping={"PAD": ["PAD"]})
    c.flatten()  # gflvs extracts devices from the cell's own polygons only
    return c


@gf.cell(tags=["IHP", "bondpad", "array"])
def bondpad_array(
    n_pads: int = 4,
    pad_pitch: float = 100.0,
    pad_diameter: float = 80.0,
    shape: Literal["octagon", "square", "circle"] = "octagon",
) -> Component:
    """Create an array of bondpads.

    Args:
        n_pads: Number of bondpads.
        pad_pitch: Pitch between bondpad centers in micrometers.
        pad_diameter: Diameter of each bondpad in micrometers.
        shape: Shape of the bondpads.

    Returns:
        Component with bondpad array.
    """
    c = Component()

    for i in range(n_pads):
        pad = bondpad(shape=shape, diameter=pad_diameter)
        pad_ref = c.add_ref(pad)
        pad_ref.movex(i * pad_pitch)

        # Add port for each pad
        c.add_port(
            name=f"pad_{i + 1}",
            center=(i * pad_pitch, 0),
            width=pad_diameter,
            orientation=0,
            layer=pad.ports["PAD"].layer,
            port_type="electrical",
        )

    c.info["n_pads"] = n_pads
    c.info["pad_pitch"] = pad_pitch
    c.info["pad_diameter"] = pad_diameter

    # TODO: Bondpad array VLSIR Metadata

    add_electrical_pins(
        c,
        port_pin_mapping={
            p.name: [p.name] for p in c.ports if p.port_type == "electrical"
        },
    )
    return c


@gf.cell(tags=["IHP", "bondpad"])
def CuPillarPad() -> gf.Component:
    """Returns CuPillarPad copper pillar pad (imported from GDS)."""
    c = gf.import_gds(PATH.gds / "CuPillarPad.gds")
    width = 45
    c.add_port(
        name="e1", center=(0, 0), width=width, orientation=180, layer="TopMetal2drawing"
    )
    c.add_port(
        name="e2", center=(0, 0), width=width, orientation=0, layer="TopMetal2drawing"
    )
    c.add_port(
        name="e3", center=(0, 0), width=width, orientation=90, layer="TopMetal2drawing"
    )
    c.add_port(
        name="e4", center=(0, 0), width=width, orientation=270, layer="TopMetal2drawing"
    )
    add_electrical_pins(c, port_pin_mapping={})
    return c
