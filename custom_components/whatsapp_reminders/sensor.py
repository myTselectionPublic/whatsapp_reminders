"""Expose pending counts and a privacy-safe status."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ReminderEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    manager = entry.runtime_data
    async_add_entities(
        [
            Messages(
                manager, "messages", "WhatsApp Pending Messages", "mdi:message-badge"
            ),
            Chats(manager, "chats", "WhatsApp Pending Conversations", "mdi:forum"),
            Status(
                manager, "status", "WhatsApp Reminder Status", "mdi:information-outline"
            ),
        ]
    )


class Messages(ReminderEntity, SensorEntity):
    @property
    def native_value(self) -> int:
        return sum(len(batch.ids) for batch in self.manager.batches.values())


class Chats(ReminderEntity, SensorEntity):
    @property
    def native_value(self) -> int:
        return len({batch.chat for batch in self.manager.batches.values()})


class Status(ReminderEntity, SensorEntity):
    @property
    def native_value(self) -> str:
        return self.manager.health
