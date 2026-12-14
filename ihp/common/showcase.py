"""A tapeout-style showcase die of every cell of an IHP flavour.

The die is a sealring around an IO ring (the flavour's corners, every IO pad
type and every filler) and a core holding every other cell of
``ihp.<flavour>.PDK.cells`` once, at its default parameters, packed per
family under a text label. It shows what the PDK offers; it is not a
DRC-clean design (no routing, fill or power grid).
"""

from __future__ import annotations

import importlib
import pkgutil
import warnings
from types import ModuleType

import gdsfactory as gf
from gdsfactory.get_factories import get_cells

__all__ = ["FAMILIES", "cell_families", "ensure_active", "showcase_die"]

# cells module -> family shown in the core (modules not listed go to "Misc").
FAMILIES = {
    "stdcells": "Standard cells",
    "sram": "SRAM",
    "pr": "Fixed primitives (pr)",
    "fet_transistors": "Transistors",
    "rf_transistors": "Transistors",
    "bjt_transistors": "Bipolar",
    "capacitors": "Passives",
    "moscaps": "Passives",
    "resistors": "Passives",
    "inductors": "Passives",
    "passives": "Passives",
    "antennas": "Diodes and ESD",
    "esd": "Diodes and ESD",
    "schottky": "Diodes and ESD",
    "rf_devices": "RF",
    "waveguides": "RF",
    "via_stacks": "Via stacks",
    "io": "IO",
}
RING = 180.0  # IO cell height and corner size (um)
CORE_MARGIN = 100.0  # core to IO ring (um)
SEAL_GAP = 30.0  # IO ring to sealring (um)
GROUP_SPACING = 60.0  # between family blocks (um)
CELL_SPACING = 10.0  # between cells of a family (um)
LABEL_SIZE = 40.0  # largest family label height (um)


def ensure_active(package: ModuleType) -> None:
    """Activate *package*'s PDK unless it is the active one (activating clears the cell cache)."""
    try:
        active = gf.get_active_pdk()
    except ValueError:  # no PDK active yet
        active = None
    if active is not package.PDK:
        package.PDK.activate()


def cell_families(package: ModuleType) -> dict[str, str]:
    """Cell name -> family, by the ``ihp.<flavour>.cells`` module defining it."""
    families = {}
    for info in pkgutil.iter_modules(package.cells.__path__):
        module = importlib.import_module(f"{package.cells.__name__}.{info.name}")
        for name in get_cells(module):
            families.setdefault(name, FAMILIES.get(info.name, "Misc"))
    return {name: families.get(name, "Misc") for name in package.PDK.cells}


def pitch(cell: gf.Component) -> int:
    """Abutment pitch of an IO cell or filler: its boundary right edge (um)."""
    return int(cell.dbbox().right)


