#!/usr/bin/env python3
"""Convert a SPICE library to Verilog-A modules with oxymorph.

Usage::

    python scripts/spice_to_veriloga.py IN.lib OUT.va
"""

from __future__ import annotations

import sys
from pathlib import Path

import oxymorph


def spice_to_veriloga(text: str) -> str:
    """Return the Verilog-A modules for the SPICE library ``text``."""
    return oxymorph.write_vams(oxymorph.parse_spice(text))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.exit("usage: spice_to_veriloga.py IN.lib OUT.va")
    Path(argv[1]).write_text(spice_to_veriloga(Path(argv[0]).read_text()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
