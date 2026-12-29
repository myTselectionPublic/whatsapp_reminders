"""User-editable reminder settings. Credentials stay in the FaserF entry."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .gateway import DOMAIN, GatewayError, validate


def choices(hass: HomeAssistant) -> tuple[dict[str, str], list[str]]:
    sources = {
        entry.entry_id: f"{entry.title} ({entry.data.get('session_id', 'default')})"
        for entry in hass.config_entries.async_entries("whatsapp")
        if entry.entry_id in hass.data.get("whatsapp", {})
    }
    targets = sorted(
        f"notify.{key}"
        for key in hass.services.async_services().get("notify", {})
        if key.startswith("mobile_app_")
    )
    return sources, targets


def schema(
    sources: dict[str, str], targets: list[str], values: dict[str, Any]
) -> vol.Schema:
    def field(name: str, default: Any) -> vol.Required:
        return vol.Required(name, default=values.get(name, default))

    def number(low: int, high: int) -> selector.NumberSelector:
        return selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=low, max=high, mode=selector.NumberSelectorMode.BOX, step=1
            )
        )

    return vol.Schema(
        {
            field("source", next(iter(sources))): vol.In(sources),
            field("notify", targets[0]): vol.In(targets),
            field("delay", 5): number(1, 1440),
            field("repeat", 5): number(1, 1440),
            field("maximum", 0): number(0, 1000),
            field("poll", 30): number(5, 300),
            field("exclude_groups", True): bool,
            vol.Optional("excluded", default=values.get("excluded", "")): str,
            field("quiet_start", "22:00:00"): selector.TimeSelector(),
            field("quiet_end", "07:00:00"): selector.TimeSelector(),
            field("show_senders", True): bool,
            field("preview", False): bool,
            field("clear", True): bool,
            field("escalate_volume", False): bool,
            field("volume_after", 3): number(1, 1000),
            field("volume_start", 40): number(1, 100),
            field("volume_step", 10): number(1, 100),
            field("volume_every", 1): number(1, 1000),
            field("volume_cap", 80): number(1, 100),
        }
    )


async def show(
    flow: ConfigFlow | OptionsFlow,
    step: str,
    values: dict[str, Any],
    user_input: dict[str, Any] | None,
) -> ConfigFlowResult:
    hass = flow.hass
    sources, targets = choices(hass)
    if not sources or not targets:
        return flow.async_abort(reason="no_source" if not sources else "no_target")
    errors = {}
    if user_input is not None:
        source = user_input["source"]
        entry = hass.config_entries.async_get_entry(source)
        if not entry or source not in sources:
            errors["base"] = "source_unavailable"
        elif entry.options.get("mark_as_read"):
            errors["base"] = "auto_read"
        elif user_input["notify"] not in targets:
            errors["base"] = "invalid_notify"
        elif (
            user_input["escalate_volume"]
            and user_input["volume_cap"] < user_input["volume_start"]
        ):
            errors["volume_cap"] = "invalid_volume_cap"
        elif (
            user_input["escalate_volume"]
            and user_input["maximum"]
            and user_input["maximum"] <= user_input["volume_after"]
        ):
            errors["volume_after"] = "unreachable_volume"
        else:
            try:
                await validate(hass, source)
            except GatewayError as exc:
                errors["base"] = str(exc)
            else:
                if isinstance(flow, OptionsFlow):
                    return flow.async_create_entry(title="", data=user_input)
                return flow.async_create_entry(
                    title="WhatsApp Unread Reminders", data={}, options=user_input
                )
    return flow.async_show_form(
        step_id=step,
        data_schema=schema(sources, targets, user_input or values),
        errors=errors,
    )


class ReminderFlow(ConfigFlow, domain=DOMAIN):
    """Use one explicitly selected WhatsApp account."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ReminderOptions()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return await show(self, "user", {}, user_input)


class ReminderOptions(OptionsFlow):
    """Edit the target, filters and timing."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await show(self, "init", dict(self.config_entry.options), user_input)
