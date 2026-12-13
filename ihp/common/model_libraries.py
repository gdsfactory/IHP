"""Model-library references of cell schematics, shared by the IHP flavours."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from kfactory.schematic import DSchematic

__all__ = ["REPO", "library_sections", "retarget_models"]

REPO = Path(__file__).resolve().parent.parent.parent

# A section definition: ngspice `.LIB name` (one word; `.lib file name` is an
# include), VACASK `section name`.
SECTION = re.compile(r"^\s*(?:\.lib|section)\s+(\S+)\s*$", re.IGNORECASE | re.MULTILINE)


@cache
def library_sections(path: Path) -> frozenset[str]:
    """Names of the sections a model library defines."""
    return frozenset(SECTION.findall(path.read_text(errors="replace")))


def retarget_models(s: DSchematic, source: str, target: str) -> DSchematic:
    """Point the schematic's model libraries from flavour ``source`` to ``target``.

    Each ``ihp/<source>/models/...`` library becomes ``ihp/<target>/models/...``,
    keeping only the sections the target library defines. A model whose
    target library does not exist (e.g. no VACASK port) is dropped.

    Raises:
        ValueError: if no model is left, or a model with sections keeps none.
    """
    models = []
    for model in s.info.get("models", []):
        library = model["library"].replace(f"ihp/{source}/", f"ihp/{target}/")
        path = REPO / library
        if not path.is_file():
            continue
        sections = [x for x in model["sections"] if x in library_sections(path)]
        if model["sections"] and not sections:
            raise ValueError(f"{library} defines none of {model['sections']}")
        models.append(model | {"library": library, "sections": sections})
    if s.info.get("models") and not models:
        raise ValueError(f"no {target} model library for {s.info['models']}")
    s.info["models"] = models
    return s
