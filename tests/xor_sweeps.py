"""Parameter sweeps for XOR-testing gdsfactory PCells against upstream PyCells.

Shared by ``scripts/generate_xor_refs.py`` (writes the refs) and
``tests/test_xor_pcells.py`` (checks the gdsfactory cells against them).

``XOR_SWEEPS`` maps a sweep id to:

* ``pycell``: upstream PyCell name (defaults to the sweep id),
* ``cell``: gdsfactory cell function name in ``ihp.sg13g2.cells``,
* ``translate``: upstream param name -> (gdsfactory param name, converter),
* ``params``: list of upstream param dicts (upstream naming and string
  values, as KLayout passes them); unset params take the PyCell defaults.

``KNOWN_DIFFERENCES`` maps (sweep id, (layer, datatype)) -> reason, marking
that layer's XOR as an expected failure. Every entry needs a written reason.
"""

from __future__ import annotations

import itertools

SCALE = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3}


def um(value: str | float) -> float:
    """Convert an upstream engineering string ("0.15u", "150n") to microns."""
    text = str(value).strip()
    factor = SCALE.get(text[-1:], None)
    si = float(text[:-1]) * factor if factor else float(text)
    return round(si * 1e6, 6)


def yes(value: str) -> bool:
    """Convert an upstream 'Yes'/'No' choice to a bool."""
    return value.lower() in ("yes", "t")


MOS = {"w": ("width", um), "l": ("length", um), "ng": ("nf", int)}
RFMOS = MOS | {
    "cnt_rows": ("cnt_rows", int),
    "Met2Cont": ("met2_cont", yes),
    "gat_ring": ("gat_ring", yes),
    "guard_ring": ("guard_ring", str),
}
RES = {"w": ("dx", um), "l": ("dy", um)}
ANTENNA = {
    "w": ("width", um),
    "l": ("length", um),
    "addRecLayer": ("addRecLayer", str),
    "guardRingType": ("guardRingType", str),
    "guardRingDistance": ("guardRingDistance", um),
}
NPN = {"le": ("emitter_length", um), "we": ("emitter_width", um), "Nx": ("Nx", int)}
INDUCTOR = {
    "w": ("width", um),
    "s": ("space", um),
    "d": ("diameter", um),
    "nr_r": ("turns", int),
}


def mos_sweep(widths: list[float], lengths: list[float]) -> list[dict]:
    """Defaults plus the full W x L x NG grid (NG in 1, 2, 4)."""
    return [{}] + [
        {"w": f"{w}u", "l": f"{length}u", "ng": str(ng)}
        for w, length, ng in itertools.product(widths, lengths, (1, 2, 4))
    ]


LV_MOS_SWEEP = mos_sweep([0.15, 0.22, 0.3, 0.6, 1.0], [0.13, 0.25, 0.5])
HV_NMOS_SWEEP = mos_sweep([0.3, 0.6, 1.0, 2.0], [0.45, 0.7, 1.0])
HV_PMOS_SWEEP = mos_sweep([0.3, 0.6, 1.0, 2.0], [0.4, 0.7, 1.0])


def rf_sweep(lengths: list[float]) -> list[dict]:
    """Defaults, the W x L x NG grid, then every RF option combination."""
    geometry = [
        {"w": f"{w}u", "l": f"{length}u", "ng": str(ng)}
        for w, length, ng in itertools.product([0.5, 1.0, 2.0], lengths, (1, 2, 4))
    ]
    options = [
        {"cnt_rows": rows, "Met2Cont": met2, "gat_ring": gat, "guard_ring": guard}
        for rows, met2, gat, guard in itertools.product(
            (1, 2), ("Yes", "No"), ("Yes", "No"), ("Yes", "No", "U", "Top+Bottom")
        )
    ]
    return [{}, *geometry, *options]