def io_side(names: list[str], fillers: list[str], span: int, cells) -> list[str]:
    """Cells along one IO ring side of *span* um: *names* evenly spread, the gaps
    filled with the widest fillers that fit (every width is a whole um)."""
    widths = {name: pitch(cells[name]()) for name in names + fillers}
    fillers = sorted(fillers, key=widths.get, reverse=True)
    free = span - sum(widths[name] for name in names)
    if free < 0:
        raise ValueError(
            f"IO side of {span} um is too short for its pads {names} ({-free} um over)"
        )
    gaps = [free // (len(names) + 1)] * (len(names) + 1)
    gaps[-1] += free - sum(gaps)
    row = []
    for gap, name in zip(gaps, [*names, None]):
        for filler in fillers:
            count, gap = divmod(gap, widths[filler])
            row += [filler] * count
        row += [name] if name else []
    return row


def place_row(die: gf.Component, row: list[str], cells, trans: gf.kdb.DCplxTrans):
    """Abut the *row* of IO cells along x, then map the row by *trans*."""
    x = 0.0
    for name in row:
        cell = cells[name]()
        ref = die << cell
        ref.dcplx_trans = trans * gf.kdb.DCplxTrans(x, 0)
        x += pitch(cell)


def showcase_die(package: ModuleType, skipped: dict[str, str]) -> gf.Component:
    """The showcase die of the flavour *package* (``ihp.sg13g2`` / ``ihp.sg13cmos5l``).

    Every ``PDK.cells`` entry is placed once unless it is in *skipped*
    ({name: reason}); ``info["placed_cells"]`` lists the placed names and
    ``info["families"]`` the family of each. *package*'s PDK must be active.

    Raises:
        ValueError: *package*'s PDK is not active, or *skipped* names no cell.
    """
    if gf.get_active_pdk() is not package.PDK:
        raise ValueError(f"activate {package.__name__}.PDK first (ensure_active)")
    cells = package.PDK.cells
    flavour = package.__name__.rsplit(".", 1)[-1]
    families = cell_families(package)
    unknown = set(skipped) - set(cells)
    if unknown:
        raise ValueError(f"SKIPPED names no cell: {sorted(unknown)}")

    io = sorted(name for name, family in families.items() if family == "IO")
    corner = f"{flavour}_Corner"
    fillers = [name for name in io if "_Filler" in name]
    pads = [name for name in io if name not in fillers and name != corner]
    ring_cells = {*io, "sealring"}

    groups: dict[str, list[str]] = {}
    for name in sorted(cells):
        if name not in skipped and name not in ring_cells:
            groups.setdefault(families[name], []).append(name)

    blocks = []
    with warnings.catch_warnings():  # defaults outside a cell's comfort zone warn
        warnings.simplefilter("ignore")
        for family in sorted(groups):
            block = gf.Component(f"{flavour}_showcase_{family.replace(' ', '_')}")
            body = gf.pack(
                [cells[name]() for name in groups[family]],
                spacing=CELL_SPACING,
                add_ports_prefix=False,
                name_prefix=f"{flavour}_{family.replace(' ', '_')}",
            )[0]
            ref = block << body
            size = min(LABEL_SIZE, body.dxsize / len(family))  # fits the block width
            label = block << gf.components.text(family, size=size, layer="TEXTdrawing")
            label.dmovey(ref.dymax + size / 2 - label.dymin)
            label.dmovex(ref.dxmin - label.dxmin)
            blocks.append(block)
    core = gf.pack(
        blocks,
        spacing=GROUP_SPACING,
        add_ports_prefix=False,
        name_prefix=f"{flavour}_showcase_core",
    )[0]

    span_x = int(core.dxsize + 2 * CORE_MARGIN)
    span_y = int(core.dysize + 2 * CORE_MARGIN)
    width, height = span_x + 2 * RING, span_y + 2 * RING
    die = gf.Component()
    core_ref = die << core
    core_ref.dmove(
        (RING + CORE_MARGIN - core_ref.dxmin, RING + CORE_MARGIN - core_ref.dymin)
    )

    # IO ring: core side up in the cells' own frame, so each side is the bottom
    # row rotated about the die; pads round-robin over the sides, every filler
    # width once at the start of the bottom side.
    sampler = sorted(fillers, key=lambda name: pitch(cells[name]()))
    spans = [span_x - sum(pitch(cells[name]()) for name in sampler), span_y]
    spans += [span_x, span_y]
    rows = [io_side(pads[k::4], fillers, spans[k], cells) for k in range(4)]
    rows[0] = sampler + rows[0]
    corners = [(0, 0, 0), (90, width, 0), (180, width, height), (270, 0, height)]
    for (angle, x, y), row in zip(corners, rows):
        place_row(die, [corner], cells, gf.kdb.DCplxTrans(1, angle, False, x, y))
        start = gf.kdb.DCplxTrans(1, angle, False, x, y) * gf.kdb.DCplxTrans(RING, 0)
        place_row(die, row, cells, start)

    seal = die << cells["sealring"](
        width=width + 2 * SEAL_GAP, height=height + 2 * SEAL_GAP
    )
    seal.dcenter = (width / 2, height / 2)

    placed = sorted(name for names in groups.values() for name in names)
    die.info["placed_cells"] = sorted([*placed, *io, "sealring"])
    die.info["families"] = {name: families[name] for name in die.info["placed_cells"]}
    return die
