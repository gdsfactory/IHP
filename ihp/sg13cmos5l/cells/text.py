"""Text cells, on TopMetal1 (the top metal)."""

from functools import partial

from ihp.sg13g2.cells import text
from ihp.sg13g2.cells.text import chipText

text_rectangular = partial(text.text_rectangular, layer="TopMetal1drawing")
text_rectangular_multi_layer = partial(
    text.text_rectangular_multi_layer, layers=("TopMetal1drawing",)
)

__all__ = ["chipText", "text_rectangular", "text_rectangular_multi_layer"]
