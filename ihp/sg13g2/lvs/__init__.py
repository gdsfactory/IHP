"""gflvs LVS rules for IHP SG13G2.

Usage: ``gflvs.run_lvs(netlist, lib, DEFAULT_LVS_CONFIG, topcell=component.name)``. An empty topcell
picks gdsfactory's ``$$$CONTEXT_INFO$$$`` cell (doplaydo/gflvs#137), so pass it.

``gflvs`` is a core dependency, but it is imported only here: importing ``ihp`` itself never imports it.
"""

from ihp.sg13g2.lvs.rules import (
    DEFAULT_LVS_CONFIG,
    DEVICE_TEMPLATES,
    LAYER_CONNECTIVITY,
    PARAMETER_EXTRACTORS,
    PIN_NAMED_LVS_CONFIG,
    build_lvs_config,
    label_ports,
)

__all__ = [
    "DEFAULT_LVS_CONFIG",
    "DEVICE_TEMPLATES",
    "LAYER_CONNECTIVITY",
    "PIN_NAMED_LVS_CONFIG",
    "PARAMETER_EXTRACTORS",
    "build_lvs_config",
    "label_ports",
]
