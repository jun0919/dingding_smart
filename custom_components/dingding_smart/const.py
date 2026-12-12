"""Constants for the Dingding Smart (叮叮智能) integration.

All values below were extracted from 叮叮智能.apk (com.lancens.wxdoorbell)
by static analysis; see README.md for the evidence trail.
"""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "dingding_smart"

# ---------------------------------------------------------------------------
# Cloud endpoints (com.lancens.wxdoorbell.api.g)
# ---------------------------------------------------------------------------
REGION_CHN = "chn"
REGION_USA = "usa"
REGION_EUR = "eur"
REGION_TEST = "test"

REGIONS = [REGION_CHN, REGION_USA, REGION_EUR]

REGION_DATA: dict[str, dict[str, str]] = {
    REGION_CHN: {
        "api": "https://chniot.lancens.com:6448/",
        "push": "chnpush.lancens.com",
        "label": "中国 (chniot)",
    },
    REGION_USA: {
        "api": "https://usaiot.lancens.com:7071/",
        "push": "usapush.lancens.com",
        "label": "北美 (usaiot)",
    },
    REGION_EUR: {
        "api": "https://euriot.lancens.com:7071/",
        "push": "eurpush.lancens.com",
        "label": "欧洲 (euriot)",
    },
}

# IVIEWSPUSH.connect() hard-codes this port inside libIVIEWSPUSH.so.
PUSH_PORT = 11001

# ---------------------------------------------------------------------------
# Protocol constants (com.lancens.libpush.api.IVIEWSPUSH)
# ---------------------------------------------------------------------------
CMD_HEART = 0
CMD_REGISTER = 1
CMD_TOKEN = 2
CMD_PUSH = 3

FRAME_HEADER = "<ii"  # little-endian (int cmd, int length)

# The app tears the link down after 130 s without an inbound frame
# (PushThread: handler.sendEmptyMessageDelayed(1, 130000L)).
# The server itself pings roughly every 120 s.
PUSH_READ_TIMEOUT = 130
PUSH_RECONNECT_MIN = 5
PUSH_RECONNECT_MAX = 300

# ---------------------------------------------------------------------------
# App credentials baked into the APK (com.lancens.wxdoorbell.api.n / api.s)
# ---------------------------------------------------------------------------
BUNDLE_ID = "com.lancens.wxdoorbell"
API_KEY = "599dddd296b3be82bec52a8e09ead75e"
APP_SECRET = (
    "5a66sj247hfe7jxfpbtryaes6pjrzisw8ey7zjy62ki56cizwhctsfzjdny5yhwzc8rx7wt7k7xbcpw8jpzik8775b4f5ajdptib4phd5h3zpnzfrmedmatmhbphh5eiba6tm3535kdpxiidtrkb5h4wbdk57kxxnhxip443hjf2ppe283rscdarrhzesc33md3a84fahansbedrxmnf2b74k2tsx65k4xkhhf6kd6f6abtyp6654peeb4bjpiip"
)
# Base64 of the PEM public key used by com.lancens.wxdoorbell.api.n
RSA_PUBLIC_KEY_B64 = (
    "LS0tLS1CRUdJTiBQVUJMSUMgS0VZLS0tLS0NCk1JSUJJakFOQmdrcWhraUc5dzBCQVFFRkFBT0NBUThBTUlJQkNnS0NBUUVBeEZZeEdNemp5VW83YVZOMGxnWk0NCkdoYkJaamlPVnExaW1RUUNhb2tTMmRoekZaaFFkMDJ0ZU13RXN3WStvNzJIUkhYcDRPS3cvOWp0dFdwSXkvT1MNCkNoOUl6ZmxvcFBLd2dPZktJUDEvejhHQWowN0JYVm1FQTJUbXM1NWFnZlFVcEFHQlRTNzJKaFU0NFhlQzNPdEgNCkhkL0Z2aDdpL1l1V0syS1lLbFBIZ1cydmd6Nnludml2ZTBJLzQwYmVwOGhtK0Yxb2RoaUY5cjJQT2Y4SVJ6a0kNCjF5SmRYVXc5SVFvUGlXb2oyQXM4Q1RGejd4c3lBV1M5RnFTVXp4SkNwQ0pqSzErN0xoQ3FScjFMRDg3TVozZDgNCnlPcGMwMHdGSEFQd0J5bENNWlpHWjRsQXJFaExucEJUV052cy9aVzFsSUQ4NEhhQVpOQkNLRmJ5dGtUeGdvTXMNCm1RSURBUUFCDQotLS0tLUVORCBQVUJMSUMgS0VZLS0tLS0NCg=="
)

