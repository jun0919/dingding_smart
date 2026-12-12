"""Shared entity plumbing."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Device
from .const import DOMAIN
from .coordinator import DingdingCoordinator


class DingdingEntity(CoordinatorEntity[DingdingCoordinator]):
    """Base class tying an entity to one physical doorbell/lock."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DingdingCoordinator, device: Device) -> None:
        super().__init__(coordinator)
        self.device_uid = device.uid
        self._fallback_device = device
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.uid)},
            name=device.name,
            manufacturer="叮叮智能 (lancens)",
            model=device.model or None,
            serial_number=device.serial or None,
        )

    @property
    def device(self) -> Device:
        return self.coordinator.devices.get(self.device_uid, self._fallback_device)
