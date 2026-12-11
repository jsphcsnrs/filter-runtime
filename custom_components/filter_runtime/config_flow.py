"""Config flow for Filter Runtime."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_CLIMATE_ENTITY,
    CONF_DISCORD_ENABLED,
    CONF_DISCORD_WEBHOOK,
    CONF_HA_NOTIFY_ENABLED,
    CONF_NOTIFY_SERVICE,
    CONF_REMINDER_HOURS,
    DEFAULT_REMINDER_HOURS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


async def _notify_service_names(hass: HomeAssistant) -> list[str]:
    """List notify.* services (e.g. notify.mobile_app_phone)."""
    names: list[str] = []
    for service in hass.services.async_services().get(NOTIFY_DOMAIN, {}):
        names.append(f"notify.{service}")
    return sorted(names)


class FilterRuntimeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Filter Runtime."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            climate_id = user_input[CONF_CLIMATE_ENTITY]
            await self.async_set_unique_id(climate_id)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title="Filter Runtime",
                data={CONF_CLIMATE_ENTITY: climate_id},
                options=_default_options(),
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_CLIMATE_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=CLIMATE_DOMAIN)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FilterRuntimeOptionsFlow(config_entry)


def _default_options() -> dict[str, Any]:
    return {
        CONF_DISCORD_WEBHOOK: "",
        CONF_NOTIFY_SERVICE: "",
        CONF_DISCORD_ENABLED: False,
        CONF_HA_NOTIFY_ENABLED: False,
        CONF_REMINDER_HOURS: DEFAULT_REMINDER_HOURS,
    }


class FilterRuntimeOptionsFlow(OptionsFlow):
    """Options for notifications and alert tuning."""

    def __init__(self, entry: ConfigEntry) -> None:
        self.entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            webhook = (user_input.get(CONF_DISCORD_WEBHOOK) or "").strip()
            if user_input.get(CONF_DISCORD_ENABLED) and not webhook:
                return self.async_show_form(
                    step_id="init",
                    data_schema=await self._build_schema(),
                    errors={CONF_DISCORD_WEBHOOK: "discord_required"},
                )
            if user_input.get(CONF_HA_NOTIFY_ENABLED) and not user_input.get(CONF_NOTIFY_SERVICE):
                return self.async_show_form(
                    step_id="init",
                    data_schema=await self._build_schema(),
                    errors={CONF_NOTIFY_SERVICE: "notify_required"},
                )
            user_input[CONF_DISCORD_WEBHOOK] = webhook
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=await self._build_schema(),
        )

    async def _build_schema(self) -> vol.Schema:
        notify_services = await _notify_service_names(self.hass)
        return vol.Schema(
            {
                vol.Optional(
                    CONF_DISCORD_ENABLED,
                    default=self.entry.options.get(CONF_DISCORD_ENABLED, False),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_DISCORD_WEBHOOK,
                    default=self.entry.options.get(CONF_DISCORD_WEBHOOK, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                vol.Optional(
                    CONF_HA_NOTIFY_ENABLED,
                    default=self.entry.options.get(CONF_HA_NOTIFY_ENABLED, False),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_NOTIFY_SERVICE,
                    default=self.entry.options.get(CONF_NOTIFY_SERVICE, ""),
                ): vol.In([""] + notify_services),
                vol.Optional(
                    CONF_REMINDER_HOURS,
                    default=float(
                        self.entry.options.get(CONF_REMINDER_HOURS, DEFAULT_REMINDER_HOURS)
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=168,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                        unit_of_measurement="h",
                    )
                ),
            }
        )