# ---------------------------------------------------------------------------
# Push event types (com.lancens.libpush.model.PushInfo)
# ---------------------------------------------------------------------------
PUSH_TYPE_PIR = "0"
PUSH_TYPE_CALL = "1"
PUSH_TYPE_FINGERPRINT = "2"
PUSH_TYPE_PASSWORD = "3"
PUSH_TYPE_LOW_POWER = "4"
PUSH_TYPE_UART = "5"
PUSH_TYPE_LOCK = "6"
PUSH_TYPE_LOW_TEMP = "8"
PUSH_TYPE_HIGH_TEMP = "9"
PUSH_TYPE_SOUND_ALARM = "10"
PUSH_TYPE_EMERGENCY_CALL = "11"
PUSH_TYPE_STAY_ALARM = "12"
PUSH_TYPE_INDOOR_CALL = "13"
PUSH_TYPE_OFFLINE = "20"
PUSH_TYPE_ONLINE = "21"
PUSH_TYPE_UNBIND = "22"
PUSH_TYPE_ADD_DEVICE = "23"
PUSH_TYPE_FEEDBACK = "30"
PUSH_TYPE_TRANSFER = "100"
PUSH_TYPE_ADD = "200"
PUSH_TYPE_REFUSE = "201"
PUSH_TYPE_SERVER_UPDATE = "300"

# Event entity event_types (stable identifiers exposed to automations)
EVENT_DOORBELL = "doorbell"
EVENT_UNLOCK_FINGERPRINT = "unlock_fingerprint"
EVENT_UNLOCK_PASSWORD = "unlock_password"
EVENT_UNLOCK_CARD = "unlock_card"
EVENT_UNLOCK_APP = "unlock_app"
EVENT_UNLOCK_KEY = "unlock_key"
EVENT_UNLOCK_IRIS = "unlock_iris"
EVENT_UNLOCK_PALM = "unlock_palm"
EVENT_UNLOCK_VEIN = "unlock_vein"
EVENT_UNLOCK_FACE = "unlock_face"
EVENT_UNLOCK = "unlock"
EVENT_LOCK = "lock"
EVENT_MOTION = "motion"
EVENT_ALARM = "alarm"
EVENT_TAMPER = "tamper"
EVENT_EMERGENCY_CALL = "emergency_call"
EVENT_INDOOR_CALL = "indoor_call"
EVENT_LOW_BATTERY = "low_battery"
EVENT_OFFLINE = "offline"
EVENT_ONLINE = "online"
EVENT_BIND = "bind"
EVENT_UNBIND = "unbind"
EVENT_OTHER = "other"

EVENT_TYPES = [
    EVENT_DOORBELL,
    EVENT_UNLOCK_FINGERPRINT,
    EVENT_UNLOCK_PASSWORD,
    EVENT_UNLOCK_CARD,
    EVENT_UNLOCK_APP,
    EVENT_UNLOCK_KEY,
    EVENT_UNLOCK_IRIS,
    EVENT_UNLOCK_PALM,
    EVENT_UNLOCK_VEIN,
    EVENT_UNLOCK_FACE,
    EVENT_UNLOCK,
    EVENT_LOCK,
    EVENT_MOTION,
    EVENT_ALARM,
    EVENT_TAMPER,
    EVENT_EMERGENCY_CALL,
    EVENT_INDOOR_CALL,
    EVENT_LOW_BATTERY,
    EVENT_OFFLINE,
    EVENT_ONLINE,
    EVENT_BIND,
    EVENT_UNBIND,
    EVENT_OTHER,
]

# Lock history carries the credential type in the hex "content" field.
# Order verified against the string resources (content 0 -> fingerprint).
CONTENT_TO_EVENT: dict[str, str] = {
    "0": EVENT_UNLOCK_FINGERPRINT,
    "1": EVENT_UNLOCK_PASSWORD,
    "2": EVENT_UNLOCK_CARD,
    "3": EVENT_UNLOCK_APP,
    "4": EVENT_UNLOCK_KEY,
    "5": EVENT_UNLOCK_IRIS,
    "6": EVENT_UNLOCK_PALM,
    "7": EVENT_UNLOCK_VEIN,
    "8": EVENT_UNLOCK_FACE,
}

