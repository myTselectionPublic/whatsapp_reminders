"""Shared push updates for reminder entities."""

from homeassistant.helpers.entity import Entity

from .manager import Manager


class ReminderEntity(Entity):
    """Update from the manager without separate entity polling."""

    _attr_should_poll = False

    def __init__(self, manager: Manager, key: str, name: str, icon: str) -> None:
        self.manager = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_icon = icon

    async def async_added_to_hass(self) -> None:
        self.manager.listeners.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.manager.listeners.discard(self.async_write_ha_state)
        )
