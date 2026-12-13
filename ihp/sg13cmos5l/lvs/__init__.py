"""gflvs LVS rules for IHP SG13CMOS5L (see :mod:`ihp.sg13cmos5l.lvs.rules`).

``gflvs`` is imported only here: importing ``ihp.sg13cmos5l`` never imports it.
"""

from ihp.sg13cmos5l.lvs.rules import (
    DEFAULT_LVS_CONFIG,
    DEVICE_TEMPLATES,
    LAYER_CONNECTIVITY,
    PIN_NAMED_LVS_CONFIG,
    label_ports,
)

__all__ = [
    "DEFAULT_LVS_CONFIG",
    "DEVICE_TEMPLATES",
    "LAYER_CONNECTIVITY",
    "PIN_NAMED_LVS_CONFIG",
    "label_ports",
]
