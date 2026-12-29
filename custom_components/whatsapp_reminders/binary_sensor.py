"""Indicate successful gateway authentication."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ReminderEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [
            Authentication(
                entry.runtime_data,
                "auth",
                "WhatsApp Reminder Authentication",
                "mdi:key",
            )
        ]
    )


class Authentication(ReminderEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        return self.manager.auth
