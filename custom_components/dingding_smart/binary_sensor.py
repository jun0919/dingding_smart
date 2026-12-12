"""Binary sensors: doorbell ringing pulse and device reachability."""

from __future__ import annotations

import logging
from datetime import datetime

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .api import Device
from .const import (
    CONF_DOORBELL_SECONDS,
    DOORBELL_ON_SECONDS,
    PUSH_TYPE_ONLINE,
)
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
    seconds = entry.options.get(CONF_DOORBELL_SECONDS, DOORBELL_ON_SECONDS)
    entities: list[BinarySensorEntity] = []
    for device in coordinator.devices.values():
        entities.append(DingdingDoorbellSensor(coordinator, device, seconds))
        entities.append(DingdingOnlineSensor(coordinator, device))
    async_add_entities(entities)


class DingdingDoorbellSensor(DingdingEntity, BinarySensorEntity):
    """Turns on when somebody presses the button, then clears itself."""

    _attr_translation_key = "doorbell"
    _attr_icon = "mdi:doorbell-video"

    def __init__(
        self, coordinator: DingdingCoordinator, device: Device, seconds: int
    ) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = f"{device.uid}_doorbell"
        self._attr_is_on = False
        self._seconds = seconds
        self._cancel_off = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_EVENT}_{self.device_uid}",
                self._handle_push,
            )
        )
        self.async_on_remove(self._cancel_timer)

    @callback
    def _cancel_timer(self) -> None:
        if self._cancel_off is not None:
            self._cancel_off()
            self._cancel_off = None

    @callback
    def _handle_push(self, event: PushEvent) -> None:
        if resolve_event_type(event) != "doorbell":
            return
        self._cancel_timer()
        self._attr_is_on = True
        self.async_write_ha_state()

        @callback
        def _clear(_now: datetime) -> None:
            self._cancel_off = None
            self._attr_is_on = False
            self.async_write_ha_state()

        self._cancel_off = async_call_later(self.hass, self._seconds, _clear)

    @property
    def extra_state_attributes(self):
        event = self.coordinator.last_event(self.device_uid)
        if event is None or resolve_event_type(event) != "doorbell":
            return None
        return {
            "last_ring": dt_util.utc_from_timestamp(event.timestamp).isoformat(),
            "image_url": event.image_url or None,
            "message": event.message or None,
        }


class DingdingOnlineSensor(DingdingEntity, BinarySensorEntity):
    """Reachability, taken from the online_type field of the device list."""

    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: DingdingCoordinator, device: Device) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = f"{device.uid}_online"

    @property
    def is_on(self) -> bool | None:
        online_type = self.device.raw.get("online_type")
        if online_type is None:
            return None
        try:
            return int(online_type) == int(PUSH_TYPE_ONLINE)
        except (TypeError, ValueError):
            return None
