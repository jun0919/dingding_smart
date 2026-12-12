"""HTTP client for the Dingding Smart (lancens) cloud.

Reverse engineered from 叮叮智能.apk / com.lancens.wxdoorbell:

    POST /v2/api/user/login/sign  body = {"code":"LSS001","data":RSA(json)}
    POST /v2/api/user/login/new   body = plain json (fallback when RSA fails)
    GET  /v1/api/user/all/device/list          header Token: <login token>
    POST /v1/api/app/open/lock                 body = {apikey, uuid, time, sign}

Signatures are lowercase hex SHA-1 of
    <token><apikey><arg><APP_SECRET><time>     (login uses email/password)
and the login payload is RSA/PKCS#1 v1.5 encrypted with a key embedded in the APK.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import aiohttp
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

from .const import (
    API_KEY,
    APP_SECRET,
    BUNDLE_ID,
    REGION_DATA,
    RSA_PUBLIC_KEY_B64,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)


class DingdingAuthError(Exception):
    """Raised when the cloud rejects the credentials."""


class DingdingApiError(Exception):
    """Raised on transport / unexpected payload problems."""


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _rsa_encrypt(plain: str) -> str:
    pem = base64.b64decode(RSA_PUBLIC_KEY_B64).decode("utf-8")
    public_key = serialization.load_pem_public_key(pem.encode("utf-8"))
    cipher = public_key.encrypt(plain.encode("utf-8"), padding.PKCS1v15())
    return base64.b64encode(cipher).decode("ascii")


def _unwrap(payload: Any) -> Any:
    """Return resultData when the envelope is present, else the payload."""
    if isinstance(payload, dict):
        if "resultData" in payload:
            return payload["resultData"]
        if "data" in payload and "message" in payload and len(payload) <= 4:
            return payload["data"]
    return payload


def _decode_info(raw: Any) -> dict[str, Any]:
    """Decode the base64 JSON blob stored in the ``info`` column."""
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw:
        return {}
    try:
        decoded = base64.b64decode(raw).decode("utf-8", "replace")
        parsed = json.loads(decoded)
    except (ValueError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


@dataclass
class Device:
    """A doorbell / lock owned by the account."""

    uid: str
    name: str
    model: str = ""
    serial: str = ""
    battery: int | None = None
    rssi: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> "Device":
        # Owned devices expose the serial as "uid"; devices shared with us use
        # "duid" for the serial and "suid" for the owner's account id. The
        # "device" field is a per-account index ("9"), never a serial.
        uid = str(item.get("duid") or item.get("uid") or "")
        if not uid:
            fallback = str(item.get("device") or item.get("id") or "")
            _LOGGER.warning(
                "device entry has neither uid nor duid, falling back to %r; "
                "events will probably not match this device",
                fallback,
            )
            uid = fallback
        elif not _looks_like_serial(uid):
            _LOGGER.warning(
                "device serial %r looks unusual, event matching may fail", uid
            )
        name = str(
            item.get("name")
            or item.get("group_name")
            or item.get("product")
            or uid
        )
        return cls(
            uid=uid,
            name=name,
            model=str(item.get("product") or ""),
            serial=str(item.get("device") or ""),
            battery=_as_int(item.get("battery")),
            rssi=_as_int(item.get("rssi")),
            raw=item,
        )


def _looks_like_serial(value: str) -> bool:
    """Vendor serials are long alphanumeric strings, not short indexes."""
    if len(value) < 6:
        return False
    return any(ch.isalpha() for ch in value)


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class DingdingApi:
    """Thin async wrapper around the lancens REST API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        region: str,
        email: str,
        password: str,
    ) -> None:
        self._session = session
        self._region = region
        self._email = email
        self._password = password
        self._base = REGION_DATA[region]["api"]
        self.token: str = ""
        self.uid: int | None = None
        self._login_lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # headers
    # ------------------------------------------------------------------
    def _headers(self, with_token: bool = True) -> dict[str, str]:
        headers = {
            "baseUrl": "formal",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Connection": "close",
            "bundleid": BUNDLE_ID,
        }
        if with_token and self.token:
            headers["Token"] = self.token
        return headers

    # ------------------------------------------------------------------
    # low level
    # ------------------------------------------------------------------
    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        with_token: bool = True,
        retry_on_auth: bool = True,
        raise_on_error: bool = True,
    ) -> Any:
        url = f"{self._base}{path.lstrip('/')}"
        try:
            async with self._session.request(
                method,
                url,
                json=json_body,
                headers=self._headers(with_token),
                timeout=REQUEST_TIMEOUT,
                ssl=False,
            ) as resp:
                status = resp.status
                text = await resp.text()
                if status == 401 and retry_on_auth:
                    await self.async_login(force=True)
                    return await self._request(
                        method,
                        path,
                        json_body=json_body,
                        with_token=with_token,
                        retry_on_auth=False,
                        raise_on_error=raise_on_error,
                    )
                if status >= 400 and raise_on_error:
                    message = text[:200]
                    try:
                        message = json.loads(text).get("message") or message
                    except (ValueError, AttributeError):
                        pass
                    raise DingdingApiError(f"HTTP {status}: {message}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise DingdingApiError(f"cannot reach {url}: {err}") from err

        try:
            return json.loads(text)
        except ValueError as err:
            raise DingdingApiError(f"non-JSON answer from {path}: {text[:200]}") from err

    # ------------------------------------------------------------------
    # auth
    # ------------------------------------------------------------------
    async def async_login(self, force: bool = False) -> None:
        """Authenticate and cache the session token."""
        async with self._login_lock:
            if self.token and not force:
                return
            timestamp = int(time.time())
            signature = _sha1(
                f"{self._email}{API_KEY}{self._password}{APP_SECRET}{timestamp}".lower()
            )
            inner = {
                "username": self._email,
                "time": timestamp,
                "apikey": API_KEY,
                "sign": signature,
            }

            # The app encrypts the payload and posts it to /login/sign; when the
            # encryption step throws it falls back to the plain /login/new call.
            try:
                body: dict[str, Any] = {
                    "code": "LSS001",
                    "data": _rsa_encrypt(json.dumps(inner, separators=(",", ":"))),
                }
                path = "/v2/api/user/login/sign"
            except Exception as err:  # noqa: BLE001 - mirrors the app fallback
                _LOGGER.warning("RSA envelope failed (%s), falling back to plain login", err)
                body = inner
                path = "/v2/api/user/login/new"

            payload = await self._request(
                "POST", path, json_body=body, with_token=False, raise_on_error=False
            )
            data = _unwrap(payload) or {}
            token = data.get("token") if isinstance(data, dict) else None
            if not token:
                message = ""
                if isinstance(payload, dict):
                    message = str(payload.get("message") or "")
                raise DingdingAuthError(message or "login failed")
            self.token = str(token)
            self.uid = _as_int(data.get("id"))
            _LOGGER.debug("lancens login ok, uid=%s", self.uid)

    # ------------------------------------------------------------------
    # devices
    # ------------------------------------------------------------------
    async def async_get_devices(self) -> list[Device]:
        await self.async_login()
        payload = await self._request("GET", "/v1/api/user/all/device/list")
        data = _unwrap(payload) or {}
        devices: list[Device] = []
        if isinstance(data, dict):
            for key in ("mainList", "shareList", "keyList"):
                for item in data.get(key) or []:
                    if not isinstance(item, dict):
                        continue
                    device = Device.from_api(item)
                    if device.uid:
                        devices.append(device)
        elif isinstance(data, list):
            devices = [Device.from_api(i) for i in data if isinstance(i, dict)]

        # de-duplicate by uid, keep the first occurrence
        seen: set[str] = set()
        unique: list[Device] = []
        for device in devices:
            if device.uid in seen:
                continue
            seen.add(device.uid)
            unique.append(device)
        return unique

    # ------------------------------------------------------------------
    # event history
    # ------------------------------------------------------------------
    async def async_get_events(self, device_uid: str) -> list[dict[str, Any]]:
        """Return the recent event log for one device, oldest data as-is.

        ``eventList`` holds lock activity (unlock / lock / user changes) and
        ``oneList`` holds the doorbell calls.  Both entries carry an ``info``
        field that is base64 encoded JSON, so it is decoded here.
        """
        await self.async_login()
        payload = await self._request(
            "POST",
            "/v1/api/user/device/event/new",
            json_body={"uuid": device_uid, "type": "1"},
        )
        data = _unwrap(payload) or {}
        events: list[dict[str, Any]] = []
        if not isinstance(data, dict):
            return events
        for bucket in ("eventList", "oneList"):
            for item in data.get(bucket) or []:
                if not isinstance(item, dict):
                    continue
                event = dict(item)
                event["bucket"] = bucket
                event["info"] = _decode_info(item.get("info"))
                events.append(event)
        events.sort(key=lambda e: _as_int(e.get("time_stamp")) or 0)
        return events

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------
    async def async_unlock(self, device_uid: str) -> None:
        """Trigger a remote unlock (same call the app's "开锁" button makes)."""
        await self.async_login()
        timestamp = int(time.time())
        signature = _sha1(
            f"{self.token}{API_KEY}{device_uid}{APP_SECRET}{timestamp}"
        )
        body = {
            "apikey": API_KEY,
            "uuid": device_uid,
            "time": timestamp,
            "sign": signature,
        }
        payload = await self._request("POST", "/v1/api/app/open/lock", json_body=body)
        message = str(payload.get("message") or "") if isinstance(payload, dict) else ""
        if message and message.lower() not in ("success", "ok", "操作成功"):
            raise DingdingApiError(message)