XOR_SWEEPS: dict[str, dict] = {
    "nmos": {"cell": "nmos", "translate": MOS, "params": LV_MOS_SWEEP},
    "pmos": {"cell": "pmos", "translate": MOS, "params": LV_MOS_SWEEP},
    "nmosHV": {"cell": "nmos_hv", "translate": MOS, "params": HV_NMOS_SWEEP},
    "pmosHV": {"cell": "pmos_hv", "translate": MOS, "params": HV_PMOS_SWEEP},
    "rfnmos": {
        "cell": "rfnmos",
        "translate": RFMOS,
        "params": rf_sweep([0.13, 0.5, 0.72]),
    },
    "rfpmos": {
        "cell": "rfpmos",
        "translate": RFMOS,
        "params": rf_sweep([0.13, 0.5, 0.72]),
    },
    "rfnmosHV": {
        "cell": "rfnmos_hv",
        "translate": RFMOS,
        "params": rf_sweep([0.45, 0.7, 1.0]),
    },
    "rfpmosHV": {
        "cell": "rfpmos_hv",
        "translate": RFMOS,
        "params": rf_sweep([0.4, 0.7, 1.0]),
    },
    "cmim": {
        "cell": "cmim",
        "translate": {"w": ("width", um), "l": ("length", um)},
        "params": [{}, {"w": "1.14u", "l": "1.14u"}, {"w": "20u", "l": "5u"}],
    },
    "rfcmim": {
        "cell": "rfcmim",
        "translate": {"w": ("width", um), "l": ("length", um), "wfeed": ("wfeed", um)},
        "params": [
            {},
            {"w": "12u", "l": "9u"},
            {"w": "20u", "l": "30u", "wfeed": "5u"},
        ],
    },
    "rsil": {
        "cell": "rsil",
        "translate": RES,
        "params": [{}, {"w": "2u", "l": "5u"}, {"w": "0.5u", "l": "20u"}],
    },
    "rppd": {
        "cell": "rppd",
        "translate": RES,
        "params": [{}, {"w": "2u", "l": "5u"}, {"w": "0.5u", "l": "20u"}],
    },
    "rhigh": {
        "cell": "rhigh",
        "translate": RES,
        "params": [{}, {"w": "2u", "l": "5u"}, {"w": "0.5u", "l": "20u"}],
    },
    "npn13G2": {
        "cell": "npn13G2",
        "translate": NPN | {"Ny": ("Ny", int)},
        "params": [{}, {"Nx": 4}, {"le": "2.5u", "Nx": 2}],
    },
    "npn13G2L": {
        "cell": "npn13G2L",
        "translate": NPN,
        "params": [{}, {"Nx": 4}, {"le": "2.5u", "Nx": 2}],
    },
    "npn13G2V": {
        "cell": "npn13G2V",
        "translate": NPN,
        "params": [{}, {"Nx": 4}, {"le": "2.5u", "Nx": 2}],
    },
    "pnpMPA": {
        "cell": "pnpMPA",
        "translate": {"w": ("width", um), "l": ("length", um)},
        "params": [{}, {"w": "2u", "l": "5u"}],
    },
    "inductor2": {
        "cell": "inductor2",
        "translate": INDUCTOR,
        "params": [{}, {"w": "4u", "s": "3u", "d": "40u"}, {"nr_r": 3}],
    },
    "inductor3": {
        "cell": "inductor3",
        "translate": INDUCTOR,
        "params": [{}, {"w": "4u", "s": "3u", "d": "40u"}, {"nr_r": 4}],
    },
    "dantenna": {
        "cell": "dantenna",
        "translate": ANTENNA,
        "params": [{}, {"w": "2u", "l": "5u", "addRecLayer": "f"}],
    },
    "dantenna_guard_ring": {
        "pycell": "dantenna",
        "cell": "dantenna",
        "translate": ANTENNA,
        "params": [{"guardRingType": "psub", "guardRingDistance": "1.5u"}],
    },
    "dpantenna": {
        "cell": "dpantenna",
        "translate": ANTENNA,
        "params": [{}, {"w": "2u", "l": "5u", "addRecLayer": "f"}],
    },
    "dpantenna_guard_ring": {
        "pycell": "dpantenna",
        "cell": "dpantenna",
        "translate": ANTENNA,
        "params": [{"guardRingType": "nwell", "guardRingDistance": "1.5u"}],
    },
    "ptap1": {
        "cell": "ptap1",
        "translate": {"w": ("width", um), "l": ("length", um)},
        "params": [{}, {"w": "3u", "l": "0.78u"}, {"w": "5u", "l": "2u"}],
    },
    "ntap1": {
        "cell": "ntap1",
        "translate": {"w": ("width", um), "l": ("length", um)},
        "params": [{}, {"w": "3u", "l": "0.78u"}, {"w": "5u", "l": "2u"}],
    },
    "bondpad": {
        "cell": "bondpad",
        "translate": {
            "shape": ("shape", str),
            "diameter": ("diameter", um),
            "FlipChip": ("flip_chip", yes),
        },
        "params": [
            {},
            {"shape": "square", "diameter": "60u"},
            {"shape": "circle"},
        ],
    },
    "SVaricap": {
        "cell": "svaricap",
        "translate": {"w": ("width", um), "l": ("length", um), "Nx": ("nf", int)},
        "params": [{}, {"w": "9.74u", "l": "0.8u", "Nx": 2}],
    },
    "via_stack": {
        "cell": "via_stack",
        "translate": {
            "b_layer": ("bottom_layer", str),
            "t_layer": ("top_layer", str),
            "vn_columns": ("vn_columns", int),
            "vn_rows": ("vn_rows", int),
            "vt1_columns": ("vt1_columns", int),
            "vt1_rows": ("vt1_rows", int),
            "vt2_columns": ("vt2_columns", int),
            "vt2_rows": ("vt2_rows", int),
        },
        "params": [
            {},
            {"b_layer": "Activ", "t_layer": "Metal3", "vn_columns": 3},
            {"b_layer": "Metal1", "t_layer": "TopMetal2", "vt2_rows": 2},
        ],
    },
}

