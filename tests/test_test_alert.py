"""Test alert button / coordinator delivery."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.filter_runtime import DOMAIN


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_send_test_alert_discord_enabled(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_test_alert",
        unique_id="climate.fake_ecobee_alert",
        data={"climate_entity": "climate.fake_ecobee_alert"},
        options={
            "discord_webhook_url": "https://example.com/hook",
            "notify_service": "",
            "discord_enabled": True,
            "ha_notify_enabled": False,
            "heads_up_percent": 90,
            "reminder_hours": 24,
        },
        title="Filter Runtime",
    )
    entry.add_to_hass(hass)
    hass.states.async_set("climate.fake_ecobee_alert", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]

    with patch(
        "custom_components.filter_runtime.coordinator.async_post_discord",
        new=AsyncMock(),
    ) as mock_discord:
        await coordinator.async_send_test_alert()
        mock_discord.assert_awaited_once()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_send_test_alert_no_channels_logs_warning(hass, caplog) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_test_alert2",
        unique_id="climate.fake_ecobee_alert2",
        data={"climate_entity": "climate.fake_ecobee_alert2"},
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
    hass.states.async_set("climate.fake_ecobee_alert2", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    with caplog.at_level("WARNING"):
        await coordinator.async_send_test_alert()
    assert "no alert channels" in caplog.text.lower()