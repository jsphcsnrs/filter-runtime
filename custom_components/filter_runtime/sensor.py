"""Filter Runtime sensors."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FilterRuntimeCoordinator

SENSOR_TYPES: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="runtime_hours",
        translation_key="runtime_hours",
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="percent_used",
        translation_key="percent_used",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="filter_installed_at",
        translation_key="filter_installed_at",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(
        key="history_covers_install",
        translation_key="history_covers_install",
    ),
    SensorEntityDescription(
        key="fan_state",
        translation_key="fan_state",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FilterRuntimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        FilterRuntimeSensor(coordinator, entry, desc) for desc in SENSOR_TYPES
    )


class FilterRuntimeSensor(CoordinatorEntity[FilterRuntimeCoordinator], SensorEntity):
    """Sensor fed by the coordinator."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: FilterRuntimeCoordinator,
        entry: ConfigEntry,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
            "manufacturer": "jsphcsnrs",
            "model": "Filter Runtime",
        }

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        if self.entity_description.key == "filter_installed_at":
            val = data.get("filter_installed_at")
            if isinstance(val, datetime):
                return val
            return None
        return data.get(self.entity_description.key)

    @callback
    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()