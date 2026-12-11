"""Threshold and post-heat overrun numbers."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DEFAULT_HEADS_UP_PERCENT,
    DEFAULT_POST_HEAT_OVERRUN_MINUTES,
    DEFAULT_THRESHOLD_HOURS,
    DEFAULT_UNLOGGED_MAX_HOURS,
    DOMAIN,
    HEADS_UP_PERCENT_MAX,
    HEADS_UP_PERCENT_MIN,
)
from .coordinator import FilterRuntimeCoordinator
from .validation import parse_whole_number


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FilterRuntimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            ThresholdHoursNumber(coordinator, entry),
            PostHeatOverrunNumber(coordinator, entry),
            UnloggedRuntimeNumber(coordinator, entry),
            HeadsUpPercentNumber(coordinator, entry),
        ]
    )


class ThresholdHoursNumber(CoordinatorEntity[FilterRuntimeCoordinator], NumberEntity):
    """Runtime hours before filter change alert."""

    _attr_has_entity_name = True
    _attr_translation_key = "threshold_hours"
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 2000
    _attr_native_step = 1

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_threshold_hours"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    @property
    def native_value(self) -> float:
        data = self.coordinator.data or {}
        return float(data.get("threshold_hours", DEFAULT_THRESHOLD_HOURS))

    async def async_set_native_value(self, value: float) -> None:
        hours = parse_whole_number(
            value,
            min_val=int(self._attr_native_min_value),
            max_val=int(self._attr_native_max_value),
            translation_key="whole_threshold_hours",
        )
        await self.coordinator.async_set_threshold(float(hours))


class PostHeatOverrunNumber(CoordinatorEntity[FilterRuntimeCoordinator], NumberEntity):
    """Minutes added after a heating run ends."""

    _attr_has_entity_name = True
    _attr_translation_key = "post_heat_overrun_minutes"
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 30
    _attr_native_step = 0.5

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_post_heat_overrun"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    @property
    def native_value(self) -> float:
        data = self.coordinator.data or {}
        return float(data.get("post_heat_overrun_minutes", DEFAULT_POST_HEAT_OVERRUN_MINUTES))

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_overrun(float(value))


class UnloggedRuntimeNumber(CoordinatorEntity[FilterRuntimeCoordinator], NumberEntity):
    """Extra hours for the current filter only (not in the blower log)."""

    _attr_has_entity_name = True
    _attr_translation_key = "unlogged_runtime_hours"
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = DEFAULT_UNLOGGED_MAX_HOURS
    _attr_native_step = 1

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_unlogged_runtime"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    @property
    def native_value(self) -> float:
        data = self.coordinator.data or {}
        return float(data.get("unlogged_runtime_hours", 0.0))

    async def async_set_native_value(self, value: float) -> None:
        hours = parse_whole_number(
            value,
            min_val=int(self._attr_native_min_value),
            max_val=int(self._attr_native_max_value),
            translation_key="whole_unlogged_hours",
        )
        await self.coordinator.async_set_unlogged_runtime(float(hours))


class HeadsUpPercentNumber(CoordinatorEntity[FilterRuntimeCoordinator], NumberEntity):
    """Percent of runtime threshold that triggers the heads-up alert."""

    _attr_has_entity_name = True
    _attr_translation_key = "heads_up_percent"
    _attr_native_unit_of_measurement = "%"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = HEADS_UP_PERCENT_MIN
    _attr_native_max_value = HEADS_UP_PERCENT_MAX
    _attr_native_step = 1

    def __init__(self, coordinator: FilterRuntimeCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_heads_up_percent"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Furnace filter runtime",
        }

    @property
    def native_value(self) -> float:
        data = self.coordinator.data or {}
        return float(data.get("heads_up_percent", DEFAULT_HEADS_UP_PERCENT))

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_heads_up_percent(float(value))