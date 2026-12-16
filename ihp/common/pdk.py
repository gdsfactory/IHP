"""The `Pdk` subclass shared by every IHP flavour."""

from gdsfactory.pdk import Pdk
from pdk_schema import MaterialCard

__all__ = ["IhpPdk"]


class IhpPdk(Pdk):
    """IHP PDK with schema-backed material cards."""

    material_cards: dict[str, MaterialCard]

    def __init__(self, *, material_cards: dict[str, MaterialCard], **pdk_data):
        super().__init__(**pdk_data)
        self.material_cards = material_cards
