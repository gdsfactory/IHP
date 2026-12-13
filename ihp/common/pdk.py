"""The `Pdk` subclass shared by every IHP flavour."""

from typing import ClassVar

import gdsfactory as gf
from gdsfactory.pdk import Pdk
from pdk_schema import MaterialCard

__all__ = ["IhpPdk"]


class IhpPdk(Pdk):
    """IHP PDK with schema-backed material cards.

    Activating a flavour other than the last activated one clears the
    gdsfactory cell cache: cells whose arguments the active PDK resolves by
    name (``cross_section="strip"``, ``doe="bondpad"``, ...) have the same
    name in both flavours but different geometry, and the kfactory layout
    cache would hand out the other flavour's cell. Components built before
    the switch are invalidated.
    """

    material_cards: dict[str, MaterialCard]
    # Name of the IhpPdk activated last, shared by every flavour.
    last_activated: ClassVar[str | None] = None

    def __init__(self, *, material_cards: dict[str, MaterialCard], **pdk_data):
        super().__init__(**pdk_data)
        self.material_cards = material_cards

    def activate(self, force: bool = False) -> None:
        """Activate this PDK, clearing the cell cache on a flavour switch."""
        if IhpPdk.last_activated not in (None, self.name):
            gf.clear_cache()
        IhpPdk.last_activated = self.name
        super().activate(force=force)
