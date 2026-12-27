"""A button that plays a test celebration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import PixoocatEntity
from .watchface import PixoocatConfigEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: PixoocatConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the button."""
    async_add_entities([PixoocatTestButton(entry.runtime_data, "test_celebration")])


class PixoocatTestButton(PixoocatEntity, ButtonEntity):
    """Plays a made-up sale on the Pixoo."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_press(self) -> None:
        """Queue the celebration."""
        self.coordinator.watchface.test_celebration()

    @property
    def available(self) -> bool:
        """Works without RevenueCat too."""
        return True
