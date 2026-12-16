"""Paths of the IHP SG13G2 flavour."""

import pathlib

module = pathlib.Path(__file__).parent.absolute()
repo = module.parent.parent


class Path:
    module = module
    repo = repo
    cells = module / "cells"
    samples = module / "samples"
    data = samples / "data"
    gds = module / "gds"

    lyp = module / "klayout" / "tech" / "layers.lyp"
    lyp_yaml = module / "layers.yaml"
    lyt = module / "klayout" / "tech" / "tech.lyt"
    layers_yaml = module / "layers.yaml"
    tech = module / "klayout" / "tech"


PATH = Path()
__all__ = ["PATH"]
