"""Read the same message store as FaserF's get_chat_messages action."""

from __future__ import annotations

from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

DOMAIN = "whatsapp_reminders"


class GatewayError(Exception):
    """Report only a fixed diagnostic label to Home Assistant."""


def client_for(hass: HomeAssistant, source: str) -> Any:
    info = hass.data.get("whatsapp", {}).get(source)
    client = info.get("client") if isinstance(info, dict) else None
    if not client or not getattr(client, "host", None):
        raise GatewayError("source_unavailable")
    if not getattr(client, "api_key", None):
        raise GatewayError("missing_api_key")
    return client


async def request(
    hass: HomeAssistant, source: str, chat: str | None = None, limit: int = 50
) -> dict[str, Any]:
    """Reuse the active entry's key, including after a key rotation. Do not follow redirects."""
    client = client_for(hass, source)
    session = async_get_clientsession(hass)
    url = client.host.rstrip("/") + ("/chats/messages" if chat else "/status")
    # The gateway accepts POST on /chats/messages. Keep the chat ID out of access URLs.
    try:
        async with session.request(
            "POST" if chat else "GET",
            url,
            headers={"X-Auth-Token": client.api_key},
            params={"session_id": client.session_id},
            json={"number": chat, "limit": limit} if chat else None,
            timeout=aiohttp.ClientTimeout(total=10),
            allow_redirects=False,
        ) as response:
            if response.status in (401, 403):
                raise GatewayError("invalid_auth")
            if response.status == 429:
                raise GatewayError("rate_limited")
            if response.status != 200:
                raise GatewayError("gateway_error")
            data = await response.json()
    except (aiohttp.ClientError, TimeoutError, ValueError):
        raise GatewayError("cannot_connect") from None
    if not isinstance(data, dict):
        raise GatewayError("unsupported")
    if chat and not isinstance(data.get("messages"), list):
        raise GatewayError("unsupported")
    if not chat and data.get("session_id") != client.session_id:
        raise GatewayError("wrong_session")
    return data


async def validate(hass: HomeAssistant, source: str) -> None:
    """Check the API-only route without looking up a real contact."""
    await request(hass, source, "0@lid", 1)


def incoming(data: dict[str, Any]) -> tuple[str, str, list[str]] | None:
    """Use the unmodified key for @lid and phone-number chats."""
    raw = data.get("raw")
    if not isinstance(raw, dict) or data.get("from_me"):
        return None
    key = raw.get("key")
    if not isinstance(key, dict) or key.get("fromMe") is not False:
        return None
    jid, mid = key.get("remoteJid"), key.get("id")
    if not isinstance(jid, str) or not jid.endswith(
        ("@lid", "@s.whatsapp.net", "@g.us")
    ):
        return None
    if not isinstance(mid, str) or not mid or raw.get("messageStubType"):
        return None
    content = raw.get("message")
    if not isinstance(content, dict) or not content:
        return None
    if any(
        field in content
        for field in (
            "protocolMessage",
            "reactionMessage",
            "pollUpdateMessage",
            "editedMessage",
            "pinInChatMessage",
        )
    ):
        return None
    if set(content) <= {"senderKeyDistributionMessage", "messageContextInfo"}:
        return None
    aliases = [jid]
    if not jid.endswith("@g.us"):
        for value in (
            key.get("remoteJidAlt"),
            data.get("from"),
            data.get("sender_number"),
        ):
            if isinstance(value, str) and value and value not in aliases:
                aliases.append(value)
    return jid, mid, aliases


def matches(
    rows: list[Any], ids: set[str], aliases: list[str]
) -> dict[str, dict[str, Any]]:
    """Only trust incoming records in the correct chat, including known PN/LID aliases."""
    found = {}
    for row in rows:
        key = row.get("key") if isinstance(row, dict) else None
        if not isinstance(key, dict) or key.get("fromMe") is not False:
            continue
        if key.get("remoteJid") not in aliases or key.get("id") not in ids:
            continue
        found[key["id"]] = row
    return found


def state(row: dict[str, Any]) -> str:
    """A missing receipt is a pending candidate, never proof of unread state."""
    content = row.get("message")
    if not isinstance(content, dict) or not content or "protocolMessage" in content:
        return "removed"
    ack = row.get("_ack")
    if ack is None:
        ack = row.get("status")
    if ack in (4, 5, "READ", "PLAYED"):
        return "read"
    if ack in (None, 1, 2, 3, "PENDING", "SERVER_ACK", "DELIVERY_ACK"):
        return "pending"
    return "unknown"


def preview(row: dict[str, Any]) -> str:
    """Use message text only at delivery time when explicitly enabled."""
    content = row.get("message", {})
    text = content.get("conversation")
    if not text and isinstance(content.get("extendedTextMessage"), dict):
        text = content["extendedTextMessage"].get("text")
    return text[:200] if isinstance(text, str) else ""
