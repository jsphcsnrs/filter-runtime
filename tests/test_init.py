"""Integration setup with a fake climate entity."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.filter_runtime import DOMAIN


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_setup_and_fan_transition(hass, freezer) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_test",
        unique_id="climate.fake_ecobee",
        data={"climate_entity": "climate.fake_ecobee"},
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

    freezer.move_to("2026-01-01 12:00:00")
    hass.states.async_set("climate.fake_ecobee", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    assert (coordinator.data or {}).get("runtime_hours", 0) == pytest.approx(0)

    freezer.move_to("2026-01-01 12:00:01")
    hass.states.async_set("climate.fake_ecobee", "heat", {"hvac_action": "heating"})
    await hass.async_block_till_done()

    freezer.move_to("2026-01-01 12:05:01")
    hass.states.async_set("climate.fake_ecobee", "heat", {"hvac_action": "idle"})
    await hass.async_block_till_done()

    # 5 minutes + 90s post-heat overrun (default 1.5 min), from run log
    assert (coordinator.data or {})["runtime_hours"] == pytest.approx(
        (5 * 60 + 90) / 3600, rel=0.02
    )