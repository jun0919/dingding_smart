"""Event entity: one HA event per doorbell ring / unlock."""

from __future__ import annotations

import logging

from homeassistant.components.event import EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Device
from .const import (
    DOMAIN,
    EVENT_DOORBELL,
    EVENT_OTHER,
    EVENT_TYPES,
    TYPE_TO_EVENT,
)
from .coordinator import SIGNAL_EVENT, DingdingCoordinator
from .entity import DingdingEntity
from .push import PushEvent

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: DingdingCoordinator = entry.runtime_data
    async_add_entities(
        DingdingEventEntity(coordinator, device)
        for device in coordinator.devices.values()
    )


def resolve_event_type(event: PushEvent) -> str:
    """Map a raw push message onto a stable HA event type."""
    if event.action == "call":
        return EVENT_DOORBELL
    return TYPE_TO_EVENT.get(event.type, EVENT_OTHER)


class DingdingEventEntity(DingdingEntity, EventEntity):
    """Fires whenever the lock reports something worth reacting to."""

    _attr_translation_key = "event"
    _attr_event_types = EVENT_TYPES

    def __init__(self, coordinator: DingdingCoordinator, device: Device) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = f"{device.uid}_event"
        # Replay the last known event so a restart does not look "empty".
        last = coordinator.last_event(device.uid)
        if last is not None:
            self._attr_event_type = resolve_event_type(last)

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
    def _handle_push(self, event: PushEvent) -> None:
        attributes = {
            "alert": event.alert,
            "message": event.message,
            "name": event.name,
            "raw_type": event.type,
            "action": event.action,
            "device": event.device,
            "image_url": event.image_url,
            "event_timestamp": event.timestamp,
        }
        self._trigger_event(resolve_event_type(event), attributes)
        self.async_write_ha_state()
