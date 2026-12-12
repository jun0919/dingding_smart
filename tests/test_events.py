"""Event decoding from the cloud history payload.

Uses the exact row shape captured from
``POST /v1/api/user/device/event/new`` on 2026-12-12.
"""

import base64
import json

import pytest

from custom_components.dingding_smart.const import CONTENT_TO_EVENT
from custom_components.dingding_smart.push import PushEvent


def _row(info=None, **overrides):
    """Build one history row; ``info`` may be a dict or a raw string."""
    merged = {
        "user_id": "1",
        "user_name": "",
        "event_type": "15",
        "event_device": "LOCK_PUSH",
        "content": "00",
        "other": "00",
        "orientation": "90",
    }
    if isinstance(info, dict):
        merged.update(info)
    row = {
        "uid": "LSV341BOY1J6G0JE3JRF",
        "type": "6",
        "event_guid": "4DE9BA9C-0AED-4B07-B5BB-FEBAF452E074",
        "time_stamp": 1797044566,
        "time": "2026-12-12 11:32:54",
        "event_user_id": "1",
        "img": base64.b64encode(b"https://example.test/snap.jpg").decode(),
        # api.async_get_events already decoded the base64 blob into a dict
        "info": merged,
    }
    if isinstance(info, str):
        row["info"] = info
    row.update(overrides)
    return row


def test_fingerprint_unlock_is_decoded() -> None:
    event = PushEvent.from_history(_row())
    assert event.uid == "LSV341BOY1J6G0JE3JRF"
    assert event.type == "unlock_fingerprint"
    assert event.message == "用户 1"
    assert event.image_url == "https://example.test/snap.jpg"
    assert event.guid.startswith("4DE9BA9C")
    assert event.timestamp == pytest.approx(1797044566)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("00", "unlock_fingerprint"),
        ("01", "unlock_password"),
        ("02", "unlock_card"),
        ("03", "unlock_app"),
        ("04", "unlock_key"),
        ("05", "unlock_iris"),
        ("06", "unlock_palm"),
        ("07", "unlock_vein"),
        ("08", "unlock_face"),
    ],
)
def test_every_credential_code_maps(content: str, expected: str) -> None:
    """content arrives as hex, the table is keyed by its decimal value."""
    assert CONTENT_TO_EVENT[str(int(content, 16))] == expected
    assert PushEvent.from_history(_row(info={"content": content})).type == expected


def test_unknown_content_falls_back_to_generic_unlock() -> None:
    assert PushEvent.from_history(_row(info={"content": "ff"})).type == "unlock"


def test_doorbell_row_has_no_user() -> None:
    row = _row(
        type="1",
        event_guid="36425F90-0000-0000-0000-000000000000",
        event_user_id="",
        img="",
        info=base64.b64encode(b'{"orientation":"90"}').decode(),
    )
    event = PushEvent.from_history(row)
    assert event.type == "doorbell"
    assert event.message == ""
    assert event.image_url == ""


def test_missing_info_degrades_to_lock_activity() -> None:
    """Without info the credential type is unknowable; outer type 6 is lock activity."""
    row = _row(info="")
    event = PushEvent.from_history(row)
    assert event.type == "lock"
    assert event.uid == "LSV341BOY1J6G0JE3JRF"


def test_dedupe_key_is_stable_for_both_buckets() -> None:
    """eventList and oneList repeat a doorbell under the same guid."""
    row = _row(type="1", info='{"orientation":"90"}')
    assert PushEvent.from_history(row).guid == PushEvent.from_history(row).guid
