"""Enable reminders or stop and forget pending alerts."""

from typing import Any

from homeassistant.components.switch import SwitchEntity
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
            Enabled(
                entry.runtime_data,
                "enabled",
                "WhatsApp Unread Reminders",
                "mdi:bell-repeat",
            )
        ]
    )


class Enabled(ReminderEntity, SwitchEntity):
    @property
    def is_on(self) -> bool:
        return self.manager.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.manager.set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.manager.set_enabled(False)
