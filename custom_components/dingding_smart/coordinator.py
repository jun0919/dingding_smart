"""Coordinator: polls the device list and the event log."""

from __future__ import annotations

import logging
import time
from datetime import time as dt_time
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import Device, DingdingApi, DingdingApiError, DingdingAuthError
from .const import (
    DEFAULT_NIGHT_END,
    DEFAULT_NIGHT_INTERVAL,
    DEFAULT_NIGHT_START,
    DEFAULT_POLL_INTERVAL,
    DEVICE_LIST_TTL,
    DOMAIN,
    EVENT_SCAN_INTERVAL,
)
from .push import PushEvent

_LOGGER = logging.getLogger(__name__)

SIGNAL_EVENT = f"{DOMAIN}_event"

# Guard against the seen/emitted sets growing without bound on long uptimes.
_MAX_TRACKED = 500


class DingdingCoordinator(DataUpdateCoordinator[dict[str, Device]]):
    """Holds devices and the most recent event per device."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: DingdingApi,
        *,
        day_interval: int = DEFAULT_POLL_INTERVAL,
        night_start: str = DEFAULT_NIGHT_START,
        night_end: str = DEFAULT_NIGHT_END,
        night_interval: int = DEFAULT_NIGHT_INTERVAL,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=EVENT_SCAN_INTERVAL,
        )
        self.api = api
        self.day_interval = max(1, int(day_interval))
        self.night_interval = max(1, int(night_interval))
        self.night_start = _parse_time(night_start, DEFAULT_NIGHT_START)
        self.night_end = _parse_time(night_end, DEFAULT_NIGHT_END)
        self.last_events: dict[str, PushEvent] = {}
        self._unknown_uid_refresh_scheduled = False
        self._devices: list[Device] = []
        self._devices_fetched_at = 0.0
        self._seen_guids: dict[str, set[str]] = {}
        self._emitted_guids: set[str] = set()

    # ------------------------------------------------------------------
    # polling
    # ------------------------------------------------------------------
    async def _async_update_data(self) -> dict[str, Device]:
        await self._async_refresh_devices()
        await self._async_poll_events()
        # Re-arm the timer with whichever interval applies to the current hour.
        self.update_interval = self.current_interval()
        return {device.uid: device for device in self._devices}

    def current_interval(self) -> timedelta:
        """Interval for right now: the night value inside the window, else day."""
        if _in_window(dt_util.now().time(), self.night_start, self.night_end):
            return timedelta(seconds=self.night_interval)
        return timedelta(seconds=self.day_interval)

    async def _async_refresh_devices(self) -> None:
        fresh = time.monotonic() - self._devices_fetched_at < DEVICE_LIST_TTL
        if self._devices and fresh:
            return
        try:
            devices = await self.api.async_get_devices()
        except DingdingAuthError as err:
            raise UpdateFailed(f"authentication rejected: {err}") from err
        except DingdingApiError as err:
            raise UpdateFailed(str(err)) from err
        self._devices = devices
        self._devices_fetched_at = time.monotonic()

    async def _async_poll_events(self) -> None:
        """Poll the event log and emit anything not seen before.

        The first pass only records what already exists so a restart does not
        replay days of history as fresh notifications.
        """
        for device in self._devices:
            try:
                rows = await self.api.async_get_events(device.uid)
            except DingdingApiError as err:
                _LOGGER.debug("event poll failed for %s: %s", device.uid, err)
                continue

            guids = {
                str(row.get("event_guid") or "")
                for row in rows
                if row.get("event_guid")
            }
            known = self._seen_guids.get(device.uid)
            if known is None:
                self._seen_guids[device.uid] = guids
                continue

            new_guids = guids - known
            if len(known) > _MAX_TRACKED:
                self._seen_guids[device.uid] = guids
            else:
                known |= guids

            if not new_guids:
                continue
            for row in rows:
                if str(row.get("event_guid") or "") in new_guids:
                    self._handle_push(PushEvent.from_history(row))

    @callback
    def _handle_push(self, event: PushEvent) -> None:
        # eventList and oneList repeat the same doorbell under one guid.
        if event.guid:
            if event.guid in self._emitted_guids:
                return
            if len(self._emitted_guids) > _MAX_TRACKED:
                self._emitted_guids.clear()
            self._emitted_guids.add(event.guid)

        self.last_events[event.uid] = event
        async_dispatcher_send(self.hass, f"{SIGNAL_EVENT}_{event.uid}", event)
        async_dispatcher_send(self.hass, SIGNAL_EVENT, event)

        if event.uid and self.data is not None and event.uid not in self.data:
            self._schedule_refresh_for_unknown_device()

    @callback
    def _schedule_refresh_for_unknown_device(self) -> None:
        if self._unknown_uid_refresh_scheduled:
            return
        self._unknown_uid_refresh_scheduled = True

        async def _refresh() -> None:
            self._unknown_uid_refresh_scheduled = False
            await self.async_request_refresh()

        self.hass.async_create_task(_refresh())

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @property
    def devices(self) -> dict[str, Device]:
        return self.data or {}

    def last_event(self, uid: str) -> PushEvent | None:
        return self.last_events.get(uid)

    def event_attributes(self, uid: str) -> dict[str, Any]:
        event = self.last_events.get(uid)
        if event is None:
            return {}
        return {
            "event_type": event.type,
            "action": event.action,
            "alert": event.alert,
            "message": event.message,
            "name": event.name,
            "device": event.device,
            "image_url": event.image_url,
            "timestamp": event.timestamp,
        }


def _parse_time(value: Any, fallback: str) -> dt_time:
    """Parse "HH:MM" / "HH:MM:SS" into a time object."""
    if isinstance(value, dt_time):
        return value
    text = str(value or fallback)
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return dt_time.fromisoformat(text)
        except ValueError:
            continue
    return dt_time.fromisoformat(fallback)


def _in_window(now: dt_time, start: dt_time, end: dt_time) -> bool:
    """True when now falls inside [start, end), wrapping past midnight."""
    if start == end:
        return False
    if start < end:
        return start <= now < end
    return now >= start or now < end
