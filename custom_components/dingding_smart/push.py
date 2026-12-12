"""Long lived push connection to the lancens push server.

Protocol (recovered from com.lancens.libpush.api.PushThread and the JNI
bridge in lib/arm64-v8a/libIVIEWSPUSH.so):

    TLS 1.2  ->  <push_host>:11001
    frame    ->  little endian int32 cmd | little endian int32 length | payload

    cmd 1  client -> server   registration JSON
           {"imei":"<random>_<user id>","imsi":"<random>_<user id>",
            "type":"<model>","brand":"<brand>","bundle_id":"com.lancens.wxdoorbell"}
    cmd 2  server -> client   {"token":"...","status":"0"}
    cmd 3  server -> client   event JSON (see PushEvent)
    cmd 0  both ways          keep-alive / acknowledgement

The push server routes messages by the user id appended to "imei", which is
why no extra token upload is needed after registration.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import ssl
import string
import struct
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .const import (
    BUNDLE_ID,
    CMD_HEART,
    CMD_PUSH,
    CMD_REGISTER,
    CMD_TOKEN,
    CONTENT_TO_EVENT,
    EVENT_DOORBELL,
    EVENT_LOCK,
    EVENT_OTHER,
    EVENT_TYPE_LABELS,
    EVENT_UNLOCK,
    FRAME_HEADER,
    HISTORY_TYPE_CALL,
    PUSH_PORT,
    PUSH_READ_TIMEOUT,
    PUSH_RECONNECT_MAX,
    PUSH_RECONNECT_MIN,
    TYPE_TO_EVENT,
)

_LOGGER = logging.getLogger(__name__)

_ALPHABET = string.ascii_letters + string.digits

# Nothing legitimate comes close; guards against a garbage header.
MAX_FRAME_SIZE = 1 << 20


def _random_tag(length: int = 12) -> str:
    return "".join(random.choice(_ALPHABET) for _ in range(length))


def _device_tag(user_id: str) -> str:
    """Build the pseudo IMEI the vendor uses as a push routing key.

    LibPushUtils.getRandomStringWithCache() produces
    ``<epoch millis>_<12 random chars>_<user id>``; the server reads the
    user id from the *last* underscore separated segment, so the three
    part layout matters.
    """
    return f"{int(time.time() * 1000)}_{_random_tag()}_{user_id}"


def _b64_json(value: str) -> dict[str, Any]:
    """Decode one of the base64 encoded JSON blobs used by the protocol."""
    if not value:
        return {}
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4))
        decoded = json.loads(raw.decode("utf-8"))
        return decoded if isinstance(decoded, dict) else {}
    except Exception:  # noqa: BLE001 - malformed payloads must never kill the link
        return {}


@dataclass
class PushEvent:
    """One decoded push message."""

    uid: str
    type: str
    action: str
    alert: str = ""
    message: str = ""
    name: str = ""
    device: str = ""
    guid: str = ""
    image_url: str = ""
    func: str = ""
    timestamp: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "PushEvent":
        aps: dict[str, Any] = {}
        if isinstance(payload.get("aps"), dict):
            aps = payload["aps"]
        elif payload.get("aps2"):
            aps = _b64_json(str(payload["aps2"]))

        info = _b64_json(str(payload.get("info") or ""))
        other = str(payload.get("other") or "")

        transfer_token = ""
        if str(payload.get("type")) == "100" and "," in other:
            transfer_token, _, image = other.partition(",")
            other = image

        timestamp = float(info.get("ts") or 0)
        if timestamp > 1e11:  # milliseconds
            timestamp /= 1000

        return cls(
            uid=str(payload.get("uid") or ""),
            type=str(payload.get("type") or ""),
            action=str(payload.get("action") or ""),
            alert=str(aps.get("alert") or ""),
            message=str(aps.get("message") or ""),
            name=str(aps.get("name") or ""),
            device=str(payload.get("device") or ""),
            guid=str(payload.get("guid") or ""),
            image_url=other,
            func=str(payload.get("func") or ""),
            timestamp=timestamp or time.time(),
            raw=payload,
        )

    @classmethod
    def from_history(cls, item: dict[str, Any]) -> "PushEvent":
        """Build an event from one row of /v1/api/user/device/event/new.

        The history rows are richer than the socket frames: ``info`` holds the
        device level detail and ``img`` is a base64 wrapped snapshot URL.
        """
        info = item.get("info")
        if not isinstance(info, dict):
            info = {}

        outer = str(item.get("type") or "")
        device_kind = str(info.get("event_device") or "")

        # content is a hex encoded credential code: 0 fingerprint, 1 password,
        # 2 card, 3 remote/app, 4 key, 5 iris, 6 palm, 7 finger vein, 8 face.
        try:
            code = str(int(str(info.get("content") or "0"), 16))
        except ValueError:
            code = ""

        if outer == HISTORY_TYPE_CALL or device_kind == "CALL":
            event_type = EVENT_DOORBELL
        elif device_kind in ("LOCK_PUSH", "BLE_PUSH"):
            event_type = CONTENT_TO_EVENT.get(code, EVENT_UNLOCK)
        elif outer == "6":
            event_type = EVENT_LOCK
        else:
            event_type = TYPE_TO_EVENT.get(outer, EVENT_OTHER)

        user_id = str(info.get("user_id") or item.get("event_user_id") or "")
        user_name = str(info.get("user_name") or "")
        if not user_name and user_id and user_id not in ("0", "255", "65535"):
            user_name = f"用户 {user_id}"

        image_url = str(item.get("img") or "")
        if image_url:
            try:
                image_url = base64.b64decode(image_url).decode("utf-8", "replace")
            except (ValueError, TypeError):
                pass

        try:
            timestamp = float(item.get("time_stamp") or 0)
        except (TypeError, ValueError):
            timestamp = 0.0
        if timestamp > 1e11:
            timestamp /= 1000

        return cls(
            uid=str(item.get("uid") or ""),
            type=event_type,
            action=device_kind or ("call" if event_type == EVENT_DOORBELL else ""),
            alert=EVENT_TYPE_LABELS.get(event_type, ""),
            message=user_name,
            name=str(item.get("name") or ""),
            device=str(item.get("device") or ""),
            guid=str(item.get("event_guid") or ""),
            image_url=image_url,
            func=code,
            timestamp=timestamp or time.time(),
            raw=item,
        )


def build_ssl_context() -> ssl.SSLContext:
    """The push server only accepts legacy RSA key exchange suites."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        context.maximum_version = ssl.TLSVersion.TLSv1_2
    except (AttributeError, ValueError):  # pragma: no cover - very old python
        pass
    try:
        context.set_ciphers("ALL:@SECLEVEL=0")
    except ssl.SSLError:  # pragma: no cover - LibreSSL
        context.set_ciphers("DEFAULT")
    return context


