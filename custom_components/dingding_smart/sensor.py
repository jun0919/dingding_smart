"""Sensors: battery level and the last reported event."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Device
from .const import EVENT_TYPE_LABELS
from .coordinator import SIGNAL_EVENT, DingdingCoordinator
from .entity import DingdingEntity
from .event import resolve_event_type
from .push import PushEvent

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: DingdingCoordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    for device in coordinator.devices.values():
        entities.append(DingdingBatterySensor(coordinator, device))
        entities.append(DingdingLastEventSensor(coordinator, device))
    async_add_entities(entities)


class DingdingBatterySensor(DingdingEntity, SensorEntity):
    _attr_translation_key = "battery"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: DingdingCoordinator, device: Device) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = f"{device.uid}_battery"

    @property
    def native_value(self) -> int | None:
        return self.device.battery


class DingdingLastEventSensor(DingdingEntity, SensorEntity):
    _attr_translation_key = "last_event"
    _attr_icon = "mdi:history"

    def __init__(self, coordinator: DingdingCoordinator, device: Device) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = f"{device.uid}_last_event"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_EVENT}_{self.device_uid}",
                self._handle_push,
            )
        )

    @callback
    def _handle_push(self, _event: PushEvent) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> str | None:
        event = self.coordinator.last_event(self.device_uid)
        if event is None:
            return None
        return EVENT_TYPE_LABELS.get(resolve_event_type(event), event.type)

    @property
    def extra_state_attributes(self):
        return self.coordinator.event_attributes(self.device_uid) or None
