"""Editable filter installed timestamp."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.datetime import DateTimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FilterRuntimeCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FilterRuntimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([FilterInstalledAtEntity(coordinator, entry)])


class FilterInstalledAtEntity(CoordinatorEntity[FilterRuntimeCoordinator], DateTimeEntity):
    """When the current filter's runtime clock started."""

    _attr_has_entity_name = True
    _attr_translation_key = "filter_installed_at"

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_filter_installed_at"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.filter_installed_datetime()

    async def async_set_value(self, value: datetime) -> None:
        await self.coordinator.async_set_filter_installed_at(value)

    @callback
    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()