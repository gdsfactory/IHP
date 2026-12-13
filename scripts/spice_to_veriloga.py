#!/usr/bin/env python3
"""Convert a SPICE library to Verilog-A modules with oxymorph.

    python scripts/spice_to_veriloga.py IN.lib OUT.va

IHP libraries write ``.MODEL name type ( params )``; oxymorph 0.1.0 rejects the
parentheses, so they are stripped first.

Known oxymorph 0.1.0 limits (gdsfactory/oxymorph#10): ``.model`` parameters are
dropped from the paramsets and numbers are rounded, so the output is a structural
skeleton, not yet a faithful model. Do not use it for simulation until
``tests/test_spice_to_veriloga.py::test_model_parameters_survive`` stops xfailing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import oxymorph

# ponytail: single-parenthesis-level .MODEL cards only; nested parentheses would
# need a real tokenizer.
MODEL_PARENS = re.compile(r"^(\.model\s+\S+\s+\S+)\s*\(([^()]*)\)", re.I | re.M)


def spice_to_veriloga(text: str) -> str:
    """Return the Verilog-A modules for the SPICE library ``text``."""
    return oxymorph.write_vams(oxymorph.parse_spice(MODEL_PARENS.sub(r"\1 \2", text)))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.exit("usage: spice_to_veriloga.py IN.lib OUT.va")
    Path(argv[1]).write_text(spice_to_veriloga(Path(argv[0]).read_text()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
