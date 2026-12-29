"""Format a compact, per-poll sender overview without exposing chat IDs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

ICON = {
    "notification_icon": "mdi:message-badge",
    "notification_icon_color": "#FFFFFF",
    "color": "#008765",
}


def display_name(value: Any) -> str:
    """Keep the sender on a single short line and reject number/JID fallbacks."""
    if not isinstance(value, str):
        return ""
    name = " ".join(re.sub(r"[\u202a-\u202e\u2066-\u2069]", "", value).split())
    if not name or "@" in name or re.fullmatch(r"[+()\d. -]+", name):
        return ""
    return name if len(name) <= 22 else name[:21].rstrip() + "…"


@dataclass
class Sender:
    name: str
    count: int = 0


class Overview:
    """Collect only pending messages confirmed by this polling cycle."""

    def __init__(self) -> None:
        self.senders: dict[str, Sender] = {}
        self.total = 0

    def add(self, chat: str, row: dict[str, Any], fallback: str) -> str:
        key = row["key"]
        sender = key.get("participant") if chat.endswith("@g.us") else chat
        name = display_name(row.get("pushName")) or fallback
        identity = sender or f"{chat}:{name}"
        item = self.senders.setdefault(identity, Sender(name))
        item.count += 1
        if name:
            item.name = name
        self.total += 1
        return identity

    def format(self, first: str, text: str, show_names: bool) -> tuple[str, str]:
        label = "message" if self.total == 1 else "messages"
        count = f"{self.total} unread {label}"
        if not show_names:
            return "WhatsApp", f"{count}\n{text}" if text else count
        ordered = [first, *(key for key in self.senders if key != first)]
        parts = []
        for key in ordered[:3]:
            sender = self.senders[key]
            name = sender.name or "Unknown sender"
            parts.append(f"{name} ({sender.count})" if sender.count > 1 else name)
        if len(ordered) > 3:
            parts.append(f"+{len(ordered) - 3} more")
        message = "From " + " · ".join(parts)
        if text:
            message += (
                f"\n{text}"
                if len(ordered) == 1
                else f"\n{self.senders[first].name or 'Unknown sender'}: {text}"
            )
        return f"WhatsApp · {count}", message
