"""Filter Runtime — furnace filter blower hours via Home Assistant climate entity."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, HomeAssistantError, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import (
    ATTR_PATH,
    CONF_CLIMATE_ENTITY,
    DOMAIN,
    SERVICE_IMPORT_DATABASE,
    SERVICE_SEND_TEST_ALERT,
)
from .coordinator import FilterRuntimeCoordinator
from .db_import import import_from_sqlite
from .store import RuntimeStorage

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BUTTON,
    Platform.DATETIME,
    Platform.NUMBER,
    Platform.SWITCH,
]

SERVICE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_PATH): cv.string,
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    storage = RuntimeStorage(hass, entry.entry_id)
    await storage.async_load()
    coordinator = FilterRuntimeCoordinator(hass, entry, storage)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await coordinator.async_migrate_heads_up_from_options()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_setup_listener()
    climate_state = hass.states.get(entry.data[CONF_CLIMATE_ENTITY])
    coordinator.async_set_updated_data(coordinator._public_state(climate_state))  # noqa: SLF001

    if not hass.services.has_service(DOMAIN, SERVICE_IMPORT_DATABASE):

        async def handle_import(call: ServiceCall) -> dict:
            path = call.data[ATTR_PATH]
            tz = dt_util.get_time_zone(hass.config.time_zone)
            imported = import_from_sqlite(path, tz=tz)
            coordinators = list(hass.data.get(DOMAIN, {}).values())
            if not coordinators:
                raise HomeAssistantError("Filter Runtime is not configured")
            await coordinators[0].async_import_period(imported)
            return {
                "filter_installed_at": imported.filter_installed_at.isoformat(),
                "blower_runs_imported": len(imported.blower_runs),
                "unlogged_hours": round(imported.accumulated_seconds / 3600.0, 2)
                if not imported.blower_runs
                else 0.0,
            }

        hass.services.async_register(
            DOMAIN,
            SERVICE_IMPORT_DATABASE,
            handle_import,
            schema=SERVICE_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SEND_TEST_ALERT):

        async def handle_test_alert(_call: ServiceCall) -> None:
            for coord in hass.data[DOMAIN].values():
                await coord.async_send_test_alert()

        hass.services.async_register(DOMAIN, SERVICE_SEND_TEST_ALERT, handle_test_alert)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator: FilterRuntimeCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_IMPORT_DATABASE)
            hass.services.async_remove(DOMAIN, SERVICE_SEND_TEST_ALERT)
    return unload_ok