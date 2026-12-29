"""Build the iOS Companion app sound for a single shared alert."""

from collections.abc import Mapping
from typing import Any


def reminder_sound(options: Mapping[str, Any], sent: int) -> str | dict[str, Any]:
    """Count successful sends in the current series, excluding the upcoming alert."""
    if not options.get("escalate_volume", False):
        return "default"
    offset = sent - int(options["volume_after"])
    if offset < 0:
        return "default"
    steps = offset // int(options["volume_every"])
    percent = min(
        options["volume_cap"], options["volume_start"] + steps * options["volume_step"]
    )
    return {"name": "default", "critical": 1, "volume": percent / 100}
