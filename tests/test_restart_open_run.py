"""Regression: stale open_run_started_at must not survive run end or duplicate on restart."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.filter_runtime import DOMAIN
from custom_components.filter_runtime.coordinator import FilterRuntimeCoordinator
from custom_components.filter_runtime.store import RuntimeStorage


def _entry(entry_id: str, climate: str) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        entry_id=entry_id,
        unique_id=climate,
        data={"climate_entity": climate},
        options={
            "discord_webhook_url": "",
            "notify_service": "",
            "discord_enabled": False,
            "ha_notify_enabled": False,
            "heads_up_percent": 90,
            "reminder_hours": 24,
        },
        title="Filter Runtime",
    )


def _simulate_ungraceful_restart(
    hass, entry: MockConfigEntry, old: FilterRuntimeCoordinator
) -> FilterRuntimeCoordinator:
    """New coordinator on same storage, without async_shutdown (host crash)."""
    climate_id = entry.data["climate_entity"]
    restarted = FilterRuntimeCoordinator(hass, entry, old.storage)
    state = hass.states.get(climate_id)
    restarted.async_set_updated_data(restarted._public_state(state))  # noqa: SLF001
    return restarted


def _runtime_hours(coord: FilterRuntimeCoordinator) -> float:
    return (coord.data or coord._public_state(None))["runtime_hours"]  # noqa: SLF001


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_completed_run_clears_open_run_in_storage(hass, freezer) -> None:
    entry = _entry("restart_clear_open", "climate.fake_restart_clear")
    entry.add_to_hass(hass)
    freezer.move_to("2026-06-01 18:48:00")
    hass.states.async_set("climate.fake_restart_clear", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord: FilterRuntimeCoordinator = hass.data[DOMAIN][entry.entry_id]

    freezer.move_to("2026-06-01 18:48:01")
    hass.states.async_set("climate.fake_restart_clear", "heat", {"hvac_action": "heating"})
    await hass.async_block_till_done()

    freezer.move_to("2026-06-01 18:59:00")
    hass.states.async_set("climate.fake_restart_clear", "heat", {"hvac_action": "idle"})
    await hass.async_block_till_done()

    assert coord.storage.data.open_run_started_at is None
    runs_after = len(coord.storage.data.blower_runs)
    hours_after = _runtime_hours(coord)

    freezer.move_to("2026-06-02 07:21:00")
    restarted = _simulate_ungraceful_restart(hass, entry, coord)
    await hass.async_block_till_done()

    assert restarted.storage.data.open_run_started_at is None
    assert len(restarted.storage.data.blower_runs) == runs_after
    assert _runtime_hours(restarted) == pytest.approx(hours_after, rel=0.01)


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_back_to_back_ungraceful_restarts_close_orphan_once(hass, freezer) -> None:
    entry = _entry("restart_orphan_once", "climate.fake_restart_orphan")
    entry.add_to_hass(hass)
    freezer.move_to("2026-06-01 18:00:00")
    hass.states.async_set("climate.fake_restart_orphan", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord: FilterRuntimeCoordinator = hass.data[DOMAIN][entry.entry_id]

    freezer.move_to("2026-06-01 18:48:01")
    hass.states.async_set("climate.fake_restart_orphan", "heat", {"hvac_action": "heating"})
    await hass.async_block_till_done()
    assert coord.storage.data.open_run_started_at is not None

    freezer.move_to("2026-06-01 18:55:00")
    crash_moment = datetime(2026, 6, 1, 18, 55, tzinfo=timezone.utc)
    coord._persist(crash_moment)
    hours_mid = _runtime_hours(coord)

    freezer.move_to("2026-06-02 07:21:00")
    first = _simulate_ungraceful_restart(hass, entry, coord)
    await hass.async_block_till_done()

    assert first.storage.data.open_run_started_at is None
    runs_after_first = len(first.storage.data.blower_runs)
    hours_after_first = _runtime_hours(first)
    assert runs_after_first == 1
    assert hours_after_first > hours_mid

    freezer.move_to("2026-06-02 07:35:00")
    second = _simulate_ungraceful_restart(hass, entry, first)
    await hass.async_block_till_done()

    assert second.storage.data.open_run_started_at is None
    assert len(second.storage.data.blower_runs) == runs_after_first
    assert _runtime_hours(second) == pytest.approx(hours_after_first, rel=0.01)


@pytest.mark.asyncio
async def test_update_from_service_clear_open_with_none_start(hass) -> None:
    storage = RuntimeStorage(hass, "store_clear_open_unit")
    await storage.async_load()
    started = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    storage.update_from_service(
        open_run_started_at=started,
        open_run_included_heat=True,
    )
    assert storage.data.open_run_started_at is not None

    storage.update_from_service(clear_open=True)
    assert storage.data.open_run_started_at is None
    assert storage.data.open_run_included_heat is False


@pytest.mark.asyncio
async def test_persist_idle_clears_stale_open_without_false_heat_only_update(hass) -> None:
    """open_run_included_heat=False alone must not block clearing open_run_started_at."""
    entry = _entry("persist_unit", "climate.fake_persist_unit")
    entry.add_to_hass(hass)
    storage = RuntimeStorage(hass, entry.entry_id)
    await storage.async_load()
    stale = datetime(2026, 6, 1, 18, 48, tzinfo=timezone.utc)
    storage.update_from_service(
        open_run_started_at=stale,
        open_run_included_heat=True,
        last_seen_at=stale + timedelta(minutes=11),
    )

    coord = FilterRuntimeCoordinator(hass, entry, storage)
    # Fan idle in memory, but stale open_run_* still in storage (pre-0.2.1 bug shape).
    coord.storage.data.open_run_started_at = stale.isoformat()
    coord.storage.data.open_run_included_heat = True
    coord.accumulator.fan_on = False
    coord.accumulator.run_started_at = None

    now = datetime(2026, 6, 2, 7, 21, tzinfo=timezone.utc)
    coord._persist(now)
    await hass.async_block_till_done()

    assert storage.data.open_run_started_at is None