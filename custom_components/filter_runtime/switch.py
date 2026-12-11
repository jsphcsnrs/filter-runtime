"""Heads-up alert enable switch."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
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
    async_add_entities([HeadsUpAlertSwitch(coordinator, entry)])


class HeadsUpAlertSwitch(CoordinatorEntity[FilterRuntimeCoordinator], SwitchEntity):
    """Enable or disable heads-up (pre-threshold) alerts."""

    _attr_has_entity_name = True
    _attr_translation_key = "heads_up_enabled"

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_heads_up_enabled"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data or {}
        return bool(data.get("heads_up_enabled", True))

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_heads_up_enabled(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_heads_up_enabled(False)