"""Paths of the IHP SG13CMOS5L flavour."""

import pathlib

module = pathlib.Path(__file__).parent.absolute()
repo = module.parent.parent


class Path:
    module = module
    repo = repo
    cells = module / "cells"
    gds = module / "gds"
    lef = module / "lef"
    tech = module / "klayout" / "tech"
    lyt = tech / "sg13cmos5l.lyt"
    lyp = tech / "sg13cmos5l.lyp"


PATH = Path()
__all__ = ["PATH"]
