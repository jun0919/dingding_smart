"""Dingding Smart (叮叮智能) doorbell / lock integration for Home Assistant."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.typing import ConfigType

from .api import DingdingApi, DingdingApiError, DingdingAuthError
from .const import (
    CONF_EMAIL,
    CONF_NIGHT_END,
    CONF_NIGHT_INTERVAL,
    CONF_NIGHT_START,
    CONF_PASSWORD,
    CONF_POLL_INTERVAL,
    CONF_REGION,
    DEFAULT_NIGHT_END,
    DEFAULT_NIGHT_INTERVAL,
    DEFAULT_NIGHT_START,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    EVENT_TYPE_LABELS,
    REGION_CHN,
    SERVICE_UNLOCK,
)
from .coordinator import SIGNAL_EVENT, DingdingCoordinator
from .event import resolve_event_type
from .push import PushEvent

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.SENSOR,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

UNLOCK_SCHEMA = vol.Schema(
    {
        vol.Optional("device_id"): cv.string,
        vol.Optional("uid"): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the account wide service once."""
    hass.data.setdefault(DOMAIN, {})

    async def _async_unlock(call: ServiceCall) -> None:
        uid = call.data.get("uid")
        device_id = call.data.get("device_id")
        if not uid and device_id:
            registry = dr.async_get(hass)
            device = registry.async_get(device_id)
            if device is None:
                raise HomeAssistantError(f"unknown device_id {device_id}")
            for domain, identifier in device.identifiers:
                if domain == DOMAIN:
                    uid = identifier
                    break
        if not uid:
            raise HomeAssistantError("either device_id or uid is required")

        for coordinator in hass.data[DOMAIN].values():
            if uid in coordinator.devices or coordinator.last_event(uid) is not None:
                try:
                    await coordinator.api.async_unlock(uid)
                except (DingdingApiError, DingdingAuthError) as err:
                    raise HomeAssistantError(f"unlock failed: {err}") from err
                _LOGGER.info("remote unlock sent to %s", uid)
                return
        raise HomeAssistantError(f"device {uid} is not managed by this integration")

    hass.services.async_register(
        DOMAIN, SERVICE_UNLOCK, _async_unlock, schema=UNLOCK_SCHEMA
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one account."""
    hass.data.setdefault(DOMAIN, {})

    api = DingdingApi(
        async_get_clientsession(hass),
        entry.data.get(CONF_REGION, REGION_CHN),
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
    )
    try:
        await api.async_login()
    except DingdingAuthError as err:
        # Let HA keep the entry and surface a re-auth prompt instead of
        # silently leaving the integration unloaded.
        raise ConfigEntryAuthFailed(f"login rejected: {err}") from err
    except DingdingApiError as err:
        raise ConfigEntryNotReady(f"cannot reach the dingding cloud: {err}") from err

    options = entry.options
    coordinator = DingdingCoordinator(
        hass,
        api,
        day_interval=options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
        night_start=options.get(CONF_NIGHT_START, DEFAULT_NIGHT_START),
        night_end=options.get(CONF_NIGHT_END, DEFAULT_NIGHT_END),
        night_interval=options.get(CONF_NIGHT_INTERVAL, DEFAULT_NIGHT_INTERVAL),
    )
    coordinator.update_interval = coordinator.current_interval()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    hass.data[DOMAIN][entry.entry_id] = coordinator

    @callback
    def _fire_bus_event(event: PushEvent) -> None:
        hass.bus.async_fire(
            f"{DOMAIN}_event",
            {
                "uid": event.uid,
                "event_type": resolve_event_type(event),
                "label": EVENT_TYPE_LABELS.get(resolve_event_type(event), event.type),
                "raw_type": event.type,
                "action": event.action,
                "alert": event.alert,
                "message": event.message,
                "name": event.name,
                "device": event.device,
                "image_url": event.image_url,
                "timestamp": event.timestamp,
            },
        )

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_EVENT, _fire_bus_event))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Tear the socket down and unload the platforms."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator: DingdingCoordinator | None = hass.data[DOMAIN].pop(
            entry.entry_id, None
        )
        if coordinator is not None:
            await coordinator.async_shutdown()
    return unloaded
