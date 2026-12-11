"""Filter install and test-alert buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import FilterRuntimeCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FilterRuntimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            SetFilterInstalledNowButton(coordinator, entry),
            SendTestAlertButton(coordinator, entry),
        ]
    )


class SetFilterInstalledNowButton(ButtonEntity):
    """Set filter installed time to now (new filter)."""

    _attr_has_entity_name = True
    _attr_translation_key = "set_filter_installed_now"

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        self.coordinator = coordinator
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_set_filter_installed_now"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    async def async_press(self) -> None:
        await self.coordinator.async_set_filter_installed_now()


class SendTestAlertButton(ButtonEntity):
    """Send a test notification on all enabled alert channels."""

    _attr_has_entity_name = True
    _attr_translation_key = "send_test_alert"

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        self.coordinator = coordinator
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_send_test_alert"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    async def async_press(self) -> None:
        await self.coordinator.async_send_test_alert()