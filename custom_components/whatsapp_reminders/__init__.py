"""Persistent unread reminders using the existing FaserF gateway client."""

from __future__ import annotations

import asyncio
from contextlib import suppress

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .gateway import DOMAIN
from .manager import Manager

PLATFORMS = ["sensor", "binary_sensor", "switch"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load pending work and subscribe only to messages delivered by FaserF."""
    manager = Manager(hass, entry)
    entry.runtime_data = manager
    await manager.restore()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(
        hass.bus.async_listen("whatsapp_message_received", manager.receive)
    )
    entry.async_on_unload(
        hass.bus.async_listen("mobile_app_notification_action", manager.stop_action)
    )
    entry.async_on_unload(entry.add_update_listener(reload_entry))
    manager.task = entry.async_create_background_task(
        hass, manager.run(), "WhatsApp reminder polling"
    )
    return True


async def reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    manager = entry.runtime_data
    if manager.task:
        manager.task.cancel()
        with suppress(asyncio.CancelledError):
            await manager.task
    await manager.store.async_save(manager.snapshot())
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