XOR_SWEEPS |= {
    f"esd_{model}": {
        "pycell": "esd",
        "cell": model,
        "translate": {},
        "params": [{"model": model}],
    }
    for model in ("diodevdd_2kv", "diodevdd_4kv", "diodevss_2kv", "diodevss_4kv")
}


# Reviewed expected failures. Each reason ends with the worst XOR area
# measured over the device's sweeps when the entry was added.
REASONS = {
    "SVaricap": "gf svaricap is an independent layout (centred, different "
    "finger/contact/NWell/nBuLay/ThickGateOx structure), not a port of "
    "SVaricap_code; needs a full rewrite",
    "bondpad": "gf bondpad draws only TopMetal2 + dfpad + Passiv.pillar; "
    "upstream (stack='t') draws the Metal3..TopMetal2 stack with "
    "Via3/Via4/TopVia1/TopVia2 arrays and Passiv.drawing; needs a port of "
    "bondpad_code",
    "inductor2": "octagon outline is 10-20 nm off upstream, feed lines do not "
    "extend to y=-1, multi-turn crossings/underpasses differ; needs a port "
    "of inductors_code",
    "inductor3": "octagon outline is 10-20 nm off upstream, feed lines do not "
    "extend to y=-1, multi-turn crossings/underpasses differ; needs a port "
    "of inductors_code",
    "via_stack": "API decision: gf via_stack sizes every metal to the explicit "
    "`size` argument and uses its own via rules; upstream sizes each metal "
    "from its via array plus tech_info enclosures (no `size` parameter)",
    "dantenna_guard_ring": "gf dantenna accepts guardRingType but draws no "
    "guard ring; wire in the upstream-faithful guard_ring (Phase B)",
    "dpantenna_guard_ring": "gf dpantenna accepts guardRingType but draws no "
    "guard ring; wire in the upstream-faithful guard_ring (Phase B)",
}
MEASURED_XOR_UM2 = {
    "SVaricap": {
        (1, 0): 57.922,
        (5, 0): 43.486,
        (6, 0): 3.610,
        (7, 0): 12.272,
        (8, 0): 30.938,
        (14, 0): 0.669,
        (31, 0): 69.419,
        (32, 0): 51.468,
        (44, 0): 67.308,
        (70, 0): 19.782,
    },
    "bondpad": {
        (9, 0): 4759.960,
        (9, 35): 4759.871,
        (30, 0): 4807.086,
        (41, 0): 5024.960,
        (49, 0): 20.216,
        (50, 0): 4807.086,
        (66, 0): 20.216,
        (67, 0): 4807.086,
        (125, 0): 47.275,
        (126, 0): 4807.086,
        (133, 0): 90.720,
        (134, 0): 49.012,
    },
    "inductor2": {
        (1, 23): 5534.082,
        (5, 23): 5534.082,
        (8, 23): 5534.082,
        (10, 23): 5534.082,
        (27, 0): 5534.082,
        (30, 23): 5534.082,
        (46, 21): 5534.082,
        (50, 23): 5534.082,
        (67, 23): 5534.082,
        (126, 0): 389.769,
        (126, 23): 5534.082,
        (133, 0): 8.100,
        (134, 0): 1370.841,
        (134, 23): 5534.082,
        (148, 0): 5534.082,
    },
    "inductor3": {
        (1, 23): 4072.439,
        (5, 23): 4072.439,
        (8, 23): 4072.439,
        (10, 23): 4072.439,
        (27, 0): 4072.439,
        (30, 23): 4072.439,
        (46, 21): 4072.439,
        (50, 23): 4072.439,
        (67, 23): 4072.439,
        (126, 0): 454.875,
        (126, 23): 4072.439,
        (133, 0): 16.200,
        (134, 0): 2061.161,
        (134, 23): 4072.439,
        (148, 0): 4072.439,
    },
    "via_stack": {
        (1, 0): 99.373,
        (6, 0): 0.256,
        (8, 0): 99.566,
        (10, 0): 99.573,
        (19, 0): 0.212,
        (29, 0): 0.212,
        (30, 0): 99.573,
        (49, 0): 0.126,
        (50, 0): 99.573,
        (66, 0): 0.126,
        (67, 0): 99.566,
        (126, 0): 92.666,
        (133, 0): 1.620,
        (134, 0): 92.280,
    },
    "dantenna_guard_ring": {
        (1, 0): 4.224,
        (6, 0): 1.024,
        (8, 0): 4.224,
        (14, 0): 5.069,
        (40, 0): 5.069,
    },
    "dpantenna_guard_ring": {
        (1, 0): 4.920,
        (6, 0): 1.229,
        (8, 0): 4.920,
        (31, 0): 24.050,
        (32, 0): 16.400,
    },
}
KNOWN_DIFFERENCES: dict[tuple[str, tuple[int, int]], str] = {
    (name, layer): f"{REASONS[name]} (max XOR {area} um2)"
    for name, layers in MEASURED_XOR_UM2.items()
    for layer, area in layers.items()
}
