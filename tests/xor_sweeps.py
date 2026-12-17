"""Parameter sweeps for XOR-testing gdsfactory PCells against upstream PyCells.

Shared by ``scripts/generate_xor_refs.py`` (writes the refs) and
``tests/test_xor_pcells.py`` (checks the gdsfactory cells against them).

``XOR_SWEEPS`` maps a sweep id to:

* ``pycell``: upstream PyCell name (defaults to the sweep id),
* ``module``: upstream ``<module>_code.py`` defining it (defaults to ``pycell``),
* ``cell``: gdsfactory cell function name in ``ihp.<flavour>.cells``,
* ``translate``: upstream param name -> (gdsfactory param name, converter),
* ``kwargs``: fixed gdsfactory kwargs added to every case (optional),
* ``params``: list of upstream param dicts (upstream naming and string
  values, as KLayout passes them); unset params take the PyCell defaults.

``FLAVOUR_SWEEPS`` holds the sweeps of each flavour (``XOR_SWEEPS`` for
sg13g2, ``SG13CMOS5L_SWEEPS`` for sg13cmos5l).

``FLAVOUR_KNOWN_DIFFERENCES[flavour]`` maps (sweep id, sweep index,
(layer, datatype)) -> (measured XOR area in um^2, reason), marking that layer
of that case as an expected failure. Entries are strict: the case must still
differ on that layer by that area. Every entry needs a written reason.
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


def words(value: str) -> tuple[str, ...]:
    """Convert an upstream space-separated list ("Metal1 Metal2") to a tuple."""
    return tuple(value.split())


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
    "blockqrc": ("blockqrc", bool),
    "subE": ("subE", bool),
    "guardRingType": ("guardRingType", str),
    "guardRingDistance": ("guardRingDistance", um),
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
        "params": [{}, {"w": "2u", "l": "5u"}, {"w": "0.3u", "l": "0.68u"}],
    },
    "inductor2": {
        "cell": "inductor2",
        "translate": INDUCTOR,
        "params": [
            {},
            {"w": "4u", "s": "3u", "d": "40u"},
            {"nr_r": 3},
            {"nr_r": 2, "guardRingType": "psub", "guardRingDistance": "2u"},
        ],
    },
    "inductor3": {
        "cell": "inductor3",
        "translate": INDUCTOR,
        "params": [
            {},
            {"w": "4u", "s": "3u", "d": "40u"},
            {"nr_r": 4},
            {"nr_r": 3, "subE": True, "blockqrc": False, "guardRingType": "nwell"},
        ],
    },
    "dantenna": {
        "cell": "dantenna",
        "translate": ANTENNA,
        "params": [
            {},
            {"w": "2u", "l": "5u", "addRecLayer": "f"},
            {"w": "10u", "l": "0.78u"},
        ],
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
        "params": [
            {},
            {"w": "2u", "l": "5u", "addRecLayer": "f"},
            {"w": "10u", "l": "0.78u"},
        ],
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
            "stack": ("stack", yes),
            "hwquota": ("hwquota", float),
            "topMetal": ("top_metal", str),
            "bottomMetal": ("bottom_metal", str),
            "addFillerEx": ("add_filler_ex", yes),
            "padType": ("pad_type", str),
            "passEncl": ("pass_encl", um),
        },
        "params": [
            {},
            {"shape": "square", "diameter": "60u"},
            {"shape": "circle"},
            {"FlipChip": "yes", "topMetal": "TM1", "bottomMetal": "1"},
            {"shape": "circle", "diameter": "50u", "addFillerEx": "t"},
            {
                "shape": "square",
                "stack": "nil",
                "padType": "probepad",
                "passEncl": "5u",
            },
            {"hwquota": "0.8", "addFillerEx": "t", "bottomMetal": "TM1"},
        ],
    },
    "SVaricap": {
        "cell": "svaricap",
        "translate": {
            "w": ("width", um),
            "l": ("length", um),
            "Nx": ("nf", int),
            "guardRingType": ("guardRingType", str),
            "guardRingDistance": ("guardRingDistance", um),
        },
        "params": [
            {},
            {"w": "9.74u", "l": "0.8u", "Nx": 2},
            {"w": "5u", "l": "0.3u", "Nx": 4},
            {"Nx": 3, "guardRingType": "nwell", "guardRingDistance": "0.6u"},
        ],
    },
    "via_stack": {
        "cell": "via_stack",
        "kwargs": {"size": None},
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

XOR_SWEEPS |= {
    "guard_ring": {
        "cell": "guard_ring",
        "translate": {
            "type": ("guardRingType", str),
            "w": ("width", um),
            "h": ("height", um),
        },
        "params": [
            {},
            {"type": "psub"},
            {"type": "nwell", "w": "10u", "h": "5u"},
            {"type": "psub", "w": "7.3u", "h": "20u"},
        ],
    },
    "sealring": {
        "cell": "sealring",
        "translate": {
            "l": ("width", um),
            "w": ("height", um),
            "edgeBox": ("edge_box", um),
        },
        "params": [
            {},
            {"l": "150u", "w": "200u"},
            {"l": "500u", "w": "300u", "edgeBox": "10u"},
        ],
    },
    "isolbox": {
        "cell": "isolbox",
        "translate": {
            "l": ("length", um),
            "w": ("width", um),
            "wellwidth": ("well_width", um),
            "diode_layer": ("diode_layer", yes),
            "cont_ring": ("cont_ring", str),
            "pwell_w": ("pwell_width", um),
        },
        "params": [
            {},
            {
                "l": "10u",
                "w": "6u",
                "wellwidth": "1.5u",
                "cont_ring": "O",
                "pwell_w": "0.5u",
            },
            {"l": "5u", "w": "8u", "cont_ring": "U", "diode_layer": "nil"},
        ],
    },
    "NoFillerStack": {
        "cell": "NoFillerStack",
        "translate": {"w": ("width", um), "l": ("length", um)}
        | {
            key: (key, yes)
            for key in (
                "noAct",
                "noGP",
                "noM1",
                "noM2",
                "noM3",
                "noM4",
                "noM5",
                "noTM1",
                "noTM2",
            )
        },
        "params": [
            {},
            {"w": "5u", "l": "20u", "noGP": "No", "noM3": "No"},
            {"w": "0.5u", "l": "1u", "noAct": "No", "noTM2": "No"},
        ],
    },
    "chipText": {
        "cell": "chipText",
        "translate": {
            "Text": ("text", str),
            "Height": ("height", float),
            "letSpc": ("letter_spacing", float),
            "Layers": ("layers", words),
        },
        "params": [
            {},
            {
                "Text": "IHP sg13g2 0123456789",
                "Height": "20",
                "Layers": "Metal1 Metal2",
            },
            {"Text": "ABCDEFGHIJKLMNOPQRSTUVWXYZ_-?", "letSpc": "5"},
        ],
    },
    "cmomi": {
        "cell": "cmomi",
        "translate": {
            "w": ("width", um),
            "l": ("length", um),
            "mmin": ("mmin", int),
            "mmax": ("mmax", int),
            "feed": ("feed", str),
            "subblock": ("subblock", bool),
        },
        "params": [
            {},
            {"feed": "same", "mmin": 2, "mmax": 4, "w": "10u", "l": "8.4u"},
            {"feed": "none", "subblock": True, "w": "3u", "l": "20u"},
            {"mmin": 3, "mmax": 3, "subblock": True},
        ],
    },
    "cmomf": {
        "cell": "cmomf",
        "translate": {
            "w": ("width", um),
            "l": ("length", um),
            "mmin": ("mmin", int),
            "mmax": ("mmax", int),
            "subblock": ("subblock", bool),
        },
        "params": [
            {},
            {"w": "10u", "l": "7.3u", "mmin": 2, "mmax": 4},
            {"mmin": 3, "mmax": 3, "subblock": 1},
            {"w": "3.33u", "l": "12.01u", "mmin": 1, "mmax": 2},
        ],
    },
    "moscap_n": {
        "cell": "moscap_n",
        "translate": {"w": ("width", um), "l": ("length", um)},
        "params": [{}, {"w": "5u", "l": "2u"}, {"w": "12u", "l": "30u"}],
    },
    "moscap_p": {
        "cell": "moscap_p",
        "translate": {"w": ("width", um), "l": ("length", um)},
        "params": [{}, {"w": "5u", "l": "2u"}, {"w": "12u", "l": "30u"}],
    },
    "schottky_nbl1": {
        "module": "schottky",
        "cell": "schottky_nbl1",
        "translate": {
            "w": ("width", um),
            "l": ("length", um),
            "Nx": ("Nx", int),
            "Ny": ("Ny", int),
        },
        "params": [
            {},
            {"Nx": 3, "Ny": 2},
            {"w": "2u", "l": "0.5u", "Nx": 2},
        ],
    },
}


# sg13cmos5l: the sg13g2 sweeps minus the devices the process lacks, with
# parameters limited to its Metal1..Metal4 + TopMetal1 stack. The MoM PyCells
# are named cap_cmomi/cap_cmomf there.
SG13CMOS5L_ABSENT = {
    "npn13G2",
    "npn13G2L",
    "npn13G2V",
    "cmim",
    "rfcmim",
    "inductor2",
    "inductor3",
    "isolbox",
    "schottky_nbl1",
}
SG13CMOS5L_SWEEPS: dict[str, dict] = {
    name: sweep for name, sweep in XOR_SWEEPS.items() if name not in SG13CMOS5L_ABSENT
} | {
    "cmomi": XOR_SWEEPS["cmomi"] | {"pycell": "cap_cmomi"},
    "cmomf": XOR_SWEEPS["cmomf"] | {"pycell": "cap_cmomf"},
    "bondpad": XOR_SWEEPS["bondpad"]
    | {
        "params": [
            {},
            {"shape": "square", "diameter": "60u"},
            {"shape": "circle"},
            {"FlipChip": "yes", "bottomMetal": "1"},
            {"shape": "circle", "diameter": "50u", "addFillerEx": "t"},
            {
                "shape": "square",
                "stack": "nil",
                "padType": "probepad",
                "passEncl": "5u",
            },
            {"hwquota": "0.8", "addFillerEx": "t", "bottomMetal": "4"},
        ],
    },
    "NoFillerStack": XOR_SWEEPS["NoFillerStack"]
    | {
        "params": [
            {},
            {"w": "5u", "l": "20u", "noGP": "No", "noM3": "No"},
            {"w": "0.5u", "l": "1u", "noAct": "No", "noTM1": "No"},
        ],
    },
    "via_stack": XOR_SWEEPS["via_stack"]
    | {
        "params": [
            {},
            {"b_layer": "Activ", "t_layer": "Metal3", "vn_columns": 3},
            {"b_layer": "Metal1", "t_layer": "TopMetal1", "vt1_rows": 2},
            {"b_layer": "Metal3", "t_layer": "TopMetal1", "vt1_columns": 3},
        ],
    },
}

FLAVOUR_SWEEPS: dict[str, dict[str, dict]] = {
    "sg13g2": XOR_SWEEPS,
    "sg13cmos5l": SG13CMOS5L_SWEEPS,
}


def known_differences(
    reasons: dict[str, str],
    measured: dict[str, dict[int, dict[tuple[int, int], float]]],
) -> dict[tuple[str, int, tuple[int, int]], tuple[float, str]]:
    """Flatten per-sweep measured XOR areas into KNOWN_DIFFERENCES entries."""
    return {
        (name, index, layer): (area, reasons[name])
        for name, cases in measured.items()
        for index, layers in cases.items()
        for layer, area in layers.items()
    }


# Reviewed expected failures, per (sweep id, sweep index, layer): the XOR area
# measured when the entry was added and the reason. test_xor_pcells fails if
# a listed layer stops differing (stale entry) or its area changes.
# Currently empty: every sweep case XORs to zero.
REASONS: dict[str, str] = {}
MEASURED_XOR_UM2: dict[str, dict[int, dict[tuple[int, int], float]]] = {}
KNOWN_DIFFERENCES = known_differences(REASONS, MEASURED_XOR_UM2)

SG13CMOS5L_REASONS: dict[str, str] = {}
SG13CMOS5L_MEASURED_XOR_UM2: dict[str, dict[int, dict[tuple[int, int], float]]] = {}

FLAVOUR_KNOWN_DIFFERENCES = {
    "sg13g2": KNOWN_DIFFERENCES,
    "sg13cmos5l": known_differences(SG13CMOS5L_REASONS, SG13CMOS5L_MEASURED_XOR_UM2),
}