# The history endpoint wraps lock activity in outer type "6"; doorbell calls
# arrive as outer type "1".
HISTORY_TYPE_LOCK = "6"
HISTORY_TYPE_CALL = "1"

TYPE_TO_EVENT: dict[str, str] = {
    PUSH_TYPE_PIR: EVENT_MOTION,
    PUSH_TYPE_CALL: EVENT_DOORBELL,
    PUSH_TYPE_FINGERPRINT: EVENT_UNLOCK_FINGERPRINT,
    PUSH_TYPE_PASSWORD: EVENT_UNLOCK_PASSWORD,
    PUSH_TYPE_LOW_POWER: EVENT_LOW_BATTERY,
    PUSH_TYPE_LOCK: EVENT_LOCK,
    PUSH_TYPE_LOW_TEMP: EVENT_ALARM,
    PUSH_TYPE_HIGH_TEMP: EVENT_ALARM,
    PUSH_TYPE_SOUND_ALARM: EVENT_ALARM,
    PUSH_TYPE_EMERGENCY_CALL: EVENT_EMERGENCY_CALL,
    PUSH_TYPE_STAY_ALARM: EVENT_TAMPER,
    PUSH_TYPE_INDOOR_CALL: EVENT_INDOOR_CALL,
    PUSH_TYPE_OFFLINE: EVENT_OFFLINE,
    PUSH_TYPE_ONLINE: EVENT_ONLINE,
    PUSH_TYPE_UNBIND: EVENT_UNBIND,
    PUSH_TYPE_ADD_DEVICE: EVENT_BIND,
}

EVENT_TYPE_LABELS: dict[str, str] = {
    EVENT_DOORBELL: "门铃呼叫",
    EVENT_UNLOCK_FINGERPRINT: "指纹开锁",
    EVENT_UNLOCK_PASSWORD: "密码开锁",
    EVENT_UNLOCK_CARD: "刷卡开锁",
    EVENT_UNLOCK_APP: "APP 开锁",
    EVENT_UNLOCK_KEY: "钥匙开锁",
    EVENT_UNLOCK_IRIS: "虹膜开锁",
    EVENT_UNLOCK_PALM: "掌纹开锁",
    EVENT_UNLOCK_VEIN: "指静脉开锁",
    EVENT_UNLOCK_FACE: "人脸开锁",
    EVENT_UNLOCK: "开锁",
    EVENT_LOCK: "上锁",
    EVENT_MOTION: "移动侦测",
    EVENT_ALARM: "告警",
    EVENT_TAMPER: "防拆告警",
    EVENT_EMERGENCY_CALL: "紧急呼叫",
    EVENT_INDOOR_CALL: "室内呼叫",
    EVENT_LOW_BATTERY: "电量低",
    EVENT_OFFLINE: "设备离线",
    EVENT_ONLINE: "设备上线",
    EVENT_BIND: "设备绑定",
    EVENT_UNBIND: "设备解绑",
    EVENT_OTHER: "其他事件",
}

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------
# The event log is the only reliable source. 3 s keeps the doorbell usable;
# raise it in the options if the account ever gets rate limited.
DEFAULT_POLL_INTERVAL = 3
DEFAULT_NIGHT_START = "23:00:00"
DEFAULT_NIGHT_END = "07:00:00"
DEFAULT_NIGHT_INTERVAL = 5
EVENT_SCAN_INTERVAL = timedelta(seconds=DEFAULT_POLL_INTERVAL)
# Device list / battery only needs a slow refresh.
DEVICE_LIST_TTL = 300
DOORBELL_ON_SECONDS = 30

CONF_REGION = "region"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_DOORBELL_SECONDS = "doorbell_seconds"
CONF_POLL_INTERVAL = "poll_interval"
CONF_NIGHT_START = "night_start"
CONF_NIGHT_END = "night_end"
CONF_NIGHT_INTERVAL = "night_interval"
CONF_RINGTONE_OFF = "only_doorbell"

SERVICE_UNLOCK = "unlock"
