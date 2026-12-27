"""An event for every sale, to start automations with."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .engine.face import Sale
from .entity import PixoocatEntity
from .watchface import SALE_TYPES, TEST, PixoocatConfigEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: PixoocatConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sale event."""
    async_add_entities([PixoocatSale(entry.runtime_data, "sale")])


class PixoocatSale(PixoocatEntity, EventEntity):
    """Fires when a celebration starts."""

    _attr_event_types = [*SALE_TYPES.values(), TEST]

    async def async_added_to_hass(self) -> None:
        """Listen for celebrations."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.coordinator.sale_signal, self._async_celebrated)
        )

    @callback
    def _async_celebrated(self, kind: str, sale: Sale) -> None:
        self._trigger_event(
            kind,
            {
                "amount": sale.amount,
                "currency": sale.currency,
                "product": sale.product or None,
                "country": sale.country or None,
                "app": sale.app or None,
            },
        )
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """The last sale stays visible while RevenueCat cannot be reached."""
        return True