class PushClient:
    """Keeps one SSL socket open and turns frames into PushEvent objects."""

    def __init__(
        self,
        host: str,
        user_id: int | str,
        on_event: Callable[[PushEvent], None],
        on_state: Callable[[bool], None],
    ) -> None:
        self._host = host
        self._user_id = str(user_id or "0")
        self._on_event = on_event
        self._on_state = on_state
        self._stopped = False
        self._connected = False
        self.token: str = ""
        self._writer: asyncio.StreamWriter | None = None

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def user_id(self) -> str:
        return self._user_id

    def stop(self) -> None:
        self._stopped = True
        if self._writer is not None:
            try:
                self._writer.close()
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------------
    def _set_state(self, value: bool) -> None:
        if self._connected == value:
            return
        self._connected = value
        self._on_state(value)

    def _register_payload(self) -> bytes:
        payload = {
            "imei": _device_tag(self._user_id),
            "imsi": _device_tag(self._user_id),
            "type": "HomeAssistant",
            "brand": "HomeAssistant",
            "bundle_id": BUNDLE_ID,
        }
        return json.dumps(payload, separators=(",", ":")).encode("utf-8")

    # ------------------------------------------------------------------
    async def async_run(self) -> None:
        """Reconnect forever until stop() is called."""
        backoff = PUSH_RECONNECT_MIN
        while not self._stopped:
            started = time.monotonic()
            try:
                await self._async_session()
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - keep the loop alive
                _LOGGER.debug("push session ended: %s", err)
            finally:
                self._set_state(False)
                self._writer = None

            if self._stopped:
                break

            # A session that lived long enough resets the backoff.
            if time.monotonic() - started > 60:
                backoff = PUSH_RECONNECT_MIN
            _LOGGER.debug("reconnecting to %s in %ss", self._host, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, PUSH_RECONNECT_MAX)

    async def _async_session(self) -> None:
        reader, writer = await asyncio.open_connection(
            self._host,
            PUSH_PORT,
            ssl=build_ssl_context(),
            server_hostname=self._host,
        )
        self._writer = writer
        _LOGGER.debug("push link established to %s:%s", self._host, PUSH_PORT)
        self._set_state(True)

        try:
            writer.write(self._frame(CMD_REGISTER, self._register_payload()))
            await writer.drain()

            while not self._stopped:
                header = await asyncio.wait_for(
                    reader.readexactly(8), timeout=PUSH_READ_TIMEOUT
                )
                cmd, length = struct.unpack(FRAME_HEADER, header)
                _LOGGER.debug("push frame cmd=%s len=%s", cmd, length)
                if length < 0 or length > MAX_FRAME_SIZE:
                    raise ValueError(f"implausible frame length {length}")
                body = await reader.readexactly(length) if length > 0 else b""

                if cmd == CMD_PUSH:
                    self._handle_push(body)
                elif cmd == CMD_TOKEN:
                    self._handle_token(body)
                # Acknowledge / keep-alive: the app answers every frame with
                # its current timestamp under cmd 0.
                stamp = str(int(time.time() * 1000)).encode("ascii")
                writer.write(self._frame(CMD_HEART, stamp))
                await writer.drain()
        finally:
            try:
                writer.close()
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------------
    @staticmethod
    def _frame(cmd: int, payload: bytes) -> bytes:
        return struct.pack(FRAME_HEADER, cmd, len(payload)) + payload

    def _handle_token(self, body: bytes) -> None:
        try:
            data = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            return
        self.token = str(data.get("token") or "")
        _LOGGER.debug("push registration accepted (token=%s)", self.token[:8] + "...")

    def _handle_push(self, body: bytes) -> None:
        try:
            payload = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            _LOGGER.warning("undecodable push frame: %r", body[:200])
            return
        if not isinstance(payload, dict):
            return
        event = PushEvent.from_payload(payload)
        _LOGGER.debug(
            "push event uid=%s type=%s action=%s alert=%s",
            event.uid,
            event.type,
            event.action,
            event.alert,
        )
        try:
            self._on_event(event)
        except Exception:  # noqa: BLE001 - never break the socket
            _LOGGER.exception("push handler failed")
