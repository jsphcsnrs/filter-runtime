"""Filter installed datetime behavior."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.filter_runtime import DOMAIN
from custom_components.filter_runtime.run_log import run_row


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_datetime_picker_recalculates_and_resets_unlogged_when_earlier(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_installed_dt",
        unique_id="climate.fake_install",
        data={"climate_entity": "climate.fake_install"},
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
    entry.add_to_hass(hass)
    hass.states.async_set("climate.fake_install", "heat", {"hvac_action": "idle"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    t0 = datetime(2026, 6, 1, 8, 0, 0, tzinfo=timezone.utc)
    await coordinator.async_set_filter_installed_at(t0)
    coordinator.storage.data.blower_runs = [
        run_row(t0, t0 + timedelta(hours=2), 7200.0, False),
    ]
    coordinator.storage.update_from_service(unlogged_runtime_hours=5.0)
    await coordinator.storage.async_save()

    later_install = t0 + timedelta(hours=1)
    await coordinator.async_set_filter_installed_at(later_install)
    hours, _ = coordinator._total_runtime_hours(datetime.now(timezone.utc))
    assert hours == pytest.approx(6.0, rel=0.01)
    assert coordinator.storage.data.unlogged_runtime_hours == 5.0

    await coordinator.async_set_filter_installed_at(t0 - timedelta(hours=1))
    assert coordinator.storage.data.unlogged_runtime_hours == 0.0
    hours2, _ = coordinator._total_runtime_hours(datetime.now(timezone.utc))
    assert hours2 == pytest.approx(2.0, rel=0.01)