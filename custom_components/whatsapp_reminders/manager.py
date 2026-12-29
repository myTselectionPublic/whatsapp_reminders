"""Track incoming message IDs and remind only after a fresh gateway lookup."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .gateway import (
    DOMAIN,
    GatewayError,
    client_for,
    incoming,
    matches,
    preview,
    request,
    state,
)
from .summary import ICON, Overview, display_name
from .volume import reminder_sound

_LOGGER = logging.getLogger(__name__)


def quiet(start: str, end: str, now: str) -> bool:
    """Compare local clock times including overnight ranges."""
    start, end, now = start[:5], end[:5], now[:5]
    return start <= now < end if start <= end else now >= start or now < end


def normal(value: str) -> str:
    return value.strip().replace(" ", "").lstrip("+").lower()


@dataclass
class Batch:
    """Store identifiers and timing only. No message bodies or credentials."""

    chat: str
    aliases: list[str]
    ids: dict[str, float] = field(default_factory=dict)


@dataclass
class Digest:
    """One notification for this account, with a precise stop-action scope."""

    tag: str = field(default_factory=lambda: "wa-" + uuid4().hex)
    sent: int = 0
    last: float = 0
    destination: str = ""
    action: str = ""
    covered: dict[str, list[str]] = field(default_factory=dict)


class Manager:
    """One selected FaserF config entry with one shared reminder interval."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.options = entry.options
        self.source = self.options["source"]
        self.store = Store[dict[str, Any]](hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.digest = Digest()
        self.delivery_lock = asyncio.Lock()
        self.enabled = True
        self.auth: bool | None = None
        self.health = "starting"
        self.batches: dict[str, Batch] = {}
        self.misses: dict[tuple[str, str], int] = {}
        self.names: dict[tuple[str, str], str] = {}
        self.seen: deque[tuple[str, str]] = deque(maxlen=2000)
        self.listeners: set[Any] = set()
        self.wake = asyncio.Event()
        self.task: asyncio.Task[Any] | None = None
        self.excluded = {
            normal(v) for v in self.options.get("excluded", "").split(",") if v.strip()
        }

    def excluded_chat(self, aliases: list[str]) -> bool:
        if self.options["exclude_groups"] and aliases[0].endswith("@g.us"):
            return True
        return any(
            normal(v) in self.excluded or normal(v.split("@")[0]) in self.excluded
            for v in aliases
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "digest": asdict(self.digest),
            "enabled": self.enabled,
            "batches": {key: asdict(batch) for key, batch in self.batches.items()},
        }

    @callback
    def changed(self, save: bool = False) -> None:
        if save:
            self.store.async_delay_save(self.snapshot, 2)
        for listener in list(self.listeners):
            listener()

    async def restore(self) -> None:
        data = await self.store.async_load() or {}
        self.enabled = data.get("enabled", True)
        same_source = data.get("source") == self.source
        self.digest = Digest(**data.get("digest", {}))
        for row in data.get("batches", {}).values():
            # Versions through 1.1 stored one notification per chat or message.
            if row.get("destination") and self.options["clear"]:
                await self.notify(
                    row["destination"], "clear_notification", {"tag": row["tag"]}
                )
            if (
                not same_source
                or not self.enabled
                or self.excluded_chat(row["aliases"])
            ):
                continue
            chat = row["chat"]
            batch = self.batches.setdefault(chat, Batch(chat, row["aliases"]))
            batch.ids.update(row["ids"])
            self.seen.extend((chat, mid) for mid in row["ids"])
            self.digest.last = max(self.digest.last, row.get("last", 0))
            self.digest.sent = max(self.digest.sent, row.get("sent", 0))
        if (
            not same_source
            or not self.batches
            or (
                self.digest.destination
                and self.digest.destination != self.options["notify"]
            )
        ):
            await self.clear()
        if data and "digest" not in data:
            await self.store.async_save(self.snapshot())

    @callback
    def receive(self, event: Event) -> None:
        data = event.data
        if not self.enabled or data.get("entry_id") != self.source:
            return
        try:
            client = client_for(self.hass, self.source)
        except GatewayError:
            return
        if data.get("session_id") != client.session_id:
            return
        item = incoming(data)
        if not item:
            return
        chat, mid, aliases = item
        if self.excluded_chat(aliases) or (chat, mid) in self.seen:
            return
        was_idle = not self.batches
        batch = self.batches.setdefault(chat, Batch(chat, aliases))
        if mid in batch.ids:
            return
        self.seen.append((chat, mid))
        batch.ids[mid] = time.time()
        if self.options.get("show_senders", True):
            self.names[(batch.chat, mid)] = display_name(data.get("sender_name"))
        batch.aliases = list(dict.fromkeys(batch.aliases + aliases))
        self.changed(True)
        if was_idle:
            self.wake.set()

    async def notify(
        self, target: str, message: str, data: dict[str, Any], title: str = ""
    ) -> bool:
        if not target.startswith("notify.mobile_app_"):
            return False
        try:
            async with asyncio.timeout(15):
                await self.hass.services.async_call(
                    "notify",
                    target.split(".", 1)[1],
                    {
                        "message": message,
                        "data": data,
                        **({"title": title} if title else {}),
                    },
                    blocking=True,
                )
        except (HomeAssistantError, TimeoutError, ValueError):
            return False
        return True

    async def clear(self) -> None:
        """End this reminder series but retain the global send deadline."""
        old = self.digest
        self.digest = Digest(last=old.last)
        self.changed(True)
        if old.destination and self.options["clear"]:
            await self.notify(old.destination, "clear_notification", {"tag": old.tag})

    def forget(self, batch: Batch, mid: str) -> None:
        ref = (batch.chat, mid)
        self.misses.pop(ref, None)
        self.names.pop(ref, None)
        batch.ids.pop(mid, None)
        if not batch.ids:
            self.batches.pop(batch.chat, None)

    async def stop_action(self, event: Event) -> None:
        """Only dismiss IDs that appeared in the latest delivered overview."""
        action = event.data.get("action")
        if not action or action != self.digest.action:
            return
        async with self.delivery_lock:
            if action != self.digest.action:
                return
            for chat, ids in self.digest.covered.items():
                batch = self.batches.get(chat)
                if batch:
                    for mid in ids:
                        self.forget(batch, mid)
            await self.clear()
            await self.store.async_save(self.snapshot())
            self.wake.set()

    async def set_enabled(self, enabled: bool) -> None:
        async with self.delivery_lock:
            self.enabled = enabled
            if not enabled:
                self.batches.clear()
                self.misses.clear()
                self.names.clear()
                self.health = "disabled"
                await self.clear()
            self.changed(True)
            self.wake.set()

    def update_batch(
        self,
        batch: Batch,
        found: dict[str, Any],
        now: float,
        overview: Overview,
        covered: dict[str, list[str]],
        due: list[tuple[float, str, str]],
    ) -> str:
        """Reconcile each chat before deciding whether the overview is due."""
        dirty = False
        issue = ""
        for mid, received in list(batch.ids.items()):
            ref = (batch.chat, mid)
            if mid not in found:
                # A cache miss is not a read receipt. Retire only after repeated misses.
                self.misses[ref] = self.misses.get(ref, 0) + 1
                issue = "message_missing"
                if self.misses[ref] < 3:
                    continue
            else:
                self.misses.pop(ref, None)
                status = state(found[mid])
                if status == "pending":
                    sender = overview.add(
                        batch.chat, found[mid], self.names.get(ref, "")
                    )
                    if now >= received + self.options["delay"] * 60:
                        text = preview(found[mid]) if self.options["preview"] else ""
                        due.append((received, sender, text))
                    covered.setdefault(batch.chat, []).append(mid)
                    continue
                if status == "unknown":
                    issue = "unknown_status"
                    continue
            self.forget(batch, mid)
            dirty = True
        if dirty:
            self.changed(True)
        return issue

    async def deliver(
        self,
        overview: Overview,
        covered: dict[str, list[str]],
        due: list[tuple[float, str, str]],
    ) -> str:
        """Send at most one alert after all reads for this cycle have been processed."""
        if self.digest.covered and not any(
            chat in self.batches and any(mid in self.batches[chat].ids for mid in ids)
            for chat, ids in self.digest.covered.items()
        ):
            await self.clear()
        now = time.time()
        maximum = self.options["maximum"]
        if (
            not due
            or (maximum and self.digest.sent >= maximum)
            or (
                self.digest.last
                and now < self.digest.last + self.options["repeat"] * 60
            )
            or quiet(
                self.options["quiet_start"],
                self.options["quiet_end"],
                dt_util.now().strftime("%H:%M"),
            )
        ):
            return ""
        _, sender, text = max(due, key=lambda candidate: candidate[0])
        title, message = overview.format(
            sender, text, self.options.get("show_senders", True)
        )
        action = "WHATSAPP_REMINDERS_STOP_" + uuid4().hex
        target = self.options["notify"]
        payload = {
            "tag": self.digest.tag,
            "actions": [
                {
                    "action": action,
                    "title": "Stop reminders",
                    "icon": "sfsymbols:bell.slash",
                }
            ],
            "url": "whatsapp://",
            "push": {"sound": reminder_sound(self.options, self.digest.sent)},
            **ICON,
        }
        if not await self.notify(target, message, payload, title):
            return "notify_failed"
        self.digest.destination = target
        self.digest.last = time.time()
        self.digest.sent += 1
        self.digest.action = action
        self.digest.covered = covered
        await self.store.async_save(self.snapshot())
        return ""

    async def cycle(self) -> None:
        """Check connection before evaluating reminders. One request per chat in normal use."""
        if not self.enabled:
            self.health = "disabled"
            return
        source = self.hass.config_entries.async_get_entry(self.source)
        if not source or source.domain != "whatsapp":
            raise GatewayError("source_unavailable")
        if source.options.get("mark_as_read"):
            self.health = "auto_read"
            return
        status = await request(self.hass, self.source)
        self.auth = True
        if status.get("connected") is not True:
            self.health = "disconnected"
            return
        issue = ""
        overview = Overview()
        due: list[tuple[float, str, str]] = []
        covered: dict[str, list[str]] = {}
        snapshot = self.digest
        for chat, batch in list(self.batches.items()):
            if not self.enabled or self.digest is not snapshot:
                return
            ids = set(batch.ids)
            aliases = batch.aliases
            try:
                result = await request(
                    self.hass, self.source, chat, min(500, max(50, len(ids) + 10))
                )
                found = matches(result["messages"], ids, aliases)
                if len(found) < len(ids) and len(result["messages"]) >= 50:
                    result = await request(self.hass, self.source, chat, 500)
                    found.update(matches(result["messages"], ids, aliases))
            except GatewayError as exc:
                if str(exc) in ("rate_limited", "invalid_auth", "missing_api_key"):
                    raise
                issue = str(exc)
                continue
            if self.digest is not snapshot:
                return
            if self.batches.get(chat) is batch:
                issue = (
                    self.update_batch(batch, found, time.time(), overview, covered, due)
                    or issue
                )
        async with self.delivery_lock:
            if self.enabled and self.digest is snapshot:
                issue = await self.deliver(overview, covered, due) or issue
        self.health = issue or ("watching" if self.batches else "idle")

    def next_delay(self) -> float:
        """Check reads periodically and wake earlier at the next reminder deadline."""
        interval = self.options["poll"]
        if not self.batches or self.health in ("invalid_auth", "rate_limited"):
            return max(60, interval)
        if self.health != "watching":
            return interval
        now = time.time()
        for batch in self.batches.values():
            if not batch.ids:
                continue
            due = max(
                min(batch.ids.values()) + self.options["delay"] * 60,
                self.digest.last + self.options["repeat"] * 60,
            )
            if due > now:
                interval = min(interval, max(1, due - now))
        return interval

    async def run(self) -> None:
        while True:
            self.wake.clear()
            try:
                await self.cycle()
            except GatewayError as exc:
                self.health = str(exc)
                self.auth = (
                    False
                    if self.health in ("invalid_auth", "missing_api_key")
                    else None
                )
            except Exception as exc:  # noqa: BLE001
                self.health = "unexpected_error"
                _LOGGER.error("Reminder cycle failed (%s)", type(exc).__name__)
            self.changed()
            try:
                await asyncio.wait_for(self.wake.wait(), self.next_delay())
            except TimeoutError:
                pass
