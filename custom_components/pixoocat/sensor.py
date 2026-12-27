"""The RevenueCat numbers as sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .engine.face import Stats
from .entity import PixoocatEntity
from .watchface import PixoocatConfigEntry, PixoocatCoordinator


@dataclass(frozen=True, kw_only=True)
class PixoocatSensorDescription(SensorEntityDescription):
    """A sensor and where its number comes from."""

    value: Callable[[Stats], float | None]
    money: bool = False


SENSORS = (
    PixoocatSensorDescription(
        key="revenue_today", value=lambda s: s.today, money=True, state_class=SensorStateClass.TOTAL
    ),
    PixoocatSensorDescription(key="revenue_28_days", value=lambda s: s.rev28, money=True),
    PixoocatSensorDescription(key="mrr", value=lambda s: s.mrr, money=True),
    PixoocatSensorDescription(
        key="active_users", value=lambda s: s.users, state_class=SensorStateClass.MEASUREMENT
    ),
    PixoocatSensorDescription(
        key="active_subscriptions", value=lambda s: s.subs, state_class=SensorStateClass.MEASUREMENT
    ),
    PixoocatSensorDescription(
        key="active_trials", value=lambda s: s.trials, state_class=SensorStateClass.MEASUREMENT
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: PixoocatConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors."""
    async_add_entities(PixoocatSensor(entry.runtime_data, description) for description in SENSORS)


class PixoocatSensor(PixoocatEntity, SensorEntity):
    """One RevenueCat number."""

    entity_description: PixoocatSensorDescription

    def __init__(self, coordinator: PixoocatCoordinator, description: PixoocatSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if description.money:
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = coordinator.data.currency
            self._attr_suggested_display_precision = 2

    @property
    def native_value(self) -> float | None:
        """The latest number."""
        return self.entity_description.value(self.coordinator.data)

    @property
    def last_reset(self) -> datetime | None:
        """Revenue today starts again at local midnight."""
        return dt_util.start_of_local_day() if self.entity_description.key == "revenue_today" else None
